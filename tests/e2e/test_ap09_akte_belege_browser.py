"""Browserprüfung AP09 (2.0.0-dev78): Prüfsiegel, Quelle je Feld und Frische in der Firmenakte bei 1280 und 390 px.

Die Akte wird vorher echt befüllt: Impressum der erfundenen Firma aus dem simulierten Netz gelesen und übernommen, danach eine
Neuprüfung über die Warteschlange (Wechsel der Vertretung als Hinweis). Im Browser selbst ruft der Server nichts ab
(Neuprüfung beim Öffnen ist hier ausgeschaltet), und die Seite fragt nur 127.0.0.1 an."""
import datetime as dt
import os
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from webfixtures import FixtureServer, simulated_network  # noqa: E402

from sales_tool import akte_belege, imprint, imprint_batch  # noqa: E402
from sales_tool.company_data import add_fact  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import jobs  # noqa: E402
from sales_tool.research import policy as pol  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402


def build_akte(db):
    """Erfundene Firma mit belegtem Impressum, belegtem Ansprechpartner, einem Handeintrag ohne Beleg und einem Hinweis."""
    prepare_database(db)
    server = FixtureServer().__enter__()
    pol.ROBOTS.clear()
    try:
        with simulated_network(server), mock.patch.object(imprint, 'SLEEP', lambda s: None), connect(db) as conn:
            run = imprint_batch.create_run(conn, {'domains': 'mueller-metall.example'}, db, start=False)
            imprint_batch._process(db, run['items'][0]['id'], True)
            lid = imprint_batch.review_item(conn, run['items'][0]['id'], {'decision': 'neu', 'include_representatives': True})['lead_id']
            old = (dt.date.today() - dt.timedelta(days=akte_belege.FRESH_DAYS + 5)).isoformat() + ' 08:00:00'
            conn.execute("UPDATE leads SET imprint_checked_at=?, contact_role='Einkauf', website='http://mueller-metall.example' WHERE id=?", (old, lid))
            conn.execute("UPDATE leads SET business_phone='+49 711 0000099' WHERE id=?", (lid,))  # von Hand geändert: ohne Beleg
            add_fact(conn, lid, 'representative', 'Max Mustermann (Geschäftsführung)', 'impressum_html', 'http://mueller-metall.example/impressum',
                     'Geschäftsführer: Max Mustermann', 'regel:impressum-v1', 'mittel', 'bestaetigt')
            conn.commit()
            akte_belege.ENABLED = True
            try:
                akte_belege.check_on_open(conn, db, lid, start=False)
            finally:
                akte_belege.ENABLED = False
            jobs.run_until_idle(db)
    finally:
        server.__exit__()
        pol.ROBOTS.clear()
    return lid


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class AkteBelegeBrowserTests(unittest.TestCase):
    def test_seals_field_sources_and_freshness(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'ap09.sqlite3'
            lid = build_akte(db)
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
                            seal = page.locator('#lfSeal')
                            seal.wait_for(state='visible')
                            text = seal.inner_text()
                            self.assertIn('Identität belegt', text)
                            self.assertIn('Register Amtsgericht Stuttgart HRB 700001', text)
                            self.assertIn('Ansprechpartner belegt', text)
                            self.assertIn('Erika Beispiel', text)
                            self.assertIn('nicht erlaubt', text)
                            self.assertIn('Datenalter', text)
                            self.assertIn('heute geprüft', text)
                            self.assertIn('Wechsel der Vertretung', text)
                            self.assertIn('nichts wurde automatisch geändert', text)
                            page.locator('#lfProof > summary').click()
                            row = page.locator('[data-lf-field="register_number"]')
                            self.assertIn('belegt', row.inner_text())
                            row.locator('.lf-fund > summary').click()  # ein Klick zur Fundstelle
                            fund = row.locator('.lf-fund-dl')
                            fund.wait_for(state='visible')
                            ftext = fund.inner_text()
                            self.assertIn('mueller-metall.example/impressum', ftext)
                            self.assertIn('HRB 700001', ftext)
                            self.assertIn('sha256:', ftext)
                            self.assertIn('Abrufbytes der Seite', ftext)
                            self.assertIn('ohne Beleg', page.locator('[data-lf-field="business_phone"]').inner_text())
                            self.assertEqual(page.locator('[data-lf-field="business_phone"] .lf-fund').count(), 0)
                            over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                            self.assertLessEqual(over, 0, f'kein waagerechtes Scrollen bei {width} px')
                            if os.environ.get('AP09_SCREENSHOT') and width == 1280:
                                seal.scroll_into_view_if_needed()
                                page.screenshot(path=os.environ['AP09_SCREENSHOT'], full_page=False)
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [], 'keine Anfragen außer 127.0.0.1')
                            page.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()
            with connect(db) as conn:
                self.assertEqual(conn.execute("SELECT legal_name FROM leads WHERE id=?", (lid,)).fetchone()[0], 'Müller Metallbau GmbH')
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM research_tasks WHERE kind='akte_frische'").fetchone()[0], 1,
                                 'Öffnen im Browser reiht nichts ein (aus)')


if __name__ == '__main__':
    unittest.main()
