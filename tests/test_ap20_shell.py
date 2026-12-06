"""AP20 (2.0.0-dev85): Rahmen der Oberfläche (U3) und Zustände, Leistung, Barrierefreiheit, Sicherheit (U9) – ohne Browser geprüft.

- Gespeicherte Ansichten der Firmenliste nehmen die Filterleiste mit; unbekannte Filter oder Werte werden abgelehnt.
- Gespeicherte Ansichten bleiben in ihrer Organisation; die Rolle „lesen“ darf keine speichern.
- Leistung bei 5.000 Firmen: die Wiedervorlage vergleicht nicht mehr jede Firma mit allen Einträgen, die Branchenerkennung
  liefert mit vorbereiteten Mustern dieselben Treffer wie Wort für Wort.
- Jede Ummantelung von api() reicht das Abbruchsignal durch; Randfarbe der Eingabefelder in jedem Theme definiert.
Browserprüfung: tests/e2e/test_ap20_shell_browser.py."""
import re
import sys
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from sales_tool import accounts, auth, focus, industries, tenancy  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402
from sales_tool.today import wiedervorlage  # noqa: E402

from test_sdq014_multi_tenant import PW, Client  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / 'sales_tool' / 'public'


class SavedViewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.conn = connect(Path(self.tmp.name) / 'v.sqlite3')
        init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_facets_are_kept_normalised_and_checked(self):
        views = focus.save_lead_views(self.conn, {'views': [
            {'name': 'Opt-in, überfällig', 'preset': 'alle', 'facets': {'erlaubnis': ['opt_in'], 'faellig': ['ohne', 'ueber', 'ueber'], 'passung': []}},
            {'name': 'Ohne Filter', 'preset': 'heute'}]})
        self.assertEqual(views[0]['facets'], {'erlaubnis': ['opt_in'], 'faellig': ['ueber', 'ohne']})
        self.assertNotIn('facets', views[1], 'leere Filter werden nicht gespeichert')
        self.assertEqual(focus.lead_views(self.conn), views)
        for bad in ({'land': ['DE']}, {'passung': ['Z']}, {'erlaubnis': 'opt_in'}, {'faellig': [1]}, ['passung']):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                focus.save_lead_views(self.conn, {'views': [{'name': 'X', 'preset': 'alle', 'facets': bad}]})
        self.assertEqual(len(focus.lead_views(self.conn)), 2, 'Fehlversuche ändern nichts')

    def test_hostile_name_is_stored_as_text(self):
        name = '<img src=x onerror=alert(1)>'
        views = focus.save_lead_views(self.conn, {'views': [{'name': name, 'preset': 'alle'}]})
        self.assertEqual(views[0]['name'], name, 'gespeichert wird der Text; die Oberfläche maskiert ihn (Browsertest)')

    def test_facet_values_match_the_model(self):
        from sales_tool.model import PERMISSIONS
        self.assertEqual(focus.FACETS['erlaubnis'], PERMISSIONS)
        js = (PUBLIC / 'leadlist.js').read_text(encoding='utf-8')
        for key in ('ueber', 'heute', 'woche', 'ohne'):
            self.assertIn(f"['{key}',", js)
        self.assertIn("GRADE_OF = ['A', 'B', '?', 'C', 'X']", js)


class TenantAndRoleTests(unittest.TestCase):
    def setUp(self):
        auth._FAILS.clear()
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = tenancy.Directory(Path(self.tmp.name) / 'm')
        for slug, name in (('nord', 'Nord'), ('sued', 'Süd')):
            self.dir.create(slug, name)
        accounts.create_account(self.dir, 'erika', PW)
        accounts.set_membership(self.dir, 'erika', 'nord', 'vertrieb')
        accounts.create_account(self.dir, 'max', PW)
        accounts.set_membership(self.dir, 'max', 'sued', 'vertrieb')
        accounts.create_account(self.dir, 'lena', PW)
        accounts.set_membership(self.dir, 'lena', 'nord', 'lesen')
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(self.dir))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f'http://127.0.0.1:{self.server.server_port}'

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        auth._FAILS.clear()
        self.tmp.cleanup()

    def client(self, user):
        c = Client(self.base)
        self.assertEqual(c.login(user)[0], 200)
        return c

    def test_saved_views_stay_in_their_organisation(self):
        erika, max_ = self.client('erika'), self.client('max')
        view = {'name': 'Nord: Opt-in', 'preset': 'alle', 'facets': {'erlaubnis': ['opt_in']}}
        status, data, _ = erika.call('/api/lead-views', 'PUT', {'views': [view]}, headers={'Origin': self.base})
        self.assertEqual(status, 200, data)
        self.assertEqual(erika.call('/api/lead-views')[1]['views'][0]['name'], 'Nord: Opt-in')
        self.assertEqual(max_.call('/api/lead-views')[1]['views'], [], 'Süd sieht die Ansichten aus Nord nicht')

    def test_read_only_role_cannot_save_views(self):
        lena = self.client('lena')
        self.assertEqual(lena.call('/api/lead-views')[0], 200, 'lesen darf Ansichten sehen')
        status, _, _ = lena.call('/api/lead-views', 'PUT', {'views': [{'name': 'X', 'preset': 'alle'}]}, headers={'Origin': self.base})
        self.assertEqual(status, 403)


class PerformanceTests(unittest.TestCase):
    def test_wiedervorlage_dedupes_without_comparing_every_entry(self):
        src = (ROOT / 'sales_tool' / 'today.py').read_text(encoding='utf-8')
        self.assertNotIn("any(i['lead_id'] == r['id']", src, 'quadratischer Vergleich ist zurück')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            conn = connect(Path(tmp) / 't.sqlite3')
            init_db(conn)
            conn.execute("INSERT INTO leads(company, stage, next_step, next_date) VALUES ('Fiktiv GmbH', 'kontakt', 'Angebot nachfassen', '2020-01-02')")
            lead = conn.execute('SELECT id FROM leads').fetchone()[0]
            conn.execute("INSERT INTO tasks(lead_id, title, due_date) VALUES (?, 'Angebot nachfassen', '2020-01-02')", (lead,))
            conn.commit()
            items = wiedervorlage(conn)
            conn.close()
        self.assertEqual([i['kind'] for i in items if i['lead_id'] == lead], ['aufgabe'], 'derselbe Schritt nur einmal')

    def test_industry_guess_matches_word_by_word(self):
        def old(text):
            low = f' {(text or "").casefold()} '
            return next((k for k, v in industries.INDUSTRIES.items() if any(w in low for w in v['words'])), '')
        words = [w for v in industries.INDUSTRIES.values() for w in v['words']]
        samples = words + ['', 'Fiktiv GmbH', 'Bäckerei Beispiel', 'Metallbau und Steuerberatung'] + [f'{a} {b}' for a, b in zip(words, reversed(words))]
        self.assertEqual([industries.guess(t) for t in samples], [old(t) for t in samples])


class FrontendRuleTests(unittest.TestCase):
    def test_every_api_wrapper_passes_the_abort_signal(self):
        for path in PUBLIC.glob('*.js'):
            for m in re.finditer(r'window\.api = (?:async )?function \(([^)]*)\)', path.read_text(encoding='utf-8')):
                with self.subTest(file=path.name):
                    self.assertIn('extra', m.group(1), 'viertes Argument (Abbruchsignal) fehlt')
        app = (PUBLIC / 'app.js').read_text(encoding='utf-8')
        self.assertIn("signal:extra&&extra.signal", app)
        self.assertIn('function cancelLoad()', app)

    def test_control_border_token_in_every_theme(self):
        css = (PUBLIC / 'style.css').read_text(encoding='utf-8')
        blocks = [b for b in re.findall(r'^:root[^{]*\{([^}]*)\}', css, re.M) if '--line-3:' in b]
        self.assertGreaterEqual(len(blocks), 10)
        for b in blocks:
            self.assertRegex(b, r'--control-line:#[0-9a-f]{6};')
        self.assertIn('select,textarea){border-color:var(--control-line)!important}', css)
        self.assertIn(':where([tabindex]:not([tabindex="-1"])):focus-visible{outline:', css)

    def test_shell_is_served_and_shipped(self):
        server = (ROOT / 'sales_tool' / 'server.py').read_text(encoding='utf-8')
        self.assertIn('"/shell.js": ("shell.js", "text/javascript")', server)
        self.assertIn("'sales_tool/public/shell.js'", (ROOT / 'tools' / 'build_release.py').read_text(encoding='utf-8'))
        html = (PUBLIC / 'index.html').read_text(encoding='utf-8')
        self.assertIn('<script src="/shell.js" defer></script>', html)
        self.assertIn('id="leadPager"', html)
        self.assertIn('id="leadFacets"', html)


if __name__ == '__main__':
    unittest.main()
