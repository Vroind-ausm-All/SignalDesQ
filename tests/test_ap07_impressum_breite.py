"""AP07 (2.0.0-dev92): Impressum in der Breite – Warteschlange mit Drosselung, Tagesbudget, Fortsetzen, Sperren, Kandidaten.

Abnahme laut Arbeitsplan: Attrappen-Test mit 1.000 Domains (Budget, Drosselung, Fortsetzen); eine gesperrte Firma wird nie
abgerufen; kein Kandidat gelangt ohne Freigabe ins CRM. Alle Abrufe laufen gegen eine Attrappe des HTTP-Abrufs – kein Test
verbindet sich nach außen. Alle Firmen, Personen und Domains sind erfunden (.example).
"""
import contextlib
import datetime as dt
import sqlite3
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import hosting, imprint, imprint_batch as ib, candidates  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import budget, pagecache  # noqa: E402
from sales_tool.research import settings as rsettings  # noqa: E402
from sales_tool.research.fetchers import http as http_fetcher  # noqa: E402
from sales_tool.research.fetchers.base import FetchError, FetchResult  # noqa: E402
from sales_tool.server import SCHEMA_VERSION, prepare_database  # noqa: E402

N = 1000
NAMES = ('Lea Nordmann', 'Jan Fiktivberg', 'Ida Musterfeld', 'Tom Erdacht', 'Eva Beispielhof', 'Ole Probstein', 'Mia Annahme')


def domain(i):
    if i % 100 == 7:  # gemeinsamer Host: Drosselung je Host greift
        return f'standort-{i}.gruppe-fiktiv.example'
    return f'firma-{i:04d}.example'


def home(i):
    if i % 50 == 3:  # kein Impressumslink: Standardpfade, aber höchstens zwei Seiten je Domain
        return '<html><body><h1>Willkommen</h1><p>Nur eine Startseite.</p></body></html>'
    return '<html><body><h1>Fiktiv</h1><a href="/impressum">Impressum</a></body></html>'


def imprint_page(i):
    reg = 'HRB 999999' if i == 42 else f'HRB {700000 + i}'  # HRB 999999 steht auf der Sperrliste (Sperre nach dem Abruf)
    return (f'<html><body><h1>Impressum</h1><p>Angaben gemäß § 5 DDG</p><p>Fiktiv Nummer{i} GmbH</p>'
            f'<p>Musterweg {i % 90 + 1}</p><p>70173 Stuttgart</p>'
            f'<p>Geschäftsführer: {NAMES[i % 7]}</p><p>Registergericht: Amtsgericht Stuttgart</p><p>Registernummer: {reg}</p>'
            f'</body></html>')


class FakeWeb:
    def __init__(self):
        self.calls, self.lock = [], threading.Lock()
        self.index = {domain(i): i for i in range(N)}

    def fetch(self, url, policy=None, origin=None):
        from urllib.parse import urlsplit
        host, path = urlsplit(url).hostname, urlsplit(url).path or '/'
        with self.lock:
            self.calls.append((host, path))
        i = self.index.get(host)
        if i is None:
            raise FetchError('Host unbekannt (Attrappe).', kind='network')
        if path == '/':
            body = home(i)
        elif path == '/impressum' and i % 50 != 3:
            body = imprint_page(i)
        else:
            raise FetchError('HTTP 404', kind='http', status=404)
        return FetchResult(source_url=url, final_url=url, status=200, content_type='text/html; charset=utf-8',
                           body=body.encode(), fetched_at='2026-12-11T10:00:00Z', fetcher='attrappe')

    def hosts(self):
        return [h for h, _ in self.calls]


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'ap07.sqlite3'
        prepare_database(self.db)
        budget.reset_usage()
        rsettings.reset()
        pagecache.clear()
        self.web = FakeWeb()
        self.waits, self.pauses = [], []  # Wartezeiten der Drosselung je Host / Erholungspausen nach einem Arbeiterfehler
        self.patches = [mock.patch.object(http_fetcher, 'fetch', self.web.fetch), mock.patch.object(imprint, 'SLEEP', lambda s: None),
                        mock.patch.object(ib, 'WAIT', self.waits.append), mock.patch.object(ib, 'PAUSE', self.pauses.append),
                        mock.patch.object(ib, 'GATE', ib.HostGate())]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        for (_db, _rid), t in list(ib._RUNNERS.items()):
            t.join(30)
        ib._RUNNERS.clear()
        rsettings.reset()
        budget.reset_usage()
        pagecache.clear()
        hosting.unregister_all()
        cleanup_tmp(self.tmp)

    def conn(self):
        return contextlib.closing(connect(self.db))

    def start(self, **data):
        with self.conn() as conn:
            run = ib.create_wide_run(conn, {'quelle': 'liste', 'domains': '\n'.join(domain(i) for i in range(N)), 'parallel': 3, **data},
                                     self.db, start=False)
        return run

    def go(self, run_id):
        ib.start_runner(self.db, run_id)
        ib.wait_for(run_id, timeout=300, db_path=self.db)

    def counts(self, run_id):
        with self.conn() as conn:
            return {r[0]: r[1] for r in conn.execute('SELECT status, COUNT(*) FROM batch_items WHERE run_id=? GROUP BY status', (run_id,))}

    def run_row(self, run_id):
        with self.conn() as conn:
            return dict(conn.execute('SELECT * FROM batch_runs WHERE id=?', (run_id,)).fetchone())


class WideRunTests(Base):
    def test_thousand_domains_two_pages_and_host_throttle(self):
        frozen = mock.patch.object(ib, 'CLOCK', lambda: 1000.0)  # Uhr steht: Wartezeiten genau ein Vielfaches der Pause
        frozen.start()
        self.addCleanup(frozen.stop)
        run = self.start()
        self.assertEqual((run['kind'], run['total'], len(run['items'])), ('breite', N, 50))
        with self.conn() as conn:
            page = ib.run_detail(conn, run['id'], offset=900)
            self.assertEqual((len(ib.run_detail(conn, run['id'])['items']), len(page['items']), page['items'][0]['position']), (200, 100, 901),
                             'Einträge seitenweise')
        self.go(run['id'])
        c = self.counts(run['id'])
        self.assertEqual(self.run_row(run['id'])['status'], 'done')
        self.assertEqual(c.get('done', 0) + c.get('kein_impressum', 0) + c.get('gesperrt', 0), N, c)
        self.assertEqual(c.get('kein_impressum'), N // 50, 'Domains ohne Impressum: Teilergebnis statt Fehler')
        self.assertNotIn('failed', c)
        from sales_tool import tenancy
        self.assertGreaterEqual(budget.daily_usage(tenancy.db_key(self.db))['pages'], 2 * N - N // 50,
                                'Abrufe zählen beim Tagesbudget dieser Organisation')
        self.assertEqual(budget.daily_usage('')['pages'], 0, 'nichts unter einem leeren Mandanten gezählt')
        per_domain = {}
        for h in self.web.hosts():
            per_domain[h] = per_domain.get(h, 0) + 1
        self.assertEqual(len(per_domain), N, 'jede Domain abgerufen, keine doppelt angestoßen')
        self.assertLessEqual(max(per_domain.values()), ib.WIDE_PAGES, 'höchstens zwei Seiten je Domain')
        # Drosselung: nur die zehn Domains des gemeinsamen Hosts warten, und zwar je HOST_INTERVAL mehr
        self.assertEqual(len(self.waits), N // 100 - 1, self.waits)
        self.assertEqual(sorted(round(w) for w in self.waits), [round(ib.HOST_INTERVAL * k) for k in range(1, N // 100)])
        with self.conn() as conn:
            item = conn.execute("SELECT result_json FROM batch_items WHERE run_id=? AND domain=?", (run['id'], domain(5))).fetchone()
            self.assertIn('HRB 700005', item['result_json'])
            nopage = conn.execute("SELECT log_json FROM batch_items WHERE run_id=? AND domain=?", (run['id'], domain(3))).fetchone()
            self.assertIn('Höchstens 2 Seiten', nopage['log_json'])

    def test_host_gate_spaces_same_host_only(self):
        t = [100.0]
        gate = ib.HostGate()
        with mock.patch.object(ib, 'CLOCK', lambda: t[0]):
            self.assertEqual(gate.wait('a.gruppe-fiktiv.example'), 0)
            self.assertEqual(gate.wait('www.gruppe-fiktiv.example'), ib.HOST_INTERVAL)
            self.assertEqual(gate.wait('andere-fiktiv.example'), 0)
            t[0] += 60
            self.assertEqual(gate.wait('b.gruppe-fiktiv.example'), 0, 'nach Ablauf der Pause sofort')

    def test_daily_budget_pauses_and_continues_next_day(self):
        with self.conn() as conn:
            rsettings.save(conn, {'daily_pages': 200})
        run = self.start()
        today = dt.date(2026, 12, 11)
        days = 0
        with mock.patch.object(budget, 'TODAY', lambda: (today + dt.timedelta(days=days)).isoformat()):
            self.go(run['id'])
            row, c = self.run_row(run['id']), self.counts(run['id'])
            self.assertEqual((row['status'], row['paused_reason']), ('paused', 'tagesbudget'))
            self.assertGreater(c.get('pending', 0), 0)
            self.assertNotIn('failed', c, 'Tagesbudget ist kein Fehler')
            self.assertEqual(ib.resume_waiting(self.db), 0, 'am selben Tag bleibt der Lauf liegen')
            while self.run_row(run['id'])['status'] != 'done':
                days += 1
                self.assertLess(days, 20, 'Lauf endet nicht')
                self.assertEqual(ib.resume_waiting(self.db), 1)
                ib.wait_for(run['id'], timeout=300, db_path=self.db)
        c = self.counts(run['id'])
        self.assertEqual(c.get('done', 0) + c.get('kein_impressum', 0) + c.get('gesperrt', 0), N)
        self.assertGreaterEqual(days, 9, 'knapp 2.000 Seiten bei 200 je Tag')
        homes = [h for h, p in self.web.calls if p == '/']
        self.assertEqual(len(homes), len(set(homes)), 'nach jeder Pause geht es beim nächsten Eintrag weiter – nichts doppelt')

    def test_daily_limit_never_splits_a_domain(self):
        """Die Tagesgrenze fällt nie zwischen Startseite und Impressum: Die Seiten einer Domain werden vorab verbucht, sonst würde
        die Startseite am nächsten Tag ein zweites Mal abgerufen. Ein Arbeiter und eine ungerade Grenze machen den Fall sicher."""
        run = self.start(domains='\n'.join(domain(i) for i in range(6)), parallel=1)
        today, days = dt.date(2026, 12, 11), 0
        with mock.patch.object(budget, 'TODAY', lambda: (today + dt.timedelta(days=days)).isoformat()), \
                mock.patch.object(budget, '_daily_limit', lambda key: 5):  # Einstellung erlaubt nur 200/1000/5000
            self.go(run['id'])
            while self.run_row(run['id'])['status'] != 'done':
                days += 1
                self.assertLess(days, 10, 'Lauf endet nicht')
                self.assertEqual(ib.resume_waiting(self.db), 1)
                ib.wait_for(run['id'], timeout=300, db_path=self.db)
        self.assertEqual(self.counts(run['id']), {'done': 5, 'kein_impressum': 1})  # Domain 3 hat kein Impressum
        homes = [h for h, p in self.web.calls if p == '/']
        self.assertEqual(sorted(homes), sorted(set(homes)), 'keine Startseite doppelt abgerufen')
        self.assertEqual(days, 2, 'je Tag zwei vollständige Domains (4 von 5 Seiten), die fünfte Seite bleibt frei')

    def test_resume_after_restart(self):
        run = self.start()
        with self.conn() as conn:  # Zustand wie nach einem Absturz: Lauf aktiv, fünf Einträge mitten in der Bearbeitung
            conn.execute("UPDATE batch_runs SET status='running' WHERE id=?", (run['id'],))
            conn.execute("UPDATE batch_items SET status='running' WHERE run_id=? AND position<=5", (run['id'],))
            conn.execute("UPDATE batch_items SET status='done', finished_at=datetime('now') WHERE run_id=? AND position BETWEEN 6 AND 400",
                         (run['id'],))
            ib.recover_batches(conn)
            conn.commit()
        self.assertEqual(self.run_row(run['id'])['paused_reason'], 'neustart')
        self.assertEqual(ib.resume_after_restart(self.db), 1)
        ib.wait_for(run['id'], timeout=300, db_path=self.db)
        self.assertEqual(self.run_row(run['id'])['status'], 'done')
        homes = {h for h, p in self.web.calls if p == '/'}
        self.assertEqual(len(homes), N - 395, 'nur Unerledigtes wird abgerufen')
        self.assertIn(domain(0), homes, 'unterbrochene Einträge laufen erneut')
        self.assertNotIn(domain(100), homes, 'erledigte nicht')


class WorkerFailureTests(Base):
    """Unter Windows meldet SQLite bei vielen gleichzeitigen Schreibern gelegentlich „database is locked“ (CI-Lauf vom 13.12.2026,
    test_resume_after_restart: Lauf blieb auf „running“). Ein Arbeiter darf daran nicht still sterben und den Lauf hängen lassen."""

    def flaky_next_item(self, fail_calls):
        real, calls, lock = ib._next_item, [0], threading.Lock()

        def wrapped(*args, **kwargs):
            with lock:
                calls[0] += 1
                n = calls[0]
            item = real(*args, **kwargs)
            if n in fail_calls:  # Eintrag ist schon auf „running“ gesetzt – wie ein Fehler direkt danach
                raise sqlite3.OperationalError('database is locked')
            return item
        return mock.patch.object(ib, '_next_item', wrapped)

    def test_locked_database_does_not_leave_run_hanging(self):
        run = self.start()
        with self.flaky_next_item({10, 11, 12}):
            self.go(run['id'])
        row = self.run_row(run['id'])
        self.assertEqual(row['status'], 'done', 'kurzer Sperrfehler: Eintrag wird erneut bearbeitet, Lauf endet')
        self.assertEqual(self.counts(run['id']).get('running', 0), 0)
        self.assertEqual(self.counts(run['id']).get('pending', 0), 0)

    def test_restart_pause_is_not_counted_as_host_throttle(self):
        """CI-Lauf vom 15.12.2026 (Windows, Python 3.14): Ein kurzer Sperrfehler startete die Arbeiter neu, und die Pause davor
        stand zwischen den Wartezeiten der Drosselung (… 90.0, 1). Neustart und Drosselung sind getrennt messbar."""
        frozen = mock.patch.object(ib, 'CLOCK', lambda: 1000.0)
        frozen.start()
        self.addCleanup(frozen.stop)
        run = self.start()
        with self.flaky_next_item({10}):
            self.go(run['id'])
        self.assertEqual(self.run_row(run['id'])['status'], 'done')
        self.assertEqual(sorted(round(w) for w in self.waits), [round(ib.HOST_INTERVAL * k) for k in range(1, N // 100)],
                         'nur die Drosselung je Host')
        self.assertEqual(self.pauses, [1], 'eine Erholungspause für einen Neustart')

    def test_persistent_error_pauses_instead_of_running_forever(self):
        run = self.start()
        with self.flaky_next_item(set(range(1, 10_000))):
            self.go(run['id'])
        row = self.run_row(run['id'])
        self.assertEqual((row['status'], row['paused_reason']), ('paused', 'fehler'))
        self.assertEqual(self.counts(run['id']).get('running', 0), 0, 'kein Eintrag bleibt als „läuft“ hängen')


class LockAndCandidateTests(Base):
    def setUp(self):
        super().setUp()
        with self.conn() as conn:
            for i in range(20):
                conn.execute("INSERT INTO leads(company, website, stage, permission) VALUES (?,?,?,?)",
                             (f'CRM Fiktiv {i}', f'https://{domain(i)}', 'recherche', 'unbekannt'))
            conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE website=?", (f'https://{domain(11)}',))
            add_suppression(conn, 'domain', domain(500), 'Widerspruch (Test)')
            add_suppression(conn, 'register', ('Amtsgericht Stuttgart', 'HRB 999999'), 'Widerspruch (Test)')
            conn.commit()

    def test_locked_firms_are_never_fetched(self):
        run = self.start()
        with self.conn() as conn:  # Sperre entsteht, während der Eintrag wartet
            add_suppression(conn, 'domain', domain(600), 'Widerspruch nach dem Einreihen')
            conn.commit()
        self.assertEqual(run['skipped_suppressed'], 2, 'Sperrliste und Kontaktsperre beim Einreihen')
        self.go(run['id'])
        hosts = set(self.web.hosts())
        for i in (11, 500, 600):
            self.assertNotIn(domain(i), hosts, f'{domain(i)} gesperrt und trotzdem abgerufen')
        with self.conn() as conn:
            st = {r['domain']: r for r in conn.execute('SELECT * FROM batch_items WHERE run_id=?', (run['id'],))}
            for i in (11, 500, 600, 42):
                self.assertEqual(st[domain(i)]['status'], 'gesperrt', domain(i))
            self.assertNotIn(NAMES[0], st[domain(42)]['result_json'], 'Sperre nach dem Abruf verwirft Personen')

    def test_no_candidate_reaches_crm_without_review(self):
        run = self.start()
        self.go(run['id'])
        with self.conn() as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0)
            lead = conn.execute('SELECT * FROM leads WHERE website=?', (f'https://{domain(5)}',)).fetchone()
            self.assertEqual((lead['legal_name'] or '', lead['register_number'] or ''), ('', ''), 'Firmendaten unverändert')
            facts = {r['field']: r for r in conn.execute('SELECT * FROM company_facts WHERE lead_id=?', (lead['id'],))}
            self.assertEqual(facts['register_number']['value'], 'HRB 700005')
            self.assertEqual(facts['register_number']['status'], 'ungeprueft')
            cands = conn.execute('SELECT * FROM contact_candidates WHERE lead_id=?', (lead['id'],)).fetchall()
            self.assertEqual([(c['full_name'], c['job_title'], c['status']) for c in cands], [(NAMES[5], 'Geschäftsführer', 'kandidat')])
            self.assertTrue(cands[0]['expires_at'], 'Löschfrist gesetzt')
            self.assertFalse(conn.execute("SELECT 1 FROM contact_candidates c JOIN leads l ON l.id=c.lead_id WHERE l.website=?",
                                          (f'https://{domain(11)}',)).fetchone(), 'gesperrte CRM-Firma ohne Kandidaten')
            # Domain ohne CRM-Firma: Personen nur im Ergebnis, mit Frist
            other = conn.execute('SELECT * FROM batch_items WHERE run_id=? AND domain=?', (run['id'], domain(300))).fetchone()
            self.assertTrue(other['persons_until'])
            # Übernahme nach menschlicher Prüfung: neue Firma, Personen nur als Kandidaten
            res = ib.review_item(conn, other['id'], {'decision': 'neu'})
            self.assertEqual((res['persons_added'], res['candidates_added']), (0, 1))
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0)
            cid = conn.execute('SELECT id FROM contact_candidates WHERE lead_id=?', (res['lead_id'],)).fetchone()[0]
            candidates.review(conn, cid, 'accept')  # erst die Freigabe legt den CRM-Kontakt an
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 1)

    def test_persons_in_results_expire_and_locks_reach_them(self):
        run = self.start()
        self.go(run['id'])
        with self.conn() as conn:
            q = "SELECT COUNT(*) FROM batch_items WHERE run_id=? AND persons_until<>''"
            before = conn.execute(q, (run['id'],)).fetchone()[0]
            self.assertGreater(before, 900)
            add_suppression(conn, 'domain', domain(301), 'Widerspruch nach dem Lauf')  # ruft candidates.purge_locked auf
            item = conn.execute('SELECT * FROM batch_items WHERE run_id=? AND domain=?', (run['id'], domain(301))).fetchone()
            self.assertEqual(item['persons_until'], '')
            self.assertNotIn(NAMES[301 % 7], item['result_json'])
            cands = conn.execute('SELECT COUNT(*) FROM contact_candidates').fetchone()[0]
            self.assertEqual(cands, 20 - 2, 'CRM-Firmen ohne die gesperrte und die ohne Impressum')
            later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=400)
            self.assertEqual(candidates.purge_expired(conn, later), cands + before - 1)
            self.assertEqual(conn.execute(q, (run['id'],)).fetchone()[0], 0)
            for name in NAMES:
                self.assertFalse(conn.execute('SELECT 1 FROM batch_items WHERE result_json LIKE ?', (f'%{name}%',)).fetchone(), name)


class SourceTests(Base):
    def test_bestand_takes_crm_and_osm_without_platforms(self):
        with self.conn() as conn:
            conn.execute("INSERT INTO leads(company, website) VALUES ('CRM Fiktiv', 'https://www.firma-0001.example/')")
            conn.execute("INSERT INTO leads(company, website, imprint_checked_at) VALUES ('Geprüft Fiktiv', 'https://firma-0002.example', "
                         "'2026-12-01 10:00:00')")
            for k, (name, web) in enumerate((('OSM Fiktiv', 'https://firma-0003.example'), ('Doppelt', 'firma-0001.example'),
                                             ('Nur Facebook', 'https://www.facebook.com/fiktiv'),
                                             ('Baukasten', 'https://fiktiv.jimdosite.com'))):
                conn.execute("INSERT INTO osm_places(osm_id, name, kind_key, kind, website, import_id) VALUES (?,?,?,?,?,1)",
                             (f'node/{k}', name, 'shop', 'bakery', web))
            conn.commit()
            got = [i['domain'] for i in ib.bestand_domains(conn)]
            self.assertEqual(got, ['firma-0001.example', 'firma-0003.example', 'fiktiv.jimdosite.com'])
            self.assertIn('firma-0002.example', [i['domain'] for i in ib.bestand_domains(conn, recheck=True)])
            run = ib.create_wide_run(conn, {'quelle': 'bestand'}, self.db, start=False)
            self.assertEqual(run['total'], 3)
            self.assertEqual(run['items'][0]['lead_id'], 1, 'Domain der CRM-Firma verknüpft')
            for bad in ({'quelle': 'web'}, {'quelle': 'bestand', 'parallel': 9}, {'quelle': 'liste', 'domains': ''}, {'x': 1}):
                with self.assertRaises(ValueError):
                    ib.create_wide_run(conn, bad, self.db, start=False)
            with mock.patch.object(ib, 'MAX_WIDE', 2), self.assertRaises(ValueError):
                ib.create_wide_run(conn, {'quelle': 'bestand'}, self.db, start=False)


class MigrationTests(unittest.TestCase):
    def test_schema_54_gets_persons_until(self):
        self.assertGreaterEqual(SCHEMA_VERSION, 55)
        tmp = tempfile.TemporaryDirectory()
        try:
            db = Path(tmp.name) / 'alt.sqlite3'
            prepare_database(db)
            with contextlib.closing(sqlite3.connect(db)) as raw, raw:
                raw.execute("INSERT INTO batch_runs(label) VALUES ('Alt')")
                raw.execute("INSERT INTO batch_items(run_id, position, input, domain) VALUES (1, 1, 'alt-fiktiv.example', 'alt-fiktiv.example')")
                raw.execute('DROP INDEX idx_batch_items_persons')
                raw.execute('DROP INDEX idx_batch_items_queue')
                raw.execute('ALTER TABLE batch_items DROP COLUMN persons_until')
                raw.execute('PRAGMA user_version = 54')
            self.assertTrue(prepare_database(db), 'Sicherung vor der Migration')
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                row = conn.execute('SELECT domain, persons_until FROM batch_items').fetchone()
                self.assertEqual((row['domain'], row['persons_until']), ('alt-fiktiv.example', ''))
                idx = {r[1] for r in conn.execute('PRAGMA index_list(batch_items)')}
                self.assertTrue({'idx_batch_items_persons', 'idx_batch_items_queue'} <= idx)
        finally:
            cleanup_tmp(tmp)


if __name__ == '__main__':
    unittest.main()
