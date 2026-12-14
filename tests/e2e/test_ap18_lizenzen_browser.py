"""Browserprüfung AP18 (2.0.0-dev100): Lizenz-Anschluss je Organisation bei 1280 und 390 px.

Ein erfundener, für den Test eingetragener Anbieter: Unter Einstellungen → Datenquellen den eigenen Schlüssel hinterlegen (er wird
nie angezeigt), in der Firmenakte die ID beim Anbieter eintragen und abrufen. Speicherrecht „nur die ID“: Werte werden angezeigt,
nicht gespeichert. Nach einem Widerspruch zeigt die Akte nur noch den Sperrhinweis. Der HVD-Adapter steht als „nicht live“
in der Registry. Der Abruf läuft gegen eine Attrappe; die Seite fragt nur
127.0.0.1 an."""
import contextlib
import json
import os
import sqlite3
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sales_tool import credentials, lead_finder as lf  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import lizenz, sources  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402
from test_ap18_anschluesse import SECRET, Recorder, provider  # noqa: E402


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class LizenzBrowserTests(unittest.TestCase):
    def tearDown(self):
        lizenz.reset()
        sources.reset()
        credentials._MEMORY.clear()
        credentials.set_backend('auto')
        lizenz.CLOCK = __import__('time').monotonic

    def test_key_link_and_fetch_without_storing_values(self):
        credentials.set_backend(None)
        lizenz.CLOCK = iter(range(0, 10 ** 6, 10)).__next__  # zwei Abrufe in kurzer Folge (eine je Breite): Mindestabstand nicht im Weg
        rec, fetch = Recorder(), lf.FETCH
        lf.FETCH = rec
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp, provider():
                db = Path(tmp) / 'ap18.sqlite3'
                prepare_database(db)
                with connect(db) as conn:
                    lid = conn.execute("INSERT INTO leads(company, website) VALUES ('Beispiel Werkzeugbau GmbH', 'https://werkzeugbau.example')").lastrowid
                    conn.commit()
                server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                base = f'http://127.0.0.1:{server.server_port}'
                try:
                    with sync_playwright() as playwright:
                        browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                        try:
                            for width in (1280, 390):
                                self.run_page(browser, base, lid, width, first=width == 1280)
                            with contextlib.closing(sqlite3.connect(db)) as raw, raw:  # Widerspruch nach dem Verknüpfen
                                raw.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (lid,))
                            self.locked_page(browser, base, lid)
                        finally:
                            browser.close()
                finally:
                    server.shutdown()
                    server.server_close()
                self.assertEqual(len(rec.calls), 2, 'ein Abruf je Breite, keiner nach der Sperre')
                self.assertEqual(rec.calls[0][1]['auth'], {'X-Api-Key': SECRET})
                with contextlib.closing(sqlite3.connect(db)) as raw:
                    dump = json.dumps([list(r) for t, in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")
                                       for r in raw.execute(f'SELECT * FROM "{t}"')])
                self.assertNotIn(SECRET, dump, 'Schlüssel nie in der Datenbank')
                self.assertNotIn('Musterweg 1', dump, 'Speicherrecht „nur die ID“: Werte nicht gespeichert')
                self.assertIn('DE-4711', dump)
        finally:
            lf.FETCH = fetch

    def run_page(self, browser, base, lid, width, first):
        page = browser.new_page(viewport={'width': width, 'height': 900})
        errors, outside = [], []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
        page.on('request', lambda r: outside.append(r.url) if not r.url.startswith('http://127.0.0.1') else None)
        page.on('response', lambda r: errors.append(f'{r.status} {r.request.method} {r.url}') if r.status >= 400 else None)
        page.goto(base + '/#/einstellungen')
        page.wait_for_load_state('networkidle')
        page.locator('[data-settings-jump="datenquellen"]').click()
        page.locator('#licBox > summary').click()
        row = page.locator('[data-lic-provider="lizenz_test"]')
        row.wait_for()
        if first:
            self.assertIn('kein Schlüssel', row.inner_text())
            row.locator('input[name=key]').fill(SECRET)
            row.locator('button[type=submit]').click()
            page.wait_for_function('() => (document.querySelector(\'[data-lic-provider="lizenz_test"]\')?.textContent || "").includes("Schlüssel hinterlegt")')
        row = page.locator('[data-lic-provider="lizenz_test"]')
        self.assertIn('Schlüssel hinterlegt', row.inner_text())
        self.assertIn('nur die ID beim Anbieter', row.inner_text())
        self.assertEqual(row.locator('input[name=key]').input_value(), '', 'Schlüssel wird nie angezeigt')
        self.assertNotIn(SECRET, page.content())
        page.locator('#srcBox > summary').click()
        hvd_row = page.locator('[data-src-row="registerportal_hvd"]')
        hvd_row.wait_for()
        self.assertIn('nicht live', hvd_row.inner_text())
        self.assertIn('ungeprüft', hvd_row.inner_text())
        self.assertEqual(hvd_row.locator('[data-src-toggle]').count(), 0, 'ungeprüfte Quelle ohne Schalter')

        page.goto(base + '/#/firmen')
        page.wait_for_load_state('networkidle')
        page.evaluate(f'() => showModal({lid})')
        fold = page.locator('#lfLic')
        fold.wait_for(state='attached')
        fold.locator('summary').click()
        if first:
            self.assertIn('nicht verknüpft', fold.locator('summary').inner_text())
            fold.locator('[data-lic-id="lizenz_test"]').fill('DE-4711')
            fold.locator('[data-lic-link="lizenz_test"]').click()
            page.locator('[data-lic-row="lizenz_test"]').wait_for()
        page.locator('#lfLic').evaluate('d => d.open = true')
        page.locator('[data-lic-fetch="lizenz_test"]').click()
        page.wait_for_function('() => (document.querySelector(\'[data-lic-row="lizenz_test"]\')?.textContent || "").includes("Musterweg 1")')
        text = page.locator('[data-lic-row="lizenz_test"]').inner_text()
        self.assertIn('DE-4711', text)
        self.assertIn('GmbH', text)
        self.assertIn('nicht gespeichert', text)
        self.assertIn('firma.adresse.0', text, 'Fundstelle in der Antwort sichtbar')
        self.assertNotIn('Erika Erfunden', page.content(), 'keine Personen aus der Lizenzquelle')
        over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
        self.assertLessEqual(over, 0, f'kein waagerechtes Scrollen bei {width} px')
        if os.environ.get('AP18_SCREENSHOT') and first:
            page.locator('#lfLic').scroll_into_view_if_needed()
            page.screenshot(path=os.environ['AP18_SCREENSHOT'], full_page=False)
        self.assertEqual(errors, [])
        self.assertEqual(outside, [], 'keine Anfragen außer 127.0.0.1')
        page.close()

    def locked_page(self, browser, base, lid):
        """Gesperrte Firma: Hinweis statt Abrufen; die Verknüpfung lässt sich weiter entfernen."""
        page = browser.new_page(viewport={'width': 1280, 'height': 900})
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(base + '/#/firmen')
        page.wait_for_load_state('networkidle')
        page.evaluate(f'() => showModal({lid})')
        fold = page.locator('#lfLic')
        fold.wait_for(state='attached')
        fold.evaluate('d => d.open = true')
        self.assertIn('kein Verknüpfen und kein Abruf', fold.inner_text())
        self.assertEqual(fold.locator('[data-lic-fetch]').count(), 0, 'kein Abrufen bei gesperrter Firma')
        self.assertEqual(fold.locator('[data-lic-unlink="lizenz_test"]').count(), 1, 'Entfernen bleibt möglich')
        self.assertEqual(errors, [])
        page.close()


if __name__ == '__main__':
    unittest.main()
