"""Browserprüfung 2.0.0-dev87 (AP21, U6–U8): Suche → sichtbare, entfernbare Filter; vier Dimensionen; Angaben je Feld.

- Strg+K übersetzt „opt-in maschinenbau“ in zwei Filter. Enter wendet sie an, die Liste zeigt sie als Chips. Jeder Chip lässt sich
  per Tastatur entfernen, der Fokus wandert zum nächsten Chip bzw. ins Suchfeld, und die Adresse folgt.
- Akte: Einordnung in vier Dimensionen mit Begründung und Lücken; je Feld „Lizenz unklar“, Widerspruch und Ereignisdatum;
  ein feindlicher Wert aus einer Quelle erscheint nur als Text; 390 px ohne seitliches Scrollen.
Fiktive Firmen, keine Abrufe nach außen."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import AUDIT, launch, serve, settle, sync_playwright

from sales_tool.company_data import add_fact
from sales_tool.server import prepare_database

HOSTILE = '<img src=x onerror="window.__xss=1">Fiktivstadt'


def seed(db):
    prepare_database(db)
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.row_factory = sqlite3.Row
        ids = {}
        for name, perm, ind in (('Alpha Fiktiv GmbH', 'opt_in', 'Maschinenbau'), ('Beta Fiktiv KG', 'opt_in', 'Handel'),
                                ('Gamma Fiktiv AG', 'unbekannt', 'Maschinenbau')):
            ids[name] = conn.execute("INSERT INTO leads(company, website, permission, industry, stage, legal_name, city) VALUES (?,?,?,?,?,?,?)",
                                     (name, f'https://{name.split()[0].lower()}.example', perm, ind, 'qualifiziert', name, 'Musterstadt')).lastrowid
        a = ids['Alpha Fiktiv GmbH']
        add_fact(conn, a, 'legal_name', 'Alpha Fiktiv GmbH', 'impressum_html', 'https://alpha.example/impressum', 'Alpha Fiktiv GmbH, Musterweg 1',
                 status='bestaetigt', published_at='2026-02-01')
        add_fact(conn, a, 'city', HOSTILE, 'impressum_html', 'https://alpha.example/impressum', 'Sitz: ' + HOSTILE)
        conn.commit()
    return ids


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap21BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'e.sqlite3')
        self.ids = seed(self.db)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    @contextlib.contextmanager
    def opened(self, width=1280):
        with sync_playwright() as p:
            browser = launch(p)
            try:
                page = browser.new_page(viewport={'width': width, 'height': 900})
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                yield page
                self.assertEqual(errors, [], 'JavaScript-Fehler')
            finally:
                browser.close()

    def rows(self, page):
        return sorted(page.locator('#leadRows tr[data-lead] td:first-child b').all_inner_texts())

    def test_search_becomes_removable_filters(self):
        with self.opened() as page:
            page.goto(self.base + '/#/heute')
            settle(page)
            page.keyboard.press('Control+k')
            page.keyboard.type('opt-in maschinenbau')
            page.wait_for_function('() => document.querySelector("#gsResults [aria-selected=true]")?.textContent.includes("Firmenliste filtern")', timeout=5000)
            opt = page.text_content('#gsResults [aria-selected=true]')
            self.assertIn('Kontakterlaubnis Opt-in', opt)
            self.assertIn('Suche „maschinenbau“', opt)
            page.keyboard.press('Enter')
            settle(page)
            self.assertEqual(page.evaluate('currentView'), 'leads')
            self.assertEqual(self.rows(page), ['Alpha Fiktiv GmbH'])
            chips = page.locator('#leadFilterInfo .ui-chip').all_inner_texts()
            self.assertEqual(len(chips), 2, chips)
            self.assertIn('erlaubnis=opt_in', page.url)
            self.assertEqual(page.evaluate('document.activeElement.dataset.llChip'), 'suche', 'Fokus auf dem ersten Chip')
            # erster Chip (Suche) per Tastatur entfernen → Fokus auf den nächsten
            page.keyboard.press('Enter')
            self.assertEqual(self.rows(page), ['Alpha Fiktiv GmbH', 'Beta Fiktiv KG'])
            self.assertEqual(page.evaluate('document.activeElement.dataset.llChip'), 'erlaubnis:opt_in')
            self.assertEqual(page.get_attribute('#leadFilterInfo [data-ll-chip]', 'aria-label'), 'Filter Kontakterlaubnis: Opt-in dokumentiert entfernen')
            page.keyboard.press('Enter')
            self.assertEqual(len(self.rows(page)), 3)
            self.assertEqual(page.evaluate('document.activeElement.id'), 'leadSearch', 'ohne Chips: Fokus ins Suchfeld')
            self.assertNotIn('erlaubnis=', page.url)
            # Wörter in beliebiger Reihenfolge, auch über Branche
            page.fill('#leadSearch', 'maschinenbau gamma')
            self.assertEqual(self.rows(page), ['Gamma Fiktiv AG'])

    def test_dimensions_and_field_meta_in_file(self):
        a = self.ids['Alpha Fiktiv GmbH']
        with self.opened() as page:
            page.goto(self.base + f'/#/firmen/akte/{a}')
            settle(page)
            page.wait_for_selector('#lfDims')
            page.click('#lfDims summary')
            dims = page.locator('#lfDims .lf-dim > b').all_inner_texts()
            self.assertEqual(dims, ['Zielkunden-Fit', 'Signalrelevanz', 'Datenqualität', 'Kontaktierbarkeit'])
            self.assertIn('Lücken', page.inner_text('#lfDims'))
            self.assertIn('eigene Prüfung', page.inner_text('[data-lf-dim="signal"]'))
            page.click('#lfProof summary')
            name = page.locator('#lfProof [data-lf-field="legal_name"]')
            self.assertIn('Lizenz unklar', name.inner_text())
            name.locator('.lf-fund summary').click()
            self.assertIn('Ereignisdatum', name.inner_text())
            city = page.locator('#lfProof [data-lf-field="city"]')
            self.assertIn('Widerspruch', city.inner_text())
            self.assertIn(HOSTILE, city.inner_text(), 'feindlicher Wert erscheint als Text')
            self.assertIsNone(page.evaluate('window.__xss'))
            page.set_viewport_size({'width': 390, 'height': 844})
            report = page.evaluate(AUDIT)
            self.assertEqual(report['overflow'], 0, 'kein seitliches Scrollen bei 390 px')
            self.assertEqual(report['contrast'], [], report['contrast'][:5])


if __name__ == '__main__':
    unittest.main()
