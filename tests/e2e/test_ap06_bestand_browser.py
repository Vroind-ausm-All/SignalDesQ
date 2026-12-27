"""Browserprüfung 2.0.0-dev91 (AP06): Abdeckung und Abgleich unter Einstellungen → Datenquellen.

- „Abgleich starten“ läuft im Hintergrund; danach zeigt die Tabelle je Bundesland CRM, OSM, GLEIF und eindeutig Bekannte.
- Ohne Statistik: „nicht berechenbar“. Mit Statistik: „bekannt x von etwa y“ und Quelle, Lizenz, Stand der Datei.
- Konflikt „gleiche Domain, anderer Rechtsträger“ steht getrennt mit beiden Seiten; ein feindlicher Name erscheint nur als Text.
- Startseite ohne Fälliges und Firmenliste ohne Treffer zeigen den lokalen Bestand; 1280 und 390 px ohne seitliches Scrollen der Seite.
Fiktive Firmen, keine Abrufe nach außen."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import launch, serve, settle, sync_playwright

from sales_tool.research import catalog as cat
from sales_tool.research import jobs
from sales_tool.server import prepare_database

HOSTILE = 'Fiktiv Holz <img src=x onerror="window.__xss=1"> Verwaltungs GmbH'
LEVEL1 = ('LEI,Entity.LegalName,Entity.LegalAddress.City,Entity.LegalAddress.PostalCode,Entity.LegalAddress.Country,'
          'Entity.EntityStatus,Entity.RegistrationAuthority.RegistrationAuthorityEntityID,Registration.RegistrationStatus,Registration.LastUpdateDate\n'
          'APSECHSBROWSER0000XX,Fiktiv Metallbau GmbH,Stuttgart,70173,DE,ACTIVE,HRB 700001,ISSUED,2026-10-01T00:00:00Z\n'
          'APSECHSBROWSER0001XX,Fiktiv Spedition AG,Berlin,10115,DE,ACTIVE,HRB 123456,ISSUED,2026-10-01T00:00:00Z\n')


def lei_fix(text):
    """Prüfziffern der erfundenen LEIs einsetzen (ISO 17442)."""
    out = text
    for base in ('APSECHSBROWSER0000', 'APSECHSBROWSER0001'):
        check = 98 - int(''.join(str(int(c, 36)) for c in base + '00')) % 97
        out = out.replace(base + 'XX', f'{base}{check:02d}')
    return out


def seed(db, tmp):
    prepare_database(db)
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.execute("""INSERT INTO leads(company, website, zip, city, register_court, register_number)
                        VALUES ('Fiktiv Metallbau GmbH', 'https://metallbau.example', '70173', 'Stuttgart', 'Amtsgericht Stuttgart', 'HRB 700001')""")
        conn.execute("INSERT INTO leads(company, website, zip, city) VALUES ('Fiktiv Holz GmbH & Co. KG', 'https://holz.example', '70173', 'Stuttgart')")
        conn.executemany("INSERT INTO osm_places(osm_id, name, kind_key, kind, website, zip, city, import_id) VALUES (?,?,?,?,?,?,?,1)",
                         [('node/1', 'Fiktiv Metallbau', 'craft', 'metal_construction', 'metallbau.example', '70173', 'Stuttgart'),
                          ('node/2', HOSTILE, 'office', 'company', 'holz.example', '70173', 'Stuttgart'),
                          ('node/3', 'Fiktiv Spedition AG', 'office', 'logistics', '', '10115', 'Berlin')])
        conn.commit()
    path = Path(tmp) / 'l1.csv'
    path.write_text(lei_fix(LEVEL1), encoding='utf-8')
    res = cat.import_file(cat.catalog_path(db), path, 'golden', ('DE',), filename='l1.csv')
    assert res['status'] == 'fertig', res


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap06BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'e.sqlite3')
        seed(self.db, self.tmp.name)
        self.stat = Path(self.tmp.name) / 'statistik.csv'
        self.stat.write_text('Bundesland;Betriebe\nBaden-Württemberg;1.000\nBerlin;500\n', encoding='utf-8')
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        jobs.stop_workers(self.db)
        self.tmp.cleanup()

    def test_local_search_before_first_crm_entry(self):
        with contextlib.closing(sqlite3.connect(self.db)) as conn:
            conn.execute('DELETE FROM leads')
            conn.commit()
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = browser.new_page(viewport={'width': 1280, 'height': 850})
                page.goto(self.base + '/#/firmen')
                settle(page)
                page.locator('#leadRows [data-bestand-kurz]').wait_for()
                page.fill('#leadSearch', 'Spedition')
                hits = page.locator('#leadRows .bst-hits')
                hits.wait_for(timeout=5000)
                self.assertIn('Fiktiv Spedition AG', hits.inner_text())
                page.fill('#leadSearch', '')
                page.locator('#leadRows [data-bestand-kurz]').filter(has_text='3 Betriebe aus OpenStreetMap').wait_for()
                with contextlib.closing(sqlite3.connect(self.db)) as conn:
                    self.assertEqual(conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0], 0)
            finally:
                browser.close()

    def test_late_older_answer_keeps_polling(self):
        """dev110: Eine vor dem Start gestellte Abfrage, die erst danach eintrifft, schaltete das Nachladen ab – die Tabelle blieb leer."""
        with sync_playwright() as playwright:
            browser = launch(playwright)
            try:
                page = browser.new_page(viewport={'width': 1280, 'height': 900})
                page.goto(self.base + '/#/einstellungen')
                settle(page)
                page.locator('[data-settings-jump="datenquellen"]').click()
                page.locator('#bestandBox > summary').click()
                settle(page)
                page.evaluate('''() => { const echt = window.fetch; let n = 0;
                    window.fetch = async (...a) => { const r = await echt(...a);
                        if (/\\/abdeckung$/.test(String(a[0])) && n++ === 0) await new Promise(f => setTimeout(f, 700));
                        return r; };
                    window.refreshBestand(); }''')
                page.wait_for_timeout(150)
                page.click('#bstRun')
                page.wait_for_selector('[data-bst-land="08"]', timeout=20000)
            finally:
                browser.close()

    def test_coverage_conflicts_statistics_and_local_hits(self):
        with sync_playwright() as p:
            browser = launch(p)
            try:
                for width in (1280, 390):
                    page = browser.new_page(viewport={'width': width, 'height': 900})
                    errors, outside = [], []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.on('request', lambda r: outside.append(r.url) if not r.url.startswith('http://127.0.0.1') else None)
                    page.goto(self.base + '/#/einstellungen')
                    settle(page)
                    page.locator('[data-settings-jump="datenquellen"]').click()
                    page.locator('#bestandBox > summary').click()
                    if width == 1280:
                        page.wait_for_function('() => document.querySelector("#bstSummary").textContent.includes("Noch kein Abgleich")')
                        page.click('#bstRun')
                    page.wait_for_selector('[data-bst-land="08"]', timeout=20000)
                    row = page.inner_text('[data-bst-land="08"]')
                    self.assertIn('Baden-Württemberg', row)
                    if width == 1280:
                        self.assertIn('nicht berechenbar', row)
                        self.assertIn('Statistik nicht geladen', page.inner_text('#bstStatState'))
                        page.set_input_files('#bstStatForm [name=datei]', str(self.stat))
                        page.fill('#bstStatForm [name=quelle]', 'Erfundene Teststatistik')
                        page.fill('#bstStatForm [name=lizenz]', 'CC0')
                        page.fill('#bstStatForm [name=stand]', '31.12.2025')
                        page.click('#bstStatForm [type=submit]')
                        page.wait_for_function('() => document.querySelector("#bstStatState").textContent.includes("Erfundene Teststatistik")')
                    state = page.inner_text('#bstStatState')
                    for part in ('Erfundene Teststatistik', 'Lizenz CC0', 'Stand 31.12.2025'):
                        self.assertIn(part, state)
                    self.assertIn('bekannt 3 von etwa 1.000 Betrieben laut Statistik', page.inner_text('[data-bst-land="08"]'))
                    conflict = page.locator('#bstLinks .bst-konflikt').first
                    conflict.wait_for()
                    text = conflict.inner_text()
                    self.assertIn('anderer Rechtsträger', text)
                    self.assertIn('Fiktiv Holz GmbH & Co. KG', text)
                    self.assertIn('<img src=x', text)  # nur als Text
                    self.assertIsNone(page.evaluate('window.__xss'))
                    over = page.evaluate('() => document.documentElement.scrollWidth - document.documentElement.clientWidth')
                    self.assertLessEqual(over, 0, f'kein seitliches Scrollen bei {width} px')
                    if width == 1280:
                        page.goto(self.base + '/#/firmen')
                        settle(page)
                        page.fill('#leadSearch', 'Spedition')
                        hits = page.locator('[data-bestand-suche] .bst-hits')
                        hits.wait_for(timeout=10000)
                        self.assertIn('Fiktiv Spedition AG', hits.inner_text())
                        self.assertIn('OpenStreetMap', hits.inner_text())
                        page.goto(self.base + '/#/heute')
                        settle(page)
                        kurz = page.locator('.td-focus-empty [data-bestand-kurz]')
                        page.wait_for_function('() => (document.querySelector(".td-focus-empty [data-bestand-kurz]")?.textContent || "").includes("lokalen Bestand")', timeout=10000)
                        self.assertIn('3 Betriebe aus OpenStreetMap', kurz.inner_text())
                        self.assertIn('2 Firmen im GLEIF-Katalog', kurz.inner_text())
                        with contextlib.closing(sqlite3.connect(self.db)) as conn:
                            self.assertEqual(conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0], 2, 'nichts angelegt')
                    self.assertEqual(errors, [], 'JavaScript-Fehler')
                    self.assertEqual(outside, [], 'keine Abrufe nach außen')
                    page.close()
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
