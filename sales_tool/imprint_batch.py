"""Batch-Impressumsprüfung (Phase 1): 1–100 Domains mit Pause/Fortsetzen und Prüfwarteschlange.

AP07 (2.0.0-dev92): Breitenlauf (Art „breite“) für große Bestände – bis 500.000 Domains aus einer Liste oder aus dem eigenen
Bestand (CRM und OpenStreetMap). Warteschlange in der Datenbank, höchstens zwei Seiten je Domain, Drosselung je Host,
Tagesbudget der Organisation (Pause bis morgen statt Fehler), Fortsetzen nach Neustart. Werte zu CRM-Firmen werden als
ungeprüfte Feldbelege abgelegt, Personen nur als Kandidaten mit Löschfrist; nichts gelangt ohne Prüfung ins CRM.

- Begrenzte Parallelität (1–3), je Domain nacheinander mit Pause zwischen den Abrufen.
- Fehler einer Website brechen den Lauf nie ab; sie landen im Fehlerprotokoll des Eintrags.
- Sperrliste und Dubletten (Domain, Register, Name) werden vor und nach der Extraktion geprüft.
- Ins CRM gelangt nur, was in der Prüfwarteschlange ausdrücklich übernommen wird.
"""
from __future__ import annotations

import contextlib
import csv
import datetime as dt
import io
import json
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from . import imprint
from .company_data import (add_fact, add_privacy_record, assert_not_suppressed, check_suppressed, find_duplicate,
                           normalize_domain, _audit)
from .model import connect
from .website_analyzer import CrawlError
from .texte import mehrzahl

MAX_ITEMS = 100
MAX_WIDE = 500_000          # AP07: Obergrenze eines Breitenlaufs
WIDE_PAGES = 2              # AP07: Startseite plus eine Impressumsseite je Domain
HOST_INTERVAL = 10.0        # AP07: Sekunden zwischen zwei Domains desselben Hosts (registrierbare Domain)
RECHECK_DAYS = 180          # AP07: Bestand – geprüfte Domains erst nach so vielen Tagen erneut
CLOCK = time.monotonic      # in Tests ersetzbar
WAIT = time.sleep           # in Tests ersetzbar
PAUSE = time.sleep          # Erholungspause nach einem Arbeiterfehler – getrennt von WAIT (Drosselung je Host), in Tests ersetzbar
_RUNNERS: dict[tuple[str, int], threading.Thread] = {}
_LOCK = threading.Lock()
APPLY_FIELDS = ('legal_name', 'legal_form', 'street', 'zip', 'city', 'register_court', 'register_number', 'vat_id',
                'business_phone', 'business_email')


def init_imprint_batch(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS batch_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL DEFAULT 'impressum',
        status TEXT NOT NULL DEFAULT 'running', label TEXT NOT NULL DEFAULT '', options_json TEXT NOT NULL DEFAULT '{}',
        total INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL DEFAULT (datetime('now')), finished_at TEXT NOT NULL DEFAULT ''
      );
      CREATE TABLE IF NOT EXISTS batch_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL REFERENCES batch_runs(id) ON DELETE CASCADE,
        position INTEGER NOT NULL, input TEXT NOT NULL, domain TEXT NOT NULL, company_hint TEXT NOT NULL DEFAULT '',
        lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL,
        status TEXT NOT NULL DEFAULT 'pending', error TEXT NOT NULL DEFAULT '', log_json TEXT NOT NULL DEFAULT '[]',
        result_json TEXT NOT NULL DEFAULT '', duplicate_lead_id INTEGER, duplicate_reason TEXT NOT NULL DEFAULT '',
        review_status TEXT NOT NULL DEFAULT 'offen', started_at TEXT NOT NULL DEFAULT '', finished_at TEXT NOT NULL DEFAULT ''
      );
      CREATE INDEX IF NOT EXISTS idx_batch_items_run ON batch_items(run_id, status);
    ''')
    # 2.0.0-dev39 (M23): Grund einer Pause – „nutzer“ (bleibt pausiert) oder „neustart“ (wird automatisch fortgesetzt)
    if 'paused_reason' not in {r[1] for r in conn.execute('PRAGMA table_info(batch_runs)')}:
        conn.execute("ALTER TABLE batch_runs ADD COLUMN paused_reason TEXT NOT NULL DEFAULT ''")
    # 2.0.0-dev92 (AP07): Löschfrist für Personen im Ergebnis eines Breitenlaufs (Domains ohne CRM-Firma)
    if 'persons_until' not in {r[1] for r in conn.execute('PRAGMA table_info(batch_items)')}:
        conn.execute("ALTER TABLE batch_items ADD COLUMN persons_until TEXT NOT NULL DEFAULT ''")
    # 2.0.0-dev93 (AP08): Aufwand je Eintrag (Seiten, Bytes, Laufzeit, CPU) und Bezug zu Kandidaten für „Kosten je geprüftem Kontakt“
    have = {r[1] for r in conn.execute('PRAGMA table_info(batch_items)')}
    for col in ('pages', 'bytes', 'wall_ms', 'cpu_ms', 'candidate_run_id', 'contacts_confirmed'):
        if col not in have:
            conn.execute(f'ALTER TABLE batch_items ADD COLUMN {col} INTEGER NOT NULL DEFAULT 0')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_batch_items_candrun ON batch_items(candidate_run_id) WHERE candidate_run_id>0')
    conn.execute("CREATE INDEX IF NOT EXISTS idx_batch_items_persons ON batch_items(persons_until) WHERE persons_until<>''")
    conn.execute('CREATE INDEX IF NOT EXISTS idx_batch_items_domain ON batch_items(domain, status)')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_batch_items_queue ON batch_items(run_id, status, position)')  # nächster Eintrag ohne Sortieren


def recover_batches(conn):
    """Nach Neustart: laufende Einträge zurücksetzen; Läufe als „durch Neustart pausiert“ kennzeichnen. Beim Start der App
    werden sie automatisch fortgesetzt (resume_after_restart) – außer im Offline-Modus. Von dir pausierte Läufe bleiben pausiert."""
    conn.execute("UPDATE batch_items SET status='pending', started_at='' WHERE status='running'")
    conn.execute("UPDATE batch_runs SET status='paused', paused_reason='neustart' WHERE status='running'")


def resume_after_restart(db_path):
    """2.0.0-dev39 (M23): durch Neustart pausierte Sammelprüfungen fortsetzen. Gibt die Zahl der fortgesetzten Läufe zurück."""
    from . import netpolicy
    with connect(db_path) as conn:
        netpolicy.load(conn)
        if netpolicy.offline():
            return 0  # offline: warten, bis du wieder online gehst (Fortsetzen dann per Klick oder beim nächsten Start)
        ids = [r['id'] for r in conn.execute("SELECT id FROM batch_runs WHERE status='paused' AND paused_reason='neustart'")]
        ids += _daily_ready(conn, db_path)  # AP07: auf das Tagesbudget wartende Breitenläufe, sobald wieder Budget da ist
        for rid in ids:
            conn.execute("UPDATE batch_runs SET status='running', paused_reason='' WHERE id=?", (rid,))
        conn.commit()
    for rid in ids:
        start_runner(db_path, rid)
    return len(ids)


def _daily_ready(conn, db_path):
    from . import tenancy
    from .research import budget
    waiting = [r['id'] for r in conn.execute("SELECT id FROM batch_runs WHERE status='paused' AND paused_reason='tagesbudget'")]
    return waiting if waiting and not budget.daily_exhausted(tenancy.db_key(db_path)) else []


def resume_waiting(db_path):
    """AP07: Breitenläufe fortsetzen, die auf das Tagesbudget gewartet haben (Planer-Runde, Programmstart). → Zahl der Läufe."""
    from . import netpolicy
    with connect(db_path) as conn:
        netpolicy.load(conn)
        if netpolicy.offline():
            return 0
        ids = _daily_ready(conn, db_path)
        for rid in ids:
            conn.execute("UPDATE batch_runs SET status='running', paused_reason='' WHERE id=?", (rid,))
        conn.commit()
    for rid in ids:
        start_runner(db_path, rid)
    return len(ids)


def open_runs(conn):
    """Für „Heute“: laufende und durch Neustart pausierte Sammelprüfungen mit offenen Einträgen."""
    return conn.execute("""SELECT r.id, r.label, r.status, r.paused_reason,
                                  (SELECT COUNT(*) FROM batch_items i WHERE i.run_id=r.id AND i.status IN ('pending','running')) AS open,
                                  r.total FROM batch_runs r WHERE r.status='running' OR (r.status='paused' AND r.paused_reason='neustart')""").fetchall()


# ---------------------------------------------------------------- Eingabe

def parse_input(text='', csv_text='', lead_id=None, max_items=None):
    """Akzeptiert eine Domainliste (eine pro Zeile) oder CSV mit Spalte website/url/domain (+ optional company)."""
    items = []
    if csv_text:
        csv_text = csv_text.lstrip('﻿')
        header = csv_text.splitlines()[0] if csv_text.strip() else ''
        delimiter = max((';', ',', '\t'), key=header.count)  # Excel (DE) nutzt meist „;“
        reader = csv.DictReader(io.StringIO(csv_text), delimiter=delimiter)
        keys = {k.lower().strip(): k for k in (reader.fieldnames or []) if k}
        col = next((keys[k] for k in ('website', 'url', 'domain', 'webseite', 'homepage') if k in keys), None)
        name_col = next((keys[k] for k in ('company', 'firma', 'unternehmen', 'name') if k in keys), None)
        if not col:
            raise ValueError('CSV braucht eine Spalte „website“, „url“ oder „domain“.')
        for row in reader:
            items.append(((row.get(col) or '').strip(), (row.get(name_col) or '').strip() if name_col else ''))
    for line in (text or '').splitlines():
        line = line.strip().strip(',;')
        if line and not line.startswith('#'):
            items.append((line, ''))
    out, seen, rejected = [], set(), []
    for raw, hint in items:
        if not raw:
            continue
        domain = normalize_domain(raw)
        if not domain or '.' not in domain or not re.fullmatch(r'[a-z0-9äöüß.\-]+', domain):
            rejected.append(raw[:80])
            continue
        if domain in seen:
            continue
        seen.add(domain)
        out.append({'input': raw[:300], 'domain': domain, 'company_hint': hint[:200]})
    if not out:
        raise ValueError('Keine gültigen Domains gefunden.')
    limit = max_items or MAX_ITEMS
    if len(out) > limit:
        raise ValueError(f'Höchstens {limit:,} Domains pro Lauf ({len(out):,} angegeben).'.replace(',', '.'))
    return out, rejected


def create_run(conn, data, db_path, start=True):
    if not isinstance(data, dict) or set(data) - {'domains', 'csv', 'label', 'parallel', 'include_persons', 'lead_id'}:
        raise ValueError('Ungültige Batch-Optionen.')
    parallel = data.get('parallel', 2)
    if isinstance(parallel, bool) or parallel not in (1, 2, 3):
        raise ValueError('Parallelität: 1, 2 oder 3.')
    include_persons = data.get('include_persons', True)
    if not isinstance(include_persons, bool):
        raise ValueError('include_persons: true/false.')
    lead_id = data.get('lead_id')
    if lead_id is not None:
        lead = conn.execute('SELECT id, website, legal_name, company FROM leads WHERE id=?', (lead_id,)).fetchone() if isinstance(lead_id, int) else None
        if not lead or not lead['website']:
            raise ValueError('Firma nicht gefunden oder ohne Website.')
        items, rejected = parse_input(lead['website'])
        for item in items:
            item['company_hint'] = lead['legal_name'] or lead['company']
    else:
        text, csv_text = data.get('domains') or '', data.get('csv') or ''
        if not isinstance(text, str) or not isinstance(csv_text, str) or len(text) + len(csv_text) > 300_000:
            raise ValueError('Eingabe ungültig oder zu groß.')
        items, rejected = parse_input(text, csv_text)
    label = str(data.get('label') or '').strip()[:120] or f"{mehrzahl(len(items), 'Domain', 'Domains')} vom {dt.date.today().strftime('%d.%m.%Y')}"
    cur = conn.execute('INSERT INTO batch_runs(label, options_json, total) VALUES (?,?,?)',
                       (label, json.dumps({'parallel': parallel, 'include_persons': include_persons}), len(items)))
    run_id = cur.lastrowid
    skipped = 0
    for pos, item in enumerate(items, 1):
        hits = check_suppressed(conn, website=item['domain'], name=item['company_hint'])
        status, error = ('gesperrt', 'Auf der Sperrliste – nicht abgerufen.') if hits else ('pending', '')
        skipped += bool(hits)
        dup, reason = find_duplicate(conn, website=item['domain'], name=item['company_hint'])
        conn.execute('''INSERT INTO batch_items(run_id, position, input, domain, company_hint, lead_id, status, error, duplicate_lead_id, duplicate_reason)
                        VALUES (?,?,?,?,?,?,?,?,?,?)''',
                     (run_id, pos, item['input'], item['domain'], item['company_hint'], lead_id, status, error, dup or lead_id, reason or ('lead' if lead_id else '')))
    conn.commit()
    if start:
        start_runner(db_path, run_id)
    return {**run_detail(conn, run_id), 'rejected': rejected, 'skipped_suppressed': skipped}


# ---------------------------------------------------------------- AP07: Breitenlauf

def _clean_domains(pairs):
    out, seen, rejected = [], set(), 0
    from .research.identity import PLATFORM_DOMAINS
    for raw, hint in pairs:
        domain = normalize_domain(raw or '')
        if not domain or '.' not in domain or not re.fullmatch(r'[a-z0-9äöüß.\-]+', domain):
            rejected += bool(raw)
            continue
        if domain in seen or domain in PLATFORM_DOMAINS:
            continue  # Plattform selbst (facebook.com/…): kein eigenes Impressum der Firma; Unterseiten wie firma.jimdosite.com bleiben
        seen.add(domain)
        out.append({'input': str(raw)[:300], 'domain': domain, 'company_hint': (hint or '')[:200]})
    return out, rejected


def bestand_domains(conn, recheck=False):
    """Domains aus dem eigenen Bestand: CRM-Firmen mit Website, danach OpenStreetMap-Betriebe mit Website. Ohne ``recheck``
    entfallen Firmen mit Impressumsprüfung und Domains, die ein Lauf in den letzten RECHECK_DAYS Tagen schon ausgelesen hat."""
    pairs = []
    since = f'-{RECHECK_DAYS} days'
    done = set() if recheck else {r[0] for r in conn.execute(
        "SELECT DISTINCT domain FROM batch_items WHERE status IN ('done','kein_impressum') AND finished_at>=datetime('now',?)", (since,))}
    for r in conn.execute("SELECT company, website, imprint_checked_at FROM leads WHERE website<>'' ORDER BY id"):
        if recheck or not r['imprint_checked_at']:
            pairs.append((r['website'], r['company']))
    if conn.execute("SELECT 1 FROM sqlite_master WHERE name='osm_places'").fetchone():
        pairs += [(r['website'], r['name']) for r in conn.execute("SELECT name, website FROM osm_places WHERE website<>'' ORDER BY rowid")]
    items, _ = _clean_domains(pairs)
    return [i for i in items if i['domain'] not in done]


def create_wide_run(conn, data, db_path, start=True):
    """Breitenlauf anlegen. ``quelle``: 'bestand' (CRM + OpenStreetMap) oder 'liste' (domains/csv). Sperren werden beim
    Einreihen, vor dem Abruf und nach dem Abruf geprüft."""
    allowed = {'quelle', 'domains', 'csv', 'label', 'parallel', 'include_persons', 'erneut'}
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError('Ungültige Optionen für den Breitenlauf.')
    quelle = data.get('quelle', 'bestand')
    parallel = data.get('parallel', 2)
    if isinstance(parallel, bool) or parallel not in (1, 2, 3):
        raise ValueError('Parallelität: 1, 2 oder 3.')
    include_persons, recheck = data.get('include_persons', True), data.get('erneut', False)
    if not isinstance(include_persons, bool) or not isinstance(recheck, bool):
        raise ValueError('include_persons und erneut: true/false.')
    if quelle == 'bestand':
        items, rejected = bestand_domains(conn, recheck), []
        if not items:
            raise ValueError('Im Bestand gibt es keine (ungeprüften) Websites – erst Firmen oder OpenStreetMap-Betriebe einlesen.')
    elif quelle == 'liste':
        text, csv_text = data.get('domains') or '', data.get('csv') or ''
        if not isinstance(text, str) or not isinstance(csv_text, str) or len(text) + len(csv_text) > 40_000_000:
            raise ValueError('Eingabe ungültig oder zu groß (höchstens 40 MB).')
        parsed, rejected = parse_input(text, csv_text, max_items=MAX_WIDE)  # dieselbe Prüfung wie im kleinen Lauf
        items, _ = _clean_domains((i['input'], i['company_hint']) for i in parsed)
    else:
        raise ValueError('Quelle: bestand oder liste.')
    if len(items) > MAX_WIDE:
        raise ValueError(f'Höchstens {MAX_WIDE:,} Domains je Breitenlauf ({len(items):,} gefunden).'.replace(',', '.'))
    if not items:
        raise ValueError('Keine gültigen Domains gefunden.')
    from .workday import contact_lock
    leads = {}
    for r in conn.execute("SELECT * FROM leads WHERE website<>''"):
        leads.setdefault(normalize_domain(r['website']), r)
    label = str(data.get('label') or '').strip()[:120] or \
        f"Breitenlauf {len(items):,} Domains vom {dt.date.today().strftime('%d.%m.%Y')}".replace(',', '.')
    opts = {'parallel': parallel, 'include_persons': include_persons, 'quelle': quelle, 'seiten': WIDE_PAGES}
    run_id = conn.execute("INSERT INTO batch_runs(kind, label, options_json, total) VALUES ('breite',?,?,?)",
                          (label, json.dumps(opts), len(items))).lastrowid
    skipped, rows = 0, []
    for pos, item in enumerate(items, 1):
        lead = leads.get(item['domain'])
        blocked = check_suppressed(conn, website=item['domain'], name=item['company_hint']) or (lead is not None and contact_lock(conn, lead))
        skipped += bool(blocked)
        rows.append((run_id, pos, item['input'], item['domain'], item['company_hint'], lead['id'] if lead else None,
                     'gesperrt' if blocked else 'pending', 'Gesperrt – nicht abgerufen.' if blocked else '',
                     lead['id'] if lead else None, 'domain' if lead else ''))
        if len(rows) >= 5000:
            _insert_items(conn, rows)
            rows = []
    _insert_items(conn, rows)
    conn.commit()
    if start:
        start_runner(db_path, run_id)
    detail = run_detail(conn, run_id, limit=50)
    return {**detail, 'rejected': rejected[:50], 'rejected_count': len(rejected), 'skipped_suppressed': skipped}


def _insert_items(conn, rows):
    if rows:
        conn.executemany('''INSERT INTO batch_items(run_id, position, input, domain, company_hint, lead_id, status, error, duplicate_lead_id,
                            duplicate_reason) VALUES (?,?,?,?,?,?,?,?,?,?)''', rows)


def host_key(domain):
    """Registrierbare Domain als Drosselungsschlüssel: shop.firma.example und www.firma.example teilen sich einen Host."""
    parts = (domain or '').lower().strip('.').split('.')
    if parts and parts[0] == 'www':
        parts = parts[1:]
    return '.'.join(parts[-2:])


class HostGate:
    """Drosselung je Host über alle Arbeiter eines Prozesses: zwei Domains desselben Hosts starten frühestens HOST_INTERVAL
    Sekunden nacheinander. Innerhalb einer Domain wartet imprint.research_domain zusätzlich REQUEST_DELAY je Seite."""

    def __init__(self):
        self._next, self._lock = {}, threading.Lock()

    def wait(self, domain, interval=None):
        key, interval = host_key(domain), HOST_INTERVAL if interval is None else interval
        with self._lock:
            now = CLOCK()
            if len(self._next) > 50_000:  # alte Einträge verwerfen, damit 500.000 Domains den Speicher nicht füllen
                self._next = {k: v for k, v in self._next.items() if v > now}
            at = max(now, self._next.get(key, 0.0))
            self._next[key] = at + interval
        if at > now:
            WAIT(at - now)
        return at - now


GATE = HostGate()


def purge_persons(conn, now=None):
    """AP07: Personen im Ergebnis eines Breitenlaufs (Domains ohne CRM-Firma) nach Ablauf der Frist löschen. → Anzahl Einträge."""
    stamp = (now or dt.datetime.now(dt.timezone.utc)).strftime('%Y-%m-%d %H:%M:%S')
    rows = conn.execute("SELECT id FROM batch_items WHERE persons_until<>'' AND persons_until < ?", (stamp,)).fetchall()
    for r in rows:
        _strip_persons(conn, r['id'])
    if rows:
        _audit(conn, 'imprint', None, 'personen_abgelaufen', f'{mehrzahl(len(rows), "Ergebnis", "Ergebnisse")}: Personen nach Ablauf der Frist gelöscht')
    return len(rows)


def purge_locked_persons(conn):
    """AP07: Eine neue Sperre erreicht auch Personen, die noch im Ergebnis eines Breitenlaufs stehen."""
    from .workday import contact_lock
    n = 0
    for r in conn.execute("SELECT id, domain, company_hint, lead_id FROM batch_items WHERE persons_until<>''").fetchall():
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (r['lead_id'],)).fetchone() if r['lead_id'] else None
        if check_suppressed(conn, website=r['domain'], name=r['company_hint']) or (lead is not None and contact_lock(conn, lead)):
            _strip_persons(conn, r['id'])
            n += 1
    return n


def _strip_persons(conn, item_id, note='Personen gelöscht (Frist oder Sperre).'):
    row = conn.execute('SELECT result_json FROM batch_items WHERE id=?', (item_id,)).fetchone()
    result = json.loads(row['result_json']) if row and row['result_json'] else None
    if result is not None:
        result['representatives'] = []
        result.setdefault('warnings', []).append(note)
    conn.execute("UPDATE batch_items SET persons_until='', result_json=? WHERE id=?",
                 (json.dumps(result, ensure_ascii=False) if result is not None else '', item_id))


def _as_candidates(conn, lead_id, result, item_id=None):
    """Vertretungsberechtigte aus dem Impressum als Kandidaten mit Beleg v2 und Frist – nie direkt als CRM-Kontakt."""
    from .candidates import store_all
    people = [{'full_name': rep['name'], 'job_title': rep['evidence_refs']['job_title']['value'], 'role_hint': rep.get('role', ''),
               'source_url': result.get('imprint_url') or '', 'evidence': rep.get('excerpt', ''), 'method': rep.get('method', imprint.METHOD),
               'evidence_refs': rep['evidence_refs']}
              for rep in result.get('representatives') or [] if rep.get('evidence_refs')]
    if not people:
        return {'stored': 0, 'skipped': {}}
    run = conn.execute("""INSERT INTO contact_research_runs(lead_id, status, pages_json, warnings_json, finished_at)
                          VALUES (?, 'done', ?, '[]', datetime('now'))""",
                       (lead_id, json.dumps([result.get('imprint_url') or ''], ensure_ascii=False))).lastrowid
    if item_id:  # AP08: übernommene Kandidaten zählen als geprüfte Kontakte dieses Eintrags
        conn.execute('UPDATE batch_items SET candidate_run_id=? WHERE id=?', (run, item_id))
    return store_all(conn, run, lead_id, people)


def count_confirmed(conn, candidate_run_id):
    """AP08: Ein Mensch hat einen Kandidaten dieses Eintrags übernommen – nur der Zähler, keine Personendaten."""
    conn.execute('UPDATE batch_items SET contacts_confirmed=contacts_confirmed+1 WHERE candidate_run_id=?', (candidate_run_id,))


# ---------------------------------------------------------------- Ausführung

def start_runner(db_path, run_id):
    from . import tenancy
    key = (tenancy.db_key(db_path), run_id)  # SDQ-012: Lauf-Nummern gibt es in jeder Organisation – nur zusammen eindeutig
    with _LOCK:
        t = _RUNNERS.get(key)
        if t and t.is_alive():
            return False
        t = tenancy.thread(_run, db_path, args=(db_path, run_id), name=f'impressum-batch-{run_id}')
        _RUNNERS[key] = t
        t.start()
        return True


def wait_for(run_id, timeout=30, db_path=None):
    from . import tenancy
    want = tenancy.db_key(db_path) if db_path else None
    for (db, rid), t in list(_RUNNERS.items()):
        if rid == run_id and (want is None or db == want):
            t.join(timeout)


@contextlib.contextmanager
def _db(db_path, shared=None):
    """2.0.0-dev93 (AP08, R5.5): Ein Arbeiter des Breitenlaufs nutzt eine Verbindung für alle Einträge, statt je Eintrag drei
    neue zu öffnen. Jeder Block endet mit commit; bei einem Fehler wird zurückgerollt, die Verbindung bleibt nutzbar."""
    if shared is None:
        with connect(db_path) as conn:
            yield conn
        return
    try:
        yield shared
    except BaseException:
        shared.rollback()
        raise


def _next_item(db_path, run_id, shared=None):
    with _db(db_path, shared) as conn:
        run = conn.execute('SELECT status FROM batch_runs WHERE id=?', (run_id,)).fetchone()
        if not run or run['status'] != 'running':
            return None
        row = conn.execute("SELECT id FROM batch_items WHERE run_id=? AND status='pending' ORDER BY position LIMIT 1", (run_id,)).fetchone()
        if not row:
            return None
        cur = conn.execute("UPDATE batch_items SET status='running', started_at=datetime('now') WHERE id=? AND status='pending'", (row['id'],))
        conn.commit()
        return row['id'] if cur.rowcount else 'retry'


def _incomplete_status(result):
    return 'failed' if result.get('incomplete_reason') not in (None, '', 'budget') else 'kein_impressum'


def _process(db_path, item_id, include_persons):
    with connect(db_path) as conn:
        item = conn.execute('SELECT * FROM batch_items WHERE id=?', (item_id,)).fetchone()
        # 2.0.0-dev67 (R0.7): Sperre vor dem Abruf erneut prüfen – sie kann entstanden sein, während der Eintrag wartete
        blocked = check_suppressed(conn, website=item['domain'], name=item['company_hint'])
        if not blocked and item['lead_id']:
            from .workday import contact_lock
            lead = conn.execute('SELECT * FROM leads WHERE id=?', (item['lead_id'],)).fetchone()
            blocked = bool(lead and contact_lock(conn, lead))
        if blocked:
            conn.execute("""UPDATE batch_items SET status='gesperrt', error='Auf der Sperrliste – nicht abgerufen.', finished_at=datetime('now')
                            WHERE id=?""", (item_id,))
            conn.commit()
            return
    status, error, result, log = 'done', '', None, []
    try:
        result = imprint.research_domain(item['domain'], include_persons=include_persons, expected_company=item['company_hint'])
        log = result.get('log', [])
        if result['status'] != 'ok':
            status, error = _incomplete_status(result), result['warnings'][0]
    except CrawlError as exc:
        status, error = 'failed', str(exc)
    except Exception as exc:  # unerwartete Fehler: protokollieren, Lauf fortsetzen
        status, error = 'failed', f'Unerwarteter Fehler: {exc.__class__.__name__}'
    with connect(db_path) as conn:
        dup, reason = item['duplicate_lead_id'], item['duplicate_reason']
        suppressed = []
        if result and result.get('fields'):
            f = result['fields']
            val = lambda k: (f.get(k) or {}).get('value') or ''
            if not dup:
                dup, reason = find_duplicate(conn, website=item['domain'], name=val('legal_name'),
                                             register_court=val('register_court'), register_number=val('register_number'))
            suppressed = check_suppressed(conn, name=val('legal_name'), register_court=val('register_court'),
                                          register_number=val('register_number'), email=val('business_email'))
            if suppressed:
                status, error = 'gesperrt', 'Firma steht auf der Sperrliste (Name/Register/E-Mail) – keine Übernahme möglich.'
        conn.execute('''UPDATE batch_items SET status=?, error=?, result_json=?, log_json=?, duplicate_lead_id=?, duplicate_reason=?,
                        finished_at=datetime('now') WHERE id=?''',
                     (status, error[:500], json.dumps(result, ensure_ascii=False) if result else '', json.dumps(log, ensure_ascii=False),
                      dup, reason or '', item_id))
        conn.commit()


def _blocked(conn, item):
    """Sperre vor dem Abruf: Sperrliste (Domain, Name) und Kontaktsperre der verknüpften CRM-Firma."""
    if check_suppressed(conn, website=item['domain'], name=item['company_hint']):
        return True
    if item['lead_id']:
        from .workday import contact_lock
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (item['lead_id'],)).fetchone()
        return bool(lead and contact_lock(conn, lead))
    return False


def _pause_daily(conn, run_id, item_id=None):
    if item_id:
        conn.execute("UPDATE batch_items SET status='pending', started_at='', error='' WHERE id=?", (item_id,))
    conn.execute("UPDATE batch_runs SET status='paused', paused_reason='tagesbudget' WHERE id=? AND status='running'", (run_id,))
    conn.commit()


def _process_wide(db_path, run_id, item_id, include_persons, shared=None):
    """AP07: ein Eintrag des Breitenlaufs. Gibt 'tagesbudget' zurück, wenn das Tagesbudget den Abruf verhindert hat."""
    from .research import budget
    with _db(db_path, shared) as conn:
        item = conn.execute('SELECT * FROM batch_items WHERE id=?', (item_id,)).fetchone()
        if _blocked(conn, item):  # Sperre vor dem Abruf (kann entstanden sein, während der Eintrag wartete)
            conn.execute("""UPDATE batch_items SET status='gesperrt', error='Gesperrt – nicht abgerufen.', finished_at=datetime('now')
                            WHERE id=?""", (item_id,))
            conn.commit()
            return None
        prepaid = budget.daily_prepay(WIDE_PAGES)  # alle Seiten der Domain vorab: die Tagesgrenze teilt nie eine Domain
        if prepaid is None:
            _pause_daily(conn, run_id, item_id)
            return 'tagesbudget'
    GATE.wait(item['domain'])
    spent = budget.Budget(mode='quick', max_pages=WIDE_PAGES, max_hosts=2, max_seconds=120, max_bytes=10_000_000)
    spent.daily_prepaid, spent.daily_day = prepaid
    status, error, result, log = 'done', '', None, []
    t0, c0 = time.perf_counter(), time.thread_time()  # AP08: Aufwand ohne die Drosselpause
    try:
        with budget.use(spent):
            result = imprint.research_domain(item['domain'], include_persons=include_persons, expected_company=item['company_hint'])
        log = result.get('log', [])
        if result['status'] != 'ok':
            status, error = _incomplete_status(result), result['warnings'][0]
    except CrawlError as exc:
        status, error = 'failed', str(exc)
    except Exception as exc:  # unerwartete Fehler: protokollieren, Lauf fortsetzen
        status, error = 'failed', f'Unerwarteter Fehler: {exc.__class__.__name__}'
    finally:
        budget.daily_refund(spent)  # nicht genutzte Seiten (z. B. nur Startseite) zurück ins Tagesbudget
    cost = (spent.pages, spent.bytes, round((time.perf_counter() - t0) * 1000, 2), round((time.thread_time() - c0) * 1000, 2))
    with _db(db_path, shared) as conn:
        if spent.daily_refused and status != 'done':
            _pause_daily(conn, run_id, item_id)  # nicht gescheitert: läuft weiter, sobald wieder Tagesbudget da ist
            return 'tagesbudget'
        if spent.exhausted and status != 'done':
            log.append(f'Höchstens {WIDE_PAGES} Seiten je Domain – Teilergebnis.')
        persons_until, stored = '', 0
        if result and result.get('fields'):
            f = result['fields']
            val = lambda k: (f.get(k) or {}).get('value') or ''  # noqa: E731
            hit = check_suppressed(conn, name=val('legal_name'), register_court=val('register_court'),
                                   register_number=val('register_number'), email=val('business_email'))
            if hit or _blocked(conn, item):  # Sperre nach dem Abruf: nichts übernehmen, Personen verwerfen
                status, error = 'gesperrt', 'Firma gesperrt (Name/Register/E-Mail/Kontaktsperre) – nichts übernommen.'
                result['representatives'] = []
            elif item['lead_id']:
                for key in APPLY_FIELDS:  # Werte als ungeprüfte Feldbelege der CRM-Firma; die Firmendaten selbst ändern sich nicht
                    v = f.get(key)
                    if v and v.get('value'):
                        add_fact(conn, item['lead_id'], key, v['value'], result.get('source_type') or 'impressum_html',
                                 result.get('imprint_url') or '', v.get('excerpt', ''), v.get('method', imprint.METHOD),
                                 v.get('quality', 'mittel'), 'ungeprueft', item_id)
                if include_persons:
                    stored = _as_candidates(conn, item['lead_id'], result, item_id)['stored']
                result['representatives_as_candidates'] = stored
                result['representatives'] = []  # Personen stehen jetzt nur als Kandidaten (mit Frist) bei der Firma
            elif result.get('representatives'):
                from .candidates import ttl_days
                persons_until = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=ttl_days(conn))).strftime('%Y-%m-%d %H:%M:%S')
        if result is not None:
            result['budget'] = spent.summary()
        conn.execute('''UPDATE batch_items SET status=?, error=?, result_json=?, log_json=?, persons_until=?, pages=?, bytes=?, wall_ms=?,
                        cpu_ms=?, finished_at=datetime('now') WHERE id=?''',
                     (status, error[:500], json.dumps(result, ensure_ascii=False) if result else '', json.dumps(log, ensure_ascii=False),
                      persons_until, *cost, item_id))
        budget.save_usage(conn)
        conn.commit()
    return None


def _run(db_path, run_id):
    with connect(db_path) as conn:
        run = conn.execute('SELECT kind, options_json FROM batch_runs WHERE id=?', (run_id,)).fetchone()
    opts = json.loads(run['options_json']) if run else {}
    parallel, include_persons = opts.get('parallel', 2), opts.get('include_persons', True)
    wide = bool(run) and run['kind'] == 'breite'

    def worker():
        if not wide:
            while True:
                item_id = _next_item(db_path, run_id)
                if item_id is None:
                    return
                if item_id != 'retry':
                    _process(db_path, item_id, include_persons)
        with connect(db_path) as shared:  # AP08: eine Verbindung je Arbeiter
            while True:
                item_id = _next_item(db_path, run_id, shared)
                if item_id is None:
                    return
                if item_id == 'retry':
                    continue
                if _process_wide(db_path, run_id, item_id, include_persons, shared) == 'tagesbudget':
                    return

    from . import tenancy

    def tenant_worker():  # Pool-Threads übernehmen contextvars nicht: Mandant je Arbeiter setzen (Tagesbudget, Regel 8)
        with tenancy.use(db_path):
            worker()

    errors = []
    for _ in range(WORKER_ROUNDS):
        with ThreadPoolExecutor(max_workers=parallel) as pool:
            futures = [pool.submit(tenant_worker) for _ in range(parallel)]
        errors = [f.exception() for f in futures if f.exception() is not None]
        if not errors:
            break
        # Ein Arbeiter ist mit einem Fehler ausgestiegen (unter Windows z. B. kurz „database is locked“). Alle Arbeiter dieses
        # Laufs sind beendet: seine angefangenen Einträge zurück in die Warteschlange und eine neue Runde starten.
        _requeue_running(db_path, run_id)
        PAUSE(1)
    with connect(db_path) as conn:
        left = conn.execute("SELECT COUNT(*) FROM batch_items WHERE run_id=? AND status IN ('pending','running')", (run_id,)).fetchone()[0]
        if not left:
            conn.execute("UPDATE batch_runs SET status='done', finished_at=datetime('now') WHERE id=? AND status IN ('running','paused')", (run_id,))
        elif errors:  # Fehler bleibt: pausieren statt endlos „läuft“ anzeigen; Fortsetzen per Klick
            conn.execute("UPDATE batch_items SET status='pending', started_at='' WHERE run_id=? AND status='running'", (run_id,))
            conn.execute("UPDATE batch_runs SET status='paused', paused_reason='fehler' WHERE id=? AND status='running'", (run_id,))
            _audit(conn, 'batch_run', run_id, 'lauf_fehler', f'{type(errors[0]).__name__}: {errors[0]}'[:300])
        conn.commit()


WORKER_ROUNDS = 3  # so oft startet ein Lauf seine Arbeiter nach einem Fehler neu, bevor er mit Grund „fehler“ pausiert


def _requeue_running(db_path, run_id):
    for _ in range(5):
        try:
            with connect(db_path) as conn:
                conn.execute("UPDATE batch_items SET status='pending', started_at='' WHERE run_id=? AND status='running'", (run_id,))
                conn.commit()
            return
        except sqlite3.OperationalError:
            PAUSE(1)


def control_run(conn, run_id, action, db_path):
    run = conn.execute('SELECT * FROM batch_runs WHERE id=?', (run_id,)).fetchone()
    if not run:
        raise LookupError('Lauf nicht gefunden.')
    if action == 'pause':
        if run['status'] != 'running':
            raise ValueError('Nur laufende Aufträge können pausiert werden.')
        conn.execute("UPDATE batch_runs SET status='paused', paused_reason='nutzer' WHERE id=?", (run_id,))
    elif action == 'resume':
        if run['status'] != 'paused':
            raise ValueError('Nur pausierte Aufträge können fortgesetzt werden.')
        if run['paused_reason'] == 'quarantaene':
            raise ValueError('Nach einer Wiederherstellung in Quarantäne – die Verwaltung gibt sie unter Einstellungen → Sicherung frei.')
        conn.execute("UPDATE batch_runs SET status='running', paused_reason='' WHERE id=?", (run_id,))
        conn.commit()
        start_runner(db_path, run_id)
    elif action == 'cancel':
        if run['status'] in ('done', 'cancelled'):
            raise ValueError('Auftrag ist bereits beendet.')
        conn.execute("UPDATE batch_runs SET status='cancelled', finished_at=datetime('now') WHERE id=?", (run_id,))
        conn.execute("UPDATE batch_items SET status='abgebrochen' WHERE run_id=? AND status='pending'", (run_id,))
    elif action == 'retry_failed':
        if run['status'] == 'paused' and run['paused_reason'] == 'quarantaene':
            raise ValueError('Nach einer Wiederherstellung in Quarantäne – zuerst freigeben oder verwerfen.')
        conn.execute("UPDATE batch_items SET status='pending', error='' WHERE run_id=? AND status='failed'", (run_id,))
        conn.execute("UPDATE batch_runs SET status='running', finished_at='' WHERE id=?", (run_id,))
        conn.commit()
        start_runner(db_path, run_id)
    else:
        raise ValueError('Aktion: pause, resume, cancel oder retry_failed.')
    conn.commit()
    return run_detail(conn, run_id)


def release_quarantined(conn, run_id, release, db_path):
    """AP12 (F06): Sammelprüfung aus der Quarantäne nach einer Wiederherstellung freigeben oder verwerfen. Beim Freigeben wird
    jeder offene Eintrag sofort gegen die Sperren geprüft (und vor dem Abruf noch einmal in ``_process``)."""
    run = conn.execute('SELECT * FROM batch_runs WHERE id=?', (run_id,)).fetchone()
    if not run:
        raise LookupError('Lauf nicht gefunden.')
    if run['status'] != 'paused' or run['paused_reason'] != 'quarantaene':
        raise ValueError('Diese Sammelprüfung ist nicht in Quarantäne.')
    if not release:
        return control_run(conn, run_id, 'cancel', db_path)
    from .workday import contact_lock
    blocked = 0
    for item in conn.execute("SELECT * FROM batch_items WHERE run_id=? AND status='pending'", (run_id,)).fetchall():
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (item['lead_id'],)).fetchone() if item['lead_id'] else None
        if check_suppressed(conn, website=item['domain'], name=item['company_hint']) or (lead and contact_lock(conn, lead)):
            conn.execute("""UPDATE batch_items SET status='gesperrt', error='Auf der Sperrliste – bei der Freigabe nicht übernommen.',
                            finished_at=datetime('now') WHERE id=?""", (item['id'],))
            blocked += 1
    conn.execute("UPDATE batch_runs SET status='running', paused_reason='' WHERE id=?", (run_id,))
    conn.commit()
    start_runner(db_path, run_id)
    return {**run_detail(conn, run_id), 'blocked_on_release': blocked}


# ---------------------------------------------------------------- Ansicht

def _item_view(row):
    item = dict(row)
    item['result'] = json.loads(item.pop('result_json')) if item.get('result_json') else None
    item['log'] = json.loads(item.pop('log_json') or '[]')
    return item


def run_detail(conn, run_id, limit=None, offset=0):
    """Lauf mit Zählern (per SQL) und Einträgen. Breitenläufe liefern Einträge seitenweise (Vorgabe 200), sonst alle."""
    run = conn.execute('SELECT * FROM batch_runs WHERE id=?', (run_id,)).fetchone()
    if not run:
        raise LookupError('Lauf nicht gefunden.')
    out = dict(run)
    out['options'] = json.loads(out.pop('options_json'))
    counts = {r['status']: r['n'] for r in conn.execute('SELECT status, COUNT(*) AS n FROM batch_items WHERE run_id=? GROUP BY status', (run_id,))}
    if limit is None and run['kind'] == 'breite':
        limit = 200
    sql, args = 'SELECT * FROM batch_items WHERE run_id=? ORDER BY position', [run_id]
    if limit is not None:
        sql += ' LIMIT ? OFFSET ?'
        args += [int(limit), max(0, int(offset))]
    out['counts'] = counts
    out['processed'] = sum(v for k, v in counts.items() if k not in ('pending', 'running'))
    out['review_open'] = conn.execute("SELECT COUNT(*) FROM batch_items WHERE run_id=? AND status='done' AND review_status='offen'",
                                      (run_id,)).fetchone()[0]
    out['items'] = [_item_view(r) for r in conn.execute(sql, args)]
    out['page'] = {'offset': max(0, int(offset)), 'limit': limit, 'total': run['total']}
    if run['kind'] == 'breite':
        from .research import budget
        out['tagesbudget'] = budget.daily_usage(_db_key(conn))
    return out


def _db_key(conn):
    from . import tenancy
    return tenancy.conn_key(conn)


def run_rows(conn):
    rows = []
    for r in conn.execute('SELECT * FROM batch_runs ORDER BY id DESC LIMIT 50'):
        counts = {x['status']: x['n'] for x in conn.execute('SELECT status, COUNT(*) AS n FROM batch_items WHERE run_id=? GROUP BY status', (r['id'],))}
        review = conn.execute("SELECT COUNT(*) FROM batch_items WHERE run_id=? AND status='done' AND review_status='offen'", (r['id'],)).fetchone()[0]
        rows.append({**dict(r), 'counts': counts, 'review_open': review,
                     'processed': sum(v for k, v in counts.items() if k not in ('pending', 'running'))})
    return rows


# ---------------------------------------------------------------- Übernahme

def review_item(conn, item_id, data):
    allowed = {'decision', 'lead_id', 'fields', 'include_representatives', 'overwrite', 'entity_index'}
    if not isinstance(data, dict) or set(data) - allowed:
        raise ValueError('Ungültige Prüfentscheidung.')
    item = conn.execute('SELECT * FROM batch_items WHERE id=?', (item_id,)).fetchone()
    if not item:
        raise LookupError('Eintrag nicht gefunden.')
    if item['review_status'] != 'offen':
        raise ValueError('Eintrag wurde bereits geprüft.')
    decision = data.get('decision')
    if decision == 'verwerfen':
        conn.execute("UPDATE batch_items SET review_status='verworfen' WHERE id=?", (item_id,))
        conn.commit()
        return {'review_status': 'verworfen'}
    if decision not in ('neu', 'ergaenzen'):
        raise ValueError('Entscheidung: neu, ergaenzen oder verwerfen.')
    if item['status'] != 'done' or not item['result_json']:
        raise ValueError('Nur erfolgreich ausgelesene Impressen können übernommen werden.')
    result = json.loads(item['result_json'])
    fields = result.get('fields') or {}
    entity_index = data.get('entity_index', 0)
    entities = result.get('entities') or []
    ambiguous = result.get('needs_entity_choice', sum(not e.get('role') for e in entities) > 1)
    if ambiguous and 'entity_index' not in data:
        raise ValueError('Mehrere Gesellschaften erkannt. Bitte den Rechtsträger auswählen.')
    if 'entity_index' in data and (type(entity_index) is not int or not 0 <= entity_index < len(entities)):
        raise ValueError('Ungültige Gesellschaft gewählt.')
    related = [e for e in entities if e.get('role')]
    if entity_index or ambiguous:
        chosen = entities[entity_index]
        related = []
        fields = dict(legal_name={'value': chosen['name'], 'excerpt': chosen['excerpt'], 'method': imprint.METHOD, 'quality': 'mittel'},
                      legal_form={'value': chosen['legal_form'], 'excerpt': chosen['excerpt'], 'method': imprint.METHOD, 'quality': 'mittel'} if chosen.get('legal_form') else None)
        result = dict(result, representatives=[])
    selected = data.get('fields', [k for k in APPLY_FIELDS if fields.get(k)])
    if not isinstance(selected, list) or any(k not in APPLY_FIELDS for k in selected):
        raise ValueError('Ungültige Feldauswahl.')
    overwrite = data.get('overwrite', False)
    include_reps = data.get('include_representatives', True)
    if not isinstance(overwrite, bool) or not isinstance(include_reps, bool):
        raise ValueError('overwrite/include_representatives: true/false.')
    val = lambda k: (fields.get(k) or {}).get('value') or ''
    website = 'https://' + item['domain']
    assert_not_suppressed(conn, website=website, name=val('legal_name'), register_court=val('register_court'),
                          register_number=val('register_number'), email=val('business_email'))
    if decision == 'neu':
        dup, reason = find_duplicate(conn, website=website, name=val('legal_name'),
                                     register_court=val('register_court'), register_number=val('register_number'))
        if dup:
            raise ValueError(f'Firma existiert bereits als Firma #{dup} (Treffer über {reason}) – bitte „ergänzen“ wählen.')
        cur = conn.execute('''INSERT INTO leads(company, website, location, industry, offer, stage, permission, contact_route, next_step, next_date, note)
                              VALUES (?,?,?,'','',?,?,?,?,?,?)''',  # 2.0.0-dev13: Branche und Leistung unbekannt statt vorbelegt
                           (val('legal_name') or item['company_hint'] or item['domain'], website,
                            ' '.join(x for x in (val('zip'), val('city')) if x)[:160], 'recherche', 'unbekannt', 'unbekannt',
                            'Website prüfen und belegbaren Anlass dokumentieren', (dt.date.today() + dt.timedelta(days=2)).isoformat(),
                            'Aus Impressumsprüfung übernommen. Fund ist keine Kontakterlaubnis.'))
        lead_id = cur.lastrowid
    else:
        lead_id = data.get('lead_id') or item['duplicate_lead_id'] or item['lead_id']
        if not isinstance(lead_id, int) or not conn.execute('SELECT 1 FROM leads WHERE id=?', (lead_id,)).fetchone():
            raise ValueError('Zu ergänzende Firma angeben.')
        lead = conn.execute('SELECT permission, stage FROM leads WHERE id=?', (lead_id,)).fetchone()
        if lead['permission'] == 'nicht_kontaktieren' or lead['stage'] == 'gesperrt':
            raise ValueError('Firma ist gesperrt – keine Anreicherung.')
    source_type, source_url = result.get('source_type') or 'impressum_html', result.get('imprint_url') or ''
    lead = dict(conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone())
    applied, kept = [], []
    for key in APPLY_FIELDS:
        f = fields.get(key)
        if not f or not f.get('value'):
            continue
        chosen = key in selected
        add_fact(conn, lead_id, key, f['value'], source_type, source_url, f.get('excerpt', ''), f.get('method', imprint.METHOD),
                 f.get('quality', 'mittel'), 'bestaetigt' if chosen else 'ungeprueft', item_id)
        if not chosen:
            continue
        if lead.get(key) and lead[key] != f['value'] and not overwrite:
            kept.append(key)
            continue
        conn.execute(f'UPDATE leads SET {key}=? WHERE id=?', (f['value'], lead_id))
        applied.append(key)
    for ent in related:
        add_fact(conn, lead_id, 'related_entity', f"{ent['name']}{' (' + ent['role'] + ')' if ent.get('role') else ''}{' – ' + ent['register'] if ent.get('register') else ''}",
                 source_type, source_url, ent.get('excerpt', ''), imprint.METHOD, 'mittel', 'ungeprueft', item_id)
    add_fact(conn, lead_id, 'imprint_url', source_url, source_type, source_url, '', imprint.METHOD, 'hoch', 'bestaetigt', item_id)
    location_update = ' '.join(x for x in (lead.get('zip') or val('zip'), lead.get('city') or val('city')) if x)
    conn.execute("""UPDATE leads SET imprint_url=?, imprint_checked_at=?, location=CASE WHEN location='' OR location IS NULL THEN ? ELSE location END,
                    updated_at=datetime('now') WHERE id=?""", (source_url, result.get('checked_at', ''), location_update[:160], lead_id))
    persons = candidates_stored = 0
    wide = conn.execute('SELECT kind FROM batch_runs WHERE id=?', (item['run_id'],)).fetchone()['kind'] == 'breite'
    if wide:  # AP07: Breitenlauf – Personen nur als Kandidaten mit Beleg und Frist; die Prüfung dort entscheidet über das CRM
        if include_reps:
            candidates_stored = _as_candidates(conn, lead_id, result, item_id)['stored']
        _strip_persons(conn, item_id, 'Personen als Kandidaten bei der Firma abgelegt.' if candidates_stored else 'Personen nicht übernommen.')
    elif include_reps:
        for rep in result.get('representatives') or []:
            exists = conn.execute('SELECT id FROM decision_contacts WHERE lead_id=? AND lower(full_name)=lower(?)', (lead_id, rep['name'])).fetchone()
            add_fact(conn, lead_id, 'representative', f"{rep['name']} ({rep['role']})", source_type, source_url, rep['excerpt'], rep['method'], 'mittel', 'bestaetigt', item_id)
            if exists:
                continue
            cur = conn.execute('''INSERT INTO decision_contacts(lead_id, full_name, job_title, decision_role, source_url, note, data_provider,
                                  verification_status, verification_date, source_excerpt) VALUES (?,?,?,?,?,?,?,?,?,?)''',
                               (lead_id, rep['name'], f"{rep['role']} (laut Impressum)", 'unbekannt', source_url,
                                'Vertretungsberechtigt laut Impressum. Fachliche Zuständigkeit für das Projekt separat klären.',
                                'impressum', 'quelle_geprueft', dt.date.today().isoformat(), rep['excerpt'][:500]))
            add_privacy_record(conn, lead_id, cur.lastrowid, rep['name'], source_url)
            persons += 1
    conn.execute("UPDATE batch_items SET review_status='uebernommen', lead_id=? WHERE id=?", (lead_id, item_id))
    conn.execute('INSERT INTO activities(lead_id, activity_type, detail) VALUES (?,?,?)',
                 (lead_id, 'notiz', f"Impressum geprüft ({source_url}): {mehrzahl(len(applied), 'Feld', 'Felder')} übernommen" + (f", {mehrzahl(persons, 'Person', 'Personen')} mit Datenschutz-Nachweis" if persons else '')))
    _audit(conn, 'imprint', item_id, 'uebernommen', f'Firma {lead_id}: {", ".join(applied)}')
    conn.commit()
    return {'review_status': 'uebernommen', 'lead_id': lead_id, 'applied': applied, 'kept_existing': kept, 'persons_added': persons,
            'candidates_added': candidates_stored}


# ---------------------------------------------------------------- HTTP-Routen

def route_imprint(h, conn, method, route, query, db_path):
    if route == '/api/imprint/runs/breite' and method == 'POST':  # AP07: Breitenlauf aus Bestand oder großer Liste
        h._send(202, create_wide_run(conn, h._body(max_len=41_000_000), db_path))
        return True
    if route == '/api/imprint/runs':
        if method == 'GET':
            h._send(200, run_rows(conn))
            return True
        if method == 'POST':
            h._send(202, create_run(conn, h._body(max_len=400_000), db_path))
            return True
    m = re.fullmatch(r'/api/imprint/runs/(\d+)(?:/(pause|resume|cancel|retry_failed))?', route)
    if m:
        run_id = int(m.group(1))
        if method == 'GET' and not m.group(2):
            off, lim = query.get('offset', ['0'])[0], query.get('limit', [''])[0]
            h._send(200, run_detail(conn, run_id, limit=min(int(lim), 1000) if lim.isdigit() else None,
                                    offset=int(off) if off.isdigit() else 0))
            return True
        if method == 'POST' and m.group(2):
            h._send(200, control_run(conn, run_id, m.group(2), db_path))
            return True
    m = re.fullmatch(r'/api/imprint/items/(\d+)/review', route)
    if m and method == 'POST':
        h._send(200, review_item(conn, int(m.group(1)), h._body()))
        return True
    m = re.fullmatch(r'/api/leads/(\d+)/imprint', route)
    if m and method == 'POST':
        lid = int(m.group(1))
        lead = conn.execute('SELECT permission, stage FROM leads WHERE id=?', (lid,)).fetchone()
        if not lead:
            raise LookupError('Firma nicht gefunden.')
        if lead['permission'] == 'nicht_kontaktieren' or lead['stage'] == 'gesperrt':
            raise ValueError('Firma ist gesperrt.')
        h._send(202, create_run(conn, {'lead_id': lid, 'label': f'Firma #{lid}', 'parallel': 1}, db_path))
        return True
    return False


def route_company_data(h, conn, method, route, query):
    """Feldbelege, Sperrliste und Datenschutz-Nachweise."""
    from .company_data import (SUPPRESSION_KINDS, add_suppression, art14_text, facts_for_lead, mark_art14_informed,
                               privacy_rows, remove_suppression, set_fact_status, suppression_rows)
    m = re.fullmatch(r'/api/leads/(\d+)/facts', route)
    if m and method == 'GET':
        lid = int(m.group(1))
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()
        if not lead:
            raise LookupError('Firma nicht gefunden.')
        h._send(200, {'facts': facts_for_lead(conn, lid), 'privacy': privacy_rows(conn, lid),
                      'company': {k: lead[k] for k in ('legal_name', 'legal_form', 'street', 'zip', 'city', 'register_court',
                                                        'register_number', 'vat_id', 'business_phone', 'business_email',
                                                        'imprint_url', 'imprint_checked_at')}})
        return True
    m = re.fullmatch(r'/api/facts/(\d+)', route)
    if m and method == 'PATCH':
        body = h._body()
        if not isinstance(body, dict) or set(body) != {'status'}:
            raise ValueError('Erwartet: {status}.')
        h._send(200, set_fact_status(conn, int(m.group(1)), body['status']))
        return True
    if route == '/api/suppression':
        if method == 'GET':
            h._send(200, suppression_rows(conn))
            return True
        if method == 'POST':
            body = h._body()
            if not isinstance(body, dict) or set(body) - {'kind', 'value', 'reason'} or body.get('kind') not in SUPPRESSION_KINDS:
                raise ValueError('Erwartet: {kind: domain|name|email, value, reason}.')
            if body['kind'] == 'register':
                raise ValueError('Registersperren entstehen automatisch beim Sperren einer Firma.')
            value = str(body.get('value') or '').strip()[:200]
            norm = add_suppression(conn, body['kind'], value, str(body.get('reason') or 'manuell')[:300])
            if not norm:
                raise ValueError('Wert zu kurz oder ungültig.')
            _audit(conn, 'suppression', None, 'manuell_gesperrt', f"{body['kind']} {value}")
            conn.commit()
            h._send(201, {'saved': True, 'value': norm})
            return True
    m = re.fullmatch(r'/api/suppression/(\d+)', route)
    if m and method == 'DELETE':
        body = h._body()
        if not isinstance(body, dict) or set(body) != {'reason'}:
            raise ValueError('Begründung angeben: {reason}.')
        h._send(200, remove_suppression(conn, int(m.group(1)), str(body['reason'])))
        return True
    if route == '/api/privacy' and method == 'GET':
        lid = query.get('lead_id', [''])[0]
        h._send(200, privacy_rows(conn, int(lid) if lid.isdigit() else None))
        return True
    m = re.fullmatch(r'/api/privacy/(\d+)/extend', route)
    if m and method == 'POST':
        from .company_data import extend_retention
        h._send(200, extend_retention(conn, int(m.group(1)), h._body()))
        return True
    m = re.fullmatch(r'/api/privacy/(\d+)/(informed|art14)', route)
    if m:
        if m.group(2) == 'informed' and method == 'POST':
            body = h._body()
            if not isinstance(body, dict) or set(body) - {'date'}:
                raise ValueError('Erwartet: {date}.')
            h._send(200, mark_art14_informed(conn, int(m.group(1)), body.get('date')))
            return True
        if m.group(2) == 'art14' and method == 'GET':
            h._send(200, art14_text(conn, int(m.group(1))))
            return True
    return False
