"""Browserprüfung 2.0.0-dev73 (R3.3/R3.4): Registerdokument in der Firmenakte hochladen, belegte Vorschläge mit Seite sehen,
LEI übernehmen, Konzernbeziehung mit Quelle und Stand. Erfundene Firma, LEIs und Dokumente; keine Abrufe nach außen."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_r3_documents import make_pdf  # noqa: E402
from test_r3_register_group import AUSZUG, CHILD, LEVEL1, MOTHER, RR, REPEX  # noqa: E402

from sales_tool.research import catalog as cat  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class RegisterDocsBrowserTests(unittest.TestCase):
    def test_upload_and_group_in_akte(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'reg.sqlite3'
            prepare_database(db)
            for name, text in (('lei.csv', LEVEL1), ('rr.csv', RR), ('repex.csv', REPEX)):
                (Path(tmp) / name).write_text(text, encoding='utf-8')
                self.assertEqual(cat.import_file(cat.catalog_path(db), Path(tmp) / name, 'golden', filename=name)['status'], 'fertig')
            pdf = Path(tmp) / 'auszug.pdf'
            pdf.write_bytes(make_pdf(AUSZUG))
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f'http://127.0.0.1:{server.server_port}'
            req = urllib.request.Request(base + '/api/leads', method='POST', headers={'Content-Type': 'application/json', 'Origin': base},
                                         data=json.dumps({'company': 'Fiktiv Kind GmbH'}).encode())
            lead = json.loads(urllib.request.urlopen(req).read())['id']
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    try:
                        for width in (1280, 390):
                            page = browser.new_page(viewport={'width': width, 'height': 900})
                            errors, outside = [], []
                            page.on('pageerror', lambda exc: errors.append(str(exc)))
                            page.on('request', lambda r: outside.append(r.url) if '127.0.0.1' not in r.url else None)
                            page.on('dialog', lambda d: d.accept())
                            page.goto(base + '/#/firmen')
                            page.wait_for_load_state('networkidle')
                            page.evaluate(f'() => showModal({lead})')
                            page.locator('#leadTabs').wait_for(state='visible')
                            page.locator('#lfTab-recherche').click()
                            card = page.locator('#regDocsCard')
                            card.wait_for(state='visible')
                            if width == 1280:
                                self.assertIn('Keine LEI', page.locator('#rdGroup').inner_text())
                                page.locator('#rdFile').set_input_files(str(pdf))
                                page.wait_for_function("() => document.querySelector('#rdList').innerText.includes('HRB 4711')")
                                listing = page.locator('#rdList').inner_text()
                                self.assertIn('Seite 3', listing)
                                self.assertIn('ungeprüft', listing)
                                self.assertNotIn('Erika', listing, 'keine Personen aus dem Registerdokument')
                                page.locator('#rdLeiForm [name=lei]').fill(CHILD)
                                page.locator('#rdLeiForm button[type=submit]').click()
                                page.wait_for_function("() => document.querySelector('#rdGroup').innerText.includes('direkte Mutter')")
                                group = page.locator('#rdGroup').inner_text()
                                self.assertIn('Fiktiv Mutter AG', group)
                                self.assertIn(MOTHER, group)
                                self.assertIn('Stand 2026-08-15', group)
                                self.assertIn('kein Rückschluss auf vollständiges Eigentum', group)
                                self.assertTrue(page.locator('#rdLeiForm').is_hidden(), 'bestätigte LEI: Eingabe ausgeblendet')
                                page.locator('[data-rd-del]').first.click()
                                page.wait_for_function("() => document.querySelector('#rdList').innerText.includes('Noch kein Registerdokument')")
                            else:
                                self.assertIn('direkte Mutter', page.locator('#rdGroup').inner_text())
                                over = page.evaluate("() => document.querySelector('#regDocsCard').scrollWidth - document.querySelector('#regDocsCard').clientWidth")
                                self.assertLessEqual(over, 1, 'kein waagrechtes Scrollen bei 390 px')
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [], 'keine Abrufe nach außen')
                            page.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()

    def test_chromium_pdf_with_embedded_fonts_gives_parent_hypothesis(self):
        """AP03 (2.0.0-dev76): echtes PDF aus Chromium (eingebettete Schrift-Untermenge, Type0/Identity-H, Hex-Strings,
        ToUnicode) – Text mit Seite, Mutter-Hypothese aus der Gesellschafterliste, keine Person."""
        html = ('<!doctype html><html lang="de"><meta charset="utf-8"><style>body{font-family:sans-serif} td{border:1px solid #000;'
                'padding:4px} .pb{page-break-before:always}</style><h1>Gesellschafterliste</h1>'
                '<p>der Fiktiv Kind GmbH mit Sitz in Musterstadt, Amtsgericht Musterstadt, HRB 4711</p><div class="pb"></div>'
                '<table><tr><td>1</td><td>Muster Holding GmbH, Sitz Köln, Amtsgericht Köln, HRB 98765</td><td>20.000,00 EUR</td>'
                '<td>80 %</td></tr><tr><td>2</td><td>Erika Beispiel, Musterstadt</td><td>5.000,00 EUR</td><td>20 %</td></tr></table>')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'reg.sqlite3'
            prepare_database(db)
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f'http://127.0.0.1:{server.server_port}'
            req = urllib.request.Request(base + '/api/leads', method='POST', headers={'Content-Type': 'application/json', 'Origin': base},
                                         data=json.dumps({'company': 'Fiktiv Kind GmbH'}).encode())
            lead = json.loads(urllib.request.urlopen(req).read())['id']
            pdf = Path(tmp) / 'gesellschafterliste.pdf'
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    try:
                        maker = browser.new_page()
                        maker.set_content(html)
                        pdf.write_bytes(maker.pdf(format='A4'))
                        maker.close()
                        self.assertIn(b'/Identity-H', pdf.read_bytes(), 'Chromium bettet Schrift-Untermengen mit Glyphennummern ein')
                        self.assertIn(b'/ToUnicode', pdf.read_bytes())
                        page = browser.new_page(viewport={'width': 1280, 'height': 900})
                        errors, outside = [], []
                        page.on('pageerror', lambda exc: errors.append(str(exc)))
                        page.on('request', lambda r: outside.append(r.url) if '127.0.0.1' not in r.url else None)
                        page.goto(base + '/#/firmen')
                        page.wait_for_load_state('networkidle')
                        page.evaluate(f'() => showModal({lead})')
                        page.locator('#leadTabs').wait_for(state='visible')
                        page.locator('#lfTab-recherche').click()
                        page.locator('#regDocsCard').wait_for(state='visible')
                        page.locator('#rdType').select_option('gesellschafterliste')
                        page.locator('#rdFile').set_input_files(str(pdf))
                        page.wait_for_function("() => document.querySelector('#rdList').innerText.includes('Mutter-Hypothese')")
                        listing = page.locator('#rdList').inner_text()
                        self.assertIn('Muster Holding GmbH (Amtsgericht Köln HRB 98765), 80 %', listing)
                        self.assertIn('Seite 2', listing)
                        self.assertIn('Hypothese – im Organisationsgraph prüfen', listing)
                        self.assertIn('HRB 4711', listing, 'Registernummer der eigenen Firma als Vorschlag mit Seite 1')
                        self.assertNotIn('Erika', listing, 'keine Personen aus der Gesellschafterliste')
                        self.assertEqual(errors, [])
                        self.assertEqual(outside, [], 'keine Abrufe nach außen')
                        page.close()
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
