"""Browserprüfung 2.0.0-dev109: Symbole werden wirklich gezeichnet, Knöpfe nur mit Symbol sind beschriftet, nichts läuft über den Rand."""
import sys
import tempfile
import unittest
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'tests' / 'e2e'), str(ROOT / 'tools' / 'pilot')]

import uebungsdaten as daten  # noqa: E402

ADRESSEN = ['heute', 'finden/sichten', 'finden/recherche', 'firmen', 'firmen/kontakte', 'firmen/vergleich', 'firmen/listen', 'angebote', 'abrechnen', 'einstellungen']
SICHTBAR = '''() => [...document.querySelectorAll('svg.ui-ic, svg.ui-bild')].filter(e => e.getClientRects().length && e.checkVisibility())'''


@unittest.skipUnless(sync_playwright, 'Playwright nicht installiert')
class SymbolBrowserTests(unittest.TestCase):
    def run_page(self, check, **viewport):
        from test_ap16_ux_browser import launch, serve
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 's.sqlite3'
            daten.anlegen(db)
            server, base = serve(db)
            try:
                with sync_playwright() as p:
                    browser = launch(p)
                    page = browser.new_page(viewport=viewport)
                    check(page, base)
                    browser.close()
            finally:
                server.shutdown()
                server.server_close()

    def test_symbols_are_drawn_and_icon_buttons_named(self):
        from test_ap16_ux_browser import settle

        def check(page, base):
            for adresse in ADRESSEN:
                with self.subTest(ansicht=adresse):
                    page.goto(f'{base}/#/{adresse}')
                    settle(page, 0.3)
                    leer = page.evaluate(f"() => ({SICHTBAR})().filter(e => {{ const b = e.querySelector('use').getBBox(); return !(b.width > 0 || b.height > 0); }}).map(e => e.innerHTML)")
                    self.assertEqual(leer, [])
                    self.assertGreaterEqual(page.evaluate(f'() => ({SICHTBAR})().length'), 9, 'Navigation, Glocke und Suche haben Symbole')
                    stumm = page.evaluate('''() => [...document.querySelectorAll('button, a')].filter(e => e.querySelector('.ui-ic') && e.checkVisibility()
                        && !e.innerText.trim() && !e.getAttribute('aria-label') && !e.title).map(e => e.outerHTML.slice(0, 160))''')
                    self.assertEqual(stumm, [])
        self.run_page(check, width=1280, height=800)

    def test_empty_views_and_rows_stay_inside_their_frame(self):
        from test_ap16_ux_browser import settle

        def check(page, base):
            for breite in (1280, 1000, 390):
                page.set_viewport_size({'width': breite, 'height': 844})
                for adresse in ('heute', 'firmen', 'firmen/kontakte', 'angebote', 'firmen/listen'):
                    with self.subTest(ansicht=adresse, breite=breite):
                        page.goto(f'{base}/#/{adresse}')
                        settle(page, 0.3)
                        if adresse == 'firmen/kontakte':
                            page.click('[data-ct-tab=kandidaten]')
                        ueber = page.evaluate('''() => [...document.querySelectorAll('.ui-row, .ui-empty, .ui-state')].filter(e => e.checkVisibility() && e.getClientRects().length).flatMap(e => {
                            const r = e.getBoundingClientRect();
                            return [...e.querySelectorAll('*')].filter(k => k.getClientRects().length && !k.closest('svg')).filter(k => k.getBoundingClientRect().bottom > r.bottom + 1.5)
                              .map(k => k.outerHTML.slice(0, 120)); }).slice(0, 3)''')
                        self.assertEqual(ueber, [])
            # Zähler am Reiter „Analysen“ (erscheint nach dem Laden der Recherche): Text und Fläche müssen sich unterscheiden
            page.set_viewport_size({'width': 1280, 'height': 844})
            page.goto(f'{base}/#/{ADRESSEN[2]}')
            page.locator('.area-tab .nav-new').first.wait_for()
            verhaeltnis = page.evaluate('''() => { const c = getComputedStyle(document.querySelector('.area-tab .nav-new'));
                const cv = document.createElement('canvas').getContext('2d', {willReadFrequently: true});
                const l = f => { cv.fillStyle = f; cv.fillRect(0, 0, 1, 1); const [r, g, b] = [...cv.getImageData(0, 0, 1, 1).data].map(v => { v /= 255; return v <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4; });
                  return .2126 * r + .7152 * g + .0722 * b; };
                const a = l(c.color), b = l(c.backgroundColor); return (Math.max(a, b) + .05) / (Math.min(a, b) + .05); }''')
            self.assertGreaterEqual(verhaeltnis, 4.5)
        self.run_page(check, width=1280, height=844)


if __name__ == '__main__':
    unittest.main()
