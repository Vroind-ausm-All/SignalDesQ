"""AP05 (D0/D1): OpenStreetMap-Bestand zählen, einlesen und messen – synthetisch immer, Deutschland auf Anweisung des Eigentümers.

python tools/osm_d0.py synth <ziel.osm.pbf> [anzahl]                       erfundener Auszug (keine echten Firmen, keine Personen)
python tools/osm_d0.py bench [anzahl] [--out docs/bench/d0-osm.json]        Messung am synthetischen Auszug (Abschnitt „synthetisch“)
python tools/osm_d0.py deutschland <germany-latest.osm.pbf> --db <datei> [--max-mb 2000] [--out docs/bench/d0-osm.json]
                                                                            Zählen und Einlesen des echten Auszugs (Abschnitt „deutschland“)

Der echte Auszug wird nicht von diesem Werkzeug geladen: Ein Mensch lädt ihn von download.geofabrik.de und gibt den Pfad an.
Ergebnisse enthalten nur Zahlen (Anzahl, Sekunden, MB) – keine Namen, Adressen oder Kontaktwege. Anleitung:
docs/OPENSTREETMAP_LOKAL.md, Abschnitt „Ganz Deutschland“.
"""
import json
import platform
import random
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from sales_tool import __version__  # noqa: E402
from sales_tool import gemeinden as gm  # noqa: E402

OUT = ROOT / 'docs' / 'bench' / 'd0-osm.json'
WORDS = ['Nord', 'Süd', 'Kabel', 'Werk', 'Licht', 'Stahl', 'Holz', 'Bau', 'Daten', 'Technik', 'Präzision', 'Feder', 'Glas', 'Logistik',
         'Druck', 'Medien', 'Energie', 'Wasser', 'Garten', 'Maschinen', 'Elektro', 'Kälte', 'Sonne', 'Dach', 'Farbe']
FORMS = ['GmbH', 'GmbH & Co. KG', 'AG', 'UG (haftungsbeschränkt)', 'e.K.', 'KG']
KINDS = [('craft', 'electrician'), ('craft', 'carpenter'), ('craft', 'plumber'), ('shop', 'bakery'), ('shop', 'car_repair'), ('office', 'company'),
         ('office', 'it'), ('amenity', 'restaurant'), ('healthcare', 'dentist'), ('industrial', 'factory')]


# ---------------------------------------------------------------- PBF schreiben (nur was der Leser braucht)

def _vi(n):
    out = bytearray()
    while True:
        b = n & 0x7F
        n >>= 7
        if n:
            out.append(b | 0x80)
        else:
            out.append(b)
            return bytes(out)


def _len(num, payload):
    return _vi(num << 3 | 2) + _vi(len(payload)) + payload


def _int(num, v):
    return _vi(num << 3) + _vi(v)


def _zz(v):
    return v * 2 if v >= 0 else -v * 2 - 1


def _packed(num, vals):
    return _len(num, b''.join(_vi(v) for v in vals))


def _blob(btype, data):
    blob = _int(2, len(data)) + _len(3, zlib.compress(data, 6))
    head = _len(1, btype.encode('ascii')) + _int(3, len(blob))
    return struct.pack('>I', len(head)) + head + blob


def _block(nodes, ways):
    """PrimitiveBlock: Knoten als DenseNodes, Wege einzeln; Koordinaten in 100 Nanograd (granularity 100)."""
    table, index = [b''], {}

    def s(text):
        if text not in index:
            index[text] = len(table)
            table.append(text.encode('utf-8'))
        return index[text]
    ids, lats, lons, kv = [], [], [], []
    pid = plat = plon = 0
    for nid, lat, lon, tags in nodes:
        la, lo = round(lat * 1e7), round(lon * 1e7)
        ids.append(_zz(nid - pid))
        lats.append(_zz(la - plat))
        lons.append(_zz(lo - plon))
        pid, plat, plon = nid, la, lo
        for k, v in tags.items():
            kv += [s(k), s(v)]
        kv.append(0)
    groups = b''
    if nodes:
        groups += _len(2, _len(2, _packed(1, ids) + _packed(8, lats) + _packed(9, lons) + _packed(10, kv)))
    if ways:
        body = b''
        for wid, tags, refs in ways:
            deltas, prev = [], 0
            for r in refs:
                deltas.append(_zz(r - prev))
                prev = r
            body += _len(3, _int(1, wid) + _packed(2, [s(k) for k in tags]) + _packed(3, [s(v) for v in tags.values()]) + _packed(8, deltas))
        groups += _len(2, body)
    return _len(1, b''.join(_len(1, t) for t in table)) + groups + _int(17, 100)


def write_pbf(path, nodes, ways=(), per_block=8000):
    """Schreibt Knoten (id, lat, lon, tags) und Wege (id, tags, [knoten…]) als .osm.pbf mit zlib-Blöcken."""
    path = Path(path)
    with open(path, 'wb') as f:
        f.write(_blob('OSMHeader', _len(4, b'OsmSchema-V0.6') + _len(4, b'DenseNodes')))
        nodes = sorted(nodes, key=lambda n: n[0])
        for i in range(0, len(nodes), per_block):
            f.write(_blob('OSMData', _block(nodes[i:i + per_block], [])))
        ways = sorted(ways, key=lambda w: w[0])
        for i in range(0, len(ways), per_block):
            f.write(_blob('OSMData', _block([], ways[i:i + per_block])))
    return path


# ---------------------------------------------------------------- erfundener Auszug

def synthetic(n, seed=5):
    """Erfundene Betriebe an echten Ortsmitten des Ortsverzeichnisses (nur Lage und PLZ, keine echten Firmen).
    Mischung: Knoten mit PLZ, ohne PLZ, Gebäudeumrisse, Ausland, Spielplätze (kein Betrieb), Namenloses, Knoten ohne Merkmale."""
    rnd = random.Random(seed)
    places = [g for g in gm.load() if g['plz']]
    if not places:
        raise SystemExit('Ortsverzeichnis fehlt (sales_tool/data/gemeinden_de.json).')
    nodes, ways = [], []
    nid, wid = 1, 1
    for i in range(n):
        g = rnd.choice(places)
        lat, lon = g['lat'] + rnd.uniform(-0.01, 0.01), g['lon'] + rnd.uniform(-0.01, 0.01)
        key, val = rnd.choice(KINDS)
        name = f'{rnd.choice(WORDS)}{rnd.choice(WORDS).lower()} {i}'
        if rnd.random() < 0.3:
            name += ' ' + rnd.choice(FORMS)
        tags = {'name': name, key: val}
        r = rnd.random()
        if r < 0.75 or 0.85 <= r < 0.9:
            tags['addr:postcode'] = f"{g['plz'][0][0]:05d}"
            tags['addr:city'] = g['name']
        if rnd.random() < 0.25:
            tags['website'] = f'https://betrieb-{i}.example'
        if 0.95 <= r < 0.97:
            tags = {'name': f'Spielplatz {i}', 'leisure': 'playground'}
        elif 0.97 <= r < 0.99:
            tags = {key: val}
        elif r >= 0.99:
            tags.update({'addr:country': 'AT', 'addr:postcode': '6020'})
        if 0.85 <= r < 0.95:  # Gebäudeumriss: Lage über den ersten (unbenannten) Knoten
            nodes.append((nid, lat, lon, {}))
            ways.append((wid, tags, [nid, nid + 1]))
            nodes.append((nid + 1, lat + 0.0001, lon, {}))
            nid, wid = nid + 2, wid + 1
        else:
            nodes.append((nid, lat, lon, tags))
            nid += 1
        if rnd.random() < 0.5:  # Knoten ohne Merkmale (wie Wegpunkte im echten Auszug)
            nodes.append((nid, lat, lon, {}))
            nid += 1
    return nodes, ways


# ---------------------------------------------------------------- Messung

def _peak_mb():
    """Spitzenwert des Arbeitsspeichers dieses Prozesses. Linux: VmHWM (gilt erst ab dem Programmstart; ru_maxrss enthielte nach
    fork/exec auch den Speicher des aufrufenden Prozesses). Unter Windows der Spitzenarbeitssatz."""
    if sys.platform == 'win32':
        from sales_tool.research.osm_local import _windows_rss_mb
        peak = _windows_rss_mb(peak=True)
        return round(peak, 1) if peak is not None else None
    try:
        for line in Path('/proc/self/status').read_text(encoding='ascii').splitlines():
            if line.startswith('VmHWM:'):
                return round(int(line.split()[1]) / 1024, 1)
    except (OSError, ValueError, IndexError):
        pass
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(peak / (2 ** 20 if sys.platform == 'darwin' else 1024), 1)
    except ImportError:  # Windows: kein resource-Modul
        return None


def _measure(argv):
    """Läuft in einem eigenen Prozess, damit der Spitzenwert des Arbeitsspeichers nur diesen Schritt zeigt."""
    from sales_tool.model import connect
    from sales_tool.research import osm_local as ol
    step, pbf = argv[0], argv[1]
    t = time.perf_counter()
    if step == 'count':
        res = ol.count_pbf(pbf)
    else:
        db, max_mb = argv[2], int(argv[3])
        with connect(db) as conn:
            ol.init_osm_local(conn)
            res = ol.import_file(conn, pbf, Path(pbf).name, max_mb=max_mb or None, resume=True)
            conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    res['wall_s'] = round(time.perf_counter() - t, 2)
    res['peak_rss_mb'] = _peak_mb()
    # Die Pipe zwischen Messprozess und Aufrufer kann unter Windows verschiedene Codepages nutzen.
    print(json.dumps(res, ensure_ascii=True))


def _run(*args):
    proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), '_measure', *map(str, args)], capture_output=True, text=True, check=False)
    if proc.returncode:
        raise SystemExit(proc.stderr[-2000:])
    return json.loads(proc.stdout.strip().splitlines()[-1])


def _import_profile(pbf, db):
    imp = _run('import', pbf, db, 0)
    return {'status': imp['status'], 'betriebe': imp['places'], 'elemente_benannt': imp['elements'], 'umrisse_verortet': imp['ways_located'],
            'plz_geschaetzt': imp['postcodes_guessed'], 'sekunden': imp['wall_s'], 'spitzen_ram_mb': imp['peak_rss_mb'],
            'db_mb': round(Path(db).stat().st_size / 1e6, 1)}


def _write(section, data, out):
    out = Path(out)
    doc = json.loads(out.read_text(encoding='utf-8')) if out.exists() else {}
    doc.setdefault('titel', 'D0/D1 (AP05): OpenStreetMap-Bestand Deutschland – Zählung und Leistungsprofil')
    doc.setdefault('deutschland', {'status': 'nicht gemessen', 'je_bundesland': None,
                                   'grund': 'Für den Deutschland-Auszug von download.geofabrik.de liegt in dieser Ergebnisdatei noch keine Messung vor.',
                                   'anleitung': 'python tools/osm_d0.py deutschland germany-latest.osm.pbf --db <signaldesk.sqlite3> --max-mb 2000 '
                                                '(Schritte: docs/OPENSTREETMAP_LOKAL.md, Abschnitt „Ganz Deutschland“)'})
    doc[section] = data
    out.write_text(json.dumps(doc, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    return out


def _meta():
    return {'version': __version__, 'datum': time.strftime('%Y-%m-%d'), 'python': platform.python_version(),
            'system': f'{platform.system()} {platform.machine()}'}


def bench(n=200000, out=OUT):
    from sales_tool.model import connect, init_db
    with tempfile.TemporaryDirectory() as tmp:
        pbf = write_pbf(Path(tmp) / 'synthetisch.osm.pbf', *synthetic(n))
        count = _run('count', pbf)
        db = Path(tmp) / 'b.sqlite3'
        with connect(db) as conn:
            init_db(conn)
        profile = _import_profile(pbf, db)
        db2 = Path(tmp) / 'c.sqlite3'  # Speichergrenze: 1 MB greift beim ersten Block, danach ohne Grenze fortsetzen
        with connect(db2) as conn:
            init_db(conn)
        first = _run('import', pbf, db2, 1)
        second = _run('import', pbf, db2, 0)
        data = {**_meta(), 'hinweis': 'Erfundener Auszug (tools/osm_d0.py synth), keine Messung an echten Daten. Die Zahlen je Bundesland zeigen '
                                      'nur, dass die Zählung funktioniert; sie sagen nichts über OpenStreetMap in Deutschland.',
                'befehl': f'python tools/osm_d0.py bench {n}', 'datei_mb': round(Path(pbf).stat().st_size / 1e6, 1), 'erfundene_betriebe': n,
                'zaehlung': {k: count[k] for k in ('gesamt', 'je_bundesland', 'zuordnung', 'elemente_benannt')} | {
                    'sekunden': count['wall_s'], 'spitzen_ram_mb': count['peak_rss_mb']},
                'einlesen': profile,
                'speichergrenze': {'grenze_mb': 1, 'zweck': 'Grenze absichtlich unter dem Grundbedarf: greift nach dem ersten Block; '
                                                             'die Fortsetzung läuft ohne Grenze zu Ende', 'erster_lauf': first['status'], 'gespeichert_bis_byte': first['offset'], 'datei_bytes': first['size'],
                                   'fortsetzung': second['status'], 'fortgesetzt_ab_byte': second['resumed_from'], 'betriebe': second['places'],
                                   'gleich_wie_ohne_grenze': second['places'] == profile['betriebe']}}
    return _write('synthetisch', data, out)


def deutschland(pbf, db, max_mb=0, out=OUT):
    """Echter Auszug: zählen (eigener Prozess), dann einlesen (eigener Prozess, fortsetzbar). Nur Zahlen in die Ergebnisdatei."""
    if not Path(db).is_file():
        raise SystemExit('SignalDesk-Datenbank nicht gefunden – SignalDesk einmal starten oder den Pfad prüfen.')
    count = _run('count', pbf)
    imp = _run('import', pbf, db, max_mb)
    data = {**_meta(), 'status': 'gemessen' if imp['status'] == 'fertig' else f"teilweise ({imp['status']})",
            'datei': count['datei'], 'datei_mb': round(count['bytes'] / 1e6, 1),
            'zaehlung': {k: count[k] for k in ('gesamt', 'je_bundesland', 'zuordnung', 'elemente_benannt')} | {
                'sekunden': count['wall_s'], 'spitzen_ram_mb': count['peak_rss_mb']},
            'einlesen': {'status': imp['status'], 'betriebe': imp['places'], 'sekunden_gesamt': imp['seconds'], 'sekunden_dieser_lauf': imp['wall_s'],
                         'spitzen_ram_mb': imp['peak_rss_mb'], 'grenze_mb': max_mb or None, 'fortgesetzt_ab_byte': imp['resumed_from'],
                         'db_mb': round(Path(db).stat().st_size / 1e6, 1), 'meldung': imp['error']}}
    return _write('deutschland', data, out)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print(__doc__)
        return 2
    cmd, rest = argv[0], argv[1:]
    if cmd == '_measure':
        _measure(rest)
        return 0
    if cmd == 'synth':
        n = int(rest[1]) if len(rest) > 1 else 10000
        print(write_pbf(rest[0], *synthetic(n)))
        return 0
    opt = {k: rest[rest.index(k) + 1] for k in ('--out', '--db', '--max-mb') if k in rest}
    pos = [a for i, a in enumerate(rest) if not a.startswith('--') and (i == 0 or not rest[i - 1].startswith('--'))]
    if cmd == 'bench':
        print(bench(int(pos[0]) if pos else 200000, opt.get('--out', OUT)))
        return 0
    if cmd == 'deutschland':
        if not pos or '--db' not in opt:
            print(__doc__)
            return 2
        print(deutschland(pos[0], opt['--db'], int(opt.get('--max-mb', 0)), opt.get('--out', OUT)))
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    raise SystemExit(main())
