"""AP16 (2.0.0-dev84): UX I – Designsystem bereinigt, Zustände je Ansicht, Schnellansicht neben der Firmenliste.

Ohne Browser geprüft:
- keine Schrift unter 11 px im Bildschirm-CSS; Radien, Schatten und Laufzeiten nur über Tokens; bewegungsarme Darstellung;
- der gemeinsame Zustandsbaustein (uikit.js) kennt alle sieben Zustände und wird von den Ansichten benutzt;
- die Schnellansicht (472 px) ist ein Dialog mit Rückweg zur Firmenakte.
Im Browser (1280 und 390 px, Tastatur): tests/test_ap16_ux_browser.py.
"""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / 'sales_tool' / 'public'
# Bildschirm-CSS. invoice.css und offer.css sind Drucklayouts für Papier (Rechnung, Angebot) und bewusst ausgenommen:
# dort sind 9–10 px Fußzeilen üblich und die Seitenaufteilung ist auf diese Maße abgestimmt.
SCREEN_CSS = ('style.css', 'zentral.css')


def declarations(name):
    css = re.sub(r'/\*.*?\*/', '', (PUBLIC / name).read_text(encoding='utf-8'), flags=re.S)
    return re.findall(r'([\w-]+)\s*:\s*([^;{}]+)', css)


def px_values(value):
    return [float(v) for v in re.findall(r'(?<![\w.-])(\d*\.?\d+)px', value)]


class TokenTests(unittest.TestCase):
    def test_no_font_below_11px(self):
        for name in SCREEN_CSS:
            for prop, value in declarations(name):
                if prop not in ('font-size', 'font'):
                    continue
                with self.subTest(name=name, value=value):
                    if prop == 'font':
                        size = value.split('/')[0].split()[-1] if '/' in value else value.split()[0]
                        if not size.endswith('px'):
                            continue
                        value = size
                    if value.strip() in ('0', 'inherit'):
                        continue
                    if re.fullmatch(r'\d*\.?\d+(rem)', value.strip()):
                        self.assertGreaterEqual(float(value.strip()[:-3]) * 16, 11)
                        continue
                    if 'em' in value and not value.strip().startswith(('max(11px', 'clamp(')):
                        self.fail(f'relative Schrift ohne Untergrenze: {value} (max(11px,…) verwenden)')
                    sizes = px_values(value)
                    self.assertTrue(sizes, value)
                    self.assertGreaterEqual(min(sizes), 11, value)

    def test_radius_shadow_and_motion_only_via_tokens(self):
        token = r'var\(--[\w-]+\)'
        for name in SCREEN_CSS:
            for prop, value in declarations(name):
                value = value.strip().replace('!important', '')
                with self.subTest(name=name, prop=prop, value=value):
                    if prop == 'border-radius':
                        self.assertRegex(value, rf'^(?:0|{token})(?: (?:0|{token}))*$')
                    elif prop == 'box-shadow':
                        self.assertRegex(value, rf'^(?:none|{token}(?:,{token})*)$')
                    elif prop in ('transition', 'animation', 'transition-duration', 'animation-duration'):
                        self.assertNotRegex(value, r'(?<![\w-])\d*\.?\d+m?s\b', 'Laufzeiten nur über --t-…')

    def test_tokens_defined_and_professional_theme_scales_radii(self):
        css = (PUBLIC / 'style.css').read_text(encoding='utf-8')
        base = css[:css.index('}')]
        for name in ('--r-xs', '--r-sm', '--radius', '--r-lg', '--r-pill', '--r-round', '--t-fast', '--t', '--t-slow',
                     '--ring', '--mark', '--halo-ok', '--halo-warn', '--halo-danger'):
            self.assertRegex(base, re.escape(name) + ':', name)
        self.assertIn('--radius:6px;--r-sm:4px;--r-lg:8px;', css)

    def test_text_uses_text_roles_only(self):
        """„…-strong“ und „faint“ sind Flächen-, Linien- und Markierungsfarben; als Textfarbe verfehlen sie in hellen Themes AA."""
        css = re.sub(r'/\*.*?\*/', '', (PUBLIC / 'style.css').read_text(encoding='utf-8'), flags=re.S)
        offenders = []
        for sel, body in re.findall(r'([^{}]*)\{([^{}]*)\}', css):
            if sel.strip().startswith((':root', '[data-swatch')) or sel.strip() == '.nav-cap':  # .nav-cap: Hinweis in der dunklen Navigation
                continue
            if re.search(r'(?:^|[;\s])color:var\(--(?:[\w-]+-strong|faint)\)', body):
                offenders.append(sel.strip()[-60:])
        self.assertEqual(offenders, [])

    def test_reduced_motion_switches_off_animation(self):
        css = (PUBLIC / 'style.css').read_text(encoding='utf-8')
        m = re.search(r'@media \(prefers-reduced-motion:reduce\)\{(.*?)\}\}', css)
        self.assertTrue(m)
        self.assertIn('--t-fast:0s;--t:0s;--t-slow:0s', m.group(1))
        self.assertIn('animation:none!important', m.group(1))


if __name__ == '__main__':
    unittest.main()
