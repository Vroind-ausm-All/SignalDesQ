"""Browserprüfung 2.0.0-dev93 (AP08): Stichprobe und Kosten je geprüftem Kontakt unter Finden → Import.

- Vor jeder Prüfung zeigt die Kennzahl Zähler (Domains, Abrufe, Laufzeit) und den Nenner 0 – „noch nicht berechenbar“.
- Eine Stichprobe „Personen mit Funktion“ ziehen, Funde mit Quelle und Fundstelle sehen, als richtig/falsch/unklar beurteilen:
  Präzision und Nenner der Kennzahl ändern sich sofort; danach steht ein Wert je geprüftem Kontakt da.
- Gesperrte Firmen erscheinen nicht. 1280 und 390 px ohne seitliches Scrollen der Seite, keine Abrufe nach außen.
Fiktive Firmen; der Breitenlauf läuft vor dem Test gegen eine Attrappe im selben Prozess."""
import contextlib
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_ap16_ux_browser import launch, serve, settle, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_ap07_impressum_breite import FakeWeb, domain  # noqa: E402

from sales_tool import imprint, imprint_batch as ib  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import budget, pagecache  # noqa: E402
from sales_tool.research import settings as rsettings  # noqa: E402
from sales_tool.research.fetchers import http as http_fetcher  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402

N = 40


def seed(db):
    """Breitenlauf über 40 erfundene Domains ohne CRM-Firma: Personen stehen mit Löschfrist am Eintrag."""
    prepare_database(db)
    budget.reset_usage()
    rsettings.reset()
    pagecache.clear()
    web = FakeWeb()
    with contextlib.closing(connect(db)) as conn:
        run = ib.create_wide_run(conn, {'quelle': 'liste', 'domains': '\n'.join(domain(i) for i in range(N)), 'parallel': 1}, db, start=False)
    with mock.patch.object(http_fetcher, 'fetch', web.fetch), mock.patch.object(imprint, 'SLEEP', lambda s: None), \
            mock.patch.object(ib, 'WAIT', lambda s: None), mock.patch.object(ib, 'GATE', ib.HostGate()):
        ib._run(db, run['id'])
    with contextlib.closing(connect(db)) as conn:  # nach dem Lauf gesperrt: darf in keiner Stichprobe auftauchen
        add_suppression(conn, 'domain', domain(10), 'Widerspruch (Test)')
        conn.commit()


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap08BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'e.sqlite3')
        seed(self.db)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        rsettings.reset()
        budget.reset_usage()
        pagecache.clear()
        self.tmp.cleanup()

    def test_sample_review_updates_cost_per_checked_contact(self):
        with sync_playwright() as p:
            browser = launch(p)
            try:
                for width in (1280, 390):
                    page = browser.new_page(viewport={'width': width, 'height': 900})
                    errors, outside = [], []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.on('request', lambda r: outside.append(r.url) if not r.url.startswith('http://127.0.0.1') else None)
                    page.goto(self.base + '/#/finden/import')
                    settle(page)
                    page.locator('#spKennzahl [data-sp-zaehler]').wait_for()
                    self.assertIn(f'{N} Domains', page.inner_text('[data-sp-zaehler]'))
                    if width == 1280:
                        self.assertIn('0 geprüfte Kontakte', page.inner_text('[data-sp-nenner]'))
                        self.assertIn('noch nicht berechenbar', page.inner_text('[data-sp-je-kontakt]'))
                        page.select_option('#spForm [name=art]', 'personen')
                        page.click('#spDraw')
                        page.locator('#spSample .sp-item').first.wait_for()
                        items = page.locator('#spSample .sp-item')
                        self.assertEqual(items.count(), 20)
                        text = page.inner_text('#spSample')
                        self.assertNotIn(domain(10), text, 'gesperrte Firma nicht in der Stichprobe')
                        self.assertIn('Geschäftsführer', text)
                        self.assertGreater(page.locator('#spSample a[href^="https://"]').count(), 0, 'Quelle verlinkt')
                        for n in range(4):
                            verdict = 'falsch' if n == 3 else 'richtig'
                            page.locator('#spSample .sp-item').nth(n).locator(f'[data-sp-verdict="{verdict}"]').click()
                            page.wait_for_function('n => document.querySelectorAll("#spSample .sp-done").length === n', arg=n + 1)
                        self.assertIn('75 %', page.inner_text('[data-sp-metrics]'))
                        page.wait_for_function('() => document.querySelector("[data-sp-nenner]").textContent.includes("3 geprüfte Kontakte")')
                        self.assertIn('Abrufe', page.inner_text('[data-sp-je-kontakt]'))
                        self.assertNotIn('noch nicht berechenbar', page.inner_text('[data-sp-je-kontakt]'))
                        self.assertIn('3 von 4 beurteilt', page.inner_text('[data-sp-praezision="personen"]'))
                    else:
                        self.assertIn('3 geprüfte Kontakte', page.inner_text('[data-sp-nenner]'))
                        page.locator('#spList [data-sp-open]').first.click()
                        page.locator('#spSample .sp-done').first.wait_for()
                    with contextlib.closing(sqlite3.connect(self.db)) as conn:
                        self.assertEqual(conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0, 'Stichprobe legt keine Kontakte an')
                    over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                    self.assertLessEqual(over, 0, f'kein seitliches Scrollen bei {width} px')
                    self.assertEqual(errors, [], 'JavaScript-Fehler')
                    self.assertEqual(outside, [], 'keine Abrufe nach außen')
                    page.close()
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
