"""AP15 (2.0.0-dev88): Protokoll-Anker extern, Alarmkette, Restore- und Rollback-Übung (R6.8, R7.1, R7.4, F12).

- Anker nur außerhalb des Datenordners, nie überschrieben; ein gekürztes Protokoll verhindert einen neuen Anker.
- Überwachung: ausbleibende Sicherung, fehlender, alter oder nicht mehr passender Anker sind Alarm.
- Meldung: Protokollzeile immer, Webhook nur HTTPS (HTTP nur an 127.0.0.1), keine Weiterleitung; Wechsel sofort, anhaltender
  Alarm nach 24 h erneut, nicht zugestellte Meldung beim nächsten Lauf erneut; kein Token, keine Kennung der Organisationen.
- Übung: tools/betrieb_uebung.py besteht alle Schritte; das Protokoll im Repository nennt das Ergebnis.
Alle Daten erfunden; Netzwerk nur 127.0.0.1."""
import datetime as dt
import json
import secrets
import os
import sqlite3
from contextlib import closing
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

from sales_tool import accounts, backup_crypto, betreiber, ops, tenancy, ueberwachung  # noqa: E402
from sales_tool.model import connect  # noqa: E402

PW = 'Lange-Passphrase-7391'
TOKEN = secrets.token_hex(8)  # je Lauf neu; darf in keinem Protokoll auftauchen


class Hook:
    def __init__(self, status=204, redirect=None):
        self.bodies = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                n = int(self.headers.get('Content-Length') or 0)
                outer.bodies.append(json.loads(self.rfile.read(n)))
                if redirect:
                    self.send_response(302)
                    self.send_header('Location', redirect)
                else:
                    self.send_response(status)
                self.end_headers()

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/hook/{TOKEN}'

    def close(self):
        self.server.shutdown()
        self.server.server_close()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        base = Path(self.tmp.name)
        self.root, self.anchors, self.sets = base / 'srv' / 'm', base / 'anker', base / 'sicherungen'
        self.dir = tenancy.Directory(self.root)
        org = self.dir.create('nord', 'Nord')
        with connect(org['db_path']) as conn:
            conn.execute("INSERT INTO leads(company, stage) VALUES ('Nord Fiktiv GmbH', 'neu')")
            conn.commit()
        accounts.create_account(self.dir, 'erika', PW)

    def tearDown(self):
        self.tmp.cleanup()

    def truncate_audit(self):
        with closing(sqlite3.connect(self.root / 'organisationen.sqlite3')) as c, c:
            c.execute('DELETE FROM audit_events WHERE id=(SELECT MAX(id) FROM audit_events)')

    def healthy(self):
        ops.backup_all(self.dir, str(self.sets))
        ops.verify_backup(self.dir, ops.list_backups(self.dir, str(self.sets))[0]['name'], str(self.sets))
        ueberwachung.store_anchor(self.dir, self.anchors)


class AnchorTests(Base):
    def test_anchor_stored_outside_never_overwritten(self):
        with self.assertRaisesRegex(ValueError, 'außerhalb'):
            ueberwachung.store_anchor(self.dir, self.root / 'anker')
        first = ueberwachung.store_anchor(self.dir, self.anchors)
        self.assertTrue(first['ok'])
        accounts.create_account(self.dir, 'paul', PW)  # neuer Eintrag im Protokoll
        second = ueberwachung.store_anchor(self.dir, self.anchors)
        self.assertTrue(second['ok'])
        self.assertNotEqual(first['datei'], second['datei'])
        self.assertEqual(second['vorheriger_anker'], Path(first['datei']).name)
        self.assertEqual(json.loads(Path(first['datei']).read_text(encoding='utf-8'))['events'], first['anker']['events'])
        self.assertGreater(second['anker']['events'], first['anker']['events'])

    def test_truncated_log_blocks_new_anchor(self):
        ueberwachung.store_anchor(self.dir, self.anchors)
        self.truncate_audit()
        out = ueberwachung.store_anchor(self.dir, self.anchors)
        self.assertFalse(out['ok'])
        self.assertIsNone(out['datei'])
        self.assertEqual(len(list(self.anchors.glob('protokoll-anker-*.json'))), 1, 'der alte Anker bleibt der Beweis')

    def test_cli_needs_target(self):
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop('SIGNALDESK_ANKER_ZIEL', None)
            self.assertEqual(betreiber.main(['--root', str(self.root), 'anker-ablegen']), 1)


class CollectTests(Base):
    def test_missing_backup_and_anchor_are_alarms(self):
        r = ueberwachung.collect(self.dir, str(self.sets), self.anchors)
        self.assertEqual(r['status'], 'alarm')
        self.assertEqual(sorted(p['name'] for p in r['probleme']), ['anker', 'sicherung'])
        self.healthy()
        self.assertEqual(ueberwachung.collect(self.dir, str(self.sets), self.anchors)['status'], 'ok')

    def test_old_or_broken_anchor(self):
        self.healthy()
        later = dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=ueberwachung.MAX_ANCHOR_AGE_HOURS + 1)
        r = ueberwachung.collect(self.dir, str(self.sets), self.anchors, now=later)
        self.assertEqual([(p['name'], p['level']) for p in r['probleme']], [('anker', 'warnung')])
        self.truncate_audit()
        r = ueberwachung.collect(self.dir, str(self.sets), self.anchors)
        self.assertEqual([(p['name'], p['level']) for p in r['probleme']], [('anker', 'fehler')])
        self.assertIn('gekürzt', r['probleme'][0]['info'])

    def test_no_organisation_names_in_result(self):
        with closing(sqlite3.connect(self.dir.path_for('nord'))) as c, c:
            c.execute('PRAGMA user_version=9999')
        r = ueberwachung.collect(self.dir, str(self.sets), self.anchors)
        self.assertIn('organisationen', [p['name'] for p in r['probleme']])
        self.assertNotIn('nord', json.dumps(r, ensure_ascii=False))


class NotifyTests(Base):
    def setUp(self):
        super().setUp()
        self.hook = Hook()

    def tearDown(self):
        self.hook.close()
        super().tearDown()

    def run_once(self, now=None):
        return ueberwachung.run(self.dir, str(self.sets), self.anchors, webhook=self.hook.url, now=now)

    def test_change_repeat_and_all_clear(self):
        t0 = dt.datetime.now(dt.timezone.utc)
        out, code = self.run_once(t0)
        self.assertEqual((code, out['meldung']['gesendet'], self.hook.bodies[-1]['status']), (1, True, 'alarm'))
        self.assertEqual(self.hook.bodies[-1]['format'], 'signaldesk-alarm-1')
        out, code = self.run_once(t0 + dt.timedelta(minutes=15))
        self.assertEqual((code, out['meldung']['gesendet'], len(self.hook.bodies)), (1, False, 1), 'gleicher Alarm nicht sofort erneut')
        out, code = self.run_once(t0 + dt.timedelta(hours=24, minutes=1))
        self.assertEqual((out['meldung']['grund'], len(self.hook.bodies)), ('Alarm hält an', 2))
        self.healthy()
        out, code = self.run_once()
        self.assertEqual((code, self.hook.bodies[-1]['status']), (0, 'entwarnung'))
        out, code = self.run_once()
        self.assertEqual((code, out['meldung']['gesendet'], len(self.hook.bodies)), (0, False, 3), 'ruhig, solange alles in Ordnung ist')

    def test_new_problem_reported_immediately(self):
        self.healthy()
        self.run_once()
        self.assertEqual(self.hook.bodies, [])
        self.truncate_audit()
        self.run_once()
        self.assertEqual([p['name'] for p in self.hook.bodies[-1]['probleme']], ['anker'])

    def test_failed_delivery_is_retried_and_exit_code_1(self):
        bad = Hook(status=500)
        try:
            out, code = ueberwachung.run(self.dir, str(self.sets), self.anchors, webhook=bad.url)
            self.assertEqual((code, out['meldung']['ok'], out['meldung']['webhook']['status']), (1, False, 500))
        finally:
            bad.close()
        self.run_once(dt.datetime.now(dt.timezone.utc) + dt.timedelta(minutes=15))
        self.assertEqual(len(self.hook.bodies), 1, 'nicht zugestellter Alarm wird beim nächsten Lauf erneut gemeldet')

    def test_redirect_not_followed(self):
        other = Hook()
        bounce = Hook(redirect=other.url)
        try:
            out, code = ueberwachung.run(self.dir, str(self.sets), self.anchors, webhook=bounce.url)
            self.assertEqual(out['meldung']['webhook']['status'], 302)
            self.assertFalse(out['meldung']['ok'])
            self.assertEqual(other.bodies, [])
        finally:
            bounce.close()
            other.close()

    def test_log_without_token_or_names_and_cli(self):
        env = {ueberwachung.WEBHOOK_ENV: self.hook.url, 'SIGNALDESK_ANKER_ZIEL': str(self.anchors)}
        with mock.patch.dict(os.environ, env), mock.patch('sys.stdout'):
            self.assertEqual(betreiber.main(['--root', str(self.root), 'ueberwachen', '--ziel', str(self.sets)]), 1)
            self.assertEqual(betreiber.main(['--root', str(self.root), 'alarm-test', '--ziel', str(self.sets)]), 0)
        self.assertEqual([b['status'] for b in self.hook.bodies], ['alarm', 'test'])
        log = (self.root / ueberwachung.LOG_FILE).read_text(encoding='utf-8')
        self.assertEqual(len(log.splitlines()), 2)
        for secret in (TOKEN, 'nord', 'erika', PW):
            self.assertNotIn(secret, log)
            self.assertNotIn(secret, json.dumps(self.hook.bodies))
        self.assertIn('"host": "127.0.0.1"', log)

    def test_without_webhook_log_and_exit_code_only(self):
        out, code = ueberwachung.run(self.dir, str(self.sets), self.anchors)
        self.assertEqual((code, out['meldung']['webhook']), (1, None))
        self.assertTrue((self.root / ueberwachung.LOG_FILE).exists())


class WebhookTargetTests(unittest.TestCase):
    def test_only_https_public_or_local_http(self):
        for url in ('http://alarm.example.org/hook', 'ftp://alarm.example.org/', 'https://10.0.0.5/hook', 'https://alarm.example.org:8443/x',
                    'https://intern.local/hook', 'https://192.168.1.2/', ''):
            with self.subTest(url=url), self.assertRaises(ValueError):
                ueberwachung.check_webhook(url)
        self.assertEqual(ueberwachung.check_webhook('http://127.0.0.1:9000/h')[1], '127.0.0.1')

    def test_private_resolution_refused(self):
        with mock.patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('10.1.2.3', 443))]):
            with self.assertRaisesRegex(ValueError, 'öffentliche'):
                ueberwachung.check_webhook('https://alarm.example.org/hook')
        with mock.patch('socket.getaddrinfo', return_value=[(2, 1, 6, '', ('192.0.31.8', 443))]):
            self.assertEqual(ueberwachung.check_webhook('https://alarm.example.org/hook')[1], 'alarm.example.org')


class DeployAndExerciseTests(unittest.TestCase):
    def test_units_wire_monitoring_and_anchor_before_backup(self):
        svc = (ROOT / 'deploy' / 'signaldesk-ueberwachung.service').read_text(encoding='utf-8')
        self.assertIn('ueberwachen', svc)
        self.assertIn('EnvironmentFile=-/etc/signaldesk/alarm.geheim', svc)
        self.assertNotIn('https://', svc.split('#', 1)[0], 'keine Webhook-Adresse in der Einheit')
        self.assertIn('OnUnitActiveSec=15min', (ROOT / 'deploy' / 'signaldesk-ueberwachung.timer').read_text(encoding='utf-8'))
        backup = (ROOT / 'deploy' / 'signaldesk-sicherung.service').read_text(encoding='utf-8')
        self.assertLess(backup.index('anker-ablegen'), backup.index('sichern --verschluesselt'), 'Anker vor der Sicherung')
        self.assertIn('ExecStartPre=-', backup, 'ein Anker-Fehler verhindert die Sicherung nicht')

    def test_protocol_and_plan_in_repository(self):
        md = (ROOT / 'docs' / 'uebungen' / 'AP15_BETRIEBSUEBUNG.md').read_text(encoding='utf-8')
        self.assertIn('**bestanden**', md)
        plan = (ROOT / 'docs' / 'INCIDENT_UND_ROLLBACK.md').read_text(encoding='utf-8')
        for want in ('Rollback', 'Alarm', 'gesamt-wiederherstellen', 'AP15_BETRIEBSUEBUNG.md', 'Staging'):
            self.assertIn(want, plan)

    @unittest.skipUnless(backup_crypto.available(), 'Paket cryptography fehlt (Server läuft mit Variante „team“)')
    def test_exercise_passes(self):
        import betrieb_uebung
        with tempfile.TemporaryDirectory() as tmp, mock.patch('sys.stdout'), mock.patch('sys.stderr'):
            out = Path(tmp) / 'u.json'
            self.assertEqual(betrieb_uebung.main(['--json', str(out)]), 0)
            result = json.loads(out.read_text(encoding='utf-8'))
        self.assertEqual({s['fall'] for s in result['protokoll']}, {'A', 'B', 'C'})
        self.assertTrue(all(s['ok'] for s in result['protokoll']))


if __name__ == '__main__':
    unittest.main()
