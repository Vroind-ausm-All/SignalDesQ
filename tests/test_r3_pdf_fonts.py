"""R3.2/AP03 (2.0.0-dev76): PDF-Text mit eingebetteten Schriften, ToUnicode-CMaps und Hex-Kodierung im isolierten
Parser-Prozess – und Mutter-Hypothesen aus einer hochgeladenen Gesellschafterliste.

Abnahme laut Arbeitsplan AP03:
- Testdokumente mit eingebetteten Schriften ergeben korrekte Seitenbelege.
- Angriffsbeispiele werden weiter abgewiesen (hier zusätzlich: Bombe im ToUnicode-Strom, riesige CMap).
- Mutter aus Upload erscheint als Hypothese mit Seite; gesperrte Firma ohne Upload-Auswertung.
Alle Firmen, Registernummern und Dokumente sind erfunden und werden im Test erzeugt. Die „eingebettete Schrift“ ist ein
Platzhalter-Strom (FontFile2): Der Parser liest Schriftprogramme nie, er braucht nur ToUnicode und Breiten.
"""
import json
import sys
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from tmpclean import cleanup_tmp  # noqa: E402

from sales_tool import docparse, org_graph, register_docs  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect, init_db  # noqa: E402
from sales_tool.research import documents, evidence  # noqa: E402
from sales_tool.workday import ContactLocked  # noqa: E402


def _stream(head, data, compress=True):
    if compress:
        data = zlib.compress(data)
        head += b' /Filter /FlateDecode'
    return b'<< ' + head + b' /Length %d >>\nstream\n' % len(data) + data + b'\nendstream'


def _tounicode(codes, width):
    """ToUnicode-CMap: Codespace mit ``width`` Byte, Zuordnung als bfchar (UTF-16BE)."""
    h = '%0' + str(2 * width) + 'X'
    lines = [f'<{h % c}> <{ch.encode("utf-16-be").hex().upper()}>' for ch, c in codes.items()]
    return ('/CIDInit /ProcSet findresource begin 12 dict begin begincmap\n1 begincodespacerange\n'
            f'<{h % 0}> <{h % (256 ** width - 1)}>\nendcodespacerange\n{len(lines)} beginbfchar\n' + '\n'.join(lines)
            + '\nendbfchar\nendcmap CMapName currentdict /CMap defineresource pop end end').encode()


def font_pdf(pages, style='type0', tounicode=True, inherit=True, tounicode_stream=None):
    """PDF wie aus Chromium (``type0``: Type0/Identity-H, eine Glyphe je Tj mit Td, Hex-Strings) oder LibreOffice (``simple``:
    TrueType-Untermenge mit eigenen 1-Byte-Codes, Wörter über TJ-Abstand getrennt, jede Zeile ein eigenes Textobjekt).
    ``pages``: je Seite eine Liste von Zeilen; eine Zeile kann eine Liste von Zellen sein (gleiche Grundlinie)."""
    chars = sorted({ch for page in pages for line in page for cell in ([line] if isinstance(line, str) else line) for ch in cell})
    codes = {ch: 3 + k for k, ch in enumerate(c for c in chars if c != ' ')}
    if style == 'type0':
        codes[' '] = 1
    width = 2 if style == 'type0' else 1
    n = len(pages)
    objs = {1: b'<< /Type /Catalog /Pages 2 0 R >>'}
    kids = ' '.join(f'{10 + 2 * i} 0 R' for i in range(n))
    res = b'/Resources << /Font 3 0 R >>'
    objs[2] = f'<< /Type /Pages /Kids [{kids}] /Count {n} '.encode() + (res if inherit else b'') + b' >>'
    objs[3] = b'<< /F1 4 0 R >>'
    tu = b' /ToUnicode 6 0 R' if tounicode else b''
    if style == 'type0':
        objs[4] = b'<< /Type /Font /Subtype /Type0 /BaseFont /AAAAAA+FiktivSans /Encoding /Identity-H /DescendantFonts [5 0 R]' + tu + b' >>'
        objs[5] = (b'<< /Type /Font /Subtype /CIDFontType2 /BaseFont /AAAAAA+FiktivSans /FontDescriptor 7 0 R /DW 1000 /W [1 [300] 3 '
                   + ('[' + ' '.join('600' for _ in range(len(codes))) + ']').encode() + b'] >>')
    else:
        objs[4] = (b'<< /Type /Font /Subtype /TrueType /BaseFont /BAAAAA+FiktivSerif /FirstChar 3 /LastChar %d /Widths 5 0 R'
                   b' /Encoding /WinAnsiEncoding /FontDescriptor 7 0 R' % (2 + len(codes)) + tu + b' >>')
        objs[5] = ('[' + ' '.join('600' for _ in codes) + ']').encode()
    objs[6] = _stream(b'', tounicode_stream if tounicode_stream is not None else _tounicode(codes, width))
    objs[7] = b'<< /Type /FontDescriptor /FontName /AAAAAA+FiktivSans /Flags 4 /FontFile2 8 0 R >>'
    objs[8] = _stream(b'/Length1 16', b'\x00\x01\x00\x00FIKTIV-GLYPHEN\x00\x00')  # Platzhalter: wird nie gelesen
    for i, page in enumerate(pages):
        ops, y = [], 780
        for line in page:
            cells = [line] if isinstance(line, str) else line
            x = 72
            for cell in cells:
                if style == 'type0':
                    glyphs = ' '.join(f'<{codes[ch]:04X}> Tj 7.2 0 Td' if ch != ' ' else '<0001> Tj 3.6 0 Td' for ch in cell)
                    ops.append(f'BT /F1 12 Tf 1 0 0 -1 {x} {842 - y} Tm {glyphs} ET')
                else:
                    words = ['<' + ''.join(f'{codes[ch]:02X}' for ch in w) + '>' for w in cell.split(' ')]
                    ops.append(f'BT {x} {y} Td /F1 12 Tf [{" -350 ".join(words)}] TJ ET')
                x += 7.2 * len(cell) + 40
            y -= 16
        page_res = b'' if inherit else b' /Resources << /Font << /F1 4 0 R >> >>'
        objs[10 + 2 * i] = b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842]' + page_res + b' /Contents %d 0 R >>' % (11 + 2 * i)
        objs[11 + 2 * i] = _stream(b'', '\n'.join(ops).encode('ascii'))
    out = b'%PDF-1.7\n'
    for k in sorted(objs):
        out += b'%d 0 obj\n' % k + objs[k] + b'\nendobj\n'
    return out + b'trailer\n<< /Root 1 0 R >>\n%%EOF\n'


LISTE = [
    ['Gesellschafterliste', 'der Fiktiv Tochter GmbH mit Sitz in Musterstadt, Amtsgericht Musterstadt, HRB 54321',
     'Stammkapital: 25.000,00 EUR'],
    ['Lfd. Nr. Gesellschafter Nennbetrag Beteiligung',
     ['1', 'Muster Holding GmbH, Sitz Köln, Amtsgericht Köln, HRB 98765', '20.000,00 EUR', '80 %'],
     ['2', 'Erika Beispiel, Musterstadt', '5.000,00 EUR', '20 %'],
     'Größe, Übergänge, Straße – äöü ÄÖÜ ß €'],
]


class FontTextTests(unittest.TestCase):
    """Text aus eingebetteten Schriften mit Seitenbeleg – immer über den isolierten Parser-Prozess."""

    def test_type0_identity_h_hex_and_pages(self):
        pages = [['Deckblatt'], ['Registerauszug', 'Fiktiv Werk GmbH, Amtsgericht Musterstadt, HRB 4711'], ['Größe ÄÖÜ ß €']]
        doc = documents.parse(font_pdf(pages), 'pdf')
        self.assertEqual(doc.warnings, [])
        self.assertEqual([s['loc']['page'] for s in doc.segments], [1, 2, 3])
        self.assertEqual(doc.page_text(2), 'Registerauszug\nFiktiv Werk GmbH, Amtsgericht Musterstadt, HRB 4711')
        self.assertEqual(doc.page_text(3), 'Größe ÄÖÜ ß €')
        ref = documents.document_ref('register_number', 'HRB 4711', doc, 'upload:auszug.pdf', 'test')
        self.assertEqual(ref['locator'], {'kind': 'pdf', 'page': 2, 'quote': 'HRB 4711'})
        self.assertEqual(evidence.check_ref(ref), [])
        self.assertTrue(documents.verify_document_ref(ref, doc))
        other = documents.parse(font_pdf([['Deckblatt'], ['anderer Text'], ['HRB 4711']]), 'pdf')
        self.assertFalse(documents.verify_document_ref(ref, other), 'anderes Dokument, andere Seite')

    def test_simple_embedded_font_with_own_codes_kerning_and_cells(self):
        doc = documents.parse(font_pdf(LISTE, style='simple'), 'pdf')
        self.assertEqual(doc.warnings, [])
        page2 = doc.page_text(2).split('\n')
        self.assertEqual(page2[1], '1 Muster Holding GmbH, Sitz Köln, Amtsgericht Köln, HRB 98765 20.000,00 EUR 80 %',
                         'Zellen auf derselben Grundlinie bilden eine Zeile; TJ-Abstände werden zu Leerzeichen')
        self.assertEqual(page2[3], 'Größe, Übergänge, Straße – äöü ÄÖÜ ß €')

    def test_resources_on_the_page_and_inherited(self):
        for inherit in (True, False):
            doc = documents.parse(font_pdf([['HRB 1'], ['HRB 2']], inherit=inherit), 'pdf')
            self.assertEqual([doc.page_text(1), doc.page_text(2)], ['HRB 1', 'HRB 2'], inherit)

    def test_glyph_numbers_without_tounicode_are_not_guessed(self):
        for style in ('type0', 'simple'):
            doc = documents.parse(font_pdf([['Fiktiv Werk GmbH HRB 4711']], style=style, tounicode=False), 'pdf')
            self.assertEqual(doc.segments, [], f'{style}: kein geratener Text aus Glyphennummern bzw. eigenen Codes')
            self.assertTrue(any('ToUnicode' in w or 'Glyphennummern' in w for w in doc.warnings), doc.warnings)

    def test_cmap_ranges_lists_ligatures_and_codespace(self):
        out = docparse.Out(docparse.LIMITS)
        cmap = docparse.CMap(b'2 begincodespacerange <00> <7F> <8000> <FFFF> endcodespacerange\n'
                             b'1 beginbfchar <05> <FB01> endbfchar\n1 beginbfchar <06> <00660069> endbfchar\n'
                             b'2 beginbfrange <41> <43> <0058>\n<8001> <8003> [<00C4> <00D6> <00DC>] endbfrange', out)
        self.assertEqual([cmap.lookup(c) for c in (0x41, 0x43, 0x06, 0x8002, 0x44)], ['X', 'Z', 'fi', 'Ö', None])
        font = docparse.Font({}, b'<< /Type /Font /Subtype /Type0 /Encoding /Identity-H >>', out)
        font.cmap = cmap
        self.assertEqual([c for c, _b in font.codes(b'\x41\x80\x01\x06')], [0x41, 0x8001, 0x06], '1 und 2 Byte nach Codespace')

    def test_plain_hex_strings_escapes_and_inline_images(self):
        body = (b'BT /F9 12 Tf 72 700 Td <48524220313233> Tj 0 -14 Td (Zeile \\(2\\) \\344) Tj ET\n'
                b'BI /W 2 /H 2 /BPC 8 ID \x00) Tj (falsch) Tj\xff EI\nBT 72 600 Td <4142433> Tj ET')
        self.assertEqual(docparse.content_text(body), 'HRB 123\nZeile (2) ä\nABC0')

    def test_old_parser_fails_on_these_documents(self):
        """Gegenprobe der Messung: Ohne ToUnicode-Auswertung entstünde hier kein Text (Stand 2.0.0-dev75)."""
        objs = docparse.pdf_objects(font_pdf(LISTE), docparse.Out(docparse.LIMITS))
        raw = docparse._decode_stream(*objs[13], docparse.Out(docparse.LIMITS))
        self.assertNotIn(b'Muster', raw, 'Inhaltsstrom enthält Glyphennummern, keinen lesbaren Text')
        self.assertIn('Muster Holding GmbH', documents.parse(font_pdf(LISTE), 'pdf').page_text(2))


class FontAttackTests(unittest.TestCase):
    """Neue Wege, neue Angriffsbeispiele: Bombe im ToUnicode-Strom, riesige CMap, viele Schriften."""

    def test_bomb_in_tounicode_stream_is_rejected(self):
        bomb = b'beginbfchar ' + b'\x00' * 30_000_000
        with self.assertRaises(documents.DocumentRejected) as err:
            documents.parse(font_pdf([['HRB 1']], tounicode_stream=bomb), 'pdf')
        self.assertIn('Bombe', str(err.exception))

    def test_huge_cmap_gives_partial_result(self):
        entries = b'\n'.join(b'<%04X> <0041>' % k for k in range(3000))
        out = docparse.Out(docparse.LIMITS)
        with mock.patch.object(docparse, 'MAX_CMAP_ENTRIES', 1000):
            cmap = docparse.CMap(b'3000 beginbfchar\n' + entries + b'\nendbfchar\n1 beginbfrange <0000> <FFFF> [' +
                                 b'<0041> ' * 5000 + b'] endbfrange', out)
        self.assertLessEqual(len(cmap.single), 1000)
        self.assertTrue(any('Teilergebnis' in w for w in out.warnings))

    def test_font_count_is_limited(self):
        out = docparse.Out(docparse.LIMITS)
        objs = {1: (b'<< /Type /Page /Resources << /Font << ' + b' '.join(b'/F%d %d 0 R' % (k, 100 + k) for k in range(5)) + b' >> >> >>', None)}
        objs.update({100 + k: (b'<< /Type /Font /Subtype /TrueType >>', None) for k in range(5)})
        with mock.patch.object(docparse, 'MAX_FONTS', 3):
            fonts = docparse.page_fonts(objs, 1, out, {})
        self.assertEqual(len(fonts), 3)
        self.assertTrue(any('Schriften' in w for w in out.warnings))

    def test_known_attacks_still_rejected(self):
        xxe = b'<?xml version="1.0"?><!DOCTYPE r [<!ENTITY x SYSTEM "file:///etc/passwd">]><r>&x;</r>'
        for data, kind in ((xxe, 'xml'), (b'%PDF-1.4\n1 0 obj << /Encrypt 2 0 R >> endobj', 'pdf')):
            with self.assertRaises(documents.DocumentRejected):
                documents.parse(data, kind)


class ParentHypothesisTests(unittest.TestCase):
    """Gesellschafterliste → Mutter-Hypothese im Organisationsgraphen, mit Seite, nie automatisch bestätigt."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.conn = connect(Path(self.tmp.name) / 'ap03.sqlite3')
        init_db(self.conn)
        self.lead = self.conn.execute("INSERT INTO leads(company, website) VALUES ('Fiktiv Tochter GmbH', 'https://tochter.example')").lastrowid
        self.conn.commit()

    def tearDown(self):
        self.conn.close()
        cleanup_tmp(self.tmp)

    def claims(self):
        return self.conn.execute("SELECT * FROM relation_claims WHERE kind IN ('direct_parent','ultimate_parent')").fetchall()

    def test_majority_shareholder_becomes_hypothesis_with_page(self):
        for style in ('type0', 'simple'):
            with self.subTest(style=style):
                d = register_docs.add_document(self.conn, self.lead, font_pdf(LISTE, style=style), f'liste-{style}.pdf', 'gesellschafterliste')
                mother = [v for v in d['values'] if v['field'] == 'direct_parent']
                self.assertEqual(len(mother), 1, d)
                self.assertEqual(mother[0]['where'], 'Seite 2')
                self.assertEqual(mother[0]['status'], 'hypothese')
                self.assertEqual(mother[0]['value'], 'Muster Holding GmbH (Amtsgericht Köln HRB 98765), 80 %')
                claims = self.claims()
                self.assertEqual(len(claims), 1, 'zweites Dokument mit derselben Mutter: dieselbe Kante, kein Doppel')
                c = claims[0]
                self.assertEqual((c['kind'], c['status'], c['origin'], c['period']), ('direct_parent', 'hypothese', 'registerdokument', 'aktuell'))
                ref = json.loads(c['evidence_json'])['parent']
                self.assertEqual(evidence.check_ref(ref), [])
                self.assertEqual(ref['locator']['page'], 2)
                self.assertEqual(ref['normalized'], 'Muster Holding GmbH')
                self.assertEqual(ref['source_url'], f'upload:liste-{style}.pdf')
                names = [r['name'] for r in self.conn.execute('SELECT name FROM org_refs WHERE lead_id IS NULL')]
                self.assertEqual(names, ['Muster Holding GmbH'], 'die Gesellschaft selbst (HRB 54321) ist keine Mutter')
        self.assertEqual(org_graph.audit(self.conn)['unbelegt_bestaetigt'], 0)

    def test_natural_persons_are_never_taken_over(self):
        d = register_docs.add_document(self.conn, self.lead, font_pdf(LISTE), 'liste.pdf', 'gesellschafterliste')
        self.assertTrue(any('1 weitere Beteiligung' in w for w in d['warnings']), d['warnings'])
        stored = [json.dumps(d, ensure_ascii=False)]
        for table in ('source_documents', 'org_refs', 'relation_claims', 'company_facts', 'activities'):
            stored += [json.dumps(dict(r), ensure_ascii=False) for r in self.conn.execute(f'SELECT * FROM {table}')]
        self.assertNotIn('Erika', ''.join(stored), 'keine Personendaten aus der Gesellschafterliste')
        for table in ('decision_contacts', 'contact_candidates'):
            self.assertEqual(self.conn.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0], 0, table)

    def test_minority_missing_share_and_other_documents_give_no_edge(self):
        minority = [['Gesellschafterliste der Fiktiv Tochter GmbH, Amtsgericht Musterstadt, HRB 54321'],
                    [['1', 'Testbau Verwaltungs GmbH, Amtsgericht Stuttgart, HRB 765432', '50 %'],
                     ['2', 'Probe Beteiligungs AG, Amtsgericht Leipzig, HRB 40404', '7.500,00 EUR']]]
        d = register_docs.add_document(self.conn, self.lead, font_pdf(minority), 'minderheit.pdf', 'gesellschafterliste')
        self.assertEqual(self.claims(), [])
        self.assertTrue(any('Testbau Verwaltungs GmbH' in w and '50 %' in w for w in d['warnings']), d['warnings'])
        self.assertTrue(any('Probe Beteiligungs AG' in w and 'ohne Prozentangabe' in w for w in d['warnings']), d['warnings'])
        auszug = [['Registerauszug HRB 54321', 'Persönlich haftende Gesellschafterin: Fiktiv Verwaltungs GmbH, Amtsgericht Köln, HRB 1, 100 %']]
        register_docs.add_document(self.conn, self.lead, font_pdf(auszug), 'auszug.pdf', 'registerauszug')
        self.assertEqual(self.claims(), [], 'ohne Gesellschafterliste keine Mutter-Hypothese')

    def test_only_review_confirms_and_delete_removes_open_hypothesis(self):
        d = register_docs.add_document(self.conn, self.lead, font_pdf(LISTE), 'liste.pdf', 'gesellschafterliste')
        cid = next(v['claim_id'] for v in d['values'] if v['field'] == 'direct_parent')
        self.assertEqual(self.claims()[0]['status'], 'hypothese')
        register_docs.delete_document(self.conn, d['id'])
        self.assertEqual(self.claims(), [], 'offene Hypothese entfällt mit dem Dokument')
        d = register_docs.add_document(self.conn, self.lead, font_pdf(LISTE), 'liste.pdf', 'gesellschafterliste')
        cid = next(v['claim_id'] for v in d['values'] if v['field'] == 'direct_parent')
        org_graph.review(self.conn, cid, 'confirm', 'pruefer')
        self.assertEqual(register_docs.document_view(self.conn, d['id'])['values'][-1]['status'], 'bestaetigt')
        register_docs.delete_document(self.conn, d['id'])
        self.assertEqual([c['status'] for c in self.claims()], ['bestaetigt'], 'geprüfte Kante bleibt mit ihrem Beleg')

    def test_locked_company_is_not_read(self):
        add_suppression(self.conn, 'domain', 'tochter.example', 'Widerspruch')
        with mock.patch.object(documents, 'parse', side_effect=AssertionError('gelesen trotz Sperre')) as spy:
            with self.assertRaises(ContactLocked):
                register_docs.add_document(self.conn, self.lead, font_pdf(LISTE), 'liste.pdf', 'gesellschafterliste')
        spy.assert_not_called()
        self.assertEqual(self.claims(), [])
        self.assertEqual(self.conn.execute('SELECT COUNT(*) FROM org_refs').fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
