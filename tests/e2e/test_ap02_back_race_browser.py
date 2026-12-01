"""AP02 (R5.4): Ursache des seltenen Fehlers in test_company_file_page.

„← Firmen“ schließt eine Akte, die per Adresse geöffnet wurde, mit history.back(). Das läuft erst später. Kam vorher eine
andere Adresse (Link, eingegebene Adresse, page.goto), verschluckte nav.js deren popstate und öffnete danach die frühere
Akte wieder – die Firmenliste blieb unsichtbar (3 von 25 Wiederholungen). Der Test stellt diese Reihenfolge fest her:
Schließen, dann sofort eine neue Adresse, bevor das „Zurück“ ankommt. Nur fiktive Firmen."""
import json
import os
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

from sales_tool.model import connect, init_db
from sales_tool.server import make_handler

# Akte schließen, warten bis nav.js sein „Zurück“ abgeschickt hat (setTimeout 0), dann sofort eine neue Adresse
CLOSE_THEN_NAVIGATE = '''async target => {
  document.getElementById('closeModal').click();
  await new Promise(r => setTimeout(r, 0));
  location.hash = target;
}'''
STATE = '''() => ({hash: location.hash, modalHidden: document.getElementById('modal').classList.contains('hidden'),
  listHidden: document.getElementById('viewLeads').classList.contains('hidden')})'''


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class BackRaceBrowserTests(unittest.TestCase):
    def test_new_address_before_own_back_wins(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'a.sqlite3'
            with connect(db) as conn:
                init_db(conn)
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f'http://127.0.0.1:{server.server_port}'

            def api(path, body):
                req = urllib.request.Request(base + '/api' + path, method='POST', data=json.dumps(body).encode(),
                                             headers={'Content-Type': 'application/json', 'Origin': base})
                return json.loads(urllib.request.urlopen(req).read() or b'{}')

            api('/leads', {'company': 'Erste Fiktiv GmbH', 'location': 'Ulm', 'industry': 'Sonstige', 'stage': 'qualifiziert'})
            second = api('/leads', {'company': 'Zweite Fiktiv GmbH', 'location': 'Ulm', 'industry': 'Sonstige', 'stage': 'qualifiziert'})
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    try:
                        page = browser.new_page(viewport={'width': 1280, 'height': 720})
                        errors = []
                        page.on('pageerror', lambda exc: errors.append(str(exc)))
                        for round_ in range(5):
                            page.goto(base + '/#/firmen')
                            page.wait_for_load_state('networkidle')
                            page.locator('#leadRows tr', has_text='Erste Fiktiv GmbH').click()
                            page.locator('#lfAgreed').wait_for()
                            page.evaluate(f'() => showModal({second["id"]})')  # zweite Akte über der ersten (wie im Ablauftest)
                            page.wait_for_function(f'() => location.hash.startsWith("#/firmen/akte/{second["id"]}")')
                            page.evaluate(CLOSE_THEN_NAVIGATE, '#/firmen')
                            page.wait_for_timeout(300)  # „Zurück“ des Schließens ist jetzt angekommen
                            state = page.evaluate(STATE)
                            self.assertEqual(state, {'hash': '#/firmen', 'modalHidden': True, 'listHidden': False}, round_)
                            self.assertTrue(page.locator('#leadRows tr', has_text='Zweite Fiktiv GmbH').is_visible())

                        # Gewöhnliches Schließen bleibt wie bisher: zurück zur Liste, „Zurück“ im Browser öffnet die Akte nicht wieder
                        page.locator('#leadRows tr', has_text='Erste Fiktiv GmbH').click()
                        page.locator('#lfAgreed').wait_for()
                        page.locator('#closeModal').click()
                        page.wait_for_function('() => location.hash === "#/firmen"')
                        page.wait_for_timeout(200)
                        self.assertEqual(page.evaluate(STATE), {'hash': '#/firmen', 'modalHidden': True, 'listHidden': False})
                        # … und „Vor“ öffnet sie wieder
                        page.go_forward()
                        page.locator('#lfAgreed').wait_for()
                        self.assertEqual(page.text_content('#modalTitle'), 'Erste Fiktiv GmbH')
                        self.assertEqual(errors, [])
                    finally:
                        browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
