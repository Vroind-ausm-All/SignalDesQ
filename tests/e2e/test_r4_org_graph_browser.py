"""Browserprüfung 2.0.0-dev74 (R4.3): Organisationsgraph in der Firmenakte bei 1280 und 390 px – Graph gezeichnet, Legende,
Knoten und Kanten einzeln prüfbar, vier getrennte Bewertungen, Kontaktstrategie mit Beleg/Hypothese, keine Abrufe nach außen,
keine CSP-Verstöße. Erfundene Firma und Personen."""
import json
import os
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

from sales_tool import candidates as cd
from sales_tool.model import connect
from sales_tool.public_contacts import extract_public_contacts
from sales_tool.server import make_handler, prepare_database

RAW = 'Geschäftsführerin: Anna Fiktiv\nMarketingleitung: Max Erfunden\nIT-Leitung: Carla Probe'


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class OrgGraphBrowserTests(unittest.TestCase):
    def test_graph_view_desktop_and_mobile(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            db = Path(tmp) / 'graph.sqlite3'
            prepare_database(db)
            server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(db))
            threading.Thread(target=server.serve_forever, daemon=True).start()
            base = f'http://127.0.0.1:{server.server_port}'
            req = urllib.request.Request(base + '/api/leads', method='POST', headers={'Content-Type': 'application/json', 'Origin': base},
                                         data=json.dumps({'company': 'Graph Fiktiv GmbH', 'website': 'https://graph-fiktiv.example'}).encode())
            lead = json.loads(urllib.request.urlopen(req).read())['id']
            c = connect(str(db))
            run = c.execute("INSERT INTO contact_research_runs(lead_id, status, finished_at) VALUES (?, 'done', datetime('now'))", (lead,)).lastrowid
            people = extract_public_contacts({'pages': [{'url': 'https://graph-fiktiv.example/team', 'raw_text': RAW}]})['people']
            self.assertEqual(cd.store_all(c, run, lead, people)['stored'], 3)  # legt die Hypothesen im Graph an
            c.commit()
            c.close()
            try:
                with sync_playwright() as playwright:
                    browser = playwright.chromium.launch(executable_path=os.environ.get('PLAYWRIGHT_CHROMIUM_EXECUTABLE') or None)
                    try:
                        for width, height in ((1280, 900), (390, 844)):
                            page = browser.new_page(viewport={'width': width, 'height': height})
                            errors, outside, console = [], [], []
                            page.on('pageerror', lambda exc: errors.append(str(exc)))
                            page.on('request', lambda r: outside.append(r.url) if not r.url.startswith(base) else None)
                            page.on('console', lambda m: console.append(m.text) if m.type == 'error' else None)
                            page.goto(base + '/#/firmen')
                            page.wait_for_load_state('networkidle')
                            page.evaluate(f'() => showModal({lead})')
                            page.locator('#leadTabs').wait_for(state='visible')
                            page.locator('#lfTab-recherche').click()
                            card = page.locator('#orgGraphCard')
                            card.wait_for(state='visible')
                            page.locator('#ogStatus', has_text='Hypothesen').wait_for()
                            page.wait_for_function('() => window.cytoscape && document.querySelector("#ogCanvas canvas")')
                            self.assertEqual(page.evaluate('() => document.querySelectorAll("#ogCanvas canvas").length > 0'), True)
                            # Legende: bestätigt / Hypothese / unbekannt / historisch
                            legend = page.locator('.og-legend').inner_text()
                            for word in ('bestätigt', 'Hypothese', 'unbekannt', 'historisch'):
                                self.assertIn(word, legend)
                            # vier getrennte Bewertungen, keine Gesamtzahl
                            self.assertEqual(page.locator('[data-og-assess]').count(), 4)
                            self.assertIn('nicht verrechnet', card.inner_text())
                            # Liste: jede Kante einzeln prüfbar; Detail zeigt Beleg mit Quelle
                            rows = page.locator('#ogList .og-row')
                            self.assertEqual(rows.count(), 6)
                            first = rows.filter(has_text='Anna Fiktiv').filter(has_text='arbeitet für').first
                            first.locator('[data-og-edge]').click()
                            detail = page.locator('#ogDetail')
                            self.assertIn('graph-fiktiv.example/team', detail.inner_text())
                            self.assertIn('Hypothese' if width == 1280 else 'bestätigt', detail.inner_text())  # 390 px: nach der Bestätigung
                            if width == 1280:
                                first.locator('[data-og-decision="confirm"]').click()
                                page.locator('#ogList .og-st-bestaetigt', has_text='Anna Fiktiv').wait_for()
                                page.locator('[data-og-assess="rollen"]', has_text='1 von 4 Rollen bestätigt').wait_for()
                                # Kontaktstrategie: jede Aussage trägt ein Etikett
                                page.locator('#orgGraphCard summary', has_text='Kontaktstrategie').click()
                                labels = page.locator('#ogStrategy [data-og-label]')
                                labels.first.wait_for()
                                found = {labels.nth(i).get_attribute('data-og-label') for i in range(labels.count())}
                                self.assertTrue(found <= {'Beleg', 'Hypothese', 'Vorschlag', 'Lücke'}, found)
                                self.assertIn('Beleg', found)
                                self.assertIn('Hypothese', found)
                                # Berichtslinie aus einem Titel wird vom Server abgewiesen
                                page.locator('#orgGraphCard summary', has_text='von Hand').click()
                                form = page.locator('#ogForm')
                                form.locator('[name=kind]').select_option('reports_to')
                                form.locator('[name=source]').select_option(label='Max Erfunden (Kandidat)')
                                form.locator('[name=target]').select_option(label='Anna Fiktiv (Kandidat)')
                                form.locator('[name=source_url]').fill('https://graph-fiktiv.example/team')
                                form.locator('[name=quote]').fill('Max Erfunden, Marketingleitung; Anna Fiktiv, Geschäftsführerin')
                                form.locator('button[type=submit]').click()
                                page.locator('.toast.show', has_text='Berichtslinie').wait_for()
                            else:
                                # 390 px: keine horizontale Rollbalken, Graph und Detail untereinander
                                overflow = page.evaluate('() => document.querySelector("#orgGraphCard").scrollWidth - document.querySelector("#orgGraphCard").clientWidth')
                                self.assertLessEqual(overflow, 1)
                                box_canvas = page.locator('#ogCanvas').bounding_box()
                                box_detail = page.locator('#ogDetail').bounding_box()
                                self.assertGreater(box_detail['y'], box_canvas['y'] + box_canvas['height'] - 1)
                            self.assertEqual(errors, [])
                            self.assertEqual(outside, [], 'keine Abrufe nach außen')
                            self.assertFalse([m for m in console if 'Content Security Policy' in m], console)
                            page.close()
                    finally:
                        browser.close()
                with connect(str(db)) as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM relation_claims WHERE status='bestaetigt'").fetchone()[0], 1)
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM relation_claims WHERE kind='reports_to'").fetchone()[0], 0)
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0, 'kein Kandidat im CRM')
            finally:
                server.shutdown()
                server.server_close()


if __name__ == '__main__':
    unittest.main()
