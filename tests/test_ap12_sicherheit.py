"""AP12 (Prüfbericht F06, F09; R6.2, R6.5): Quarantäne nach einer Wiederherstellung, manipulierte Manifeste, Zwei-Faktor-Pflicht
für Verwaltungskonten mit Übergangsfrist.

Jeder Test hier ist ohne die zugehörige Regel rot:
- Sitzungen aus der Sicherung galten nach dem Wiederherstellen wieder; offene Aufträge liefen von selbst weiter.
- Ein Manifest, das einer Organisation die Datei einer anderen zuordnet (mit passender Prüfsumme), wurde angenommen, ebenso ein
  falsches Schema oder eine fehlende Programmversion; nur die Signatur hätte es bemerkt, und ohne Signatur (alter Satz,
  ``--unsigniert-zulassen``) gar nichts.
- Verwaltungskonten kamen ohne zweiten Faktor dauerhaft in die Verwaltung.
Alle Firmen, Konten und Domains sind erfunden; keine Netzabfragen.
"""
import contextlib
import datetime as dt
import json
import shutil
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sales_tool import accounts, audit_trail, auth, backup_restore, imprint_batch, ops, schluessel, tenancy, totp  # noqa: E402
from sales_tool import website_scorer as ws  # noqa: E402
from sales_tool.accounting_api import create_backup  # noqa: E402
from sales_tool.company_data import suppress_lead  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402
from sales_tool.research import jobs  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402
from test_sdq014_multi_tenant import PW, Client  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402


def no_network(*a, **k):
    raise AssertionError('In Quarantäne darf nichts abgerufen werden.')


def org_state(db, lead_ids=()):
    """Typischer Stand einer Organisation: zwei wartende Website-Bewertungen, eine laufende Sammelprüfung, eine Sitzung."""
    with contextlib.closing(connect(db)) as conn:
        ids = list(lead_ids)
        if not ids:
            for name, site in (('Frei Fiktiv GmbH', 'https://frei-fiktiv.example'), ('Spaeter Fiktiv GmbH', 'https://spaeter-fiktiv.example')):
                ids.append(conn.execute('INSERT INTO leads(company, website) VALUES (?,?)', (name, site)).lastrowid)
        audits = [conn.execute('INSERT INTO website_audits(lead_id, url) VALUES (?, (SELECT website FROM leads WHERE id=?))', (i, i)).lastrowid
                  for i in ids]
        conn.commit()
        job = ws._audit_job(conn, audits, None, False)
        run = imprint_batch.create_run(conn, {'domains': 'frei-fiktiv.example\nspaeter-fiktiv.example'}, db, start=False)
        conn.execute("UPDATE batch_runs SET status='running' WHERE id=?", (run['id'],))
        uid = conn.execute("INSERT INTO users(username, role, pw_hash) VALUES ('kasse', 'admin', '')").lastrowid
        conn.commit()
        token = auth.create_session(conn, uid)
    return {'leads': ids, 'job': job['id'], 'run': run['id'], 'token': token}


class QuarantineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'q.sqlite3'
        prepare_database(self.db)
        self.state = org_state(self.db)
        self.backup = create_backup(self.db)['path']

    def tearDown(self):
        # Erst die Verbindung schließen, dann löschen: addCleanup liefe erst nach tearDown, und Windows löscht keine offene Datei.
        if getattr(self, 'conn', None) is not None:
            self.conn.close()
        cleanup_tmp(self.tmp)

    def restore(self):
        out = backup_restore.restore(self.db, self.backup, confirm=True)
        self.conn = connect(self.db)
        return out

    def test_restore_ends_sessions_and_holds_jobs(self):
        out = self.restore()
        self.assertEqual(out['quarantine'], {'sessions': 1, 'jobs': 1, 'batches': 1})
        self.assertIn('neu anmelden', out['notice'])
        self.assertIn('Quarantäne', out['notice'])
        self.assertIsNone(auth.session_user(self.conn, f"{auth.COOKIE}={self.state['token']}"), 'Sitzung aus der Sicherung gilt nicht')
        self.assertEqual(self.conn.execute('SELECT status FROM research_jobs WHERE id=?', (self.state['job'],)).fetchone()[0], 'quarantaene')
        with mock.patch.object(ws, 'CAPTURE_FALLBACK', no_network), mock.patch.object(ws, 'playwright_available', lambda: False):
            self.assertEqual(jobs.run_until_idle(self.db), 0, 'nichts läuft von selbst')
        prepare_database(self.db)  # Neustart: bleibt in Quarantäne, kein zweiter Auftrag für dieselben Bewertungen
        self.assertEqual([tuple(r) for r in self.conn.execute('SELECT id, status FROM research_jobs')], [(self.state['job'], 'quarantaene')])
        run = self.conn.execute('SELECT status, paused_reason FROM batch_runs WHERE id=?', (self.state['run'],)).fetchone()
        self.assertEqual(tuple(run), ('paused', 'quarantaene'))
        self.assertEqual(imprint_batch.resume_after_restart(self.db), 0)
        with self.assertRaisesRegex(ValueError, 'Quarantäne'):
            imprint_batch.control_run(self.conn, self.state['run'], 'resume', self.db)
        with self.assertRaisesRegex(ValueError, 'Quarantäne'):
            jobs.retry_failed(self.conn, self.state['job'])
        with self.assertRaisesRegex(ValueError, 'pausierte'):
            jobs.resume(self.conn, self.state['job'])
        view = jobs.quarantine_overview(self.conn)
        self.assertEqual(([j['id'] for j in view['jobs']], [b['id'] for b in view['batches']]), ([self.state['job']], [self.state['run']]))

    def test_release_checks_suppressions_again(self):
        self.restore()
        late = self.state['leads'][1]
        suppress_lead(self.conn, late, 'Widerspruch nach der Wiederherstellung')
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (late,))
        self.conn.commit()
        out = jobs.release(self.conn, self.state['job'])
        self.assertEqual(out['blocked_on_release'], 1)
        self.assertIn(out['status'], ('queued', 'running'), 'wieder in der Warteschlange')
        tasks = {r['label']: r for r in self.conn.execute('SELECT label, status, last_error FROM research_tasks')}
        self.assertEqual(tasks['Spaeter Fiktiv GmbH']['status'], 'skipped')
        self.assertIn('Gesperrt', tasks['Spaeter Fiktiv GmbH']['last_error'])
        self.assertEqual(tasks['Frei Fiktiv GmbH']['status'], 'queued')
        with self.assertRaisesRegex(ValueError, 'Quarantäne'):
            jobs.release(self.conn, self.state['job'])
        with mock.patch.object(imprint_batch, 'start_runner') as started:
            out = imprint_batch.release_quarantined(self.conn, self.state['run'], True, self.db)
        started.assert_called_once()
        self.assertEqual((out['status'], out['blocked_on_release']), ('running', 1))
        self.assertEqual(out['counts'].get('gesperrt'), 1)

    def test_discard(self):
        self.restore()
        self.assertEqual(jobs.cancel(self.conn, self.state['job'])['status'], 'cancelled')
        self.assertEqual(imprint_batch.release_quarantined(self.conn, self.state['run'], False, self.db)['status'], 'cancelled')
        self.assertEqual(jobs.quarantine_overview(self.conn), {**jobs.quarantine_overview(self.conn), 'jobs': [], 'batches': []})

    def test_only_administration_releases(self):
        for role in ('vertrieb', 'buchhaltung', 'lesen'):
            self.assertFalse(auth.allowed(role, 'POST', '/api/research/quarantaene/auftrag/1/freigeben'), role)
            self.assertTrue(auth.allowed(role, 'GET', '/api/research/quarantaene'), role)
        self.assertTrue(auth.allowed('admin', 'POST', '/api/research/quarantaene/sammelpruefung/1/verwerfen'))


class ManifestTests(unittest.TestCase):
    """Manipulierte Sicherungssätze im Server für mehrere Organisationen werden abgelehnt – auch ohne Signatur."""

    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name) / 'm'
        self.dir = tenancy.Directory(self.root)
        for slug in ('nord', 'sued'):
            org = self.dir.create(slug, slug.title())
            with contextlib.closing(connect(org['db_path'])) as conn:
                conn.execute("INSERT INTO leads(company) VALUES (?)", (f'{slug.title()} Fiktiv GmbH',))
                conn.commit()
        self.set = ops.backup_all(self.dir)
        self.folder = Path(self.set['path'])
        (self.folder / schluessel.SIGNATURE_FILE).unlink(missing_ok=True)  # Prüfung muss auch ohne Signatur greifen

    def tearDown(self):
        self.tmp.cleanup()

    def manifest(self, change=None):
        m = json.loads((self.folder / 'manifest.json').read_text(encoding='utf-8'))
        if change:
            change(m)
            (self.folder / 'manifest.json').write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding='utf-8')
        return m

    def entry(self, m, slug):
        return next(f for f in m['files'] if f['slug'] == slug)

    def restore(self, slug='nord'):
        return ops.restore_org(self.dir, self.set['name'], slug, confirm=True, allow_unsigned=True)

    def test_file_of_other_organization_refused(self):
        def swap(m):
            nord, sued = self.entry(m, 'nord'), self.entry(m, 'sued')
            nord.update(file=sued['file'], sha256=sued['sha256'], rows=sued['rows'])
        self.manifest(swap)
        with self.assertRaisesRegex(ValueError, 'gehört nicht zu der Organisation „nord“'):
            self.restore()
        report = ops.verify_backup(self.dir, self.set['name'], allow_unsigned=True)
        self.assertFalse(report['ok'])
        with self.assertRaisesRegex(ValueError, 'gehört nicht'):
            ops.restore_installation(self.folder, Path(self.tmp.name) / 'neu', confirm=True, allow_unsigned=True)

    def test_content_of_other_organization_refused(self):
        """Datei getauscht, Prüfsumme und Zeilen nachgezogen: die Kennung in der Datenbank verrät die fremde Organisation."""
        nord = self.folder / 'orgs' / 'nord.sqlite3'
        shutil.copyfile(self.folder / 'orgs' / 'sued.sqlite3', nord)
        self.manifest(lambda m: self.entry(m, 'nord').update(sha256=ops._sha256(nord), rows=self.entry(m, 'sued')['rows']))
        with self.assertRaisesRegex(ValueError, 'gehört zur Organisation „sued“'):
            self.restore()
        with contextlib.closing(connect(self.dir.get('nord')['db_path'])) as conn:
            self.assertEqual(conn.execute('SELECT company FROM leads').fetchone()[0], 'Nord Fiktiv GmbH', 'nichts verändert')

    def test_schema_version_and_format_refused(self):
        for change, message in ((lambda m: self.entry(m, 'nord').update(schema=40), 'Schema 40'),
                                (lambda m: self.entry(m, 'nord').update(schema=10_000), 'neuer als dieses Programm'),
                                (lambda m: m.update(version='beliebig'), 'Programmversion'),
                                (lambda m: m.pop('version'), 'Programmversion'),
                                (lambda m: m.update(format='signaldesk-sicherungssatz/9'), 'Format')):
            original = (self.folder / 'manifest.json').read_text(encoding='utf-8')
            self.manifest(change)
            with self.assertRaisesRegex(ValueError, message):
                self.restore()
            (self.folder / 'manifest.json').write_text(original, encoding='utf-8')

    def test_checksum_refused(self):
        with contextlib.closing(sqlite3.connect(self.folder / 'orgs' / 'nord.sqlite3')) as c, c:
            c.execute("INSERT INTO leads(company) VALUES ('Untergeschoben Fiktiv')")
        with self.assertRaisesRegex(ValueError, 'Prüfsumme'):
            self.restore()

    def test_restore_org_ends_sessions_and_holds_jobs(self):
        db = Path(self.dir.get('nord')['db_path'])
        state = org_state(db)
        m = ops.backup_all(self.dir)
        out = ops.restore_org(self.dir, m['name'], 'nord', confirm=True)
        self.assertEqual(out['quarantine'], {'sessions': 1, 'jobs': 1, 'batches': 1})
        with contextlib.closing(connect(db)) as conn:
            self.assertIsNone(auth.session_user(conn, f"{auth.COOKIE}={state['token']}"))
            self.assertEqual(conn.execute('SELECT status FROM research_jobs').fetchone()[0], 'quarantaene')
        self.assertIn('Quarantäne: 1 Aufträge', audit_trail.events(self.dir, 3)[0]['detail'])
        with contextlib.closing(connect(self.dir.get('sued')['db_path'])) as conn:  # andere Organisation unberührt
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM research_jobs').fetchone()[0], 0)


class AdminMfaTests(unittest.TestCase):
    """F09: Zwei-Faktor-Pflicht für Verwaltungskonten mit Übergangsfrist (Standard 14 Tage)."""

    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name) / 'm'
        self.dir = tenancy.Directory(self.root)
        self.dir.create('nord', 'Nord')
        accounts.create_account(self.dir, 'erika', PW)
        accounts.set_membership(self.dir, 'erika', 'nord', 'admin')
        accounts.create_account(self.dir, 'max', PW)
        accounts.set_membership(self.dir, 'max', 'nord', 'vertrieb')

    def tearDown(self):
        self.tmp.cleanup()

    def age(self, days, membership=True):
        """Stichtag (und Beginn der Mitgliedschaften) ``days`` Tage in die Vergangenheit legen."""
        past = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=days)).strftime('%Y-%m-%d %H:%M:%S')
        with contextlib.closing(sqlite3.connect(self.root / 'organisationen.sqlite3')) as c:
            c.execute("UPDATE directory_settings SET value=? WHERE key='mfa_verwaltung_seit'", (past[:10],))
            if membership:
                c.execute('UPDATE memberships SET created_at=?', (past,))
            c.commit()

    def test_within_grace_period_with_notice(self):
        view, _ = accounts.login(self.dir, 'erika', PW)
        self.assertEqual(view['stage'], 'voll')
        state = accounts.admin_mfa_state(self.dir, 'erika')
        until = (dt.datetime.now(dt.timezone.utc).date() + dt.timedelta(days=accounts.ADMIN_MFA_DAYS)).isoformat()
        self.assertEqual((state['frist_bis'], state['abgelaufen'], state['eingerichtet']), (until, False, False))
        self.assertEqual(accounts.org_access(self.dir, 'erika', 'nord')[0], 'admin')
        self.assertIsNone(accounts.admin_mfa_state(self.dir, 'max'))

    def test_after_deadline_administration_locked_setup_still_possible(self):
        _, open_token = accounts.login(self.dir, 'erika', PW)
        self.age(15)
        self.assertEqual(accounts.session(self.dir, open_token)[1], 'einrichtung', 'offene Sitzung fällt auf die Einrichtung zurück')
        self.assertIsNone(accounts.org_access(self.dir, 'erika', 'nord')[0], 'Organisation nicht mehr erreichbar')
        acc = accounts.session(self.dir, open_token)[0]
        with self.assertRaisesRegex(PermissionError, 'zweiten Faktor'):
            accounts.enter(self.dir, acc, 'nord')
        view, token = accounts.login(self.dir, 'erika', PW)
        self.assertEqual(view['stage'], 'einrichtung')
        self.assertTrue(accounts.admin_mfa_state(self.dir, 'erika')['abgelaufen'])
        secret = accounts.mfa_start(self.dir, token, PW)['secret'].replace(' ', '')  # Einrichtung bleibt möglich
        out, new = accounts.mfa_confirm(self.dir, token, totp.code(secret))
        self.assertEqual(len(out['recovery_codes']), accounts.RECOVERY_CODES)
        self.assertEqual(accounts.session(self.dir, new)[1], 'voll')
        self.assertEqual(accounts.org_access(self.dir, 'erika', 'nord')[0], 'admin')
        with self.assertRaisesRegex(PermissionError, 'Verwaltungskonten'):
            accounts.mfa_disable(self.dir, new, PW, totp.code(secret))
        # andere Rollen: unverändert freiwillig
        self.assertEqual(accounts.login(self.dir, 'max', PW)[0]['stage'], 'voll')
        self.assertEqual(accounts.org_access(self.dir, 'max', 'nord')[0], 'vertrieb')

    def test_grace_period_setting(self):
        for bad in ('91', '-1', 'abc', ''):
            with self.assertRaisesRegex(ValueError, 'mfa_frist_tage'):
                accounts.set_setting(self.dir, 'mfa_frist_tage', bad)
        accounts.set_setting(self.dir, 'mfa_frist_tage', '0')
        self.assertEqual(accounts.login(self.dir, 'erika', PW)[0]['stage'], 'einrichtung')
        accounts.set_setting(self.dir, 'mfa_frist_tage', '30')
        self.age(20)
        self.assertEqual(accounts.login(self.dir, 'erika', PW)[0]['stage'], 'voll')

    def test_new_administrator_gets_own_grace_period(self):
        self.age(100, membership=False)
        self.assertEqual(accounts.login(self.dir, 'erika', PW)[0]['stage'], 'voll', 'Frist ab Beginn der Mitgliedschaft')
        self.age(100)
        self.assertEqual(accounts.login(self.dir, 'erika', PW)[0]['stage'], 'einrichtung')

    def test_http_after_deadline(self):
        self.age(15)
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(self.dir))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            c = Client(f'http://127.0.0.1:{server.server_port}')
            status, data, _ = c.login('erika')
            self.assertEqual((status, data['stage'], data['admin_2fa']['abgelaufen']), (200, 'einrichtung', True))
            self.assertEqual(c.call('/api/zentral/enter', 'POST', {'slug': 'nord'})[0], 401)
            self.assertEqual(c.call('/api/leads')[0], 401)
            status, data, _ = c.call('/api/zentral/status')
            self.assertEqual((data['logged_in'], data['stage']), (False, 'einrichtung'))
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
