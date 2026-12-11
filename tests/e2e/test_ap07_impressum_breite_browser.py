"""Browserprüfung 2.0.0-dev92 (AP07): Impressum in der Breite unter Finden → Import.

- Breitenlauf aus dem eigenen Bestand starten: Ist das Tagesbudget aufgebraucht, steht der Lauf auf „wartet auf das
  Tagesbudget“ statt auf Fehler; mit neuem Budget läuft er nach „Fortsetzen“ zu Ende.
- Zur CRM-Firma steht „als Kandidat(en) abgelegt“, zu Domains ohne CRM-Firma die Löschfrist der Personen; kein CRM-Kontakt
  entsteht ohne Prüfung. Die gesperrte Firma wird nicht abgerufen.
- Große Liste als CSV: Einträge seitenweise („Nächste 200“). 1280 und 390 px ohne seitliches Scrollen der Seite.
Fiktive Firmen, Abrufe nur gegen eine Attrappe im selben Prozess, keine Abrufe nach außen."""
import contextlib
import datetime as dt
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from test_ap16_ux_browser import launch, serve, settle, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_ap07_impressum_breite import NAMES, FakeWeb, domain  # noqa: E402

from sales_tool import imprint, imprint_batch as ib  # noqa: E402
from sales_tool.research import budget, pagecache  # noqa: E402
from sales_tool.research import settings as rsettings  # noqa: E402
from sales_tool.research.fetchers import http as http_fetcher  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402


def seed(db):
    prepare_database(db)
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.execute("INSERT INTO leads(company, website, stage, permission) VALUES ('CRM Fiktiv Fünf', ?, 'recherche', 'unbekannt')",
                     (f'https://{domain(5)}',))
        conn.execute("INSERT INTO leads(company, website, stage, permission) VALUES ('Gesperrt Fiktiv', ?, 'recherche', 'nicht_kontaktieren')",
                     (f'https://{domain(6)}',))
        conn.executemany("INSERT INTO osm_places(osm_id, name, kind_key, kind, website, import_id) VALUES (?,?,?,?,?,1)",
                         [(f'node/{i}', f'OSM Fiktiv {i}', 'office', 'company', f'https://{domain(i)}') for i in (8, 9)])
        # Tagesbudget heute schon aufgebraucht (200 Seiten): der Lauf wartet statt zu scheitern
        conn.execute("INSERT OR REPLACE INTO app_settings(key, value_json) VALUES ('research_usage', ?)",
                     (json.dumps({'day': dt.date.today().isoformat(), 'pages': 200, 'bytes': 0}),))
        conn.commit()


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap07BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'e.sqlite3')
        budget.reset_usage()
        rsettings.reset()
        pagecache.clear()
        seed(self.db)
        from sales_tool.model import connect
        with contextlib.closing(connect(self.db)) as conn:
            rsettings.save(conn, {'daily_pages': 200})
            conn.commit()
        self.web = FakeWeb()
        self.patches = [mock.patch.object(http_fetcher, 'fetch', self.web.fetch), mock.patch.object(imprint, 'SLEEP', lambda s: None),
                        mock.patch.object(ib, 'WAIT', lambda s: None)]
        for p in self.patches:
            p.start()
        self.csv = Path(self.tmp.name) / 'liste.csv'
        self.csv.write_text('website;firma\n' + ''.join(f'{domain(i)};Liste Fiktiv {i}\n' for i in range(100, 350)), encoding='utf-8')
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        for (_db, _rid), t in list(ib._RUNNERS.items()):
            t.join(30)
        ib._RUNNERS.clear()
        for p in reversed(self.patches):
            p.stop()
        rsettings.reset()
        budget.reset_usage()
        pagecache.clear()
        self.tmp.cleanup()

    def open_import(self, page):
        page.goto(self.base + '/#/finden/import')
        settle(page)
        page.locator('#dcWideForm').wait_for()

    def test_wide_run_waits_for_budget_and_keeps_persons_as_candidates(self):
        with sync_playwright() as p:
            browser = launch(p)
            try:
                for width in (1280, 390):
                    page = browser.new_page(viewport={'width': width, 'height': 900})
                    errors, outside = [], []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.on('request', lambda r: outside.append(r.url) if not r.url.startswith('http://127.0.0.1') else None)
                    self.open_import(page)
                    if width == 1280:
                        page.click('#dcWideStart')
                        page.wait_for_function('() => document.querySelector("#dcProgress").textContent.includes("wartet auf das Tagesbudget")',
                                               timeout=20000)
                        self.assertIn('Tagesbudget 200 von 200 Seiten', page.inner_text('#dcProgress'))
                        self.assertEqual(self.web.calls, [], 'bei aufgebrauchtem Tagesbudget kein Abruf')
                        with contextlib.closing(sqlite3.connect(self.db)) as conn:  # nächster Tag: Budget wieder frei
                            conn.execute("DELETE FROM app_settings WHERE key='research_usage'")
                            conn.commit()
                        budget.reset_usage()
                        page.click('#dcRunActions [data-dc-ctl="resume"]')
                        page.wait_for_function('() => document.querySelector("#dcProgress").textContent.includes("fertig")', timeout=30000)
                    else:
                        page.locator('#dcRuns [data-dc-run]').first.click()
                        page.wait_for_function('() => document.querySelector("#dcProgress").textContent.includes("fertig")', timeout=30000)
                    self.assertIn('Breite', page.inner_text('#dcRuns'))
                    crm = page.locator('.dc-item', has_text=domain(5))
                    self.assertIn('1 Person(en) als Kandidat(en) bei der Firma abgelegt', crm.inner_text())
                    other = page.locator('.dc-item', has_text=domain(8))
                    self.assertIn(NAMES[8 % 7], other.inner_text())
                    self.assertIn('Wird ohne Übernahme gelöscht am', other.inner_text())
                    self.assertIn('als Kandidaten zur Prüfung ablegen', other.inner_text())
                    self.assertIn('Gesperrt', page.locator('.dc-item', has_text=domain(6)).inner_text())
                    self.assertNotIn(domain(6), {h for h, _ in self.web.calls}, 'gesperrte Firma nicht abgerufen')
                    with contextlib.closing(sqlite3.connect(self.db)) as conn:
                        self.assertEqual(conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0, 'kein CRM-Kontakt ohne Prüfung')
                        self.assertEqual(conn.execute('SELECT COUNT(*) FROM contact_candidates').fetchone()[0], 1)
                    over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                    self.assertLessEqual(over, 0, f'kein seitliches Scrollen bei {width} px')
                    self.assertEqual(errors, [], 'JavaScript-Fehler')
                    self.assertEqual(outside, [], 'keine Abrufe nach außen')
                    page.close()
            finally:
                browser.close()

    def test_large_list_is_paged(self):
        with sync_playwright() as p:
            browser = launch(p)
            try:
                page = browser.new_page(viewport={'width': 1280, 'height': 900})
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                self.open_import(page)
                page.check('#dcWideForm [name=quelle][value=liste]')
                page.set_input_files('#dcWideCsv', str(self.csv))
                page.click('#dcWideStart')
                page.wait_for_function('() => document.querySelector("#dcProgress").textContent.includes("/250")', timeout=20000)
                self.assertEqual(page.locator('#dcItems .dc-item').count(), 200)
                self.assertIn('Einträge 1–200 von 250', page.inner_text('#dcPager'))
                page.click('#dcPager [data-dc-page="200"]')
                page.wait_for_function('() => document.querySelector("#dcPager").textContent.includes("Einträge 201–250")')
                self.assertEqual(page.locator('#dcItems .dc-item').count(), 50)
                self.assertIn(domain(349), page.inner_text('#dcItems'))
                self.assertEqual(errors, [], 'JavaScript-Fehler')
                page.close()
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
