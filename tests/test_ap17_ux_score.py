"""2.0.0-dev86 (AP17, U10): Bewertung 0–100 je Ansicht mit prüfbarem Nachweis.

`docs/UX_BEWERTUNG.md` bewertet jede Ansicht aus nav.js nach sechs festen Kriterien. Dieser Test rechnet die Tabelle nach:
- jede Ansicht steht genau einmal in der Tabelle, und die Summe ist die Summe der Kriterien;
- A (gemeinsame Prüfungen) verweist auf Browser-Tests, die über alle Ansichten laufen – es gibt sie;
- B und C (eigene Browser-Testdateien) werden aus tests/e2e gezählt und müssen mit der Tabelle übereinstimmen;
- D (Tastatur und Fokus) nennt eine Testmethode, die die Ansicht öffnet, eine Taste drückt und danach den Fokus prüft;
- E (Massendaten) nur mit dem 5.000-Firmen-Test; F (visuelle Regression) gibt es noch nicht und darf nicht vergeben sein.
So kann die Bewertung nicht höher stehen, als die Tests belegen."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
E2E = ROOT / 'tests' / 'e2e'
DOC = ROOT / 'docs' / 'UX_BEWERTUNG.md'
GENERIC = {'test_ap16_ux_browser.py', 'test_ap20_shell_browser.py'}  # laufen über alle Ansichten (Kriterium A)
COMMON = ('test_ap16_ux_browser::test_every_view_width_font_contrast_and_states', 'test_ap16_ux_browser::test_states_loading_error_partial_offline_stale',
          'test_ap20_shell_browser::test_wcag_checks_in_every_view', 'test_ap20_shell_browser::test_ctrl_k_commands_reach_every_view')
MASS = 'test_ap20_shell_browser::test_5000_companies_in_pages_with_filter_sidebar'
WEIGHTS = {'A': 30, 'B': 20, 'C': 10, 'D': 20, 'E': 10, 'F': 10}


def nav_views():
    js = (ROOT / 'sales_tool' / 'public' / 'nav.js').read_text(encoding='utf-8')
    slug = dict(re.findall(r"(\w+): '([a-z/-]+)'", js.split('const SLUG = {', 1)[1].split('};', 1)[0]))
    return slug


def opens(text, view, slug):
    """Ruft der Text die Ansicht auf? (switchView, Adresse oder Name in einer Ansichtsliste)"""
    cap = view[0].upper() + view[1:]
    return re.search(r"switchView\(['\"]%s['\"]|#/%s['\"?/]|view%s\b|'%s'" % (view, re.escape(slug), cap, view), text) is not None


def own_files(view, slug):
    return sorted(p.name for p in E2E.glob('test_*.py') if p.name not in GENERIC and opens(p.read_text(encoding='utf-8'), view, slug))


def method(ref):
    name, meth = ref.split('::')
    text = (E2E / f'{name}.py').read_text(encoding='utf-8')
    parts = [p for p in re.split(r'\n    def ', text)[1:] if p.startswith(meth + '(')]
    return parts[0] if parts else None


def table():
    rows = {}
    for line in DOC.read_text(encoding='utf-8').splitlines():
        m = re.match(r'\| `(\w+)` \| [^|]+ \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| (\d+) \| \*\*(\d+)\*\* \| (\d+) \| (.+?) \|$', line)
        if m:
            v = m.group(1)
            assert v not in rows, f'{v} doppelt'
            rows[v] = {'A': int(m.group(2)), 'B': int(m.group(3)), 'C': int(m.group(4)), 'D': int(m.group(5)), 'E': int(m.group(6)),
                       'F': int(m.group(7)), 'sum': int(m.group(8)), 'files': int(m.group(9)), 'kb': m.group(10).strip()}
    return rows


class UxScoreTests(unittest.TestCase):
    def test_every_view_is_rated_and_sums_add_up(self):
        views, rows = nav_views(), table()
        self.assertEqual(len(views), 31)  # dev102 (U4): + Arbeitsplatz, Signalverlauf, Karte, Listen, Kennzahlen
        self.assertEqual(set(rows), set(views), 'jede Ansicht aus nav.js genau einmal bewertet')
        for v, r in rows.items():
            with self.subTest(view=v):
                self.assertEqual(r['sum'], sum(r[k] for k in WEIGHTS))
                for k, w in WEIGHTS.items():
                    self.assertIn(r[k], (0, w), f'{k} ist ganz oder gar nicht erfüllt')
                self.assertLessEqual(r['sum'], 100)

    def test_common_checks_exist(self):
        for ref in COMMON:
            self.assertIsNotNone(method(ref), ref)
        self.assertTrue(all(r['A'] == 30 for r in table().values()))
        # Strg+K: der Browser-Test prüft Stichproben; vollständig ist die Liste der „Gehe zu“-Befehle (VIEW_NAMES in shell.js)
        shell = (ROOT / 'sales_tool' / 'public' / 'shell.js').read_text(encoding='utf-8')
        names = shell.split('VIEW_NAMES', 1)[1].split('};', 1)[0]
        self.assertEqual(set(re.findall(r"(\w+): '", names)), set(nav_views()), 'jede Ansicht über Strg+K erreichbar')

    def test_own_browser_tests_are_counted_not_claimed(self):
        views, rows = nav_views(), table()
        for v, slug in views.items():
            with self.subTest(view=v):
                n = len(own_files(v, slug))
                self.assertEqual(rows[v]['files'], n, 'Zahl der eigenen Browser-Testdateien')
                self.assertEqual(rows[v]['B'], 20 if n else 0)
                self.assertEqual(rows[v]['C'], 10 if n >= 3 else 0)

    def test_keyboard_evidence_is_a_real_focus_check_in_that_view(self):
        views, rows = nav_views(), table()
        for v, r in rows.items():
            with self.subTest(view=v):
                if r['D'] == 0:
                    self.assertEqual(r['kb'], '–')
                    continue
                ref = r['kb'].strip('`')
                body = method(ref)
                self.assertIsNotNone(body, ref)
                self.assertTrue(re.search(r"switchView\(['\"]%s['\"]|#/%s['\"?]" % (v, re.escape(views[v])), body), f'{ref} öffnet {v}')
                self.assertIn('keyboard.press', body)
                self.assertIn('activeElement', body)

    def test_mass_data_and_visual_regression_not_overclaimed(self):
        rows = table()
        self.assertIsNotNone(method(MASS))
        self.assertEqual([v for v, r in rows.items() if r['E']], ['leads'], 'nur die Firmenliste ist mit 5.000 Firmen gemessen')
        self.assertEqual([v for v, r in rows.items() if r['F']], [], 'visuelle Regression gibt es noch nicht')
        self.assertFalse(list(E2E.glob('*snapshot*')) or list(E2E.glob('**/*.png')), 'sonst Kriterium F neu bewerten')

    def test_weaknesses_listed_in_limitations(self):
        text = (ROOT / 'docs' / 'EINSCHRAENKUNGEN.md').read_text(encoding='utf-8')
        self.assertIn('UX_BEWERTUNG.md', text)
        self.assertIn('visuelle Regression', text)


if __name__ == '__main__':
    unittest.main()
