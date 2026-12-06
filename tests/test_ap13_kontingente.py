"""AP13 (R6.6, Prüfbericht F10, 2.0.0-dev82): Kontingente je Organisation im Server für mehrere Organisationen.

Abnahme: Überschreitung wird je Mandant abgewiesen – mit deutscher Meldung, ohne die andere Organisation zu bremsen.
Zwei erfundene Organisationen („Nord“, „Süd“), nur 127.0.0.1, keine Abrufe nach außen.
"""
import contextlib
import io
import json
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

from sales_tool import accounts, auth, betreiber, hosting, kontingent, tenancy  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402
from sales_tool.research import jobs  # noqa: E402
from test_sdq014_multi_tenant import PW, Client  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402

MB = 1024 * 1024


def queue_tasks(db, n, key='voll'):
    """``n`` wartende Arbeitsschritte ohne Worker (Auftrag wird nicht gestartet)."""
    with contextlib.closing(connect(db)) as conn:
        jobs.submit(conn, 'report', 'Fiktiver Auftrag', [{'key': f'{key}:{i}', 'kind': 'report', 'label': f'Firma {i}'} for i in range(n)],
                    start=False)


class Base(unittest.TestCase):
    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name) / 'm'
        self.dir = tenancy.Directory(self.root)
        self.nord = self.dir.create('nord', 'Nord')['db_path']
        self.sued = self.dir.create('sued', 'Süd')['db_path']
        for name, slug in (('erika', 'nord'), ('max', 'sued')):
            accounts.create_account(self.dir, name, PW)
            accounts.set_membership(self.dir, name, slug, 'vertrieb')
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(self.dir))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.day = mock.patch.object(kontingent, 'TODAY', lambda: 'tag-1')  # fester Tag: kein Wechsel über Mitternacht
        self.day.start()

    def tearDown(self):
        self.day.stop()
        self.server.shutdown()
        self.server.server_close()
        hosting.unregister_all()
        cleanup_tmp(self.tmp)

    def client(self, name, slug):
        c = Client(self.base)
        self.assertEqual(c.login(name)[0], 200)
        self.assertEqual(c.call('/api/zentral/enter', 'POST', {'slug': slug})[0], 200)
        return c

    def upload(self, c, size):
        """Roher Upload (wie die Oberfläche bei OpenStreetMap-Auszügen) – Inhalt ist kein gültiger Auszug."""
        req = urllib.request.Request(self.base + '/api/osm/upload?filename=fiktiv.osm.pbf', data=b'x' * size, method='POST',
                                     headers={'Content-Type': 'application/octet-stream',
                                              'Cookie': '; '.join(f'{k}={v}' for k, v in c.cookies.items())})
        try:
            res = urllib.request.urlopen(req)
        except urllib.error.HTTPError as exc:
            res = exc
        return res.status, json.loads(res.read() or b'{}')


class SettingTests(Base):
    def test_limits_are_operator_settings_with_checked_ranges(self):
        self.assertEqual(kontingent.limits(self.dir), {'kontingent_speicher_mb': 5120 * MB, 'kontingent_import_mb': 2048 * MB,
                                                       'kontingent_auftraege': 5000})
        for key, bad in (('kontingent_speicher_mb', '10'), ('kontingent_import_mb', '-1'), ('kontingent_auftraege', 'viele')):
            with self.subTest(key), self.assertRaisesRegex(ValueError, key):
                accounts.set_setting(self.dir, key, bad)
        accounts.set_setting(self.dir, 'kontingent_auftraege', '0')
        self.assertEqual(kontingent.limits(self.dir)['kontingent_auftraege'], 0, '0 = keine Grenze')
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(betreiber.main(['--root', str(self.root), 'einstellung', 'kontingent_import_mb', '1']), 0)
            self.assertEqual(betreiber.main(['--root', str(self.root), 'kontingent', 'nord']), 0)
        self.assertIn('"kontingent_import_mb"', out.getvalue())
        self.assertEqual(kontingent.limits(self.dir)['kontingent_import_mb'], MB)


class ImportQuotaTests(Base):
    def test_daily_import_quota_per_organization(self):
        accounts.set_setting(self.dir, 'kontingent_import_mb', '1')
        nord, sued = self.client('erika', 'nord'), self.client('max', 'sued')
        status, data = self.upload(nord, 700_000)
        self.assertNotIn(status, (429, 507), data)  # angenommen (der Inhalt selbst wird danach als kein Auszug abgewiesen)
        status, data = self.upload(nord, 700_000)
        self.assertEqual(status, 429)
        self.assertEqual(data['kontingent'], 'import')
        self.assertIn('Import-Kontingent der Organisation für heute erschöpft', data['error'])
        self.assertNotIn(self.upload(sued, 700_000)[0], (429, 507), 'Süd hat ein eigenes Kontingent')
        self.assertEqual(nord.call('/api/leads')[0], 200, 'lesen geht weiter')
        stand = nord.call('/api/kontingent')[1]
        self.assertEqual(stand['kontingent_import_mb'], {'grenze': MB, 'belegt': 700_000, 'rest': MB - 700_000, 'einheit': 'Bytes'},
                         'abgewiesene Anfrage zählt nicht')
        with mock.patch.object(kontingent, 'TODAY', lambda: 'tag-2'):
            self.assertNotIn(self.upload(nord, 700_000)[0], (429, 507), 'am nächsten Tag wieder frei')


class StorageQuotaTests(Base):
    def test_full_storage_blocks_writes_of_this_organization_only(self):
        accounts.set_setting(self.dir, 'kontingent_speicher_mb', '50')
        shots = tenancy.org_files(self.nord)['bildschirmfotos']
        shots.mkdir(parents=True, exist_ok=True)
        with open(shots / 'gross.bin', 'wb') as f:  # 51 MB Dateigröße ohne Schreiben (dünn belegt, wo möglich)
            f.truncate(51 * MB)
        with contextlib.closing(connect(self.nord)) as conn:
            lid = conn.execute("INSERT INTO leads(company) VALUES ('Fiktiv Alt GmbH')").lastrowid
            conn.commit()
        nord, sued = self.client('erika', 'nord'), self.client('max', 'sued')
        status, data, _ = nord.call('/api/leads', 'POST', {'company': 'Fiktiv Neu GmbH'})
        self.assertEqual(status, 507)
        self.assertEqual(data['kontingent'], 'speicher')
        self.assertIn('Speicher-Kontingent der Organisation erschöpft', data['error'])
        self.assertIn('Lesen, exportieren und löschen geht weiter', data['error'])
        self.assertEqual(nord.call('/api/leads')[0], 200)
        self.assertNotEqual(nord.call(f'/api/leads/{lid}', 'DELETE')[0], 507, 'löschen schafft Platz und bleibt erlaubt')
        self.assertIn(sued.call('/api/leads', 'POST', {'company': 'Fiktiv Süd GmbH'})[0], (200, 201), 'Süd schreibt weiter')
        self.assertGreater(nord.call('/api/kontingent')[1]['kontingent_speicher_mb']['belegt'], 50 * MB)

    def test_upload_larger_than_the_rest_is_refused_before_reading(self):
        accounts.set_setting(self.dir, 'kontingent_speicher_mb', '50')
        nord = self.client('erika', 'nord')
        status, data = self.upload(nord, 900_000)  # passt
        self.assertNotIn(status, (429, 507), data)
        with mock.patch.object(kontingent, 'storage_bytes', lambda db, fresh=False: 50 * MB - 100_000):
            status, data = self.upload(nord, 900_000)  # würde die Grenze überschreiten
        self.assertEqual(status, 507)
        self.assertIn('die Anfrage bringt', data['error'])


class JobQuotaTests(Base):
    def test_job_quota_per_organization(self):
        accounts.set_setting(self.dir, 'kontingent_auftraege', '10')
        queue_tasks(self.nord, 10)
        nord = self.client('erika', 'nord')  # registriert Nord beim Server
        with contextlib.closing(connect(self.nord)) as conn:
            lid = conn.execute("INSERT INTO leads(company) VALUES ('Fiktiv Bericht GmbH')").lastrowid
            conn.commit()
        status, data, _ = nord.call('/api/reports', 'POST', {'lead_ids': [lid]})
        self.assertEqual(status, 429, data)
        self.assertIn('Auftrags-Kontingent der Organisation erreicht: 10 offene Arbeitsschritte, Grenze 10', data['error'])
        with contextlib.closing(connect(self.nord)) as conn:
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM company_reports').fetchone()[0], 0, 'kein Bericht ohne Auftrag')
            with self.assertRaises(kontingent.Exceeded) as ctx:  # auch Planer und Hintergrund: derselbe Weg
                jobs.submit(conn, 'report', 'Noch einer', [{'key': 'x', 'kind': 'report'}], start=False)
            self.assertEqual(ctx.exception.status, 429)
        self.assertEqual(self.client('max', 'sued').call('/api/leads')[0], 200)  # erste Anfrage registriert Süd
        queue_tasks(self.sued, 10, 'sued')  # Süd: eigene zehn Schritte bis zur Grenze, unabhängig von Nord
        with contextlib.closing(connect(self.sued)) as conn:
            with self.assertRaises(kontingent.Exceeded):
                jobs.submit(conn, 'report', 'Elfter', [{'key': 'elf', 'kind': 'report'}], start=False)
        with contextlib.closing(connect(self.nord)) as conn:  # Nord bricht ab → wieder frei
            conn.execute("UPDATE research_tasks SET status='cancelled'")
            conn.commit()
            self.assertTrue(jobs.submit(conn, 'report', 'Wieder frei', [{'key': 'frei', 'kind': 'report'}], start=False)[1])

    def test_akte_opens_even_when_job_quota_is_full(self):
        accounts.set_setting(self.dir, 'kontingent_auftraege', '10')
        queue_tasks(self.nord, 10)
        nord = self.client('erika', 'nord')
        with contextlib.closing(connect(self.nord)) as conn:
            lid = conn.execute("INSERT INTO leads(company, website) VALUES ('Fiktiv Akte GmbH', 'https://akte-fiktiv.example')").lastrowid
            conn.commit()
        from sales_tool import akte_belege
        with mock.patch.object(akte_belege, 'ENABLED', True):  # in Tests sonst aus; der Auftrag wird ohnehin nicht angelegt
            status, data, _ = nord.call(f'/api/leads/{lid}/frische', 'POST', {})
        self.assertEqual(status, 200)
        self.assertFalse(data['queued'])
        self.assertIn('Auftrags-Kontingent', data['detail'])

    def test_single_user_installation_has_no_quota(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = Path(tmp) / 'einzel.sqlite3'
            from sales_tool.server import prepare_database
            prepare_database(db)
            queue_tasks(db, 6000)  # über der Vorgabe 5000 – Einzelplatz ist nicht registriert
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM research_tasks").fetchone()[0], 6000)


if __name__ == '__main__':
    unittest.main()
