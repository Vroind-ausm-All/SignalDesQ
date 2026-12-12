"""Website- und Rollenbelege bei Firmen mit mehrteiligen Namen und Impressen."""
import sqlite3
import unittest
from contextlib import closing

from sales_tool import imprint
from sales_tool.candidates import evidence_problems
from sales_tool.company_data import add_suppression
from sales_tool.model import init_db
from sales_tool.research import homepage


class TrefferTests(unittest.TestCase):
    def test_domainportfolio_bleibt_begrenzt(self):
        domains = [d for d, _ in homepage.candidate_domains('Nordlicht Technik Systeme GmbH', 'Bremen')]
        self.assertIn('nordlicht-technik.de', domains)
        self.assertIn('nordlicht.com', domains)
        self.assertIn('nordlicht-technik.com', domains)
        self.assertLessEqual(len(domains), homepage.MAX_DOMAINS)
        self.assertEqual(len(domains), len(set(domains)))

    def test_osm_nur_eindeutige_ungesperrte_domain(self):
        with closing(sqlite3.connect(':memory:')) as conn:
            conn.row_factory = sqlite3.Row
            init_db(conn)
            def place(i, name, url, zip_code='01234'):
                conn.execute('INSERT INTO osm_places(osm_id,name,website,zip,kind_key,kind,import_id) VALUES(?,?,?,?,?,?,1)',
                             (str(i), name, url, zip_code, 'office', 'company'))
            cand = {'name': 'Nordlicht Systeme GmbH', 'zip': '01234', 'city': 'Musterort'}
            place(1, cand['name'], 'https://firma-beispiel.example')
            place(2, cand['name'], 'https://andere-plz.example', '01235')
            place(3, 'Nordlicht Systeme AG', 'https://andere-firma.example')
            place(4, cand['name'], 'https://facebook.com/musterbeispiel')
            targets = homepage.lookup_domains(conn, cand)
            self.assertEqual(targets[0][0], 'nordlichtsysteme.de')
            self.assertEqual(targets[1], ('firma-beispiel.example', 'lokaler OpenStreetMap-Eintrag'))
            hints = {'email_domains': ['betrieb.example']}
            self.assertEqual([d for d, _ in homepage.lookup_domains(conn, cand, hints)[:3]],
                             ['betrieb.example', 'nordlichtsysteme.de', 'firma-beispiel.example'])
            add_suppression(conn, 'domain', 'firma-beispiel.example')
            self.assertNotIn('firma-beispiel.example', dict(homepage.lookup_domains(conn, cand)))
            place(5, cand['name'], 'https://zweiter-standort.example')
            self.assertNotIn('zweiter-standort.example', dict(homepage.lookup_domains(conn, cand)))

    def test_mehrzeilige_rollen_mit_originalbeleg(self):
        text = ('Nordlicht Systeme GmbH\nVorstand:\nLea Winter (Vorsitzende), Paul A. Nord (Finanzen)\n'
                'Vertreten durch den/die Geschäftsführer/-in:\nDr. Iris Sommer\nKontakt:\nBerta Herbst')
        result = imprint.extract(text)
        imprint._person_refs(result, text, 'https://firma.example/impressum')
        people = result['representatives']
        self.assertEqual({p['name'] for p in people}, {'Lea Winter','Paul A. Nord','Iris Sommer'})
        self.assertTrue(all(not evidence_problems(p) for p in people))

    def test_anbieterabschnitt_bei_schreibvariante(self):
        text = ('Nordlicht & Freunde GmbH\nGeschäftsführer: Lea Winter\n'
                'Nordlicht & Freunde AG\nVorstand: Berta Herbst')
        res = imprint.extract(text, expected_company='Nordlicht und Freunde GmbH')
        self.assertFalse(res['needs_entity_choice'])
        self.assertEqual([x['name'] for x in res['representatives']], ['Lea Winter'])
        self.assertTrue(imprint.extract(text, expected_company='Nordlicht Freunde KG')['needs_entity_choice'])
        self.assertNotEqual(imprint._entity_key('Atlas Мир GmbH'), imprint._entity_key('Atlas Юг GmbH'))

    def test_konkrete_rollenangabe_unter_vertretungsueberschrift(self):
        for line, wording in [('Lea Winter (Geschäftsführung)', 'Geschäftsführung'),
                              ('Geschäftsführerin: Lea Winter', 'Geschäftsführerin')]:
            with self.subTest(line=line):
                text = 'Nordlicht Systeme GmbH\nVertreten durch:\n' + line
                result = imprint.extract(text)
                imprint._person_refs(result, text, 'https://firma.example/impressum')
                person, = result['representatives']
                self.assertEqual((person['name'], person['role']), ('Lea Winter', 'Geschäftsführung'))
                self.assertFalse(evidence_problems(person))
                self.assertEqual(person['evidence_refs']['job_title']['value'], wording)

    def test_rollenlisten_enden_am_abschnitt(self):
        text = ('Beispielfirma GmbH\nVorstand:\nLea Winter (Vorsitzende),\nPaul Nord\n'
                'Pressekontakt:\nAnna Herbst\nIris Sommer, Erik West; Geschäftsführer\n'
                'Rita Ost\nRegistergericht: Amtsgericht Musterort')
        result = imprint.extract(text)
        imprint._person_refs(result, text, 'https://firma.example/impressum')
        self.assertEqual({p['name'] for p in result['representatives']},
                         {'Lea Winter', 'Paul Nord', 'Iris Sommer', 'Erik West'})
        self.assertTrue(all(not evidence_problems(p) for p in result['representatives']))
