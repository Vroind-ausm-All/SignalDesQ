"""Lokaler Bestand: Abgleich der Quellen und ehrliche Abdeckungsanzeige (2.0.0-dev91, AP06, D1).

Quellen, alle lokal – dieses Modul ruft nichts ab:
- **CRM:** die Firmen in SignalDesk (``leads``).
- **OSM:** Betriebe aus dem eingelesenen OpenStreetMap-Auszug (``osm_places``).
- **GLEIF:** aktive deutsche Firmen im lokalen GLEIF-Katalog (``research/catalog.py``).

Abgleich nach den Identitätsstufen aus ``research/identity.py`` (Plan, Abschnitt 5):
1. **LEI** – gleiche LEI heißt gleiche Firma; verschiedene LEI heißt verschiedene Firmen.
2. **Registergericht + Nummer** – gleiche Nummer beim gleichen (oder unbekannten) Gericht und passendem Ort heißt gleich;
   gleiche Nummer bei **anderem Gericht** ist ein **Konflikt** (Nummern sind nur je Gericht eindeutig).
3. **Domain + Adresse** – gleiche eigene Domain am gleichen Ort heißt gleich, wenn Name und Rechtsform passen; gleiche Domain
   mit **anderem Rechtsträger** ist ein **Konflikt** (Marke und Träger, Verwaltungs-GmbH und KG).
Name und Anschrift allein ergeben nur „prüfen“, nie „gleich“. Nichts wird zusammengeführt, angelegt oder geändert: Die
Verknüpfungen sind Hinweise mit Beleg; Konflikte bleiben getrennt stehen.

Abdeckung: Zähler je Quelle und Bundesland, eindeutig bekannte Betriebe (über „gleich“-Verknüpfungen zusammengefasst) und –
nur wenn eine Statistikdatei mit Quelle, Lizenz und Stand geladen ist – „bekannt x von etwa y Betrieben laut Statistik“.
Ohne Statistik steht dort „nicht berechenbar“, nie eine geschätzte Zahl.
"""
from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
import time
from collections import Counter, defaultdict

from . import gemeinden as gm
from . import industries as ind
from .research import identity as ident
from .research import jobs

LAENDER = dict(gm.LAENDER)  # Kennziffer → Name
LAND_BY_NAME = {v.casefold(): k for k, v in LAENDER.items()}
UNKNOWN = '–'
SOURCES = {'crm': 'CRM', 'osm': 'OpenStreetMap', 'gleif': 'GLEIF-Katalog'}
STUFEN = {'lei': 'LEI', 'register': 'Registergericht + Nummer', 'domain_adresse': 'Domain + Adresse', 'name_adresse': 'Name + Anschrift'}
VERDICTS = {'gleich': 'gleiche Firma', 'pruefen': 'zu prüfen', 'konflikt': 'Konflikt – bleibt getrennt'}
MAX_STAT_BYTES = 2 * 1024 * 1024


def init_bestand(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS bestand_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT, run_id INTEGER NOT NULL,
        a_source TEXT NOT NULL, a_id TEXT NOT NULL, a_name TEXT NOT NULL DEFAULT '',
        b_source TEXT NOT NULL, b_id TEXT NOT NULL, b_name TEXT NOT NULL DEFAULT '',
        verdict TEXT NOT NULL, stufe TEXT NOT NULL, reason TEXT NOT NULL, evidence_json TEXT NOT NULL DEFAULT '{}',
        land TEXT NOT NULL DEFAULT '', UNIQUE(a_source, a_id, b_source, b_id)
      );
      CREATE INDEX IF NOT EXISTS idx_bestand_links_verdict ON bestand_links(verdict);
      CREATE TABLE IF NOT EXISTS bestand_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, status TEXT NOT NULL DEFAULT 'laeuft', counts_json TEXT NOT NULL DEFAULT '{}',
        error TEXT NOT NULL DEFAULT '', started_at TEXT NOT NULL DEFAULT (datetime('now')), finished_at TEXT NOT NULL DEFAULT '',
        seconds REAL NOT NULL DEFAULT 0
      );
      CREATE TABLE IF NOT EXISTS bestand_statistik (
        land TEXT PRIMARY KEY, betriebe INTEGER NOT NULL, quelle TEXT NOT NULL, lizenz TEXT NOT NULL, stand TEXT NOT NULL,
        dateiname TEXT NOT NULL DEFAULT '', geladen_am TEXT NOT NULL DEFAULT (datetime('now'))
      );
    ''')


# ---------------------------------------------------------------- Datensätze der drei Quellen

def land_of(zip_code, lat=None, lon=None):
    """Bundesland-Kennziffer über die PLZ; sonst (wie beim AP05-Zählen) die nächste Ortsmitte in 10 km – eine Näherung."""
    z = (zip_code or '').strip()
    try:
        name = gm.land_of_postcode(z) if re.fullmatch(r'\d{5}', z) else ''
        if not name and lat is not None:
            name = gm.land_near(lat, lon)
    except Exception:  # noqa: BLE001 – Ortsverzeichnis fehlt
        name = ''
    return LAND_BY_NAME.get((name or '').casefold(), UNKNOWN)


def crm_items(conn):
    from .register_docs import lead_lei
    from .workday import contact_lock
    out = []
    for r in conn.execute('SELECT * FROM leads ORDER BY id'):
        lei = lead_lei(conn, r['id'])
        reg = f"{r['register_court']} {r['register_number']}".strip() if r['register_number'] else ''
        out.append({'source': 'crm', 'id': str(r['id']), 'name': r['legal_name'] or r['company'], 'website': r['website'] or '',
                    'zip': r['zip'] or '', 'city': r['city'] or '', 'legal_form': r['legal_form'] or '', 'lei': lei['lei'] if lei else '',
                    'register_id': reg, 'register_court': r['register_court'] or '', 'land': land_of(r['zip']),
                    'locked': bool(contact_lock(conn, r))})
    return out


def osm_rows(conn):
    for r in conn.execute('SELECT osm_id, name, website, zip, zip_guess, city, kind_key, kind, lat, lon FROM osm_places'):
        yield {'source': 'osm', 'id': r['osm_id'], 'name': r['name'], 'website': r['website'] or '', 'zip': r['zip'] or '',
               'city': r['city'] or '', 'land': land_of(r['zip'] or r['zip_guess'], r['lat'], r['lon']),
               'industry': ind.from_osm(r['kind_key'], r['kind'])}


def gleif_rows(db_path):
    from .research import catalog as cat
    path = cat.catalog_path(db_path)
    if not cat.has_data(path):
        return
    c = cat.connect_catalog(path)
    try:
        for r in c.execute("SELECT lei, name, legal_form, zip, city, register_id FROM entities WHERE country='DE' AND active=1"):
            yield {'source': 'gleif', 'id': r['lei'], 'lei': r['lei'], 'name': r['name'], 'legal_form': r['legal_form'] or '',
                   'zip': r['zip'] or '', 'city': r['city'] or '', 'register_id': r['register_id'] or '', 'land': land_of(r['zip'])}
    finally:
        c.close()


# ---------------------------------------------------------------- Vergleich je Paar

def _court(item):
    return ident.norm_court(item.get('register_court') or '') or ident.norm_court(item.get('register_id') or '')


def compare(a, b):
    """Zwei Datensätze → (verdict, stufe, reason) oder None (verschiedene Firmen / kein Anhaltspunkt).

    verdict: 'gleich' (Stufe 1–3 sicher), 'konflikt' (harte Merkmale widersprechen sich – bleibt getrennt) oder 'pruefen'."""
    la, lb = (a.get('lei') or '').upper(), (b.get('lei') or '').upper()
    if la and lb and la == lb:
        return 'gleich', 'lei', f'gleiche LEI {la}'
    loc = ident._location(a, b)
    ra, rb = ident.norm_register(a.get('register_id')), ident.norm_register(b.get('register_id'))
    other = ('andere LEI' if la and lb else '') or ('andere Registernummer' if ra and rb and ra != rb else '')  # harte Trennung
    if ra and rb and ra == rb:
        ca, cb = _court(a), _court(b)
        if ca and cb and ca != cb:
            return 'konflikt', 'register', f'gleiche Nummer {ra}, anderes Registergericht ({ca} / {cb})'
        if loc == 'different':
            return 'pruefen', 'register', f'gleiche Nummer {ra}, anderer Ort, Gericht unbekannt'
        return 'gleich', 'register', f'gleiche Registernummer {ra}' + (f' beim {ca}' if ca and ca == cb else '')
    da, db = ident.norm_domain(a.get('website') or ''), ident.norm_domain(b.get('website') or '')
    if da and db and da == db and da not in ident.PLATFORM_DOMAINS:
        fa, fb = ident.family_of(a), ident.family_of(b)
        similar = ident.name_similarity(a.get('name'), b.get('name'), 0.6) >= 0.6
        if other:
            return 'konflikt', 'domain_adresse', f'gleiche Domain {da}, aber {other} – zwei Rechtsträger'
        if loc == 'same':
            if (fa and fb and fa != fb) or not similar:
                why = f'Rechtsform {fa} / {fb}' if fa and fb and fa != fb else 'Namen verschieden'
                return 'konflikt', 'domain_adresse', f'gleiche Domain {da} am gleichen Ort, anderer Rechtsträger ({why})'
            return 'gleich', 'domain_adresse', f'gleiche Domain {da} und gleicher Ort'
        if loc == 'different':
            return 'pruefen', 'domain_adresse', f'gleiche Domain {da}, anderer Ort (Niederlassung?)'
        return 'pruefen', 'domain_adresse', f'gleiche Domain {da}, Ort fehlt auf einer Seite'
    if other:
        return None
    verdict, score, reason = ident.decide({**a, 'lei': '', 'register_id': ''}, {**b, 'lei': '', 'register_id': ''})
    if verdict == 'different' or loc != 'same':
        return None
    return 'pruefen', 'name_adresse', reason  # Name und Anschrift allein machen nie „gleich“


def _evidence(a, b):
    keys = ('name', 'lei', 'register_id', 'website', 'zip', 'city')
    return {'a': {k: a.get(k, '') for k in keys if a.get(k)}, 'b': {k: b.get(k, '') for k in keys if b.get(k)}}


def _keys(item):
    keys = set()
    if item.get('lei'):
        keys.add('l:' + item['lei'].upper())
    reg = ident.norm_register(item.get('register_id'))
    if reg:
        keys.add('r:' + reg)
    dom = ident.norm_domain(item.get('website') or '')
    if dom and dom not in ident.PLATFORM_DOMAINS:
        keys.add('d:' + dom)
    toks = ident.core_tokens(item.get('name'))
    if toks:
        keys.add('f:' + ' '.join(sorted(toks)))
    return keys


class _Index:
    """Kleiner Blockindex über genaue Schlüssel (LEI, Register, Domain, Kernname) – kein Vergleich jedes Paares."""

    def __init__(self, items=(), only=None, fields=None):
        self.blocks, self.only, self.fields = defaultdict(list), only, fields
        for it in items:
            self.add(it)

    def add(self, item):
        keys = [k for k in _keys(item) if not self.only or k[0] in self.only]
        if not keys:
            return
        if self.fields:  # großer Bestand: nur die Felder behalten, die der Vergleich braucht (Arbeitsspeicher)
            item = {k: item.get(k, '') for k in self.fields}
        for k in keys:
            if len(self.blocks[k]) < 50:  # sehr häufige Kernnamen („Bäckerei“) nicht endlos vergleichen
                self.blocks[k].append(item)

    def candidates(self, item):
        seen = {}
        for k in _keys(item):
            for other in self.blocks.get(k, ()):
                seen[(other['source'], other['id'])] = other
        return seen.values()


# ---------------------------------------------------------------- Lauf

def run(conn, db_path, progress=None, cancelled=None):
    """Abgleich aller drei Quellen. Ersetzt die Verknüpfungen des letzten Laufs (abgeleitete Daten). → Zusammenfassung."""
    t0 = time.monotonic()
    run_id = conn.execute('INSERT INTO bestand_runs DEFAULT VALUES').lastrowid
    conn.commit()
    links = []
    per_land = defaultdict(Counter)
    industries = defaultdict(Counter)
    if cancelled and cancelled():
        return _finish(conn, run_id, t0, links, per_land, industries, 'abgebrochen')

    def link(a, b, res):
        verdict, stufe, reason = res
        links.append((run_id, a['source'], a['id'], a['name'][:200], b['source'], b['id'], b['name'][:200], verdict, stufe, reason[:300],
                      json.dumps(_evidence(a, b), ensure_ascii=False), a['land'] if a['land'] != UNKNOWN else b['land']))

    crm = crm_items(conn)
    for it in crm:
        per_land[it['land']]['crm'] += 1
    crm_index = _Index(crm)
    for i, a in enumerate(crm):  # CRM untereinander: Konflikte und Dubletten sichtbar machen
        if cancelled and i % 1000 == 0 and cancelled():
            return _finish(conn, run_id, t0, links, per_land, industries, 'abgebrochen')
        for b in crm_index.candidates(a):
            if int(b['id']) > int(a['id']):
                res = compare(a, b)
                if res:
                    link(a, b, res)
    # GLEIF zuerst einlesen. OSM kennt weder LEI noch Registernummer, GLEIF keine Domain: Für OSM ↔ GLEIF bleibt nur
    # Kernname + Anschrift (Stufe „prüfen“). Der Index hält deshalb nur den Kernnamen und wenige Felder je Firma.
    gleif_index = _Index(only='f', fields=('source', 'id', 'name', 'legal_form', 'zip', 'city', 'land'))
    n_gleif = 0
    for g in gleif_rows(db_path) or ():
        n_gleif += 1
        per_land[g['land']]['gleif'] += 1
        for c in crm_index.candidates(g):
            res = compare(c, g)
            if res:
                link(c, g, res)
        gleif_index.add(g)
        if progress and n_gleif % 50000 == 0:
            progress(f'GLEIF: {n_gleif:,} Firmen abgeglichen'.replace(',', '.'))
        if cancelled and n_gleif % 1000 == 0 and cancelled():
            return _finish(conn, run_id, t0, links, per_land, industries, 'abgebrochen')
    n_osm = 0
    for o in osm_rows(conn):
        n_osm += 1
        per_land[o['land']]['osm'] += 1
        industries[o['land']][o['industry'] or ''] += 1
        for c in crm_index.candidates(o):
            res = compare(c, o)
            if res:
                link(c, o, res)
        for g in gleif_index.candidates(o):
            res = compare(o, g)
            if res:
                link(o, g, res)
        if progress and n_osm % 100000 == 0:
            progress(f'OpenStreetMap: {n_osm:,} Betriebe abgeglichen'.replace(',', '.'))
        if cancelled and n_osm % 1000 == 0 and cancelled():
            return _finish(conn, run_id, t0, links, per_land, industries, 'abgebrochen')
    return _finish(conn, run_id, t0, links, per_land, industries, 'abgebrochen' if cancelled and cancelled() else 'fertig')


def _unique(links, per_land):
    """Eindeutig bekannte Betriebe je Land: Datensätze minus Zusammenfassungen über „gleich“-Verknüpfungen (Union-Find)."""
    parent = {}

    def find(x):
        while parent.setdefault(x, x) != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x
    merged = Counter()
    for row in links:
        if row[7] != 'gleich':
            continue
        a, b = find((row[1], row[2])), find((row[4], row[5]))
        if a != b:
            parent[a] = b
            merged[row[11] or UNKNOWN] += 1
    return {land: sum(c[s] for s in SOURCES) - merged[land] for land, c in per_land.items()}


def _finish(conn, run_id, t0, links, per_land, industries, status):
    unique = _unique(links, per_land)
    verdicts = Counter(r[7] for r in links)
    counts = {'laender': {land: {**{s: c[s] for s in SOURCES}, 'eindeutig': unique.get(land, 0)} for land, c in per_land.items()},
              'branchen': {land: dict(c) for land, c in industries.items()}, 'verknuepfungen': dict(verdicts)}
    secs = round(time.monotonic() - t0, 2)
    try:
        # Der Schreibzugriff serialisiert die Veröffentlichung auch bei überlappenden Läufen.
        conn.execute("UPDATE bestand_runs SET status=?, counts_json=?, finished_at=datetime('now'), seconds=? WHERE id=?",
                     (status, json.dumps(counts, ensure_ascii=False), secs, run_id))
        if status == 'fertig' and not conn.execute("SELECT 1 FROM bestand_runs WHERE id>? AND status='fertig' LIMIT 1", (run_id,)).fetchone():
            conn.execute('DELETE FROM bestand_links')
            conn.executemany('INSERT OR IGNORE INTO bestand_links(run_id, a_source, a_id, a_name, b_source, b_id, b_name, verdict, stufe, reason, '
                             'evidence_json, land) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)', links)
        conn.commit()
    except sqlite3.Error:
        conn.rollback()
        raise
    return {'run_id': run_id, 'status': status, 'seconds': secs, 'verknuepfungen': dict(verdicts),
            'datensaetze': {s: sum(c[s] for c in per_land.values()) for s in SOURCES}}


# ---------------------------------------------------------------- Statistik (von Hand geladen)

def load_statistik(conn, text, quelle, lizenz, stand, dateiname=''):
    """CSV „Bundesland;Betriebe“ (Name oder zweistellige Kennziffer) mit Quelle, Lizenz und Stand. Ersetzt die bisherige Datei."""
    quelle, lizenz, stand = (str(x or '').strip() for x in (quelle, lizenz, stand))
    if not (quelle and lizenz and stand):
        raise ValueError('Quelle, Lizenz und Stand der Statistik sind Pflicht – ohne sie wird keine Zahl angezeigt.')
    if len(text.encode('utf-8')) > MAX_STAT_BYTES:
        raise ValueError('Statistikdatei zu groß (höchstens 2 MB).')
    sample = text[:2000]
    delim = ';' if sample.count(';') >= sample.count(',') else ','
    rows, errors = {}, []
    for i, r in enumerate(csv.reader(io.StringIO(text), delimiter=delim), 1):
        if not r or not any(c.strip() for c in r):
            continue
        if len(r) < 2:
            errors.append(f'Zeile {i}: zwei Spalten erwartet')
            continue
        name, value = r[0].strip(), re.sub(r'[.\s]', '', r[1])
        key = name.zfill(2) if name.isdigit() else LAND_BY_NAME.get(name.casefold())
        if key not in LAENDER:
            if i == 1:
                continue  # Kopfzeile
            errors.append(f'Zeile {i}: „{name[:40]}“ ist kein Bundesland')
            continue
        if not value.isdigit():
            errors.append(f'Zeile {i}: keine ganze Zahl')
            continue
        rows[key] = int(value)
    if errors:
        raise ValueError('Statistik nicht geladen: ' + '; '.join(errors[:5]))
    if not rows:
        raise ValueError('Statistik nicht geladen: keine Zeile mit Bundesland und Zahl.')
    conn.execute('DELETE FROM bestand_statistik')
    conn.executemany('INSERT INTO bestand_statistik(land, betriebe, quelle, lizenz, stand, dateiname) VALUES (?,?,?,?,?,?)',
                     [(k, v, quelle[:300], lizenz[:120], stand[:40], dateiname[:120]) for k, v in rows.items()])
    conn.commit()
    return {'laender': len(rows), 'quelle': quelle, 'stand': stand}


# ---------------------------------------------------------------- Ansicht

def _missing_industries(counts):
    """Branchen, die im OSM-Bestand des Landes fehlen. Branchen ohne OSM-Merkmal sind über OSM nicht zählbar – eigene Liste."""
    countable = [k for k, v in ind.INDUSTRIES.items() if v['osm']]
    return [ind.INDUSTRIES[k]['label'] for k in countable if not counts.get(k)]


def coverage(conn):
    last = conn.execute("SELECT * FROM bestand_runs WHERE status='fertig' ORDER BY id DESC LIMIT 1").fetchone()
    attempt = conn.execute("SELECT id, status, finished_at FROM bestand_runs WHERE status<>'laeuft' ORDER BY id DESC LIMIT 1").fetchone()
    stat = {r['land']: dict(r) for r in conn.execute('SELECT * FROM bestand_statistik')}
    meta = next(iter(stat.values()), None)
    counts = json.loads(last['counts_json']) if last else {'laender': {}, 'branchen': {}, 'verknuepfungen': {}}
    # Ältere Versionen konnten die veröffentlichten Verknüpfungen bei einem Abbruch überschreiben.
    if last and counts.get('verknuepfungen') and not conn.execute('SELECT 1 FROM bestand_links WHERE run_id=? LIMIT 1', (last['id'],)).fetchone():
        last, counts = None, {'laender': {}, 'branchen': {}, 'verknuepfungen': {}}
    rows = []
    for key in list(LAENDER) + [UNKNOWN]:
        c = counts['laender'].get(key)
        if not last or (not c and key not in stat):
            continue
        c = c or {s: 0 for s in SOURCES} | {'eindeutig': 0}
        st = stat.get(key)
        if st:
            text = f"bekannt {c['eindeutig']:,} von etwa {st['betriebe']:,} Betrieben laut Statistik".replace(',', '.')
            share = round(100 * c['eindeutig'] / st['betriebe']) if st['betriebe'] else None
            if share is not None and share > 100:
                text += ' – mehr als die Statistik zählt: Die Abgrenzung ist verschieden (z. B. Filialen, Vereine)'
        else:
            text = ('Statistik nicht geladen – Abdeckung nicht berechenbar' if key != UNKNOWN
                    else 'ohne Postleitzahl keinem Bundesland zuzuordnen')
            share = None
        osm_n = c['osm']
        rows.append({'land': key, 'name': LAENDER.get(key, 'Ohne Bundesland'), **{s: c[s] for s in SOURCES}, 'eindeutig': c['eindeutig'],
                     'statistik': st['betriebe'] if st else None, 'anteil': share, 'text': text,
                     'fehlende_branchen': _missing_industries(counts['branchen'].get(key, {})) if osm_n and key != UNKNOWN else []})
    not_countable = sorted(v['label'] for v in ind.INDUSTRIES.values() if not v['osm'])
    return {'lauf': dict(last) if last else None, 'letzter_versuch': dict(attempt) if attempt else None,
            'laender': rows, 'verknuepfungen': counts.get('verknuepfungen', {}),
            'statistik': {'quelle': meta['quelle'], 'lizenz': meta['lizenz'], 'stand': meta['stand'], 'dateiname': meta['dateiname'],
                          'geladen_am': meta['geladen_am']} if meta else None,
            'nicht_zaehlbar': not_countable,
            'hinweis': ('Eindeutig = Datensätze aller Quellen minus sicher gleiche (LEI, Registergericht + Nummer, Domain + Adresse). '
                        '„Zu prüfen“ und Konflikte zählen doppelt, bis du sie klärst. Nichts wird automatisch zusammengeführt.')}


def links(conn, verdict='', limit=200):
    if verdict and verdict not in VERDICTS:
        raise ValueError('Art: gleich, pruefen oder konflikt.')
    sql = "SELECT * FROM bestand_links WHERE run_id=(SELECT MAX(id) FROM bestand_runs WHERE status='fertig')"
    sql += (' AND verdict=?' if verdict else '') + ' ORDER BY verdict, id LIMIT ?'
    out = []
    for r in conn.execute(sql, ((verdict,) if verdict else ()) + (min(int(limit), 1000),)):
        d = dict(r)
        d['evidence'] = json.loads(d.pop('evidence_json') or '{}')
        d['stufe_label'], d['verdict_label'] = STUFEN[d['stufe']], VERDICTS[d['verdict']]
        d['a_label'], d['b_label'] = SOURCES[d['a_source']], SOURCES[d['b_source']]
        out.append(d)
    return out


def summary(conn, db_path):
    """Kurzstand für Startseite und leere Listen: lokaler Bestand statt einer leeren Liste."""
    from .research import catalog as cat
    osm_n = conn.execute('SELECT COUNT(*) FROM osm_places').fetchone()[0]
    path = cat.catalog_path(db_path)
    gleif_n = 0
    if cat.has_data(path):
        c = cat.connect_catalog(path)
        try:
            gleif_n = c.execute("SELECT COUNT(*) FROM entities WHERE country='DE' AND active=1").fetchone()[0]
        finally:
            c.close()
    return {'osm': osm_n, 'gleif': gleif_n, 'crm': conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0]}


def search(conn, db_path, q, limit=8):
    """Treffer im lokalen Bestand (OSM und GLEIF) für einen Namen – für leere Suchergebnisse. Ohne Abruf; Sperrliste wird beachtet."""
    from .company_data import check_suppressed
    from .research import catalog as cat
    q = (q or '').strip()
    if len(q) < 3:
        return {'q': q, 'items': [], 'osm': 0, 'gleif': 0}
    like = '%' + q.replace('%', '').replace('_', '') + '%'
    osm = [dict(r) for r in conn.execute('SELECT osm_id AS id, name, zip, city, website FROM osm_places WHERE name LIKE ? LIMIT ?',
                                         (like, limit * 3))]
    osm_n = conn.execute('SELECT COUNT(*) FROM osm_places WHERE name LIKE ?', (like,)).fetchone()[0]
    gleif = []
    path = cat.catalog_path(db_path)
    if cat.has_data(path):
        try:
            res = cat.search(path, q, limit=limit * 3)
        except ValueError:  # Suchbegriff ohne verwertbares Wort
            res = {'items': [], 'total': 0}
        gleif = [{'id': r['lei'], 'name': r['name'], 'zip': r['zip'], 'city': r['city'], 'website': ''} for r in res['items']]
    items = []
    for src, rows in (('osm', osm), ('gleif', gleif)):
        for r in rows:
            if check_suppressed(conn, website=r['website'], name=r['name']):
                continue  # gesperrte Firmen nicht anbieten
            items.append({'source': src, 'label': SOURCES[src], **r})
    return {'q': q, 'items': items[:limit], 'osm': osm_n, 'gleif': res['total'] if gleif else 0}


# ---------------------------------------------------------------- Auftrag & HTTP

@jobs.handler('bestand_abgleich')
def _job(db_path, payload, ctx):
    from .model import connect
    with connect(db_path) as conn:
        return run(conn, db_path, ctx.heartbeat, ctx.cancelled)


def start(conn, db_path, start_workers=True):
    job, _ = jobs.submit(conn, 'bestand_abgleich', 'Abgleich lokaler Bestand (CRM, OpenStreetMap, GLEIF)',
                         [{'key': 'abgleich', 'kind': 'bestand_abgleich', 'label': 'Abgleich', 'payload': {}}],
                         job_key='bestand_abgleich', db_path=db_path, start=start_workers, max_attempts=1)
    return job


def route(h, conn, method, path, query, db_path):
    if not path.startswith('/api/abdeckung'):
        return False
    get = lambda k, d='': (query.get(k, [d]) or [d])[0]  # noqa: E731
    if path == '/api/abdeckung' and method == 'GET':
        h._send(200, {**coverage(conn), 'kurz': summary(conn, db_path), 'jobs': jobs.list_jobs(conn, kind='bestand_abgleich', limit=3)})
    elif path == '/api/abdeckung/abgleich' and method == 'POST':
        h._send(202, start(conn, db_path))
    elif path == '/api/abdeckung/verknuepfungen' and method == 'GET':
        h._send(200, links(conn, get('art'), get('limit', '200') if get('limit', '200').isdigit() else 200))
    elif path == '/api/abdeckung/kurz' and method == 'GET':
        h._send(200, summary(conn, db_path))
    elif path == '/api/abdeckung/suche' and method == 'GET':
        h._send(200, search(conn, db_path, get('q')[:80]))
    elif path == '/api/abdeckung/statistik' and method == 'POST':
        body = h._body()
        if not isinstance(body, dict) or not isinstance(body.get('text'), str):
            raise ValueError('Erwartet: {text, quelle, lizenz, stand}.')
        h._send(200, load_statistik(conn, body['text'], body.get('quelle'), body.get('lizenz'), body.get('stand'),
                                    re.sub(r'[^\w.\- ]', '_', str(body.get('dateiname') or ''))))
    elif path == '/api/abdeckung/statistik' and method == 'DELETE':
        conn.execute('DELETE FROM bestand_statistik')
        conn.commit()
        h._send(200, {'ok': True})
    else:
        return False
    return True
