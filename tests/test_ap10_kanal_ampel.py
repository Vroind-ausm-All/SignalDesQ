"""AP10 (2.0.0-dev79): Kanal-Ampel und Datenschutzhinweis nach Art. 14 im ersten Brief.

Jeder Test hier ist ohne die zugehörige Regel rot:
- Ampel aus dem dokumentierten Kontaktstatus: Brief grün, Telefon gelb mit Begründung, E-Mail rot ohne dokumentierte Einwilligung;
  ein gefundener Kontaktweg ändert daran nichts und setzt nie die Kontakterlaubnis.
- Eine Sperre (Firma, Sperrliste, Widerspruch oder Sperrliste der Person) schlägt jede Ampel – auch bei Einwilligung.
- Der erste Brief je Firma bzw. Person trägt den Hinweis mit konkreter Quelle und Abrufdatum, Zweck, Rechtsgrundlage,
  Widerspruchsrecht und Verantwortlichem; Folgebriefe nicht. Briefentwürfe gehen nie ins Postfach.
- Kennzahl „Erstkontakte mit Hinweis“ mit Zähler und Nenner.
Alle Firmen, Personen und Domains sind erfunden; kein Netzwerk.
"""
import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import imap_drafts  # noqa: E402
from sales_tool import kanal_ampel as ka  # noqa: E402
from sales_tool.company_data import add_fact, add_privacy_record, add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402
from sales_tool.workday import ContactLocked, lead_file  # noqa: E402

IMPRINT = 'https://beispiel-metall.example/impressum'


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'ap10.sqlite3'
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def lead(self, company='Beispiel Metall GmbH', **extra):
        data = {'company': company, 'legal_name': company, 'website': 'https://beispiel-metall.example', 'street': 'Werkstraße 7',
                'zip': '70173', 'city': 'Stuttgart', 'business_email': 'info@beispiel-metall.example', 'business_phone': '+49 711 0000001',
                **extra}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(data)}) VALUES ({','.join('?' * len(data))})", tuple(data.values())).lastrowid
        self.conn.commit()
        return lid

    def post(self, lid, letter, hint=True):
        return ka.posted_letter(self.conn, lid, letter['id'], {'confirmed': True, 'included_hint': hint})

    def row(self, lid):
        return self.conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()

    def person(self, lid, name='Erika Beispiel', restrictions=(), **extra):
        data = {'lead_id': lid, 'full_name': name, 'job_title': 'Geschäftsführerin', 'source_url': IMPRINT,
                'contact_restrictions': json.dumps(sorted(restrictions)), **extra}
        cid = self.conn.execute(f"INSERT INTO decision_contacts({','.join(data)}) VALUES ({','.join('?' * len(data))})", tuple(data.values())).lastrowid
        self.conn.commit()
        return cid

    def settings(self):
        self.conn.execute("""UPDATE company_settings SET company_name='Agentur Erfunden', owner_name='Max Muster', street='Musterweg 1',
                             zip='10115', city='Berlin', email='kontakt@agentur-erfunden.example' WHERE id=1""")
        self.conn.commit()

    def evidence(self, lid):
        add_fact(self.conn, lid, 'legal_name', 'Beispiel Metall GmbH', 'impressum_html', IMPRINT, 'Beispiel Metall GmbH, Werkstraße 7',
                 'regel:impressum-v1', 'hoch', 'bestaetigt')
        self.conn.execute("UPDATE company_facts SET found_at='2026-11-03 09:15:00' WHERE lead_id=?", (lid,))
        self.conn.commit()

    def lights(self, lid, contact_id=None):
        c = self.conn.execute('SELECT * FROM decision_contacts WHERE id=?', (contact_id,)).fetchone() if contact_id else None
        return {x['key']: x for x in ka.channels(self.conn, self.row(lid), c)}


class AmpelTests(Base):
    def test_default_brief_green_phone_yellow_email_red(self):
        lid = self.lead()
        a = self.lights(lid)
        self.assertEqual((a['brief']['color'], a['telefon']['color'], a['email']['color']), ('gruen', 'gelb', 'rot'))
        self.assertIn('mutmaßlicher Einwilligung', a['telefon']['reason'])
        self.assertIn('Grund', a['telefon']['reason'])
        self.assertIn('keine Einwilligung', a['email']['reason'])
        self.assertFalse(any(x['blocked'] for x in a.values()))

    def test_consent_counts_only_with_evidence(self):
        lid = self.lead(permission='opt_in')
        self.assertEqual(self.lights(lid)['email']['color'], 'rot', 'Opt-in ohne Nachweis ist keine Einwilligung')
        self.conn.execute("UPDATE leads SET permission_evidence='Formular am 03.11.2026, Umfang: Projektinfos' WHERE id=?", (lid,))
        a = self.lights(lid)
        self.assertEqual((a['telefon']['color'], a['email']['color']), ('gruen', 'gruen'))
        self.conn.execute("UPDATE leads SET permission='bestandskunde_pruefen' WHERE id=?", (lid,))
        a = self.lights(lid)
        self.assertEqual((a['telefon']['color'], a['email']['color']), ('gelb', 'gelb'))
        self.conn.execute("UPDATE leads SET permission='telefon_einzelfall' WHERE id=?", (lid,))
        a = self.lights(lid)
        self.assertEqual((a['telefon']['color'], a['email']['color']), ('gelb', 'rot'))
        self.assertIn('Formular am 03.11.2026', a['telefon']['reason'])

    def test_phone_advice_follows_legal_form_and_never_blocks(self):
        """E8 (27.12.2026): Telefon ist eine Empfehlung nach geltendem Recht. Ohne ausdrückliche Einwilligung rät die Ampel bei
        Selbstständigen und ungeklärter Rechtsform ab; die Freigabe mit dokumentiertem Grund bleibt möglich und nennt die Empfehlung."""
        from sales_tool.sales_integration import review_permission
        from sales_tool.sales_workspace import call_permission
        lid = self.lead(permission='telefon_einzelfall', permission_evidence='Rückrufbitte vom 03.11.2026')
        for name, form, farbe in (('Beispiel Metall GmbH', '', 'gelb'), ('Beispiel GmbH & Co. KG', '', 'gelb'), ('Beispiel', 'UG (haftungsbeschränkt)', 'gelb'),
                                  ('Tischlerei Beispiel e.K.', '', 'rot'), ('Beispiel OHG', '', 'rot'), ('Malerbetrieb Beispiel', '', 'rot')):
            with self.subTest(name):
                self.conn.execute("UPDATE leads SET company=?, legal_name='', legal_form=? WHERE id=?", (name, form, lid))
                tel = self.lights(lid)['telefon']
                self.assertEqual(tel['color'], farbe)
                self.assertFalse(tel['blocked'], 'eine Empfehlung ist keine Sperre')
                self.assertEqual(tel['state'] == 'nicht empfohlen', farbe == 'rot')
                self.assertEqual('C-528/25' in tel['reason'], farbe == 'rot')
                self.assertEqual('Empfehlung' in call_permission(self.row(lid))['reason'], farbe == 'rot')
                tid = self.conn.execute("INSERT INTO tasks(lead_id,title,due_date,permission_status,channel) VALUES (?,'Rückruf','2026-12-28','zu_pruefen','telefon')", (lid,)).lastrowid
                r = review_permission(self.conn, tid, {'decision': 'freigeben', 'channel': 'telefon', 'basis': 'Rückrufbitte per Formular vom 03.11.2026'})
                self.assertEqual(r['permission_status'], 'freigegeben')
                self.assertEqual(bool(r['advice']), farbe == 'rot')
                self.assertEqual('Empfehlung' in r['notice'], farbe == 'rot')
        self.conn.execute("UPDATE leads SET permission='opt_in' WHERE id=?", (lid,))
        self.assertEqual(self.lights(lid)['telefon']['color'], 'gruen', 'ausdrückliche Einwilligung gilt für jede Rechtsform')
        self.conn.execute("UPDATE leads SET permission='unbekannt', permission_evidence='' WHERE id=?", (lid,))
        tid = self.conn.execute("INSERT INTO tasks(lead_id,title,due_date,permission_status,channel) VALUES (?,'Anruf','2026-12-28','zu_pruefen','telefon')", (lid,)).lastrowid
        with self.assertRaises(ValueError, msg='ohne dokumentierten Grund weiterhin keine Freigabe'):
            review_permission(self.conn, tid, {'decision': 'freigeben', 'channel': 'telefon', 'basis': 'Rückrufbitte per Formular vom 03.11.2026'})
        self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (lid,))
        self.assertTrue(self.lights(lid)['telefon']['blocked'], 'Sperre schlägt die Empfehlung')

    def test_found_channels_and_letter_never_grant_permission(self):
        lid = self.lead()
        cid = self.person(lid, business_email='erika@beispiel-metall.example', business_phone='+49 711 0000002')
        self.assertEqual(self.lights(lid, cid)['email']['color'], 'rot')
        ka.create_letter(self.conn, lid, {'contact_id': cid})
        lead_file(self.conn, lid)
        row = self.row(lid)
        self.assertEqual((row['permission'], row['stage']), ('unbekannt', 'recherche'), 'Ampel und Brief ändern keinen Kontaktstatus')

    def test_person_restrictions(self):
        lid = self.lead(permission='opt_in', permission_evidence='Einwilligung per Formular am 03.11.2026')
        a = self.lights(lid, self.person(lid, 'A Beispiel', {'kein_telefon'}))
        self.assertEqual((a['brief']['color'], a['telefon']['color'], a['email']['color']), ('gruen', 'rot', 'gruen'))
        a = self.lights(lid, self.person(lid, 'B Beispiel', {'keine_email'}))
        self.assertEqual((a['telefon']['color'], a['email']['color']), ('gruen', 'rot'))
        post = self.person(lid, 'C Beispiel', {'nur_post'})
        a = self.lights(lid, post)
        self.assertEqual((a['brief']['color'], a['telefon']['color'], a['email']['color']), ('gruen', 'rot', 'rot'))
        self.assertTrue(ka.create_letter(self.conn, lid, {'contact_id': post})['id'], '„nur Post“ erlaubt den Brief')
        a = self.lights(lid, self.person(lid, 'D Beispiel', do_not_call=1))
        self.assertEqual(a['telefon']['color'], 'rot')

    def test_lock_beats_every_light(self):
        """Jede Sperrart macht jeden Kanal rot und gesperrt – trotz dokumentierter Einwilligung."""
        consent = {'permission': 'opt_in', 'permission_evidence': 'Einwilligung per Formular am 03.11.2026'}
        company_locks = {
            'phase gesperrt': lambda lid: self.conn.execute("UPDATE leads SET stage='gesperrt' WHERE id=?", (lid,)),
            'widerspruch': lambda lid: self.conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE id=?", (lid,)),
            'domain': lambda lid: add_suppression(self.conn, 'domain', f'https://firma{lid}.example', 'Widerspruch'),
            'name': lambda lid: add_suppression(self.conn, 'name', f'Firma {lid} GmbH', 'Widerspruch'),
            'register': lambda lid: add_suppression(self.conn, 'register', ('Amtsgericht Stuttgart', f'HRB {700100 + lid}'), 'Widerspruch'),
            'email': lambda lid: add_suppression(self.conn, 'email', f'info@firma{lid}.example', 'Widerspruch'),
        }
        for kind, lock in company_locks.items():
            with self.subTest(kind):
                lid = self.lead(f'Firma {{}} GmbH', **consent)
                self.conn.execute("""UPDATE leads SET company=?, legal_name=?, website=?, business_email=?, register_court='Amtsgericht Stuttgart',
                                     register_number=? WHERE id=?""",
                                  (f'Firma {lid} GmbH', f'Firma {lid} GmbH', f'https://firma{lid}.example', f'info@firma{lid}.example',
                                   f'HRB {700100 + lid}', lid))
                cid = self.person(lid, f'Person {lid}')
                self.assertFalse(any(c['blocked'] for c in self.lights(lid).values()))
                lock(lid)
                self.conn.commit()
                amp = ka.ampel(self.conn, self.row(lid))
                for c in amp['company'] + [x for p in amp['persons'] for x in p['channels']]:
                    self.assertTrue(c['blocked'] and c['color'] == 'rot', (kind, c))
                    self.assertIn('Kontaktsperre', c['reason'])
                for contact in (None, cid):
                    with self.assertRaises(ContactLocked):
                        ka.create_letter(self.conn, lid, {'contact_id': contact})
        person_locks = {
            'widerspruch der person': lambda lid, cid: self.conn.execute(
                "UPDATE decision_contacts SET contact_restrictions='[\"widerspruch\"]' WHERE id=?", (cid,)),
            'e-mail der person gesperrt': lambda lid, cid: add_suppression(self.conn, 'email', f'p{cid}@firma.example', 'Widerspruch'),
            'name der person gesperrt': lambda lid, cid: add_suppression(self.conn, 'name', f'Person Gesperrt {cid}', 'Widerspruch'),
        }
        for kind, lock in person_locks.items():
            with self.subTest(kind):
                lid = self.lead(f'Personenfirma {kind}', **consent)
                cid = self.person(lid, 'tmp', business_email='tmp@firma.example')
                self.conn.execute('UPDATE decision_contacts SET full_name=?, business_email=? WHERE id=?', (f'Person Gesperrt {cid}', f'p{cid}@firma.example', cid))
                lock(lid, cid)
                self.conn.commit()
                for c in self.lights(lid, cid).values():
                    self.assertTrue(c['blocked'] and c['color'] == 'rot', (kind, c))
                with self.assertRaises(ContactLocked):
                    ka.create_letter(self.conn, lid, {'contact_id': cid})
                self.assertFalse(any(c['blocked'] for c in self.lights(lid).values()), 'die Firma selbst bleibt ansprechbar')


class LetterTests(Base):
    def test_monatsfrist_am_monatsende(self):
        from sales_tool.company_data import ART14_DUE
        for start, expected in (('2024-01-31', '2024-02-29'), ('2025-01-31', '2025-02-28'),
                                ('2025-12-15', '2026-01-15')):
            with self.subTest(start=start):
                actual = self.conn.execute(f'SELECT {ART14_DUE} FROM (SELECT ? AS collected_at)', (start,)).fetchone()[0]
                self.assertEqual(actual, expected)

    def test_first_letter_has_hint_with_source_followups_do_not(self):
        self.settings()
        lid = self.lead()
        self.evidence(lid)
        r = ka.create_letter(self.conn, lid, {'subject': 'Ihre Anfragen über die Website'})
        self.assertTrue(r['art14'] and r['art14_complete'] and r['first_letter'], r)
        body = r['body']
        for part in ('Hinweis nach Art. 14 DSGVO', IMPRINT, 'abgerufen am 03.11.2026', 'Zweck:', 'Art. 6 Abs. 1 lit. f DSGVO',
                     'widersprechen (Art. 21 DSGVO)', 'Verantwortlich: Agentur Erfunden, Musterweg 1, 10115 Berlin', 'Werkstraße 7', 'Max Muster'):
            self.assertIn(part, body)
        self.assertNotIn('[FEHLT', body)
        self.assertIn('R7.3', r['provisional'])  # dev103: Wortlaut freigegeben (E8), schriftliche Rechtsfreigabe offen
        unsent = ka.create_letter(self.conn, lid, {})
        self.assertTrue(unsent['art14'])
        self.assertIsNone(ka.first_contact_rate(self.conn)['pct'])
        posted = self.post(lid, r)
        self.assertEqual(self.post(lid, r, False)['post_recorded_at'], posted['post_recorded_at'])
        again = ka.create_letter(self.conn, lid, {})
        self.assertFalse(again['art14'])
        self.assertNotIn(ka.ART14_MARKER, again['body'], 'kein doppelter Hinweis im Folgebrief')
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM mail_drafts WHERE draft_type='brief'").fetchone()[0], 3)
        tl = lead_file(self.conn, lid)['timeline']
        self.assertTrue(any(e['title'].startswith('Briefentwurf:') for e in tl))

    def test_person_gets_own_hint_with_person_source(self):
        self.settings()
        lid = self.lead()
        self.evidence(lid)
        ka.create_letter(self.conn, lid, {})
        cid = self.person(lid)
        add_privacy_record(self.conn, lid, cid, 'Erika Beispiel', 'https://beispiel-metall.example/team')
        self.conn.execute("UPDATE privacy_records SET collected_at='2026-11-05 10:00:00' WHERE contact_id=?", (cid,))
        r = ka.create_letter(self.conn, lid, {'contact_id': cid})
        self.assertTrue(r['art14'], 'eigene Information für die Person')
        self.assertIn('Ihren Namen und Ihre berufliche Funktion', r['body'])
        self.assertIn('beispiel-metall.example/team, abgerufen am 05.11.2026', r['body'])
        self.assertIn('z. Hd. Erika Beispiel', r['body'])
        self.post(lid, r)
        self.assertFalse(ka.create_letter(self.conn, lid, {'contact_id': cid})['art14'])
        self.assertTrue(self.conn.execute('SELECT art14_informed_at FROM privacy_records WHERE contact_id=?', (cid,)).fetchone()[0])
        self.assertTrue(ka.create_letter(self.conn, lid, {})['art14'])

    def test_missing_source_or_controller_is_marked_and_hint_repeats(self):
        lid = self.lead()
        r = ka.create_letter(self.conn, lid, {})
        self.assertFalse(r['art14_complete'])
        self.assertIn('[FEHLT: Quelle der Daten]', r['body'])
        self.assertIn('[FEHLT: Verantwortlicher]', r['body'])
        self.assertIn('Quelle der Daten', r['missing'])
        self.settings()
        self.evidence(lid)
        r = ka.create_letter(self.conn, lid, {})
        self.assertTrue(r['art14'] and r['art14_complete'], 'solange kein vollständiger Hinweis vorliegt, kommt er erneut')

    def test_letter_never_goes_to_the_mailbox(self):
        lid = self.lead()
        did = ka.create_letter(self.conn, lid, {})['id']
        with mock.patch.object(imap_drafts, '_connect', side_effect=AssertionError('kein Postfach')):
            with self.assertRaises(ValueError):
                imap_drafts.put_draft(self.conn, self.db, did)

    def test_confirmation_observes_recipient_and_current_lock(self):
        lid, other = self.lead(), self.lead('Andere Firma')
        cid = self.person(lid)
        r = ka.create_letter(self.conn, lid, {'contact_id': cid})
        with self.assertRaises(ValueError):
            self.post(other, r)
        self.conn.execute("UPDATE decision_contacts SET contact_restrictions=? WHERE id=?", ('["widerspruch"]', cid))
        with self.assertRaises(ValueError):
            self.post(lid, r)
        self.assertEqual(ka.first_contact_rate(self.conn)['first_contacts'], 0)

    def test_foreign_person_rejected(self):
        lid, other = self.lead(), self.lead('Andere Firma GmbH')
        with self.assertRaises(ValueError):
            ka.create_letter(self.conn, lid, {'contact_id': self.person(other)})


class MetricTests(Base):
    def test_share_of_first_contacts_with_hint(self):
        self.assertIsNone(ka.first_contact_rate(self.conn)['pct'])
        self.settings()
        a = self.lead()
        self.evidence(a)
        self.post(a, ka.create_letter(self.conn, a, {}))
        self.post(a, ka.create_letter(self.conn, a, {}), False)
        b = self.lead('Zweite Firma GmbH')
        self.conn.execute("INSERT INTO mail_drafts(lead_id, draft_type, subject, body) VALUES (?, 'rueckfrage', 'Rückfrage', 'Guten Tag')", (b,))
        self.assertEqual(ka.first_contact_rate(self.conn)['first_contacts'], 1)
        self.post(b, ka.create_letter(self.conn, b, {}), False)
        c = self.lead('Dritte Firma GmbH', website='', business_email='')
        self.post(c, ka.create_letter(self.conn, c, {}))  # ohne Quelle: Hinweis unvollständig
        self.conn.commit()
        m = ka.first_contact_rate(self.conn)
        self.assertEqual((m['first_contacts'], m['with_hint'], m['hint_incomplete'], m['without_hint'], m['pct']), (3, 1, 1, 1, 33))

    def test_http_routes(self):
        self.settings()
        lid = self.lead()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            def call(method, path, body=None):
                c = HTTPConnection('127.0.0.1', server.server_address[1], timeout=20)
                c.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                          headers={'Content-Type': 'application/json'} if body is not None else {})
                r = c.getresponse()
                out = (r.status, json.loads(r.read() or b'{}'))
                c.close()
                return out
            st, r = call('POST', f'/api/leads/{lid}/briefentwurf', {'subject': 'Erstkontakt'})
            self.assertEqual(st, 201, r)
            self.assertTrue(r['art14'])
            self.assertEqual(call('GET', '/api/datenschutz/erstkontakte')[1]['first_contacts'], 0)
            path = f"/api/leads/{lid}/briefentwurf/{r['id']}"
            self.assertEqual(call('GET', path)[1]['subject'], 'Erstkontakt')
            self.assertEqual(call('POST', path + '/postaufgabe', {'confirmed': False, 'included_hint': True})[0], 400)
            self.assertEqual(call('POST', path + '/postaufgabe', {'confirmed': True, 'included_hint': True})[0], 200)
            st, m = call('GET', '/api/datenschutz/erstkontakte')
            self.assertEqual((st, m['first_contacts']), (200, 1))
            st, f = call('GET', f'/api/leads/{lid}/file')
            self.assertEqual([c['key'] for c in f['channels']['company']], ['brief', 'telefon', 'email'])
            self.assertEqual(call('POST', f'/api/leads/{lid}/briefentwurf', {'unbekannt': 1})[0], 400)
        finally:
            server.shutdown()
            server.server_close()


if __name__ == '__main__':
    unittest.main()
