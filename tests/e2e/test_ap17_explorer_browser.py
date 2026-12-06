"""Browserprüfung 2.0.0-dev86 (AP17, U4/U5): Contact Explorer, Company Compare und Ansichtszustand.

- Kontakte: CRM und Kandidaten getrennt in zwei Reitern, Kontaktsperre je Zeile, Filter, Sortierung per Spaltenkopf (aria-sort),
  Zeile öffnet die Akte, Fehler- und Rechte-Zustand, 390 px ohne seitliches Scrollen, feindliche Namen nur als Text.
- Vergleich: aus der Schnellansicht zwei Firmen wählen, Adresse ?firmen=…, Neuladen behält die Auswahl, „Nur Unterschiede“,
  Entfernen mit Fokus auf den nächsten Knopf, 390 px ohne seitliches Scrollen der Seite.
- Ansichtszustand: Sortierung und Spalten der Firmenliste überstehen das Neuladen (über /api/ui/prefs, nicht nur im Browser).
Fiktive Firmen und Personen, keine Abrufe nach außen."""
import contextlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import AUDIT, launch, serve, settle, sync_playwright

from sales_tool import candidates as cd
from sales_tool.public_contacts import extract_public_contacts
from sales_tool.server import prepare_database

HOSTILE = '<img src=x onerror="window.__xss=1">Fiktiv'
RAW = 'Geschäftsführerin: Anna Beispiel\nIT-Leitung: Carla Meyer'


def seed(db):
    prepare_database(db)
    with contextlib.closing(sqlite3.connect(db)) as conn:
        conn.row_factory = sqlite3.Row
        ids = {}
        for name, web, extra in (('Alpha Fiktiv GmbH', 'https://alpha.example', {'stage': 'kontakt', 'industry': 'Maschinenbau'}),
                                 ('Beta Fiktiv KG', 'https://beta.example', {'stage': 'qualifiziert', 'industry': 'Handel'}),
                                 ('Gamma Fiktiv AG', 'https://gamma.example', {'stage': 'gesperrt', 'permission': 'nicht_kontaktieren'})):
            cols = {'company': name, 'website': web, **extra}
            ids[name] = conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        a, b, g = ids['Alpha Fiktiv GmbH'], ids['Beta Fiktiv KG'], ids['Gamma Fiktiv AG']
        for lid, name, title, phone in ((a, 'Bernd Fiktiv', 'Einkauf', '+49 30 000000-11'), (b, 'Zora Fiktiv', 'Geschäftsführung', ''),
                                        (g, 'Gerd Gesperrt', 'Vertrieb', ''), (b, HOSTILE, 'Test', '')):
            conn.execute('INSERT INTO decision_contacts(lead_id, full_name, job_title, business_phone) VALUES (?,?,?,?)', (lid, name, title, phone))
        run = conn.execute("INSERT INTO contact_research_runs(lead_id, status) VALUES (?, 'done')", (a,)).lastrowid
        people = extract_public_contacts({'pages': [{'url': 'https://alpha.example/team', 'raw_text': RAW}]})['people']
        assert cd.store_all(conn, run, a, people)['stored'] == 2
        conn.commit()
    return ids


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap17BrowserTests(unittest.TestCase):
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

    def test_contact_explorer(self):
        with self.opened() as page:
            page.goto(self.base + '/#/firmen/kontakte')
            settle(page)
            page.wait_for_selector('#ctRows tr[data-lead]')
            self.assertEqual(page.text_content('#sectionBreadcrumb'), 'Kontakte')
            tabs = page.inner_text('#ctTabs')
            self.assertIn('Im CRM 4', tabs.replace('\n', ' '))
            self.assertIn('Kandidaten zur Prüfung 2', tabs.replace('\n', ' '))
            names = page.locator('#ctRows tr[data-lead] td:first-child b').all_inner_texts()
            self.assertIn(HOSTILE, names, 'feindlicher Name erscheint als Text')
            self.assertIsNone(page.evaluate('window.__xss'))
            self.assertNotIn('Anna Beispiel', names, 'Kandidaten stehen nicht in der CRM-Liste')
            # Kontaktsperre je Zeile
            locked = page.locator('#ctRows tr[data-lead]', has_text='Gerd Gesperrt')
            self.assertIn('Kontaktsperre', locked.inner_text())
            self.assertNotIn('+49', page.inner_text('#viewContacts'), 'keine Telefonnummern in der Übersicht')
            page.check('#ctHideLocked')
            self.assertEqual(page.locator('#ctRows tr[data-lead]', has_text='Gerd Gesperrt').count(), 0)
            page.uncheck('#ctHideLocked')
            # Sortierung per Tastatur über den Spaltenkopf
            page.focus('[data-ct-sort="company"]')
            page.keyboard.press('Enter')
            self.assertEqual(page.get_attribute('th:has([data-ct-sort="company"])', 'aria-sort'), 'ascending')
            self.assertEqual(page.evaluate('document.activeElement.dataset.ctSort'), 'company', 'Fokus bleibt am Spaltenkopf')
            firms = page.locator('#ctRows tr[data-lead] td:nth-child(2) b').all_inner_texts()
            self.assertEqual(firms, sorted(firms, key=str.casefold))
            page.keyboard.press('Enter')
            self.assertEqual(page.get_attribute('th:has([data-ct-sort="company"])', 'aria-sort'), 'descending')
            # Kandidaten-Reiter
            page.click('[data-ct-tab="kandidaten"]')
            cand = page.locator('#ctRows tr[data-lead]').all_inner_texts()
            self.assertEqual(len(cand), 2)
            self.assertTrue(all('Zur Prüfung' in c and 'bis ' in c for c in cand), cand)
            self.assertTrue(page.is_hidden('#ctRoleBox'), 'Rollenfilter nur für CRM-Kontakte')
            # Zeile öffnet die Akte
            page.locator('#ctRows tr[data-lead]').first.focus()
            page.keyboard.press('Enter')
            page.wait_for_selector('#modal:not(.hidden)')
            self.assertIn('/firmen/akte/', page.url)

    def test_contact_explorer_states_and_width(self):
        with self.opened(390) as page:
            page.goto(self.base + '/#/firmen/kontakte')
            settle(page)
            page.wait_for_selector('#ctRows tr[data-lead]')
            report = page.evaluate(AUDIT)
            self.assertEqual(report['overflow'], 0, 'kein seitliches Scrollen bei 390 px')
            self.assertEqual(report['contrast'], [], report['contrast'][:5])
            for status, kind in ((500, 'fehler'), (403, 'rechte')):
                with self.subTest(kind=kind):
                    page.route('**/api/explorer/contacts', lambda route, _req=None, st=status: route.fulfill(status=st, content_type='application/json', body='{"error":"x"}'))
                    page.evaluate("switchView('leads')")
                    page.evaluate("switchView('contacts')")
                    page.wait_for_selector(f'#viewContacts [data-ui-state="{kind}"]')
                    page.unroute('**/api/explorer/contacts')

    def test_company_compare(self):
        with self.opened() as page:
            page.goto(self.base + '/#/firmen')
            settle(page)
            for name in ('Alpha Fiktiv GmbH', 'Beta Fiktiv KG'):
                page.locator('#leadRows tr[data-lead]', has_text=name).focus()
                page.keyboard.press(' ')
                page.click('#leadPeek [data-ll-compare]')
                self.assertEqual(page.evaluate('document.activeElement.dataset.llCompareOpen'), '', 'Fokus auf „Vergleich öffnen“')
                page.keyboard.press('Escape')
            page.locator('#leadRows tr[data-lead]', has_text='Alpha Fiktiv GmbH').focus()
            page.keyboard.press(' ')
            self.assertTrue(page.is_disabled('#leadPeek [data-ll-compare]'), 'schon im Vergleich')
            page.click('#leadPeek [data-ll-compare-open]')
            page.wait_for_selector('.cmp-table')
            a, b = self.ids['Alpha Fiktiv GmbH'], self.ids['Beta Fiktiv KG']
            self.assertTrue(page.url.endswith(f'#/firmen/vergleich?firmen={a}%2C{b}') or page.url.endswith(f'?firmen={a},{b}'), page.url)
            heads = page.locator('.cmp-table thead .cmp-open').all_inner_texts()
            self.assertEqual(heads, ['Alpha Fiktiv GmbH', 'Beta Fiktiv KG'])
            labels = page.locator('.cmp-table tbody th').all_inner_texts()
            for want in ('Phase', 'Kontaktsperre', 'Kanal-Ampel', 'Identität', 'Ansprechpartner', 'Datenstand'):
                self.assertIn(want, labels)
            rows_all = len(labels)
            page.check('#cmpDiff')
            self.assertLess(page.locator('.cmp-table tbody th').count(), rows_all, 'gleiche Zeilen ausgeblendet')
            self.assertIn('Phase', page.locator('.cmp-table tbody th').all_inner_texts())
            # Neuladen behält die Auswahl; dritte Firma über das Feld
            page.reload()
            settle(page)
            page.wait_for_selector('.cmp-table')
            page.fill('#cmpAdd', 'Gamma Fiktiv AG')
            page.keyboard.press('Enter')
            page.wait_for_function('() => document.querySelectorAll(".cmp-table thead .cmp-open").length === 3')
            gamma = page.locator('.cmp-table tbody tr', has_text='Kontaktsperre').inner_text()
            self.assertIn('gesperrt', gamma)
            page.click(f'[data-cmp-remove="{a}"]')
            page.wait_for_function('() => document.querySelectorAll(".cmp-table thead .cmp-open").length === 2')
            self.assertEqual(page.evaluate('document.activeElement.dataset.cmpRemove'), str(b), 'Fokus auf den nächsten Entfernen-Knopf')
            page.set_viewport_size({'width': 390, 'height': 844})
            self.assertEqual(page.evaluate(AUDIT)['overflow'], 0, 'Seite ohne seitliches Scrollen; die Tabelle rollt in ihrem Rahmen')

    def test_list_state_survives_reload(self):
        with self.opened() as page:
            page.goto(self.base + '/#/firmen')
            settle(page)
            page.click('[data-ll-sort="company"]')
            page.click('[data-ll-sort="company"]')
            self.assertEqual(page.get_attribute('th:has([data-ll-sort="company"])', 'aria-sort'), 'descending')
            page.click('#leadColsMenu summary')
            page.check('[data-ll-col="offer"]')
            page.wait_for_timeout(600)  # verzögertes Speichern
            page.evaluate("localStorage.clear()")  # maßgeblich ist der Server, nicht die Kopie im Browser
            page.reload()
            settle(page)
            page.wait_for_selector('th:has([data-ll-sort="company"])[aria-sort="descending"]')
            self.assertIn('LEISTUNG', page.inner_text('#leadHead'))
            names = page.locator('#leadRows tr[data-lead] td:first-child b').all_inner_texts()
            self.assertEqual(names, sorted(names, key=str.casefold, reverse=True))


if __name__ == '__main__':
    unittest.main()
