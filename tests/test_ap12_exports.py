"""AP12 (Prüfbericht F11, R6.7): Inventar aller CSV- und Tabellen-Exporte, einheitlicher Formelschutz, ein Test je Export.

- Jeder Export aus ``sales_tool/exports.py::INVENTORY`` wird mit Werten gefüllt, die eine Tabellenkalkulation als Formel
  läse (``=``, ``+``, ``-``, ``@``, Tabulator, Wagenrücklauf), und Zelle für Zelle geprüft.
- ``InventoryTests.test_no_new_export_without_inventory`` sucht im Code nach Stellen, die Tabellen schreiben oder als
  CSV ausliefern; eine neue Stelle ohne Eintrag macht den Test rot.
Alle Firmen und Werte sind erfunden; keine Netzabfragen.
"""
import csv
import io
import random
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / 'tools'))
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import accounting as acc, datev, exports, pilot, research_center as rc  # noqa: E402
from sales_tool import sweep as sw  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402

EVIL = ['=HYPERLINK("http://angriff.example","x")', '+1+cmd', '-2+3+cmd|\' /C calc\'!A0', '@SUMME(A1)', '\t=1+1', '\r=1+1']
TODAY = __import__('datetime').date.today().isoformat()


def cells(text, delimiter=';'):
    return [c for row in csv.reader(io.StringIO(text.lstrip('﻿')), delimiter=delimiter) for c in row]


def dangerous(cell):
    """Zelle, die eine Tabellenkalkulation als Formel läse – reine Zahlen ausgenommen."""
    return cell.startswith(exports.FORMULA_START) and not re.fullmatch(r'-?[\d.]+(,\d+)?', cell)


class SafeCellTests(unittest.TestCase):
    def test_rule(self):
        for raw in EVIL:
            self.assertTrue(exports.safe_cell(raw).startswith("'"), repr(raw))
        for keep in ('-12,50', '1.234,00', '0', 'Fiktiv GmbH - Nord', 'info@fiktiv.example', ''):
            self.assertEqual(exports.safe_cell(keep), keep)
        self.assertEqual(exports.safe_cell(None), '')
        self.assertEqual(exports.safe_cell(-3), '-3')


class ExportFormulaTests(unittest.TestCase):
    """Ein Test je Eintrag im Inventar (Name: test_export_<Schlüssel mit _>)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / 'x.sqlite3'
        self.conn = connect(self.db)
        init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def assertSafe(self, text, delimiter=';', expect_quoted=True):
        found = [c for c in cells(text, delimiter) if dangerous(c)]
        self.assertEqual(found, [], 'Formel-Zellen im Export')
        if expect_quoted:
            self.assertIn("'=HYPERLINK", text, 'Wert muss erhalten bleiben (mit Apostroph)')

    def _books(self):
        acc.save_settings(self.conn, {'company_name': 'Fiktiv Studio', 'owner_name': 'Alex Muster', 'street': 'Hafenstraße 1',
                                      'zip': '20457', 'city': 'Hamburg', 'tax_number': '22/123/45678', 'vat_id': 'DE123456789',
                                      'email': 'rechnung@fiktiv.example', 'iban': 'DE89 3704 0044 0532 0130 00', 'bic': 'COBADEFFXXX',
                                      'bank_name': 'Beispielbank'})
        inv = acc.create_invoice(self.conn, {'buyer_name': EVIL[0], 'buyer_street': EVIL[1], 'buyer_zip': '70173', 'buyer_city': 'Stuttgart',
                                             'buyer_email': 'buchhaltung@fiktiv.example', 'service_from': TODAY,
                                             'lines': [{'description': EVIL[3], 'quantity': 1, 'unit': 'pauschal', 'unit_price_eur': '100',
                                                        'vat_rate': 19}]})
        acc.finalize_invoice(self.conn, inv['id'])
        for i, bad in enumerate(EVIL):
            acc.create_expense(self.conn, {'expense_date': TODAY, 'supplier': bad, 'description': EVIL[(i + 1) % len(EVIL)],
                                           'gross_eur': 10, 'receipt_ref': EVIL[(i + 2) % len(EVIL)]})

    def test_export_buchhaltung_rechnungen(self):
        self._books()
        self.assertSafe(acc.export_csv(self.conn, 'rechnungen', {}))

    def test_export_buchhaltung_ausgaben(self):
        self._books()
        self.assertSafe(acc.export_csv(self.conn, 'ausgaben', {}))

    def test_export_buchhaltung_buchungen(self):
        self._books()
        self.assertSafe(acc.export_csv(self.conn, 'buchungen', {}))

    def test_export_datev_buchungsstapel(self):
        self._books()
        datev.save_datev_settings(self.conn, {'berater_nr': '1234567', 'mandant_nr': '42'})
        data, info = datev.buchungsstapel(self.conn, {})
        self.assertGreater(info['count'], 0)
        # DATEV: Formelzeichen am Feldanfang entfernt (kein Apostroph, das stünde sonst im Buchungstext)
        self.assertSafe(data.decode('cp1252'), expect_quoted=False)
        self.assertIn('HYPERLINK', data.decode('cp1252'))

    def test_export_pilot_stichprobe(self):
        run = sw._run_record(self.conn, 'osm', None, {})
        for i in range(25):
            self.conn.execute("""INSERT INTO discovery_candidates(run_id, source, name, website, zip, city, industry)
                                 VALUES (?, 'osm', ?, ?, ?, ?, ?)""", (run, EVIL[i % 6] + f' {i}', 'fiktiv.example', EVIL[1], EVIL[5], EVIL[4]))
        self.conn.commit()
        v = pilot.draw(self.conn, {'size': 20}, rng=random.Random(1))
        pilot.mark(self.conn, v['items'][0]['id'], {'target': 'ja', 'note': EVIL[2], 'true_url': 'https://fiktiv.example'})
        self.assertSafe(pilot.export_csv(self.conn, v['id']).decode('utf-8'))

    def test_export_recherche_uebersicht(self):
        for bad in EVIL:
            self.conn.execute("INSERT INTO leads(company, website, stage) VALUES (?, 'https://fiktiv.example', 'neu')", (bad,))
        self.conn.commit()
        self.assertSafe(rc.export_csv(self.conn))

    def test_rechercheexport_belegt_zusammengefuehrte_fundquellen(self):
        lead = self.conn.execute("INSERT INTO leads(company) VALUES ('Testbetrieb GmbH')").lastrowid
        run = self.conn.execute("INSERT INTO discovery_runs(source, params_json) VALUES ('osm', '{}')").lastrowid
        self.conn.execute("""INSERT INTO discovery_candidates(run_id, name, lead_id, status, source, source_url, license,
             retrieved_at, sources_json) VALUES (?, 'Testbetrieb GmbH', ?, 'uebernommen', 'osm', 'https://osm.example/1',
             'ODbL 1.0', '2026-11-01', '[{"source":"gleif","license":"CC0","url":"https://lei.example/2"}]')""", (run, lead))
        csv_export = rc.export_csv(self.conn)
        for expected in ('© OpenStreetMap-Mitwirkende', 'openstreetmap.org/copyright', 'ODbL 1.0',
                         'opendatacommons.org/licenses/odbl/1-0/', '2026-11-01',
                         'https://osm.example/1', 'CC0', 'Abrufdatum unbekannt', 'https://lei.example/2'):
            self.assertIn(expected, csv_export)

    def test_export_benchmark_fehlklassifikationen(self):
        import test_ap04_reference_measurement as ap04
        case = ap04.MeasureTests('test_all_metrics_with_counts')
        case.setUp()
        try:
            with mock.patch('sales_tool.research.benchmark.misclassifications', return_value=[[f'R{i}', bad, bad, bad, 'fehler', bad]
                                                                                               for i, bad in enumerate(EVIL)]):
                case.measure('alle')
            self.assertSafe((case.dir / 'lokal' / 'fehlklassifikationen-alle.csv').read_text(encoding='utf-8'))
        finally:
            case.tearDown()

    def test_export_gleif_beispieldatei(self):
        import make_gleif_sample as gs
        out = Path(self.tmp.name)
        gs.write(out / 'l1.csv', 40)
        gs.write_level2(out / 'rr.csv', 'rr', 40)
        gs.write_level2(out / 'repex.csv', 'repex', 40)
        for name in ('l1.csv', 'rr.csv', 'repex.csv'):
            found = [c for c in cells((out / name).read_text(encoding='utf-8'), ',') if dangerous(c)]
            self.assertEqual(found, [], name)


class InventoryTests(unittest.TestCase):
    # Fundstellen je Datei: Tabellen schreiben (csv.writer/DictWriter, xlsx/ods/tsv) oder als CSV ausliefern/annehmen.
    # Neue Fundstelle → Export in sales_tool/exports.py::INVENTORY und docs/EXPORTE.md eintragen, Test ergänzen, Zahl anpassen.
    PATTERN = re.compile(r"csv\.writer\(|csv\.DictWriter\(|['\"]text/csv|text/tab-separated-values|spreadsheetml|\.(xlsx|ods|tsv)['\"]")
    KNOWN = {
        'sales_tool/exports.py': 1,             # csv_text – der gemeinsame Schreiber
        'sales_tool/accounting_api.py': 2,      # Auslieferung buchhaltung-* und datev-buchungsstapel
        'sales_tool/pilot.py': 1,               # Auslieferung pilot-stichprobe
        'sales_tool/research_center.py': 1,     # Auslieferung recherche-uebersicht
        'tools/make_gleif_sample.py': 3,        # gleif-beispieldatei (erfundene Testdaten)
        'tools/research_benchmark.py': 2,       # liest Referenzliste (xlsx/csv); schreibt über exports.csv_text
        # nur Einlesen, kein Export:
        'sales_tool/docparse.py': 1, 'sales_tool/register_docs.py': 1, 'sales_tool/sweep.py': 1,
        'sales_tool/research/catalog.py': 1, 'sales_tool/public/sweep.js': 1, 'sales_tool/public/catalog.js': 1,
    }

    def test_no_new_export_without_inventory(self):
        found = {}
        for path in [*ROOT.glob('sales_tool/**/*.py'), *ROOT.glob('sales_tool/public/*.js'), *ROOT.glob('sales_tool/public/*.html'),
                     *ROOT.glob('tools/*.py')]:
            n = len(self.PATTERN.findall(path.read_text(encoding='utf-8')))
            if n:
                found[path.relative_to(ROOT).as_posix()] = n
        self.assertEqual(found, self.KNOWN, 'Neuer oder geänderter Tabellen-Export: in sales_tool/exports.py::INVENTORY, '
                                            'docs/EXPORTE.md und tests/test_ap12_exports.py eintragen')

    def test_every_export_has_a_test_and_a_doc_line(self):
        doc = (ROOT / 'docs' / 'EXPORTE.md').read_text(encoding='utf-8')
        for e in exports.INVENTORY:
            self.assertTrue(hasattr(ExportFormulaTests, 'test_export_' + e.key.replace('-', '_')), e.key)
            self.assertIn(f'`{e.key}`', doc)
            self.assertTrue((ROOT / e.where.split('::')[0]).exists(), e.where)
        tested = {n[len('test_export_'):].replace('_', '-') for n in dir(ExportFormulaTests) if n.startswith('test_export_')}
        self.assertEqual(tested, {e.key for e in exports.INVENTORY})

    def test_exports_use_the_shared_rule(self):
        for e in exports.INVENTORY:
            if e.protection != 'Apostroph':
                continue
            src = (ROOT / e.where.split('::')[0]).read_text(encoding='utf-8')
            self.assertRegex(src, r'csv_text|from \.exports import|_csv\(', e.key)


if __name__ == '__main__':
    unittest.main()
