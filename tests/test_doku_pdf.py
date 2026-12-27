"""PDF-Ausgabe interner Dokumente (tools/doku_pdf.py): Umwandlung ohne Browser."""
import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('doku_pdf', ROOT / 'tools' / 'doku_pdf.py')
doku_pdf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(doku_pdf)


class DokuPdfTests(unittest.TestCase):
    def test_text_is_escaped_and_only_https_links_work(self):
        html, title = doku_pdf.to_html('# Titel\n\nText <script>x</script> [gut](https://a.example/) [schlecht](javascript:alert(1))\n')
        self.assertEqual(title, 'Titel')
        self.assertIn('&lt;script&gt;', html)
        self.assertIn('<a href="https://a.example/">gut</a>', html)
        self.assertNotIn('href="javascript', html)

    def test_table_and_bar_chart_keep_every_row(self):
        table = '| Name | Wert | Beleg |\n|---|---:|---|\n| A | 10 | O |\n| **B** | 20 | S |\n'
        plain, _ = doku_pdf.to_html('# T\n\n' + table)
        self.assertEqual(plain.count('<tr>'), 3)
        chart, _ = doku_pdf.to_html('# T\n\n<!-- balken: Euro -->\n\n' + table)
        self.assertNotIn('<table>', chart)
        self.assertIn('width:39.0%', chart)
        self.assertIn('width:78.0%', chart)
        self.assertEqual(chart.count('class="zeile hervor"'), 1)

    def test_wrong_column_count_is_an_error(self):
        with self.assertRaises(ValueError):
            doku_pdf.to_html('# T\n\n| A | B |\n|---|---|\n| 1 |\n')

    def test_symbols_and_local_pictures(self):
        folder = ROOT / 'docs' / 'quellen'
        html, _ = doku_pdf.to_html('# T\n\n`:heute:`\n\n![Vorher](bilder/compare_vorher.png)\n', folder)
        self.assertIn('<use href="#i-heute"/>', html)
        self.assertIn('<symbol id="i-heute"', html)
        self.assertIn('src="data:image/png;base64,', html)
        for name in ('../../README.md', '../../../x.png', 'https://a.example/x.png'):
            with self.subTest(bild=name), self.assertRaises(ValueError):  # abgelehnt vor dem Öffnen, auf jedem System gleich
                doku_pdf.to_html(f'# T\n\n![x]({name})\n', folder)

    def test_source_references_exist(self):
        """Jede im Text genannte Quelle steht in der Quellenliste und umgekehrt."""
        import re
        for path in (ROOT / 'docs' / 'quellen').glob('WETTBEWERBSANALYSE_*.md'):
            text, sources = path.read_text(encoding='utf-8').split('## 11. Quellen')
            used = {int(n) for n in re.findall(r'\bQ(\d+)', text)}
            for a, b in re.findall(r'\bQ(\d+) bis Q(\d+)', text):
                used |= set(range(int(a), int(b) + 1))
            self.assertEqual(used, {int(n) for n in re.findall(r'^\| Q(\d+) \|', sources, re.M)}, path.name)
            self.assertTrue(path.with_suffix('.pdf').exists())


if __name__ == '__main__':
    unittest.main()
