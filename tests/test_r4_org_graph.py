"""R4 Organisationsgraph: Datenmodell und Migration (R4.1), Invarianten (R4.2), Sperre/Löschung/Export (R4.6),
Buying Center mit vier getrennten Bewertungen (R4.4) und Kontaktstrategie (R4.5). Nur erfundene Daten, kein Netz."""
import json
import shutil
from contextlib import closing
import sqlite3
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from sales_tool import auth, buying_center as bc, candidates as cd, org_graph as og
from sales_tool.company_data import add_privacy_record, add_suppression, suppress_lead
from sales_tool.data_map import check_register
from sales_tool.model import connect, init_db
from sales_tool.public_contacts import extract_public_contacts
from sales_tool.research.evidence import text_ref
from sales_tool.server import SCHEMA_VERSION, make_handler, prepare_database
from sales_tool.workday import ContactLocked

sys.path.insert(0, str(Path(__file__).parent))
from tmpclean import cleanup_tmp  # noqa: E402

URL = 'https://beispiel-technik.example/team'
RAW = ('Geschäftsführerin: Anna Beispiel\nMarketingleitung: Max Muster, max.muster@beispiel-technik.example\n'
       'IT-Leitung: Carla Meyer')
ROOT = Path(__file__).resolve().parent.parent


def people(raw=RAW):
    return extract_public_contacts({'pages': [{'url': URL, 'raw_text': raw}]})['people']


def line_ref(quote, _target=None, url=URL):
    """Beleg einer Berichtslinie: der ganze Satz ist Wert und Fundstelle."""
    return og.manual_ref('reports_to', quote, quote, url)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 't.sqlite3')
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def lead(self, company='Beispiel Technik GmbH', website='https://beispiel-technik.example', **kw):
        cols = {'company': company, 'website': website, **kw}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        run = self.conn.execute("INSERT INTO contact_research_runs(lead_id, status) VALUES (?, 'done')", (lid,)).lastrowid
        return lid, run

    def researched(self, **kw):
        lid, run = self.lead(**kw)
        self.assertEqual(cd.store_all(self.conn, run, lid, people())['stored'], 3)
        return lid

    def claims(self, lid=None, **where):
        sql = 'SELECT * FROM relation_claims' + (' WHERE lead_id=?' if lid else '')
        rows = [dict(r) for r in self.conn.execute(sql, (lid,) if lid else ())]
        return [r for r in rows if all(r[k] == v for k, v in where.items())]

    def cand(self, name):
        return self.conn.execute('SELECT id FROM contact_candidates WHERE full_name=?', (name,)).fetchone()['id']


# ---------------------------------------------------------------- R4.1 Datenmodell und Migration

class ModelTests(Base):
    def test_schema_tables_keys_and_register(self):
        self.assertGreaterEqual(SCHEMA_VERSION, 52)  # 52 = R4.1; spätere Schemas behalten die Tabellen
        self.assertEqual(self.conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
        for t in og.TABLES:
            self.assertTrue(self.conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone(), t)
        fks = {(r['table'], r['from']) for r in self.conn.execute('PRAGMA foreign_key_list(relation_claims)')}
        for pair in (('decision_contacts', 'src_contact_id'), ('contact_candidates', 'src_candidate_id'), ('leads', 'lead_id'),
                     ('org_units', 'dst_unit_id'), ('org_refs', 'dst_org_id'), ('decision_contacts', 'dst_contact_id')):
            self.assertIn(pair, fks)
        idx = {r['name'] for r in self.conn.execute('PRAGMA index_list(relation_claims)')}
        self.assertIn('idx_relation_claims_lead', idx)
        self.assertEqual(check_register(self.conn), [], 'neue Tabellen im Tabellenregister')

    def test_no_second_crm_or_evidence_database(self):
        """Personen bleiben in decision_contacts/contact_candidates; der Graph verweist nur per Fremdschlüssel."""
        cols = {r[1] for r in self.conn.execute('PRAGMA table_info(relation_claims)')}
        self.assertFalse(cols & {'full_name', 'business_email', 'business_phone'}, 'keine Personendaten-Kopie im Graph')
        files = [p.name for p in Path(self.tmp.name).iterdir() if p.suffix in ('.sqlite3', '.db')]
        self.assertEqual(files, ['t.sqlite3'])

    def test_claim_key_is_unique_and_endpoints_are_exactly_one(self):
        lid = self.researched()
        n = len(self.claims(lid))
        og.derive(self.conn, lid)
        self.assertEqual(len(self.claims(lid)), n, 'zweites Ableiten legt keine Dubletten an')
        with self.assertRaises(sqlite3.IntegrityError, msg='genau eine Quelle je Kante'):
            self.conn.execute("""INSERT INTO relation_claims(lead_id, kind, src_lead_id, src_contact_id, dst_lead_id, origin, claim_key)
                                 VALUES (?, 'works_for', ?, NULL, NULL, 'manuell', 'y')""", (lid, lid))
        with self.assertRaises(sqlite3.IntegrityError, msg='Fremdschlüssel geprüft'):
            self.conn.execute("""INSERT INTO relation_claims(lead_id, kind, src_contact_id, dst_lead_id, origin, claim_key)
                                 VALUES (?, 'works_for', 999999, ?, 'manuell', 'z')""", (lid, lid))

    def test_migration_is_atomic(self):
        conn = sqlite3.connect(':memory:')
        conn.row_factory = sqlite3.Row
        conn.executescript('''CREATE TABLE leads(id INTEGER PRIMARY KEY); CREATE TABLE decision_contacts(id INTEGER PRIMARY KEY);
                              CREATE TABLE contact_candidates(id INTEGER PRIMARY KEY);''')
        with self.assertRaises(RuntimeError):
            og.init_org_graph(conn, _fail_after=4)
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master")}
        self.assertFalse(names & set(og.TABLES), 'Abbruch → nichts angelegt')
        og.init_org_graph(conn)
        og.init_org_graph(conn)  # wiederholbar
        self.assertTrue(set(og.TABLES) <= {r[0] for r in conn.execute("SELECT name FROM sqlite_master")})

    def test_migration_from_old_database_and_restore_of_backup_copy(self):
        old = Path(self.tmp.name) / 'alt.sqlite3'
        with closing(sqlite3.connect(old)) as raw:  # Windows: Datei erst nach close() löschbar
            raw.executescript((ROOT / 'tests' / 'fixtures' / 'migration' / 'v1_6.sql').read_text(encoding='utf-8'))
            raw.commit()
        with closing(sqlite3.connect(old)) as raw:
            before = {r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        backup = prepare_database(str(old))
        self.assertTrue(backup and Path(backup).exists(), 'Sicherung vor der Migration')
        with closing(connect(old)) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(og.audit(conn), {'unbelegt_bestaetigt': 0, 'zyklen': [], 'berichtslinie_ohne_wortlaut': 0})
            lid = conn.execute('SELECT id FROM leads LIMIT 1').fetchone()[0]
            self.assertIn('nodes', og.graph(conn, lid))
        # Rücksicherung an einer Kopie: die Sicherung ist der alte Stand ohne Graph-Tabellen und lässt sich erneut migrieren
        copy = Path(self.tmp.name) / 'rueck.sqlite3'
        shutil.copy(backup, copy)
        with closing(sqlite3.connect(copy)) as raw:
            restored = {r[0] for r in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        self.assertFalse(restored & set(og.TABLES))
        self.assertTrue(before <= restored | {'sqlite_sequence'})
        prepare_database(str(copy))
        with closing(connect(copy)) as conn:
            self.assertEqual(conn.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)


# ---------------------------------------------------------------- R4.2 Invarianten

class InvariantTests(Base):
    def test_derive_creates_only_hypotheses_with_evidence_and_never_reports_to(self):
        lid = self.researched()
        rows = self.claims(lid)
        self.assertEqual({r['kind'] for r in rows}, {'works_for', 'member_of'})
        self.assertEqual({r['status'] for r in rows}, {'hypothese'})
        for r in rows:
            self.assertEqual(og.evidence_problems(r['kind'], json.loads(r['evidence_json'])), [], r['kind'])
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM decision_contacts').fetchone()[0], 0, 'kein CRM-Kontakt')
        roles = {r['role_key'] for r in rows if r['kind'] == 'works_for'}
        self.assertEqual(roles, {'geschaeftsfuehrung', 'marketing_leitung', 'it_leitung'})

    def test_confirm_needs_human_and_complete_evidence(self):
        lid = self.researched()
        w = self.claims(lid, kind='works_for')[0]
        self.conn.execute("UPDATE relation_claims SET evidence_json=? WHERE id=?",
                          (json.dumps({'full_name': {'v': 2, 'value': 'x'}}), w['id']))
        with self.assertRaises(og.GraphError):
            og.review(self.conn, w['id'], 'confirm')
        with self.assertRaises(sqlite3.IntegrityError, msg='Trigger: bestätigt ohne Beleg'):
            self.conn.execute("UPDATE relation_claims SET status='bestaetigt', evidence_json='{}' WHERE id=?", (w['id'],))
        other = self.claims(lid, kind='works_for')[1]
        self.assertEqual(og.review(self.conn, other['id'], 'confirm')['status'], 'bestaetigt')
        log = self.conn.execute('SELECT * FROM claim_reviews WHERE claim_id=?', (other['id'],)).fetchall()
        self.assertEqual([(r['old_status'], r['new_status']) for r in log], [('hypothese', 'bestaetigt')])
        self.assertEqual(og.audit(self.conn)['unbelegt_bestaetigt'], 0)

    def test_reports_to_only_with_reporting_line_evidence_never_from_titles(self):
        lid = self.researched()
        anna, max_ = ('cand', self.cand('Anna Beispiel')), ('cand', self.cand('Max Muster'))
        with self.assertRaises(og.GraphError):
            og.add_claim(self.conn, lid, 'reports_to', max_, anna, evidence={})
        title_only = line_ref('Geschäftsführerin: Anna Beispiel', 'Anna Beispiel')
        with self.assertRaises(og.GraphError, msg='Titel beweisen keine Berichtslinie'):
            og.add_claim(self.conn, lid, 'reports_to', max_, anna, evidence={'reports_to': title_only})
        with self.assertRaises(og.GraphError, msg='Wortlaut muss beide Personen nennen'):
            og.add_claim(self.conn, lid, 'reports_to', max_, anna, evidence={'reports_to': line_ref('Er berichtet direkt an Anna Beispiel.')})
        ok = line_ref('Max Muster berichtet direkt an Anna Beispiel.', 'Anna Beispiel')
        cid, _ = og.add_claim(self.conn, lid, 'reports_to', max_, anna, evidence={'reports_to': ok})
        self.assertEqual(og.review(self.conn, cid, 'confirm')['status'], 'bestaetigt')

    def test_hierarchy_cycles_are_rejected_other_kinds_are_not_hierarchies(self):
        lid = self.researched()
        a, m, c = (('cand', self.cand(n)) for n in ('Anna Beispiel', 'Max Muster', 'Carla Meyer'))
        ref = lambda q, v: {'reports_to': line_ref(q, v)}
        og.add_claim(self.conn, lid, 'reports_to', m, a, evidence=ref('Max Muster berichtet an Anna Beispiel', 'Anna Beispiel'))
        og.add_claim(self.conn, lid, 'reports_to', c, m, evidence=ref('Carla Meyer berichtet an Max Muster', 'Max Muster'))
        with self.assertRaises(og.GraphError):
            og.add_claim(self.conn, lid, 'reports_to', a, c, evidence=ref('Anna Beispiel berichtet an Carla Meyer', 'Carla Meyer'))
        with self.assertRaises(og.GraphError):
            og.add_claim(self.conn, lid, 'reports_to', a, a, evidence=ref('Anna Beispiel berichtet an Anna Beispiel', 'Anna Beispiel'))
        # historisch getrennt: eine frühere Berichtslinie in Gegenrichtung ist kein Zyklus
        hist, _ = og.add_claim(self.conn, lid, 'reports_to', a, c, evidence=ref('Bis 2024: Anna Beispiel berichtete an Carla Meyer.', 'Carla Meyer'),
                               period='historisch')
        with self.assertRaises(og.GraphError, msg='zurück nach „aktuell“ prüft den Zyklus'):
            og.set_period(self.conn, hist, 'aktuell')
        self.assertEqual(og.audit(self.conn)['zyklen'], [])

    def test_parent_relations_only_from_report_with_exception_reason(self):
        lid, _ = self.lead()
        own = og.ensure_org(self.conn, 'Beispiel Technik GmbH', lead_id=lid)
        mother = og.ensure_org(self.conn, 'Beispiel Holding AG', lei='5299000EXAMPLE000001')
        rec = '{"Relationship": {"StartNode": "529900BEISPIEL000001", "EndNode": "5299000EXAMPLE000001", "Type": "IS_DIRECTLY_CONSOLIDATED_BY"}}'
        ref = text_ref('parent', '5299000EXAMPLE000001', rec, 'https://gleif.example/rr.xml', 'gleif-rr-v1')
        with self.assertRaises(og.GraphError, msg='nicht von Hand'):
            og.add_claim(self.conn, lid, 'direct_parent', ('org', own), ('org', mother), evidence={'parent': ref}, origin='manuell')
        with self.assertRaises(og.GraphError, msg='nicht ohne Fundstelle'):
            og.add_claim(self.conn, lid, 'direct_parent', ('org', own), ('org', mother), evidence={}, origin='gleif_rr')
        with self.assertRaises(og.GraphError):
            og.add_claim(self.conn, lid, 'direct_parent', ('org', own), ('org', mother), evidence={'parent': ref}, origin='gleif_rr',
                         exception='ERFUNDEN')
        cid, _ = og.add_parent_from_report(self.conn, lid, 'direct_parent', {'name': 'Beispiel Holding AG', 'lei': '5299000EXAMPLE000001'},
                                           {'parent': ref})
        with self.assertRaises(og.GraphError, msg='Konzernzyklus'):
            og.add_claim(self.conn, lid, 'ultimate_parent', ('org', mother), ('org', own), evidence={'parent': ref}, origin='gleif_rr')
        self.assertEqual(self.claims(lid, id=cid)[0]['status'], 'hypothese')

    def test_candidate_accept_moves_edge_to_crm_contact_and_reject_removes_it(self):
        lid = self.researched()
        anna = self.cand('Anna Beispiel')
        w = [r for r in self.claims(lid, kind='works_for') if r['src_candidate_id'] == anna][0]
        og.review(self.conn, w['id'], 'confirm')
        cd.review(self.conn, anna, 'accept')
        moved = self.claims(lid, id=w['id'])[0]
        self.assertIsNone(moved['src_candidate_id'])
        self.assertIsNotNone(moved['src_contact_id'])
        self.assertEqual(moved['status'], 'bestaetigt', 'Prüfung bleibt erhalten')
        carla = self.cand('Carla Meyer')
        cd.review(self.conn, carla, 'reject')
        self.assertFalse([r for r in self.claims(lid) if r['src_candidate_id'] == carla])

    def test_conflicting_employer_stays_hypothesis_with_note(self):
        lid, run = self.lead()
        p = people()[0]
        p = dict(p, employer='Andere Firma AG')
        cd.store_all(self.conn, run, lid, [p])
        w = self.claims(lid, kind='works_for')[0]
        self.assertIn('anderen Arbeitgeber', w['note'])

    def test_historic_candidate_gives_historic_edge(self):
        lid = self.researched()
        anna = self.cand('Anna Beispiel')
        cd.review(self.conn, anna, 'historic')
        rows = [r for r in self.claims(lid, kind='works_for') if r['src_candidate_id'] == anna]
        self.assertEqual({r['period'] for r in rows}, {'historisch'}, 'aktuelle Kante wird historisch, keine zweite')
        self.assertNotIn('Anna Beispiel', [p['name'] for s in bc.buying_center(self.conn, lid)['slots'] for p in s['people']],
                         'historische Rolle zählt nicht im Buying Center')

    def test_manual_edge_needs_quote_containing_value(self):
        lid = self.researched()
        src = f"cand:{self.cand('Max Muster')}"
        with self.assertRaises(og.GraphError):
            og.add_manual(self.conn, lid, {'kind': 'member_of', 'source': src, 'unit': 'Vertrieb', 'source_url': URL, 'quote': 'Team Marketing'})
        r = og.add_manual(self.conn, lid, {'kind': 'member_of', 'source': src, 'unit': 'Vertrieb', 'source_url': URL,
                                           'quote': 'Max Muster verstärkt den Vertrieb.'})
        self.assertEqual(r['claim']['status'], 'hypothese')
        with self.assertRaises(og.GraphError):
            og.add_manual(self.conn, lid, {'kind': 'direct_parent', 'source': src, 'source_url': URL, 'quote': 'x'})
        other, _ = self.lead('Andere GmbH', 'https://andere.example')
        with self.assertRaises(og.GraphError, msg='Person einer anderen Firma'):
            og.add_manual(self.conn, other, {'kind': 'member_of', 'source': src, 'unit': 'Vertrieb', 'source_url': URL,
                                             'quote': 'Max Muster verstärkt den Vertrieb.'})


# ---------------------------------------------------------------- R4.6 Sperre, Löschung, Export

class LockAndDeletionTests(Base):
    def test_suppression_removes_person_edges_and_blocks_new_ones(self):
        lid = self.researched()
        own = og.ensure_org(self.conn, 'Beispiel Technik GmbH', lead_id=lid)
        mother = og.ensure_org(self.conn, 'Beispiel Holding AG', lei='5299000EXAMPLE000001')
        rec = 'IS_DIRECTLY_CONSOLIDATED_BY 5299000EXAMPLE000001'
        og.add_claim(self.conn, lid, 'direct_parent', ('org', own), ('org', mother),
                     evidence={'parent': text_ref('parent', '5299000EXAMPLE000001', rec, 'https://gleif.example/rr', 'gleif-rr-v1')}, origin='gleif_rr')
        add_suppression(self.conn, 'domain', 'beispiel-technik.example', 'Widerspruch')
        left = self.claims(lid)
        self.assertEqual([r['kind'] for r in left], ['direct_parent'], 'nur die Organisationskante bleibt')
        self.assertEqual(og.derive(self.conn, lid)['created'], 0)
        mid = self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name, job_title) VALUES (?, 'Neu Person', 'Inhaber')", (lid,)).lastrowid
        with self.assertRaises(ContactLocked):
            og.add_manual(self.conn, lid, {'kind': 'works_for', 'source': f'contact:{mid}', 'source_url': URL, 'quote': 'Neu Person, Inhaber'})
        g = og.graph(self.conn, lid)
        self.assertTrue(g['lock'])
        self.assertFalse([n for n in g['nodes'] if n['kind'] in ('contact', 'cand')])

    def test_suppress_lead_and_restore_path_reach_edges(self):
        lid = self.researched()
        suppress_lead(self.conn, lid, 'Widerspruch')
        self.assertEqual(self.claims(lid), [])
        lid2 = self.researched(company='Zweite Technik GmbH', website='https://zweite.example')
        self.conn.commit()
        from sales_tool.backup_restore import keep_suppressions
        keep_suppressions(self.db, [('domain', 'zweite.example', 'zweite.example', 'aus späterem Stand')])
        self.conn.close()
        self.conn = connect(self.db)
        self.assertEqual(self.claims(lid2), [], 'Sperre aus der Wiederherstellung erreicht den Graph')

    def test_email_suppression_reaches_crm_contact_edges(self):
        lid = self.researched()
        mx = self.cand('Max Muster')
        cd.review(self.conn, mx, 'accept')
        contact = self.conn.execute("SELECT id FROM decision_contacts WHERE full_name='Max Muster'").fetchone()['id']
        self.assertTrue([r for r in self.claims(lid) if r['src_contact_id'] == contact])
        add_suppression(self.conn, 'email', 'max.muster@beispiel-technik.example', 'Widerspruch')
        self.assertFalse([r for r in self.claims(lid) if r['src_contact_id'] == contact])

    def test_retention_deletion_and_ttl_cascade_to_edges(self):
        lid = self.researched()
        mx = self.cand('Max Muster')
        cd.review(self.conn, mx, 'accept')
        contact = self.conn.execute("SELECT id FROM decision_contacts WHERE full_name='Max Muster'").fetchone()['id']
        rid = add_privacy_record(self.conn, lid, contact, 'Max Muster', URL)
        self.conn.execute("UPDATE privacy_records SET retention_until='2000-01-01' WHERE id=?", (rid,))
        from sales_tool.quality import erase_expired_person
        erase_expired_person(self.conn, rid, {'confirm': True})
        self.assertFalse([r for r in self.claims(lid) if r['src_contact_id'] == contact], 'Löschfrist erreicht Kanten')
        self.conn.execute("UPDATE contact_candidates SET expires_at='2000-01-01 00:00:00'")
        cd.purge_expired(self.conn)
        self.assertFalse([r for r in self.claims(lid) if r['src_candidate_id'] is not None], 'Frist erreicht Kanten')

    def test_background_research_of_locked_lead_creates_no_edges(self):
        lid, run = self.lead()
        add_suppression(self.conn, 'name', 'Beispiel Technik GmbH', 'Widerspruch')
        self.assertEqual(cd.store_all(self.conn, run, lid, people())['stored'], 0)
        self.assertEqual(self.claims(lid), [])

    def test_export_contains_only_confirmed_edges_without_candidates(self):
        lid = self.researched()
        anna = self.cand('Anna Beispiel')
        cd.review(self.conn, anna, 'accept')
        w = [r for r in self.claims(lid, kind='works_for') if r['src_contact_id']][0]
        og.review(self.conn, w['id'], 'confirm')
        mx = [r for r in self.claims(lid, kind='works_for') if r['src_candidate_id']][0]
        og.review(self.conn, mx['id'], 'confirm')  # bestätigt, aber Kandidat → nicht im Export
        ex = og.export(self.conn, lid)
        self.assertEqual([e['id'] for e in ex['edges']], [w['id']])
        self.assertFalse([n for n in ex['nodes'] if n['kind'] == 'cand'])
        self.assertGreaterEqual(ex['excluded']['kandidaten'], 2)

    def test_export_right_only_admin_and_sales(self):
        route = '/api/leads/3/graph/export'
        self.assertTrue(auth.allowed('admin', 'GET', route))
        self.assertTrue(auth.allowed('vertrieb', 'GET', route))
        self.assertFalse(auth.allowed('lesen', 'GET', route))
        self.assertFalse(auth.allowed('buchhaltung', 'GET', route))
        self.assertTrue(auth.allowed('lesen', 'GET', '/api/leads/3/graph'), 'ansehen bleibt erlaubt')


# ---------------------------------------------------------------- R4.4 Buying Center, R4.5 Kontaktstrategie

class BuyingCenterTests(Base):
    def test_four_separate_assessments_no_total_no_permission(self):
        lid = self.researched()
        res = bc.buying_center(self.conn, lid)
        self.assertEqual([a['key'] for a in res['assessments']], ['passung', 'quellen', 'rollen', 'bedarf'])
        self.assertIsNone(res['combined'])
        self.assertIs(res['contact_permission'], False)
        slots = {s['key']: s['state'] for s in res['slots']}
        self.assertEqual(slots, {'entscheidung': 'hypothese', 'fachbereich': 'hypothese', 'technik': 'hypothese', 'budget': 'offen'})

    def test_high_fit_does_not_compensate_poor_evidence(self):
        lid = self.researched(permission='opt_in')
        original = bc.company_fit
        bc.company_fit = lambda conn, lead: {'key': 'passung', 'label': 'Unternehmenspassung', 'score': 95, 'grade': 'A', 'level': 'gut',
                                             'detail': ['passt gut'], 'missing': [], 'basis': ''}
        try:
            res = bc.buying_center(self.conn, lid)
            st = bc.contact_strategy(self.conn, lid)
        finally:
            bc.company_fit = original
        quality = res['assessments'][1]
        self.assertEqual(res['assessments'][0]['grade'], 'A')
        self.assertEqual(quality['level'], 'schwach', 'Fit A hebt die Quellenqualität nicht an')
        step = [s for s in st['statements'] if s['kind'] == 'naechster_schritt'][0]
        self.assertTrue(step['text'].startswith('Belege prüfen'), step['text'])
        self.assertIsNone(res['combined'])

    def test_confirmed_need_is_separate_from_signals_and_fit(self):
        lid = self.researched(permission='opt_in')
        self.assertFalse(bc.buying_center(self.conn, lid)['assessments'][3]['confirmed'])
        self.conn.execute('INSERT INTO discovery(lead_id, problem) VALUES (?, ?)', (lid, 'Anfragen bleiben liegen'))
        self.conn.execute("UPDATE discovery SET confirmed_at='2026-11-20', confirmed_via='gespraech' WHERE lead_id=?", (lid,))
        need = bc.buying_center(self.conn, lid)['assessments'][3]
        self.assertTrue(need['confirmed'])
        self.assertEqual(need['level'], 'bestaetigt')

    def test_every_strategy_statement_has_evidence_or_is_marked(self):
        lid = self.researched(permission='opt_in')
        w = self.claims(lid, kind='works_for')[0]
        og.review(self.conn, w['id'], 'confirm')
        self.conn.execute("""INSERT INTO company_facts(lead_id, field, value, source_type, source_url, excerpt, status)
                             VALUES (?, 'legal_name', 'Beispiel Technik GmbH', 'impressum', ?, 'Beispiel Technik GmbH, Musterweg 1', 'bestaetigt')""",
                          (lid, 'https://beispiel-technik.example/impressum'))
        st = bc.contact_strategy(self.conn, lid)
        kinds = {s['kind'] for s in st['statements']}
        self.assertTrue({'fakt', 'hypothese', 'frage', 'naechster_schritt', 'luecke'} <= kinds, kinds)
        for s in st['statements']:
            if s['label'] == 'Beleg':
                self.assertTrue(s['evidence'] and s['evidence'][0]['source_url'].startswith('https://'), s)
            else:
                self.assertIn(s['label'], ('Hypothese', 'Vorschlag', 'Lücke'), s)
            if s['kind'] == 'fakt':
                self.assertEqual(s['label'], 'Beleg', 'kein Fakt ohne Beleg')
        from sales_tool.research_center import dossier
        d = dossier(self.conn, lid)
        self.assertIn('## Kontaktstrategie (je Aussage Beleg oder Hypothese)', d['markdown'])
        self.assertIn('[Beleg]', d['markdown'])
        self.assertIn('[Hypothese]', d['markdown'])
        self.assertIn('## Vier getrennte Bewertungen', d['markdown'])

    def test_locked_lead_strategy_says_no_contact(self):
        lid = self.researched(permission='opt_in')
        suppress_lead(self.conn, lid)
        step = [s for s in bc.contact_strategy(self.conn, lid)['statements'] if s['kind'] == 'naechster_schritt'][0]
        self.assertTrue(step['text'].startswith('Keine Ansprache'))


# ---------------------------------------------------------------- HTTP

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

    def req(self, path, method='GET', body=None, raw=False):
        data = json.dumps(body).encode() if body is not None else None
        headers = {'Content-Type': 'application/json'} if data is not None else {}
        with urlopen(Request(self.base + path, data=data, method=method, headers=headers), timeout=10) as resp:
            return resp.status, (resp.read() if raw else json.load(resp))

    def test_routes(self):
        lid = self.researched()
        self.conn.commit()
        _, g = self.req(f'/api/leads/{lid}/graph')
        self.assertEqual(len(g['edges']), 6)
        _, d = self.req(f'/api/leads/{lid}/graph/derive', 'POST', {})
        self.assertEqual(d['created'], 0)
        cid = g['edges'][0]['id']
        _, r = self.req(f'/api/graph/claims/{cid}/review', 'POST', {'decision': 'confirm'})
        self.assertEqual(r['status'], 'bestaetigt')
        with self.assertRaises(HTTPError) as err:
            self.req(f'/api/graph/claims/{cid}/review', 'POST', {'decision': 'erfunden'})
        self.assertEqual(err.exception.code, 400)
        _, b = self.req(f'/api/leads/{lid}/graph/buying-center')
        self.assertEqual(len(b['assessments']), 4)
        _, s = self.req(f'/api/leads/{lid}/graph/strategy')
        self.assertTrue(s['statements'])
        _, raw = self.req(f'/api/leads/{lid}/graph/export', raw=True)
        self.assertEqual(json.loads(raw)['format'], 'signaldesk-organisationsgraph/1')
        _, p = self.req(f'/api/graph/claims/{cid}/period', 'POST', {'period': 'historisch'})
        self.assertEqual(p['period'], 'historisch')
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (lid,))
        self.conn.commit()
        src = g['nodes'][1]['id']
        with self.assertRaises(HTTPError) as err:
            self.req(f'/api/leads/{lid}/graph/claims', 'POST', {'kind': 'member_of', 'source': src, 'unit': 'Vertrieb', 'source_url': URL,
                                                                'quote': 'Vertrieb'})
        self.assertIn(err.exception.code, (400, 409))
        _, js = self.req('/vendor/cytoscape.min.js', raw=True)
        self.assertGreater(len(js), 100000)
        _, js = self.req('/orggraph.js', raw=True)
        self.assertIn(b'orgGraph', js)


class GleifLevel2BridgeTests(unittest.TestCase):
    """R3.3 → R4: gemeldete Mütter aus GLEIF Level 2 werden Konzernkanten (Hypothese mit Fundstelle), Meldeausnahmen nicht."""

    def setUp(self):
        import test_r3_register_group as r3
        self.r3 = r3
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'brücke.sqlite3'
        self.conn = connect(self.db)
        init_db(self.conn)
        self.lead = self.conn.execute("INSERT INTO leads(company, website) VALUES ('Fiktiv Kind GmbH', 'https://kind.example')").lastrowid
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def load(self, name, text, kind='golden'):
        from sales_tool.research import catalog as cat
        path = Path(self.tmp.name) / name
        path.write_text(text, encoding='utf-8')
        self.assertEqual(cat.import_file(cat.catalog_path(self.db), path, kind, ('DE',), filename=name)['status'], 'fertig')

    def parents(self):
        return self.conn.execute("SELECT c.*, o.lei FROM relation_claims c JOIN org_refs o ON o.id=c.dst_org_id "
                                 "WHERE c.lead_id=? AND c.kind IN ('direct_parent','ultimate_parent') ORDER BY c.kind", (self.lead,)).fetchall()

    def test_reported_parents_become_hypotheses_and_lapse_to_historic(self):
        from sales_tool import register_docs
        r3 = self.r3
        self.assertEqual(og.sync_parents(self.conn, self.db, self.lead)['created'], 0, 'ohne LEI und Level 2 keine Kante')
        self.load('lei.csv', r3.LEVEL1)
        register_docs.set_lei(self.conn, self.db, self.lead, r3.CHILD)
        self.load('rr.csv', r3.RR)
        self.load('repex.csv', r3.REPEX)
        res = og.sync_parents(self.conn, self.db, self.lead)
        self.assertEqual((res['created'], res['skipped']), (2, []), res)
        rows = self.parents()
        self.assertEqual([(r['kind'], r['lei'], r['status'], r['origin']) for r in rows],
                         [('direct_parent', r3.MOTHER, 'hypothese', 'gleif_rr'), ('ultimate_parent', r3.TOP, 'hypothese', 'gleif_rr')])
        self.assertEqual(og.evidence_problems('direct_parent', json.loads(rows[0]['evidence_json'])), [])
        own = self.conn.execute('SELECT COUNT(*) FROM org_refs WHERE lead_id=?', (self.lead,)).fetchone()[0]
        self.assertEqual(own, 1, 'eigene Firma ein Knoten (mit LEI)')
        og.review(self.conn, rows[0]['id'], 'confirm')
        self.assertEqual(og.sync_parents(self.conn, self.db, self.lead)['updated'], 2, 'erneut übernehmen legt nichts doppelt an')
        lapsed = r3.RR_HEAD + f'{r3.CHILD},LEI,{r3.MOTHER},LEI,IS_DIRECTLY_CONSOLIDATED_BY,INACTIVE,LAPSED,2026-11-01T00:00:00Z,PARTIALLY_CORROBORATED\n'
        self.load('rr2.csv', lapsed)
        res = og.sync_parents(self.conn, self.db, self.lead)
        self.assertEqual(res['historic'], 2, res)
        rows = self.parents()
        self.assertEqual({(r['kind'], r['period'], r['status']) for r in rows},
                         {('direct_parent', 'historisch', 'bestaetigt'), ('ultimate_parent', 'historisch', 'hypothese')})
        self.assertEqual(og.audit(self.conn, self.lead)['zyklen'], [])


if __name__ == '__main__':
    unittest.main()
