"""2.0.0-dev105 (AP23–AP26): Regeln der Nutzbarkeit, die ohne Browser prüfbar sind.

- Der Zähler „bis heute fällig“ zählt alles, nicht nur die ersten 100 Schritte der begrenzten Liste.
- Keine Klammer-Mehrzahl („Angebot(e)“, „Firma/Firmen“) und keine englischen Überschriften in der Oberfläche.
- Reiter-Knöpfe haben Gestaltungsregeln (sie fehlten seit dev53, ohne dass ein Test es merkte)."""
import ast
import re
import tempfile
import unittest
from pathlib import Path

from sales_tool import sales_workspace
from sales_tool.model import connect, init_db
from sales_tool.texte import mehrzahl

PUBLIC = Path(__file__).resolve().parents[1] / 'sales_tool' / 'public'
# „Wort(en)“ im Text; Funktionsaufrufe wie esc(n) haben keinen großen Anfangsbuchstaben oder stehen hinter einem Punkt/„catch“
PLURAL = re.compile(r"(?<![.\w])(?:[A-ZÄÖÜ][a-zäöüß]+(?:-[A-ZÄÖÜ][a-zäöüß]+)*\((?:e|en|n|er|se)\)|[a-zäöüß]+\(s\) [A-ZÄÖÜ]|Firma/Firmen)")
SERVER_PLURAL = re.compile(r"[A-ZÄÖÜ][A-Za-zÄÖÜäöüß-]+\((?:e|en|n|er|se|s|r)\)|Firma/Firmen")
ENGLISH = ('SALES ACTION CENTER', 'FOCUS ON', 'NEXT STEP', 'BUYING SIGNALS', 'Call-Arbeitsplatz', 'Discovery &')


class DueCountTests(unittest.TestCase):
    def test_due_count_is_not_capped_and_skips_locked(self):
        with tempfile.TemporaryDirectory() as tmp, connect(Path(tmp) / 'a.sqlite3') as conn:
            init_db(conn)
            for i in range(130):
                conn.execute("INSERT INTO leads(company,stage,next_step,next_date) VALUES (?,'kontakt','Rückruf','2026-01-02')", (f'Fiktiv {i} GmbH',))
            conn.execute("INSERT INTO leads(company,stage,next_step,next_date) VALUES ('Später Fiktiv GmbH','kontakt','Rückruf','2099-01-02')")
            locked = conn.execute("INSERT INTO leads(company,stage,next_step,next_date) VALUES ('Gesperrt Fiktiv GmbH','gesperrt','Rückruf','2026-01-02')").lastrowid
            conn.execute("INSERT INTO tasks(lead_id,title,due_date) VALUES (?,'Aufgabe der gesperrten Firma','2026-01-02')", (locked,))
            for i in range(90):
                conn.execute("INSERT INTO tasks(title,due_date) VALUES (?,'2026-01-02')", (f'Aufgabe {i}',))
            self.assertEqual(sales_workspace.daily_view(conn)['due_count'], 130 + 90)


class WordingTests(unittest.TestCase):
    def test_pattern_finds_the_old_wording_only(self):
        for old in ('3 Angebot(e) offen', '2 Firma/Firmen', '1 neue(s) Signal(e)', '1 Firmen-Bericht(e)', '4 Person(en)', '2 Ereignis(se)'):
            self.assertTrue(PLURAL.search(old), old)
        for code in ('esc(n)', 'Number(n)', 'String(n)', 'x.toFixed(e)', 'catch(e)', 'Math.sqrt(n)'):
            hits = [h for h in PLURAL.findall(code) if h.split('(')[0] not in ('Number', 'String')]
            self.assertEqual(hits, [], code)

    def test_no_bracket_plural_in_the_interface(self):
        bad = []
        for f in [*PUBLIC.glob('*.js'), PUBLIC / 'index.html']:
            for no, line in enumerate(f.read_text(encoding='utf-8').splitlines(), 1):
                bad += [f'{f.name}:{no} {h}' for h in PLURAL.findall(line) if h.split('(')[0] not in ('Number', 'String', 'Boolean', 'Date')]
        self.assertEqual(bad, [], 'uiCount(anzahl, Einzahl, Mehrzahl) verwenden')

    def test_no_bracket_plural_in_server_texts(self):
        """AP26: nur Zeichenketten – Code wie „str(e)“ und reguläre Ausdrücke in r'…' ohne Großbuchstaben treffen das Muster nicht."""
        bad = []
        for f in PUBLIC.parent.rglob('*.py'):
            for node in ast.walk(ast.parse(f.read_text(encoding='utf-8'))):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    bad += [f'{f.name}:{node.lineno} {h}' for h in SERVER_PLURAL.findall(node.value)]
        self.assertEqual(bad, [], 'texte.mehrzahl(anzahl, Einzahl, Mehrzahl) verwenden')

    def test_mehrzahl(self):
        self.assertEqual([mehrzahl(n, 'Firma', 'Firmen') for n in (0, 1, 2, 1000000)], ['0 Firmen', '1 Firma', '2 Firmen', '1000000 Firmen'])
        self.assertEqual([mehrzahl(n, 'Tag', 'Tage') for n in (1.0, 2.5)], ['1 Tag', '2.5 Tage'])
        for old in ('2 Domain(s)', '1 vergebliche(r) Versuch(e)', '3 Firma/Firmen', '4 Angabe(n)'):
            self.assertTrue(SERVER_PLURAL.search(old), old)

    def test_no_english_headings(self):
        html = (PUBLIC / 'index.html').read_text(encoding='utf-8')
        self.assertEqual([w for w in ENGLISH if w in html], [])

    def test_tab_buttons_have_styles(self):
        css = (PUBLIC / 'style.css').read_text(encoding='utf-8')
        for sel in ('.acc-tabs{', '.acc-tab{', '.acc-tab.active{', '.acc-tab:focus-visible{'):
            self.assertIn(sel, css)


if __name__ == '__main__':
    unittest.main()
