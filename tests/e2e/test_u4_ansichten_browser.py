"""Browserprüfung 2.0.0-dev102 (U4): fünf Arbeitsansichten.

- Arbeitsplatz (#/finden/arbeitsplatz): Schritte je Firma, Teilfehler zuerst, Filter nach Zustand, Kontaktsperre sichtbar.
- Signalverlauf (#/finden/signalverlauf): Trend je Firma, Monatsverlauf auch als Tabelle für Bildschirmleser.
- Karte (#/finden/karte): Orte als SVG-Punkte, per Tastatur wählbar (Tab, Enter), Liste der Firmen am Ort, ohne Abruf von Kartenkacheln.
- Listen (#/firmen/listen): Liste anlegen, aus der Schnellansicht „Zur Liste“, Adresse ?liste=ID übersteht das Neuladen, Entfernen.
- Kennzahlen (#/angebote/kennzahlen): Zähler und Nenner, „keine Basis“ statt 0 %.
- 390 px ohne seitliches Scrollen; feindliche Firmennamen erscheinen nur als Text.
Fiktive Firmen, keine Abrufe nach außen."""
import contextlib
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import AUDIT, launch, serve, settle, sync_playwright

VISIBLE = '() => document.querySelector(".content:not(.hidden)").id'


def visible_view(page):
    return page.evaluate(VISIBLE)

from sales_tool.research import jobs
from sales_tool.server import prepare_database

HOSTILE = '<img src=x onerror="window.__xss=1">Fiktiv'


def seed(db):
    prepare_database(db)
    today = dt.date.today()
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.row_factory = sqlite3.Row
        ids = {}
        for name, extra in (('Alpha Fiktiv GmbH', {'stage': 'qualifiziert', 'zip': '70173', 'city': 'Stuttgart'}),
                            ('Beta Fiktiv KG', {'stage': 'gewonnen', 'city': 'Hamburg'}),
                            ('Gamma Fiktiv AG', {'stage': 'gesperrt', 'permission': 'nicht_kontaktieren', 'zip': '70173'}),
                            (HOSTILE, {'stage': 'recherche', 'city': 'Köln'}),
                            ('Ohne Ort Fiktiv GmbH', {'stage': 'verloren'})):
            cols = {'company': name, 'website': 'https://' + str(len(ids)) + '.example', **extra}
            ids[name] = conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        a, g, h = ids['Alpha Fiktiv GmbH'], ids['Gamma Fiktiv AG'], ids[HOSTILE]
        jid = jobs.submit(conn, 'lead_imprint', 'Impressum', [
            {'key': f'a{a}', 'kind': 'lead_imprint', 'label': 'Impressum Alpha', 'payload': {'lead_id': a}},
            {'key': f'b{a}', 'kind': 'lead_imprint', 'label': 'Startseite Alpha', 'payload': {'lead_id': a}},
            {'key': f'g{g}', 'kind': 'lead_imprint', 'label': 'Impressum Gamma', 'payload': {'lead_id': g}},
            {'key': f'h{h}', 'kind': 'lead_imprint', 'label': 'Impressum Feind', 'payload': {'lead_id': h}}], start=False)[0]['id']
        conn.execute("UPDATE research_tasks SET status='failed', last_error='HTTP 403' WHERE job_id=? AND task_key=?", (jid, f'a{a}'))
        conn.execute("UPDATE research_tasks SET status='done' WHERE job_id=? AND task_key<>?", (jid, f'a{a}'))
        jobs._refresh(conn, jid)  # Zähler wie nach einem echten Lauf
        for lid, days, pol in ((a, 5, 'pro'), (a, 30, 'pro'), (a, 60, 'contra'), (a, 150, 'pro'), (h, 12, 'pro')):
            when = (today - dt.timedelta(days=days)).isoformat()
            conn.execute("""INSERT INTO buying_signals(lead_id, kind, category, title, polarity, status, published_at, found_at, evidence)
                            VALUES (?, 'job', 'personal', ?, ?, 'ungeprueft', ?, ?, 'Wir suchen Verstärkung')""", (lid, f'Stelle vor {days} Tagen', pol, when, when))
        conn.commit()
    return ids


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class U4BrowserTests(unittest.TestCase):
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
                errors, outside = [], []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('request', lambda r: outside.append(r.url) if not r.url.startswith(self.base) and not r.url.startswith('data:') else None)
                yield page
                self.assertEqual(errors, [], 'JavaScript-Fehler')
                self.assertEqual(outside, [], 'keine Abrufe nach außen (keine Kartenkacheln)')
                self.assertIsNone(page.evaluate('window.__xss'), 'feindlicher Name nur als Text')
            finally:
                browser.close()

    def audit(self, page):
        res = page.evaluate(AUDIT)
        self.assertLessEqual(res['overflow'], 0, 'kein seitliches Scrollen')
        self.assertEqual(res['small'], [], 'Schrift ab 11 px')
        self.assertEqual(res['contrast'], [], 'Kontrast')

    def test_workbench_signals_map_kpis(self):
        with self.opened() as page:
            page.goto(self.base + '/#/finden/arbeitsplatz')
            settle(page)
            page.wait_for_selector('#wbBody .wb-company')
            self.assertEqual(page.text_content('#sectionBreadcrumb'), 'Arbeitsplatz')
            self.assertEqual(page.evaluate('() => document.getElementById("fdAnBar").closest(".content").id'), 'viewWorkbench')
            self.assertEqual(page.get_attribute('#fdAnBar .ui-tab.is-active', 'data-area-view'), 'workbench')
            first = page.locator('#wbBody .wb-company').first
            self.assertIn('Alpha Fiktiv GmbH', first.inner_text())
            self.assertIn('Teilfehler', first.inner_text(), 'Teilfehler stehen oben')
            gamma = page.locator('#wbBody .wb-company', has_text='Gamma Fiktiv AG')
            self.assertIn('gesperrt', gamma.inner_text())
            page.locator('#wbTabs [data-wb-state="teilfehler"]').click()
            self.assertEqual(page.locator('#wbBody .wb-company').count(), 1)
            self.assertEqual(page.get_attribute('#wbTabs [data-wb-state="teilfehler"]', 'aria-pressed'), 'true')
            first.locator('summary').click()
            self.assertIn('HTTP 403', first.inner_text())
            self.assertEqual(visible_view(page), 'viewWorkbench', 'Aufklappen öffnet nicht die Akte')
            self.assertTrue(page.locator('#wbRetryAll').is_enabled())
            self.audit(page)

            page.locator('#fdAnBar [data-area-view="signalmonitor"]').click()
            page.wait_for_function('() => location.hash === "#/finden/signalverlauf"')
            page.wait_for_selector('#smBody .sm-row')
            row = page.locator('#smBody .sm-row', has_text='Alpha Fiktiv GmbH')
            self.assertIn('3 Pro · 1 Gegen', row.inner_text())
            self.assertEqual(page.locator('#smBody .ui-sr table tr').count(), 13, 'Monatsverlauf als Tabelle (12 Monate + Kopf)')
            self.assertGreater(page.evaluate('() => [...document.querySelectorAll("#smBody .sm-bar")].filter(b => parseFloat(b.style.height) > 0).length'), 0)
            self.audit(page)

            page.goto(self.base + '/#/finden/karte')
            settle(page)
            page.wait_for_selector('#geoBody .geo-pt')
            self.assertEqual(page.text_content('#sectionBreadcrumb'), 'Karte')
            self.assertIn('ohne PLZ oder Ort', page.text_content('#geoInfo'))
            stuttgart = page.locator('#geoBody .geo-pt[aria-label^="Stuttgart"]')
            self.assertIn('2 Firmen', stuttgart.get_attribute('aria-label'))
            stuttgart.focus()
            page.keyboard.press('Enter')
            page.wait_for_selector('#geoBody .geo-list li')
            self.assertEqual(page.get_attribute('#geoBody .geo-pt[aria-label^="Stuttgart"]', 'aria-pressed'), 'true')
            self.assertEqual(page.evaluate('() => document.activeElement.getAttribute("aria-label")').split(':')[0], 'Stuttgart', 'Fokus bleibt am Punkt')
            self.assertEqual(page.locator('#geoBody .geo-list li').count(), 2)
            page.select_option('#geoStage', 'gesperrt')
            self.assertIn('1 von 5 Firmen', page.text_content('#geoInfo'))
            self.audit(page)

            page.goto(self.base + '/#/angebote/kennzahlen')
            settle(page)
            page.wait_for_selector('#kzBody .kz-card')
            self.assertEqual(page.text_content('#sectionBreadcrumb'), 'Kennzahlen')
            won = page.locator('#kzBody .kz-card', has_text='Gewonnen')
            self.assertIn('50 %', won.inner_text())
            self.assertIn('1 von 2', won.inner_text())
            self.assertIn('keine Basis', page.inner_text('#kzBody'))
            self.audit(page)

    def test_lists_flow_and_phone_width(self):
        with self.opened() as page:
            page.goto(self.base + '/#/firmen/listen')
            settle(page)
            page.wait_for_selector('#wlDetail .ui-empty, #wlDetail [class*="state"]')
            self.assertEqual(page.text_content('#sectionBreadcrumb'), 'Listen')
            page.fill('#wlNewForm input[name="name"]', 'Messe März')
            page.locator('#wlNewForm button[type="submit"]').click()
            page.wait_for_selector('#wlNav [data-wl-pick]')
            lid = page.get_attribute('#wlNav [data-wl-pick]', 'data-wl-pick')
            page.wait_for_function(f'() => location.hash === "#/firmen/listen?liste={lid}"')
            page.fill('#wlAdd', 'Alpha Fiktiv GmbH')
            page.locator('#wlAddForm button[type="submit"]').click()
            page.wait_for_selector('#wlDetail .wl-table .ui-row')

            # aus der Schnellansicht der Firmenliste „Zur Liste“
            page.goto(self.base + '/#/firmen')
            settle(page)
            page.locator(f'#leadRows tr[data-lead="{self.ids[HOSTILE]}"]').focus()
            page.keyboard.press(' ')
            page.wait_for_selector('#leadPeek [data-wl-add]')
            page.locator('#leadPeek [data-wl-add]').click()
            page.wait_for_selector('.wl-pop [data-wl-into]')
            self.assertEqual(page.evaluate('() => document.activeElement.dataset.wlInto'), lid, 'Fokus im Auswahlfeld')
            page.keyboard.press('Escape')
            page.wait_for_selector('.wl-pop', state='detached')
            self.assertEqual(page.evaluate('() => document.activeElement.dataset.wlAdd'), str(self.ids[HOSTILE]), 'Fokus zurück am Knopf')
            page.locator('#leadPeek [data-wl-add]').click()
            page.locator(f'.wl-pop [data-wl-into="{lid}"]').click()
            page.wait_for_selector('.toast, #toast', state='attached')

            # Adresse übersteht das Neuladen; der feindliche Name steht als Text in der Liste
            page.goto(self.base + f'/#/firmen/listen?liste={lid}')
            settle(page)
            page.wait_for_function('() => document.querySelectorAll("#wlDetail .wl-table .ui-row").length === 2')
            self.assertIn(HOSTILE, page.inner_text('#wlDetail'))
            page.locator(f'#wlDetail [data-wl-remove="{self.ids["Alpha Fiktiv GmbH"]}"]').click()
            page.wait_for_function('() => document.querySelectorAll("#wlDetail .wl-table .ui-row").length === 1')
            self.audit(page)

            page.set_viewport_size({'width': 390, 'height': 844})
            for hash_, sel in (('#/firmen/listen?liste=' + lid, '#wlDetail .wl-table .ui-row'), ('#/finden/arbeitsplatz', '#wbBody .wb-company'),
                               ('#/finden/signalverlauf', '#smBody .sm-row'), ('#/finden/karte', '#geoBody .geo-pt'), ('#/angebote/kennzahlen', '#kzBody .kz-card')):
                page.goto(self.base + '/' + hash_)
                settle(page)
                page.wait_for_selector(sel)
                self.assertFalse(page.evaluate('() => document.documentElement.scrollWidth > document.documentElement.clientWidth'), hash_)


if __name__ == '__main__':
    unittest.main()
