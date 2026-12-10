"""AP11 (2.0.0-dev90): Bedarfssignale aus eigener Prüfung – D3, U6, R4.4.

Abnahme laut Plan:
- Jedes Signal hat einen Beleg.
- Hohe Signalrelevanz gleicht schlechte Belegqualität nicht aus.
- Ein Signal setzt nie die Kontakterlaubnis.
Alle Firmen, LEIs, Bekanntmachungen und Befunde sind erfunden; keine Netzabfragen.
"""
import datetime as dt
import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import buying_signals as bs  # noqa: E402
from sales_tool import signal_pruefung as sp  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.research import catalog as cat  # noqa: E402
from sales_tool.research import evidence as ev  # noqa: E402
from sales_tool.server import make_handler  # noqa: E402


def lei(prefix):
    """Erfundene, aber prüfziffergültige LEI (ISO 17442)."""
    base = (prefix.upper() + '0' * 18)[:18]
    check = 98 - int(''.join(str(int(c, 36)) for c in base + '00')) % 97
    return f'{base}{check:02d}'


def ago(days):
    return (dt.date.today() - dt.timedelta(days=days)).isoformat()


KIND, MUTTER, ALT = lei('APELFKIND'), lei('APELFMUTTER'), lei('APELFALTMUTTER')
LEVEL1 = ('LEI,Entity.LegalName,Entity.LegalAddress.City,Entity.LegalAddress.PostalCode,Entity.LegalAddress.Country,'
          'Entity.EntityStatus,Entity.EntityCreationDate,Registration.InitialRegistrationDate,Registration.RegistrationStatus,'
          'Registration.LastUpdateDate\n'
          f'{KIND},Fiktiv Elf GmbH,Musterstadt,12345,DE,ACTIVE,{ago(40)},{ago(30)},ISSUED,{ago(5)}T00:00:00Z\n'
          f'{MUTTER},Fiktiv Mutter AG,Beispielhausen,54321,DE,ACTIVE,2001-01-01,2012-01-01,ISSUED,{ago(5)}T00:00:00Z\n'
          f'{ALT},Fiktiv Altmutter SE,Beispielhausen,54321,DE,ACTIVE,1990-01-01,2012-01-01,ISSUED,{ago(5)}T00:00:00Z\n')
RR = ('Relationship.StartNode.NodeID,Relationship.StartNode.NodeIDType,Relationship.EndNode.NodeID,Relationship.EndNode.NodeIDType,'
      'Relationship.RelationshipType,Relationship.RelationshipStatus,Registration.RegistrationStatus,Registration.LastUpdateDate,'
      'Registration.ValidationSources,Relationship.Period.1.startDate\n'
      f'{KIND},LEI,{MUTTER},LEI,IS_DIRECTLY_CONSOLIDATED_BY,ACTIVE,PUBLISHED,{ago(10)}T10:00:00Z,FULLY_CORROBORATED,{ago(20)}\n'
      f'{KIND},LEI,{ALT},LEI,IS_ULTIMATELY_CONSOLIDATED_BY,INACTIVE,PUBLISHED,{ago(15)}T10:00:00Z,FULLY_CORROBORATED,2015-01-01\n')
TED_NOTE = f'Ausschreibung 123456-{dt.date.today().year}: Relaunch der Website und Pflege · Angebotsfrist {ago(-30)}'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'ap11.sqlite3'
        self.conn = connect(self.db)
        init_db(self.conn)
        self.lead = self.conn.execute("""INSERT INTO leads(company, website, permission, stage, signal_type)
                                         VALUES ('Fiktiv Elf GmbH', 'https://elf.example', 'unbekannt', 'neu', 'kein_signal')""").lastrowid
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def add_website(self, lead_id=None, review='ungeprueft'):
        lead_id = lead_id or self.lead
        a = self.conn.execute("INSERT INTO website_audits(lead_id, url, status, finished_at) VALUES (?, 'https://elf.example/', 'done', ?)",
                              (lead_id, ago(3) + ' 10:00:00')).lastrowid
        self.conn.execute("""INSERT INTO website_findings(audit_id, lead_id, rubric, area, label, result, weight, evidence, source_url,
                             method, certainty, offer, question, review_status)
                             VALUES (?, ?, 'B3_cta_above_fold', 'web', 'Sichtbarer Anfrageaufruf', 'auffaellig', 3,
                                     'Kein Anfrageaufruf im sichtbaren Bereich der Startseite', 'https://elf.example/', 'dom', 'beobachtet',
                                     'conversion', 'Wie kommen Anfragen heute herein?', ?)""", (a, lead_id, review))
        self.conn.execute("""INSERT INTO website_findings(audit_id, lead_id, rubric, area, label, result, weight, evidence, method, certainty)
                             VALUES (?, ?, 'A1_ok', 'design', 'Logo sichtbar', 'erfuellt', 1, 'Logo oben links', 'dom', 'beobachtet')""",
                          (a, lead_id))
        self.conn.commit()

    def add_tender(self, lead_id=None, date=None):
        run = self.conn.execute("INSERT INTO discovery_runs(source, params_json) VALUES ('ted', '{}')").lastrowid
        self.conn.execute("""INSERT INTO discovery_candidates(run_id, source, external_id, name, signal_note, signal_date, source_url,
                             status, lead_id) VALUES (?, 'ted', ?, 'Fiktiv Elf GmbH', ?, ?, 'https://ted.europa.eu/de/notice/-/detail/123456', 'uebernommen', ?)""",
                          (run, f'123456-{dt.date.today().year}', TED_NOTE, date or ago(12), lead_id or self.lead))
        self.conn.commit()

    def add_gleif(self):
        for name, text in (('l1.csv', LEVEL1), ('rr.csv', RR)):
            path = Path(self.tmp.name) / name
            path.write_text(text, encoding='utf-8')
            res = cat.import_file(cat.catalog_path(self.db), path, 'golden', ('DE',), filename=name)
            self.assertEqual(res['status'], 'fertig', res.get('error'))
        run = self.conn.execute("INSERT INTO discovery_runs(source, params_json) VALUES ('gleif_csv', '{}')").lastrowid
        self.conn.execute("INSERT INTO discovery_candidates(run_id, source, name, status, lead_id, lei) VALUES (?, 'gleif_csv', 'Fiktiv Elf GmbH', 'uebernommen', ?, ?)",
                          (run, self.lead, KIND))
        self.conn.commit()

    def signals(self, **flt):
        return bs.list_signals(self.conn, {'lead_id': self.lead, **flt})


class SourceTests(Base):
    """Vier eigene Quellen → Signale mit Beleg, Datum und Bezug zum Angebot."""

    def test_website_finding_becomes_signal_with_text_locator(self):
        self.add_website()
        res = sp.pruefen(self.conn, self.db, self.lead)
        self.assertEqual(res['quellen']['website'], 1)  # nur der auffällige Befund
        s = self.signals(kind='website')[0]
        self.assertEqual(s['category'], 'website_web')
        self.assertEqual(s['published_at'], ago(3))
        self.assertEqual(s['offers'], ['conversion'])
        ref = s['sources'][0]['beleg']
        self.assertEqual(ev.check_ref(ref), [])
        self.assertEqual(ref['locator']['kind'], 'text')

    def test_tender_becomes_signal_old_tender_does_not(self):
        self.add_tender()
        self.add_tender(date=ago(500))
        res = sp.pruefen(self.conn, self.db, self.lead)
        self.assertEqual(res['quellen']['tender'], 1)
        s = self.signals(kind='tender')[0]
        self.assertEqual(s['title'], 'Ausschreibung: Relaunch der Website und Pflege')
        self.assertEqual(ev.check_ref(s['sources'][0]['beleg']), [])
        self.assertIn('123456', s['sources'][0]['beleg']['locator']['quote'])
        self.assertEqual({a['key'] for a in s['angebote']}, {'conversion', 'pilot'})

    def test_gleif_new_company_and_group_change(self):
        self.add_gleif()
        res = sp.pruefen(self.conn, self.db, self.lead)
        cats = {s['category']: s for s in self.signals(kind='gleif')}
        self.assertEqual(set(cats), {'neugruendung', 'konzern_neu', 'konzern_ende'}, res)  # neue LEI entfällt neben der Neugründung
        self.assertEqual(cats['neugruendung']['sources'][0]['beleg']['locator']['kind'], 'json')
        self.assertIn('Fiktiv Mutter AG', cats['konzern_neu']['title'])
        self.assertIn('Fiktiv Altmutter SE', cats['konzern_ende']['title'])
        self.assertEqual(cats['konzern_neu']['sources'][0]['beleg']['locator']['kind'], 'csv')
        for s in cats.values():
            self.assertEqual(ev.check_ref(s['sources'][0]['beleg']), [], s['title'])

    def test_without_catalog_no_gleif_signal(self):
        self.assertEqual(sp.pruefen(self.conn, self.db, self.lead)['quellen'], {'website': 0, 'tender': 0, 'gleif': 0})

    def test_second_run_merges(self):
        self.add_website()
        self.add_tender()
        first = sp.pruefen(self.conn, self.db, self.lead)
        second = sp.pruefen(self.conn, self.db, self.lead)
        self.assertEqual(first['neu'], 2)
        self.assertEqual((second['neu'], second['zusammengefuehrt']), (0, 2))
        self.assertEqual(len(self.signals()), 2)


class AcceptanceTests(Base):
    def test_every_signal_has_evidence(self):
        """Abnahme: Jedes Signal hat einen Beleg – auch eins, das an der eigenen Prüfung vorbei gespeichert werden soll."""
        self.add_website()
        self.add_tender()
        self.add_gleif()
        sp.pruefen(self.conn, self.db, self.lead)
        all_ = self.signals()
        self.assertGreaterEqual(len(all_), 5)
        for s in all_:
            self.assertTrue(s['sources'], s['title'])
            self.assertTrue(all(x.get('url') or x.get('ref') for x in s['sources']), s['title'])
            self.assertEqual(ev.check_ref(s['sources'][0]['beleg']), [], s['title'])
            self.assertNotEqual(s['beleg']['stufe'], 'fehlt')
        for bad in (None, {}, {'type': 'Notiz'}, 'https://elf.example'):
            with self.assertRaises(ValueError):
                bs.upsert_signal(self.conn, {'lead_id': self.lead, 'company': 'Fiktiv Elf GmbH', 'kind': 'manual', 'category': 'sonstiges',
                                             'title': 'Ohne Beleg', 'evidence': 'x', 'source': bad})

    def test_high_relevance_does_not_make_up_for_weak_evidence(self):
        """Abnahme: Hohe Relevanz + schwacher Beleg → Stärke „schwach“; erst ein guter Beleg macht das Signal stark."""
        self.add_tender()
        sp.pruefen(self.conn, self.db, self.lead)
        strong = self.signals(kind='tender')[0]
        self.assertEqual(strong['relevanz']['stufe'], 'hoch')
        self.assertEqual(strong['beleg']['stufe'], 'mittel')
        self.assertEqual(strong['staerke'], 'mittel')
        bs.upsert_signal(self.conn, {'lead_id': self.lead, 'company': 'Fiktiv Elf GmbH', 'kind': 'tender', 'category': 'ausschreibung',
                                     'title': 'Ausschreibung: Weitere Website', 'evidence': 'Hörensagen', 'published_at': ago(2),
                                     'offers': ['conversion'], 'source': {'type': 'Notiz', 'url': 'https://ted.europa.eu/'}})
        weak = [s for s in self.signals(kind='tender') if s['title'] == 'Ausschreibung: Weitere Website'][0]
        self.assertEqual(weak['relevanz']['stufe'], 'hoch')
        self.assertEqual(weak['beleg']['stufe'], 'schwach')
        self.assertEqual(weak['staerke'], 'schwach')
        self.conn.execute("UPDATE buying_signals SET status='bestaetigt' WHERE id=?", (strong['id'],))
        self.assertEqual(self.signals(kind='tender', staerke='stark')[0]['id'], strong['id'])

    def test_signal_never_sets_contact_permission(self):
        """Abnahme: Ein Signal setzt nie die Kontakterlaubnis (Projektregel 3) – keine Firmenfelder ändern sich."""
        self.add_website()
        self.add_tender()
        self.add_gleif()
        before = dict(self.conn.execute('SELECT * FROM leads WHERE id=?', (self.lead,)).fetchone())
        self.assertGreater(sp.pruefen(self.conn, self.db, self.lead)['neu'], 0)
        after = dict(self.conn.execute('SELECT * FROM leads WHERE id=?', (self.lead,)).fetchone())
        before.pop('updated_at', None), after.pop('updated_at', None)
        self.assertEqual(before, after)
        self.assertEqual(after['permission'], 'unbekannt')

    def test_locked_company_is_not_checked(self):
        self.add_website()
        self.add_tender()
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (self.lead,))
        res = sp.pruefen(self.conn, self.db, self.lead)
        self.assertTrue(res['gesperrt'])
        self.assertEqual(self.signals(), [])
        self.conn.execute("UPDATE leads SET permission='unbekannt' WHERE id=?", (self.lead,))
        add_suppression(self.conn, 'domain', 'elf.example', 'Widerspruch')
        self.assertTrue(sp.pruefen(self.conn, self.db, self.lead)['gesperrt'])
        self.assertEqual(self.signals(), [])

    def test_rejected_finding_gives_no_signal(self):
        self.add_website(review='verworfen')
        self.assertEqual(sp.pruefen(self.conn, self.db, self.lead)['quellen']['website'], 0)


class FilterAndApiTests(Base):
    def setUp(self):
        super().setUp()
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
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

    def test_check_routes_and_filters(self):
        self.add_website()
        self.add_tender()
        st, d = self.call('POST', f'/api/leads/{self.lead}/signale-pruefen', {})
        self.assertEqual(st, 200, d)
        self.assertEqual(d['neu'], 2)
        other = self.conn.execute("INSERT INTO leads(company, website, permission) VALUES ('Fiktiv Gesperrt KG', 'https://zu.example', 'nicht_kontaktieren')").lastrowid
        self.conn.commit()
        self.add_website(lead_id=other)
        st, d = self.call('POST', '/api/signals/pruefen', {'lead_ids': [self.lead, other]})
        self.assertEqual((st, d['geprueft'], d['gesperrt'], d['neu'], d['zusammengefuehrt']), (200, 1, 1, 0, 2), d)
        st, d = self.call('POST', '/api/signals/pruefen', {'lead_ids': ['x']})
        self.assertEqual(st, 400, d)
        st, rows = self.call('GET', '/api/signals?kind=tender')
        self.assertEqual(st, 200, rows)
        rows = rows if isinstance(rows, list) else rows.get('signals', rows.get('items', []))
        self.assertEqual([r['kind'] for r in rows], ['tender'])
        self.assertIn('staerke', rows[0])
        self.assertEqual({s['kind'] for s in bs.list_signals(self.conn, {'relevanz': 'hoch'})}, {'tender', 'website'})
        self.assertEqual(bs.list_signals(self.conn, {'relevanz': 'gering'}), [])
        self.assertEqual({s['kind'] for s in bs.list_signals(self.conn, {'staerke': 'mittel'})}, {'tender', 'website'})


if __name__ == '__main__':
    unittest.main()
