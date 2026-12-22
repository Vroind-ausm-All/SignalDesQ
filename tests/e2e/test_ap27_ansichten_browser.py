"""Browserprüfung 2.0.0-dev106 (AP27/AP28): Kopf des Baukastens in jeder Ansicht und kurzer Weg zum Gespräch.

- Jede Ansicht hat genau eine sichtbare Hauptüberschrift, und sie steht im Kopf des Baukastens.
- In den umgebauten Ansichten beginnt der Arbeitsinhalt bei 1280 × 800 oberhalb von 300 px, bei 390 px läuft nichts seitlich über.
- Recherche & Berichte: ein Ort für Aufträge – ein Bericht steht dort genau einmal; Zeitplan mit Kurzstand, Formular zugeklappt.
- Bericht → Gespräch: zwei Klicks statt drei; bei einer gesperrten Firma gibt es den Knopf nicht.
- „Erste Schritte“ führt auch zur Suche; deaktivierte Knöpfe sehen anders aus als aktive.
Fiktive Firmen, keine Abrufe nach außen."""
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import VIEWS, launch, serve, settle, sync_playwright

from sales_tool.model import connect, init_db

REBUILT = ('finden/recherche', 'finden/url-recherche', 'finden/website-scoring', 'finden/kaufsignale', 'finden/import', 'firmen/datenpflege', 'firmen/pipeline')
SEEN = 'const seen = e => e.offsetParent !== null && e.getBoundingClientRect().height > 0, root = document.querySelector(".content:not(.hidden)");'
HEADS = '() => {' + SEEN + '''const h = [...root.querySelectorAll('h1')].filter(seen);
  return [h.length, h.filter(e => e.closest('.ui-head,[data-es-slot]')).length, h.map(e => e.textContent.trim()).join(' | ')]; }'''
WORK = '() => {' + SEEN + '''return Math.min(...[...root.querySelectorAll('input:not([type=hidden]),select,textarea,table,.btn,.panel,.pipeline-column')]
  .filter(seen).filter(e => !e.closest('.ui-head,.fd-an')).map(e => e.getBoundingClientRect().top)); }'''


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class ViewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'v.sqlite3'
        with connect(self.db) as conn:
            init_db(conn)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def open(self, page, path):
        page.goto(self.base + '/#/' + path)
        settle(page, 0.2)

    def lead(self, conn, name, **more):
        row = {'company': name, 'website': 'https://' + name.split()[0].lower() + '.example', 'stage': 'recherche', **more}
        return conn.execute(f"INSERT INTO leads({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values())).lastrowid

    def test_one_heading_per_view_and_work_on_top(self):
        with connect(self.db) as conn:
            for i in range(12):
                self.lead(conn, f'Beispiel{i} Fiktiv GmbH')
            conn.commit()
        with sync_playwright() as p:
            browser = launch(p)
            for width in (1280, 390):
                page = browser.new_page(viewport={'width': width, 'height': 800})
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                for path in (VIEWS if width == 1280 else REBUILT):
                    with self.subTest(ansicht=path, breite=width):
                        self.open(page, path)
                        n, in_head, text = page.evaluate(HEADS)
                        self.assertEqual((n, in_head), (1, 1), text)
                        if path in REBUILT:
                            self.assertLessEqual(page.evaluate('() => document.documentElement.scrollWidth - innerWidth'), 1)
                            if width == 1280:
                                self.assertLess(page.evaluate(WORK), 300)
                self.assertEqual(errors, [])
                page.close()
            browser.close()

    def test_jobs_have_one_place(self):
        with connect(self.db) as conn:
            lid = self.lead(conn, 'Kachelwerk Fiktiv GmbH')
            job = conn.execute("INSERT INTO research_jobs(kind,label,status,total) VALUES ('report','Firmen-Bericht: Kachelwerk Fiktiv GmbH','done',1)").lastrowid
            conn.execute("INSERT INTO research_tasks(job_id,task_key,kind,label,status) VALUES (?,?,'report','Kachelwerk Fiktiv GmbH','done')", (job, str(lid)))
            conn.execute("INSERT INTO company_reports(lead_id,status,steps_json,finished_at) VALUES (?,'fertig','{}',datetime('now'))", (lid,))
            conn.execute("INSERT INTO quick_scans(url,status) VALUES ('https://andere.example','done')")
            conn.commit()
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            self.open(page, 'finden/recherche')
            section = page.locator('#rcJobs').locator('xpath=ancestor::section[1]')
            section.locator('.jb-job').wait_for()
            text = section.inner_text()
            self.assertEqual(text.count('Kachelwerk Fiktiv GmbH'), 1, text)
            self.assertIn('andere.example', text)  # was keinen Hintergrund-Auftrag hat, bleibt sichtbar
            self.assertEqual(page.locator('#viewCenter h2', has_text='Aufträge').count(), 1)
            # Zeitplan: Kurzstand sichtbar, Formular erst nach zwei Aufklappern
            self.assertEqual(page.locator('#qJobsState').inner_text(), 'noch keine')
            self.assertFalse(page.locator('#qJobForm').is_visible())
            page.locator('#wiederkehrend > summary').click()
            page.locator('#qJobNew > summary').click()
            self.assertTrue(page.locator('#qJobForm').is_visible())
            # ohne Auswahl ist der Knopf aus – und sieht auch so aus
            bulk = page.locator('[data-rc-bulk="report"]')
            opacity = 'e => Number(getComputedStyle(e).opacity)'
            self.assertTrue(bulk.is_disabled())
            self.assertLess(bulk.evaluate(opacity), 0.6)
            page.locator('[data-rc-sel]').first.check()
            self.assertEqual(bulk.evaluate(opacity), 1)
            browser.close()

    def test_two_clicks_from_company_to_call_form(self):
        with connect(self.db) as conn:
            lid = self.lead(conn, 'Kachelwerk Fiktiv GmbH')
            locked = self.lead(conn, 'Sperrig Fiktiv GmbH', permission='nicht_kontaktieren')
            for i in (lid, locked):
                conn.execute("INSERT INTO company_reports(lead_id,status,steps_json,finished_at) VALUES (?,'fertig','{}',datetime('now'))", (i,))
            conn.commit()
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            clicks = []

            def click(sel):
                page.locator(sel).first.click()
                clicks.append(sel)
                settle(page, 0.2)

            row = f'#rcRows [data-report-open="{lid}"]'
            # bisheriger Weg (bleibt möglich): Bericht → Firma öffnen → Gespräch notieren
            self.open(page, 'finden/recherche')
            click(row)
            click(f'#rpBody .ui-head [data-rc-lead="{lid}"]')
            click('#lfHeadNext')
            self.assertTrue(page.locator('#activityForm').is_visible())
            self.assertEqual(len(clicks), 3)
            # neuer Weg: Bericht → Gespräch dokumentieren, Firma ist vorausgewählt
            clicks.clear()
            self.open(page, 'heute')
            self.open(page, 'finden/recherche')
            click(row)
            click('#rpBody .ui-head .btn-primary')
            form = page.locator('#wsCallForm')
            page.wait_for_function('id => document.querySelector("#wsCallForm [name=lead_id]").value === id', arg=str(lid))
            self.assertTrue(form.is_visible())
            self.assertEqual(len(clicks), 2)
            self.assertNotEqual(page.locator('#wsCallPermission').inner_text().strip(), '')  # Hinweis zur Kontakterlaubnis steht am Formular
            # Kontaktsperre: kein Knopf zum Gespräch
            self.open(page, 'finden/recherche')
            page.locator(f'#rcRows [data-report-open="{locked}"]').click()
            page.locator('#rpBody .ui-head h1', has_text='Sperrig').wait_for()
            self.assertEqual(page.locator('#rpBody [data-go-action]').count(), 0)
            browser.close()

    def test_first_steps_lead_to_the_search(self):
        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            self.open(page, 'heute')
            page.locator('#tdOnbList button', has_text='Firmen suchen').click()
            page.locator('#viewFinder').wait_for(state='visible')
            browser.close()


if __name__ == '__main__':
    unittest.main()
