"""R4.3 Graph-Ansicht: cytoscape.js lokal gebündelt mit Prüfsumme, keine Abrufe nach außen, keine Inline-Styles, eingebunden
in die Firmenakte ohne neue Hauptnavigation."""
import hashlib
import json
import re
import unittest
from pathlib import Path

from sales_tool.server import CSP, STATIC_FILES

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / 'sales_tool' / 'public'


class VendorTests(unittest.TestCase):
    def test_bundled_library_matches_checksum_and_license(self):
        meta = json.loads((PUBLIC / 'vendor' / 'VENDOR.json').read_text(encoding='utf-8'))
        for c in meta['components']:
            with self.subTest(c['name']):
                data = (PUBLIC / 'vendor' / c['file']).read_bytes()
                self.assertEqual(hashlib.sha256(data).hexdigest(), c['sha256'])
                self.assertEqual(c['license'], 'MIT')
                self.assertTrue((PUBLIC / 'vendor' / c['license_file']).exists())
                self.assertIn(f"/vendor/{c['file']}", STATIC_FILES)
                self.assertNotRegex(data.decode('utf-8', 'replace'), r'\bfetch\(|XMLHttpRequest', 'Bibliothek lädt nichts nach')

    def test_sbom_lists_bundled_library(self):
        sbom = json.loads((ROOT / 'sbom' / 'signaldesk.cdx.json').read_text(encoding='utf-8'))
        self.assertIn('pkg:npm/cytoscape@3.35.0', {c.get('purl') for c in sbom['components']})


class ViewTests(unittest.TestCase):
    def test_graph_script_loads_only_local_files(self):
        js = (PUBLIC / 'orggraph.js').read_text(encoding='utf-8')
        self.assertIn("s.src = '/vendor/cytoscape.min.js'", js)
        self.assertNotRegex(js, r"src\s*=\s*['\"]https?:", 'kein CDN')
        self.assertIn("script-src 'self'", CSP)

    def test_section_lives_in_akte_without_new_navigation(self):
        html = (PUBLIC / 'index.html').read_text(encoding='utf-8')
        panel = html.split('data-lf-panel="recherche"', 1)[1]
        self.assertIn('id="orgGraphCard"', panel)
        self.assertNotIn('data-view="orggraph"', html)
        section = html.split('id="orgGraphCard"', 1)[1].split('</section>', 1)[0]
        self.assertNotRegex(section, r'\sstyle=', 'CSP: keine Inline-Styles')
        self.assertTrue(re.search(r'<script src="/orggraph.js" defer></script>', html))


if __name__ == '__main__':
    unittest.main()
