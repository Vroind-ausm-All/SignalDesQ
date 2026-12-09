"""R3.3/R3.4 (2.0.0-dev73): Registerdokumente per Upload und Konzernbeziehungen aus GLEIF Level 2.

Abnahme laut Plan:
- R3.4: Upload landet nur im Parser-Prozess; Belege mit Seite.
- R3.3: Beziehungen mit Quelle und Stand; Ausnahmen sichtbar; nur gemeldete Konsolidierung.
Alle Firmen, LEIs und Dokumente sind erfunden und werden im Test erzeugt; keine Netzabfragen.
"""
import contextlib
import io
import json
import sqlite3
import sys
import tempfile
import threading
import unittest
import zipfile
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_r3_documents import make_pdf, make_zip  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import docparse, register_docs  # noqa: E402
from sales_tool.company_data import add_suppression, set_fact_status  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.research import catalog as cat  # noqa: E402
from sales_tool.research import documents, evidence  # noqa: E402
from sales_tool.server import SCHEMA_VERSION, make_handler, prepare_database  # noqa: E402
from sales_tool.workday import ContactLocked  # noqa: E402


def lei(prefix):
    """Erfundene, aber prüfziffergültige LEI (ISO 17442) aus 18 Zeichen."""
    base = (prefix.upper() + '0' * 18)[:18]
    check = 98 - int(''.join(str(int(c, 36)) for c in base + '00')) % 97
    return f'{base}{check:02d}'


CHILD, MOTHER, TOP, OTHER = lei('FIKTIVKIND'), lei('FIKTIVMUTTER'), lei('FIKTIVSPITZE'), lei('FIKTIVANDERE')

LEVEL1 = ('LEI,Entity.LegalName,Entity.LegalAddress.City,Entity.LegalAddress.PostalCode,Entity.LegalAddress.Country,'
          'Entity.EntityStatus,Registration.RegistrationStatus,Registration.LastUpdateDate\n'
          f'{CHILD},Fiktiv Kind GmbH,Musterstadt,12345,DE,ACTIVE,ISSUED,2026-10-01T00:00:00Z\n'
          f'{MOTHER},Fiktiv Mutter AG,Beispielhausen,54321,DE,ACTIVE,ISSUED,2026-09-01T00:00:00Z\n'
          f'{OTHER},Fiktiv Andere KG,Musterstadt,12345,DE,ACTIVE,ISSUED,2026-09-01T00:00:00Z\n')
RR_HEAD = ('Relationship.StartNode.NodeID,Relationship.StartNode.NodeIDType,Relationship.EndNode.NodeID,Relationship.EndNode.NodeIDType,'
           'Relationship.RelationshipType,Relationship.RelationshipStatus,Registration.RegistrationStatus,Registration.LastUpdateDate,'
           'Registration.ValidationSources\n')
RR = (RR_HEAD
      + f'{CHILD},LEI,{MOTHER},LEI,IS_DIRECTLY_CONSOLIDATED_BY,ACTIVE,PUBLISHED,2026-08-15T10:00:00Z,FULLY_CORROBORATED\n'
      + f'{CHILD},LEI,{TOP},LEI,IS_ULTIMATELY_CONSOLIDATED_BY,ACTIVE,PUBLISHED,2026-08-15T10:00:00Z,FULLY_CORROBORATED\n'
      + f'{CHILD},LEI,{OTHER},LEI,IS_INTERNATIONAL_BRANCH_OF,ACTIVE,PUBLISHED,2026-08-15T10:00:00Z,FULLY_CORROBORATED\n'
      + f'{lei("FREMD")},LEI,{MOTHER},LEI,IS_DIRECTLY_CONSOLIDATED_BY,ACTIVE,PUBLISHED,2026-08-15T10:00:00Z,FULLY_CORROBORATED\n')
REPEX = ('LEI,ExceptionCategory,ExceptionReason,ExceptionReference\n'
         f'{MOTHER},DIRECT_ACCOUNTING_CONSOLIDATION_PARENT,NATURAL_PERSONS,\n'
         f'{MOTHER},ULTIMATE_ACCOUNTING_CONSOLIDATION_PARENT,NATURAL_PERSONS,\n'
         f'{CHILD},DIRECT_ACCOUNTING_CONSOLIDATION_PARENT,NON_CONSOLIDATING,\n')

AUSZUG = ['Handelsregister B des Amtsgerichts Musterstadt', 'Firma: Fiktiv Kind GmbH', 'Amtsgericht Musterstadt HRB 4711',
          'Geschäftsführerin: Erika Beispiel, geb. 01.01.1970', f'LEI {CHILD} · USt-IdNr. DE 136 695 976']


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'r3.sqlite3'
        self.conn = connect(self.db)
        init_db(self.conn)
        self.lead = self.conn.execute("INSERT INTO leads(company, website) VALUES ('Fiktiv Kind GmbH', 'https://kind.example')").lastrowid
        self.conn.commit()
        self.cat = cat.catalog_path(self.db)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def load(self, name, text, kind='golden'):
        path = Path(self.tmp.name) / name
        path.write_text(text, encoding='utf-8')
        res = cat.import_file(self.cat, path, kind, ('DE',), filename=name)
        self.assertEqual(res['status'], 'fertig', res.get('error'))
        return res


class RegisterUploadTests(Base):
    """R3.4: Upload → nur Parser-Prozess → ungeprüfte Feldbelege mit Seite."""

    def test_upload_reads_only_in_the_parser_process_and_proposes_values_with_page(self):
        with mock.patch.object(docparse, 'parse', side_effect=AssertionError('im Hauptprozess gelesen')), \
                mock.patch.object(documents, 'parse', wraps=documents.parse) as spy:
            d = register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'auszug.pdf', 'registerauszug')
        spy.assert_called_once()
        got = {v['field']: v for v in d['values']}
        self.assertEqual(got['register_number']['value'], 'HRB 4711')
        self.assertEqual(got['register_number']['ref']['locator'], {'kind': 'pdf', 'page': 3, 'quote': 'HRB 4711'})
        self.assertEqual(got['register_court']['value'], 'Amtsgericht Musterstadt')
        self.assertEqual(got['legal_name']['value'], 'Fiktiv Kind GmbH')
        self.assertEqual(got['legal_form']['value'], 'GmbH')
        self.assertEqual(got['vat_id']['value'], 'DE136695976')
        self.assertEqual(got['lei']['value'], CHILD)
        self.assertEqual(got['lei']['where'], 'Seite 5')
        for v in d['values']:
            self.assertEqual(evidence.check_ref(v['ref']), [], v['field'])
            self.assertEqual(v['status'], 'ungeprueft', 'Vorschlag, nicht übernommen')
        lead = self.conn.execute('SELECT register_number, legal_name FROM leads WHERE id=?', (self.lead,)).fetchone()
        self.assertEqual((lead['register_number'] or '', lead['legal_name'] or ''), ('', ''), 'erst „bestätigt“ schreibt in die Firma')
        set_fact_status(self.conn, got['register_number']['fact_id'], 'bestaetigt')
        self.assertEqual(self.conn.execute('SELECT register_number FROM leads WHERE id=?', (self.lead,)).fetchone()[0], 'HRB 4711')

    def test_no_persons_are_taken_over(self):
        d = register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'auszug.pdf')
        self.assertNotIn('Erika', json.dumps(d, ensure_ascii=False))
        stored = self.conn.execute('SELECT * FROM source_documents').fetchone()
        self.assertNotIn('Erika', json.dumps(dict(stored), ensure_ascii=False), 'Dokumenttext wird nicht gespeichert')
        for table in ('decision_contacts', 'contact_candidates'):
            self.assertEqual(self.conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0, table)

    def test_xml_and_zip_get_path_and_member(self):
        xml = ('<?xml version="1.0" encoding="UTF-8"?><registerinhalt xmlns="urn:fiktiv"><firma>Fiktiv Kind GmbH</firma>'
               '<register>Amtsgericht Musterstadt HRB 4711</register></registerinhalt>').encode()
        d = register_docs.add_document(self.conn, self.lead, xml, 'inhalt.xml', 'strukturiert')
        got = {v['field']: v for v in d['values']}
        self.assertEqual(got['legal_name']['ref']['locator']['path'], '/registerinhalt[1]/firma[1]')
        self.assertEqual(got['register_number']['ref']['locator']['path'], '/registerinhalt[1]/register[1]')
        z = register_docs.add_document(self.conn, self.lead, make_zip({'akte/auszug.pdf': make_pdf(AUSZUG[:3])}), 'paket.zip')
        num = next(v for v in z['values'] if v['field'] == 'register_number')
        self.assertEqual(num['where'], 'akte/auszug.pdf · Seite 3')

    def test_attacks_and_garbage_are_refused_with_reason(self):
        xxe = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>'
        with self.assertRaises(documents.DocumentRejected):
            register_docs.add_document(self.conn, self.lead, xxe, 'boese.xml')
        with self.assertRaises(ValueError):
            register_docs.add_document(self.conn, self.lead, b'x' * (register_docs.MAX_UPLOAD + 1), 'gross.pdf')
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM source_documents').fetchone()[0], 0)

    def test_no_value_without_page(self):
        content = b'BT (Amtsgericht Musterstadt HRB 4711) Tj ET'
        loose = b'%PDF-1.4\n' + b'4 0 obj << /Length %d >> stream\n' % len(content) + content + b'\nendstream endobj\n'
        d = register_docs.add_document(self.conn, self.lead, loose, 'lose.pdf')
        self.assertEqual(d['values'], [], 'PDF ohne Seitenbaum: keine Fundstelle, kein Vorschlag')
        self.assertTrue(any('kein negativer Befund' in w for w in d['warnings']))

    def test_locked_company_gets_no_upload(self):
        add_suppression(self.conn, 'domain', 'kind.example', 'Widerspruch')
        with self.assertRaises(ContactLocked):
            register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'auszug.pdf')

    def test_suppressed_register_is_flagged(self):
        add_suppression(self.conn, 'register', ('Amtsgericht Musterstadt', 'HRB 4711'), 'Widerspruch')
        d = register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'auszug.pdf')
        self.assertTrue(any('Sperrliste' in w for w in d['warnings']), d['warnings'])

    def test_same_file_once_and_delete_keeps_confirmed_values(self):
        d = register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'auszug.pdf')
        again = register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'kopie.pdf')
        self.assertTrue(again['duplicate'])
        keep = next(v for v in d['values'] if v['field'] == 'register_number')
        set_fact_status(self.conn, keep['fact_id'], 'bestaetigt')
        res = register_docs.delete_document(self.conn, d['id'])
        self.assertEqual(res['removed_proposals'], len(d['values']) - 1)
        left = [r['field'] for r in self.conn.execute('SELECT field FROM company_facts WHERE lead_id=?', (self.lead,))]
        self.assertEqual(left, ['register_number'])

    def test_deleting_the_company_removes_its_documents(self):
        register_docs.add_document(self.conn, self.lead, make_pdf(AUSZUG), 'auszug.pdf')
        self.conn.execute('DELETE FROM leads WHERE id=?', (self.lead,))
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM source_documents').fetchone()[0], 0)


class GroupRelationTests(Base):
    """R3.3: GLEIF Level 2 – gemeldete Mütter mit Quelle und Stand, Meldeausnahmen sichtbar."""

    def test_level2_needs_level1_first(self):
        path = Path(self.tmp.name) / 'rr.csv'
        path.write_text(RR, encoding='utf-8')
        res = cat.import_file(self.cat, path, 'golden', filename='rr.csv')
        self.assertEqual(res['status'], 'fehler')
        self.assertIn('Level-1', res['error'])

    def test_relationships_with_source_as_of_and_evidence(self):
        self.load('lei.csv', LEVEL1)
        res = self.load('rr.csv', RR)
        self.assertEqual(res['source'], cat.SOURCE_RR)
        self.assertEqual(res['skipped'], {'andere_art': 1, 'nicht_im_katalog': 1}, 'Zweigniederlassung und Fremdfirma nicht übernommen')
        g = cat.group_relations(self.cat, CHILD)
        by = {p['kind']: p for p in g['parents']}
        self.assertEqual(set(by), {'direct_parent', 'ultimate_parent'})
        self.assertEqual(by['direct_parent']['parent_name'], 'Fiktiv Mutter AG')
        self.assertEqual(by['ultimate_parent']['parent_name'], '', 'oberste Mutter nicht im Katalog: nur LEI, kein erfundener Name')
        self.assertEqual(by['direct_parent']['as_of'], '2026-08-15T10:00:00Z')
        self.assertTrue(by['direct_parent']['current'])
        ref = by['direct_parent']['evidence']
        self.assertEqual(evidence.check_ref(ref), [])
        self.assertEqual((ref['locator']['row'], ref['locator']['column'], ref['value']), (2, 'Relationship.EndNode.NodeID', MOTHER))

    def test_exceptions_are_visible_and_reported_parent_wins(self):
        self.load('lei.csv', LEVEL1)
        self.load('rr.csv', RR)
        self.load('repex.csv', REPEX)
        mother = cat.group_relations(self.cat, MOTHER)
        self.assertEqual(mother['parents'], [])
        self.assertEqual({(e['kind'], e['reason']) for e in mother['exceptions']},
                         {('direct_parent', 'NATURAL_PERSONS'), ('ultimate_parent', 'NATURAL_PERSONS')})
        self.assertIn('natürliche Personen', mother['exceptions'][0]['reason_label'])
        self.assertEqual(evidence.check_ref(mother['exceptions'][0]['evidence']), [])
        child = cat.group_relations(self.cat, CHILD)
        self.assertEqual(child['exceptions'], [], 'gemeldete direkte Mutter geht der älteren Ausnahme vor')

    def test_exceptions_in_golden_copy_spelling_2026(self):
        """Echte Golden Copy (Stand 2026-12-09): „Exception.Category“, „Exception.Reason.1…5“, „Exception.Reference.1…5“ mit
        Punkt. Vorher wurde die Datei als „keine GLEIF-Datei“ abgelehnt (AP03, Spaltenabgleich an der echten Datei)."""
        head = ('"LEI","Exception.Category","Exception.Reason.1","Exception.Reason.2","Exception.Reason.3","Exception.Reason.4",'
                '"Exception.Reason.5","Exception.Reference.1","Exception.Reference.2","Exception.Reference.3",'
                '"Exception.Reference.4","Exception.Reference.5"\n')
        tail = ',"","","","","","","","",""\n'
        self.load('lei.csv', LEVEL1)
        self.load('repex.csv', head + f'"{MOTHER}","DIRECT_ACCOUNTING_CONSOLIDATION_PARENT","NON_CONSOLIDATING"' + tail
                  + f'"{MOTHER}","ULTIMATE_ACCOUNTING_CONSOLIDATION_PARENT","NO_KNOWN_PERSON"' + tail)
        got = cat.group_relations(self.cat, MOTHER)['exceptions']
        self.assertEqual({(e['kind'], e['reason']) for e in got},
                         {('direct_parent', 'NON_CONSOLIDATING'), ('ultimate_parent', 'NO_KNOWN_PERSON')})
        ref = got[0]['evidence']
        self.assertEqual(evidence.check_ref(ref), [])
        self.assertEqual((ref['locator']['row'], ref['locator']['column']), (2, 'Exception.Reason.1'))

    def test_golden_copy_replaces_and_delta_changes(self):
        self.load('lei.csv', LEVEL1)
        self.load('rr.csv', RR)
        lapsed = RR_HEAD + f'{CHILD},LEI,{MOTHER},LEI,IS_DIRECTLY_CONSOLIDATED_BY,INACTIVE,LAPSED,2026-11-01T00:00:00Z,PARTIALLY_CORROBORATED\n'
        self.load('delta.csv', lapsed, 'delta')
        g = cat.group_relations(self.cat, CHILD)
        direct = next(p for p in g['parents'] if p['kind'] == 'direct_parent')
        self.assertFalse(direct['current'], 'inaktive Beziehung ist nicht mehr aktuell')
        self.assertEqual(len(g['parents']), 2, 'Delta lässt die oberste Mutter stehen')
        self.load('rr2.csv', lapsed)
        self.assertEqual([p['kind'] for p in cat.group_relations(self.cat, CHILD)['parents']], ['direct_parent'],
                         'Golden Copy: nicht mehr gemeldete Beziehung entfällt')

    def test_firmenakte_view_and_reports_for_the_graph(self):
        self.load('lei.csv', LEVEL1)
        g = register_docs.group_view(self.conn, self.db, self.lead)
        self.assertIsNone(g['lei'])
        self.assertIn('Keine LEI', g['notice'])
        with self.assertRaises(ValueError):
            register_docs.set_lei(self.conn, self.db, self.lead, CHILD[:-1] + ('0' if CHILD[-1] != '0' else '1'))
        with self.assertRaises(ValueError):
            register_docs.set_lei(self.conn, self.db, self.lead, TOP)  # gültig, aber nicht im Katalog
        g = register_docs.set_lei(self.conn, self.db, self.lead, CHILD)
        self.assertEqual(g['lei']['lei'], CHILD)
        self.assertIn('Level 2 noch nicht geladen', g['notice'], 'ohne Level 2 kein „keine Mutter“-Befund')
        self.load('rr.csv', RR)
        self.load('repex.csv', REPEX)
        g = register_docs.group_view(self.conn, self.db, self.lead)
        self.assertIn('kein Rückschluss auf vollständiges Eigentum', g['notice'])
        reports = register_docs.parent_reports(self.conn, self.db, self.lead)
        self.assertEqual({r['kind'] for r in reports}, {'direct_parent', 'ultimate_parent'})
        for r in reports:
            self.assertEqual((r['origin'], r['own_lei'], r['exception']), ('gleif_rr', CHILD, ''))
            self.assertEqual(evidence.check_ref(r['evidence'][r['kind']]), [])

    def test_lei_from_review_is_used(self):
        run = self.conn.execute("INSERT INTO discovery_runs(source, params_json) VALUES ('gleif_csv', '{}')").lastrowid
        self.conn.execute("INSERT INTO discovery_candidates(run_id, source, name, status, lead_id, lei) VALUES (?, 'gleif_csv', 'Fiktiv Kind GmbH', 'uebernommen', ?, ?)",
                          (run, self.lead, CHILD.lower()))
        self.assertEqual(register_docs.lead_lei(self.conn, self.lead)['lei'], CHILD)


class ApiTests(Base):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def call(self, method, path, body=None, ctype='application/json'):
        c = HTTPConnection('127.0.0.1', self.port, timeout=40)
        headers = {'Origin': f'http://127.0.0.1:{self.port}', 'Host': f'127.0.0.1:{self.port}'}
        if body is not None:
            headers['Content-Type'] = ctype
            body = body if isinstance(body, bytes) else json.dumps(body).encode()
        c.request(method, path, body=body, headers=headers)
        r = c.getresponse()
        data = json.loads(r.read() or b'{}')
        c.close()
        return r.status, data

    def test_upload_list_group_and_delete(self):
        st, d = self.call('POST', f'/api/leads/{self.lead}/documents?filename=auszug.pdf&doc_type=registerauszug', make_pdf(AUSZUG),
                          'application/pdf')
        self.assertEqual(st, 201, d)
        self.assertTrue(any(v['field'] == 'register_number' for v in d['values']))
        st, lst = self.call('GET', f'/api/leads/{self.lead}/documents')
        self.assertEqual((st, len(lst['documents'])), (200, 1))
        st, bad = self.call('POST', f'/api/leads/{self.lead}/documents?filename=x.exe', b'MZ', 'application/x-msdownload')
        self.assertEqual(st, 400, bad)
        st, g = self.call('GET', f'/api/leads/{self.lead}/group')
        self.assertEqual(st, 200)
        self.assertIn('notice', g)
        st, _ = self.call('DELETE', f"/api/documents/{d['id']}")
        self.assertEqual(st, 200)
        st, lst = self.call('GET', f'/api/leads/{self.lead}/documents')
        self.assertEqual(lst['documents'], [])


class MigrationTests(unittest.TestCase):
    def test_v1_6_database_gets_source_documents(self):
        with tempfile.TemporaryDirectory() as tmp:
            db = str(Path(tmp) / 'alt.sqlite3')
            raw = sqlite3.connect(db)
            raw.executescript((Path(__file__).parent / 'fixtures' / 'migration' / 'v1_6.sql').read_text(encoding='utf-8'))
            raw.commit()
            raw.close()
            backup = prepare_database(db)
            self.assertTrue(backup, 'automatische Sicherung vor der Migration')
            with connect(db) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                cols = {r[1] for r in conn.execute('PRAGMA table_info(source_documents)')}
                self.assertTrue({'lead_id', 'content_hash', 'refs_json', 'doc_type'} <= cols)
                lead = conn.execute("SELECT id FROM leads LIMIT 1").fetchone()
                if lead:
                    register_docs.add_document(conn, lead['id'], make_pdf(['Amtsgericht Musterstadt HRB 4711']), 'a.pdf')
            prepare_database(db)  # zweimal migrieren ändert nichts
            with connect(db) as conn:
                self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)


class GleifSampleToolTests(Base):
    """AP03: tools/make_gleif_sample.py erzeugt Level 1 und Level 2 mit den gelesenen Spalten und gleicht echte Dateien ab."""

    def setUp(self):
        super().setUp()
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))
        import make_gleif_sample as gs
        self.gs = gs

    def test_samples_import_with_level2(self):
        tmp = Path(self.tmp.name)
        self.gs.write(tmp / '20261201-0000-gleif-goldencopy-lei2-golden-copy.csv', 60)
        self.gs.write_level2(tmp / '20261201-0000-gleif-goldencopy-rr-golden-copy.csv', 'rr', 60)
        self.gs.write_level2(tmp / '20261201-0000-gleif-goldencopy-repex-golden-copy.csv', 'repex', 60)
        for name in ('lei2', 'rr', 'repex'):
            res = cat.import_file(self.cat, tmp / f'20261201-0000-gleif-goldencopy-{name}-golden-copy.csv', 'golden', ('DE', 'AT'))
            self.assertEqual(res['status'], 'fertig', res.get('error'))
        rel = cat.group_relations(self.cat, self.gs.lei(20))
        self.assertEqual(sorted((p['kind'], p['parent_lei']) for p in rel['parents']),
                         [('direct_parent', self.gs.lei(10)), ('ultimate_parent', self.gs.lei(0))])
        self.assertEqual(rel['parents'][0]['start_date'][:10], '2020-01-01', 'Relationship.Period.1.startDate gelesen')
        self.assertEqual([e['reason'] for e in cat.group_relations(self.cat, self.gs.lei(5))['exceptions']], ['NATURAL_PERSONS'])

    def test_check_reports_kind_date_and_missing_columns(self):
        tmp = Path(self.tmp.name)
        good = self.gs.write_level2(tmp / '20261130-0800-gleif-goldencopy-rr-golden-copy.csv', 'rr', 30)
        r = self.gs.check(good)
        self.assertEqual((r['art'], r['stand'], r['ok']), ('rr', '2026-11-30', True))
        bad = tmp / 'rr-alt.csv'
        bad.write_text(RR_HEAD.replace('Registration.ValidationSources', 'Registration.Validation'), encoding='utf-8')
        r = self.gs.check(bad)
        self.assertFalse(r['ok'])
        self.assertEqual(r['stand'], 'unbekannt')
        self.assertIn('Registration.ValidationSources', r['fehlt_gelesen'])
        self.assertIn('Relationship.Period.1.startDate oder Relationship.Period1.startDate', r['fehlt_gelesen'])
        packed = tmp / '20261201-0000-gleif-goldencopy-repex-golden-copy.csv.zip'
        with zipfile.ZipFile(packed, 'w') as zf:
            zf.writestr('20261201-0000-gleif-goldencopy-repex-golden-copy.csv', REPEX)
        r = self.gs.check(packed)
        self.assertEqual((r['art'], r['stand'], r['ok']), ('repex', '2026-12-01', True))
        with contextlib.redirect_stdout(io.StringIO()) as shown:
            self.assertEqual(self.gs.main(['--check', str(bad)]), 1)
        self.assertIn('FEHLT gelesen', shown.getvalue())


if __name__ == '__main__':
    unittest.main()
