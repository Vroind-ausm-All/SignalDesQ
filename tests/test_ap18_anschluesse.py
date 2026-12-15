"""AP18 (2.0.0-dev100): Lizenz-Anschluss je Organisation und HVD-Adapter des Registerportals.

Abnahme laut Plan: „Ohne Schlüssel keine Abrufe“ und „Registry sperrt nicht freigegebene Anbieter“. Dazu: Schlüssel nur je
Organisation und nie in Datenbank, Meldung oder Adresse; Anbieter-ID statt Kopie (Speicherrecht „nur_id“); erlaubte Felder mit
Fundstelle (Speicherrecht „felder“); keine Personenfelder; HVD-Adapter aus, solange nicht live. Alle Abrufe gegen Attrappen.
Anbieter, Domains und Schlüssel sind erfunden.
"""
import contextlib
import dataclasses
import json
import os
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import auth, credentials, lead_finder as lf, tenancy  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import hvd, lizenz, sources  # noqa: E402
from sales_tool.server import SCHEMA_VERSION, make_handler, prepare_database  # noqa: E402
from sales_tool.workday import ContactLocked  # noqa: E402

SECRET = 'sd-test-schluessel-0001'
ANSWER = {'firma': {'name': 'Beispiel Werkzeugbau GmbH', 'rechtsform': 'GmbH', 'adresse': ['Musterweg 1, 70000 Beispielstadt'],
                    'geschaeftsfuehrer': 'Erika Erfunden', 'email': 'info@werkzeugbau.example'}}


def fake_source(review='freigegeben', store_mode='nur_id'):
    return sources.Source('lizenz_test', 'Testanbieter (erfunden)', 'Beispiel Daten GmbH', 'Firmendaten aus eigener Lizenz', 'api',
                          ('api.lizenz.example',), ('name', 'rechtsform', 'anschrift'), 'Vertrag der Organisation',
                          'https://lizenz.example/agb', '2026-12', review, 'Test' if review == 'freigegeben' else '',
                          'laut Vertrag', 24, 'nur die ID' if store_mode == 'nur_id' else 'erlaubte Felder', 'nicht exportiert',
                          'Vertrag der Organisation', 'Engineering', key='organisation', store_mode=store_mode)


SPEC = lizenz.Anbieter('lizenz_test', 'https://api.lizenz.example', '/v1/firmen/{id}',
                       felder={'name': 'firma.name', 'rechtsform': 'firma.rechtsform', 'anschrift': 'firma.adresse.0'},
                       auth_header='X-Api-Key', auth_prefix='', tageslimit=50)


class Recorder:
    """Attrappe für lead_finder.FETCH: merkt sich Adresse und Kopfzeilen, verbindet sich nie."""

    def __init__(self, answer=None, error=None):
        self.calls, self.answer, self.error = [], answer if answer is not None else ANSWER, error

    def __call__(self, url, ua, **kw):
        self.calls.append((url, kw))
        if self.error:
            raise self.error
        return self.answer


@contextlib.contextmanager
def provider(review='freigegeben', store_mode='nur_id', spec=SPEC):
    old_reg, old_spec = dict(sources.REGISTRY), dict(lizenz.ANBIETER)
    sources.REGISTRY['lizenz_test'] = fake_source(review, store_mode)
    lizenz.ANBIETER['lizenz_test'] = spec
    try:
        yield
    finally:
        sources.REGISTRY.clear()
        sources.REGISTRY.update(old_reg)
        lizenz.ANBIETER.clear()
        lizenz.ANBIETER.update(old_spec)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = Path(self.tmp.name) / 'org.sqlite3'
        prepare_database(self.db)
        self.conn = connect(self.db)
        self.lead = self.conn.execute("INSERT INTO leads(company, website) VALUES ('Beispiel Werkzeugbau GmbH', 'https://werkzeugbau.example')").lastrowid
        self.conn.commit()
        self.fetch, self.rec = lf.FETCH, Recorder()
        lf.FETCH = self.rec
        credentials.set_backend(None)  # nur Arbeitsspeicher – nichts landet im Schlüsselbund des Testrechners
        lizenz.CLOCK = iter(range(0, 10 ** 6, 10)).__next__  # jeder Aufruf 10 s später: Mindestabstand nie im Weg

    def tearDown(self):
        lf.FETCH = self.fetch
        lizenz.CLOCK = __import__('time').monotonic
        lizenz.reset()
        sources.reset()
        credentials._MEMORY.clear()
        credentials.set_backend('auto')
        self.conn.close()
        cleanup_tmp(self.tmp)

    def all_text(self):
        """Alle Textwerte aller Tabellen der Datenbank – um zu prüfen, was gespeichert wurde."""
        out = []
        with contextlib.closing(sqlite3.connect(self.db)) as raw:
            for (name,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'"):
                for row in raw.execute(f'SELECT * FROM "{name}"'):
                    out.extend(str(v) for v in row if isinstance(v, str))
        return '\n'.join(out)


class WithoutKeyTests(Base):
    """Abnahme: Ohne Schlüssel keine Abrufe."""

    def test_without_key_no_fetch(self):
        with provider():
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            with self.assertRaises(sources.SourceBlocked) as err:
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertIn('kein eigener Schlüssel', str(err.exception))
            self.assertEqual(self.rec.calls, [], 'keine Verbindung ohne Schlüssel')

    def test_fetch_path_refuses_keyed_source_without_key(self):
        """Auch am gemeinsamen Abrufweg: eine Lizenzquelle wird nie ohne Schlüssel angefragt – selbst wenn einer hinterlegt ist."""
        with provider():
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            with tenancy.use(self.db):
                with self.assertRaises(lf.SourceError) as err:
                    lf.fetch_source('https://api.lizenz.example/v1/firmen/DE-4711', 'ua')
            self.assertTrue(err.exception.blocked)
            self.assertFalse(err.exception.retryable)
            self.assertEqual(self.rec.calls, [])

    def test_key_goes_only_to_its_source(self):
        with tenancy.use(self.db), self.assertRaises(lf.SourceError) as err:
            lf.fetch_source(lf.GLEIF_URL + 'filter%5Bfulltext%5D=x', 'ua', auth={'X-Api-Key': SECRET})
        self.assertIn('nimmt keinen Schlüssel an', str(err.exception))
        self.assertEqual(self.rec.calls, [])

    def test_forgotten_key_stops_fetching(self):
        with provider():
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            lizenz.forget_key(self.conn, 'lizenz_test')
            with self.assertRaises(sources.SourceBlocked):
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertEqual(len(self.rec.calls), 1)
            self.assertEqual(lizenz.links(self.conn, self.lead)['links'][0]['values'], {}, 'Werte im Speicher mit dem Schlüssel verworfen')

    def test_key_is_per_organisation(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        try:
            directory = tenancy.Directory(Path(tmp.name) / 'm')
            nord, sued = (Path(directory.create(s, n)['db_path']) for s, n in (('nord', 'Nord'), ('sued', 'Süd')))
            with provider():
                for db in (nord, sued):
                    prepare_database(db)
                    with connect(db) as c:
                        lid = c.execute("INSERT INTO leads(company) VALUES ('Beispiel AG')").lastrowid
                        c.commit()
                        lizenz.link(c, lid, 'lizenz_test', 'DE-1')
                with connect(nord) as c:
                    lizenz.set_key(c, 'lizenz_test', SECRET)
                    self.assertEqual(lizenz.lookup(c, lid, 'lizenz_test')['values']['name']['value'], 'Beispiel Werkzeugbau GmbH')
                with connect(sued) as c:
                    self.assertFalse(lizenz.view(c)['providers'][0]['key_stored'], 'Süd sieht keinen Schlüssel von Nord')
                    with self.assertRaises(sources.SourceBlocked):
                        lizenz.lookup(c, lid, 'lizenz_test')
                self.assertEqual(len(self.rec.calls), 1, 'nur Nord hat abgerufen')
        finally:
            sources.reset()
            cleanup_tmp(tmp)

    def test_key_never_stored_in_database_url_or_messages(self):
        with provider(store_mode='felder'):
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            lizenz.set_key(self.conn, 'lizenz_test', SECRET, remember=True)
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            url, kw = self.rec.calls[0]
            self.assertEqual(url, 'https://api.lizenz.example/v1/firmen/DE-4711')
            self.assertEqual(kw['auth'], {'X-Api-Key': SECRET}, 'Schlüssel nur als Kopfzeile')
            self.assertNotIn(SECRET, url)
            self.assertNotIn(SECRET, self.all_text(), 'Schlüssel nie in der Datenbank (auch nicht im Prüfprotokoll)')
            self.assertNotIn(SECRET, json.dumps(lizenz.view(self.conn)))
            self.assertNotIn(SECRET, json.dumps(sources.view(self.conn)))
            self.rec.error = lf.SourceError(f'Quelle antwortet mit HTTP 401: ungültiger Schlüssel {SECRET}')
            with self.assertRaises(lf.SourceError) as err:
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertNotIn(SECRET, str(err.exception))
            self.assertIn('***', str(err.exception))

    def test_key_input_is_checked(self):
        with provider():
            for bad in ('', 'kurz', 'zwei\nzeilen-schluessel', 'x' * 501):
                with self.subTest(bad=bad[:10]), self.assertRaises(ValueError):
                    lizenz.set_key(self.conn, 'lizenz_test', bad)
        with self.assertRaises(LookupError):
            lizenz.set_key(self.conn, 'nicht_eingetragen', SECRET)


class RedirectTests(unittest.TestCase):
    """Ein Schlüssel folgt keiner Weiterleitung: urllib nähme die Kopfzeile sonst zu jedem Ziel mit. Nur 127.0.0.1."""

    def serve(self, handler):
        server = ThreadingHTTPServer(('127.0.0.1', 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        return server

    def test_key_never_follows_a_redirect(self):
        seen = []

        class Target(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(dict(self.headers))
                self.send_response(200)
                self.send_header('Content-Type', 'application/json')
                self.send_header('Content-Length', '2')
                self.end_headers()
                self.wfile.write(b'{}')

            def log_message(self, *args):
                pass

        target = self.serve(Target)

        class Hop(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(302)
                self.send_header('Location', f'http://127.0.0.1:{target.server_port}/fremd')
                self.send_header('Content-Length', '0')
                self.end_headers()

            def log_message(self, *args):
                pass

        hop = self.serve(Hop)
        url = f'http://127.0.0.1:{hop.server_port}/v1/firmen/DE-4711'
        with mock.patch.dict(os.environ, {'NO_PROXY': '127.0.0.1', 'no_proxy': '127.0.0.1'}):
            with self.assertRaises(lf.SourceError) as err:
                lf._http(url, 'ua', auth={'X-Api-Key': SECRET})
            self.assertIn('Weiterleitung', str(err.exception))
            self.assertNotIn(SECRET, str(err.exception))
            self.assertFalse(err.exception.retryable)
            self.assertEqual(seen, [], 'das Weiterleitungsziel wird mit Schlüssel nie angefragt')
            # Prüft den Aufbau: Ohne Schlüssel kommt die Weiterleitung am Ziel an (bisheriges Verhalten offener Quellen).
            self.assertEqual(lf._http(url, 'ua'), {})
            self.assertEqual(len(seen), 1)
            self.assertNotIn('X-Api-Key', seen[0])


class RegistryBlocksTests(Base):
    """Abnahme: Registry sperrt nicht freigegebene Anbieter."""

    def test_unchecked_provider_is_blocked_even_with_key(self):
        with provider(review='ungeprueft'):
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            self.conn.execute("INSERT INTO license_links(lead_id, source, external_id) VALUES (?, 'lizenz_test', 'DE-4711')", (self.lead,))
            with self.assertRaises(sources.SourceBlocked) as err:
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertIn('nicht geprüft', str(err.exception))
            with self.assertRaises(sources.SourceBlocked):
                lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-0815')
            with self.assertRaises(sources.SourceBlocked):
                sources.set_enabled(self.conn, 'lizenz_test', True)
            with tenancy.use(self.db), self.assertRaises(lf.SourceError):
                lf.fetch_source('https://api.lizenz.example/v1/firmen/DE-4711', 'ua', auth={'X-Api-Key': SECRET})
            self.assertEqual(self.rec.calls, [], 'kein Abruf eines ungeprüften Anbieters')

    def test_provider_switched_off_by_organisation_is_blocked(self):
        with provider():
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            sources.set_enabled(self.conn, 'lizenz_test', False)
            with self.assertRaises(sources.SourceBlocked) as err:
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertIn('ausgeschaltet', str(err.exception))
            self.assertFalse(lizenz.links(self.conn, self.lead)['links'][0]['available'])
            self.assertEqual(self.rec.calls, [])

    def test_spec_without_registry_entry_is_not_a_provider(self):
        old = dict(lizenz.ANBIETER)
        try:
            lizenz.ANBIETER['lizenz_test'] = SPEC  # Adapter ohne Registry-Eintrag
            self.assertEqual(lizenz.providers(), [])
            self.assertIn('steht nicht in der Source Registry', lizenz.check_spec(SPEC)[0])
            with self.assertRaises(LookupError):
                lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
        finally:
            lizenz.ANBIETER.clear()
            lizenz.ANBIETER.update(old)
        self.assertEqual(self.rec.calls, [])

    def test_spec_must_match_registry(self):
        with provider():
            bad = [dataclasses.replace(SPEC, base_url='https://andere-firma.example'),
                   dataclasses.replace(SPEC, base_url='http://api.lizenz.example'),
                   dataclasses.replace(SPEC, felder={'telefon': 'firma.tel'}),
                   dataclasses.replace(SPEC, felder={'name': 'firma.geschaeftsfuehrer', 'geschaeftsfuehrer': 'firma.gf'}),
                   dataclasses.replace(SPEC, lookup_path='/v1/firmen')]
            for spec in bad:
                with self.subTest(spec=spec):
                    self.assertTrue(lizenz.check_spec(spec))
            self.assertEqual(lizenz.check_spec(SPEC), [])

    def test_open_sources_need_no_key_and_keep_working(self):
        with tenancy.use(self.db):
            self.assertIs(sources.assert_allowed('gleif'), sources.REGISTRY['gleif'])
            lf.fetch_source(lf.GLEIF_URL + 'filter%5Bfulltext%5D=x', 'ua')
        self.assertEqual(len(self.rec.calls), 1)
        self.assertNotIn('auth', self.rec.calls[0][1])

    def test_production_registry_has_no_unapproved_keyed_provider_switched_on(self):
        """Ausgeliefert: kein Lizenzanbieter ohne Freigabe; jeder eingetragene Adapter passt zu seiner Registry-Quelle."""
        for spec in lizenz.ANBIETER.values():
            self.assertEqual(lizenz.check_spec(spec), [], spec.source_id)
        for src in sources.REGISTRY.values():
            self.assertIn(src.key, sources.KEY_MODES, src.id)
            self.assertIn(src.store_mode, sources.STORE_MODES, src.id)
            if src.key == 'organisation' and src.review == 'freigegeben':
                self.assertTrue(src.approved_by, src.id)


class StorageRightTests(Base):
    """Anbieter-ID statt Kopie: Speicherrecht je Anbieter aus der Registry."""

    def test_id_only_keeps_values_out_of_the_database(self):
        with provider(store_mode='nur_id'):
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            r = lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertFalse(r['stored'])
            self.assertEqual(r['values']['anschrift'], {'value': 'Musterweg 1, 70000 Beispielstadt', 'json_path': 'firma.adresse.0'})
            self.assertNotIn('Musterweg 1', self.all_text(), 'Werte des Anbieters stehen nicht in der Datenbank')
            row = self.conn.execute('SELECT external_id, stored_json, response_sha256 FROM license_links').fetchone()
            self.assertEqual(tuple(row), ('DE-4711', '{}', ''))
            shown = lizenz.links(self.conn, self.lead)['links'][0]
            self.assertEqual(shown['values']['name']['value'], 'Beispiel Werkzeugbau GmbH', 'angezeigt aus dem Arbeitsspeicher')
            lizenz.CLOCK = lambda: 10 ** 9  # nach Ablauf der Wiederverwendungszeit
            self.assertEqual(lizenz.links(self.conn, self.lead)['links'][0]['values'], {})

    def test_fields_right_stores_only_allowed_fields_with_evidence(self):
        with provider(store_mode='felder'):
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            r = lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertTrue(r['stored'])
            row = self.conn.execute('SELECT stored_json, response_sha256, retrieved_at FROM license_links').fetchone()
            stored = json.loads(row['stored_json'])
            self.assertEqual(set(stored), {'name', 'rechtsform', 'anschrift'})
            self.assertTrue(all(v['json_path'] for v in stored.values()), 'jeder Wert mit Fundstelle')
            self.assertRegex(row['response_sha256'], r'^[0-9a-f]{64}$')
            self.assertTrue(row['retrieved_at'])
            text = self.all_text()
            self.assertNotIn('Erika Erfunden', text, 'keine Personen (Regel 5)')
            self.assertNotIn('info@werkzeugbau.example', text)

    def test_unlink_and_company_deletion_remove_stored_values(self):
        with provider(store_mode='felder'):
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            lizenz.unlink(self.conn, self.lead, 'lizenz_test')
            self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM license_links').fetchone()[0], 0)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            self.conn.execute('DELETE FROM leads WHERE id=?', (self.lead,))
            self.conn.commit()
            self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM license_links').fetchone()[0], 0)

    def test_new_id_drops_old_values(self):
        with provider(store_mode='felder'):
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-0815')
            row = self.conn.execute('SELECT external_id, stored_json FROM license_links').fetchone()
            self.assertEqual(tuple(row), ('DE-0815', '{}'))

    def test_provider_id_is_checked_and_encoded(self):
        with provider():
            for bad in ('', '../geheim', 'a b', 'x' * 81, 'DE/1'):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    lizenz.link(self.conn, self.lead, 'lizenz_test', bad)
            with self.assertRaises(LookupError):
                lizenz.link(self.conn, 99999, 'lizenz_test', 'DE-1')
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE:47.11')
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertEqual(self.rec.calls[0][0], 'https://api.lizenz.example/v1/firmen/DE%3A47.11')

    def test_daily_limit_and_interval(self):
        with provider(spec=dataclasses.replace(SPEC, tageslimit=2)):
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            with self.assertRaises(sources.SourceBlocked) as err:
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertIn('Tageslimit', str(err.exception))
            self.assertEqual(len(self.rec.calls), 2)
            today, lizenz.TODAY = lizenz.TODAY, lambda: '2099-01-01'  # nächster Tag: Zähler beginnt neu
            try:
                lizenz.CLOCK = lambda: 10.0 ** 7
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
                with self.assertRaises(sources.SourceBlocked) as err:
                    lizenz.lookup(self.conn, self.lead, 'lizenz_test')  # gleicher Zeitpunkt: Mindestabstand
                self.assertIn('warten', str(err.exception))
            finally:
                lizenz.TODAY = today
            self.assertEqual(len(self.rec.calls), 3)

    def test_file_shows_licenses_only_when_there_is_something(self):
        from sales_tool.workday import lead_file
        self.assertIsNone(lead_file(self.conn, self.lead)['licenses'], 'ohne Anbieter kein Bereich')
        with provider():
            lic = lead_file(self.conn, self.lead)['licenses']
            self.assertEqual([p['id'] for p in lic['providers']], ['lizenz_test'])
            self.assertFalse(lic['providers'][0]['key_stored'])
            self.assertEqual(lic['links'], [])


class LockTests(Base):
    """Sperre gilt auch beim Lizenzanbieter: Eine gesperrte Firma wird weder verknüpft noch abgerufen (Regel 2)."""

    def test_suppressed_company_is_neither_linked_nor_fetched(self):
        with provider():
            lizenz.set_key(self.conn, 'lizenz_test', SECRET)
            lizenz.link(self.conn, self.lead, 'lizenz_test', 'DE-4711')  # verknüpft, bevor die Sperre kam
            add_suppression(self.conn, 'domain', 'https://werkzeugbau.example', 'Widerspruch (Test)')
            self.conn.commit()
            with self.assertRaises(ContactLocked) as err:
                lizenz.lookup(self.conn, self.lead, 'lizenz_test')
            self.assertIn('Sperrliste', str(err.exception))
            self.assertEqual(self.rec.calls, [], 'keine Verbindung zum Anbieter für eine gesperrte Firma')
            self.assertIn('Sperrliste', lizenz.for_lead(self.conn, self.lead)['locked'])
            lizenz.unlink(self.conn, self.lead, 'lizenz_test')  # Entfernen bleibt möglich

    def test_objection_blocks_linking(self):
        with provider():
            other = self.conn.execute("INSERT INTO leads(company, permission) VALUES ('Widerspruch Beispiel GmbH', "
                                      "'nicht_kontaktieren')").lastrowid
            self.conn.commit()
            with self.assertRaises(ContactLocked):
                lizenz.link(self.conn, other, 'lizenz_test', 'DE-4712')
            self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM license_links').fetchone()[0], 0)
            self.assertEqual(lizenz.for_lead(self.conn, self.lead)['locked'], '', 'offene Firma bleibt offen')


class HvdTests(Base):
    def live(self, review='ungeprueft'):
        old = (hvd.ENDPOINT, sources.REGISTRY[sources.HVD])
        hvd.ENDPOINT = 'https://hvd.registerportal.example'
        sources.REGISTRY[sources.HVD] = dataclasses.replace(old[1], hosts=('hvd.registerportal.example',), review=review,
                                                            approved_by='Test' if review == 'freigegeben' else '')
        self.addCleanup(lambda: (setattr(hvd, 'ENDPOINT', old[0]), sources.REGISTRY.__setitem__(sources.HVD, old[1]), sources.reset()))

    def test_registry_entry_is_unchecked_and_off(self):
        src = sources.REGISTRY[sources.HVD]
        self.assertEqual((src.review, src.approved_by, src.access), ('ungeprueft', '', 'api'))
        self.assertTrue(all(h.endswith('.invalid') for h in src.hosts), 'Platzhalter-Host löst nie auf')
        self.assertFalse(hvd.live())
        self.assertFalse(sources.enabled(sources.HVD))
        with self.assertRaises(sources.SourceBlocked):
            sources.set_enabled(self.conn, sources.HVD, True)
        st = hvd.status()
        self.assertEqual((st['live'], st['enabled']), (False, False))
        self.assertIn('nicht veröffentlicht', st['reason'])
        row = {s['id']: s for s in sources.view(self.conn)['sources']}[sources.HVD]
        self.assertFalse(row['live'])
        self.assertFalse(row['enabled'])

    def test_not_live_means_no_fetch(self):
        with self.assertRaises(sources.SourceBlocked) as err:
            hvd.lookup(self.conn, 'Stuttgart', 'HRB 12345')
        self.assertIn('noch nicht live', str(err.exception))
        self.assertEqual(self.rec.calls, [])

    def test_registry_blocks_unapproved_endpoint_even_when_live(self):
        """Abnahme: Registry sperrt nicht freigegebene Anbieter – auch wenn der Endpunkt eingetragen ist."""
        self.live('ungeprueft')
        with self.assertRaises(sources.SourceBlocked) as err:
            hvd.lookup(self.conn, 'Stuttgart', 'HRB 12345')
        self.assertIn('nicht geprüft', str(err.exception))
        with tenancy.use(self.db), self.assertRaises(lf.SourceError):
            lf.fetch_source('https://hvd.registerportal.example/unternehmen', 'ua')
        self.assertEqual(self.rec.calls, [])

    def test_approved_endpoint_returns_company_fields_only(self):
        self.live('freigegeben')
        self.rec.answer = {'data': [{'companyName': 'Beispiel Werkzeugbau GmbH', 'companyLegalForm': 'GmbH',
                                     'companyRegisteredAddress': {'street': 'Musterweg 1', 'postalCode': '70000', 'city': 'Beispielstadt'},
                                     'registerCourt': 'Stuttgart', 'companyRegistrationNumber': 'HRB 12345', 'companyStatus': 'aktiv',
                                     'euid': 'DEXXXX.HRB12345', 'representatives': [{'name': 'Erika Erfunden', 'role': 'Geschäftsführerin'}]}]}
        r = hvd.lookup(self.conn, 'Stuttgart', 'HRB 12345')
        url = self.rec.calls[0][0]
        self.assertTrue(url.startswith('https://hvd.registerportal.example/'))
        self.assertIn('HRB%2012345', url)
        self.assertNotIn('auth', self.rec.calls[0][1], 'offene Schnittstelle ohne Schlüssel')
        self.assertEqual(r['values']['anschrift'], {'value': 'Musterweg 1, 70000, Beispielstadt', 'json_path': 'data.0.companyRegisteredAddress'})
        self.assertEqual(r['values']['registernummer']['value'], 'HRB 12345')
        self.assertNotIn('Erika', json.dumps(r), 'Vertretungsberechtigte werden verworfen')
        self.assertRegex(r['response_sha256'], r'^[0-9a-f]{64}$')

    def test_lookup_input_is_checked(self):
        self.live('freigegeben')
        for court, number in (('', 'HRB 1'), ('Stuttgart', '12345'), ('Stuttgart', 'HRB 1; DROP'), ('<x>', 'HRB 1')):
            with self.subTest(court=court, number=number), self.assertRaises(ValueError):
                hvd.lookup(self.conn, court, number)
        self.assertEqual(self.rec.calls, [])


class ServerTests(Base):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def req(self, path, method='GET', body=None):
        data = json.dumps(body).encode() if body is not None else None
        headers = {'Content-Type': 'application/json'} if data else {}
        with urlopen(Request(self.base + path, data=data, method=method, headers=headers), timeout=5) as resp:
            return resp.status, json.load(resp)

    def test_routes_link_fetch_and_never_echo_the_key(self):
        with provider():
            _, view = self.req('/api/lizenzen')
            self.assertEqual(view['providers'][0]['id'], 'lizenz_test')
            self.assertFalse(view['providers'][0]['key_stored'])
            self.req(f'/api/leads/{self.lead}/lizenzen/lizenz_test', 'PUT', {'external_id': 'DE-4711'})
            with self.assertRaises(HTTPError) as err:
                self.req(f'/api/leads/{self.lead}/lizenzen/lizenz_test/abruf', 'POST', {})
            self.assertEqual(err.exception.code, 403)
            self.assertIn('Schlüssel', json.load(err.exception)['error'])
            _, saved = self.req('/api/lizenzen/lizenz_test/schluessel', 'PUT', {'key': SECRET})
            self.assertNotIn(SECRET, json.dumps(saved))
            _, got = self.req(f'/api/leads/{self.lead}/lizenzen/lizenz_test/abruf', 'POST', {})
            self.assertEqual(got['values']['rechtsform']['value'], 'GmbH')
            _, listed = self.req(f'/api/leads/{self.lead}/lizenzen')
            self.assertEqual(listed['links'][0]['values']['rechtsform']['value'], 'GmbH')
            _, view = self.req('/api/lizenzen')
            self.assertTrue(view['providers'][0]['key_stored'])
            self.assertNotIn(SECRET, json.dumps(view))
            self.req('/api/lizenzen/lizenz_test/schluessel', 'DELETE')
            with self.assertRaises(HTTPError) as err:
                self.req(f'/api/leads/{self.lead}/lizenzen/lizenz_test/abruf', 'POST', {})
            self.assertEqual(err.exception.code, 403)
            with self.assertRaises(HTTPError) as err:
                self.req('/api/lizenzen/erfunden/schluessel', 'PUT', {'key': SECRET})
            self.assertEqual(err.exception.code, 404)
            self.assertEqual(len(self.rec.calls), 1)

    def test_locked_company_gets_409_without_connection(self):
        with provider():
            self.req('/api/lizenzen/lizenz_test/schluessel', 'PUT', {'key': SECRET})
            self.req(f'/api/leads/{self.lead}/lizenzen/lizenz_test', 'PUT', {'external_id': 'DE-4711'})
            self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (self.lead,))
            self.conn.commit()
            with self.assertRaises(HTTPError) as err:
                self.req(f'/api/leads/{self.lead}/lizenzen/lizenz_test/abruf', 'POST', {})
            self.assertEqual(err.exception.code, 409)
            self.assertIn('Widerspruch', json.load(err.exception)['error'])
            self.assertEqual(self.rec.calls, [])

    def test_empty_registry_says_so(self):
        _, view = self.req('/api/lizenzen')
        self.assertEqual(view['providers'], [])
        self.assertIn('E2', view['notice'])

    def test_only_admin_manages_keys(self):
        self.assertTrue(auth.allowed('admin', 'PUT', '/api/lizenzen/lizenz_test/schluessel'))
        for role in ('vertrieb', 'buchhaltung', 'lesen'):
            self.assertFalse(auth.allowed(role, 'PUT', '/api/lizenzen/lizenz_test/schluessel'), role)
            self.assertFalse(auth.allowed(role, 'DELETE', '/api/lizenzen/lizenz_test/schluessel'), role)
        self.assertTrue(auth.allowed('vertrieb', 'GET', '/api/lizenzen'))


class MigrationTests(unittest.TestCase):
    def test_schema_57_gets_license_links(self):
        self.assertGreaterEqual(SCHEMA_VERSION, 58)  # 58 = AP18
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        try:
            db = Path(tmp.name) / 'alt.sqlite3'
            prepare_database(db)
            with contextlib.closing(sqlite3.connect(db)) as raw, raw:
                raw.execute("INSERT INTO leads(company) VALUES ('Alt GmbH')")
                raw.execute('DROP TABLE license_links')
                raw.execute('PRAGMA user_version = 57')
            self.assertTrue(prepare_database(db), 'Sicherung vor der Migration')
            prepare_database(db)  # zweiter Start: nichts doppelt
            with contextlib.closing(connect(db)) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                cols = {r[1] for r in conn.execute('PRAGMA table_info(license_links)')}
                self.assertTrue({'lead_id', 'source', 'external_id', 'stored_json', 'response_sha256', 'retrieved_at'} <= cols)
                self.assertEqual(conn.execute("SELECT company FROM leads").fetchone()[0], 'Alt GmbH')
        finally:
            cleanup_tmp(tmp)


if __name__ == '__main__':
    unittest.main()
