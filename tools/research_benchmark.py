"""Recherche-Benchmark (SDQ-006) – Referenzliste prüfen, Lauf exportieren, auswerten.

python tools/research_benchmark.py validate REFERENZ.json
python tools/research_benchmark.py import-table referenzliste.xlsx|.csv --out REFERENZ.json [--suche q1="Steuerberater 70173–70199"] [--vollstaendig q1]
python tools/research_benchmark.py export-run --db signaldesk.sqlite3 --query q1 [--since 2026-11-20] --out lauf.json
python tools/research_benchmark.py evaluate REFERENZ.json LAUF.json [--out ergebnis.json] [--md ergebnis.md]
python tools/research_benchmark.py measure ~/referenz/liste.xlsx --db signaldesk.sqlite3 [--menge abstimmung|test|alle]
    [--seed 2026] [--lokal ~/referenz/messung] [--out bericht.json] [--md bericht.md]
python tools/research_benchmark.py stichprobe --db signaldesk.sqlite3 [--out stichprobe.json] [--md stichprobe.md]
    (AP08: Präzision aus den von Hand geprüften Stichproben der Impressum-Funde und Kosten je geprüftem Kontakt – nur Zahlen)

Format und Messgrößen: docs/RECHERCHE_BENCHMARK.md, Anleitung zum Füllen der Liste: docs/REFERENZLISTE_ANLEITUNG.md. Vorlage für eine Referenzliste: docs/bench/research/vorlage-referenz.json.
Das Werkzeug ruft nichts im Netz ab und erzeugt keine Referenzdaten – die Referenzliste prüfen Menschen.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sales_tool import __version__  # noqa: E402
from sales_tool.research import benchmark as bm  # noqa: E402


def _load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def _write(path, text):
    Path(path).write_text(text, encoding='utf-8')
    print('geschrieben:', path)


XLSX_LIMITS = {'max_bytes': 20_000_000, 'max_member': 50_000_000, 'max_ratio': 100, 'max_rows': 20_000, 'max_cols': 200}
_NS = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
_REL = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'


def _xlsx_member(zf, name):
    """Ein Eintrag der XLSX-Datei – mit den Schutzregeln des Dokumentlesers (Pfad, Packrate, Größe, keine DTD/Entitäten)."""
    from sales_tool.docparse import safe_member
    try:
        info = zf.getinfo(name)
    except KeyError:
        return None
    if not safe_member(info.filename) or info.flag_bits & 0x1:
        raise ValueError(f'XLSX-Eintrag „{name}“ unzulässig.')
    if info.file_size > XLSX_LIMITS['max_member'] or (
            info.compress_size and info.file_size / info.compress_size > XLSX_LIMITS['max_ratio']):
        raise ValueError(f'XLSX-Eintrag „{name}“ zu groß oder auffällige Packrate – mögliche ZIP-Bombe.')
    with zf.open(info) as fh:  # angegebene Größe kann lügen: gelesen wird nur bis zur Grenze
        data = fh.read(XLSX_LIMITS['max_member'] + 1)
    if len(data) > XLSX_LIMITS['max_member']:
        raise ValueError(f'XLSX-Eintrag „{name}“ größer als angegeben – abgewiesen.')
    low = data.lower()
    if b'<!doctype' in low or b'<!entity' in low:
        raise ValueError('XLSX mit DTD/Entitäten wird abgewiesen (Schutz vor XXE und Entitäten-Bomben).')
    import xml.etree.ElementTree as ET
    try:
        return ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f'XLSX-Eintrag „{name}“ nicht lesbar ({exc}).') from exc


def _col_index(ref):
    n = 0
    for ch in ref:
        if not ch.isalpha():
            break
        n = n * 26 + ord(ch.upper()) - 64
    return n - 1


def read_xlsx(path):
    """Erstes Blatt einer XLSX-Datei als Zeilen (Text) – nur Standardbibliothek (zipfile + xml), keine Formeln, keine Makros."""
    import zipfile
    path = Path(path)
    if path.stat().st_size > XLSX_LIMITS['max_bytes']:
        raise ValueError('XLSX-Datei größer als 20 MB.')
    try:
        zf = zipfile.ZipFile(path)
    except zipfile.BadZipFile as exc:
        raise ValueError('Keine gültige XLSX-Datei.') from exc
    with zf:
        shared = []
        sst = _xlsx_member(zf, 'xl/sharedStrings.xml')
        for si in (sst if sst is not None else []):
            shared.append(''.join(t.text or '' for t in si.iter(_NS + 't')))
        sheet = 'xl/worksheets/sheet1.xml'
        wb, rels = _xlsx_member(zf, 'xl/workbook.xml'), _xlsx_member(zf, 'xl/_rels/workbook.xml.rels')
        first = next(iter(wb.iter(_NS + 'sheet')), None) if wb is not None else None
        if first is not None and rels is not None:
            target = next((r.get('Target') for r in rels if r.get('Id') == first.get(_REL)), '')
            if target:
                sheet = target.lstrip('/') if target.startswith('/') else 'xl/' + target
        root = _xlsx_member(zf, sheet)
        if root is None:
            raise ValueError('XLSX ohne Tabellenblatt.')
        rows = []
        for row in root.iter(_NS + 'row'):
            if len(rows) >= XLSX_LIMITS['max_rows']:
                raise ValueError(f'Mehr als {XLSX_LIMITS["max_rows"]} Zeilen.')
            idx = int(row.get('r') or len(rows) + 1) - 1
            while len(rows) < idx:
                rows.append([])
            cells = []
            for c in row.iter(_NS + 'c'):
                col = _col_index(c.get('r') or '') if c.get('r') else len(cells)
                if not 0 <= col < XLSX_LIMITS['max_cols']:
                    raise ValueError(f'Mehr als {XLSX_LIMITS["max_cols"]} Spalten.')
                kind, v = c.get('t'), c.find(_NS + 'v')
                if kind == 'inlineStr':
                    text = ''.join(t.text or '' for t in c.iter(_NS + 't'))
                elif v is None or v.text is None:
                    text = ''
                elif kind == 's':
                    i = int(v.text)
                    text = shared[i] if 0 <= i < len(shared) else ''
                else:
                    text = v.text
                    if kind in (None, 'n') and text.endswith('.0'):
                        text = text[:-2]
                cells += [''] * (col - len(cells)) + [text]
            rows.append(cells)
    return rows


def _table_rows(path):
    """Zeilen der Tabelle: erstes Blatt einer xlsx-Datei oder CSV mit ; oder ,."""
    path = Path(path)
    if path.suffix.lower() == '.xlsx':
        return read_xlsx(path)
    import csv
    text = path.read_text(encoding='utf-8-sig')
    lines = text.splitlines()
    delimiter = ';' if lines and ';' in lines[0] else ','  # Excel speichert in Deutschland mit Semikolon
    return list(csv.reader(lines, delimiter=delimiter))


def in_repo(path):
    """Liegt der Pfad im Repository? Echte Referenzlisten und Fehlklassifikationen gehören nicht hinein (Regel 10)."""
    try:
        Path(path).resolve().relative_to(ROOT)
        return True
    except ValueError:
        return False


def _queries_from_args(args):
    queries = {}
    for item in args.suche:
        qid, _, text = item.partition('=')
        queries.setdefault(qid.strip(), {})['description'] = text.strip()
    for item in args.methode:
        qid, _, text = item.partition('=')
        queries.setdefault(qid.strip(), {})['method'] = text.strip()
    for qid in args.vollstaendig:
        queries.setdefault(qid.strip(), {})['complete'] = True
    return queries


def _read_reference(path, args):
    """Referenz aus .json oder Tabelle (.xlsx/.csv). Echte Listen nur von außerhalb des Repositorys."""
    path = Path(path)
    if path.suffix.lower() == '.json':
        ref = _load(path)
        if args.synthetisch:
            ref['synthetic'] = True
    else:
        ref = bm.reference_from_table(_table_rows(path), _queries_from_args(args), name=path.stem)
        ref['synthetic'] = bool(args.synthetisch)
    if in_repo(path) and not ref.get('synthetic'):
        raise ValueError(f'{path} liegt im Repository – echte Referenzlisten bitte außerhalb ablegen '
                         '(erfundene Testlisten mit --synthetisch kennzeichnen).')
    return ref


def _table_options(p):
    p.add_argument('--pilotpruefung', action='store_true', help='Für den Pilot zusätzlich Stichprobe, Schichten und zwei Prüfkürzel kontrollieren')
    p.add_argument('--suche', action='append', default=[], metavar='ID=BESCHREIBUNG')
    p.add_argument('--vollstaendig', action='append', default=[], metavar='ID', help='Suche ist abschließend erfasst')
    p.add_argument('--methode', action='append', default=[], metavar='ID=TEXT', help='Quellen, Stichtag, Prüfende')
    p.add_argument('--synthetisch', action='store_true', help='erfundene Testliste (darf im Repository liegen, Bericht sagt es)')


def measure(args):
    """AP04: Referenzliste + SignalDesk-Datenbank → Kennzahlen einer Menge; Bericht nur mit Zahlen, Fehlerliste nur lokal."""
    ref = _read_reference(args.liste, args)
    errs = bm.validate_reference(ref, pilot=args.pilotpruefung)
    if errs:
        for err in errs:
            print('FEHLER:', err)
        return 1
    local = Path(args.lokal) if args.lokal else Path(args.liste).resolve().parent / 'signaldesk-messung'
    if in_repo(local):  # auch bei erfundenen Listen: die Fehlerliste gehört nie ins Repository
        print(f'FEHLER: {local} liegt im Repository – Fehlklassifikationen enthalten Namen und bleiben lokal (--lokal).')
        return 1
    pooled = bm.pool_reference(ref, args.nur_suche)
    split = bm.split_reference(pooled, args.seed)
    keys = {k for k, v in split.items() if args.menge == 'alle' or v == args.menge}
    strata = {}
    for c in pooled['queries'][0]['companies']:
        if c['ref_id'] in keys:
            strata[bm.stratum(c)] = strata.get(bm.stratum(c), 0) + 1
    run = bm.export_run(args.db, 'alle', system=f'SignalDesk {__version__}', since=args.since, persons=True)
    sub_ref, sub_run = bm.select_split(pooled, run, keys)
    res = bm.evaluate(sub_ref, sub_run)
    pub = bm.public_summary(res, args.menge, args.seed, strata)
    pub['stichprobe'] = sample_report(args.db)  # AP08: Präzision aus der Stichprobe der Impressum-Funde fließt mit ein
    local.mkdir(parents=True, exist_ok=True)
    from sales_tool.exports import csv_text as _csv  # Schutz vor Formel-Injection beim Öffnen (AP12, F11)
    rows = [[args.menge] + r for r in bm.misclassifications(res, sub_ref, sub_run)]
    (local / f'fehlklassifikationen-{args.menge}.csv').write_text(
        _csv(rows, ['Menge', 'Ref-Nr', 'Firma (Referenz)', 'Kandidat', 'Firma (SignalDesk)', 'Fehler', 'Person (Rolle)']),
        encoding='utf-8')
    print(len(rows), 'Fehlklassifikationen lokal:', local / f'fehlklassifikationen-{args.menge}.csv')
    if args.out:
        _write(args.out, json.dumps(pub, ensure_ascii=False, indent=1))
    if args.md:
        _write(args.md, bm.summary_markdown(pub))
    if not args.out and not args.md:
        print(bm.summary_markdown(pub))
    return 0


def sample_report(db):
    """AP08: Stichproben und Kennzahl aus einer SignalDesk-Datenbank – nur Zahlen, keine Namen."""
    import contextlib
    from sales_tool import impressum_stichprobe as st
    from sales_tool.model import connect
    with contextlib.closing(connect(db)) as conn:
        try:
            return {'praezision': st.summary(conn), 'kennzahl': st.kennzahl(conn, mit_prozessspeicher=False)}
        except Exception as exc:  # noqa: BLE001 – ältere Datenbank ohne Stichprobentabellen
            return {'fehler': f'nicht auswertbar ({exc.__class__.__name__}) – Datenbank mit SignalDesk ab 2.0.0-dev93 öffnen'}


def sample_markdown(rep):
    if 'fehler' in rep:
        return f'Stichprobe: {rep["fehler"]}\n'
    lines = ['# Stichprobe der Impressum-Funde und Kosten je geprüftem Kontakt', '', '| Art | richtig | beurteilt | Präzision | 95-%-Bereich |',
             '|---|---|---|---|---|']
    for art, m in rep['praezision'].items():
        p = m['praezision']
        value = '–' if p['value'] is None else f"{p['value']:.1%}"
        band = '–' if not p['ci95'] else f"{p['ci95'][0]:.0%}–{p['ci95'][1]:.0%}"
        lines.append(f"| {art} | {p['k']} | {p['n']} | {value} | {band} |")
    k = rep['kennzahl']
    lines += ['', f"Zähler: {k['zaehler']}", f"Nenner: {k['nenner']}", f"Je geprüftem Kontakt: {k['je_kontakt'] or 'noch nicht berechenbar'}", '']
    return '\n'.join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    v = sub.add_parser('validate', help='Referenzliste prüfen')
    v.add_argument('reference')
    t = sub.add_parser('import-table', help='ausgefüllte Tabellenvorlage (xlsx oder csv) in eine Referenzliste umwandeln')
    t.add_argument('table')
    t.add_argument('--out', required=True)
    _table_options(t)
    x = sub.add_parser('export-run', help='Firmen einer SignalDesk-Datenbank als Lauf-Datei')
    x.add_argument('--db', required=True)
    x.add_argument('--query', required=True, help='id der Suche in der Referenzliste')
    x.add_argument('--since', default='', help='nur Firmen, die ab diesem Datum angelegt wurden (JJJJ-MM-TT)')
    x.add_argument('--out', required=True)
    e = sub.add_parser('evaluate', help='Lauf gegen Referenzliste auswerten')
    e.add_argument('reference')
    e.add_argument('run')
    e.add_argument('--out', help='Ergebnis als JSON')
    e.add_argument('--md', help='Ergebnis als Markdown')
    m = sub.add_parser('measure', help='AP04: Referenzliste (xlsx/csv/json) gegen eine SignalDesk-Datenbank – alle Kennzahlen')
    m.add_argument('liste')
    m.add_argument('--db', required=True)
    m.add_argument('--menge', default='abstimmung', choices=('abstimmung', 'test', 'alle'))
    m.add_argument('--seed', type=int, default=bm.DEFAULT_SEED)
    m.add_argument('--nur-suche', default='', metavar='ID', help='nur diese Suche der Liste auswerten')
    m.add_argument('--since', default='', help='nur Firmen, die ab diesem Datum angelegt wurden (JJJJ-MM-TT)')
    m.add_argument('--lokal', help='Ordner AUSSERHALB des Repositorys für die Fehlklassifikationen (Standard: neben der Liste)')
    m.add_argument('--out', help='Bericht (nur Zahlen) als JSON')
    m.add_argument('--md', help='Bericht (nur Zahlen) als Markdown')
    _table_options(m)
    s = sub.add_parser('stichprobe', help='AP08: Präzision aus Stichproben und Kosten je geprüftem Kontakt aus einer SignalDesk-Datenbank')
    s.add_argument('--db', required=True)
    s.add_argument('--out', help='als JSON')
    s.add_argument('--md', help='als Markdown')
    args = ap.parse_args(argv)

    if args.cmd == 'stichprobe':
        rep = sample_report(args.db)
        if args.out:
            _write(args.out, json.dumps(rep, ensure_ascii=False, indent=1))
        if args.md:
            _write(args.md, sample_markdown(rep))
        if not args.out and not args.md:
            print(sample_markdown(rep))
        return 1 if 'fehler' in rep else 0

    if args.cmd == 'measure':
        try:
            return measure(args)
        except ValueError as exc:
            print('FEHLER:', exc)
            return 1

    if args.cmd == 'validate':
        errs = bm.validate_reference(_load(args.reference))
        for err in errs:
            print('FEHLER:', err)
        print('Referenzliste in Ordnung.' if not errs else f'{len(errs)} Fehler.')
        return 1 if errs else 0
    if args.cmd == 'import-table':
        for path in (args.table, args.out):
            if in_repo(path) and not args.synthetisch:
                print(f'FEHLER: {path} liegt im Repository – echte Referenzlisten bitte außerhalb ablegen.')
                return 1
        queries = _queries_from_args(args)
        try:
            ref = bm.reference_from_table(_table_rows(args.table), queries, name=Path(args.table).stem)
            ref['synthetic'] = bool(args.synthetisch)
        except ValueError as exc:
            print('FEHLER:', exc)
            return 1
        errs = bm.validate_reference(ref, pilot=args.pilotpruefung)
        if not errs:  # eine fehlerhafte Liste wird nicht geschrieben (sonst würde sie später versehentlich ausgewertet)
            _write(args.out, json.dumps(ref, ensure_ascii=False, indent=1))
        for err in errs:
            print('FEHLER:', err)
        print(sum(len(q['companies']) for q in ref['queries']), 'Firmen in', len(ref['queries']), 'Suche(n).',
              'Referenzliste in Ordnung.' if not errs else f'{len(errs)} Fehler – Tabelle korrigieren und erneut umwandeln.')
        return 1 if errs else 0
    if args.cmd == 'export-run':
        run = bm.export_run(args.db, args.query, system=f'SignalDesk {__version__}', since=args.since)
        _write(args.out, json.dumps(run, ensure_ascii=False, indent=1))
        print(len(run['queries'][0]['candidates']), 'Firmen exportiert (nur Firmendaten, keine Personen).')
        return 0
    try:
        res = bm.evaluate(_load(args.reference), _load(args.run))
    except ValueError as exc:
        print('FEHLER:', exc)
        return 1
    md = bm.report_markdown(res)
    if args.out:
        _write(args.out, json.dumps(res, ensure_ascii=False, indent=1))
    if args.md:
        _write(args.md, md)
    if not args.out and not args.md:
        print(md)
    return 0


if __name__ == '__main__':
    sys.exit(main())
