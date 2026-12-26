"""Symbolsatz (2.0.0-dev109): Jedes benutzte Symbol gibt es, jedes vorhandene steht in der Designliste, und Schriftzeichen, die je nach
Rechner anders aussehen (Emoji, ☎ ✉ ⚙ …), kommen nicht zurück."""
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / 'sales_tool' / 'public'
LISTE = ROOT / 'docs' / 'quellen' / 'UX_UI_DESIGNLISTE.md'
NS = '{http://www.w3.org/2000/svg}'
# Pfeile, ✓ ! – ✕ ○ in Statusmarken, ▾ und ＋ bleiben bewusst Schrift (Regel 4 der Designliste)
ERSETZT = '⌕◈▦⚙☰⇪▶⇄★◆⚠⛔☎✉◷✎☐◎⚑◐✳✧⌁⚡↻₠'


def quellen():
    return sorted(PUBLIC.glob('*.js')) + [PUBLIC / 'index.html']


def symbole():
    return {s.get('id')[2:]: s for s in ET.parse(PUBLIC / 'icons.svg').getroot().iter(NS + 'symbol')}


class SymbolTests(unittest.TestCase):
    def test_every_used_symbol_exists(self):
        da = symbole()
        fehlt = []
        for f in quellen():
            t = f.read_text(encoding='utf-8')
            namen = set(re.findall(r'icons\.svg#i-([a-z-]+)"', t)) | set(re.findall(r"uiIcon\('([a-z-]+)'", t))
            namen |= {'bild-' + n for n in re.findall(r"uiBild\('([a-z-]+)'", t)}
            for args in re.findall(r"uiBild\(([^()]*(?:\([^()]*\)[^()]*)*)\)", t):  # uiBild(x ? 'a' : 'b')
                namen |= {'bild-' + n for n in re.findall(r"[?:] '([a-z-]+)'", args)}
            for block in re.findall(r"(?:KIND_ICON|KANAL_ICON|ICON) = \{(.*?)\};", t, re.S):
                namen |= set(re.findall(r": '([a-z-]+)'", block))
            fehlt += [f'{f.name}: {n}' for n in sorted(namen) if n not in da]
        self.assertEqual(fehlt, [])

    def test_symbols_share_grid_and_take_colour_from_text(self):
        for name, s in symbole().items():
            with self.subTest(symbol=name):
                box = '0 0 64 64' if name == 'marke' else '0 0 128 88' if name.startswith('bild-') else '0 0 24 24'
                self.assertEqual(s.get('viewBox'), box)
                self.assertEqual(s.get('stroke'), 'currentColor')
                self.assertNotRegex(ET.tostring(s, encoding='unicode'), r'#[0-9a-fA-F]{3,8}\b|rgb\(', 'keine feste Farbe')
                self.assertEqual(s.get('stroke-width'), '6' if name == 'marke' else '1.75')

    def test_no_font_dependent_characters_as_icons(self):
        funde = []
        for f in quellen():
            text = re.sub(r'<!--.*?-->', '', f.read_text(encoding='utf-8'), flags=re.S)
            for nr, zeile in enumerate(text.splitlines(), 1):
                code = re.split(r'(?:^|\s)//\s', zeile)[0] if f.suffix == '.js' else zeile
                funde += [f'{f.name}:{nr} {c}' for c in code if c in ERSETZT or ord(c) >= 0x1F000]
        self.assertEqual(funde, [])

    def test_list_states_match_the_program(self):
        """„eingebaut“ steht in der Liste genau dann, wenn das Programm das Symbol benutzt."""
        benutzt = set()
        for f in quellen():
            t = f.read_text(encoding='utf-8')
            benutzt |= set(re.findall(r'icons\.svg#i-([a-z-]+)"', t))
            for args in re.findall(r'uiIcon\(((?:[^()]|\([^()]*\))*)\)', t):
                benutzt |= set(re.findall(r"'([a-z-]+)'", args))
            for args in re.findall(r'uiBild\(((?:[^()]|\([^()]*\))*)\)', t) + re.findall(r"empty\((.*?)\)[;}]", t):
                benutzt |= {'bild-' + n for n in re.findall(r"'([a-z-]+)'", args)}
            for block in re.findall(r'(?:KIND_ICON|KANAL_ICON|ICON) = \{(.*?)\};', t, re.S):
                benutzt |= set(re.findall(r": '([a-z-]+)'", block))
        stand = dict(re.findall(r'^\| `:([a-z-]+):` .*\| (\w+) \|$', LISTE.read_text(encoding='utf-8'), re.M))
        self.assertEqual({n for n, s in stand.items() if s == 'eingebaut'}, benutzt & set(symbole()))

    def test_list_names_every_symbol(self):
        genannt = set(re.findall(r'`:([a-z-]+):`', LISTE.read_text(encoding='utf-8')))
        self.assertEqual(sorted(set(symbole()) - genannt), [], 'in docs/quellen/UX_UI_DESIGNLISTE.md nachtragen')
        self.assertEqual(sorted(genannt - set(symbole())), [], 'in der Liste, aber nicht in icons.svg')


if __name__ == '__main__':
    unittest.main()
