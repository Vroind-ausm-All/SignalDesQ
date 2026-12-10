"""Browserprüfung 2.0.0-dev90 (AP11): Bedarfssignale aus eigener Prüfung.

- Kaufsignale: „Signale prüfen“ legt aus Website-Befund und Ausschreibung Signale an; jede Karte zeigt Relevanz, Beleg, Stärke
  und Fundstelle; die gesperrte Firma bleibt außen vor; der Filter „Ausschreibungen“ zeigt nur die Ausschreibung.
- Firmenakte: „Signale prüfen“ im Reiter Recherche; ein feindlicher Befundtext erscheint nur als Text; die Kontakterlaubnis bleibt.
Fiktive Firmen, keine Abrufe nach außen."""
import contextlib
import datetime as dt
import sqlite3
import tempfile
import unittest
from pathlib import Path

from test_ap16_ux_browser import launch, serve, settle, sync_playwright

from sales_tool.server import prepare_database

HOSTILE = 'Kein Anfrageaufruf <img src=x onerror="window.__xss=1"> im sichtbaren Bereich'


def ago(days):
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


def seed(db):
    prepare_database(db)
    with contextlib.closing(sqlite3.connect(db)) as conn:
        ids = {}
        for name, perm in (('Delta Fiktiv GmbH', 'unbekannt'), ('Epsilon Fiktiv KG', 'unbekannt'), ('Zeta Fiktiv AG', 'nicht_kontaktieren')):
            ids[name] = conn.execute("INSERT INTO leads(company, website, permission, stage) VALUES (?,?,?,'recherche')",
                                     (name, f'https://{name.split()[0].lower()}.example', perm)).lastrowid
        for name in ('Delta Fiktiv GmbH', 'Epsilon Fiktiv KG', 'Zeta Fiktiv AG'):
            a = conn.execute("INSERT INTO website_audits(lead_id, url, status, finished_at) VALUES (?, ?, 'done', ?)",
                             (ids[name], f'https://{name.split()[0].lower()}.example/', ago(4) + ' 09:00:00')).lastrowid
            conn.execute("""INSERT INTO website_findings(audit_id, lead_id, rubric, area, label, result, weight, evidence, method, certainty,
                            offer, question) VALUES (?, ?, 'B3_cta_above_fold', 'web', 'Sichtbarer Anfrageaufruf', 'auffaellig', 3, ?, 'dom',
                            'beobachtet', 'conversion', 'Wie kommen Anfragen heute herein?')""", (a, ids[name], HOSTILE))
        run = conn.execute("INSERT INTO discovery_runs(source, params_json) VALUES ('ted', '{}')").lastrowid
        conn.execute("""INSERT INTO discovery_candidates(run_id, source, external_id, name, signal_note, signal_date, source_url, status, lead_id)
                        VALUES (?, 'ted', '765432-2026', 'Delta Fiktiv GmbH', 'Ausschreibung 765432-2026: Neues Kundenportal · Angebotsfrist offen',
                                ?, 'https://ted.europa.eu/de/notice/-/detail/765432-2026', 'uebernommen', ?)""", (run, ago(8), ids['Delta Fiktiv GmbH']))
        conn.commit()
    return ids


@unittest.skipUnless(sync_playwright, 'Playwright optional')
class Ap11BrowserTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'e.sqlite3')
        self.ids = seed(self.db)
        self.server, self.base = serve(self.db)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def test_check_signals_in_feed_and_company_file(self):
        with sync_playwright() as p:
            browser = launch(p)
            try:
                page = browser.new_page(viewport={'width': 1280, 'height': 900})
                errors, outside = [], []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.on('request', lambda r: outside.append(r.url) if not r.url.startswith('http://127.0.0.1') else None)
                page.goto(self.base + '/#/finden/kaufsignale')
                settle(page)
                page.click('#sgCheckAll')
                page.wait_for_function('() => document.querySelectorAll("#sgFeed .sg-card").length === 3', timeout=10000)
                feed = page.inner_text('#sgFeed')
                self.assertNotIn('Zeta Fiktiv', feed)  # gesperrt → nicht geprüft
                self.assertIn('Ausschreibung: Neues Kundenportal', feed)
                for card in page.locator('#sgFeed .sg-card').all():
                    text = card.inner_text()
                    for part in ('Relevanz:', 'Beleg:', 'Stärke:', 'Fundstelle:'):
                        self.assertIn(part, text)
                self.assertIn('Bezug zum Angebot', feed)
                page.select_option('#sgFilter', 'tender')
                page.wait_for_function('() => document.querySelectorAll("#sgFeed .sg-card").length === 1', timeout=5000)
                self.assertIn('Ausschreibung', page.inner_text('#sgFeed .sg-card .sg-kind'))

                lid = self.ids['Epsilon Fiktiv KG']
                with contextlib.closing(sqlite3.connect(self.db)) as conn:
                    conn.execute('DELETE FROM buying_signals WHERE lead_id=?', (lid,))
                    conn.commit()
                page.goto(self.base + '/#/firmen')
                settle(page)
                page.evaluate(f'() => showModal({lid})')
                page.wait_for_selector('[data-lf-jump="leadSignals"]', state='attached')
                page.evaluate('() => document.querySelector(\'[data-lf-jump="leadSignals"]\').click()')
                btn = page.locator('#leadCheckSignalsBtn')
                btn.wait_for(state='visible')
                self.assertIn('Noch keine Kaufsignale', page.inner_text('#leadSignals'))
                btn.click()
                page.wait_for_function('() => document.querySelector("#leadSignals [data-sg-rating]")', timeout=10000)
                box = page.inner_text('#leadSignals')
                self.assertIn('Website-Befund: Sichtbarer Anfrageaufruf', box)
                self.assertIn('<img src=x', box)  # nur als Text
                self.assertIsNone(page.evaluate('window.__xss'))
                self.assertEqual(page.input_value('#leadForm [name=permission]'), 'unbekannt')
                with contextlib.closing(sqlite3.connect(self.db)) as conn:
                    self.assertEqual(conn.execute('SELECT permission FROM leads WHERE id=?', (lid,)).fetchone()[0], 'unbekannt')
                self.assertEqual(errors, [], 'JavaScript-Fehler')
                self.assertEqual(outside, [], 'keine Abrufe nach außen')
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
