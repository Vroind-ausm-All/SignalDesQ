"""Dokument-Parser für den isolierten Prozess (R3.1/R3.2, 2.0.0-dev71) – nur Standardbibliothek, keine Paket-Importe.

Diese Datei läuft als eigener Prozess (``python -I -S docparse.py``, gestartet von ``sales_tool.research.documents``):
- Eingabe: Dokument-Bytes über stdin, Art und Grenzen als JSON im ersten Argument. Kein Pfad, kein Netz, keine Dateien.
- Ausgabe: JSON auf stdout – Abschnitte mit Fundstelle (PDF-Seite, XML-Pfad, CSV-Zeile/Spalte, ZIP-Eintrag), Warnungen.
- Schutz: Prüf-Hook (``sys.addaudithook``) sperrt Netz, neue Prozesse, Schreiben und Löschen von Dateien; unter Linux/macOS
  zusätzlich Speicher- und CPU-Grenze (``resource``). Zeitgrenze und Abbruch setzt der aufrufende Prozess.
- PDF: Inhaltsströme nur Flate (mit Größenbremse je Strom und gesamt – PDF-Bomben), Objektströme, Seitenbaum mit Tiefen- und
  Seitengrenze; verschlüsselte PDFs werden abgewiesen; JavaScript, Aktionen und eingebettete Dateien werden nie ausgeführt,
  nur als Warnung gemeldet. Text aus eingebetteten Schriften über ToUnicode-Tabellen, Hex-Strings und Type0/Identity-H
  (2.0.0-dev76); CMap-Einträge und Schriften je Dokument sind begrenzt, ohne ToUnicode wird kein Text geraten.
- XML: jede DTD wird abgewiesen (keine externen Entitäten, keine Entitäten-Bomben), Elementgrenze.
- CSV: Zeilen-, Spalten- und Feldgrenzen; Trennzeichen , ; Tab |.
- ZIP: nie entpackt auf die Platte; Einträge mit absolutem Pfad, „..“, Laufwerksbuchstaben oder Steuerzeichen werden
  abgewiesen; Anzahl, Gesamtgröße und Packrate begrenzt (ZIP-Bomben); kein ZIP im ZIP.

Die Funktionen sind auch direkt aufrufbar (Tests); im Programm laufen sie nur im Kindprozess.
"""
from __future__ import annotations

import bisect
import csv
import io
import json
import re
import sys
import zlib

LIMITS = {
    'max_input': 20_000_000,      # Bytes Eingabe
    'max_stream': 10_000_000,     # Bytes je entpacktem PDF-Strom
    'max_decoded': 60_000_000,    # Bytes entpackt insgesamt (PDF-Ströme, ZIP-Einträge)
    'max_pages': 500,
    'max_segments': 20_000,
    'max_text': 5_000_000,        # Zeichen Text insgesamt in der Ausgabe
    'max_xml_elements': 200_000,
    'max_csv_rows': 100_000,
    'max_csv_columns': 200,
    'max_zip_members': 200,
    'max_zip_ratio': 100,         # entpackt / gepackt je Eintrag
    'max_depth': 50,              # Seitenbaum
}
KINDS = ('pdf', 'xml', 'csv', 'txt', 'zip')
ACTIVE = (b'/JavaScript', b'/JS', b'/Launch', b'/OpenAction', b'/AA', b'/EmbeddedFile', b'/RichMedia', b'/XFA', b'/SubmitForm')


class Rejected(ValueError):
    """Dokument abgewiesen (Angriffsmuster, Grenze überschritten oder unlesbar)."""


class Out:
    def __init__(self, limits):
        self.limits, self.segments, self.warnings, self.chars, self.decoded, self.pages = limits, [], [], 0, 0, 0

    def add(self, text, loc):
        text = (text or '').strip()
        if not text:
            return
        if len(self.segments) >= self.limits['max_segments'] or self.chars + len(text) > self.limits['max_text']:
            self.warn('Textgrenze erreicht – Rest nicht gelesen (Teilergebnis).')
            raise _Full()
        self.chars += len(text)
        self.segments.append({'text': text, 'loc': loc})

    def warn(self, msg):
        if msg not in self.warnings:
            self.warnings.append(msg)

    def spend(self, n):
        self.decoded += n
        if self.decoded > self.limits['max_decoded']:
            raise Rejected(f'Entpackt mehr als {self.limits["max_decoded"] // 1_000_000} MB – mögliche Bombe.')


class _Full(Exception):
    pass


def detect(data, filename=''):
    name = (filename or '').lower()
    head = data[:1024].lstrip()
    if b'%PDF-' in data[:1024]:
        return 'pdf'
    if data[:4] == b'PK\x03\x04' or name.endswith('.zip'):
        return 'zip'
    if head.startswith(b'<?xml') or head.startswith(b'<') or name.endswith('.xml'):
        return 'xml'
    if name.endswith(('.csv', '.tsv')):
        return 'csv'
    return 'txt'


# ---------------------------------------------------------------- PDF

def inflate(data, out, limit=None):
    limit = limit or out.limits['max_stream']
    d = zlib.decompressobj()
    try:
        res = d.decompress(data, limit + 1)
    except zlib.error:
        d = zlib.decompressobj(-zlib.MAX_WBITS)
        try:
            res = d.decompress(data, limit + 1)
        except zlib.error as exc:
            raise ValueError('Flate-Daten beschädigt') from exc
    if len(res) > limit or d.unconsumed_tail:
        raise Rejected(f'PDF-Strom entpackt größer als {limit // 1_000_000} MB – mögliche PDF-Bombe.')
    out.spend(len(res))
    return res


OBJ_RE = re.compile(rb'(?<![0-9])(\d{1,10})\s+(\d{1,5})\s+obj\b')
REF_RE = re.compile(rb'(\d{1,10})\s+\d{1,5}\s+R\b')


def _split_stream(body):
    """Objektinhalt → (Wörterbuch-Bytes, Strom-Bytes oder None)."""
    pos = body.find(b'stream')
    while pos >= 0 and body[pos - 3:pos] == b'end':
        pos = body.find(b'stream', pos + 6)
    if pos < 0:
        return body, None
    head = body[:pos]
    start = pos + 6
    if body[start:start + 2] == b'\r\n':
        start += 2
    elif body[start:start + 1] in (b'\n', b'\r'):
        start += 1
    end = body.rfind(b'endstream')
    if end < start:
        return head, None
    m = re.search(rb'/Length\s+(\d{1,10})(?!\s+\d+\s+R)', head)
    if m and start + int(m.group(1)) <= end:
        return head, body[start:start + int(m.group(1))]
    return head, body[start:end].rstrip(b'\r\n')


def _filters(head):
    m = re.search(rb'/Filter\s*(\[[^\]]*\]|/\w+)', head)
    return re.findall(rb'/(\w+)', m.group(1)) if m else []


def _decode_stream(head, raw, out):
    filters = _filters(head)
    if not filters:
        return raw
    if all(f in (b'FlateDecode', b'Fl') for f in filters):
        data = raw
        for _ in filters:
            data = inflate(data, out)
        return data
    return None  # Bild- oder andere Filter: nicht ausgewertet


def pdf_objects(data, out):
    """Alle Objekte {Nummer: (Wörterbuch, Strom|None)} inkl. Objektströme. Spätere Fassungen überschreiben frühere."""
    objs = {}
    matches = list(OBJ_RE.finditer(data))
    for i, m in enumerate(matches):
        end = data.find(b'endobj', m.end())
        nxt = matches[i + 1].start() if i + 1 < len(matches) else len(data)
        if end < 0 or end > nxt:
            end = nxt
        head, raw = _split_stream(data[m.end():end])
        objs[int(m.group(1))] = (head, raw)
    for num, (head, raw) in list(objs.items()):
        if raw is None or b'/ObjStm' not in head:
            continue
        try:
            dec = _decode_stream(head, raw, out)
        except ValueError:
            continue
        n = re.search(rb'/N\s+(\d+)', head)
        first = re.search(rb'/First\s+(\d+)', head)
        if dec is None or not n or not first:
            continue
        nums = re.findall(rb'\d+', dec[:int(first.group(1))])
        pairs = [(int(nums[k]), int(nums[k + 1])) for k in range(0, min(len(nums), 2 * int(n.group(1))) - 1, 2)]
        base = int(first.group(1))
        for k, (onum, off) in enumerate(pairs):
            stop = base + pairs[k + 1][1] if k + 1 < len(pairs) else len(dec)
            objs.setdefault(onum, (dec[base + off:stop], None))
    return objs


def _refs(value):
    return [int(x) for x in REF_RE.findall(value or b'')]


def _entry(head, key):
    """Wert eines Schlüssels im Wörterbuch: Verweis(e) oder Array-Inhalt (vereinfacht, genügt für /Kids, /Contents, /Pages)."""
    m = re.search(rb'/' + key + rb'\s*(\[[^\]]*\]|\d+\s+\d+\s+R)', head)
    return m.group(1) if m else b''


def pdf_pages(objs, out):
    """Seiten in Lesereihenfolge über den Seitenbaum (Catalog → Pages → Kids). Leer, wenn kein Baum gefunden wird."""
    root = next((h for h, _ in objs.values() if re.search(rb'/Type\s*/Catalog\b', h)), None)
    if root is None:
        return []
    pages, seen = [], set()

    def walk(num, depth):
        if num in seen or num not in objs:
            return
        if depth > out.limits['max_depth']:
            raise Rejected('Seitenbaum zu tief – beschädigt oder Angriff.')
        seen.add(num)
        head = objs[num][0]
        if re.search(rb'/Type\s*/Pages\b', head):
            for kid in _refs(_entry(head, b'Kids')):
                walk(kid, depth + 1)
        elif re.search(rb'/Type\s*/Page\b', head):
            if len(pages) >= out.limits['max_pages']:
                out.warn(f'Mehr als {out.limits["max_pages"]} Seiten – Rest nicht gelesen (Teilergebnis).')
                return
            pages.append(num)

    for start in _refs(_entry(root, b'Pages'))[:1]:
        walk(start, 0)
    return pages


def _content_of(objs, page, out):
    refs = _refs(_entry(objs[page][0], b'Contents'))
    chunks = []
    for r in refs:
        if r not in objs:
            continue
        head, raw = objs[r]
        if raw is None:  # Array-Objekt mit weiteren Verweisen
            for rr in _refs(head):
                if rr in objs and objs[rr][1] is not None:
                    dec = _decode_stream(objs[rr][0], objs[rr][1], out)
                    if dec:
                        chunks.append(dec)
            continue
        dec = _decode_stream(head, raw, out)
        if dec:
            chunks.append(dec)
    return b'\n'.join(chunks)


ESC = {b'n': b'\n', b'r': b'\r', b't': b'\t', b'b': b'\b', b'f': b'\f', b'(': b'(', b')': b')', b'\\': b'\\'}


def _unescape(s):
    """Literal-String (ohne Klammern) → Bytes."""
    out, i = bytearray(), 0
    while i < len(s):
        c = s[i:i + 1]
        if c == b'\\' and i + 1 < len(s):
            nxt = s[i + 1:i + 2]
            if nxt in ESC:
                out += ESC[nxt]
                i += 2
                continue
            m = re.match(rb'[0-7]{1,3}', s[i + 1:i + 4])
            if m:
                out.append(int(m.group(0), 8) & 0xFF)
                i += 1 + len(m.group(0))
                continue
            i += 2 if nxt in (b'\r', b'\n') else 1  # Zeilenfortsetzung „\“ am Zeilenende
            continue
        out += c
        i += 1
    return bytes(out)


def _plain(raw):
    """Bytes ohne bekannte Schrift → Text (UTF-16 mit BOM, sonst UTF-8, sonst Windows-1252)."""
    if raw[:2] == b'\xfe\xff':
        return raw[2:].decode('utf-16-be', 'replace')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('cp1252', 'replace')


def pdf_string(s):
    return _plain(_unescape(s))


def _hex(s):
    h = re.sub(rb'\s+', b'', s)
    return bytes.fromhex((h + b'0' if len(h) % 2 else h).decode('ascii'))


# ---------------------------------------------------------------- PDF: Schriften (R3.2, 2.0.0-dev76)
# Eingebettete Schriften kodieren Text oft nicht als Zeichen, sondern als Glyphennummern (Type0/Identity-H, Hex-Strings,
# eigene Codes je Untermenge). Lesbar wird er nur über die ToUnicode-CMap der Schrift. Gelesen werden: ToUnicode (bfchar,
# bfrange mit Startwert oder Liste, Codespace für 1–4 Byte), Breiten (/Widths bzw. /W und /DW) für Wortabstände, Grundkodierung
# einfacher Schriften. Das Schriftprogramm selbst (FontFile*) wird nie gelesen oder ausgeführt.

MAX_CMAP_ENTRIES = 100_000   # Einträge je ToUnicode-CMap (bfchar + Listenwerte + Bereiche)
MAX_FONTS = 200              # Schriften je Dokument
NAME_END = rb'(?![A-Za-z0-9#_.+\-])'


def _balanced(data, i, open_, close):
    depth, k = 0, i
    while k < len(data):
        if data.startswith(open_, k):
            depth += 1
            k += len(open_)
        elif data.startswith(close, k):
            depth -= 1
            k += len(close)
            if depth == 0:
                return data[i:k]
        else:
            k += 1
    return data[i:]


def _value(head, key):
    """Rohwert eines Schlüssels im Wörterbuch (Verweis, Name, Zahl, << … >> oder [ … ]). Leer, wenn er fehlt."""
    m = re.search(rb'/' + key + NAME_END + rb'\s*', head or b'')
    if not m:
        return b''
    i = m.end()
    if head.startswith(b'<<', i):
        return _balanced(head, i, b'<<', b'>>')
    if head.startswith(b'[', i):
        return _balanced(head, i, b'[', b']')
    r = re.match(rb'\d+\s+\d+\s+R\b|/[^\s/<>\[\]()]*|[^\s/<>\[\]()]+', head[i:])
    return r.group(0) if r else b''


def _deref(objs, value):
    """Verweis → Wörterbuch-Bytes des Objekts; sonst der Wert selbst."""
    m = re.fullmatch(rb'(\d+)\s+\d+\s+R', (value or b'').strip())
    if m:
        obj = objs.get(int(m.group(1)))
        return obj[0] if obj else b''
    return value


def _ref(value):
    m = re.fullmatch(rb'(\d+)\s+\d+\s+R', (value or b'').strip())
    return int(m.group(1)) if m else None


def _numbers(value):
    return [float(x) for x in re.findall(rb'[-+]?(?:\d+\.?\d*|\.\d+)', value or b'')]


def _utf16(h):
    raw = _hex(h)
    if len(raw) == 1:
        return raw.decode('latin-1')
    return raw.decode('utf-16-be', 'replace').replace('\x00', '')


class CMap:
    """ToUnicode-CMap: Code → Text. Bereiche werden nicht aufgefaltet (Schutz vor riesigen Tabellen)."""

    def __init__(self, data, out):
        self.spaces, self.single, self.ranges = [], {}, []
        n = 0
        for block in re.finditer(rb'begincodespacerange(.*?)endcodespacerange', data, re.S):
            for lo, hi in re.findall(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>', block.group(1)):
                self.spaces.append(((len(lo) + 1) // 2, int(lo, 16), int(hi, 16)))
        for block in re.finditer(rb'beginbfchar(.*?)endbfchar', data, re.S):
            for src, dst in re.findall(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]*)>', block.group(1)):
                n += 1
                if n > MAX_CMAP_ENTRIES:
                    break
                self.single[int(src, 16)] = _utf16(dst)
        for block in re.finditer(rb'beginbfrange(.*?)endbfrange', data, re.S):
            for lo, hi, dst, arr in re.findall(rb'<([0-9A-Fa-f]+)>\s*<([0-9A-Fa-f]+)>\s*(?:<([0-9A-Fa-f]*)>|\[([^\]]*)\])', block.group(1)):
                lo, hi = int(lo, 16), int(hi, 16)
                if hi < lo:
                    continue
                if arr:
                    for k, d in enumerate(re.findall(rb'<([0-9A-Fa-f]*)>', arr)[:hi - lo + 1]):
                        n += 1
                        if n > MAX_CMAP_ENTRIES:
                            break
                        self.single[lo + k] = _utf16(d)
                else:
                    n += 1
                    self.ranges.append((lo, hi, _hex(dst) if dst else b''))
                if n > MAX_CMAP_ENTRIES:
                    break
        if n > MAX_CMAP_ENTRIES:
            out.warn(f'ToUnicode-Tabelle mit mehr als {MAX_CMAP_ENTRIES} Einträgen – Rest nicht gelesen (Teilergebnis).')
        self.ranges.sort()
        self.starts = [r[0] for r in self.ranges]
        self.spaces.sort()

    def lookup(self, code):
        if code in self.single:
            return self.single[code]
        k = bisect.bisect_right(self.starts, code) - 1
        if k >= 0:
            lo, hi, dst = self.ranges[k]
            if lo <= code <= hi and dst:
                val = int.from_bytes(dst, 'big') + (code - lo)
                raw = val.to_bytes(len(dst), 'big')
                return raw.decode('latin-1') if len(raw) == 1 else raw.decode('utf-16-be', 'replace').replace('\x00', '')
        return None


class Font:
    """Schrift einer Seite: Codes aus den String-Bytes, Text je Code und Breite je Code (1/1000 Geviert)."""

    def __init__(self, objs, head, out):
        self.type0 = bool(re.search(rb'/Subtype\s*/Type0\b', head))
        self.cmap = None
        tu = _ref(_value(head, b'ToUnicode'))
        if tu is not None and tu in objs and objs[tu][1] is not None:
            try:
                dec = _decode_stream(objs[tu][0], objs[tu][1], out)
                self.cmap = CMap(dec, out) if dec else None
            except Rejected:
                raise
            except ValueError:
                self.cmap = None
        enc = _value(head, b'Encoding')
        base = enc if enc.startswith(b'/') else _value(_deref(objs, enc), b'BaseEncoding')
        self.codec = {b'/WinAnsiEncoding': 'cp1252', b'/MacRomanEncoding': 'mac_roman'}.get(base.strip(), '')
        self.widths, self.wranges, self.default_width = {}, [], None
        if self.type0:
            desc = _deref(objs, _value(head, b'DescendantFonts'))
            first = _refs(desc)[:1]
            dh = objs[first[0]][0] if first and first[0] in objs else desc
            dw = _numbers(_value(dh, b'DW'))
            self.default_width = dw[0] if dw else 1000.0
            self._parse_w(_deref(objs, _value(dh, b'W')))
        else:
            fc = _numbers(_value(head, b'FirstChar'))
            ws = _numbers(_deref(objs, _value(head, b'Widths')))
            if fc and ws:
                self.widths = {int(fc[0]) + k: w for k, w in enumerate(ws[:256])}
        self.wranges.sort()
        self.wstarts = [r[0] for r in self.wranges]
        self.measured = bool(self.widths or self.wranges or self.type0)
        # Ohne ToUnicode ist Text einer Type0-Schrift (Glyphennummern) nicht lesbar; geraten wird nicht.
        self.readable = bool(self.cmap) or not self.type0

    def _parse_w(self, w):
        toks = re.findall(rb'\[|\]|[-+]?(?:\d+\.?\d*|\.\d+)', w or b'')
        i, n = 0, 0
        while i < len(toks) and n < MAX_CMAP_ENTRIES:
            if toks[i] in (b'[', b']'):
                i += 1
                continue
            start = int(float(toks[i]))
            if i + 1 < len(toks) and toks[i + 1] == b'[':
                k = i + 2
                while k < len(toks) and toks[k] != b']' and n < MAX_CMAP_ENTRIES:
                    self.widths[start + (k - i - 2)] = float(toks[k])
                    k += 1
                    n += 1
                i = k + 1
            elif i + 2 < len(toks) and toks[i + 1] not in (b'[', b']') and toks[i + 2] not in (b'[', b']'):
                self.wranges.append((start, int(float(toks[i + 1])), float(toks[i + 2])))
                i += 3
                n += 1
            else:
                break

    def width(self, code):
        if code in self.widths:
            return self.widths[code]
        k = bisect.bisect_right(self.wstarts, code) - 1
        if k >= 0 and self.wranges[k][0] <= code <= self.wranges[k][1]:
            return self.wranges[k][2]
        return self.default_width if self.default_width is not None else 500.0

    def codes(self, raw):
        """Bytes → [(Code, Bytes des Codes)] nach Codespace der CMap; sonst 2 Byte (Type0) bzw. 1 Byte."""
        spaces = self.cmap.spaces if self.cmap else []
        default = 2 if self.type0 else 1
        out, i = [], 0
        while i < len(raw):
            size = default
            for n, lo, hi in spaces:
                if i + n <= len(raw) and lo <= int.from_bytes(raw[i:i + n], 'big') <= hi:
                    size = n
                    break
            chunk = raw[i:i + size]
            out.append((int.from_bytes(chunk, 'big'), chunk))
            i += size
        return out

    def decode(self, raw):
        """→ [(Text, Breite, Leerzeichen-Byte)]"""
        items = []
        for code, chunk in self.codes(raw):
            text = self.cmap.lookup(code) if self.cmap else None
            if text is None and not self.type0:
                text = chunk.decode(self.codec, 'replace') if self.codec else _plain(chunk)
            items.append((text or '', self.width(code), chunk == b' '))
        return items


def page_fonts(objs, page, out, cache):
    """Schriften einer Seite {Name: Font}; Ressourcen werden über /Parent geerbt."""
    num, res, depth = page, b'', 0
    while num in objs and depth <= out.limits['max_depth']:
        res = _value(objs[num][0], b'Resources')
        if res:
            break
        num = (_refs(_value(objs[num][0], b'Parent')) or [None])[0]
        depth += 1
    fonts = {}
    for name, ref in re.findall(rb'/([^\s/<>\[\]()]+)\s*(\d+)\s+\d+\s+R', _deref(objs, _value(_deref(objs, res), b'Font'))):
        ref = int(ref)
        if ref not in objs:
            continue
        if ref not in cache:
            if len(cache) >= MAX_FONTS:
                out.warn(f'Mehr als {MAX_FONTS} Schriften – weitere nicht ausgewertet (Teilergebnis).')
                continue
            cache[ref] = Font(objs, objs[ref][0], out)
        fonts[name.decode('latin-1')] = cache[ref]
    return fonts


TOK_RE = re.compile(rb'\((?:\\.|[^\\()]|\((?:\\.|[^\\()])*\))*\)|<<|>>|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s/<>\[\]()%{}]*|'
                    rb'[+-]?(?:\d+\.?\d*|\.\d+)|%[^\r\n]*|[A-Za-z\'"*][A-Za-z0-9\'"*]*', re.S)
NUM_RE = re.compile(rb'[+-]?(?:\d+\.?\d*|\.\d+)')
CONTROL_RE = re.compile('[\x00-\x08\x0b\x0c\x0e-\x1f]')


class _Text:
    """Textzustand eines Inhaltsstroms: Text- und Zeilenmatrix, Schrift, Abstände. Ein Zeilenwechsel entsteht, wenn sich die
    Grundlinie ändert; ein Leerzeichen, wenn zwischen zwei Textstücken auf derselben Linie eine Lücke liegt (TJ-Abstand, Td,
    neues Textobjekt). So bleiben Wörter zusammen, auch wenn ein Programm jede Glyphe einzeln setzt."""

    def __init__(self, fonts, out):
        self.fonts, self.out = fonts or {}, out
        self.lines, self.cur, self.end = [], [], None
        self.font, self.fs, self.tc, self.tw, self.th, self.tl = None, 0.0, 0.0, 0.0, 1.0, 0.0
        self.tm = self.lm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)

    def move(self, tx, ty):
        a, b, c, d, e, f = self.lm
        self.lm = self.tm = (a, b, c, d, e + tx * a + ty * c, f + tx * b + ty * d)

    def newline(self):
        if self.cur:
            self.lines.append(''.join(self.cur))
            self.cur = []

    def show(self, raw):
        font = self.fonts.get(self.font) if self.font is not None else None
        if font is not None and not font.readable:
            if self.out is not None:
                self.out.warn('Schrift ohne ToUnicode-Tabelle (Glyphennummern) – deren Text ist nicht auslesbar, bitte selbst prüfen.')
            return
        if font is not None:
            items, measured = font.decode(raw), font.measured
        else:
            items, measured = [(ch, 500.0, ch == ' ') for ch in _plain(raw)], False
        if (font is None or font.cmap is None) and CONTROL_RE.search(''.join(t for t, _w, _s in items)):
            # Glyphennummern oder eigene Codes ohne ToUnicode (z. B. Identity-H im Rückfallweg) – nicht raten
            if self.out is not None:
                self.out.warn('Text ohne lesbare Schriftzuordnung (Glyphennummern) – nicht übernommen, bitte selbst prüfen.')
            return
        if not items:
            return
        fs = self.fs or 10.0
        a, b, c, d, x, y = self.tm
        sx, sy = (abs(a) + abs(b)) or 1.0, (abs(d) + abs(c)) or 1.0
        text = ''.join(t for t, _w, _s in items)
        if self.end is not None and text:
            if abs(y - self.end[1]) > 0.5 * fs * sy:
                self.newline()
            elif x - self.end[0] > (0.25 if measured else 0.6) * fs * sx:
                if self.cur and not self.cur[-1][-1:].isspace() and not text[:1].isspace():
                    self.cur.append(' ')
        self.cur.append(text)
        adv = sum(w / 1000.0 * fs + self.tc + (self.tw if sp else 0.0) for _t, w, sp in items) * self.th
        self.tm = (a, b, c, d, x + adv * a, y + adv * b)
        self.end = (self.tm[4], self.tm[5])

    def kern(self, n):
        a, b, c, d, e, f = self.tm
        dx = -n / 1000.0 * (self.fs or 10.0) * self.th
        self.tm = (a, b, c, d, e + dx * a, f + dx * b)


def _string_bytes(tok):
    return _hex(tok[1:-1]) if tok.startswith(b'<') else _unescape(tok[1:-1])


def content_text(body, fonts=None, out=None):
    """Text aus einem Inhaltsstrom (Tj, TJ, ', \" mit Literal- und Hex-Strings, dekodiert über die Schrift der Seite)."""
    if b'BT' not in body:
        return ''
    st = _Text(fonts, out)
    stack, pos = [], 0
    while True:
        m = TOK_RE.search(body, pos)
        if not m:
            break
        tok, pos = m.group(0), m.end()
        first = tok[:1]
        if first == b'%' or tok in (b'<<', b'>>'):
            continue
        if first == b'(' or (first == b'<' and tok != b'<<'):
            stack.append(('s', tok))
        elif tok == b'[':
            stack.append(('[', None))
        elif tok == b']':
            k = max((i for i, (t, _v) in enumerate(stack) if t == '['), default=-1)
            arr = stack[k + 1:] if k >= 0 else []
            del stack[max(k, 0):]
            stack.append(('a', arr))
        elif first == b'/':
            stack.append(('n', tok[1:].decode('latin-1')))
        elif NUM_RE.fullmatch(tok):
            stack.append(('f', float(tok)))
        else:
            _operator(st, tok, stack)
            if tok == b'ID':  # Inline-Bild: Binärdaten bis „EI“ überspringen
                e = re.search(rb'\sEI(?![A-Za-z0-9])', body[pos:])
                pos = pos + e.end() if e else len(body)
            stack = []
        if len(stack) > 10_000:
            stack = []
    st.newline()
    return '\n'.join(l.strip() for l in st.lines if l.strip())


def _nums(stack, n):
    vals = [v for t, v in stack[-n:] if t == 'f']
    return vals if len(vals) == n else None


def _operator(st, op, stack):
    if op == b'BT':
        st.tm = st.lm = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    elif op == b'Tf' and len(stack) >= 2 and stack[-2][0] == 'n' and stack[-1][0] == 'f':
        st.font, st.fs = stack[-2][1], abs(stack[-1][1])
    elif op in (b'Td', b'TD') and (v := _nums(stack, 2)):
        if op == b'TD':
            st.tl = -v[1]
        st.move(*v)
    elif op == b'Tm' and (v := _nums(stack, 6)):
        st.tm = st.lm = tuple(v)
    elif op == b'T*':
        st.move(0.0, -st.tl)
    elif op == b'TL' and (v := _nums(stack, 1)):
        st.tl = v[0]
    elif op == b'Tc' and (v := _nums(stack, 1)):
        st.tc = v[0]
    elif op == b'Tw' and (v := _nums(stack, 1)):
        st.tw = v[0]
    elif op == b'Tz' and (v := _nums(stack, 1)):
        st.th = v[0] / 100.0
    elif op in (b'Tj', b"'", b'"') and stack and stack[-1][0] == 's':
        if op == b'"' and (v := _nums(stack[:-1], 2)):
            st.tw, st.tc = v
        if op != b'Tj':
            st.move(0.0, -st.tl)
        st.show(_string_bytes(stack[-1][1]))
    elif op == b'TJ' and stack and stack[-1][0] == 'a':
        for t, v in stack[-1][1]:
            if t == 's':
                st.show(_string_bytes(v))
            elif t == 'f':
                st.kern(v)


def parse_pdf(data, out, loc=None):
    if b'%PDF-' not in data[:1024]:
        raise Rejected('Kein PDF.')
    tail = data[-4096:]
    if re.search(rb'/Encrypt\s+\d+\s+\d+\s+R', data) or b'/Encrypt' in tail:
        raise Rejected('Verschlüsseltes PDF – wird nicht gelesen.')
    if any(a + b' ' in data or a + b'(' in data or a + b'<' in data or a + b'/' in data for a in ACTIVE):
        out.warn('PDF enthält aktive Inhalte (JavaScript, Aktionen oder eingebettete Dateien) – nicht ausgeführt.')
    objs = pdf_objects(data, out)
    pages = pdf_pages(objs, out)
    base = dict(loc or {})
    cache = {}
    for i, num in enumerate(pages, 1):
        try:
            text = content_text(_content_of(objs, num, out), page_fonts(objs, num, out, cache), out)
        except ValueError as exc:
            if isinstance(exc, Rejected):
                raise
            out.warn(f'Seite {i}: Inhalt beschädigt.')
            continue
        out.pages = max(out.pages, i)
        out.add(text, {**base, 'kind': 'pdf', 'page': i})
    if not pages or not out.segments:
        # Kein Seitenbaum (oder ohne Text): alle Inhaltsströme in Dateireihenfolge, ohne Seitenangabe
        found = False
        for head, raw in objs.values():
            if raw is None or b'/ObjStm' in head or b'/XRef' in head:
                continue
            try:
                dec = _decode_stream(head, raw, out)
            except ValueError as exc:
                if isinstance(exc, Rejected):
                    raise
                continue
            text = content_text(dec or b'', None, out)
            if text:
                found = True
                out.add(text, {**base, 'kind': 'pdf', 'page': None})
        if found and pages:
            out.warn('Seitenzuordnung nicht möglich – Text ohne Seitenangabe.')
        elif found:
            out.warn('Kein Seitenbaum gefunden – Text ohne Seitenangabe.')
    if not out.segments:
        out.warn('PDF ohne auslesbaren Text (z. B. Scan oder Schrift ohne ToUnicode-Tabelle) – bitte manuell prüfen.')


# ---------------------------------------------------------------- XML

def parse_xml(data, out, loc=None):
    import xml.etree.ElementTree as ET
    low = data.lower()
    if b'<!doctype' in low or b'<!entity' in low:
        raise Rejected('XML mit DTD/Entitäten wird abgewiesen (Schutz vor XXE und Entitäten-Bomben).')
    from xml.parsers import expat  # AP13: DTD auch in UTF-16 o. Ä. erkennen, wo die Bytesuche oben nichts findet

    def refuse(*_args):
        raise Rejected('XML mit DTD/Entitäten wird abgewiesen (Schutz vor XXE und Entitäten-Bomben).')
    probe = expat.ParserCreate()
    probe.StartDoctypeDeclHandler = probe.EntityDeclHandler = refuse
    try:
        probe.Parse(data, True)
    except expat.ExpatError:
        pass  # Formfehler meldet iterparse unten mit Grund
    base = dict(loc or {})
    count = 0
    stack, counters = [], [{}]
    try:
        for event, el in ET.iterparse(io.BytesIO(data), events=('start', 'end')):
            tag = el.tag.split('}', 1)[-1] if isinstance(el.tag, str) else str(el.tag)
            if event == 'start':
                count += 1
                if count > out.limits['max_xml_elements']:
                    out.warn('Elementgrenze erreicht – Rest nicht gelesen (Teilergebnis).')
                    break
                n = counters[-1].get(tag, 0) + 1
                counters[-1][tag] = n
                stack.append(f'{tag}[{n}]')
                counters.append({})
                path = '/' + '/'.join(stack)
                for k, v in el.attrib.items():
                    out.add(v, {**base, 'kind': 'xml', 'path': f'{path}/@{k.split("}", 1)[-1]}'})
            else:
                path = '/' + '/'.join(stack)
                if el.text and el.text.strip():
                    out.add(el.text, {**base, 'kind': 'xml', 'path': path})
                stack.pop()
                counters.pop()
                el.clear()
    except ET.ParseError as exc:
        raise Rejected(f'XML nicht lesbar ({exc}).') from exc


# ---------------------------------------------------------------- CSV / Text

def _text(data):
    for enc in ('utf-8-sig', 'cp1252'):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    return data.decode('utf-8', 'replace')


def parse_csv(data, out, loc=None):
    text = _text(data)
    sample = text[:20_000]
    counts = {d: sample.count(d) for d in (';', ',', '\t', '|')}
    delim = max(counts, key=counts.get) if any(counts.values()) else ','
    csv.field_size_limit(100_000)
    reader = csv.reader(io.StringIO(text), delimiter=delim)
    base = dict(loc or {})
    header = None
    try:
        for i, row in enumerate(reader, 1):
            if header is None:
                header = [h.strip() or f'Spalte {k + 1}' for k, h in enumerate(row[:out.limits['max_csv_columns']])]
                if len(row) > out.limits['max_csv_columns']:
                    out.warn(f'Mehr als {out.limits["max_csv_columns"]} Spalten – Rest nicht gelesen.')
                continue
            if i - 1 > out.limits['max_csv_rows']:
                out.warn(f'Mehr als {out.limits["max_csv_rows"]} Zeilen – Rest nicht gelesen (Teilergebnis).')
                break
            for k, value in enumerate(row[:len(header)]):
                out.add(value, {**base, 'kind': 'csv', 'row': i, 'column': header[k]})
    except csv.Error as exc:
        raise Rejected(f'CSV nicht lesbar ({exc}).') from exc


def parse_txt(data, out, loc=None):
    base = dict(loc or {})
    for i, line in enumerate(_text(data).splitlines(), 1):
        out.add(line, {**base, 'kind': 'text', 'line': i})


# ---------------------------------------------------------------- ZIP

BAD_NAME = re.compile(r'(^[/\\])|(^[A-Za-z]:)|(^|[/\\])\.\.([/\\]|$)|[\x00-\x1f]')


def safe_member(name):
    return bool(name) and not BAD_NAME.search(name) and len(name) <= 255


def parse_zip(data, out, loc=None):
    import zipfile
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise Rejected('ZIP nicht lesbar.') from exc
    infos = [i for i in zf.infolist() if not i.is_dir()]
    if len(infos) > out.limits['max_zip_members']:
        raise Rejected(f'ZIP mit mehr als {out.limits["max_zip_members"]} Einträgen – abgewiesen.')
    for info in infos:
        if not safe_member(info.filename):
            raise Rejected(f'ZIP-Eintrag mit unzulässigem Pfad („{info.filename[:80]}“) – Pfadmanipulation, abgewiesen.')
        if info.flag_bits & 0x1:
            raise Rejected('Verschlüsselter ZIP-Eintrag – wird nicht gelesen.')
    if sum(i.file_size for i in infos) > out.limits['max_decoded']:
        raise Rejected('ZIP entpackt zu groß – mögliche ZIP-Bombe.')
    for info in infos:
        if info.compress_size and info.file_size / info.compress_size > out.limits['max_zip_ratio']:
            raise Rejected(f'ZIP-Eintrag „{info.filename[:80]}“ mit auffälliger Packrate – mögliche ZIP-Bombe.')
        with zf.open(info) as fh:  # angegebene Größe kann lügen: gelesen wird nur bis zur Grenze
            content = fh.read(out.limits['max_stream'] + 1)
        if len(content) > out.limits['max_stream']:
            raise Rejected(f'ZIP-Eintrag „{info.filename[:80]}“ größer als angegeben oder erlaubt – abgewiesen.')
        out.spend(len(content))
        kind = detect(content, info.filename)
        if kind == 'zip':
            out.warn(f'ZIP im ZIP („{info.filename[:80]}“) – nicht gelesen.')
            continue
        member_loc = {**(loc or {}), 'member': info.filename}
        try:
            PARSERS[kind](content, out, member_loc)
        except Rejected as exc:
            out.warn(f'{info.filename[:80]}: {exc}')


PARSERS = {'pdf': parse_pdf, 'xml': parse_xml, 'csv': parse_csv, 'txt': parse_txt, 'zip': parse_zip}


def parse(data, kind=None, filename='', limits=None):
    """Bytes → {'kind', 'pages', 'segments': [{'text', 'loc'}], 'warnings'}. Wirft Rejected bei Angriff oder Grenze."""
    lim = {**LIMITS, **(limits or {})}
    if len(data) > lim['max_input']:
        raise Rejected(f'Dokument größer als {lim["max_input"] // 1_000_000} MB.')
    kind = kind or detect(data, filename)
    if kind not in PARSERS:
        raise Rejected(f'Dokumentart „{kind}“ wird nicht gelesen.')
    out = Out(lim)
    try:
        PARSERS[kind](data, out)
    except _Full:
        pass
    return {'kind': kind, 'pages': out.pages, 'segments': out.segments, 'warnings': out.warnings}


# ---------------------------------------------------------------- Kindprozess

def _sandbox(limits):
    """Im Kindprozess: Netz, neue Prozesse und Schreibzugriffe sperren; Speicher/CPU begrenzen, wo das System es erlaubt."""
    try:
        import resource
        mem = int(limits.get('max_memory') or 0)
        if mem:
            resource.setrlimit(resource.RLIMIT_AS, (mem, mem))
        cpu = int(limits.get('max_cpu') or 0)
        if cpu:
            resource.setrlimit(resource.RLIMIT_CPU, (cpu, cpu + 1))
    except (ImportError, ValueError, OSError):
        pass  # Windows: keine Speichergrenze über resource – Zeitgrenze und Größenbremsen gelten trotzdem
    import os
    write_flags = os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC
    blocked = ('socket.', 'subprocess.', 'os.system', 'os.exec', 'os.spawn', 'os.posix_spawn', 'os.fork', 'os.forkpty', 'os.kill',
               'os.remove', 'os.unlink', 'os.rename', 'os.replace', 'os.rmdir', 'os.mkdir', 'os.chmod', 'os.chown', 'os.truncate',
               'os.symlink', 'os.link', 'shutil.', 'ctypes.', 'urllib.', 'http.', 'webbrowser.', 'winreg.', 'msvcrt.', '_winapi.',
               'sqlite3.')  # Netzprotokolle (Mail, FTP …) laufen alle über „socket.“ und sind damit gesperrt

    def hook(event, args):
        if event.startswith(blocked):
            raise PermissionError(f'Im Dokument-Parser gesperrt: {event}')
        if event == 'open' and len(args) >= 3:
            mode, flags = args[1], args[2] or 0
            if (isinstance(mode, str) and any(c in mode for c in 'wax+')) or (isinstance(flags, int) and flags & write_flags):
                raise PermissionError('Im Dokument-Parser gesperrt: Datei schreiben')

    sys.addaudithook(hook)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    try:
        opts = json.loads(argv[0]) if argv else {}
    except ValueError:
        opts = {}
    limits = {**LIMITS, **(opts.get('limits') or {})}
    data = sys.stdin.buffer.read(limits['max_input'] + 1)
    _sandbox(limits)
    try:
        result = {'ok': True, **parse(data, opts.get('kind'), opts.get('filename', ''), limits)}
    except Rejected as exc:
        result = {'ok': False, 'error': str(exc), 'reason': 'rejected'}
    except MemoryError:
        result = {'ok': False, 'error': 'Speichergrenze des Dokument-Parsers erreicht – abgewiesen.', 'reason': 'memory'}
    except RecursionError:
        result = {'ok': False, 'error': 'Dokument zu tief verschachtelt – abgewiesen.', 'reason': 'rejected'}
    except Exception as exc:  # noqa: BLE001 – jeder andere Fehler: unlesbar, kein Absturz des Hauptprogramms
        result = {'ok': False, 'error': f'Dokument nicht lesbar ({exc.__class__.__name__}).', 'reason': 'error'}
    sys.stdout.write(json.dumps(result, ensure_ascii=True))
    sys.stdout.flush()
    return 0


if __name__ == '__main__':
    sys.exit(main())
