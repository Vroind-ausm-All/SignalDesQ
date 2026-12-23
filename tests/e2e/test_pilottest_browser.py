"""Browserprüfung 2.0.0-dev107 (R5.2): Jede Aufgabe des Pilottests ist mit den Übungsdaten in der Oberfläche lösbar, und der
Beobachtungsbogen rechnet richtig. Belegt nur die Lösbarkeit – ob Menschen den Weg finden, zeigt erst der Pilottest.
Erfundene Firmen, keine Abrufe nach außen."""
import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import launch, serve, settle, sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / 'tools'))
import pilotpaket  # noqa: E402
from sales_tool.model import connect  # noqa: E402

daten = pilotpaket.daten


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class PilotTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)

    def tearDown(self):
        self.tmp.cleanup()

    def test_every_task_can_be_solved(self):
        db = Path(self.tmp.name) / 'p.sqlite3'
        ids = daten.anlegen(db)
        server, base = serve(db)
        errors, outside = [], []
        try:
            with sync_playwright() as p:
                browser = launch(p)
                page = browser.new_page(viewport={'width': 1366, 'height': 850})
                page.set_default_timeout(10000)
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('request', lambda r: outside.append(r.url) if not r.url.startswith(base) else None)

                def search(text, company):
                    page.goto(base + '/#/firmen')
                    settle(page, 0.2)
                    page.fill('#leadSearch', text)
                    page.locator('#viewLeads').get_by_text(company, exact=True).first.click()
                    page.locator('#leadTabs').wait_for(state='visible')

                # 1: Betrieb finden, Telefon und Quelle
                search('Nord', daten.ZIEL)
                page.get_by_text(daten.TELEFON).filter(visible=True).first.wait_for()
                page.locator('summary', has_text='Firmendaten mit Fundstelle').click()
                proof = page.locator('#lfProof')
                proof.locator('.lf-fund', has_text=f'Telefon: {daten.TELEFON}').locator('summary').click()
                proof.get_by_text(f'Telefon: {daten.TELEFON}').filter(visible=True).first.wait_for()
                self.assertIn('Impressum (Website)', proof.inner_text())
                # 2: Person prüfen und übernehmen
                page.locator('#lfTab-kontakt').click()
                page.locator('#lfPeople > summary').click()
                card = page.locator('[data-candidate-status="kandidat"]', has_text=daten.PERSON)
                self.assertIn('nordlicht-elektro.example/team', card.inner_html())
                page.once('dialog', lambda d: d.accept())  # Rückfrage: Quelle geprüft?
                card.locator('[data-review-decision="accept"]').click()
                page.locator('[data-candidate-status="bestaetigt"]', has_text=daten.PERSON).wait_for()
                # 3: Gespräch mit Rückruf in genau einer Woche
                page.get_by_role('button', name='Anruf erfassen').click()
                form = page.locator('#wsCallForm')
                page.wait_for_function('id => document.querySelector("#wsCallForm [name=lead_id]").value === id', arg=str(ids['ziel']))
                week = (dt.date.today() + dt.timedelta(days=7)).isoformat()
                form.locator('[name=outcome]').select_option('rueckruf_vereinbart')
                form.locator('[name=notes]').fill('Anfragen über die Website bleiben oft tagelang liegen.')
                form.locator('[name=callback_date]').fill(week)
                form.locator('button[type=submit]').click()
                page.locator('#wsRecentCalls', has_text='tagelang liegen').wait_for()
                # 4: Chance mit Anliegen
                search('Nord', daten.ZIEL)
                page.locator('#lfTab-bedarf').click()
                page.locator('#chNewBtn').click()
                page.locator('#chNewForm [name=title]').fill('Online-Terminbuchung')
                page.locator('#chNewForm [name=problem]').fill('Kunden sollen Termine selbst buchen.')
                page.locator('#chNewForm button[type=submit]').click()
                page.locator('#chList', has_text='Online-Terminbuchung').wait_for()
                # 5: bestätigt und vermutet sind unterscheidbar
                search('Hafenkante', daten.GRAPH)
                page.locator('#lfTab-recherche').click()
                rows = page.locator('#ogList .og-row', has_text='arbeitet für')
                rows.first.wait_for()
                state = {name: rows.filter(has_text=name).inner_text() for name in ('Anna Probe', 'Max Erfunden', 'Carla Exempel')}
                self.assertIn('bestätigt', state['Anna Probe'])
                self.assertIn('Hypothese', state['Max Erfunden'])
                self.assertIn('Hypothese', state['Carla Exempel'])
                # 6: Sperre steht oben in der Akte
                search('Rosental', daten.GESPERRT)
                lock = page.get_by_text('Kontaktsperre', exact=True).filter(visible=True).first
                lock.wait_for()
                self.assertLess(lock.bounding_box()['y'], 300)
                browser.close()
        finally:
            server.shutdown()
            server.server_close()
        with connect(db) as conn:
            self.assertEqual([r[0] for r in conn.execute('SELECT full_name FROM decision_contacts')], [daten.PERSON])
            self.assertEqual(conn.execute('SELECT callback_date FROM calls WHERE lead_id=?', (ids['ziel'],)).fetchone()[0], week)
            self.assertEqual(conn.execute('SELECT title FROM opportunities WHERE lead_id=?', (ids['ziel'],)).fetchone()[0], 'Online-Terminbuchung')
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM calls WHERE lead_id=?', (ids['gesperrt'],)).fetchone()[0], 0)
        self.assertEqual((errors, outside), ([], []))

    def test_observation_sheet_counts_and_survives_reload(self):
        sheet = Path(self.tmp.name) / 'bogen.html'
        sheet.write_text(pilotpaket.seiten('test')['3_Beobachtungsbogen.html'], encoding='utf-8')
        people, tasks = ('P1', 'P2', 'P3', 'P4', 'P5'), [a['id'] for a in pilotpaket.AUFGABEN]

        def result(without_help, lost=()):
            """Vollständiger Bogen, in dem die ersten n Aufgaben ohne Hilfe geschafft sind."""
            cells = [(p, t) for t in tasks for p in people]
            doc = {'format': 'signaldesk-pilottest', 'version': 'test', 'personen': {
                p: {'aufgaben': {}, 'daten': 'nein' if p in lost else 'ja', 'antworten': {}} for p in people}}
            for i, (p, t) in enumerate(cells):
                doc['personen'][p]['aufgaben'][str(t)] = {'ergebnis': 'ohne_hilfe' if i < without_help else 'mit_hilfe', 'sekunden': 60 + i, 'leicht': '', 'notiz': ''}
            return doc

        with sync_playwright() as p:
            browser = launch(p)
            page = browser.new_page(viewport={'width': 390, 'height': 800}, accept_downloads=True)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.on('dialog', lambda d: d.accept())
            page.goto(sheet.as_uri())
            self.assertLessEqual(page.evaluate('() => document.documentElement.scrollWidth - innerWidth'), 1)
            self.assertIn('0 von 30', page.locator('#urteil').inner_text())
            # Stoppuhr läuft und bleibt beim Ergebnis stehen; Einträge überstehen das Neuladen
            page.get_by_label('Stoppuhr Aufgabe 1').click()
            page.wait_for_function('() => document.querySelector("#zeit1").textContent !== "0:00"')
            page.locator('#aufgabe1 input[value=ohne_hilfe]').check()
            page.locator('#aufgabe1 textarea').fill('<b>zuerst</b> bei Finden gesucht')
            page.reload()
            self.assertTrue(page.locator('#aufgabe1 input[value=ohne_hilfe]').is_checked())
            self.assertEqual(page.locator('#aufgabe1 textarea').input_value(), '<b>zuerst</b> bei Finden gesucht')
            self.assertNotEqual(page.locator('#zeit1').inner_text(), '0:00')
            self.assertIn('1 von 1 (100 %)', page.locator('#quote').inner_text())
            self.assertIn('unvollständig', page.locator('#urteil').inner_text())
            page.get_by_role('button', name='P2').click()
            self.assertFalse(page.locator('#aufgabe1 input[value=ohne_hilfe]').is_checked())

            def load(doc):
                page.locator('#oeffnen').set_input_files({'name': 'e.json', 'mimeType': 'application/json', 'buffer': json.dumps(doc).encode()})

            # Grenze: 24 von 30 sind genau 80 %; 23 von 30 und ein Datenverlust reichen nicht
            for n, lost, verdict in ((24, (), 'Ziel erreicht.'), (23, (), 'Ziel nicht erreicht.'), (30, ('P3',), 'Ziel nicht erreicht.')):
                load(result(n, lost))
                page.locator('#quote', has_text=f'{n} von 30').wait_for()
                self.assertEqual(page.locator('#urteil').inner_text(), verdict)
            load({'format': 'fremd'})
            page.locator('#meldung', has_text='Nichts geändert').wait_for()
            self.assertIn('30 von 30', page.locator('#quote').inner_text())
            with page.expect_download() as info:
                page.locator('#sichern').click()
            saved = json.loads(Path(info.value.path()).read_text(encoding='utf-8'))
            self.assertEqual((saved['auswertung']['ohne'], saved['auswertung']['n'], saved['auswertung']['bestanden']), (30, 30, False))
            self.assertEqual(errors, [])
            browser.close()


if __name__ == '__main__':
    unittest.main()
