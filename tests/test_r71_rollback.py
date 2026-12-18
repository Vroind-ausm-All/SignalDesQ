"""R7.1 (2.0.0-dev102): Release-Rollback.

- Eine Datenbank mit neuerem Schema wird weder migriert noch umetikettiert: ``prepare_database`` verweigert, die Datei bleibt
  unverändert (keine Tabelle, kein ``user_version``, keine Sicherung). Ohne diese Prüfung meldete /readyz nach einem halben
  Rollback „bereit“, obwohl die Vorversion auf einer Datei der neueren Version arbeitete.
- Mehrmandantenserver: nur die betroffene Organisation wird übersprungen und mit 503 gesperrt; die übrigen arbeiten weiter,
  /readyz nennt „Schema N statt M“.
- Einzelplatz: Start bricht mit klarer Meldung ab.
- Fall D der Betriebsübung (Code der Vorversion aus git) läuft durch – nur, wenn die git-Historie eine Vorversion enthält.
Alles mit erfundenen Daten, keine Abrufe nach außen."""
import contextlib
import json
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sales_tool import accounts, auth, multi_server, ops, server, tenancy  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.server import SCHEMA_VERSION, SchemaTooNew, prepare_database  # noqa: E402

from test_sdq014_multi_tenant import PW, Client  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402


def make_newer(db):
    with contextlib.closing(sqlite3.connect(db)) as c, c:
        c.execute('CREATE TABLE IF NOT EXISTS kuenftige_tabelle(id INTEGER PRIMARY KEY)')
        c.execute(f'PRAGMA user_version = {SCHEMA_VERSION + 1}')


def snapshot(db):
    with contextlib.closing(sqlite3.connect(db)) as c:
        return (c.execute('PRAGMA user_version').fetchone()[0],
                sorted(r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")))


class GuardTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'a.sqlite3'

    def tearDown(self):
        cleanup_tmp(self.tmp)

    def test_newer_database_is_left_untouched(self):
        prepare_database(self.db)
        with connect(self.db) as c:
            c.execute("INSERT INTO leads(company) VALUES ('Später Fiktiv GmbH')")
            c.execute('DROP TABLE IF EXISTS search_profiles')  # die neuere Version hat sie z. B. umgebaut
            c.commit()
        make_newer(self.db)
        before = snapshot(self.db)
        files = sorted(p.name for p in Path(self.tmp.name).rglob('*'))
        with self.assertRaises(SchemaTooNew) as ctx:
            prepare_database(self.db)
        self.assertIn(f'Schema {SCHEMA_VERSION + 1}', str(ctx.exception))
        self.assertIn('nichts geändert', str(ctx.exception))
        self.assertEqual(snapshot(self.db), before, 'kein Umetikettieren, keine Migration')
        self.assertEqual(sorted(p.name for p in Path(self.tmp.name).rglob('*')), files, 'keine Sicherung, keine Nebendatei')

    def test_new_equal_and_older_databases_still_start(self):
        self.assertEqual(server.refuse_newer_schema(self.db), 0)
        prepare_database(self.db)
        self.assertEqual(server.refuse_newer_schema(self.db), SCHEMA_VERSION)
        with contextlib.closing(sqlite3.connect(self.db)) as c, c:
            c.execute(f'PRAGMA user_version = {SCHEMA_VERSION - 1}')
        prepare_database(self.db)
        self.assertEqual(snapshot(self.db)[0], SCHEMA_VERSION)

    def test_single_user_start_aborts(self):
        prepare_database(self.db)
        make_newer(self.db)
        argv = ['signaldesk', '--db', str(self.db), '--port', '1']
        # main() schaltet Programmschalter ein (Impressum-Übernahme, Akte-Frische, Offline) – im Test danach zurücksetzen
        with mock.patch.object(sys, 'argv', argv), mock.patch.object(server, 'running_instance', return_value=False), \
                mock.patch.object(server, 'bind_server', side_effect=AssertionError('darf nicht starten')), \
                mock.patch.object(server.lead_imprint, 'ENABLED', server.lead_imprint.ENABLED), \
                mock.patch.object(server.akte_belege, 'ENABLED', server.akte_belege.ENABLED), \
                mock.patch.dict(server.netpolicy.STATE):
            with self.assertRaises(SystemExit) as ctx:
                server.main()
        self.assertIn('Abbruch', str(ctx.exception))
        self.assertEqual(snapshot(self.db)[0], SCHEMA_VERSION + 1)


class MultiTenantTests(unittest.TestCase):
    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = tenancy.Directory(Path(self.tmp.name) / 'm')
        self.dir.create('nord', 'Nord')
        self.dir.create('sued', 'Süd')
        for user, org in (('erika', 'nord'), ('toni', 'sued')):
            accounts.create_account(self.dir, user, PW)
            accounts.set_membership(self.dir, user, org, 'vertrieb')
        self.server = None

    def tearDown(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
        multi_server.SCHEMA_BLOCKED.clear()
        auth._FAILS.clear()
        cleanup_tmp(self.tmp)

    def test_only_the_newer_organisation_is_blocked(self):
        nord = self.dir.path_for('nord')
        make_newer(nord)
        before = snapshot(nord)
        with mock.patch('sys.stdout'):
            self.assertEqual(multi_server.prepare_all(self.dir), ['sued'])
        self.assertEqual(snapshot(nord), before)
        self.assertIn('nord', multi_server.SCHEMA_BLOCKED)
        report = ops.readiness(self.dir, detail=True)
        self.assertEqual(report['status'], 'nicht_bereit')
        self.assertIn(f'nord: Schema {SCHEMA_VERSION + 1} statt {SCHEMA_VERSION}', json.dumps(report, ensure_ascii=False))
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), multi_server.make_multi_handler(self.dir))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        base = f'http://127.0.0.1:{self.server.server_port}'
        toni = Client(base)
        self.assertEqual(toni.login('toni')[0], 200)
        self.assertEqual(toni.call('/api/leads')[0], 200, 'andere Organisation arbeitet weiter')
        erika = Client(base)
        erika.login('erika')
        st, body, _ = erika.call('/api/leads')
        self.assertEqual(st, 503, body)
        self.assertIn('Versionswechsel', body['error'])
        self.assertEqual(snapshot(nord), before, 'auch Anfragen ändern die neuere Datei nicht')


def _previous_release_available():
    try:
        import betrieb_uebung
        return bool(betrieb_uebung.previous_release('auto')[0])
    except (ImportError, subprocess.SubprocessError, OSError):
        return False


@unittest.skipUnless(_previous_release_available(), 'git-Historie ohne Vorversion (flache Kopie)')
class ReleaseRollbackExerciseTests(unittest.TestCase):
    def test_case_d_with_previous_release(self):
        import betrieb_uebung
        with tempfile.TemporaryDirectory() as tmp, mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            out = Path(tmp) / 'u.json'
            rc = betrieb_uebung.main(['--json', str(out), '--nur', 'D', '--vorversion', 'auto'])
            result = json.loads(out.read_text(encoding='utf-8'))
        failed = [s for s in result['protokoll'] if not s['ok']]
        self.assertEqual((rc, failed), (0, []))
        self.assertEqual({s['fall'] for s in result['protokoll']}, {'D'})
        self.assertTrue(result['vorversion'])


if __name__ == '__main__':
    unittest.main()
