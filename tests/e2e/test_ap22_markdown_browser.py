"""Browserprüfung AP22 (2.0.0-dev101): Der Recherchebericht entsteht im Browser (app.js, ``mdText``), alle anderen
Markdown-Ausgaben im Server (``sales_tool/mdsafe.py``). Beide müssen fremden Text gleich entschärfen: keine Tags, keine
Links, keine eingeschleusten Zeilen, keine zusätzliche Tabellenspalte. Geprüft wird in Chromium bei 1280 und 390 px mit
erfundenen Werten; die Seite fragt nur 127.0.0.1 an."""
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

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from sales_tool import mdsafe  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402

SAMPLES = [
    'Fiktiv <img src=x onerror="window.__xss=1"> [Mehr](javascript:alert(1)) ![b](javascript:alert(2))\n# Eingeschleust',
    'Zeile eins\r\n## Zwei\u2028- Drei\u2029> Vier\x0b\x0c\x85Fünf',
    'Pfad a\\b und [Klammer] und ](danach)',
    '<!-- Kommentar --> <script>alert(1)</script> </div> <?xml ?>',
    'Liebe <3 und a < b sowie 3<4',
    'Müller & Söhne GmbH',
    'Rabatt | 1,00 € | | Gesamt 1,00 €',
    '   ',
    '',
]


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap22MarkdownBrowserTests(unittest.TestCase):
    def test_browser_and_server_neutralise_alike(self):
        expected = [mdsafe.text(s) for s in SAMPLES] + [mdsafe.text(None)]
        for width in (1280, 390):
            with self.subTest(width=width), tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
                db = Path(tmp) / 'md.sqlite3'
                prepare_database(db)
                server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
                threading.Thread(target=server.serve_forever, daemon=True).start()
                try:
                    with sync_playwright() as playwright:
                        browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                        try:
                            page = browser.new_page(viewport={'width': width, 'height': 900})
                            errors, outside = [], []
                            page.on('pageerror', lambda exc: errors.append(str(exc)))
                            page.on('request', lambda r: outside.append(r.url) if '127.0.0.1' not in r.url else None)
                            page.goto(f'http://127.0.0.1:{server.server_port}/')
                            page.wait_for_function("typeof mdText === 'function'")
                            got = page.evaluate('(xs) => xs.map(x => mdText(x)).concat([mdText(undefined)])', SAMPLES)
                            self.assertEqual(got, expected, 'Browser und Server entschärfen unterschiedlich')
                            for value in got:
                                self.assertNotRegex(value, r'<[A-Za-z/!?]', 'Tag bleibt im Bericht')
                                self.assertNotRegex(value, r'(?<!\\)\]\(', 'Link bleibt im Bericht')
                                self.assertNotIn('\n', value)
                            self.assertIsNone(page.evaluate('window.__xss'), 'fremder Text wurde ausgeführt')
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [])
                        finally:
                            browser.close()
                finally:
                    server.shutdown()
                    server.server_close()


if __name__ == '__main__':
    unittest.main()
