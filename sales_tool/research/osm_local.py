"""OpenStreetMap ohne öffentliche Server (2.0.0-dev7): Betriebe aus einer selbst geladenen Datei.

Praxistest 70191: Die öffentlichen Overpass-Server waren bei jedem Versuch überlastet oder nicht erreichbar. Deshalb:

1. Lokaler Auszug (.osm.pbf, z. B. von download.geofabrik.de): einmal laden, einmal einlesen, danach offline suchen.
2. Handexport aus Overpass Turbo (.json / .geojson): Abfrage im Browser ausführen, Ergebnis speichern, hier einlesen.

Gelesen wird ohne Zusatzpaket (PBF ist Protobuf + zlib; beides lässt sich mit der Standardbibliothek lesen).
Gespeichert werden nur benannte Betriebe mit Firmenmerkmal – keine Personen, keine Wohnadressen.
Lizenz der Daten: © OpenStreetMap-Mitwirkende, ODbL 1.0 – die Quelle wird bei jeder Übernahme genannt.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
import struct
import zlib
from pathlib import Path

from .. import gemeinden as gm
from .. import industries as ind

BUSINESS_KEYS = ('craft', 'office', 'shop', 'amenity', 'healthcare', 'industrial', 'tourism', 'leisure')
# benannte Orte, die keine Betriebe sind
SKIP = {'amenity': {'parking', 'parking_space', 'parking_entrance', 'bench', 'shelter', 'toilets', 'drinking_water', 'fountain', 'place_of_worship',
                    'school', 'kindergarten', 'university', 'college', 'library', 'townhall', 'police', 'fire_station', 'post_box', 'recycling',
                    'waste_basket', 'bicycle_parking', 'grave_yard', 'hunting_stand', 'vending_machine', 'atm', 'telephone', 'clock', 'bbq',
                    'community_centre', 'social_facility', 'public_bookcase', 'charging_station', 'taxi', 'bus_station', 'ferry_terminal',
                    'courthouse', 'prison', 'embassy', 'monastery', 'public_building', 'parcel_locker', 'post_office', 'waste_disposal'},
        'tourism': {'information', 'viewpoint', 'artwork', 'picnic_site', 'attraction', 'memorial', 'museum', 'zoo', 'theme_park', 'camp_pitch'},
        'leisure': {'playground', 'park', 'pitch', 'garden', 'nature_reserve', 'picnic_table', 'firepit', 'track', 'common', 'dog_park',
                    'bird_hide', 'outdoor_seating', 'slipway', 'swimming_area', 'bandstand'},
        'office': {'government', 'diplomatic', 'political_party', 'religion', 'association', 'ngo'},
        'shop': {'vacant'}}
MAX_BLOB = 64 * 1024 * 1024
INSERT_PLACE = ('INSERT OR REPLACE INTO osm_places(osm_id, name, kind_key, kind, street, zip, city, website, phone, opening_hours, lat, lon, import_id, '
                'email_domain, first_node) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)')
RESUMABLE = ('abgebrochen', 'speichergrenze')  # AP05: so unterbrochene PBF-Einlesungen lassen sich fortsetzen
LICENSE = '© OpenStreetMap-Mitwirkende, ODbL 1.0'


def init_osm_local(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS osm_places (
        osm_id TEXT PRIMARY KEY, name TEXT NOT NULL, kind_key TEXT NOT NULL, kind TEXT NOT NULL,
        street TEXT NOT NULL DEFAULT '', zip TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '',
        website TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', opening_hours TEXT NOT NULL DEFAULT '',
        lat REAL, lon REAL, import_id INTEGER NOT NULL
      );
      CREATE INDEX IF NOT EXISTS idx_osm_places_zip ON osm_places(zip);
      CREATE INDEX IF NOT EXISTS idx_osm_places_geo ON osm_places(lat, lon);
      CREATE TABLE IF NOT EXISTS osm_imports (
        id INTEGER PRIMARY KEY AUTOINCREMENT, filename TEXT NOT NULL, kind TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'läuft',
        elements INTEGER NOT NULL DEFAULT 0, places INTEGER NOT NULL DEFAULT 0, error TEXT NOT NULL DEFAULT '',
        started_at TEXT NOT NULL DEFAULT (datetime('now')), finished_at TEXT NOT NULL DEFAULT '', seconds REAL NOT NULL DEFAULT 0
      );
    ''')
    cols = {r[1] for r in conn.execute('PRAGMA table_info(osm_places)')}
    if 'zip_guess' not in cols:  # 2.0.0-dev8: PLZ aus der Nachbarschaft geschätzt (für Einträge ohne PLZ-Angabe)
        conn.execute("ALTER TABLE osm_places ADD COLUMN zip_guess TEXT NOT NULL DEFAULT ''")
    if 'email_domain' not in cols:  # 2.0.0-dev66: nur die Domain der E-Mail-Adresse (Website-Suche), nie die Adresse selbst
        conn.execute("ALTER TABLE osm_places ADD COLUMN email_domain TEXT NOT NULL DEFAULT ''")
    if 'first_node' not in cols:  # 2.0.0-dev81 (AP05): erster Knoten eines Gebäudeumrisses – in der Datenbank statt im Arbeitsspeicher
        conn.execute('ALTER TABLE osm_places ADD COLUMN first_node INTEGER')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_osm_places_guess ON osm_places(zip_guess)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_osm_places_first ON osm_places(first_node) WHERE first_node IS NOT NULL')
    icols = {r[1] for r in conn.execute('PRAGMA table_info(osm_imports)')}
    if 'resume_offset' not in icols:  # 2.0.0-dev81 (AP05): Fortsetzen ab dem letzten vollständig gespeicherten Block
        conn.execute('ALTER TABLE osm_imports ADD COLUMN file_size INTEGER NOT NULL DEFAULT 0')
        conn.execute('ALTER TABLE osm_imports ADD COLUMN resume_offset INTEGER NOT NULL DEFAULT 0')


# ---------------------------------------------------------------- Protobuf (nur was PBF braucht)

def _varint(buf, pos):
    result = shift = 0
    while True:
        b = buf[pos]
        pos += 1
        result |= (b & 0x7F) << shift
        if b < 0x80:
            return result, pos
        shift += 7


def _fields(buf):
    """Felder einer Protobuf-Nachricht: (Nummer, Drahttyp, Wert). Längenbegrenzte Werte als memoryview-Ausschnitt."""
    pos, end = 0, len(buf)
    while pos < end:
        key, pos = _varint(buf, pos)
        num, wire = key >> 3, key & 7
        if wire == 0:
            val, pos = _varint(buf, pos)
        elif wire == 2:
            ln, pos = _varint(buf, pos)
            val = buf[pos:pos + ln]
            pos += ln
        elif wire == 1:
            val = buf[pos:pos + 8]
            pos += 8
        elif wire == 5:
            val = buf[pos:pos + 4]
            pos += 4
        else:
            raise ValueError('Unbekanntes Protobuf-Feld – keine gültige PBF-Datei.')
        yield num, wire, val


def _packed(buf):
    out, pos, end = [], 0, len(buf)
    while pos < end:
        v, pos = _varint(buf, pos)
        out.append(v)
    return out


def _zigzag(v):
    return (v >> 1) ^ -(v & 1)


def _blobs(fh):
    """(Typ, entpackte Daten) je Block der PBF-Datei."""
    while True:
        head = fh.read(4)
        if not head:
            return
        if len(head) < 4:
            raise ValueError('Datei endet mitten in einem Block.')
        (hlen,) = struct.unpack('>I', head)
        if not 0 < hlen <= 64 * 1024:
            raise ValueError('Keine gültige PBF-Datei (Kopf zu groß).')
        btype, size = '', 0
        for num, _w, val in _fields(memoryview(fh.read(hlen))):
            if num == 1:
                btype = bytes(val).decode('ascii', 'replace')
            elif num == 3:
                size = val
        if not 0 < size <= MAX_BLOB:
            raise ValueError('Keine gültige PBF-Datei (Blockgröße).')
        raw = fh.read(size)
        if len(raw) < size:
            raise ValueError('Datei endet mitten in einem Block.')
        data = None
        for num, _w, val in _fields(memoryview(raw)):
            if num == 1:
                data = bytes(val)
            elif num == 3:
                data = zlib.decompress(bytes(val))
            elif num in (4, 5, 6, 7):
                raise ValueError('Diese PBF-Datei nutzt eine Kompression, die SignalDesk nicht liest (nur zlib). Bitte den Auszug von Geofabrik verwenden.')
        if data is None:
            raise ValueError('Block ohne Daten.')
        if len(data) > MAX_BLOB:
            raise ValueError('Block zu groß.')
        yield btype, data


def iter_pbf(path, progress=None, way_refs=None, start=0, on_blob=None):
    """Alle Knoten und Wege mit Merkmalen: (art, id, tags, lat, lon). Wege haben keine Koordinaten (lat/lon None).
    Mit way_refs (dict) wird je benanntem Weg die Kennung seines ersten Knotens notiert – für die Lage des Umrisses.
    AP05: ``start`` ist ein Blockanfang (Byte), ab dem gelesen wird; ``on_blob(ende)`` meldet jeden vollständig gelieferten Block
    mit dem Byte, an dem der nächste beginnt – dort kann ein unterbrochenes Einlesen fortsetzen."""
    seen = 0
    with open(path, 'rb') as fh:
        fh.seek(start)
        done = None
        for btype, data in _blobs(fh):
            if on_blob and done is not None:
                on_blob(done)  # alle Einträge des vorigen Blocks sind abgeholt
            done = fh.tell()
            if btype != 'OSMData':
                continue
            block = memoryview(data)
            strings, groups, gran, lat_off, lon_off = [], [], 100, 0, 0
            for num, _w, val in _fields(block):
                if num == 1:
                    strings = [bytes(v) for n, _x, v in _fields(val) if n == 1]
                elif num == 2:
                    groups.append(val)
                elif num == 17:
                    gran = val
                elif num == 19:
                    lat_off = val
                elif num == 20:
                    lon_off = val
            if b'name' not in strings:  # ohne das Wort „name“ enthält der Block keinen benannten Betrieb
                seen += 1
                continue
            text = [s.decode('utf-8', 'replace') for s in strings]
            for group in groups:
                for num, _w, val in _fields(group):
                    if num == 2:  # DenseNodes
                        ids = lats = lons = kv = None
                        for n, _x, v in _fields(val):
                            if n == 1:
                                ids = v
                            elif n == 8:
                                lats = v
                            elif n == 9:
                                lons = v
                            elif n == 10:
                                kv = v
                        if not kv or not ids:
                            continue
                        kvs = _packed(kv)
                        if not any(kvs):
                            continue
                        idl, latl, lonl = _packed(ids), _packed(lats), _packed(lons)
                        nid = lat = lon = 0
                        p = 0
                        for i in range(len(idl)):
                            nid += _zigzag(idl[i])
                            lat += _zigzag(latl[i])
                            lon += _zigzag(lonl[i])
                            if p < len(kvs) and kvs[p]:
                                tags = {}
                                while p < len(kvs) and kvs[p]:
                                    tags[text[kvs[p]]] = text[kvs[p + 1]]
                                    p += 2
                                if 'name' in tags:
                                    yield 'node', nid, tags, 1e-9 * (lat_off + gran * lat), 1e-9 * (lon_off + gran * lon)
                            p += 1
                    elif num == 1:  # einzelner Knoten
                        nid = lat = lon = 0
                        keys = vals = ()
                        for n, _x, v in _fields(val):
                            if n == 1:
                                nid = _zigzag(v)
                            elif n == 2:
                                keys = _packed(v)
                            elif n == 3:
                                vals = _packed(v)
                            elif n == 8:
                                lat = _zigzag(v)
                            elif n == 9:
                                lon = _zigzag(v)
                        tags = {text[k]: text[v] for k, v in zip(keys, vals)}
                        if 'name' in tags:
                            yield 'node', nid, tags, 1e-9 * (lat_off + gran * lat), 1e-9 * (lon_off + gran * lon)
                    elif num == 3:  # Weg (z. B. Gebäudeumriss eines Betriebs)
                        wid, keys, vals, refs = 0, (), (), None
                        for n, _x, v in _fields(val):
                            if n == 1:
                                wid = v
                            elif n == 2:
                                keys = _packed(v)
                            elif n == 3:
                                vals = _packed(v)
                            elif n == 8:
                                refs = v
                        if keys:
                            tags = {text[k]: text[v] for k, v in zip(keys, vals)}
                            if 'name' in tags:
                                if way_refs is not None and refs is not None and len(refs):
                                    way_refs[wid] = _zigzag(_varint(refs, 0)[0])
                                yield 'way', wid, tags, None, None
            seen += 1
            if progress and seen % 200 == 0:
                progress(seen)
        if on_blob and done is not None:
            on_blob(done)


def node_coords(path, wanted, tick=None):
    """Koordinaten der gewünschten Knoten (zweiter Durchlauf durch die Datei): {knoten_id: (lat, lon)}. ``tick()`` je Block (Speichergrenze)."""
    found, wanted = {}, set(wanted)
    if not wanted:
        return found
    with open(path, 'rb') as fh:
        for btype, data in _blobs(fh):
            if tick:
                tick()
            if btype != 'OSMData':
                continue
            groups, gran, lat_off, lon_off = [], 100, 0, 0
            for num, _w, val in _fields(memoryview(data)):
                if num == 2:
                    groups.append(val)
                elif num == 17:
                    gran = val
                elif num == 19:
                    lat_off = val
                elif num == 20:
                    lon_off = val
            for group in groups:
                for num, _w, val in _fields(group):
                    if num != 2:
                        continue
                    ids = lats = lons = None
                    for n, _x, v in _fields(val):
                        if n == 1:
                            ids = v
                        elif n == 8:
                            lats = v
                        elif n == 9:
                            lons = v
                    if not ids:
                        continue
                    nid, hits = 0, []
                    for i, d in enumerate(_packed(ids)):
                        nid += _zigzag(d)
                        if nid in wanted:
                            hits.append((i, nid))
                    if not hits:
                        continue
                    latl, lonl = _packed(lats), _packed(lons)
                    lat = lon = 0
                    it = iter(hits)
                    nxt = next(it)
                    for i in range(len(latl)):
                        lat += _zigzag(latl[i])
                        lon += _zigzag(lonl[i])
                        if i == nxt[0]:
                            found[nxt[1]] = (1e-9 * (lat_off + gran * lat), 1e-9 * (lon_off + gran * lon))
                            nxt = next(it, None)
                            if nxt is None:
                                break
            if len(found) == len(wanted):
                break
    return found


def guess_postcodes(conn, max_km=0.25):
    """Einträge ohne PLZ-Angabe bekommen die PLZ des nächsten Eintrags mit PLZ, wenn er höchstens 250 m entfernt liegt.
    Das ist eine Schätzung (an PLZ-Grenzen kann sie danebenliegen) und wird überall als solche gekennzeichnet."""
    conn.execute("UPDATE osm_places SET zip_guess='' WHERE zip_guess<>''")
    span = conn.execute("SELECT MIN(lat), MAX(lat) FROM osm_places WHERE zip='' AND lat IS NOT NULL").fetchone()
    if span[0] is None:
        conn.commit()
        return 0
    total, band = 0, 0.5  # AP05: in Breitenstreifen von 0,5 Grad – der Arbeitsspeicher wächst nicht mit ganz Deutschland
    lo = math.floor(span[0] / band) * band
    while lo <= span[1]:
        hi, pad = lo + band, 0.01  # Rand: Nachbarn jenseits der Streifengrenze (250 m < 0,01 Grad)
        grid = {}
        for r in conn.execute("SELECT lat, lon, zip FROM osm_places WHERE zip<>'' AND lat BETWEEN ? AND ?", (lo - pad, hi + pad)):
            grid.setdefault((int(r['lat'] * 400), int(r['lon'] * 400)), []).append((r['lat'], r['lon'], r['zip']))
        updates = []
        for r in conn.execute("SELECT osm_id, lat, lon FROM osm_places WHERE zip='' AND lat >= ? AND lat < ?", (lo, hi)).fetchall():
            cy, cx = int(r['lat'] * 400), int(r['lon'] * 400)
            best, best_d = '', max_km
            for dy in (-1, 0, 1):
                for dx in (-2, -1, 0, 1, 2):
                    for lat, lon, z in grid.get((cy + dy, cx + dx), ()):
                        d = gm.haversine(r['lat'], r['lon'], lat, lon)
                        if d <= best_d:
                            best, best_d = z, d
            if best:
                updates.append((best, r['osm_id']))
        conn.executemany('UPDATE osm_places SET zip_guess=? WHERE osm_id=?', updates)
        total += len(updates)
        lo = hi
    conn.commit()
    return total


def iter_json(path):
    """Overpass-Export (JSON mit „elements“) oder GeoJSON aus Overpass Turbo."""
    if Path(path).stat().st_size > 300 * 1024 * 1024:
        raise ValueError('JSON-Datei größer als 300 MB – für so große Gebiete bitte den PBF-Auszug verwenden.')
    try:
        data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValueError('Datei ist kein gültiges JSON.') from exc
    if isinstance(data, dict) and isinstance(data.get('elements'), list):
        for el in data['elements']:
            if isinstance(el, dict) and isinstance(el.get('tags'), dict):
                c = el.get('center') or {}
                yield str(el.get('type', 'node')), el.get('id', 0), el['tags'], el.get('lat', c.get('lat')), el.get('lon', c.get('lon'))
    elif isinstance(data, dict) and isinstance(data.get('features'), list):
        for f in data['features']:
            props = (f or {}).get('properties') or {}
            tags = props.get('tags') if isinstance(props.get('tags'), dict) else {k: v for k, v in props.items() if not k.startswith('@') and isinstance(v, str)}
            ident = str(props.get('@id') or f.get('id') or '')
            typ, _, num = ident.partition('/')
            geo = (f or {}).get('geometry') or {}
            lat = lon = None
            if geo.get('type') == 'Point' and isinstance(geo.get('coordinates'), list) and len(geo['coordinates']) >= 2:
                lon, lat = geo['coordinates'][0], geo['coordinates'][1]
            yield typ or 'node', num or ident, tags, lat, lon
    else:
        raise ValueError('Unbekanntes Format: erwartet wird der Export „Rohdaten (OSM JSON)“ oder „GeoJSON“ aus Overpass Turbo.')


# ---------------------------------------------------------------- Betrieb aus Merkmalen

def _clean(v, n):
    return re.sub(r'[\x00-\x1f]+', ' ', str(v or '')).strip()[:n]


def place_from_tags(typ, ident, tags, lat, lon):
    """Benannter Betrieb oder None. Keine Personen, keine reinen Adressen, keine öffentlichen Einrichtungen."""
    name = _clean(tags.get('name'), 200)
    if not name:
        return None
    key = next((k for k in BUSINESS_KEYS if tags.get(k) and tags[k] != 'no' and tags[k] not in SKIP.get(k, ())), None)
    if not key:
        return None
    if tags.get('disused') == 'yes' or tags.get('abandoned') == 'yes' or any(k.startswith(('disused:', 'abandoned:', 'was:')) for k in tags):
        return None
    from ..lead_finder import clean_website
    from .homepage import email_domain
    try:
        lat = float(lat) if lat is not None else None
        lon = float(lon) if lon is not None else None
    except (TypeError, ValueError):
        lat = lon = None
    if lat is not None and not (-90 <= lat <= 90 and -180 <= lon <= 180):
        lat = lon = None
    zip_ = _clean(tags.get('addr:postcode'), 10)
    return {'osm_id': f'{typ}/{ident}', 'name': name, 'kind_key': key, 'kind': _clean(tags[key], 80),
            'street': ' '.join(x for x in (_clean(tags.get('addr:street'), 150), _clean(tags.get('addr:housenumber'), 20)) if x),
            'zip': zip_ if re.fullmatch(r'\d{5}', zip_) else '', 'city': _clean(tags.get('addr:city'), 120),
            'website': clean_website(tags.get('website') or tags.get('contact:website')) or '',
            'phone': _clean(tags.get('phone') or tags.get('contact:phone'), 60), 'opening_hours': _clean(tags.get('opening_hours'), 200),
            'email_domain': email_domain(tags.get('email') or tags.get('contact:email') or ''), 'lat': lat, 'lon': lon}


def detect_kind(path, filename=''):
    name = (filename or str(path)).lower()
    with open(path, 'rb') as fh:
        head = fh.read(64)
    if b'OSMHeader' in head or name.endswith('.pbf'):
        return 'pbf'
    if head.lstrip()[:1] in (b'{', b'[') or name.endswith(('.json', '.geojson')):
        return 'json'
    raise ValueError('Unbekanntes Dateiformat. Erwartet: .osm.pbf (Auszug) oder .json / .geojson (Export aus Overpass Turbo).')


class MemoryLimitReached(Exception):
    """Der Prozess braucht mehr Arbeitsspeicher als erlaubt (AP05). Der Fortschritt ist gespeichert."""


if os.name == 'nt':
    import ctypes
    from ctypes import wintypes

    class _ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [('cb', wintypes.DWORD), ('PageFaultCount', wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ('PeakWorkingSetSize', 'WorkingSetSize',
            'QuotaPeakPagedPoolUsage', 'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage',
            'QuotaNonPagedPoolUsage', 'PagefileUsage', 'PeakPagefileUsage')]

    _kernel = ctypes.WinDLL('kernel32')
    _kernel.GetCurrentProcess.restype = wintypes.HANDLE
    _kernel.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(_ProcessMemoryCounters), wintypes.DWORD]
    _kernel.K32GetProcessMemoryInfo.restype = wintypes.BOOL


def _windows_rss_mb(peak=False):
    counters = _ProcessMemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if _kernel.K32GetProcessMemoryInfo(_kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb):
        return (counters.PeakWorkingSetSize if peak else counters.WorkingSetSize) / 2 ** 20
    return None


def rss_mb():
    """Arbeitsspeicher in MiB: Windows-Arbeitssatz, Linux-/proc, sonst Spitzenwert laut resource."""
    if os.name == 'nt':
        return _windows_rss_mb()
    try:
        with open('/proc/self/statm', encoding='ascii') as f:
            return int(f.read().split()[1]) * os.sysconf('SC_PAGE_SIZE') / 2 ** 20
    except (OSError, ValueError, IndexError, AttributeError):
        pass
    try:
        import resource
        import sys
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return peak / (2 ** 20 if sys.platform == 'darwin' else 1024)
    except (ImportError, OSError, AttributeError):
        return None


def import_file(conn, path, filename='', progress=None, cancelled=None, max_mb=None, memory=None, resume=False):
    """Liest Betriebe aus der Datei in den lokalen Bestand. Vorhandene Einträge mit gleicher OSM-Kennung werden ersetzt.

    AP05 (ganz Deutschland, rund 4,6 GB): Ein PBF-Auszug wird blockweise gelesen und je Block-Gruppe gespeichert, zusammen mit
    dem Byte, an dem der nächste Block beginnt. Überschreitet der Prozess ``max_mb`` (gemessen mit ``memory``, Vorgabe
    ``rss_mb``) oder wird abgebrochen, endet der Lauf sauber mit Status „speichergrenze“ bzw. „abgebrochen“. Mit ``resume=True``
    setzt ein neuer Lauf mit derselben Datei (Name und Größe) an dieser Stelle fort, statt von vorn zu beginnen."""
    started = dt.datetime.now()
    kind = detect_kind(path, filename)
    name, size = filename or Path(path).name, Path(path).stat().st_size
    memory = memory or rss_mb
    prev = None
    if resume and kind == 'pbf':
        prev = conn.execute(f"SELECT * FROM osm_imports WHERE kind='pbf' AND filename=? AND file_size=? AND status IN ({','.join('?' * len(RESUMABLE))}) "
                            'ORDER BY id DESC LIMIT 1', (name, size, *RESUMABLE)).fetchone()
    if prev:
        imp, offset, elements, places, before = prev['id'], prev['resume_offset'], prev['elements'], prev['places'], prev['seconds']
        conn.execute("UPDATE osm_imports SET status='läuft', error='' WHERE id=?", (imp,))
    else:
        imp = conn.execute('INSERT INTO osm_imports(filename, kind, file_size) VALUES (?,?,?)', (name, kind, size)).lastrowid
        offset = elements = places = before = 0
    conn.commit()
    resumed_from = offset
    located = guessed = 0
    peak = [None]
    rows, way_refs, blobs = [], {}, [0]

    def check_memory():
        used = memory()
        if used is not None:
            peak[0] = max(peak[0] or 0, used)
            if max_mb and used > max_mb:
                raise MemoryLimitReached(used)

    def flush(at=None):
        nonlocal offset
        conn.executemany(INSERT_PLACE, rows)
        rows.clear()
        if at is not None:
            offset = at
        conn.execute('UPDATE osm_imports SET elements=?, places=?, resume_offset=? WHERE id=?', (elements, places, offset, imp))
        conn.commit()
        if progress:
            progress({'elements': elements, 'places': places, 'offset': offset, 'size': size})

    def on_blob(end):
        blobs[0] += 1
        try:
            check_memory()
        except MemoryLimitReached:
            flush(end)  # alles bis zu diesem Block ist gespeichert – dort geht es weiter
            raise
        if len(rows) >= 2000 or blobs[0] % 50 == 0:
            flush(end)
            if cancelled and cancelled():
                raise InterruptedError

    try:
        if kind == 'pbf' and offset > size:
            raise ValueError('Gespeicherter Fortschritt passt nicht zur Datei.')
        source = iter_pbf(path, way_refs=way_refs, start=offset, on_blob=on_blob) if kind == 'pbf' else iter_json(path)
        for typ, ident, tags, lat, lon in source:
            elements += 1
            p = place_from_tags(typ, ident, tags, lat, lon)
            ref = way_refs.pop(ident, None) if typ == 'way' else None
            if p:
                places += 1
                rows.append((p['osm_id'], p['name'], p['kind_key'], p['kind'], p['street'], p['zip'], p['city'], p['website'], p['phone'],
                             p['opening_hours'], p['lat'], p['lon'], imp, p['email_domain'], ref))
            if kind == 'json' and len(rows) >= 2000:
                flush()
                if cancelled and cancelled():
                    raise InterruptedError
        flush(size if kind == 'pbf' else None)  # Lesephase vollständig: ein Fortsetzen beginnt bei der Lage der Gebäudeumrisse
        wanted = [r[0] for r in conn.execute('SELECT DISTINCT first_node FROM osm_places WHERE lat IS NULL AND first_node IS NOT NULL')]
        if wanted and kind == 'pbf':  # Gebäudeumrisse: Lage aus dem ersten Punkt des Umrisses (zweiter Durchlauf durch die Datei)
            if progress:
                progress({'elements': elements, 'places': places, 'phase': 'Lage der Gebäudeumrisse'})
            coords = node_coords(path, wanted, tick=check_memory)
            cur = conn.executemany('UPDATE osm_places SET lat=?, lon=? WHERE first_node=? AND lat IS NULL',
                                   [(lat, lon, ref) for ref, (lat, lon) in coords.items()])
            located = cur.rowcount
        guessed = guess_postcodes(conn)
        status, error = 'fertig', ''
    except InterruptedError:
        status, error = 'abgebrochen', ''
    except MemoryLimitReached as exc:
        status = 'speichergrenze'
        error = (f'Speichergrenze erreicht ({exc.args[0]:.0f} MB > {max_mb} MB). Gespeichert ist alles bis Byte {offset:,} von {size:,}; '
                 'ein neuer Lauf mit derselben Datei setzt dort fort.').replace(',', '.')
    except (ValueError, zlib.error, struct.error, IndexError, KeyError, UnicodeDecodeError) as exc:
        status = 'fehler'
        error = str(exc) if isinstance(exc, ValueError) else 'Datei beschädigt oder kein gültiger OpenStreetMap-Auszug.'
    secs = round(before + (dt.datetime.now() - started).total_seconds(), 1)
    conn.execute("UPDATE osm_imports SET status=?, elements=?, places=?, error=?, finished_at=datetime('now'), seconds=? WHERE id=?",
                 (status, elements, places, error, secs, imp))
    conn.commit()
    return {'id': imp, 'kind': kind, 'status': status, 'elements': elements, 'places': places, 'ways_located': located,
            'postcodes_guessed': guessed, 'error': error, 'seconds': secs, 'resumed_from': resumed_from, 'offset': offset,
            'size': size, 'memory_mb': round(peak[0], 1) if peak[0] is not None else None}


def count_pbf(path, progress=None):
    """D0 (AP05): Betriebe im Auszug zählen – gesamt und je Bundesland, mit Website, mit Rechtsform im Namen. Nur Zahlen, keine Namen.

    Bundesland über die PLZ (Ortsverzeichnis, Länderschlüssel), sonst über die nächste Ortsmitte in 10 km (Näherung), sonst
    „unbekannt“; ``addr:country`` ungleich DE zählt als „Ausland“. Gebäudeumrisse ohne PLZ haben hier keine Lage: „unbekannt“.
    Rechtsform: dieselbe Erkennung wie bei der Firmensuche (``lead_finder.legal_form_of``)."""
    from ..lead_finder import legal_form_of
    started = dt.datetime.now()
    empty = lambda: {'betriebe': 0, 'mit_website': 0, 'mit_rechtsform': 0}
    total, laender = empty(), {land: empty() for land in (*gm.LAENDER.values(), 'Ausland', 'unbekannt')}
    how = {'plz': 0, 'koordinate': 0, 'ausland': 0, 'unbekannt': 0}
    elements = 0
    for typ, ident, tags, lat, lon in iter_pbf(path, progress=progress):
        elements += 1
        p = place_from_tags(typ, ident, tags, lat, lon)
        if not p:
            continue
        country = _clean(tags.get('addr:country'), 10).upper()
        if country and country not in ('DE', 'DEU'):
            land, way = 'Ausland', 'ausland'
        elif gm.land_of_postcode(p['zip']):
            land, way = gm.land_of_postcode(p['zip']), 'plz'
        elif gm.land_near(p['lat'], p['lon']):
            land, way = gm.land_near(p['lat'], p['lon']), 'koordinate'
        else:
            land, way = 'unbekannt', 'unbekannt'
        how[way] += 1
        for bucket in (total, laender[land]):
            bucket['betriebe'] += 1
            bucket['mit_website'] += bool(p['website'])
            bucket['mit_rechtsform'] += bool(legal_form_of(p['name']))
    return {'datei': Path(path).name, 'bytes': Path(path).stat().st_size, 'elemente_benannt': elements, 'gesamt': total,
            'je_bundesland': laender, 'zuordnung': how, 'sekunden': round((dt.datetime.now() - started).total_seconds(), 1),
            'hinweis': 'Nur Zahlen, keine Namen. Bundesland über PLZ, sonst nächste Ortsmitte in 10 km (Näherung), sonst unbekannt.'}


# ---------------------------------------------------------------- Suche im lokalen Bestand

def has_data(conn):
    return bool(conn.execute('SELECT 1 FROM osm_places LIMIT 1').fetchone())


def status(conn):
    n = conn.execute("SELECT COUNT(*) AS n, SUM(zip<>'') AS z, SUM(website<>'') AS w, SUM(phone<>'') AS p, SUM(opening_hours<>'') AS o FROM osm_places").fetchone()
    imports = [dict(r) for r in conn.execute('SELECT * FROM osm_imports ORDER BY id DESC LIMIT 5')]
    g = conn.execute("SELECT SUM(zip_guess<>'') AS g, SUM(lat IS NULL) AS nolat FROM osm_places").fetchone()
    return {'places': n['n'] or 0, 'with_zip_guess': g['g'] or 0, 'without_location': g['nolat'] or 0, 'with_zip': n['z'] or 0, 'with_website': n['w'] or 0, 'with_phone': n['p'] or 0, 'with_hours': n['o'] or 0,
            'imports': imports, 'license': LICENSE,
            'notice': 'Der lokale Bestand ist so aktuell wie die eingelesene Datei. Für frische Daten einen neuen Auszug einlesen.'}


def _matches_industry(row, keys):
    if not keys:
        return True, ''
    for k in keys:
        for a, b in ind.INDUSTRIES[k]['osm']:
            if row['kind_key'] == a and (b is None or row['kind'] == b):
                return True, k
    return False, ''


def _plz_ranges(place_name):
    try:
        g = gm.by_name(place_name)
    except Exception:  # noqa: BLE001 – Ortsverzeichnis fehlt
        g = None
    return [(lo, hi) for lo, hi in (g or {}).get('plz', [])]


def area_items(conn, ctx, area, haversine, limit=20000):
    """Betriebe des Suchgebiets aus dem lokalen Bestand, im Format der Sammelsuche.

    - PLZ + „nur dieser Ort“: genau diese PLZ (Einträge ohne PLZ-Angabe lassen sich keiner PLZ zuordnen und fehlen).
    - Ortsname + „nur dieser Ort“: alle PLZ der Gemeinde, dazu Einträge mit passendem Ortsnamen; Einträge ganz ohne Adresse
      nur, wenn sie höchstens 5 km von der Ortsmitte liegen.
    - Umkreis: nach Entfernung von der Mitte.
    Gibt (items, zähler) zurück."""
    c = area['center']
    radius = ctx['radius_km']
    counts = {'no_address': 0}
    if ctx.get('postcode_only'):
        rows = conn.execute("SELECT * FROM osm_places WHERE zip=? OR (zip='' AND zip_guess=?) LIMIT ?",
                            (ctx['postcode_only'], ctx['postcode_only'], limit)).fetchall()
        counts['guessed'] = sum(1 for r in rows if not r['zip'])
    else:
        r = radius if radius else 12  # „nur dieser Ort“: grob vorfiltern, genau wird unten geprüft
        dlat, dlon = r / 111.0, r / (111.0 * max(0.2, math.cos(math.radians(c['lat']))))
        ranges = _plz_ranges(c.get('name') or '') if not radius else []
        where, args = '(lat BETWEEN ? AND ? AND lon BETWEEN ? AND ?)', [c['lat'] - dlat, c['lat'] + dlat, c['lon'] - dlon, c['lon'] + dlon]
        for lo, hi in ranges[:40]:
            where += ' OR (zip BETWEEN ? AND ?)'
            args += [f'{lo:05d}', f'{hi:05d}']
        # Wege (Gebäudeumrisse) haben im Auszug keine Koordinaten – sie zählen über ihren Ortsnamen
        names_sql = sorted({p['name'] for p in area['places']})[:200]
        if names_sql:
            where += f" OR (lat IS NULL AND city IN ({','.join('?' * len(names_sql))}))"
            args += names_sql
        rows = conn.execute(f'SELECT * FROM osm_places WHERE {where} LIMIT ?', (*args, limit)).fetchall()
    names = {p['name'].casefold() for p in area['places']}
    items = []
    for row in rows:
        ok, ikey = _matches_industry(row, ctx.get('industries') or [])
        if not ok:
            continue
        dist = round(haversine(c['lat'], c['lon'], row['lat'], row['lon']), 1) if row['lat'] is not None else None
        if not ctx.get('postcode_only'):
            if radius:
                if (dist is None and row['city'].casefold() not in names) or (dist is not None and dist > radius):
                    continue
            else:
                in_plz = bool(row['zip']) and any(lo <= int(row['zip']) <= hi for lo, hi in ranges)
                in_city = bool(row['city']) and row['city'].casefold() in names
                bare = not row['zip'] and not row['city']
                if not (in_plz or in_city or (bare and dist is not None and dist <= 5)):
                    continue
                if bare:
                    counts['no_address'] += 1
        ikey = ikey or ind.from_osm(row['kind_key'], row['kind'])  # auch ohne Branchenfilter: Branche aus dem Merkmal
        items.append({'external_id': row['osm_id'], 'name': row['name'], 'website': row['website'], 'street': row['street'], 'zip': row['zip'],
                      'city': row['city'], 'industry': row['kind'].replace('_', ' '), 'industry_key': ikey, '_industry_matched': ok and bool(ctx.get('industries')),
                      '_in_postcode': bool(ctx.get('postcode_only')) and not row['zip'],  # PLZ aus der Nachbarschaft geschätzt
                      'distance_km': dist, 'source_url': f"https://www.openstreetmap.org/{row['osm_id']}",
                      '_phone': row['phone'], '_email_domain': row['email_domain']})  # nur Abgleichsmerkmale für die Website-Suche
    return items, counts


def turbo_query(place, postcode_only='', radius_km=0, lat=None, lon=None):
    """Fertige Abfrage für Overpass Turbo (im Browser ausführen, dann exportieren) samt Link."""
    import urllib.parse
    sel = ''.join(f'  nwr["{k}"]["name"]{{w}};\n' for k in ('craft', 'office', 'shop', 'healthcare', 'industrial', 'amenity'))
    if postcode_only:
        head, where = f'area["boundary"="postal_code"]["postal_code"="{postcode_only}"]->.a;\n', '(area.a)'
    elif radius_km and lat is not None:
        head, where = '', f'(around:{int(radius_km * 1000)},{lat:.5f},{lon:.5f})'
    else:
        safe = re.sub(r'["\\\\\n\r]', '', place)[:80]
        head, where = f'area["boundary"="administrative"]["name"="{safe}"]["admin_level"~"^(6|8)$"]->.a;\n', '(area.a)'
    query = f'[out:json][timeout:120];\n{head}(\n{sel.replace("{w}", where)});\nout center tags;'
    return {'query': query, 'url': 'https://overpass-turbo.eu/?Q=' + urllib.parse.quote(query) + '&R'}


# ---------------------------------------------------------------- Einlesen als Hintergrund-Auftrag, Routen

def _register():
    from . import jobs

    @jobs.handler('osm_import')
    def _job_import(db_path, payload, ctx):
        from ..model import connect
        path = Path(payload['path'])
        if not path.exists():
            return {'_status': 'failed', '_error': 'Hochgeladene Datei fehlt (schon verarbeitet oder gelöscht).'}
        with connect(db_path) as conn:
            res = import_file(conn, path, payload.get('filename', ''),
                              lambda i: ctx.heartbeat(f"{i['elements']:,} benannte Einträge gelesen · {i['places']:,} Betriebe".replace(',', '.')),
                              ctx.cancelled)
        path.unlink(missing_ok=True)
        if res['status'] == 'fehler':
            return {'_status': 'failed', '_error': res['error'], 'import_id': res['id']}
        return res

    @jobs.handler('osm_import:cancel')
    def _job_cancel(conn, payload):
        Path(payload['path']).unlink(missing_ok=True)


_register()
MAX_UPLOAD = 4 * 1024 ** 3


def receive_upload(h, db_path, filename):
    """Upload blockweise auf die Platte (nie ganz im Arbeitsspeicher)."""
    import shutil
    import uuid
    from .catalog import upload_dir
    raw_len = h.headers.get('Content-Length', '0')
    if not raw_len.isdigit() or not 0 < int(raw_len) <= MAX_UPLOAD:
        raise ValueError('Datei leer oder größer als 4 GB.')
    low = filename.lower()
    ext = '.osm.pbf' if low.endswith('.pbf') else ('.json' if low.endswith(('.json', '.geojson')) else '')
    if not ext:
        raise ValueError('Bitte eine .osm.pbf-Datei (Auszug) oder .json / .geojson (Export aus Overpass Turbo) wählen.')
    length = int(raw_len)
    d = upload_dir(db_path)
    d.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(d).free < length + 300 * 1024 ** 2:
        raise ValueError('Zu wenig freier Speicherplatz.')
    target = d / f'osm-{dt.datetime.now():%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:8]}{ext}'
    left = length
    try:
        with open(target, 'wb') as f:
            while left:
                chunk = h.rfile.read(min(1024 * 1024, left))
                if not chunk:
                    raise ValueError('Übertragung abgebrochen.')
                f.write(chunk)
                left -= len(chunk)
        detect_kind(target, filename)
    except Exception:
        target.unlink(missing_ok=True)
        raise
    return target


def start_import(conn, db_path, path, filename, start=True):
    from . import jobs
    job, _ = jobs.submit(conn, 'osm_import', f'OpenStreetMap-Auszug: {filename or Path(path).name}',
                         [{'key': f'osm:{Path(path).name}', 'kind': 'osm_import', 'label': filename or Path(path).name,
                           'payload': {'path': str(path), 'filename': filename}}],
                         job_key=f'osm:{Path(path).name}', db_path=db_path, start=start, max_attempts=1)
    return job


HOWTO = [
    {'key': 'auszug', 'title': 'Lokaler Auszug (empfohlen für eine ganze Stadt oder Region)', 'effort': 'einmal etwa 10 Minuten, danach offline',
     'steps': ['Auf download.geofabrik.de die Region öffnen: Europe → Germany → dein Bundesland → Regierungsbezirk.',
               'Die Datei „…-latest.osm.pbf“ herunterladen (ein Regierungsbezirk hat meist 100–300 MB).',
               'Hier unter „Datei einlesen“ auswählen. SignalDesk liest nur benannte Betriebe heraus; das dauert einige Minuten.',
               'Fertig: Jede Firmensuche nutzt ab jetzt diesen Bestand – ohne Internet, ohne Wartezeit. Für frische Daten später neu einlesen.']},
    {'key': 'turbo', 'title': 'Handexport aus Overpass Turbo (für eine PLZ oder einen Ort)', 'effort': 'etwa 2 Minuten je Gebiet',
     'steps': ['Ort oder PLZ oben in diesem Abschnitt eintragen (vorbelegt mit dem Ort der neuen Suche) und „Abfrage in Overpass Turbo öffnen“ anklicken.',
               'Im Browser auf „Ausführen“ klicken. Meldet die Seite Überlastung: einen Moment warten und erneut ausführen.',
               'Über „Export“ → „Rohdaten“ oder „GeoJSON“ die Datei speichern.',
               'Die Datei hier unter „Datei einlesen“ auswählen.']},
    {'key': 'online', 'title': 'Online abfragen (wie bisher)', 'effort': 'kein Aufwand, aber oft überlastet',
     'steps': ['In „Finden → Neue Suche“ unter „Quellen & Budget“ „OpenStreetMap jetzt online abfragen“ ankreuzen. Antwortet kein Server, bleibt die Suche ohne OpenStreetMap-Treffer.']},
]


def route(h, conn, method, path, query, db_path):
    if not path.startswith('/api/osm'):
        return False
    get = lambda k, d='': (query.get(k, [d]) or [d])[0]
    if path == '/api/osm' and method == 'GET':
        from . import jobs
        from .. import area as ar
        place, radius = get('place')[:80].strip(), get('radius', '0')
        turbo = None
        if place:
            try:
                r = int(radius) if radius.isdigit() else 0
                pc = place if re.fullmatch(r'\d{5}', place) and not r else ''
                center = ar.geocode(conn, place) if r and not pc else {}
                turbo = turbo_query(center.get('name') or place, pc, r, center.get('lat'), center.get('lon'))
            except Exception:  # noqa: BLE001 – Ort nicht bestimmbar: Anleitung ohne fertige Abfrage
                turbo = None
        h._send(200, {**status(conn), 'howto': HOWTO, 'turbo': turbo, 'jobs': jobs.list_jobs(conn, kind='osm_import', limit=3)})
        return True
    if path == '/api/osm/upload' and method == 'POST':
        filename = re.sub(r'[^\w.\- ]', '_', get('filename'))[:120]
        target = receive_upload(h, db_path, filename)
        from ..kontingent import Exceeded
        try:
            job = start_import(conn, db_path, target, filename)
        except Exceeded:  # AP13: Auftrags-Kontingent – hochgeladene Datei nicht liegen lassen
            Path(target).unlink(missing_ok=True)
            raise
        h._send(202, {'job': job, 'notice': 'Die Datei wird im Hintergrund eingelesen.'})
        return True
    if path == '/api/osm/places' and method == 'DELETE':
        n = conn.execute('DELETE FROM osm_places').rowcount
        conn.commit()
        h._send(200, {'deleted': n})
        return True
    return False


def main(argv=None):
    """Kommandozeile für sehr große Auszüge (AP05), z. B. ganz Deutschland:

    python -m sales_tool.research.osm_local zaehlen germany-latest.osm.pbf [--json ergebnis.json]
    python -m sales_tool.research.osm_local einlesen germany-latest.osm.pbf --db <signaldesk.sqlite3> [--max-mb 1500]

    „einlesen“ setzt einen unterbrochenen Lauf (Speichergrenze, Strg+C) mit derselben Datei automatisch fort."""
    import argparse
    import sys
    ap = argparse.ArgumentParser(description='OpenStreetMap-Auszug zählen oder in den lokalen Bestand einlesen (Streaming, fortsetzbar).')
    sub = ap.add_subparsers(dest='cmd', required=True)
    c = sub.add_parser('zaehlen', help='Betriebe je Bundesland zählen (nur Zahlen, nichts wird gespeichert)')
    c.add_argument('file')
    c.add_argument('--json', help='Ergebnis zusätzlich als JSON-Datei schreiben')
    i = sub.add_parser('einlesen', help='Betriebe in die SignalDesk-Datenbank einlesen')
    i.add_argument('file')
    i.add_argument('--db', required=True, help='Pfad zur SignalDesk-Datenbank der Organisation (muss existieren)')
    i.add_argument('--max-mb', type=int, default=0, help='Speichergrenze in MB (0 = keine)')
    i.add_argument('--neu', action='store_true', help='nicht fortsetzen, sondern von vorn beginnen')
    a = ap.parse_args(argv)
    if a.cmd == 'zaehlen':
        res = count_pbf(a.file, lambda n: print(f'\r{n:>8,} Blöcke gelesen'.replace(',', '.'), end='', file=sys.stderr, flush=True))
        text = json.dumps(res, ensure_ascii=False, indent=1)
        print('\n' + text)
        if a.json:
            Path(a.json).write_text(text + '\n', encoding='utf-8')
        return 0
    if not Path(a.db).is_file():
        print('SignalDesk-Datenbank nicht gefunden – SignalDesk einmal starten oder den Pfad prüfen.', file=sys.stderr)
        return 2
    from ..model import connect

    def show(info):
        part = f" · {100 * info['offset'] / info['size']:.1f} %" if info.get('size') else ''
        print(f"\r{info['elements']:>12,} benannte Einträge · {info['places']:,} Betriebe{part} {info.get('phase', '')}".replace(',', '.'),
              end='', file=sys.stderr, flush=True)
    with connect(a.db) as conn:
        init_osm_local(conn)
        try:
            res = import_file(conn, a.file, Path(a.file).name, show, max_mb=a.max_mb or None, resume=not a.neu)
        except KeyboardInterrupt:  # Strg+C: der letzte gespeicherte Block bleibt der Startpunkt
            conn.rollback()
            conn.execute("UPDATE osm_imports SET status='abgebrochen' WHERE status='läuft' AND filename=?", (Path(a.file).name,))
            conn.commit()
            print('\nAbgebrochen – ein neuer Aufruf setzt fort.', file=sys.stderr)
            return 130
    print('\n' + json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res['status'] == 'fertig' else 1


if __name__ == '__main__':
    raise SystemExit(main())
