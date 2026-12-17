"""U6 (2.0.0-dev103): mehrere Zielprofile – Entscheidung des Eigentümers im Abschluss-Sheet vom 17.12.2026.

Abnahme:
- Bis zu fünf Profile, eines je Angebot; das aktive Profil bewertet alle Firmen, die Akte zeigt die Passung zu jedem Profil.
- Ein Profilwechsel ändert keine Firmendaten. Die Kontaktsperre schlägt die Passung in jedem Profil.
- Datenbanken von vor dev103 (nur ein Profil) laufen unverändert weiter.
Alle Firmen sind fiktiv; es gibt keine Netzabfragen.
"""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from test_v2_qualification import PROFILE, ApiTests  # noqa: E402
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import qualification as q  # noqa: E402
from sales_tool.company_data import suppress_lead  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.quality import get_setting, put_setting  # noqa: E402

PRAXEN = {**PROFILE, 'name': 'Praxen Hamburg', 'industries': [], 'excluded_industries': ['elektro'], 'home': '20095', 'employees_max': 500}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = connect(str(Path(self.tmp.name) / 't.sqlite3'))
        init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def lead(self, company='Elektro Beispiel e.K.', **kw):
        fields = {'company': company, **kw}
        cur = self.conn.execute(f"INSERT INTO leads({','.join(fields)}) VALUES ({','.join('?' * len(fields))})", tuple(fields.values()))
        self.conn.commit()
        return self.conn.execute('SELECT * FROM leads WHERE id=?', (cur.lastrowid,)).fetchone()


class ProfileListTests(Base):
    def test_old_database_with_one_profile_keeps_working(self):
        put_setting(self.conn, q.KEY, PROFILE)  # Stand vor dev103: nur das aktive Profil gespeichert
        self.conn.commit()
        view = q.profiles_view(self.conn)
        self.assertEqual((view['active'], [p['name'] for p in view['profiles']]), ('Handwerk Stuttgart', ['Handwerk Stuttgart']))
        self.assertEqual(q.profile_fits(self.conn, self.lead(employees=8, zip='70173', city='Stuttgart')), [])

    def test_new_name_adds_profile_and_makes_it_active(self):
        q.save(self.conn, dict(PROFILE))
        q.save(self.conn, dict(PRAXEN))
        view = q.profiles_view(self.conn)
        self.assertEqual([p['name'] for p in view['profiles']], ['Handwerk Stuttgart', 'Praxen Hamburg'])
        self.assertEqual(view['active'], 'Praxen Hamburg')
        q.save(self.conn, {**PROFILE, 'radius_km': 50})  # gleicher Name: aktualisiert statt neu
        self.assertEqual(len(q.saved_profiles(self.conn)), 2)
        self.assertEqual(q.load(self.conn)['radius_km'], 50)

    def test_at_most_five_profiles(self):
        for i in range(q.MAX_PROFILES):
            q.save(self.conn, {**PROFILE, 'name': f'Angebot {i + 1}'})
        with self.assertRaisesRegex(ValueError, 'Höchstens 5'):
            q.save(self.conn, {**PROFILE, 'name': 'Angebot 6'})
        q.save(self.conn, {**PROFILE, 'name': 'angebot 2', 'radius_km': 40})  # vorhandener Name (Groß/klein egal) bleibt möglich
        self.assertEqual(len(q.saved_profiles(self.conn)), q.MAX_PROFILES)

    def test_activate_and_delete(self):
        q.save(self.conn, dict(PROFILE))
        q.save(self.conn, dict(PRAXEN))
        with self.assertRaisesRegex(ValueError, 'aktive'):
            q.delete_profile(self.conn, 'Praxen Hamburg')
        q.activate(self.conn, 'Handwerk Stuttgart')
        self.assertEqual(q.load(self.conn)['name'], 'Handwerk Stuttgart')
        q.delete_profile(self.conn, 'Praxen Hamburg')
        self.assertEqual([p['name'] for p in q.saved_profiles(self.conn)], ['Handwerk Stuttgart'])
        with self.assertRaisesRegex(ValueError, 'nicht gefunden'):
            q.activate(self.conn, 'Gibt es nicht')

    def test_broken_stored_entry_is_skipped_not_guessed(self):
        q.save(self.conn, dict(PROFILE))
        stored = get_setting(self.conn, q.PROFILES_KEY, [])
        put_setting(self.conn, q.PROFILES_KEY, stored + [{'name': 'Kaputt', 'radius_km': -1}, 'kein Profil'])
        self.assertEqual([p['name'] for p in q.saved_profiles(self.conn)], ['Handwerk Stuttgart'])


class FitPerProfileTests(Base):
    def setUp(self):
        super().setUp()
        q.save(self.conn, dict(PROFILE))
        q.save(self.conn, dict(PRAXEN))
        q.activate(self.conn, 'Handwerk Stuttgart')

    def test_company_file_shows_fit_for_every_profile(self):
        lead = self.lead(employees=8, zip='70173', city='Stuttgart', legal_form='e.K.')
        fits = {p['name']: p for p in q.assessment(self.conn, lead, all_profiles=True)['profiles']}
        self.assertEqual(fits['Handwerk Stuttgart']['grade'], 'A')
        self.assertTrue(fits['Handwerk Stuttgart']['active'])
        self.assertEqual(fits['Praxen Hamburg']['grade'], 'X')  # Elektro ist dort „nicht bedienen“
        self.assertNotIn('profiles', q.assessment(self.conn, lead))  # Übersicht rechnet nur das aktive Profil

    def test_switching_profile_regrades_without_changing_data(self):
        lead = self.lead(employees=8, zip='70173', city='Stuttgart', legal_form='e.K.')
        before = dict(lead)
        self.assertEqual(q.overview(self.conn)['leads'][0]['grade'], 'A')
        q.activate(self.conn, 'Praxen Hamburg')
        self.assertEqual(q.overview(self.conn)['leads'][0]['grade'], 'X')
        self.assertEqual(dict(self.conn.execute('SELECT * FROM leads WHERE id=?', (lead['id'],)).fetchone()), before)

    def test_lock_beats_fit_in_every_profile(self):
        lead = self.lead(employees=8, zip='70173', city='Stuttgart', website='https://elektro-beispiel.example')
        suppress_lead(self.conn, lead['id'], 'Widerspruch per Brief')
        fits = q.profile_fits(self.conn, lead)
        self.assertEqual(len(fits), 2)
        self.assertEqual({p['grade'] for p in fits}, {'X'})


class ProfileApiTests(ApiTests):
    def test_profiles_over_http(self):
        self.call('POST', '/api/profile/target', PROFILE)
        st, d = self.call('POST', '/api/profile/target', PRAXEN)
        self.assertEqual((st, d['active'], len(d['profiles'])), (200, 'Praxen Hamburg', 2))
        st, d = self.call('POST', '/api/profile/targets/aktivieren', {'name': 'Handwerk Stuttgart'})
        self.assertEqual((st, d['active']), (200, 'Handwerk Stuttgart'))
        self.assertEqual(self.call('POST', '/api/profile/targets/loeschen', {'name': 'Handwerk Stuttgart'})[0], 400)
        _, good = self.call('POST', '/api/leads', {'company': 'Elektro Fiktiv e.K.', 'location': '70173 Stuttgart', 'employees': 6})
        _, f = self.call('GET', f"/api/leads/{good['id']}/file")
        self.assertEqual({p['name']: p['grade'] for p in f['assessment']['profiles']}, {'Handwerk Stuttgart': 'A', 'Praxen Hamburg': 'X'})
        st, d = self.call('POST', '/api/profile/targets/loeschen', {'name': 'Praxen Hamburg'})
        self.assertEqual((st, [p['name'] for p in d['profiles']]), (200, ['Handwerk Stuttgart']))
        self.assertEqual(self.call('GET', '/api/profile/targets')[1]['max'], 5)


del ApiTests  # nur die eigene Klasse ausführen, nicht die geerbten Tests ein zweites Mal

if __name__ == '__main__':
    unittest.main()
