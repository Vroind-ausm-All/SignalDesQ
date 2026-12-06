"""AP17 (2.0.0-dev86): Contact Explorer, Company Compare (U4) und Ansichtszustand je Konto (U5) – ohne Browser geprüft.

- Contact Explorer trennt Kontakte im CRM und Kandidaten, zeigt keine Kontaktwege, nennt die Kontaktsperre und schreibt nichts.
- Company Compare: zwei bis vier Firmen, Sperre schlägt die Kanal-Ampel, nichts wird geschrieben.
- Ansichtszustand je Konto: Darstellung, Spalten und eigene Ansichten eines Kontos wirken nicht bei einem anderen; die Rolle
  „lesen“ darf ihre eigene Darstellung speichern, aber keine Ansichten; geteilte Ansichten enthalten nur Filter, Spalten und
  Sortierung – keine Daten.
Browserprüfung: tests/e2e/test_ap17_explorer_browser.py. Nur erfundene Firmen und Personen (.example)."""
import json
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sales_tool import accounts, auth, explorer, focus, prefs, tenancy  # noqa: E402
from sales_tool import candidates as cd  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402
from sales_tool.public_contacts import extract_public_contacts  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402

from test_sdq014_multi_tenant import PW, Client  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
URL = 'https://beispiel-technik.example/team'
RAW = 'Geschäftsführerin: Anna Beispiel\nIT-Leitung: Carla Meyer, carla.meyer@beispiel-technik.example'


class Db(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        db = str(Path(self.tmp.name) / 'x.sqlite3')
        prepare_database(db)
        self.conn = connect(db)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def lead(self, company, website='', **kw):
        cols = {'company': company, 'website': website, **kw}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        self.conn.commit()
        return lid

    def candidates(self, lid):
        run = self.conn.execute("INSERT INTO contact_research_runs(lead_id, status) VALUES (?, 'done')", (lid,)).lastrowid
        people = extract_public_contacts({'pages': [{'url': URL, 'raw_text': RAW}]})['people']
        res = cd.store_all(self.conn, run, lid, people)
        self.conn.commit()
        return res

    def changes(self):
        return self.conn.total_changes


class ContactExplorerTests(Db):
    def test_crm_and_candidates_are_separate_and_without_contact_ways(self):
        a = self.lead('Beispiel Technik GmbH', 'https://beispiel-technik.example')
        self.conn.execute("""INSERT INTO decision_contacts(lead_id, full_name, job_title, business_phone, decision_role)
                             VALUES (?, 'Bernd Fiktiv', 'Einkauf', '+49 30 000000-11', 'fachlich')""", (a,))
        self.conn.commit()
        self.assertGreaterEqual(self.candidates(a)['stored'], 1)
        before = self.changes()
        out = explorer.contacts(self.conn)
        self.assertEqual(self.changes(), before, 'Contact Explorer schreibt nichts')
        self.assertEqual([c['full_name'] for c in out['contacts']], ['Bernd Fiktiv'])
        names = {c['full_name'] for c in out['candidates']}
        self.assertIn('Anna Beispiel', names)
        self.assertNotIn('Bernd Fiktiv', names, 'CRM-Kontakt ist kein Kandidat')
        self.assertFalse(names & {c['full_name'] for c in out['contacts']}, 'Kandidaten stehen nie in der CRM-Liste (Regel 5)')
        self.assertTrue(out['contacts'][0]['has_phone'])
        text = json.dumps(out, ensure_ascii=False)
        for way in ('+49 30', 'carla.meyer@', '@beispiel-technik'):
            self.assertNotIn(way, text, 'keine Kontaktwege in der Übersicht')
        for c in out['candidates']:
            self.assertIn(c['status'], ('kandidat', 'widerspruechlich'))
            self.assertTrue(c['expires_at'], 'jeder Kandidat hat eine Frist')

    def test_lock_is_shown_on_every_row(self):
        a = self.lead('Gesperrt Fiktiv AG', 'https://gesperrt.example', permission='nicht_kontaktieren')
        b = self.lead('Offen Fiktiv KG', 'https://offen.example')
        for lid in (a, b):
            self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name) VALUES (?, ?)", (lid, f'Person {lid}'))
        self.conn.commit()
        rows = {c['lead_id']: c for c in explorer.contacts(self.conn)['contacts']}
        self.assertTrue(rows[a]['lock'], 'Widerspruch erscheint als Kontaktsperre')
        self.assertEqual(rows[b]['lock'], '')

    def test_suppression_list_reaches_the_explorer(self):
        a = self.lead('Liste Fiktiv GmbH', 'https://liste.example')
        self.conn.execute("INSERT INTO decision_contacts(lead_id, full_name) VALUES (?, 'Dora Fiktiv')", (a,))
        add_suppression(self.conn, 'domain', 'liste.example', 'Widerspruch per Brief')
        self.conn.commit()
        row = explorer.contacts(self.conn)['contacts'][0]
        self.assertIn('Sperrliste', row['lock'])


class CompareTests(Db):
    def test_two_to_four_companies_side_by_side_without_writes(self):
        a = self.lead('Alpha Fiktiv GmbH', 'https://alpha.example', stage='kontakt')
        b = self.lead('Beta Fiktiv KG', '', permission='nicht_kontaktieren')
        before = self.changes()
        out = explorer.compare(self.conn, [b, a, 999])
        self.assertEqual(self.changes(), before, 'Vergleich schreibt nichts')
        self.assertEqual([c['company'] for c in out['companies']], ['Beta Fiktiv KG', 'Alpha Fiktiv GmbH'], 'Reihenfolge wie gewählt')
        self.assertEqual(out['missing'], [999])
        beta = out['companies'][0]
        self.assertTrue(beta['lock'])
        self.assertEqual({ch['color'] for ch in beta['channels']}, {'rot'}, 'Sperre schlägt jede Ampel')
        for key in ('identity', 'people', 'fresh', 'chances', 'tasks_open'):
            self.assertIn(key, out['companies'][1])
        for bad in ([], [a, a], [1, 2, 3, 4, 5], 'x'):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                explorer.compare(self.conn, bad)


class PrefsUnitTests(Db):
    def test_prefs_only_accept_view_state(self):
        saved = prefs.save(self.conn, 'user:1', {'leads': {'cols': ['offer', 'last', 'offer'], 'sort': 'due', 'dir': 'desc', 'size': 50}})
        self.assertEqual(saved['leads'], {'cols': ['last', 'offer'], 'sort': 'due', 'dir': 'desc', 'size': 50})
        self.assertEqual(prefs.load(self.conn, 'user:2')['leads'], {}, 'anderes Konto: Vorgabe der Installation')
        for bad in ({'leads': {'cols': ['umsatz']}}, {'leads': {'sort': 'email'}}, {'leads': {'size': 7}}, {'leads': {'rows': [1]}},
                    {'firmen': {}}, {}, ['leads']):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                prefs.save(self.conn, 'user:1', bad)

    def test_installation_value_is_the_default_for_accounts(self):
        prefs.save(self.conn, '', {'leads': {'size': 250}})
        self.assertEqual(prefs.load(self.conn, 'user:5')['leads'], {'size': 250})
        prefs.save(self.conn, 'user:5', {'leads': {'size': 50}})
        self.assertEqual(prefs.load(self.conn, '')['leads'], {'size': 250}, 'Konto ändert die Vorgabe nicht')

    def test_shared_view_holds_no_data(self):
        a = self.lead('Geheim Fiktiv GmbH', 'https://geheim.example')
        view = {'name': 'Team: Opt-in', 'preset': 'alle', 'facets': {'erlaubnis': ['opt_in']}, 'cols': ['offer'], 'sort': 'company',
                'leads': [{'id': a, 'company': 'Geheim Fiktiv GmbH'}], 'rows': ['Geheim Fiktiv GmbH'], 'ids': [a], 'email': 'x@geheim.example'}
        stored = focus.save_shared_views(self.conn, {'shared': [view]}, 'user:1')
        self.assertEqual(set(stored[0]), {'name', 'preset', 'stage', 'q', 'facets', 'cols', 'sort'})
        raw = self.conn.execute("SELECT value_json FROM app_settings WHERE key=?", (focus.VIEWS_KEY,)).fetchone()[0]
        self.assertNotIn('Geheim', raw)
        self.assertNotIn('geheim.example', raw)
        with self.assertRaises(ValueError):
            focus.save_shared_views(self.conn, {'shared': [view]}, '')  # ohne Login gibt es keine geteilten Ansichten


class AccountTests(unittest.TestCase):
    """Mehrmandantenserver: zwei Konten in derselben Organisation, eines mit Rolle „lesen“."""

    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = tenancy.Directory(Path(self.tmp.name) / 'm')
        self.dir.create('nord', 'Nord')
        for user, role in (('erika', 'vertrieb'), ('jonas', 'vertrieb'), ('lena', 'lesen')):
            accounts.create_account(self.dir, user, PW)
            accounts.set_membership(self.dir, user, 'nord', role)
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(self.dir))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'
        self.h = {'Origin': self.base}

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        auth._FAILS.clear()
        self.tmp.cleanup()

    def client(self, user):
        c = Client(self.base)
        self.assertEqual(c.login(user)[0], 200)
        return c

    def test_settings_of_one_account_do_not_affect_another(self):
        erika, jonas = self.client('erika'), self.client('jonas')
        st, d, _ = erika.call('/api/ui/appearance', 'PUT', {'theme': 'sand', 'density': 'kompakt'}, headers=self.h)
        self.assertEqual(st, 200, d)
        self.assertTrue(d['personal'])
        self.assertEqual(erika.call('/api/ui/prefs', 'PUT', {'leads': {'cols': ['offer'], 'sort': 'due', 'size': 50}}, headers=self.h)[0], 200)
        self.assertEqual(erika.call('/api/lead-views', 'PUT', {'views': [{'name': 'Meine', 'preset': 'heute'}]}, headers=self.h)[0], 200)
        self.assertEqual(jonas.call('/api/ui/appearance')[1]['appearance']['theme'], 'professionell')
        self.assertEqual(jonas.call('/api/ui/prefs')[1]['prefs']['leads'], {})
        self.assertEqual(jonas.call('/api/lead-views')[1]['views'], [], 'eigene Ansichten sieht nur das eigene Konto')
        self.assertEqual(erika.call('/api/ui/appearance')[1]['appearance'], {'theme': 'sand', 'mode': 'system', 'density': 'kompakt'})
        self.assertEqual(erika.call('/api/ui/prefs')[1]['prefs']['leads'], {'cols': ['offer'], 'sort': 'due', 'size': 50})

    def test_shared_views_reach_the_team_without_data(self):
        erika, jonas = self.client('erika'), self.client('jonas')
        view = {'name': 'Team A/B', 'preset': 'passung_ab', 'cols': ['last'], 'leads': [{'company': 'Fiktiv'}]}
        st, d, _ = erika.call('/api/lead-views', 'PUT', {'shared': [view]}, headers=self.h)
        self.assertEqual(st, 200, d)
        got = jonas.call('/api/lead-views')[1]['shared']
        self.assertEqual(got, [{'name': 'Team A/B', 'preset': 'passung_ab', 'stage': '', 'q': '', 'cols': ['last']}])

    def test_read_only_role_keeps_own_appearance_but_cannot_save_views(self):
        lena = self.client('lena')
        self.assertEqual(lena.call('/api/ui/appearance', 'PUT', {'mode': 'dunkel'}, headers=self.h)[0], 200)
        self.assertEqual(lena.call('/api/ui/prefs', 'PUT', {'contacts': {'sort': 'company'}}, headers=self.h)[0], 200)
        self.assertEqual(lena.call('/api/lead-views', 'PUT', {'views': []}, headers=self.h)[0], 403)
        self.assertEqual(lena.call('/api/lead-views', 'PUT', {'shared': []}, headers=self.h)[0], 403)
        self.assertEqual(self.client('erika').call('/api/ui/appearance')[1]['appearance']['mode'], 'system')

    def test_explorer_endpoints_are_read_only(self):
        lena = self.client('lena')
        self.assertEqual(lena.call('/api/explorer/contacts')[0], 200)
        self.assertEqual(lena.call('/api/explorer/compare?firmen=')[0], 400)


class FrontendRuleTests(unittest.TestCase):
    def test_new_views_are_wired(self):
        server = (ROOT / 'sales_tool' / 'server.py').read_text(encoding='utf-8')
        release = (ROOT / 'tools' / 'build_release.py').read_text(encoding='utf-8')
        html = (ROOT / 'sales_tool' / 'public' / 'index.html').read_text(encoding='utf-8')
        nav = (ROOT / 'sales_tool' / 'public' / 'nav.js').read_text(encoding='utf-8')
        for name in ('kontakte.js', 'vergleich.js'):
            self.assertIn(f'"/{name}": ("{name}", "text/javascript")', server)
            self.assertIn(f"'sales_tool/public/{name}'", release)
            self.assertIn(f'<script src="/{name}" defer></script>', html)
        for mod in ('explorer.py', 'prefs.py'):
            self.assertIn(f"'sales_tool/{mod}'", release)
        for view, slug in (('contacts', 'firmen/kontakte'), ('compare', 'firmen/vergleich')):
            self.assertIn(f"{view}: '{slug}'", nav)
            self.assertIn(f'data-area-view="{view}"', html)

    def test_explorer_never_writes_contacts(self):
        src = (ROOT / 'sales_tool' / 'explorer.py').read_text(encoding='utf-8')
        for word in ('INSERT', 'UPDATE', 'DELETE', 'commit('):
            self.assertNotIn(word, src, 'Explorer und Vergleich sind nur lesend')
        js = (ROOT / 'sales_tool' / 'public' / 'kontakte.js').read_text(encoding='utf-8')
        self.assertNotIn('/review', js, 'Übernahme nur in der Firmenakte')


if __name__ == '__main__':
    unittest.main()
