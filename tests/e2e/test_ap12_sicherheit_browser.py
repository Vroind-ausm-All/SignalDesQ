"""Browserprüfung AP12 (2.0.0-dev80) bei 1280 und 390 px:
- Einstellungen → Sicherung: Nach einer Wiederherstellung stehen Auftrag und Sammelprüfung in Quarantäne; „Freigeben“ prüft die
  Sperren erneut (beide Firmen sind inzwischen gesperrt und werden übersprungen), „Verwerfen“ bricht ab.
- Zentrale Anmeldung: Verwaltungskonto innerhalb der Frist sieht den Hinweis mit Datum; nach Ablauf führt die Anmeldung nur
  noch zur Einrichtung des zweiten Faktors, danach ist die Organisation wieder erreichbar.
Erfundene Firmen und Konten; die Seite fragt nur 127.0.0.1 an, und kein Auftrag ruft etwas ab."""
import contextlib
import datetime as dt
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from sales_tool import accounts, backup_restore, imprint_batch, tenancy, totp  # noqa: E402
from sales_tool import website_scorer as ws  # noqa: E402
from sales_tool.accounting_api import create_backup  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402

PW = 'Lange-Passphrase-7391'
SITES = ('https://frei-fiktiv.example', 'https://spaeter-fiktiv.example')


def restored_db(db):
    """Stand mit wartender Website-Bewertung und laufender Sammelprüfung sichern, danach sperren und wiederherstellen."""
    prepare_database(db)
    with contextlib.closing(connect(db)) as conn:
        ids = [conn.execute('INSERT INTO leads(company, website) VALUES (?,?)', (f'{n} Fiktiv GmbH', s)).lastrowid
               for n, s in zip(('Frei', 'Spaeter'), SITES)]
        audits = [conn.execute('INSERT INTO website_audits(lead_id, url) VALUES (?,?)', (i, s)).lastrowid for i, s in zip(ids, SITES)]
        conn.commit()
        ws._audit_job(conn, audits, None, False)
        run = imprint_batch.create_run(conn, {'domains': '\n'.join(s.split('//')[1] for s in SITES)}, db, start=False)
        conn.execute("UPDATE batch_runs SET status='running', label='Sammelprüfung Fiktiv' WHERE id=?", (run['id'],))
        conn.commit()
    backup = create_backup(db)['path']
    backup_restore.restore(db, backup, confirm=True)
    with contextlib.closing(connect(db)) as conn:  # Widerspruch nach dem Wiederherstellen: Freigabe darf nichts abrufen
        for s in SITES:
            add_suppression(conn, 'domain', s, 'Widerspruch (Test)')
        conn.commit()


def no_network(*a, **k):
    raise AssertionError('Gesperrte Firma darf nicht abgerufen werden.')


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap12BrowserTests(unittest.TestCase):
    def browser_page(self, playwright, width):
        browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
        page = browser.new_page(viewport={'width': width, 'height': 900})
        errors, outside = [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.on('response', lambda r: errors.append(f'{r.status} {r.url}') if r.status >= 400 else None)
        page.on('request', lambda r: outside.append(r.url) if '127.0.0.1' not in r.url else None)
        return browser, page, errors, outside

    def test_quarantine_release_and_discard(self):
        for width in (1280, 390):
            with self.subTest(width=width), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                db = Path(tmp) / 'q.sqlite3'
                restored_db(db)
                server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                base = f'http://127.0.0.1:{server.server_port}'
                try:
                    with sync_playwright() as playwright, mock.patch.object(ws, 'CAPTURE_FALLBACK', no_network), \
                            mock.patch.object(imprint_batch.imprint, 'research_domain', no_network):
                        browser, page, errors, outside = self.browser_page(playwright, width)
                        try:
                            page.goto(base + '/#/einstellungen?abschnitt=sicherung')
                            box = page.locator('#qQuarantine')
                            box.locator('[data-q-qrelease]').first.wait_for()
                            self.assertEqual(box.locator('[data-q-qrelease]').count(), 2)
                            self.assertIn('Freigeben prüft jede Firma erneut', box.inner_text())
                            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'kein Querscrollen')
                            box.locator('[data-q-qrelease^="auftrag/"]').click()
                            page.locator('#toast', has_text='2 gesperrte Firma/Firmen übersprungen').wait_for()
                            page.wait_for_function("() => document.querySelectorAll('#qQuarantine [data-q-qrelease]').length === 1")
                            page.once('dialog', lambda d: d.accept())
                            box.locator('[data-q-qdiscard^="sammelpruefung/"]').click()
                            box.locator('.empty', has_text='Keine Aufträge in Quarantäne').wait_for()
                            with contextlib.closing(sqlite3.connect(db)) as c:
                                self.assertEqual(c.execute("SELECT GROUP_CONCAT(status) FROM research_tasks").fetchone()[0], 'skipped,skipped')
                                self.assertEqual(c.execute('SELECT status FROM batch_runs').fetchone()[0], 'cancelled')
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [])
                        finally:
                            browser.close()
                finally:
                    server.shutdown()
                    server.server_close()

    def test_admin_second_factor_grace_and_lock(self):
        for width in (1280, 390):
            with self.subTest(width=width), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                root = Path(tmp) / 'm'
                d = tenancy.Directory(root)
                d.create('nord', 'Nord')
                for name in ('erika', 'paula'):
                    accounts.create_account(d, name, PW, name.title() + ' Beispiel')
                    accounts.set_membership(d, name, 'nord', 'admin')
                past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=20)).strftime('%Y-%m-%d %H:%M:%S')
                with contextlib.closing(sqlite3.connect(root / 'organisationen.sqlite3')) as c:  # erika: Frist abgelaufen
                    c.execute("UPDATE directory_settings SET value=? WHERE key='mfa_verwaltung_seit'", (past[:10],))
                    c.execute("UPDATE memberships SET created_at=? WHERE account_id=(SELECT id FROM accounts WHERE username='erika')", (past,))
                    c.commit()
                until = (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=accounts.ADMIN_MFA_DAYS)).strftime('%d.%m.%Y')
                server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(d))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                base = f'http://127.0.0.1:{server.server_port}'
                try:
                    with sync_playwright() as playwright:
                        browser, page, errors, outside = self.browser_page(playwright, width)
                        try:
                            def login(name):
                                page.goto(base + '/anmelden')
                                page.fill('#zLogin [name=username]', name)
                                page.fill('#zLogin [name=password]', PW)
                                page.click('#zLogin button[type=submit]')

                            login('paula')  # innerhalb der Frist: Hinweis mit Datum, „Später“ führt hinein
                            page.locator('#zSuggestAdmin', has_text=f'bis {until} einrichten').wait_for()
                            page.click('#zSuggestLater')
                            page.wait_for_url(base + '/')
                            page.goto('about:blank')
                            page.context.clear_cookies()
                            login('erika')  # Frist abgelaufen: nur noch die Einrichtung
                            page.locator('#zSetupWhy', has_text='Übergangsfrist ist am').wait_for()
                            self.assertEqual(page.locator('[data-z-org]').count(), 0)
                            self.assertTrue(page.evaluate('document.documentElement.scrollWidth <= window.innerWidth'), 'kein Querscrollen')
                            page.fill('#zSetupStart [name=password]', PW)
                            page.click('#zSetupStart button[type=submit]')
                            page.locator('[data-z-secret] >> visible=true').wait_for()
                            secret = page.locator('[data-z-secret]').inner_text().replace(' ', '')
                            page.fill('#zSetupConfirm [name=code]', totp.code(secret))
                            page.click('#zSetupConfirm button[type=submit]')
                            page.locator('#zCodeList li').first.wait_for()
                            page.click('#zCodesDone')
                            page.locator('[data-z-org="nord"]').wait_for()
                            self.assertTrue(page.locator('#zAdminMfa').is_hidden(), 'eingerichtet: kein Hinweis mehr')
                            self.assertTrue(page.locator('#zMfaOff').is_hidden(), 'Verwaltung kann den zweiten Faktor nicht abschalten')
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [])
                        finally:
                            browser.close()
                finally:
                    server.shutdown()
                    server.server_close()


if __name__ == '__main__':
    unittest.main()
