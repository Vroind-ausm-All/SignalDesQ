"""Browserprüfung 2.0.0-dev108: Die Ansicht „Heute“ füllt sich auch dann, wenn die Skripte langsam laden.

Vorher stand uikit.js (uiCount) weit hinter today.js. Kam die Antwort des Servers vor dem Skript an, blieb „Systemstatus“ dauerhaft leer.
"""
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from sales_tool.model import connect, init_db
from sales_tool.server import make_handler


@unittest.skipUnless(sync_playwright, 'Playwright nicht installiert')
class LadereihenfolgeTests(unittest.TestCase):
    def test_today_is_complete_with_slow_helper_script(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'l.sqlite3'
            with connect(db) as conn:
                init_db(conn)
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                with sync_playwright() as p:
                    browser = p.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    page = browser.new_page(viewport={'width': 1280, 'height': 800})
                    status = {'items': [{'key': 'crm', 'label': 'Firmen', 'ok': True, 'detail': 'bereit'},
                                        {'key': 'ai', 'label': 'Lokale KI', 'ok': False, 'detail': 'aus'}], 'ai_online': False, 'browser': True}
                    page.route('**/api/system/capabilities', lambda r: r.fulfill(status=200, content_type='application/json', body=json.dumps(status)))
                    held = []
                    page.route('**/uikit.js', lambda r: held.append(r))  # Skript zurückhalten, bis die Antwort des Servers längst da wäre
                    page.goto(f'http://127.0.0.1:{server.server_port}/#/heute', wait_until='commit')
                    page.wait_for_timeout(1500)
                    held[0].continue_()
                    page.wait_for_load_state('networkidle')
                    self.assertEqual(page.text_content('#tdStatusSummary'), '1 Funktion eingeschränkt')
                    self.assertNotIn('uiCount', page.text_content('#tdStatus'))
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
