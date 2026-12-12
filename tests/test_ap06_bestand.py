"""AP06 (2.0.0-dev91): Abgleich der Quellen und ehrliche Abdeckungsanzeige – D1.

Abnahme laut Plan:
- Regressionstests für Konfliktfälle (gleiche Domain, anderer Rechtsträger; gleiche Nummer, anderes Gericht).
- Anzeige nennt Quelle und Stand der Statistik.
Alle Firmen, LEIs, Domains und Zahlen sind erfunden; keine Netzabfragen.
"""
import contextlib
import json
import sqlite3
import sys
import tempfile
import threading
import time
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import bestand  # noqa: E402
from sales_tool import industries as ind  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.research import catalog as cat  # noqa: E402
from sales_tool.research import jobs  # noqa: E402
from sales_tool.server import make_handler  # noqa: E402


def lei(prefix):
    base = (prefix.upper() + '0' * 18)[:18]
    check = 98 - int(''.join(str(int(c, 36)) for c in base + '00')) % 97
    return f'{base}{check:02d}'


L1, L2, L3 = lei('APSECHSEINS'), lei('APSECHSZWEI'), lei('APSECHSDREI')
LEVEL1 = ('LEI,Entity.LegalName,Entity.LegalAddress.City,Entity.LegalAddress.PostalCode,Entity.LegalAddress.Country,'
          'Entity.EntityStatus,Entity.RegistrationAuthority.RegistrationAuthorityEntityID,Registration.RegistrationStatus,Registration.LastUpdateDate\n'
          f'{L1},Fiktiv Metallbau GmbH,Stuttgart,70173,DE,ACTIVE,HRB 700001,ISSUED,2026-10-01T00:00:00Z\n'
          f'{L2},Fiktiv Verwaltungs GmbH,Stuttgart,70174,DE,ACTIVE,HRB 700099,ISSUED,2026-10-01T00:00:00Z\n'
          f'{L3},Fiktiv Spedition AG,Berlin,10115,DE,ACTIVE,HRB 123456,ISSUED,2026-10-01T00:00:00Z\n')


def item(**kw):
    base = {'source': 'crm', 'id': '1', 'name': '', 'website': '', 'zip': '', 'city': '', 'legal_form': '', 'lei': '', 'register_id': '',
            'register_court': '', 'land': '08'}
    return {**base, **kw}


class CompareTests(unittest.TestCase):
    """Regressionstests der Konfliktfälle und Identitätsstufen."""

    def test_same_domain_other_legal_entity_is_conflict(self):
        a = item(name='Fiktiv Holz GmbH & Co. KG', website='https://holz.example', zip='70173', city='Stuttgart')
        b = item(source='osm', id='node/1', name='Fiktiv Holz Verwaltungs GmbH', website='holz.example/impressum', zip='70173', city='Stuttgart')
        verdict, stufe, reason = bestand.compare(a, b)
        self.assertEqual((verdict, stufe), ('konflikt', 'domain_adresse'), reason)
        self.assertIn('anderer Rechtsträger', reason)
        c = item(name='Fiktiv Marke', website='https://marke.example', zip='70173', city='Stuttgart')
        d = item(source='osm', id='node/2', name='Ganz Anderer Träger gGmbH', website='marke.example', zip='70173', city='Stuttgart')
        self.assertEqual(bestand.compare(c, d)[0], 'konflikt')
        e = item(name='Fiktiv Holz GmbH', website='holz.example', register_id='HRB 1', register_court='Amtsgericht Stuttgart', zip='70173')
        f = item(source='gleif', id=L1, name='Fiktiv Holz GmbH', website='holz.example', register_id='HRB 2', zip='70173')
        self.assertEqual(bestand.compare(e, f)[0], 'konflikt', 'gleiche Domain, andere Registernummer')

    def test_same_number_other_court_is_conflict(self):
        a = item(name='Fiktiv Bau GmbH', register_id='HRB 4711', register_court='Amtsgericht Stuttgart', zip='70173', city='Stuttgart')
        b = item(id='2', name='Fiktiv Bau GmbH', register_id='Amtsgericht München HRB 4711', register_court='Amtsgericht München',
                 zip='70173', city='Stuttgart')
        verdict, stufe, reason = bestand.compare(a, b)
        self.assertEqual((verdict, stufe), ('konflikt', 'register'))
        self.assertIn('anderes Registergericht', reason)

    def test_identity_stages(self):
        self.assertEqual(bestand.compare(item(lei=L1, name='A'), item(source='gleif', id=L1, lei=L1, name='B'))[:2], ('gleich', 'lei'))
        self.assertIsNone(bestand.compare(item(lei=L1, name='Fiktiv A GmbH', zip='70173'), item(source='gleif', id=L2, lei=L2, name='Fiktiv A GmbH', zip='70173')))
        reg = bestand.compare(item(name='Fiktiv Bau GmbH', register_id='HRB 4711', register_court='Amtsgericht Stuttgart', zip='70173'),
                              item(source='gleif', id=L1, name='Fiktiv Bau GmbH', register_id='HRB 4711', zip='70173'))
        self.assertEqual(reg[:2], ('gleich', 'register'))
        dom = bestand.compare(item(name='Fiktiv Elektro GmbH', website='https://www.elektro.example', zip='70173', city='Stuttgart'),
                              item(source='osm', id='node/3', name='Fiktiv Elektro', website='elektro.example', zip='70173', city='Stuttgart'))
        self.assertEqual(dom[:2], ('gleich', 'domain_adresse'))
        branch = bestand.compare(item(name='Fiktiv Elektro GmbH', website='elektro.example', zip='70173', city='Stuttgart'),
                                 item(source='osm', id='node/4', name='Fiktiv Elektro', website='elektro.example', zip='10115', city='Berlin'))
        self.assertEqual(branch[0], 'pruefen', 'gleiche Domain, anderer Ort: Niederlassung prüfen')
        name = bestand.compare(item(name='Fiktiv Bäckerei Sonne', zip='70173', city='Stuttgart'),
                               item(source='osm', id='node/5', name='Fiktiv Baeckerei Sonne', zip='70173', city='Stuttgart'))
        self.assertEqual(name[:2], ('pruefen', 'name_adresse'), 'Name und Anschrift allein machen nie „gleich“')
        self.assertIsNone(bestand.compare(item(name='Fiktiv Anker Café', website='facebook.com/a', zip='70173', city='Stuttgart'),
                                          item(source='osm', id='node/6', name='Fiktiv Blumenladen Rosa', website='facebook.com/b', zip='70173', city='Stuttgart')))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'ap06.sqlite3'
        self.conn = connect(self.db)
        init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def seed(self):
        c = self.conn
        lead = lambda **kw: c.execute(f"INSERT INTO leads({','.join(kw)}) VALUES ({','.join('?' * len(kw))})", tuple(kw.values())).lastrowid  # noqa: E731
        self.metall = lead(company='Fiktiv Metallbau GmbH', website='https://metallbau.example', zip='70173', city='Stuttgart',
                           register_court='Amtsgericht Stuttgart', register_number='HRB 700001')
        self.kg = lead(company='Fiktiv Holz GmbH & Co. KG', website='https://holz.example', zip='70173', city='Stuttgart')
        self.sperre = lead(company='Fiktiv Gesperrt KG', website='https://gesperrt.example', zip='10115', city='Berlin', permission='nicht_kontaktieren')
        rows = [('node/1', 'Fiktiv Metallbau', 'craft', 'metal_construction', 'https://metallbau.example', '70173', 'Stuttgart'),
                ('node/2', 'Fiktiv Holz Verwaltungs GmbH', 'office', 'company', 'holz.example', '70173', 'Stuttgart'),
                ('node/3', 'Fiktiv Elektro Ohnegleich', 'craft', 'electrician', '', '10115', 'Berlin'),
                ('node/4', 'Fiktiv Gesperrt KG', 'shop', 'bakery', 'gesperrt.example', '10115', 'Berlin'),
                ('node/5', 'Fiktiv Spedition AG', 'office', 'logistics', '', '10115', 'Berlin'),
                ('way/6', 'Fiktiv Ohne Adresse', 'shop', 'bakery', '', '', '')]
        c.executemany("INSERT INTO osm_places(osm_id, name, kind_key, kind, website, zip, city, import_id) VALUES (?,?,?,?,?,?,?,1)", rows)
        c.commit()
        path = Path(self.tmp.name) / 'l1.csv'
        path.write_text(LEVEL1, encoding='utf-8')
        res = cat.import_file(cat.catalog_path(self.db), path, 'golden', ('DE',), filename='l1.csv')
        self.assertEqual(res['status'], 'fertig', res.get('error'))


class RunTests(Base):
    def test_cancelled_refresh_keeps_published_counts_and_links(self):
        self.seed()
        first = bestand.run(self.conn, self.db)
        published = bestand.coverage(self.conn)
        previous_links = bestand.links(self.conn)
        self.assertTrue(previous_links)
        self.conn.execute('DELETE FROM osm_places')
        self.conn.commit()
        aborted = bestand.run(self.conn, self.db, cancelled=lambda: True)
        self.assertEqual(aborted['status'], 'abgebrochen')
        current = bestand.coverage(self.conn)
        self.assertEqual(current['lauf']['id'], first['run_id'])
        self.assertEqual(current['letzter_versuch']['status'], 'abgebrochen')
        self.assertEqual(current['laender'], published['laender'])
        self.assertEqual(bestand.links(self.conn), previous_links)

    def test_older_completion_cannot_replace_a_newer_publication(self):
        self.seed()
        older = self.conn.execute('INSERT INTO bestand_runs DEFAULT VALUES').lastrowid
        self.conn.commit()
        latest = bestand.run(self.conn, self.db)
        published = bestand.links(self.conn)
        self.assertTrue(published)
        bestand._finish(self.conn, older, 0, [], {}, {}, 'fertig')
        self.assertEqual(bestand.coverage(self.conn)['lauf']['id'], latest['run_id'])
        self.assertEqual(bestand.links(self.conn), published)

    def test_cancelled_first_run_does_not_publish_a_zero_coverage(self):
        bestand.load_statistik(self.conn, 'Berlin;500', 'Teststatistik', 'CC0', '2025')
        bestand.run(self.conn, self.db, cancelled=lambda: True)
        view = bestand.coverage(self.conn)
        self.assertIsNone(view['lauf'])
        self.assertEqual(view['laender'], [])
        self.assertEqual(view['statistik']['quelle'], 'Teststatistik')

    def test_partial_links_from_an_older_version_are_hidden_until_refresh(self):
        self.seed()
        bestand.run(self.conn, self.db)
        aborted = self.conn.execute("INSERT INTO bestand_runs(status) VALUES('abgebrochen')").lastrowid
        self.conn.execute('UPDATE bestand_links SET run_id=?', (aborted,))
        self.conn.commit()
        self.assertIsNone(bestand.coverage(self.conn)['lauf'])
        self.assertEqual(bestand.links(self.conn), [])
        restored = bestand.run(self.conn, self.db)
        self.assertEqual(bestand.coverage(self.conn)['lauf']['id'], restored['run_id'])
        self.assertTrue(bestand.links(self.conn))

    def test_write_failure_rolls_back_links_and_publication(self):
        self.seed()
        first = bestand.run(self.conn, self.db)
        published = bestand.links(self.conn)
        self.conn.execute("CREATE TRIGGER stop_links BEFORE INSERT ON bestand_links BEGIN SELECT RAISE(ABORT,'Testfehler'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            bestand.run(self.conn, self.db)
        self.assertEqual(bestand.coverage(self.conn)['lauf']['id'], first['run_id'])
        self.assertEqual(bestand.links(self.conn), published)

    def test_run_links_sources_and_changes_nothing(self):
        self.seed()
        before = [dict(r) for r in self.conn.execute('SELECT * FROM leads ORDER BY id')]
        res = bestand.run(self.conn, self.db)
        self.assertEqual(res['status'], 'fertig')
        self.assertEqual(res['datensaetze'], {'crm': 3, 'osm': 6, 'gleif': 3})
        got = {(r['a_source'], r['a_id'], r['b_source'], r['b_id']): r for r in bestand.links(self.conn)}
        self.assertEqual(got[('crm', str(self.metall), 'osm', 'node/1')]['verdict'], 'gleich')
        self.assertEqual(got[('crm', str(self.metall), 'gleif', L1)]['stufe'], 'register')
        self.assertEqual(got[('crm', str(self.kg), 'osm', 'node/2')]['verdict'], 'konflikt')
        self.assertEqual(got[('osm', 'node/5', 'gleif', L3)]['verdict'], 'pruefen', 'OSM↔GLEIF nur über Name und Anschrift')
        self.assertTrue(all(r['evidence']['a'] and r['evidence']['b'] for r in got.values()), 'jede Verknüpfung mit Beleg')
        after = [dict(r) for r in self.conn.execute('SELECT * FROM leads ORDER BY id')]
        self.assertEqual(before, after, 'kein Feld geändert, keine Firma angelegt')
        cov = bestand.coverage(self.conn)
        bw = next(r for r in cov['laender'] if r['land'] == '08')
        self.assertEqual((bw['crm'], bw['osm'], bw['gleif']), (2, 2, 2))
        self.assertEqual(bw['eindeutig'], 4, 'Metallbau CRM=OSM=GLEIF zählt einmal; Konflikt zählt doppelt')
        self.assertIn('nicht berechenbar', bw['text'])
        self.assertIsNone(bw['anteil'])
        ohne = next(r for r in cov['laender'] if r['land'] == bestand.UNKNOWN)
        self.assertEqual(ohne['osm'], 1)
        elektro = ind.INDUSTRIES['elektro']['label']
        self.assertIn(elektro, bw['fehlende_branchen'])  # in BW keine Elektro-Betriebe im OSM-Bestand
        self.assertNotIn(elektro, next(r for r in cov['laender'] if r['land'] == '11')['fehlende_branchen'])
        self.assertTrue(cov['nicht_zaehlbar'] is not None)
        res2 = bestand.run(self.conn, self.db)
        self.assertEqual(res2['verknuepfungen'], res['verknuepfungen'], 'zweiter Lauf ersetzt, verdoppelt nicht')

    def test_statistics_need_source_license_and_date(self):
        self.seed()
        bestand.run(self.conn, self.db)
        for meta in (('', 'dl-de/by-2-0', '2025'), ('Unternehmensregister (erfunden)', '', '2025'), ('Quelle', 'Lizenz', '')):
            with self.assertRaises(ValueError):
                bestand.load_statistik(self.conn, 'Baden-Württemberg;100', *meta)
        with self.assertRaises(ValueError):
            bestand.load_statistik(self.conn, 'Bundesland;Betriebe\nAtlantis;5', 'Q', 'L', 'S')
        bestand.load_statistik(self.conn, 'Bundesland;Betriebe\nBaden-Württemberg;1.000\n11;2', 'Erfundene Teststatistik', 'CC0', '31.12.2025',
                               'test.csv')
        cov = bestand.coverage(self.conn)
        self.assertEqual(cov['statistik']['quelle'], 'Erfundene Teststatistik')
        self.assertEqual(cov['statistik']['stand'], '31.12.2025')
        bw = next(r for r in cov['laender'] if r['land'] == '08')
        self.assertEqual(bw['text'], 'bekannt 4 von etwa 1.000 Betrieben laut Statistik')
        be = next(r for r in cov['laender'] if r['land'] == '11')
        self.assertIn('mehr als die Statistik', be['text'])

    def test_local_search_skips_suppressed(self):
        self.seed()
        add_suppression(self.conn, 'domain', 'gesperrt.example', 'Widerspruch')
        res = bestand.search(self.conn, self.db, 'Fiktiv')
        names = [i['name'] for i in res['items']]
        self.assertNotIn('Fiktiv Gesperrt KG', names)
        self.assertIn('Fiktiv Spedition AG', names)
        self.assertGreaterEqual(res['osm'], 5)
        self.assertEqual(bestand.search(self.conn, self.db, 'ab')['items'], [])
        self.assertEqual(bestand.summary(self.conn, self.db), {'osm': 6, 'gleif': 3, 'crm': 3})

    def test_empty_sources(self):
        res = bestand.run(self.conn, self.db)
        self.assertEqual(res['datensaetze'], {'crm': 0, 'osm': 0, 'gleif': 0})
        self.assertEqual(bestand.coverage(self.conn)['laender'], [])


class ApiTests(Base):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        jobs.stop_workers(str(self.db))
        super().tearDown()

    def call(self, method, path, body=None):
        c = HTTPConnection('127.0.0.1', self.port, timeout=40)
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'Host': f'127.0.0.1:{self.port}'}
        data = None
        if body is not None:
            headers['Content-Type'] = 'application/json'
            data = json.dumps(body).encode()
        c.request(method, path, body=data, headers=headers)
        r = c.getresponse()
        out = json.loads(r.read() or b'{}')
        c.close()
        return r.status, out

    def test_job_coverage_links_statistics(self):
        self.seed()
        st, job = self.call('POST', '/api/abdeckung/abgleich', {})
        self.assertEqual(st, 202, job)
        jobs.run_until_idle(str(self.db), kinds=['bestand_abgleich'])
        deadline = time.monotonic() + 30  # der Auftrag kann auch vom gestarteten Worker übernommen worden sein
        while True:
            st, d = self.call('GET', '/api/abdeckung')
            if d.get('lauf') or time.monotonic() > deadline:
                break
            time.sleep(0.2)
        self.assertEqual(st, 200, d)
        self.assertEqual(d['lauf']['status'], 'fertig')
        self.assertEqual(d['kurz'], {'osm': 6, 'gleif': 3, 'crm': 3})
        st, conf = self.call('GET', '/api/abdeckung/verknuepfungen?art=konflikt')
        self.assertEqual([c['stufe'] for c in conf], ['domain_adresse'])
        self.assertEqual(self.call('GET', '/api/abdeckung/verknuepfungen?art=x')[0], 400)
        st, r = self.call('POST', '/api/abdeckung/statistik', {'text': 'Berlin;10', 'quelle': 'Q', 'lizenz': ''})
        self.assertEqual(st, 400, r)
        st, r = self.call('POST', '/api/abdeckung/statistik', {'text': 'Berlin;10', 'quelle': 'Erfunden', 'lizenz': 'CC0', 'stand': '2025'})
        self.assertEqual((st, r['laender']), (200, 1))
        self.assertEqual(self.call('GET', '/api/abdeckung')[1]['statistik']['lizenz'], 'CC0')
        self.assertEqual(self.call('DELETE', '/api/abdeckung/statistik')[0], 200)
        self.assertIsNone(self.call('GET', '/api/abdeckung')[1]['statistik'])
        st, s = self.call('GET', '/api/abdeckung/suche?q=Spedition')
        self.assertEqual([i['source'] for i in s['items']], ['osm', 'gleif'])
        # /api/bestand gehört der Kundenbetreuung (care.py); der Abgleich darf sie nicht verdecken.
        st, care = self.call('GET', '/api/bestand')
        self.assertEqual(st, 200)
        self.assertNotIn('laender', care)


class MigrationTests(unittest.TestCase):
    def test_schema_53_gets_bestand_tables(self):
        from sales_tool.server import SCHEMA_VERSION, prepare_database
        self.assertGreaterEqual(SCHEMA_VERSION, 54)
        tmp = tempfile.TemporaryDirectory()
        try:
            db = Path(tmp.name) / 'alt.sqlite3'
            prepare_database(db)
            with contextlib.closing(sqlite3.connect(db)) as raw, raw:
                raw.execute("INSERT INTO leads(company) VALUES ('Alt Fiktiv GmbH')")
                for t in ('bestand_links', 'bestand_runs', 'bestand_statistik'):
                    raw.execute(f'DROP TABLE {t}')
                raw.execute('PRAGMA user_version = 53')
            self.assertTrue(prepare_database(db), 'Sicherung vor der Migration')
            prepare_database(db)
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                self.assertTrue({'bestand_links', 'bestand_runs', 'bestand_statistik'} <= tables)
                self.assertEqual(conn.execute('SELECT company FROM leads').fetchone()[0], 'Alt Fiktiv GmbH')
        finally:
            cleanup_tmp(tmp)


if __name__ == '__main__':
    unittest.main()
