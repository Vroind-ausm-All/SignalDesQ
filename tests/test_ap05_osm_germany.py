"""AP05 (D0/D1): OpenStreetMap-Bestand zählen und einlesen – mit erfundenem Auszug, ohne Netzwerk.

Abnahme:
- Zählung über einen synthetischen .osm.pbf: Betriebe, mit Website, mit Rechtsform im Namen, je Bundesland; nur Zahlen.
- Einlesen bricht bei der Speichergrenze sauber ab (Status, Meldung, gespeicherter Fortschritt) und setzt dort fort – mit
  demselben Ergebnis wie ein Lauf ohne Unterbrechung. Gleiches für Abbruch durch den Nutzer und für die zweite Phase.
- docs/bench/d0-osm.json kennzeichnet Deutschland als „nicht gemessen“ oder trägt Zahlen je Bundesland; die Messung am
  erfundenen Auszug ist als synthetisch benannt.
- Schema 52 → 53 mit Sicherung vor der Migration.
"""
import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / 'tools'))
import osm_d0  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import gemeinden as gm  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.research import osm_local as ol  # noqa: E402

# Erfundene Betriebe; Lage und PLZ echter Orte nur zur Bundesland-Zuordnung
NODES = [
    (1, 48.8001, 9.1753, {'name': 'Elektro Fiktiv GmbH', 'craft': 'electrician', 'addr:postcode': '70191', 'website': 'elektro-fiktiv.example'}),
    (2, 48.1374, 11.5755, {'name': 'Bäckerei Beispiel', 'shop': 'bakery', 'addr:postcode': '80331'}),
    (3, 53.5503, 9.9930, {'name': 'Hafen Daten AG', 'office': 'company', 'addr:postcode': '20095'}),
    (4, 51.3400, 12.3700, {'name': 'Werkstatt Ost', 'shop': 'car_repair'}),                     # ohne PLZ: Lage → Sachsen
    (5, 47.2600, 11.3900, {'name': 'Tirol Technik GmbH', 'office': 'it', 'addr:country': 'AT', 'addr:postcode': '6020'}),
    (6, 48.8002, 9.1754, {'name': 'Spielplatz Mitte', 'leisure': 'playground'}),               # kein Betrieb
    (7, 48.8003, 9.1755, {'shop': 'kiosk'}),                                                   # ohne Namen
    (8, 54.5000, 5.0000, {'name': 'Nordsee Fiktiv', 'shop': 'boat'}),                          # weit weg von jedem Ort
    (9, 48.8100, 9.1800, {}),                                                                 # erster Punkt des Umrisses
    (10, 48.8101, 9.1801, {}),
]
WAYS = [(77, {'name': 'Autohaus Umriss KG', 'shop': 'car'}, [9, 10])]                        # ohne PLZ, ohne Lage: unbekannt


class Base(unittest.TestCase):
    def setUp(self):
        gm._STATE['rows'] = None  # echtes Ortsverzeichnis (andere Tests setzen ein verkleinertes)
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.conns = []

    def tearDown(self):
        for c in self.conns:
            c.close()
        cleanup_tmp(self.tmp)

    def db(self, name='o.sqlite3'):
        conn = connect(str(self.dir / name))
        init_db(conn)
        self.conns.append(conn)
        return conn

    def synth(self, n=3000, per_block=400, name='s.osm.pbf'):
        return osm_d0.write_pbf(self.dir / name, *osm_d0.synthetic(n, seed=11), per_block=per_block)


class CountTests(Base):
    def test_measurement_preserves_state_names_with_a_different_console_encoding(self):
        pbf = osm_d0.write_pbf(self.dir / 'hand.osm.pbf', NODES, WAYS)
        with patch.dict('os.environ', PYTHONIOENCODING='ascii'):
            counted = osm_d0._run('count', pbf)
        self.assertEqual(counted['je_bundesland']['Baden-Württemberg']['betriebe'], 1)

    def test_counts_per_state_from_synthetic_extract(self):
        pbf = osm_d0.write_pbf(self.dir / 'hand.osm.pbf', NODES, WAYS)
        res = ol.count_pbf(pbf)
        self.assertEqual(res['gesamt'], {'betriebe': 7, 'mit_website': 1, 'mit_rechtsform': 4})
        land = res['je_bundesland']
        self.assertEqual(land['Baden-Württemberg'], {'betriebe': 1, 'mit_website': 1, 'mit_rechtsform': 1})
        self.assertEqual(land['Bayern'], {'betriebe': 1, 'mit_website': 0, 'mit_rechtsform': 0})
        self.assertEqual(land['Hamburg']['mit_rechtsform'], 1)
        self.assertEqual(land['Sachsen']['betriebe'], 1)
        self.assertEqual(land['Ausland']['betriebe'], 1)
        self.assertEqual(land['unbekannt']['betriebe'], 2)
        self.assertEqual(len(land), 18)  # 16 Länder, Ausland, unbekannt – auch mit 0
        self.assertEqual(land['Bremen']['betriebe'], 0)
        self.assertEqual(res['zuordnung'], {'plz': 3, 'koordinate': 1, 'ausland': 1, 'unbekannt': 2})
        text = json.dumps(res, ensure_ascii=False)
        for name in ('Elektro', 'Bäckerei', 'Hafen', 'Autohaus', 'example', '70191'):
            self.assertNotIn(name, text)  # nur Zahlen, keine Namen, Adressen oder Websites

    def test_state_lookup_from_postcode_and_location(self):
        self.assertEqual(gm.land_of_postcode('70191'), 'Baden-Württemberg')
        self.assertEqual(gm.land_of_postcode('10115'), 'Berlin')
        self.assertEqual(gm.land_of_postcode('99999'), '')
        self.assertEqual(gm.land_of_postcode('7019'), '')
        self.assertEqual(gm.land_near(51.34, 12.37), 'Sachsen')
        self.assertEqual(gm.land_near(54.5, 5.0), '')
        self.assertEqual(gm.land_near(None, None), '')

    def test_larger_synthetic_extract_counts_every_business_once(self):
        pbf = self.synth(3000)
        res = ol.count_pbf(pbf)
        imported = ol.import_file(self.db(), pbf, 's.osm.pbf')
        self.assertEqual(res['gesamt']['betriebe'], imported['places'])
        self.assertEqual(sum(v['betriebe'] for v in res['je_bundesland'].values()), res['gesamt']['betriebe'])
        self.assertEqual(sum(res['zuordnung'].values()), res['gesamt']['betriebe'])
        self.assertGreater(res['je_bundesland']['Bayern']['betriebe'], 0)


class ResumeTests(Base):
    def rows(self, conn):
        return sorted(tuple(r) for r in conn.execute('SELECT osm_id, name, zip, zip_guess, website, round(lat, 6), round(lon, 6) FROM osm_places'))

    def reference(self, pbf):
        conn = self.db('ref.sqlite3')
        r = ol.import_file(conn, pbf, 's.osm.pbf')
        self.assertEqual(r['status'], 'fertig')
        return r, self.rows(conn)

    def test_memory_limit_stops_cleanly_and_resumes_where_it_stopped(self):
        pbf = self.synth()
        ref, ref_rows = self.reference(pbf)
        calls = []

        def memory():  # ab dem vierten Block „zu viel“ Arbeitsspeicher
            calls.append(1)
            return 900.0 if len(calls) > 3 else 100.0
        conn = self.db()
        first = ol.import_file(conn, pbf, 's.osm.pbf', max_mb=500, memory=memory, resume=True)
        self.assertEqual(first['status'], 'speichergrenze')
        self.assertIn('Speichergrenze erreicht (900 MB > 500 MB)', first['error'])
        self.assertIn('setzt dort fort', first['error'])
        self.assertTrue(0 < first['offset'] < first['size'])
        self.assertTrue(0 < first['places'] < ref['places'])
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM osm_places').fetchone()[0], first['places'])  # gespeichert = gezählt
        row = conn.execute('SELECT status, resume_offset, file_size FROM osm_imports WHERE id=?', (first['id'],)).fetchone()
        self.assertEqual(tuple(row), ('speichergrenze', first['offset'], first['size']))
        second = ol.import_file(conn, pbf, 's.osm.pbf', max_mb=500, memory=lambda: 100.0, resume=True)
        self.assertEqual((second['status'], second['id'], second['resumed_from']), ('fertig', first['id'], first['offset']))
        self.assertEqual((second['elements'], second['places']), (ref['elements'], ref['places']))
        self.assertEqual(self.rows(conn), ref_rows)  # gleiches Ergebnis wie ohne Unterbrechung, nichts doppelt
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM osm_imports').fetchone()[0], 1)
        self.assertEqual(conn.execute('SELECT COUNT(*) FROM osm_places WHERE lat IS NULL').fetchone()[0], 0)

    def test_memory_limit_in_location_phase_resumes_there(self):
        pbf = self.synth()
        _ref, ref_rows = self.reference(pbf)
        phase = []
        conn = self.db()
        first = ol.import_file(conn, pbf, 's.osm.pbf', lambda i: phase.append(i.get('phase')), max_mb=500,
                               memory=lambda: 900.0 if 'Lage der Gebäudeumrisse' in phase else 10.0)
        self.assertEqual((first['status'], first['offset']), ('speichergrenze', first['size']))
        self.assertGreater(conn.execute('SELECT COUNT(*) FROM osm_places WHERE lat IS NULL').fetchone()[0], 0)
        second = ol.import_file(conn, pbf, 's.osm.pbf', resume=True)
        self.assertEqual((second['status'], second['resumed_from']), ('fertig', first['size']))
        self.assertGreater(second['ways_located'], 0)
        self.assertEqual(self.rows(conn), ref_rows)

    def test_cancel_and_resume(self):
        pbf = self.synth()
        _ref, ref_rows = self.reference(pbf)
        conn = self.db()
        first = ol.import_file(conn, pbf, 's.osm.pbf', cancelled=lambda: True)
        self.assertEqual(first['status'], 'abgebrochen')
        self.assertTrue(0 < first['offset'] < first['size'])
        second = ol.import_file(conn, pbf, 's.osm.pbf', resume=True)
        self.assertEqual((second['status'], second['id']), ('fertig', first['id']))
        self.assertEqual(self.rows(conn), ref_rows)

    def test_resume_only_with_the_same_file(self):
        pbf = self.synth()
        conn = self.db()
        first = ol.import_file(conn, pbf, 's.osm.pbf', cancelled=lambda: True)
        other = self.synth(2000, name='t.osm.pbf')  # anderer Inhalt, andere Größe, gleicher Name
        second = ol.import_file(conn, other, 's.osm.pbf', resume=True)
        self.assertNotEqual(second['id'], first['id'])
        self.assertEqual((second['status'], second['resumed_from']), ('fertig', 0))
        third = ol.import_file(conn, pbf, 's.osm.pbf')  # ohne resume: von vorn
        self.assertEqual(third['resumed_from'], 0)

    def test_memory_is_measurable(self):
        used = ol.rss_mb()
        if sys.platform.startswith('linux') or sys.platform == 'win32':
            self.assertGreater(used, 5)
        if sys.platform == 'win32':
            self.assertGreaterEqual(ol._windows_rss_mb(peak=True), used)
        r = ol.import_file(self.db(), self.synth(500), 's.osm.pbf', max_mb=100000)
        self.assertEqual(r['status'], 'fertig')
        if used is not None:
            self.assertGreater(r['memory_mb'], 0)

    def test_command_line_count_and_import(self):
        pbf = self.synth(800)
        out = self.dir / 'z.json'
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(ol.main(['zaehlen', str(pbf), '--json', str(out)]), 0)
            self.assertEqual(ol.main(['einlesen', str(pbf), '--db', str(self.dir / 'fehlt.sqlite3')]), 2)
            self.db('cli.sqlite3')
            self.assertEqual(ol.main(['einlesen', str(pbf), '--db', str(self.dir / 'cli.sqlite3'), '--max-mb', '100000']), 0)
        self.assertEqual(json.loads(out.read_text(encoding='utf-8'))['gesamt']['betriebe'],
                         self.conns[-1].execute('SELECT COUNT(*) FROM osm_places').fetchone()[0])


class BenchFileTests(unittest.TestCase):
    def test_d0_numbers_are_documented_honestly(self):
        doc = json.loads((ROOT / 'docs' / 'bench' / 'd0-osm.json').read_text(encoding='utf-8'))
        de = doc['deutschland']
        if de['status'] == 'nicht gemessen':
            self.assertIn('download.geofabrik.de', de['grund'])
            self.assertIn('tools/osm_d0.py deutschland', de['anleitung'])
        else:
            self.assertEqual(len(de['zaehlung']['je_bundesland']), 18)
        syn = doc['synthetisch']
        self.assertTrue(syn['hinweis'].startswith('Erfundener Auszug'))
        self.assertEqual((syn['speichergrenze']['erster_lauf'], syn['speichergrenze']['fortsetzung']), ('speichergrenze', 'fertig'))
        self.assertTrue(syn['speichergrenze']['gleich_wie_ohne_grenze'])
        for key in ('sekunden', 'spitzen_ram_mb', 'db_mb'):
            self.assertIn(key, syn['einlesen'])
        text = json.dumps(doc, ensure_ascii=False)
        for word in ('GmbH', '.example', 'Spielplatz'):
            self.assertNotIn(word, text)  # keine Namen oder Websites, nur Zahlen


class MigrationTests(unittest.TestCase):
    """Schema 52 → 53: neue Spalten mit Vorgabewert, vorhandene OSM-Einträge und Einlesungen bleiben, Sicherung vor der Migration."""
    def test_old_database_gets_resume_columns(self):
        from sales_tool.server import SCHEMA_VERSION, prepare_database
        self.assertGreaterEqual(SCHEMA_VERSION, 53)  # 53 = AP05; spätere Schemas behalten die Spalten
        tmp = tempfile.TemporaryDirectory()
        try:
            db = Path(tmp.name) / 'alt.sqlite3'
            prepare_database(db)
            with contextlib.closing(sqlite3.connect(db)) as raw, raw:
                raw.execute("INSERT INTO osm_imports(filename, kind, status) VALUES ('alt.osm.pbf', 'pbf', 'fertig')")
                raw.execute("INSERT INTO osm_places(osm_id, name, kind_key, kind, import_id) VALUES ('way/1', 'Alt Elektro', 'craft', 'electrician', 1)")
                raw.execute('DROP INDEX idx_osm_places_first')
                raw.execute('ALTER TABLE osm_places DROP COLUMN first_node')
                raw.execute('ALTER TABLE osm_imports DROP COLUMN resume_offset')
                raw.execute('ALTER TABLE osm_imports DROP COLUMN file_size')
                raw.execute('PRAGMA user_version = 52')
            self.assertTrue(prepare_database(db), 'Sicherung vor der Migration')
            prepare_database(db)  # zweiter Start: nichts doppelt
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                imp = conn.execute('SELECT filename, status, file_size, resume_offset FROM osm_imports').fetchone()
                self.assertEqual(tuple(imp), ('alt.osm.pbf', 'fertig', 0, 0))
                place = conn.execute('SELECT name, first_node FROM osm_places').fetchone()
                self.assertEqual(tuple(place), ('Alt Elektro', None))
        finally:
            cleanup_tmp(tmp)

    def test_migration_from_v1_6_fixture(self):
        from sales_tool.server import SCHEMA_VERSION, prepare_database
        tmp = tempfile.TemporaryDirectory()
        try:
            db = Path(tmp.name) / 'v16.sqlite3'
            with contextlib.closing(sqlite3.connect(db)) as raw:
                raw.executescript((ROOT / 'tests' / 'fixtures' / 'migration' / 'v1_6.sql').read_text(encoding='utf-8'))
                raw.commit()
            self.assertTrue(prepare_database(db), 'Sicherung vor der Migration')
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                self.assertIn('first_node', {r[1] for r in conn.execute('PRAGMA table_info(osm_places)')})
                self.assertTrue({'file_size', 'resume_offset'} <= {r[1] for r in conn.execute('PRAGMA table_info(osm_imports)')})
                self.assertGreater(conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0], 0)
        finally:
            cleanup_tmp(tmp)


if __name__ == '__main__':
    unittest.main()
