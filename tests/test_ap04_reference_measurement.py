"""AP04 (D0): Referenzliste einlesen und auswerten – XLSX ohne Abhängigkeit, Pfad außerhalb des Repositorys, feste
geschichtete Trennung, Company Match Precision, Rollen, Evidenzabdeckung, Bericht nur mit Zahlen.

Alle Firmen, Personen und Domains sind erfunden (.example). Die Tests prüfen das Werkzeug, keine Recherchequalität.
"""
import csv
import io
import json
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
from contextlib import redirect_stdout
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

from sales_tool import candidates  # noqa: E402
from sales_tool.company_data import add_fact  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import benchmark as bm  # noqa: E402
from sales_tool.research.evidence import text_ref  # noqa: E402
from sales_tool.server import prepare_database  # noqa: E402

import research_benchmark  # noqa: E402

LIST = ROOT / 'tests' / 'fixtures' / 'research_benchmark' / 'referenzliste-erfunden.csv'


def list_rows():
    with open(LIST, encoding='utf-8') as fh:
        return list(csv.reader(fh, delimiter=';'))


def _col(i):
    s = ''
    i += 1
    while i:
        i, r = divmod(i - 1, 26)
        s = chr(65 + r) + s
    return s


def write_xlsx(path, rows, sheet_xml=None, numeric=()):
    """Minimale XLSX-Datei wie aus Excel: Texte als gemeinsame Zeichenketten, ``numeric`` (Zeile, Spalte) als Zahl."""
    shared, idx = [], {}
    body = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, value in enumerate(row):
            if value in ('', None):
                continue
            ref = f'{_col(c)}{r}'
            if (r, c) in numeric:
                cells.append(f'<c r="{ref}"><v>{value}</v></c>')
            else:
                if value not in idx:
                    idx[value] = len(shared)
                    shared.append(value)
                cells.append(f'<c r="{ref}" t="s"><v>{idx[value]}</v></c>')
        body.append(f'<row r="{r}">{"".join(cells)}</row>')
    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    rel = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    sheet = sheet_xml or f'<?xml version="1.0" encoding="UTF-8"?><worksheet {ns}><sheetData>{"".join(body)}</sheetData></worksheet>'
    sst = f'<sst {ns}>' + ''.join(f'<si><t>{escape(s)}</t></si>' for s in shared) + '</sst>'
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('xl/workbook.xml', f'<workbook {ns} {rel}><sheets><sheet name="Liste" sheetId="1" r:id="rId1"/></sheets></workbook>')
        zf.writestr('xl/_rels/workbook.xml.rels', '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                    '<Relationship Id="rId1" Target="worksheets/blatt.xml" Type="x"/></Relationships>')
        zf.writestr('xl/worksheets/blatt.xml', sheet)
        zf.writestr('xl/sharedStrings.xml', sst)


def run_cli(*args):
    out = io.StringIO()
    with redirect_stdout(out):
        code = research_benchmark.main(list(args))
    return code, out.getvalue()


def build_db(path):
    """Erfundene SignalDesk-Datenbank: so, als hätte jemand die Firmen der Probeliste recherchiert."""
    prepare_database(path)
    conn = connect(path)

    def lead(company, location, website='', register=''):
        cur = conn.execute("INSERT INTO leads(company, location, website, register_number, stage) VALUES (?,?,?,?, 'neu')",
                           (company, location, website, register))
        return cur.lastrowid

    def legacy_candidate(lead_id, name, role):  # Altbestand ohne Beleg v2 (zählt als unbelegt)
        run = conn.execute('INSERT INTO contact_research_runs(lead_id) VALUES (?)', (lead_id,)).lastrowid
        conn.execute("INSERT INTO contact_candidates(run_id, lead_id, full_name, role_key, source_url, evidence_json) "
                     "VALUES (?,?,?,?, 'https://x.example/team', '{}')", (run, lead_id, name, role))

    l1 = lead('Holzwerk Fiktiv GmbH', '99901 Musterstadt', 'https://www.holzwerk-fiktiv.example', 'HRB 1001')
    add_fact(conn, l1, 'register_number', 'HRB 1001', 'website', 'https://holzwerk-fiktiv.example/impressum', 'Registernummer: HRB 1001')
    add_fact(conn, l1, 'imprint_url', 'https://holzwerk-fiktiv.example/impressum', 'website', 'https://holzwerk-fiktiv.example/impressum')
    add_fact(conn, l1, 'representative', 'Erika Fiktiv (Geschäftsführerin)', 'website', 'https://holzwerk-fiktiv.example/impressum',
             'Geschäftsführerin: Erika Fiktiv')
    legacy_candidate(l1, 'Jonas Beispiel', 'vertrieb')                       # Rolle falsch (Soll: Leitung Vertrieb)
    lead('Schreinerei Beispiel KG', '99901 Musterstadt', 'schreinerei-falsch.example')  # falsche Website
    lead('Elektro Erfunden GmbH', '99902 Beispielort', 'elektro-erfunden.example', 'HRB 1003')  # Website, obwohl es keine gibt
    l4 = lead('Kanzlei Fiktiv Partner mbB', '99903 Fiktivstadt', 'kanzlei-fiktiv.example', 'PR 104')
    add_fact(conn, l4, 'register_number', 'PR 104', 'website', 'https://kanzlei-fiktiv.example/impressum', 'Partnerschaftsregister PR 104')
    add_fact(conn, l4, 'representative', 'Lena Erfunden (Geschäftsführerin)', 'website', 'https://kanzlei-fiktiv.example/impressum',
             'Geschäftsführerin Lena Erfunden')
    l5 = lead('Agentur Beispiel GmbH', '99903 Fiktivstadt', 'agentur-beispiel.example')
    text = 'Team: Mara Fiktiv, Leiterin Marketing'
    url = 'https://agentur-beispiel.example/team'
    run = conn.execute('INSERT INTO contact_research_runs(lead_id) VALUES (?)', (l5,)).lastrowid
    cid, why = candidates.store(conn, run, l5, {
        'full_name': 'Mara Fiktiv', 'job_title': 'Leiterin Marketing', 'role_key': 'marketing_leitung', 'source_url': url,
        'evidence_refs': {'full_name': text_ref('full_name', 'Mara Fiktiv', text, url, 'test'),
                          'job_title': text_ref('job_title', 'Leiterin Marketing', text, url, 'test')}})
    assert cid, why
    legacy_candidate(l5, 'Tim Erfunden', 'vertrieb')                         # nicht in der Referenz
    l7 = lead('Metallbau Fiktiv AG', '99905 Fabrikstadt', 'metallbau-fiktiv.example', 'HRB 1007')
    add_fact(conn, l7, 'imprint_url', 'https://metallbau-fiktiv.example/impressum', 'website', 'https://metallbau-fiktiv.example/impressum')
    add_fact(conn, l7, 'representative', 'Otto Beispiel (Vorstand)', 'website', 'https://metallbau-fiktiv.example/impressum',
             'Vorstand: Otto Beispiel')
    lead('Kunststoff Erfunden GmbH', '99905 Fabrikstadt')                    # ohne Website und Register
    lead('Bäckerei Geschlossen GmbH', '99901 Musterstadt')                   # geschlossen → sicher falsch
    lead('Holzwerk Fiktiv GmbH', '99901 Musterstadt')                        # Dublette
    lead('Unbekannt Fiktiv GmbH', '99999 Nirgendwo')                         # nicht zuordenbar
    conn.commit()
    conn.close()


class XlsxTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_xlsx_same_as_csv_without_extra_package(self):
        rows = list_rows()
        rows[1][4] = '1067'          # Excel hat die PLZ 01067 als Zahl gespeichert
        rows[1][19] = '46346'        # Prüfdatum als Excel-Tageszahl = 2026-11-20
        path = self.dir / 'liste.xlsx'
        write_xlsx(path, rows, numeric={(2, 4), (2, 19)})
        got = bm.reference_from_table(research_benchmark.read_xlsx(path))
        want = bm.reference_from_table(list_rows())
        self.assertEqual(bm.validate_reference(got), [])
        g, w = got['queries'][0]['companies'], want['queries'][0]['companies']
        self.assertEqual((g[0]['zip'], g[0]['checked_on']), ('01067', '2026-11-20'))
        g[0]['zip'] = w[0]['zip']
        self.assertEqual(g, w)
        self.assertEqual(g[0]['persons'], [{'name': 'Erika Fiktiv', 'role': 'Geschäftsführerin'},
                                           {'name': 'Jonas Beispiel', 'role': 'Leitung Vertrieb'}])
        self.assertEqual((g[5]['sector'], g[5]['size']), ('dienstleistung', 'gross'))
        self.assertNotIn('persons', g[2])          # keine Person eingetragen = nicht geprüft

    def test_xlsx_attacks_rejected(self):
        bomb = self.dir / 'dtd.xlsx'
        write_xlsx(bomb, [], sheet_xml='<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><worksheet>&a;</worksheet>')
        with self.assertRaisesRegex(ValueError, 'DTD'):
            research_benchmark.read_xlsx(bomb)
        packed = self.dir / 'bombe.xlsx'
        write_xlsx(packed, [], sheet_xml='<worksheet>' + ' ' * 3_000_000 + '</worksheet>')
        with self.assertRaisesRegex(ValueError, 'ZIP-Bombe'):
            research_benchmark.read_xlsx(packed)
        not_zip = self.dir / 'kaputt.xlsx'
        not_zip.write_bytes(b'kein zip')
        self.assertEqual(run_cli('import-table', str(not_zip), '--out', str(self.dir / 'r.json'))[0], 1)

    def test_contact_columns_still_rejected(self):
        rows = list_rows()
        with self.assertRaisesRegex(ValueError, 'Unbekannte Spalten.*E-Mail'):
            bm.reference_from_table([rows[0] + ['E-Mail 1'], rows[1] + ['erika@holzwerk-fiktiv.example']])
        ref = bm.reference_from_table(rows)
        ref['queries'][0]['companies'][0]['persons'][0]['email'] = 'x@y.example'
        self.assertTrue(any('keine Kontaktwege' in e for e in bm.validate_reference(ref)))


class RepoPathTests(unittest.TestCase):
    def test_real_list_inside_repo_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out = run_cli('import-table', str(LIST), '--out', str(Path(tmp) / 'r.json'))
            self.assertEqual(code, 1)
            self.assertIn('liegt im Repository', out)
            db = Path(tmp) / 'db.sqlite3'
            prepare_database(db)
            code, out = run_cli('measure', str(LIST), '--db', str(db), '--lokal', tmp)
            self.assertEqual(code, 1)
            self.assertIn('liegt im Repository', out)
            # außerhalb: erlaubt; Fehlklassifikationen dürfen aber nicht ins Repository
            outside = Path(tmp) / 'liste.csv'
            shutil.copy(LIST, outside)
            target = ROOT / 'tests' / 'fixtures' / 'research_benchmark' / 'nicht-anlegen'
            code, out = run_cli('measure', str(outside), '--db', str(db), '--lokal', str(target))
            self.assertEqual(code, 1)
            self.assertFalse(target.exists())
            self.assertEqual(run_cli('import-table', str(outside), '--out', str(ROOT / 'ref-nicht-anlegen.json'))[0], 1)
            self.assertFalse((ROOT / 'ref-nicht-anlegen.json').exists())


class SplitTests(unittest.TestCase):
    def test_fixed_seed_stratified_split(self):
        pooled = bm.pool_reference(bm.reference_from_table(list_rows()))
        a, b = bm.split_reference(pooled, 2026), bm.split_reference(pooled, 2026)
        self.assertEqual(a, b)
        self.assertEqual(len(a), 12)
        self.assertNotEqual(a, bm.split_reference(pooled, 7))
        counts = {}
        for c in pooled['queries'][0]['companies']:
            counts.setdefault(bm.stratum(c), []).append(a[c['ref_id']])
        for st, parts in counts.items():  # jede Schicht ist auf beide Mengen verteilt (± 1)
            self.assertLessEqual(abs(parts.count('test') - parts.count('abstimmung')), 1, st)
        self.assertLessEqual(abs(list(a.values()).count('test') - 6), 1)


class MeasureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.dir = Path(self.tmp.name)
        self.db = self.dir / 'signaldesk.sqlite3'
        build_db(self.db)

    def tearDown(self):
        self.tmp.cleanup()

    def measure(self, menge, seed='2026', name='b'):
        out, md = self.dir / f'{name}.json', self.dir / f'{name}.md'
        code, text = run_cli('measure', str(LIST), '--synthetisch', '--db', str(self.db), '--menge', menge, '--seed', seed,
                             '--lokal', str(self.dir / 'lokal'), '--out', str(out), '--md', str(md))
        self.assertEqual(code, 0, text)
        return json.loads(out.read_text(encoding='utf-8')), md.read_text(encoding='utf-8')

    def test_all_metrics_with_counts(self):
        pub, md = self.measure('alle')
        m = pub['metrics']
        self.assertTrue(pub['synthetic'])
        self.assertTrue(md.startswith('> **Synthetische Testdaten'))
        # Treffer mit geprüften Identitätswerten: Holzwerk, Schreinerei (Website falsch), Elektro (Website zu viel),
        # Kanzlei, Agentur, Metallbau → 4 von 6 ohne falschen Wert
        self.assertEqual((m['company_match_precision']['k'], m['company_match_precision']['n']), (4, 6))
        # Personen: Erika, Lena (Titel „Dr.“ zählt nicht), Mara, Otto richtig; Jonas (Rolle), Tim (nicht in der Liste) falsch
        self.assertEqual((m['role_precision']['k'], m['role_precision']['n']), (4, 6))
        self.assertEqual((m['role_recall']['k'], m['role_recall']['n']), (4, 7))
        # Belege: Website über Impressum, Register und Vertretung über Fundstelle, Mara über Beleg v2; Altbestand ohne Beleg
        self.assertEqual((m['evidence_coverage']['k'], m['evidence_coverage']['n']), (8, 16))
        self.assertEqual(m['evidence_coverage']['ci95'], bm.wilson(8, 16))
        self.assertEqual((m['recall']['k'], m['recall']['n']), (7, 10))
        self.assertEqual((pub['counts']['false_pos_known'], pub['counts']['duplicates']), (1, 1))
        self.assertIn('| Company Match Precision | 66,7 % (4/6; 95 %:', md)
        # E4 (17.12.2026): Zielwerte als Gates – 4/6 verfehlt 95 %, ohne Daten nie „erreicht“
        self.assertEqual(pub['gates']['company_match_precision'], {'ziel': 0.95, 'wert': m['company_match_precision']['value'], 'erreicht': False})
        self.assertEqual(bm.gates({})['role_recall']['erreicht'], None)
        self.assertIn('| Company Match Precision | ≥ 95 % | nein |', md)
        local = (self.dir / 'lokal' / 'fehlklassifikationen-alle.csv').read_text(encoding='utf-8')
        for line in ('website_falsch', 'falsch_geschlossen', 'dublette', 'person_falsch;jonas beispiel (vertrieb)',
                     'person_fehlt;ida muster (finanzen_leitung)', 'ohne_beleg;Tim Erfunden'):
            self.assertIn(line, local)

    def test_same_seed_same_numbers(self):
        # Der Speicher des auswertenden Prozesses zählt nicht zur gespeicherten Recherche.
        with patch('sales_tool.impressum_stichprobe.peak_rss_mb', side_effect=[63.8, 63.9]) as ram:
            first, md1 = self.measure('test', name='eins')
            second, md2 = self.measure('test', name='zwei')
        ram.assert_not_called()
        self.assertIsNone(first['stichprobe']['kennzahl']['spitzen_ram_mb'])
        self.assertEqual(first, second)
        self.assertEqual(md1, md2)
        other, _ = self.measure('abstimmung', name='drei')
        self.assertEqual(sum(first['strata'].values()) + sum(other['strata'].values()), 12)
        self.assertNotEqual(first['counts'], other['counts'])

    def test_repository_report_has_no_names(self):
        rows = list_rows()
        words = set()
        for row in rows[1:]:
            for value in row[2:8] + row[11:15]:   # Firmenname bis Registernummer, Personen und Funktionen
                if value and value not in ('GmbH', 'KG', 'AG', 'keine'):
                    words.add(value)
        words |= {'Tim Erfunden', 'Lena Erfunden', 'Unbekannt Fiktiv', 'schreinerei-falsch', 'Nirgendwo'}
        words |= {w for v in list(words) for w in v.split() if len(w) > 4 and w[0].isupper() and w not in ('GmbH',)}
        for menge in ('alle', 'test'):
            pub, md = self.measure(menge, name=menge)
            text = json.dumps(pub, ensure_ascii=False) + md
            for w in sorted(words):
                self.assertNotIn(w.casefold(), text.casefold(), f'{w} im Repository-Bericht ({menge})')
            self.assertNotIn('details', pub)


if __name__ == '__main__':
    unittest.main()
