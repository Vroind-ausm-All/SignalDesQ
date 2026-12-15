"""U4 (2.0.0-dev102): die fünf fehlenden Arbeitsansichten – ohne Browser geprüft.

- Listen (Watchlists): persönlich je Konto, geteilt im Team; fremde persönliche Listen unsichtbar, auch über die Nummer;
  eine Liste ändert keine Firmendaten und setzt keine Kontakterlaubnis; Löschen und Zusammenführen von Firmen erreicht Listen.
- Recherche-Arbeitsplatz: Schritte je Firma mit Teilfehlern, Sperre sichtbar, Aufträge ohne Firmenbezug getrennt.
- Signalverlauf: 12 Monate, Trend aus zwei gleich langen Zeiträumen, verworfene und unterdrückte Signale zählen nicht.
- Karte: Ortsmitte aus dem Gemeindeverzeichnis, Firmen ohne Ort gezählt, kein Abruf nach außen.
- Kennzahlen: Quote nur mit Nenner, sonst „keine Basis“.
Browserprüfung: tests/e2e/test_u4_ansichten_browser.py. Nur erfundene Firmen (.example), keine Netzabfragen.
"""
import contextlib
import datetime as dt
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sales_tool import accounts, arbeitsansichten as aa, auth, tenancy, watchlists as wl  # noqa: E402
from sales_tool.duplicates import merge_leads  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402
from sales_tool.research import jobs  # noqa: E402
from sales_tool.server import SCHEMA_VERSION, prepare_database  # noqa: E402

from test_sdq014_multi_tenant import PW, Client  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402


class Db(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'x.sqlite3')
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def lead(self, company, **kw):
        cols = {'company': company, **kw}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        self.conn.commit()
        return lid


class WatchlistTests(Db):
    def test_personal_lists_are_private_shared_lists_reach_the_team(self):
        a = self.lead('Alpha Fiktiv GmbH')
        mine = wl.create(self.conn, 'user:1', {'name': 'Messe März'})
        wl.add(self.conn, mine['id'], 'user:1', {'lead_ids': [a]})
        self.assertEqual(wl.lists(self.conn, 'user:2')['lists'], [], 'fremde persönliche Liste unsichtbar')
        with self.assertRaises(LookupError):
            wl.view(self.conn, mine['id'], 'user:2')
        with self.assertRaises(LookupError):
            wl.add(self.conn, mine['id'], 'user:2', {'lead_ids': [a]})
        team = wl.create(self.conn, 'user:1', {'name': 'Team Q2', 'shared': True})
        self.assertEqual([x['name'] for x in wl.lists(self.conn, 'user:2')['lists']], ['Team Q2'])
        wl.add(self.conn, team['id'], 'user:2', {'lead_ids': [a]})
        self.assertEqual(wl.view(self.conn, team['id'], 'user:1')['count'], 1, 'Kollege hat in die geteilte Liste aufgenommen')
        with self.assertRaisesRegex(ValueError, 'Anmeldung'):
            wl.create(self.conn, '', {'name': 'Geteilt ohne Login', 'shared': True})
        with self.assertRaisesRegex(ValueError, 'gibt es schon'):
            wl.create(self.conn, 'user:1', {'name': 'messe märz'})

    def test_list_changes_no_company_data_and_no_permission(self):
        a = self.lead('Gesperrt Fiktiv KG', stage='gesperrt', permission='nicht_kontaktieren')
        b = self.lead('Offen Fiktiv GmbH')
        before = [tuple(r) for r in self.conn.execute('SELECT * FROM leads ORDER BY id')]
        tasks = self.conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0]
        lst = wl.create(self.conn, '', {'name': 'Beobachten'})
        out = wl.add(self.conn, lst['id'], '', {'lead_ids': [a, b], 'note': 'Messe'})
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT * FROM leads ORDER BY id')], before)
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM tasks').fetchone()[0], tasks)
        locked = {i['company']: i['locked'] for i in out['items']}
        self.assertTrue(locked['Gesperrt Fiktiv KG'], 'Sperre steht in der Zeile')
        self.assertEqual(locked['Offen Fiktiv GmbH'], '')
        self.assertEqual({i['permission'] for i in out['items']}, {'nicht_kontaktieren', 'unbekannt'}, 'keine Erlaubnis aus der Liste')

    def test_limits_and_unknown_companies(self):
        lst = wl.create(self.conn, '', {'name': 'Grenzen'})
        with self.assertRaisesRegex(LookupError, 'gibt es nicht'):
            wl.add(self.conn, lst['id'], '', {'lead_ids': [999]})
        with self.assertRaises(ValueError):
            wl.add(self.conn, lst['id'], '', {'lead_ids': ['1']})
        with self.assertRaises(ValueError):
            wl.add(self.conn, lst['id'], '', {'lead_ids': [True]})
        with mock.patch.object(wl, 'MAX_ITEMS', 2):
            ids = [self.lead(f'Firma {i} Fiktiv') for i in range(3)]
            wl.add(self.conn, lst['id'], '', {'lead_ids': ids[:2]})
            with self.assertRaisesRegex(ValueError, 'höchstens 2'):
                wl.add(self.conn, lst['id'], '', {'lead_ids': [ids[2]]})
        with self.assertRaises(ValueError):
            wl.create(self.conn, '', {'name': 'x' * 81})

    def test_delete_and_merge_of_companies_reach_lists(self):
        a, b, c = self.lead('Merge Fiktiv GmbH'), self.lead('Merge Fiktiv'), self.lead('Weg Fiktiv AG')
        l1, l2 = wl.create(self.conn, '', {'name': 'Eins'}), wl.create(self.conn, '', {'name': 'Zwei'})
        wl.add(self.conn, l1['id'], '', {'lead_ids': [a, b, c]})
        wl.add(self.conn, l2['id'], '', {'lead_ids': [b]})
        merge_leads(self.conn, a, b)
        self.conn.execute('DELETE FROM leads WHERE id=?', (c,))
        self.conn.commit()
        self.assertEqual([i['lead_id'] for i in wl.view(self.conn, l1['id'])['items']], [a], 'Dublette einmal, gelöschte Firma weg')
        self.assertEqual([i['lead_id'] for i in wl.view(self.conn, l2['id'])['items']], [a], 'Eintrag der Dublette übernommen')

    def test_unshare_gives_the_list_to_the_person(self):
        team = wl.create(self.conn, 'user:1', {'name': 'Team', 'shared': True})
        wl.update(self.conn, team['id'], 'user:2', {'shared': False})
        self.assertEqual(wl.lists(self.conn, 'user:1')['lists'], [])
        self.assertEqual([x['name'] for x in wl.lists(self.conn, 'user:2')['lists']], ['Team'])


class MigrationTests(unittest.TestCase):
    def test_schema_58_gets_watchlists(self):
        self.assertGreaterEqual(SCHEMA_VERSION, 59)
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        try:
            db = Path(tmp.name) / 'alt.sqlite3'
            prepare_database(db)
            with contextlib.closing(sqlite3.connect(db)) as raw, raw:
                raw.execute("INSERT INTO leads(company) VALUES ('Alt GmbH')")
                raw.execute('DROP TABLE watchlist_items')
                raw.execute('DROP TABLE watchlists')
                raw.execute('PRAGMA user_version = 58')
            self.assertTrue(prepare_database(db), 'Sicherung vor der Migration')
            prepare_database(db)
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                self.assertTrue({'list_id', 'lead_id', 'note', 'added_by', 'added_at'} <= {r[1] for r in conn.execute('PRAGMA table_info(watchlist_items)')})
                self.assertEqual(conn.execute('SELECT company FROM leads').fetchone()[0], 'Alt GmbH')
        finally:
            cleanup_tmp(tmp)


class WorkbenchTests(Db):
    def test_steps_per_company_with_partial_failure_and_lock(self):
        a = self.lead('Teilfehler Fiktiv GmbH', website='https://teil.example')
        g = self.lead('Gesperrt Fiktiv KG', stage='gesperrt')
        jid = jobs.submit(self.conn, 'lead_imprint', 'Impressum', [
            {'key': f'a{a}', 'kind': 'lead_imprint', 'label': 'Impressum Teil', 'payload': {'lead_id': a}},
            {'key': f'g{g}', 'kind': 'lead_imprint', 'label': 'Impressum Gesperrt', 'payload': {'lead_id': g}}], start=False)[0]['id']
        jid2 = jobs.submit(self.conn, 'lead_imprint', 'Zweiter Lauf', [{'key': f'b{a}', 'kind': 'lead_imprint', 'label': 'Startseite', 'payload': {'lead_id': a}}], start=False)[0]['id']
        sweep = jobs.submit(self.conn, 'sweep', 'Sammelsuche', [{'key': 's1', 'kind': 'sweep_source', 'label': 'Quelle OSM', 'payload': {'sweep_id': 1}}], start=False)[0]['id']
        self.conn.execute("UPDATE research_tasks SET status='failed', last_error='HTTP 403' WHERE job_id=? AND task_key=?", (jid, f'a{a}'))
        self.conn.execute("UPDATE research_tasks SET status='done' WHERE job_id=?", (jid2,))
        self.conn.commit()
        d = aa.research_workspace(self.conn)
        by = {c['company']: c for c in d['companies']}
        self.assertEqual(by['Teilfehler Fiktiv GmbH']['state'], 'teilfehler')
        self.assertEqual(by['Teilfehler Fiktiv GmbH']['last_error'], 'HTTP 403')
        self.assertEqual(sorted(by['Teilfehler Fiktiv GmbH']['jobs']), sorted([jid, jid2]), 'alle Aufträge der Firma an einer Stelle')
        self.assertTrue(by['Gesperrt Fiktiv KG']['locked'])
        self.assertEqual([j['id'] for j in d['jobs'] if j['without_company']], [sweep])
        self.assertEqual(d['companies'][0]['state'], 'teilfehler', 'Fehler zuerst')

    def test_empty_and_read_only(self):
        before = self.conn.total_changes
        self.assertEqual(aa.research_workspace(self.conn)['companies'], [])
        aa.signal_monitor(self.conn)
        aa.geo_view(self.conn)
        aa.kennzahlen(self.conn)
        self.assertEqual(self.conn.total_changes, before, 'Ansichten schreiben nichts')


class SignalTests(Db):
    def sig(self, lid, days, polarity='pro', status='ungeprueft', suppressed=0, published=True):
        when = (dt.date(2026, 12, 15) - dt.timedelta(days=days)).isoformat()
        self.conn.execute("""INSERT INTO buying_signals(lead_id, kind, category, title, polarity, status, suppressed, published_at, found_at, evidence)
                             VALUES (?, 'job', 'personal', ?, ?, ?, ?, ?, ?, 'Wir suchen Verstärkung')""",
                          (lid, f'Signal {days}', polarity, status, suppressed, when if published else '', when))
        self.conn.commit()

    def test_trend_and_exclusions(self):
        up, down, new = self.lead('Steigend Fiktiv GmbH'), self.lead('Fallend Fiktiv GmbH'), self.lead('Neu Fiktiv GmbH')
        for d in (5, 20, 60):
            self.sig(up, d)
        self.sig(up, 120)
        self.sig(down, 30)
        for d in (100, 130):
            self.sig(down, d)
        self.sig(new, 10, published=False)
        self.sig(new, 15, status='verworfen')
        self.sig(new, 16, suppressed=1)
        self.sig(new, 400)
        d = aa.signal_monitor(self.conn, today=dt.date(2026, 12, 15))
        by = {c['company']: c for c in d['companies']}
        self.assertEqual(by['Steigend Fiktiv GmbH']['trend'], 'zunehmend')
        self.assertEqual(by['Fallend Fiktiv GmbH']['trend'], 'abnehmend')
        self.assertEqual(by['Neu Fiktiv GmbH']['trend'], 'neu')
        self.assertEqual(by['Neu Fiktiv GmbH']['pro'], 1, 'verworfen, unterdrückt und älter als 12 Monate zählen nicht')
        self.assertEqual(by['Neu Fiktiv GmbH']['undated'], 1)
        self.assertFalse(by['Neu Fiktiv GmbH']['best']['dated'], 'Funddatum ist als solches gekennzeichnet')
        self.assertEqual(len(d['months']), 12)
        self.assertEqual(d['months'][-1], '2026-12')
        self.assertEqual(sum(t['pro'] + t['contra'] for t in d['timeline']), d['signals'])
        self.assertEqual(d['companies'][0]['company'], 'Steigend Fiktiv GmbH')


class GeoTests(Db):
    def test_places_from_postcode_without_network(self):
        self.lead('Stuttgart A Fiktiv', zip='70173', city='Stuttgart')
        self.lead('Stuttgart B Fiktiv', zip='70173')
        self.lead('Hamburg Fiktiv', city='Hamburg')
        self.lead('Ohne Ort Fiktiv')
        with mock.patch('urllib.request.urlopen', side_effect=AssertionError('kein Abruf')):
            d = aa.geo_view(self.conn)
        self.assertTrue(d['available'])
        places = {p['name']: p for p in d['places']}
        self.assertEqual(len(places['Stuttgart']['companies']), 2)
        self.assertEqual({c['by'] for c in places['Hamburg']['companies']}, {'Ort'})
        self.assertEqual(d['without'], 1)
        self.assertEqual(d['total'], 4)
        for p in d['places']:
            self.assertTrue(47 < p['lat'] < 56 and 5 < p['lon'] < 16)


class KpiTests(Db):
    def test_no_rate_without_denominator(self):
        d = aa.kennzahlen(self.conn)
        self.assertTrue(all(r['pct'] is None and r['hint'] == 'keine Basis' for r in d['research'] + d['sales'] if not r['n']))
        a = self.lead('Gewonnen Fiktiv GmbH', stage='gewonnen')
        self.lead('Verloren Fiktiv GmbH', stage='verloren')
        self.lead('Recherche Fiktiv GmbH')
        d = aa.kennzahlen(self.conn)
        won = next(r for r in d['sales'] if r['label'] == 'Gewonnen')
        self.assertEqual((won['k'], won['n'], won['pct']), (1, 2, 50))
        self.assertEqual(sum(s['count'] for s in d['funnel']), 3)
        self.assertIsNotNone(a)


class HttpTests(unittest.TestCase):
    """Mehrmandantenserver: zwei Konten derselben Organisation, eine zweite Organisation, Rolle „lesen“."""

    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = tenancy.Directory(Path(self.tmp.name) / 'm')
        self.dir.create('nord', 'Nord')
        self.dir.create('sued', 'Süd')
        for user, org, role in (('erika', 'nord', 'vertrieb'), ('jonas', 'nord', 'vertrieb'), ('lena', 'nord', 'lesen'), ('toni', 'sued', 'vertrieb')):
            accounts.create_account(self.dir, user, PW)
            accounts.set_membership(self.dir, user, org, role)
        with connect(self.dir.path_for('nord')) as c:
            self.lead = c.execute("INSERT INTO leads(company, zip) VALUES ('Nord Fiktiv GmbH', '20095')").lastrowid
            c.commit()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(self.dir))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.h = {'Origin': self.base}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        auth._FAILS.clear()
        cleanup_tmp(self.tmp)

    def client(self, user):
        c = Client(self.base)
        self.assertEqual(c.login(user)[0], 200)
        return c

    def test_lists_per_account_and_organisation(self):
        erika, jonas, lena, toni = (self.client(u) for u in ('erika', 'jonas', 'lena', 'toni'))
        st, d, _ = erika.call('/api/listen', 'POST', {'name': 'Erikas Liste'}, headers=self.h)
        self.assertEqual(st, 201, d)
        self.assertTrue(d['mine'])
        st, d, _ = erika.call(f"/api/listen/{d['id']}/firmen", 'POST', {'lead_ids': [self.lead]}, headers=self.h)
        self.assertEqual((st, d['count']), (200, 1), d)
        lid = d['id']
        self.assertEqual(jonas.call('/api/listen')[1]['lists'], [])
        self.assertEqual(jonas.call(f'/api/listen/{lid}')[0], 404, 'fremde persönliche Liste: nicht gefunden')
        self.assertEqual(toni.call(f'/api/listen/{lid}')[0], 404, 'andere Organisation')
        self.assertEqual(erika.call(f'/api/listen?firma={self.lead}')[1]['lists'][0]['contains'], True)
        st, d, _ = erika.call('/api/listen', 'POST', {'name': 'Team', 'shared': True}, headers=self.h)
        self.assertEqual(st, 201, d)
        self.assertEqual([x['name'] for x in lena.call('/api/listen')[1]['lists']], ['Team'], 'lesen sieht geteilte Listen')
        self.assertEqual(lena.call('/api/listen', 'POST', {'name': 'Lena'}, headers=self.h)[0], 403, 'lesen legt keine Listen an')
        for path in ('/api/ansichten/recherche', '/api/ansichten/signale', '/api/ansichten/karte', '/api/ansichten/kennzahlen'):
            st, d, _ = toni.call(path)
            self.assertEqual(st, 200, path)
            self.assertNotIn('Nord Fiktiv GmbH', json.dumps(d, ensure_ascii=False), f'{path}: nur eigene Organisation')
        st, d, _ = erika.call('/api/ansichten/karte')
        self.assertIn('Nord Fiktiv GmbH', json.dumps(d, ensure_ascii=False))

    def test_views_need_login(self):
        c = Client(self.base)
        for path in ('/api/listen', '/api/ansichten/karte'):
            self.assertIn(c.call(path)[0], (401, 302, 303), path)


if __name__ == '__main__':
    unittest.main()
