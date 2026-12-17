"""Browserprüfung AP10 (2.0.0-dev79): Kanal-Ampel und Briefentwurf mit Art.-14-Hinweis in der Firmenakte bei 1280 und 390 px.

Erfundene Firma mit belegtem Impressum, eingetragener Person und eigenen Firmendaten; eine zweite, gesperrte Firma zeigt jede
Ampel gesperrt. Kein Abruf nach außen: die Seite fragt nur 127.0.0.1 an, Neuprüfung beim Öffnen ist aus."""
import os
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sales_tool.company_data import add_fact, add_privacy_record, add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402

IMPRINT = 'https://beispiel-metall.example/impressum'


def build(db):
    prepare_database(db)
    with connect(db) as conn:
        conn.execute("""UPDATE company_settings SET company_name='Agentur Erfunden', owner_name='Max Muster', street='Musterweg 1',
                        zip='10115', city='Berlin', email='kontakt@agentur-erfunden.example' WHERE id=1""")
        lid = conn.execute("""INSERT INTO leads(company, legal_name, website, street, zip, city, business_email, business_phone, stage)
                              VALUES ('Beispiel Metall GmbH', 'Beispiel Metall GmbH', 'https://beispiel-metall.example', 'Werkstraße 7', '70173',
                                      'Stuttgart', 'info@beispiel-metall.example', '+49 711 0000001', 'qualifiziert')""").lastrowid
        add_fact(conn, lid, 'legal_name', 'Beispiel Metall GmbH', 'impressum_html', IMPRINT, 'Beispiel Metall GmbH, Werkstraße 7',
                 'regel:impressum-v1', 'hoch', 'bestaetigt')
        conn.execute("UPDATE company_facts SET found_at='2026-11-03 09:15:00' WHERE lead_id=?", (lid,))
        cid = conn.execute("""INSERT INTO decision_contacts(lead_id, full_name, job_title, source_url, contact_restrictions)
                              VALUES (?, 'Erika Beispiel', 'Geschäftsführerin', ?, '["kein_telefon"]')""", (lid, IMPRINT)).lastrowid
        add_privacy_record(conn, lid, cid, 'Erika Beispiel', IMPRINT)
        locked = conn.execute("""INSERT INTO leads(company, website, street, zip, city, permission, permission_evidence)
                                 VALUES ('Gesperrt Beispiel GmbH', 'https://sperre-beispiel.example', 'Weg 2', '70173', 'Stuttgart',
                                         'opt_in', 'Einwilligung per Formular am 03.11.2026')""").lastrowid
        add_suppression(conn, 'domain', 'https://sperre-beispiel.example', 'Widerspruch per Brief')
        conn.commit()
    return lid, locked


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class KanalAmpelBrowserTests(unittest.TestCase):
    def test_ampel_letter_with_hint_and_lock(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'ap10.sqlite3'
            lid, locked = build(db)
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f'http://127.0.0.1:{server.server_port}'
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    try:
                        for width in (1280, 390):
                            page = browser.new_page(viewport={'width': width, 'height': 900})
                            errors, outside = [], []
                            page.on('pageerror', lambda exc: errors.append(str(exc)))
                            page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
                            page.on('request', lambda r: outside.append(r.url) if not r.url.startswith('http://127.0.0.1') else None)
                            page.goto(base + '/#/firmen')
                            page.wait_for_load_state('networkidle')
                            page.evaluate(f'() => showModal({lid})')
                            card = page.locator('#lfAmpel')
                            card.wait_for(state='visible')
                            self.assertIn('zulässig', card.locator('[data-lf-kanal="brief"]').first.inner_text())
                            tel = card.locator('[data-lf-kanal="telefon"]').first.inner_text()
                            self.assertIn('nur mit dokumentiertem Grund', tel)
                            self.assertIn('mutmaßlicher Einwilligung', tel)
                            self.assertIn('nicht zulässig', card.locator('[data-lf-kanal="email"]').first.inner_text())
                            self.assertIn('keine Erlaubnis', card.inner_text())
                            page.locator('[data-lf-person] > summary').click()
                            self.assertIn('keine Anrufe', page.locator('[data-lf-person] [data-lf-kanal="telefon"]').inner_text())
                            if os.environ.get('AP10_SCREENSHOT_AMPEL') and width == 1280:
                                card.scroll_into_view_if_needed()
                                page.screenshot(path=os.environ['AP10_SCREENSHOT_AMPEL'], full_page=False)
                            form = page.locator('#lfLetterForm')
                            if width == 1280:  # erster Brief an die Firma: mit Hinweis
                                self.assertIn('erster Brief', form.locator('select[name=contact_id]').inner_text())
                                form.locator('input[name=subject]').fill('Ihre Anfragen über die Website')
                                form.locator('button[type=submit]').click()
                                out = page.locator('#lfLetter .lf-letter-body')
                                out.wait_for(state='visible')
                                text = out.inner_text()
                                for part in ('Hinweis nach Art. 14 DSGVO', 'beispiel-metall.example/impressum', 'abgerufen am 03.11.2026',
                                             'Verantwortlich: Agentur Erfunden', 'widersprechen (Art. 21 DSGVO)'):
                                    self.assertIn(part, text)
                                self.assertIn('R7.3', page.locator('#lfLetter .lf-letter-prov').inner_text())
                                if os.environ.get('AP10_SCREENSHOT_HINWEIS'):
                                    page.locator('#lfLetter').scroll_into_view_if_needed()
                                    page.screenshot(path=os.environ['AP10_SCREENSHOT_HINWEIS'], full_page=False)
                                page.locator('#lfLetter [data-lf-included]').check()
                                page.once('dialog', lambda d: d.accept())
                                page.locator('#lfLetter [data-lf-letter-post]').click()
                                page.get_by_text('Postaufgabe manuell bestätigt.', exact=True).wait_for()
                            else:  # Folgebrief an die Firma: ohne erneuten Hinweis
                                self.assertNotIn('erster Brief', form.locator('select[name=contact_id] option[value=""]').inner_text())
                                form.locator('button[type=submit]').click()
                                head = page.locator('#lfLetter .lf-letter-head')
                                head.wait_for(state='visible')
                                self.assertIn('Folgebrief', head.inner_text())
                                self.assertNotIn('Art. 14', page.locator('#lfLetter .lf-letter-body').inner_text())
                            over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                            self.assertLessEqual(over, 0, f'kein waagerechtes Scrollen bei {width} px')
                            page.evaluate('() => closeModal()')
                            page.evaluate(f'() => showModal({locked})')
                            lcard = page.locator('#lfAmpel')
                            lcard.wait_for(state='visible')
                            self.assertEqual(lcard.locator('.sw-web.bad').count(), 3)
                            self.assertEqual(lcard.inner_text().count('gesperrt'), 3)
                            self.assertEqual(page.locator('#lfLetterForm').count(), 0, 'bei Sperre kein Briefentwurf')
                            page.evaluate('() => closeModal()')
                            page.goto(base + '/#/finden/import')
                            fc = page.locator('#dcFirstContacts')
                            fc.wait_for(state='visible')
                            self.assertIn('Erste Postaufgaben mit Art.-14-Hinweis: 1 von 1 (100 %)', fc.inner_text())
                            over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                            self.assertLessEqual(over, 0, f'kein waagerechtes Scrollen bei {width} px (Import & Prüfung)')
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [], 'keine Anfragen außer 127.0.0.1')
                            page.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()
            with connect(db) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM mail_drafts WHERE draft_type='brief'").fetchone()[0], 2)
                self.assertEqual(conn.execute('SELECT permission FROM leads WHERE id=?', (lid,)).fetchone()[0], 'unbekannt')


if __name__ == '__main__':
    unittest.main()
