"""Lizenz-Anschluss je Organisation (AP18, 2.0.0-dev100).

Eine Organisation kann eigene Datenlizenzen anbinden (z. B. einen kommerziellen Firmendatenanbieter, mit dem sie selbst einen
Vertrag hat). Regeln:

- **Nur eingetragene Anbieter.** Jeder Anbieter steht als Quelle in der Source Registry (``sources.REGISTRY``, ``key='organisation'``)
  und hier in ``ANBIETER`` (Adresse, Abfragepfad, Kopfzeile für den Schlüssel, Feldzuordnung). Neu eingetragen ist er ``ungeprueft``
  und damit aus; einschalten lässt er sich erst nach Prüfung und Freigabe durch den Eigentümer (E2). Solange kein Anbieter gewählt
  und freigegeben ist, ist ``ANBIETER`` leer – der Anschluss steht bereit, ruft aber nichts ab.
- **Eigener Schlüssel je Organisation.** Der Schlüssel liegt wie die Postfach-Passwörter in ``credentials`` (je Datenbank, also je
  Organisation; Passwortspeicher des Betriebssystems oder nur bis zum Neustart) – nie in der Datenbank, in Sicherungen, Exporten,
  Adressen oder Meldungen. Ohne Schlüssel kein Abruf (``sources.assert_allowed`` und ``lead_finder.fetch_source``).
- **Anbieter-ID statt Kopie.** Je Firma wird die ID beim Anbieter gespeichert (``license_links``). Werte werden bei Bedarf
  abgerufen. Das Speicherrecht der Quelle (``store_mode``) entscheidet, was bleibt: ``nur_id`` – Werte nur im Arbeitsspeicher
  (höchstens ``ttl_hours``); ``felder`` – die in der Registry erlaubten Felder mit JSON-Pfad als Fundstelle, Abrufzeit und
  SHA-256 der Antwort.
- **Keine Personen.** Übernommen werden nur Felder, die die Registry erlaubt; die Feldzuordnung darf keine Personenfelder enthalten
  (Regel 5). Ein Abruf setzt nie eine Kontakterlaubnis (Regel 3).
- **Sperre gilt.** Eine gesperrte Firma (Widerspruch, Sperrliste) wird weder verknüpft noch abgerufen (Regel 2).
- **Grenzen.** Tageslimit je Organisation und Anbieter, Mindestabstand zwischen zwei Abrufen, Zeitgrenze und Größengrenze über
  ``lead_finder``.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
import threading
import time
import urllib.parse
from dataclasses import dataclass, field

from . import sources

ID_RE = re.compile(r'[A-Za-z0-9][A-Za-z0-9._:-]{0,79}')
FIELD_PATH_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(\.([A-Za-z_][A-Za-z0-9_]*|\d{1,3}))*')
PERSON_FIELDS = ('person', 'personen', 'name_person', 'geschaeftsfuehrer', 'gesellschafter', 'vorstand', 'ansprechpartner',
                 'inhaber', 'email', 'e_mail', 'telefon', 'mobil', 'kontakt')
MIN_INTERVAL = 2.0   # Sekunden zwischen zwei Abrufen je Organisation und Anbieter
MAX_VALUE = 500      # Zeichen je übernommenem Wert
TIMEOUT = 20


@dataclass(frozen=True)
class Anbieter:
    source_id: str                       # Quelle in der Source Registry (key='organisation')
    base_url: str                        # https://…, Host gehört zur Registry-Quelle
    lookup_path: str                     # z. B. '/v1/firmen/{id}' – {id} wird URL-kodiert eingesetzt
    felder: dict = field(default_factory=dict)  # Feld der Registry → JSON-Pfad in der Antwort (Punkte, Listenindex als Zahl)
    auth_header: str = 'Authorization'
    auth_prefix: str = 'Bearer '
    id_label: str = 'ID beim Anbieter'
    tageslimit: int = 200                # Abrufe je Organisation und Tag


# Leer, bis der Eigentümer einen Anbieter wählt, dessen Bedingungen prüft und ihn freigibt (E2). Vorlage: docs/LIZENZ_ANSCHLUSS.md
ANBIETER: dict[str, Anbieter] = {}

_LOCK = threading.Lock()
_CACHE: dict = {}    # (Organisation, Firma, Anbieter) → (Zeitpunkt, Werte) – nur für Speicherrecht „nur_id“
_USAGE: dict = {}    # (Organisation, Anbieter) → {'day': JJJJ-MM-TT, 'count': n, 'last': monotonic}

TODAY = lambda: dt.date.today().isoformat()  # noqa: E731 – in Tests ersetzbar
CLOCK = time.monotonic


def init_lizenz(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS license_links (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        source TEXT NOT NULL, external_id TEXT NOT NULL,
        stored_json TEXT NOT NULL DEFAULT '{}', response_sha256 TEXT NOT NULL DEFAULT '', retrieved_at TEXT NOT NULL DEFAULT '',
        created_by TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(lead_id, source)
      );
    ''')


# ---------------------------------------------------------------- Prüfung der Einträge

def check_spec(spec: Anbieter):
    """Ein Anbieter-Eintrag passt zur Registry: Quelle mit Schlüssel, Host gehört dazu, nur erlaubte Felder, keine Personenfelder."""
    src = sources.REGISTRY.get(spec.source_id)
    problems = []
    if src is None:
        return [f'{spec.source_id}: steht nicht in der Source Registry']
    if src.key != 'organisation':
        problems.append(f'{spec.source_id}: Registry verlangt keinen Schlüssel je Organisation')
    if src.store_mode not in sources.STORE_MODES:
        problems.append(f'{spec.source_id}: Speicherrecht unbekannt')
    parts = urllib.parse.urlsplit(spec.base_url)
    if parts.scheme != 'https' or sources.source_for_host(parts.hostname) is not src:
        problems.append(f'{spec.source_id}: Adresse muss https sein und zu den Hosts der Quelle gehören')
    if '{id}' not in spec.lookup_path or not spec.lookup_path.startswith('/'):
        problems.append(f'{spec.source_id}: Abfragepfad braucht /…{{id}}')
    for name, path in spec.felder.items():
        if name not in src.fields:
            problems.append(f'{spec.source_id}: Feld {name} ist in der Registry nicht erlaubt')
        if any(p in name.lower() for p in PERSON_FIELDS) or not FIELD_PATH_RE.fullmatch(str(path)):
            problems.append(f'{spec.source_id}: Feld {name} ({path}) ist ein Personenfeld oder kein gültiger Pfad')
    if not re.fullmatch(r'[A-Za-z0-9-]{1,40}', spec.auth_header):
        problems.append(f'{spec.source_id}: Kopfzeile für den Schlüssel ungültig')
    return problems


def providers():
    """Eingetragene Lizenzanbieter (Registry-Quelle mit Schlüssel und passender Feldzuordnung)."""
    return [spec for spec in ANBIETER.values() if not check_spec(spec)]


def _spec(source_id):
    spec = ANBIETER.get(source_id)
    if spec is None or check_spec(spec):
        raise LookupError('Kein eingetragener Lizenzanbieter mit dieser Kennung.')
    return spec


# ---------------------------------------------------------------- Schlüssel je Organisation

def _db(conn):
    from .. import tenancy
    key = tenancy.conn_key(conn)
    if key.startswith(':memory:'):
        raise ValueError('Lizenzschlüssel brauchen eine Datenbankdatei.')
    return key


def set_key(conn, source_id, secret, remember=False, by=''):
    from .. import credentials
    from ..company_data import _audit
    spec = _spec(source_id)
    if not isinstance(secret, str) or not 8 <= len(secret.strip()) <= 500 or any(c in secret for c in '\r\n'):
        raise ValueError('Schlüssel: 8–500 Zeichen in einer Zeile.')
    remembered = credentials.put(_db(conn), credentials.license_kind(spec.source_id), secret.strip(), remember=remember is True)
    _audit(conn, 'lizenz', 0, 'schluessel_gesetzt', f'{spec.source_id} ({by or "ohne Anmeldung"})')  # nie der Schlüssel selbst
    conn.commit()
    return {'source': spec.source_id, 'stored': True, 'remembered': remembered}


def forget_key(conn, source_id, by=''):
    from .. import credentials
    from ..company_data import _audit
    spec = _spec(source_id)
    credentials.forget(_db(conn), credentials.license_kind(spec.source_id))
    _clear_cache(_db(conn), source_id=spec.source_id)
    _audit(conn, 'lizenz', 0, 'schluessel_entfernt', f'{spec.source_id} ({by or "ohne Anmeldung"})')
    conn.commit()
    return {'source': spec.source_id, 'stored': False}


def view(conn):
    from .. import credentials
    db = _db(conn)
    counts = {r['source']: r['n'] for r in conn.execute('SELECT source, COUNT(*) n FROM license_links GROUP BY source')}
    rows = []
    for spec in providers():
        src = sources.REGISTRY[spec.source_id]
        st = credentials.status(db, credentials.license_kind(spec.source_id))
        rows.append({'id': src.id, 'title': src.title, 'operator': src.operator, 'review': src.review,
                     'enabled': sources.enabled(src.id, db), 'switchable': src.review in sources.ALLOWED_REVIEWS,
                     'key_stored': st['stored'], 'key_remembered': st['remembered'], 'store_mode': src.store_mode,
                     'storage': src.storage, 'export': src.export, 'license': src.license, 'terms_url': src.terms_url,
                     'fields': list(spec.felder), 'id_label': spec.id_label, 'daily_limit': spec.tageslimit,
                     'links': counts.get(src.id, 0)})
    return {'providers': rows, 'store': credentials.store_info(db, credentials.license_kind(rows[0]['id'])) if rows else
            credentials.store_info(db),
            'notice': '' if rows else ('Noch kein Lizenzanbieter eingetragen. Ein Anbieter kommt erst nach Prüfung seiner Bedingungen '
                                       'und Freigabe durch den Eigentümer (E2) dazu; der Schlüssel gilt dann nur für diese Organisation.')}


# ---------------------------------------------------------------- Anbieter-ID je Firma

def _lead(conn, lead_id, what=''):
    """Die Firma – und mit ``what`` die Sperrprüfung: Eine gesperrte Firma wird nicht recherchiert, auch nicht beim
    Lizenzanbieter (wie ``research.jobs.blocked_reason``). Wirft ``ContactLocked`` (HTTP 409)."""
    row = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    if row is None:
        raise LookupError('Firma nicht gefunden.')
    if what:
        from ..workday import ContactLocked, contact_lock
        reason = contact_lock(conn, row)
        if reason:
            raise ContactLocked(f'Firma ist {reason} – {what} nicht möglich.')
    return row


def link(conn, lead_id, source_id, external_id, by=''):
    """Die ID der Firma beim Anbieter merken. Ruft nichts ab; der Anbieter muss eingetragen und für die Organisation an sein."""
    from ..company_data import _audit
    spec = _spec(source_id)
    _lead(conn, lead_id, 'Verknüpfung mit dem Anbieter')
    if not sources.enabled(spec.source_id, _db(conn)):  # Prüfstand und Schalter; der Schlüssel ist erst für den Abruf nötig
        raise sources.SourceBlocked(sources._reason(sources.REGISTRY[spec.source_id]), spec.source_id)
    external_id = str(external_id or '').strip()
    if not ID_RE.fullmatch(external_id):
        raise ValueError(f'{spec.id_label}: 1–80 Zeichen, nur Buchstaben, Ziffern und . _ : -')
    conn.execute('''INSERT INTO license_links(lead_id, source, external_id, created_by) VALUES (?, ?, ?, ?)
                    ON CONFLICT(lead_id, source) DO UPDATE SET external_id=excluded.external_id, stored_json='{}',
                    response_sha256='', retrieved_at='', created_by=excluded.created_by, created_at=datetime('now')''',
                 (lead_id, spec.source_id, external_id, str(by)[:80]))
    _clear_cache(_db(conn), lead_id, spec.source_id)
    _audit(conn, 'lead', lead_id, 'lizenz_verknuepft', f'{spec.source_id}: {external_id}')
    conn.commit()
    return links(conn, lead_id)


def unlink(conn, lead_id, source_id):
    from ..company_data import _audit
    cur = conn.execute('DELETE FROM license_links WHERE lead_id=? AND source=?', (lead_id, source_id))
    if not cur.rowcount:
        raise LookupError('Keine Verknüpfung mit diesem Anbieter.')
    _clear_cache(_db(conn), lead_id, source_id)
    _audit(conn, 'lead', lead_id, 'lizenz_entfernt', source_id)
    conn.commit()
    return links(conn, lead_id)


def links(conn, lead_id):
    db = _db(conn)
    out = []
    for r in conn.execute('SELECT * FROM license_links WHERE lead_id=? ORDER BY source', (lead_id,)):
        src = sources.REGISTRY.get(r['source'])
        stored = json.loads(r['stored_json'] or '{}')
        cached = _cached(db, lead_id, r['source'], src.ttl_hours if src else 0)
        out.append({'source': r['source'], 'title': src.title if src else r['source'], 'external_id': r['external_id'],
                    'store_mode': src.store_mode if src else '', 'retrieved_at': r['retrieved_at'],
                    'values': stored if stored else (cached or {}), 'stored': bool(stored),
                    'available': bool(src) and r['source'] in ANBIETER and sources.enabled(r['source'], db),
                    'export': src.export if src else '', 'license': src.license if src else ''})
    return {'lead_id': lead_id, 'links': out}


def for_lead(conn, lead_id):
    """Für die Firmenakte: eingetragene Anbieter (Stand je Organisation) und Verknüpfungen dieser Firma. None, wenn es nichts gibt."""
    try:
        db = _db(conn)
    except ValueError:
        return None
    provs, linked = providers(), links(conn, lead_id)['links']
    if not provs and not linked:
        return None
    from ..workday import contact_lock
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    locked = contact_lock(conn, lead) if lead else ''
    rows = [{'id': spec.source_id, 'title': sources.REGISTRY[spec.source_id].title, 'id_label': spec.id_label,
             'enabled': sources.enabled(spec.source_id, db), 'key_stored': sources.key_stored(spec.source_id, db),
             'store_mode': sources.REGISTRY[spec.source_id].store_mode} for spec in provs]
    return {'providers': rows, 'links': linked, 'locked': locked}


# ---------------------------------------------------------------- Abruf

def _pick(data, path):
    cur = data
    for part in str(path).split('.'):
        if isinstance(cur, list) and part.isdigit() and int(part) < len(cur):
            cur = cur[int(part)]
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            return None
    if isinstance(cur, (str, int, float)) and not isinstance(cur, bool) and str(cur).strip():
        return str(cur).strip()[:MAX_VALUE]
    return None


def extract(spec: Anbieter, data):
    """Nur die zugeordneten, in der Registry erlaubten Felder – je Wert mit JSON-Pfad als Fundstelle (Regel 6)."""
    allowed = set(sources.REGISTRY[spec.source_id].fields)
    out = {}
    for name, path in spec.felder.items():
        if name not in allowed:
            continue
        value = _pick(data, path)
        if value is not None:
            out[name] = {'value': value, 'json_path': path}
    return out


def _cached(db, lead_id, source_id, ttl_hours):
    with _LOCK:
        hit = _CACHE.get((db, lead_id, source_id))
    if hit and CLOCK() - hit[0] <= ttl_hours * 3600:
        return hit[1]
    return None


def _clear_cache(db, lead_id=None, source_id=None):
    with _LOCK:
        for k in [k for k in _CACHE if k[0] == db and (lead_id is None or k[1] == lead_id) and (source_id is None or k[2] == source_id)]:
            _CACHE.pop(k, None)


def _count(db, spec):
    """Tageslimit und Mindestabstand je Organisation und Anbieter. Zählt den Abruf, bevor er startet."""
    with _LOCK:
        u = _USAGE.setdefault((db, spec.source_id), {'day': '', 'count': 0, 'last': None})
        if u['day'] != TODAY():
            u.update(day=TODAY(), count=0)
        if u['count'] >= spec.tageslimit:
            raise sources.SourceBlocked(f'Tageslimit für {spec.source_id} erreicht ({spec.tageslimit} Abrufe) – morgen wieder.', spec.source_id)
        if u['last'] is not None and CLOCK() - u['last'] < MIN_INTERVAL:
            raise sources.SourceBlocked('Bitte kurz warten – höchstens ein Abruf alle 2 Sekunden je Anbieter.', spec.source_id)
        u['count'] += 1
        u['last'] = CLOCK()


def lookup(conn, lead_id, source_id):
    """Werte der verknüpften Firma beim Anbieter abrufen – nur mit eigenem Schlüssel, nur eingeschalteter Anbieter."""
    from .. import credentials, lead_finder as lf, tenancy
    spec = _spec(source_id)
    _lead(conn, lead_id, 'Abruf beim Anbieter')  # Sperre beim Abruf prüfen, nicht nur beim Verknüpfen
    row = conn.execute('SELECT * FROM license_links WHERE lead_id=? AND source=?', (lead_id, spec.source_id)).fetchone()
    if row is None:
        raise LookupError('Diese Firma ist mit dem Anbieter nicht verknüpft – erst die ID beim Anbieter eintragen.')
    db = _db(conn)
    with tenancy.use(db):  # Verbindung und Mandant sind dieselbe Datenbank (Regel 8)
        src = sources.assert_allowed(spec.source_id, db)  # Prüfstand, Schalter der Organisation, eigener Schlüssel
        secret = credentials.get(db, credentials.license_kind(spec.source_id))
        if not secret:
            raise sources.SourceBlocked(f'{src.title}: ohne Schlüssel kein Abruf.', spec.source_id)
        _count(db, spec)
        url = spec.base_url.rstrip('/') + spec.lookup_path.replace('{id}', urllib.parse.quote(row['external_id'], safe=''))
        try:
            data = lf.fetch_source(url, lf._user_agent(conn), auth={spec.auth_header: spec.auth_prefix + secret}, timeout=TIMEOUT)
        except lf.SourceError as exc:
            clean = lf.SourceError(str(exc).replace(secret, '***'), retry_after=exc.retry_after, retryable=exc.retryable)
            clean.blocked = getattr(exc, 'blocked', False)
            raise clean from None
    values = extract(spec, data)
    now = dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    if src.store_mode == 'felder':
        conn.execute('UPDATE license_links SET stored_json=?, response_sha256=?, retrieved_at=? WHERE id=?',
                     (json.dumps(values, ensure_ascii=False), digest, now, row['id']))
    else:  # nur_id: gespeichert bleibt nur die ID; Werte im Arbeitsspeicher, höchstens ttl_hours
        conn.execute('UPDATE license_links SET retrieved_at=? WHERE id=?', (now, row['id']))
        with _LOCK:
            _CACHE[(db, lead_id, spec.source_id)] = (CLOCK(), values)
    conn.commit()
    return {'source': spec.source_id, 'external_id': row['external_id'], 'values': values, 'stored': src.store_mode == 'felder',
            'retrieved_at': now, 'response_sha256': digest, 'license': src.license, 'export': src.export}


def reset():
    with _LOCK:
        _CACHE.clear()
        _USAGE.clear()


# ---------------------------------------------------------------- HTTP

def route(h, conn, method, route_, user=None):
    by = (user or {}).get('username', '') if isinstance(user, dict) else ''
    if route_ == '/api/lizenzen' and method == 'GET':
        h._send(200, view(conn))
        return True
    m = re.fullmatch(r'/api/lizenzen/([a-z][a-z0-9_]{1,39})/schluessel', route_)
    if m and method in ('PUT', 'DELETE'):
        try:
            if method == 'PUT':
                body = h._body()
                if not isinstance(body, dict) or set(body) - {'key', 'remember'} or 'key' not in body:
                    raise ValueError('Erwartet: {key, remember}.')
                h._send(200, set_key(conn, m.group(1), body['key'], body.get('remember') is True, by))
            else:
                h._send(200, forget_key(conn, m.group(1), by))
        except LookupError as exc:
            h._error(str(exc), 404)
        return True
    m = re.fullmatch(r'/api/leads/(\d+)/lizenzen(?:/([a-z][a-z0-9_]{1,39})(/abruf)?)?', route_)
    if not m:
        return False
    lead_id, source_id, fetch = int(m.group(1)), m.group(2), m.group(3)
    from .. import lead_finder as lf
    try:
        if method == 'GET' and not source_id:
            h._send(200, links(conn, lead_id))
        elif method == 'PUT' and source_id and not fetch:
            body = h._body()
            if not isinstance(body, dict) or set(body) != {'external_id'}:
                raise ValueError('Erwartet: {external_id}.')
            h._send(200, link(conn, lead_id, source_id, body['external_id'], by))
        elif method == 'DELETE' and source_id and not fetch:
            h._send(200, unlink(conn, lead_id, source_id))
        elif method == 'POST' and source_id and fetch:
            h._send(200, lookup(conn, lead_id, source_id))
        else:
            return False
    except LookupError as exc:
        h._error(str(exc), 404)
    except sources.SourceBlocked as exc:
        h._error(str(exc), 403)
    except lf.SourceError as exc:
        h._error(str(exc), 403 if getattr(exc, 'blocked', False) else 502)
    return True
