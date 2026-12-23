"""Organisationsgraph der Firmenakte (Plan R4.1, R4.2, R4.6).

Abgleich mit dem Bestand (R4.1) – keine zweite CRM- oder Evidence-Datenbank:

- organization_ref  → ``leads`` (eigene Firmenakte) und ``org_refs`` (fremde Organisationen, z. B. Mutter laut GLEIF, mit LEI)
- person_candidate  → ``contact_candidates`` (R2.4, unverändert; Kandidaten bleiben außerhalb des CRM)
- Person im CRM     → ``decision_contacts``
- role_claim        → Beziehung ``works_for`` mit Rolle, Titel und Ebene (``relation_claims.role_key/title/level``)
- relation_claim    → ``relation_claims``
- evidence_ref      → Beleg v2 (R2.3) in ``relation_claims.evidence_json``: {feld: Beleg}; Prüfung mit ``research.evidence.check_ref``
- review_event      → ``claim_reviews`` (jede menschliche Entscheidung, auch Rücknahme)
- research_run      → ``research_jobs`` / ``contact_research_runs`` (Bestand); ein Claim nennt seine Herkunft in ``origin``
- source_document   → ``source_documents`` (R3.4, Prüfsumme und Art des Dokuments); jeder Beleg trägt Quelle, Prüfsumme und Fundstelle.
- Konzern (R3.3)    → ``register_docs.parent_reports`` (GLEIF Level 2) über ``sync_parents`` als Hypothesen.

Fremdschlüssel mit ON DELETE CASCADE: Wird eine Person (Löschfrist), ein Kandidat (Frist, Sperre) oder eine Firma gelöscht,
verschwinden ihre Kanten mit. Der Endpunkt jeder Kante ist genau eine Spalte (CHECK), damit jeder Verweis echt geprüft wird.

Invarianten (R4.2), durchgesetzt in ``add_claim`` und ``review`` – nicht nur in der Oberfläche:

1. Bestätigt wird nur durch einen Menschen (``review``) und nur mit vollständigem Beleg v2 für jedes Pflichtfeld.
   Zusätzlich verweigert ein Datenbank-Trigger jede bestätigte Kante ohne Beleg (``audit`` zählt Verstöße: Ziel 0).
2. ``reports_to`` nur mit Berichtslinienbeleg: ein Wortlaut wie „berichtet an“, „unterstellt“, „reports to“. Nie aus Titeln –
   ``derive`` legt keine Berichtslinie an, und ein Beleg, der nur einen Titel zitiert, wird abgewiesen.
3. ``direct_parent``/``ultimate_parent`` nur aus einer Meldung (GLEIF-Level-2-Datensatz oder Registerdokument). Eine
   Meldeausnahme (GLEIF „reporting exception“) wird als Ausnahme gespeichert, nie als Eigentum unterstellt.
4. Historisch und aktuell sind getrennt (``period``). Historische Kanten zählen nicht für Buying Center und Zyklenprüfung.
5. Zyklen sind nur in Hierarchien verboten: ``reports_to`` und Konzernkanten (``direct_parent`` ∪ ``ultimate_parent``).
6. Sperre: Für gesperrte Firmen entstehen keine Personenkanten; eine neue Sperre löscht sie (``purge_lead_people``).
   Organisationskanten (Konzern) sind keine Personendaten und bleiben.
"""
from __future__ import annotations

import json
import re
import unicodedata

from .research.evidence import check_ref, text_ref
from .texte import mehrzahl

KINDS = {
    # Art: (Bezeichnung, erlaubte Quellen, erlaubte Ziele, Pflichtbelege, Hierarchie)
    'works_for': ('arbeitet für', ('contact', 'cand'), ('lead',), ('full_name', 'job_title'), False),
    'member_of': ('gehört zu', ('contact', 'cand'), ('unit',), ('department',), False),
    'reports_to': ('berichtet an', ('contact', 'cand'), ('contact', 'cand'), ('reports_to',), True),
    'direct_parent': ('direkte Mutter', ('lead', 'org'), ('lead', 'org'), ('parent',), True),
    'ultimate_parent': ('oberste Mutter', ('lead', 'org'), ('lead', 'org'), ('parent',), True),
}
STATUSES = ('hypothese', 'bestaetigt', 'verworfen')
PERIODS = ('aktuell', 'historisch')
ORIGINS = ('recherche', 'manuell', 'gleif_rr', 'registerdokument')
PARENT_ORIGINS = ('gleif_rr', 'registerdokument')
DECISIONS = {'confirm': 'bestaetigt', 'reject': 'verworfen', 'reopen': 'hypothese'}
NODE_KINDS = ('lead', 'org', 'unit', 'contact', 'cand')
COLUMN = {'lead': 'lead_id', 'org': 'org_id', 'unit': 'unit_id', 'contact': 'contact_id', 'cand': 'candidate_id'}
SRC_KINDS = ('contact', 'cand', 'lead', 'org')
DST_KINDS = ('lead', 'org', 'unit', 'contact', 'cand')
PERSON_KINDS = ('contact', 'cand')
EXTRACTOR = 'org-graph-v1'
# Berichtslinie nur aus ausdrücklichem Wortlaut – Titel wie „Leitung Marketing“ beweisen keine Hierarchie (Planregel)
REPORTING_RE = re.compile(r'\bberichte(?:t|n|te|ten)?\s+(?:direkt\s+)?an\b|\bunterstellt\b|\bvorgesetzte[rn]?\b|\breports?\s+(?:directly\s+)?to\b|'
                          r'\bberichtslinie\b|\bführungskraft\s+von\b|\bdisziplinarisch\b', re.I)
EXCEPTION_REASONS = ('NO_KNOWN_PERSON', 'NATURAL_PERSONS', 'NON_CONSOLIDATING', 'NO_LEI', 'BINDING_LEGAL_COMMITMENTS',
                     'LEGAL_OBSTACLES', 'DISCLOSURE_DETRIMENTAL', 'DETRIMENT_NOT_EXCLUDED', 'CONSENT_NOT_OBTAINED')


# ---------------------------------------------------------------- Schema (R4.1)

def _migrate(conn, step):
    """Alle Schritte mit festem SQL-Text (prüfbar für tools/sql_inventory.py); ``step(i)`` vor jedem Schritt (Rollback-Test)."""
    step(0)
    conn.execute('''CREATE TABLE IF NOT EXISTS org_units (
         id INTEGER PRIMARY KEY AUTOINCREMENT,
         lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
         name TEXT NOT NULL, name_norm TEXT NOT NULL,
         created_at TEXT NOT NULL DEFAULT (datetime('now')),
         UNIQUE(lead_id, name_norm))''')
    step(1)
    conn.execute('''CREATE TABLE IF NOT EXISTS org_refs (
         id INTEGER PRIMARY KEY AUTOINCREMENT,
         lei TEXT NOT NULL DEFAULT '', name TEXT NOT NULL, country TEXT NOT NULL DEFAULT '',
         lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL,
         source TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')))''')
    step(2)
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_org_refs_lei ON org_refs(lei) WHERE lei<>''")
    step(3)
    conn.execute('''CREATE TABLE IF NOT EXISTS relation_claims (
         id INTEGER PRIMARY KEY AUTOINCREMENT,
         lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
         kind TEXT NOT NULL CHECK (kind IN ('works_for','member_of','reports_to','direct_parent','ultimate_parent')),
         src_contact_id INTEGER REFERENCES decision_contacts(id) ON DELETE CASCADE,
         src_candidate_id INTEGER REFERENCES contact_candidates(id) ON DELETE CASCADE,
         src_lead_id INTEGER REFERENCES leads(id) ON DELETE CASCADE,
         src_org_id INTEGER REFERENCES org_refs(id) ON DELETE CASCADE,
         dst_lead_id INTEGER REFERENCES leads(id) ON DELETE CASCADE,
         dst_org_id INTEGER REFERENCES org_refs(id) ON DELETE CASCADE,
         dst_unit_id INTEGER REFERENCES org_units(id) ON DELETE CASCADE,
         dst_contact_id INTEGER REFERENCES decision_contacts(id) ON DELETE CASCADE,
         dst_candidate_id INTEGER REFERENCES contact_candidates(id) ON DELETE CASCADE,
         status TEXT NOT NULL DEFAULT 'hypothese' CHECK (status IN ('hypothese','bestaetigt','verworfen')),
         period TEXT NOT NULL DEFAULT 'aktuell' CHECK (period IN ('aktuell','historisch')),
         role_key TEXT NOT NULL DEFAULT '', title TEXT NOT NULL DEFAULT '', level TEXT NOT NULL DEFAULT '',
         origin TEXT NOT NULL CHECK (origin IN ('recherche','manuell','gleif_rr','registerdokument')),
         evidence_json TEXT NOT NULL DEFAULT '{}', exception TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '',
         claim_key TEXT NOT NULL UNIQUE,
         created_at TEXT NOT NULL DEFAULT (datetime('now')), updated_at TEXT NOT NULL DEFAULT (datetime('now')),
         reviewed_at TEXT NOT NULL DEFAULT '',
         CHECK ((src_contact_id IS NOT NULL) + (src_candidate_id IS NOT NULL) + (src_lead_id IS NOT NULL) + (src_org_id IS NOT NULL) = 1),
         CHECK ((dst_lead_id IS NOT NULL) + (dst_org_id IS NOT NULL) + (dst_unit_id IS NOT NULL) + (dst_contact_id IS NOT NULL)
                + (dst_candidate_id IS NOT NULL) = 1))''')
    step(4)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_lead ON relation_claims(lead_id, kind, status)')
    step(5)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_src_contact ON relation_claims(src_contact_id)')
    step(6)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_src_cand ON relation_claims(src_candidate_id)')
    step(7)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_dst_contact ON relation_claims(dst_contact_id)')
    step(8)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_dst_cand ON relation_claims(dst_candidate_id)')
    step(9)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_dst_unit ON relation_claims(dst_unit_id)')
    step(10)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_relation_claims_org ON relation_claims(src_org_id, dst_org_id)')
    step(11)
    conn.execute('''CREATE TABLE IF NOT EXISTS claim_reviews (
         id INTEGER PRIMARY KEY AUTOINCREMENT,
         claim_id INTEGER NOT NULL REFERENCES relation_claims(id) ON DELETE CASCADE,
         decision TEXT NOT NULL, old_status TEXT NOT NULL, new_status TEXT NOT NULL,
         actor TEXT NOT NULL DEFAULT '', note TEXT NOT NULL DEFAULT '', at TEXT NOT NULL DEFAULT (datetime('now')))''')
    step(12)
    conn.execute('CREATE INDEX IF NOT EXISTS idx_claim_reviews_claim ON claim_reviews(claim_id)')
    step(13)
    conn.execute('''CREATE TRIGGER IF NOT EXISTS trg_relation_claims_confirm_ins BEFORE INSERT ON relation_claims
         WHEN NEW.status='bestaetigt' AND (NEW.evidence_json IS NULL OR NEW.evidence_json IN ('', '{}'))
         BEGIN SELECT RAISE(ABORT, 'Bestätigte Kante ohne Beleg'); END''')
    step(14)
    conn.execute('''CREATE TRIGGER IF NOT EXISTS trg_relation_claims_confirm_upd BEFORE UPDATE ON relation_claims
         WHEN NEW.status='bestaetigt' AND (NEW.evidence_json IS NULL OR NEW.evidence_json IN ('', '{}'))
         BEGIN SELECT RAISE(ABORT, 'Bestätigte Kante ohne Beleg'); END''')


SCHEMA_STEPS = 15

TABLES = ('org_units', 'org_refs', 'relation_claims', 'claim_reviews')


def init_org_graph(conn, _fail_after=None):
    """Atomare, nicht zerstörende Migration: alles oder nichts (SAVEPOINT). ``_fail_after`` nur für den Rollback-Test."""
    if conn.in_transaction:
        conn.commit()
    conn.execute('SAVEPOINT org_graph_migration')
    def step(i):
        if _fail_after is not None and i == _fail_after:
            raise RuntimeError('Testabbruch der Migration')
    try:
        _migrate(conn, step)
    except Exception:
        conn.execute('ROLLBACK TO org_graph_migration')
        conn.execute('RELEASE org_graph_migration')
        raise
    conn.execute('RELEASE org_graph_migration')


# ---------------------------------------------------------------- Hilfen

class GraphError(ValueError):
    status = 400


def _norm(text):
    t = unicodedata.normalize('NFKC', str(text or '')).casefold().replace('ß', 'ss')
    return re.sub(r'\s+', ' ', t).strip()


def _lead(conn, lead_id):
    row = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    if not row:
        raise LookupError('Firma nicht gefunden.')
    return row


def lock_reason(conn, lead):
    from .workday import contact_lock
    return contact_lock(conn, lead)


def parse_node(ref):
    """'contact:7' → ('contact', 7)."""
    m = re.fullmatch(r'(lead|org|unit|contact|cand):(\d{1,12})', str(ref or ''))
    if not m:
        raise GraphError(f'Ungültiger Knoten: {str(ref)[:40]}')
    return m.group(1), int(m.group(2))


def _endpoint(row, side):
    for kind, col in COLUMN.items():
        value = row[f'{side}_{col}'] if f'{side}_{col}' in row.keys() else None
        if value is not None:
            return kind, value
    raise GraphError('Kante ohne Endpunkt')


def node_id(kind, ident):
    return f'{kind}:{ident}'


def _person_row(conn, kind, ident):
    table = 'decision_contacts' if kind == 'contact' else 'contact_candidates'
    return conn.execute(f'SELECT * FROM {table} WHERE id=?', (ident,)).fetchone()


def _check_node(conn, lead_id, kind, ident):
    """Knoten existiert und gehört (bei Personen, Abteilungen) zu dieser Firmenakte."""
    if kind == 'lead':
        row = conn.execute('SELECT id FROM leads WHERE id=?', (ident,)).fetchone()
    elif kind == 'org':
        row = conn.execute('SELECT id FROM org_refs WHERE id=?', (ident,)).fetchone()
    elif kind == 'unit':
        row = conn.execute('SELECT id FROM org_units WHERE id=? AND lead_id=?', (ident, lead_id)).fetchone()
    else:
        row = _person_row(conn, kind, ident)
        if row is not None and row['lead_id'] != lead_id:
            raise GraphError('Die Person gehört zu einer anderen Firma.')
    if row is None:
        raise GraphError(f'Knoten {kind}:{ident} nicht gefunden.')


def _person_key(conn, kind, ident):
    """Identität einer Person innerhalb der Firmenakte: Name normalisiert. Wird ein Kandidat ins CRM übernommen,
    behält die Kante ihren Schlüssel und damit ihre Prüfhistorie."""
    row = _person_row(conn, kind, ident)
    return 'p:' + _norm(row['full_name']) if row else f'{kind}:{ident}'


def _key_part(conn, kind, ident):
    return _person_key(conn, kind, ident) if kind in PERSON_KINDS else f'{kind}:{ident}'


def claim_key(conn, lead_id, kind, src, dst, period):
    return '|'.join((str(lead_id), kind, _key_part(conn, *src), _key_part(conn, *dst), period))


def evidence_problems(kind, refs):
    """Fehlende oder unvollständige Pflichtbelege einer Kante (leer = vollständig)."""
    refs = refs if isinstance(refs, dict) else {}
    out = []
    for name in KINDS[kind][3]:
        errs = check_ref(refs.get(name))
        if errs:
            out.append(f'{name}: {", ".join(errs)}')
    if kind == 'reports_to' and not out:
        quote = str(((refs.get('reports_to') or {}).get('locator') or {}).get('quote', ''))
        if not REPORTING_RE.search(quote):
            out.append('reports_to: Wortlaut nennt keine Berichtslinie (Titel beweisen keine Hierarchie)')
    return out


def manual_ref(field, value, quote, source_url):
    """Beleg v2 aus einer von Hand übernommenen Fundstelle: Quelle (URL) + wörtliches Zitat, das den Wert enthält."""
    quote = re.sub(r'\s+', ' ', str(quote or '')).strip()[:600]
    url = str(source_url or '').strip()
    if not re.match(r'https?://\S+$', url) or len(url) > 500:
        raise GraphError('Beleg: Quelle als http(s)-Adresse angeben.')
    if not quote:
        raise GraphError('Beleg: Wortlaut der Fundstelle angeben.')
    ref = text_ref(field, value, quote, url, 'manuell-v1', basis='zitat')
    if ref is None:
        raise GraphError('Beleg: Der Wortlaut muss den Wert enthalten.')
    return ref


# ---------------------------------------------------------------- Zyklen (Invariante 5)

HIERARCHY_GROUPS = {'reports_to': ('reports_to',), 'direct_parent': ('direct_parent', 'ultimate_parent'),
                    'ultimate_parent': ('direct_parent', 'ultimate_parent')}


def _identity(conn, kind, ident):
    """Knotenidentität für Zyklen: Personen über ihren Namen (Kandidat und CRM-Kontakt derselben Person sind ein Knoten),
    Organisationen mit Akte über die Akte."""
    if kind in PERSON_KINDS:
        row = _person_row(conn, kind, ident)
        return f"{row['lead_id']}|{_person_key(conn, kind, ident)}" if row else f'{kind}:{ident}'
    if kind == 'org':
        row = conn.execute('SELECT lead_id FROM org_refs WHERE id=?', (ident,)).fetchone()
        if row and row['lead_id']:
            return f'lead:{row["lead_id"]}'
    return f'{kind}:{ident}'


def hierarchy_edges(conn, kind, exclude_id=None):
    """Aktuelle, nicht verworfene Kanten der Hierarchie als (von, nach)-Identitäten."""
    kinds = HIERARCHY_GROUPS[kind]
    rows = conn.execute(f"SELECT * FROM relation_claims WHERE kind IN ({','.join('?' * len(kinds))}) AND period='aktuell' "
                        "AND status<>'verworfen' AND id<>?", (*kinds, exclude_id or 0)).fetchall()
    return [(_identity(conn, *_endpoint(r, 'src')), _identity(conn, *_endpoint(r, 'dst'))) for r in rows]


def creates_cycle(edges, a, b):
    """Würde die Kante a→b mit ``edges`` einen Zyklus schließen? (b erreicht a)"""
    if a == b:
        return True
    nxt = {}
    for x, y in edges:
        nxt.setdefault(x, set()).add(y)
    seen, stack = set(), [b]
    while stack:
        cur = stack.pop()
        if cur == a:
            return True
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(nxt.get(cur, ()))
    return False


def has_cycle(edges):
    nxt = {}
    for x, y in edges:
        nxt.setdefault(x, set()).add(y)
    state = {}
    for start in list(nxt):
        if state.get(start):
            continue
        stack = [(start, iter(nxt.get(start, ())))]
        state[start] = 1
        while stack:
            node, it = stack[-1]
            child = next(it, None)
            if child is None:
                state[node] = 2
                stack.pop()
            elif state.get(child) == 1:
                return True
            elif not state.get(child):
                state[child] = 1
                stack.append((child, iter(nxt.get(child, ()))))
    return False


# ---------------------------------------------------------------- Kanten anlegen (R4.2)

def add_claim(conn, lead_id, kind, src, dst, *, evidence=None, origin='manuell', period='aktuell', role_key='', title='',
              level='', exception='', note=''):
    """Einziger Weg, eine Kante anzulegen oder zu aktualisieren. Neue Kanten sind immer Hypothesen.
    → (id, angelegt: bool). Wirft GraphError bei Verstoß gegen eine Invariante."""
    if kind not in KINDS:
        raise GraphError('Unbekannte Beziehungsart.')
    if period not in PERIODS:
        raise GraphError('Zeitraum: aktuell oder historisch.')
    if origin not in ORIGINS:
        raise GraphError('Unbekannte Herkunft.')
    _label, src_kinds, dst_kinds, _req, _hier = KINDS[kind]
    if src[0] not in src_kinds or dst[0] not in dst_kinds:
        raise GraphError(f'{KINDS[kind][0]}: unzulässige Knotenarten.')
    lead = _lead(conn, lead_id)
    _check_node(conn, lead_id, *src)
    _check_node(conn, lead_id, *dst)
    if kind == 'works_for' and dst != ('lead', lead_id):
        raise GraphError('arbeitet für: Ziel ist die Firma dieser Akte.')
    if src[0] in PERSON_KINDS or dst[0] in PERSON_KINDS:
        reason = lock_reason(conn, lead)
        if reason:
            from .workday import ContactLocked
            raise ContactLocked(f'Kontaktsperre ({reason}): keine Personenbeziehungen für diese Firma.')
    if kind in ('direct_parent', 'ultimate_parent'):
        if origin not in PARENT_ORIGINS:
            raise GraphError('Konzernbeziehungen nur aus einer Meldung (GLEIF Level 2 oder Registerdokument).')
        if exception and exception not in EXCEPTION_REASONS:
            raise GraphError('Unbekannter Grund der Meldeausnahme.')
        if ('lead', lead_id) not in (src, dst) and not _touches_lead_org(conn, lead_id, src, dst):
            raise GraphError('Konzernbeziehung gehört nicht zu dieser Firma.')
    refs = evidence if isinstance(evidence, dict) else {}
    problems = evidence_problems(kind, refs)
    if kind == 'reports_to' and not problems:
        quote = _norm(((refs['reports_to'].get('locator') or {}).get('quote', '')))
        names = [_person_row(conn, *n)['full_name'] for n in (src, dst)]
        if not all(_norm(n) in quote for n in names):
            problems = ['reports_to: Wortlaut nennt nicht beide Personen']
    if kind == 'reports_to' and problems:
        raise GraphError('Berichtslinie nur mit Beleg: ' + '; '.join(problems))
    if kind in ('direct_parent', 'ultimate_parent') and problems:
        raise GraphError('Konzernbeziehung nur mit Fundstelle in der Meldung: ' + '; '.join(problems))
    if KINDS[kind][4] and period == 'aktuell':
        a, b = _identity(conn, *src), _identity(conn, *dst)
        if creates_cycle(hierarchy_edges(conn, kind), a, b):
            raise GraphError(f'{KINDS[kind][0]}: Diese Kante würde einen Zyklus bilden.')
    key = claim_key(conn, lead_id, kind, src, dst, period)
    cols = {f'src_{COLUMN[src[0]]}': src[1], f'dst_{COLUMN[dst[0]]}': dst[1]}
    existing = conn.execute('SELECT * FROM relation_claims WHERE claim_key=?', (key,)).fetchone()
    ev = json.dumps(refs, ensure_ascii=False, sort_keys=True)
    if existing:
        # R6.9 (dev101): Personen werden über den Namen erkannt. Ein Kandidat darf auf seinen CRM-Kontakt umgehängt werden, eine
        # Kante eines CRM-Kontakts aber nie auf einen anderen gleichnamigen CRM-Kontakt (z. B. nach dem Zusammenführen zweier Firmen):
        # sonst verschmelzen zwei Personen – Rolle, Beleg und Prüfstatus der einen gingen auf die andere über.
        for side, node in (('src', src), ('dst', dst)):
            had = existing[f'{side}_contact_id']
            if had and node[0] == 'contact' and node[1] != had:
                raise GraphError('Gleichnamige Personen in dieser Akte: Die Kante gehört schon zu einem anderen CRM-Kontakt. '
                                 'Bitte prüfen, ob es dieselbe Person ist, und die Dublette von Hand bereinigen.')
        # Kandidat → CRM-Kontakt: Endpunkt umhängen, Status und Prüfhistorie bleiben. Belege werden nur ergänzt.
        sets = {f'src_{COLUMN[k]}': None for k in SRC_KINDS} | {f'dst_{COLUMN[k]}': None for k in DST_KINDS} | cols
        old = json.loads(existing['evidence_json'] or '{}')
        merged = refs if not problems or evidence_problems(kind, old) else old
        sets |= {'evidence_json': json.dumps(merged, ensure_ascii=False, sort_keys=True), 'role_key': role_key or existing['role_key'],
                 'title': title or existing['title'], 'level': level or existing['level'], 'note': note or existing['note'],
                 'exception': exception or existing['exception']}
        if existing['status'] == 'bestaetigt' and evidence_problems(kind, merged):
            sets['status'] = 'hypothese'  # Beleg nicht mehr vollständig → nicht mehr bestätigt
        conn.execute(f"UPDATE relation_claims SET {', '.join(f'{k}=?' for k in sets)}, updated_at=datetime('now') WHERE id=?",
                     (*sets.values(), existing['id']))
        return existing['id'], False
    names = ['lead_id', 'kind', *cols, 'status', 'period', 'role_key', 'title', 'level', 'origin', 'evidence_json', 'exception',
             'note', 'claim_key']
    vals = [lead_id, kind, *cols.values(), 'hypothese', period, role_key[:60], title[:200], level[:20], origin, ev,
            exception, note[:300], key]
    cur = conn.execute(f'INSERT INTO relation_claims ({", ".join(names)}) VALUES ({", ".join("?" * len(names))})', vals)
    return cur.lastrowid, True


def _touches_lead_org(conn, lead_id, src, dst):
    for kind, ident in (src, dst):
        if kind == 'org' and conn.execute('SELECT 1 FROM org_refs WHERE id=? AND lead_id=?', (ident, lead_id)).fetchone():
            return True
    return False


def ensure_unit(conn, lead_id, name):
    name = re.sub(r'\s+', ' ', str(name or '')).strip()[:80]
    norm = _norm(name)
    if not norm or norm == 'unklar':
        return None
    conn.execute('INSERT OR IGNORE INTO org_units(lead_id, name, name_norm) VALUES (?,?,?)', (lead_id, name, norm))
    return conn.execute('SELECT id FROM org_units WHERE lead_id=? AND name_norm=?', (lead_id, norm)).fetchone()['id']


def ensure_org(conn, name, lei='', country='', lead_id=None, source=''):
    """Fremde Organisation (z. B. Mutter laut GLEIF). Mit LEI eindeutig."""
    name = re.sub(r'\s+', ' ', str(name or '')).strip()[:200]
    lei = str(lei or '').strip().upper()
    if not name:
        raise GraphError('Organisation ohne Namen.')
    if lei and not re.fullmatch(r'[A-Z0-9]{18}[0-9]{2}', lei):
        raise GraphError('LEI ungültig (20 Zeichen).')
    if lei:
        row = conn.execute('SELECT id FROM org_refs WHERE lei=?', (lei,)).fetchone()
        if row:
            if lead_id:
                conn.execute('UPDATE org_refs SET lead_id=COALESCE(lead_id, ?) WHERE id=?', (lead_id, row['id']))
            return row['id']
    elif not lead_id and source:  # ohne LEI (z. B. Gesellschafter aus einem Registerdokument): gleicher Name und gleiche Herkunft = derselbe Knoten
        row = conn.execute("SELECT id FROM org_refs WHERE lei='' AND lead_id IS NULL AND name=? AND source=?",
                           (name, str(source)[:120])).fetchone()
        if row:
            return row['id']
    if lead_id:  # eigene Firmenakte: ein Knoten je Firma; eine später bekannte LEI wird nachgetragen statt doppelt angelegt
        row = conn.execute("SELECT id, lei FROM org_refs WHERE lead_id=? AND (lei='' OR lei=?) ORDER BY id LIMIT 1", (lead_id, lei)).fetchone()
        if row:
            if lei and not row['lei']:
                conn.execute('UPDATE org_refs SET lei=? WHERE id=?', (lei, row['id']))
            return row['id']
    cur = conn.execute('INSERT INTO org_refs(lei, name, country, lead_id, source) VALUES (?,?,?,?,?)',
                       (lei, name, str(country or '')[:2].upper(), lead_id, str(source or '')[:120]))
    return cur.lastrowid


def add_parent_from_report(conn, lead_id, kind, parent, evidence, origin='gleif_rr', exception='', own_lei='', source=''):
    """Konzernkante aus einer Meldung (GLEIF Level 2 RR-CDF oder Registerdokument). ``parent``: {'name', 'lei', 'country'}.
    ``evidence``: {'parent': Beleg} oder wie ``register_docs.parent_reports`` {kind: Beleg}.
    Bei einer Meldeausnahme ohne gemeldete Mutter (``parent`` None) entsteht keine Kante → None; die Ausnahme zeigt die Firmenakte."""
    if kind not in ('direct_parent', 'ultimate_parent'):
        raise GraphError('Nur direkte oder oberste Mutter.')
    if not parent:
        return None
    evidence = dict(evidence or {})
    if 'parent' not in evidence and kind in evidence:
        evidence['parent'] = evidence.pop(kind)
    lead = _lead(conn, lead_id)
    own = ensure_org(conn, lead['legal_name'] or lead['company'], lei=own_lei, lead_id=lead_id, source='Firmenakte')
    parent_id = ensure_org(conn, parent.get('name'), parent.get('lei', ''), parent.get('country', ''), source=source or origin)
    return add_claim(conn, lead_id, kind, ('org', own), ('org', parent_id), evidence=evidence, origin=origin, exception=exception)


def sync_parents(conn, db_path, lead_id):
    """Konzernkanten aus GLEIF Level 2 (R3.3, ``register_docs.parent_reports``) als Hypothesen übernehmen. Eine Mutter, die
    nicht mehr gemeldet wird, wird historisch (die Prüfung bleibt). Nur gemeldete Konsolidierung, kein Eigentumsschluss.
    → {'created', 'updated', 'historic', 'skipped': [Grund]}"""
    from .register_docs import parent_reports
    out = {'created': 0, 'updated': 0, 'historic': 0, 'skipped': []}
    if not db_path:
        return out
    seen = set()
    for rep in parent_reports(conn, db_path, lead_id):
        try:
            res = add_parent_from_report(conn, lead_id, rep['kind'], rep['parent'], rep['evidence'], rep['origin'], rep['exception'],
                                         rep['own_lei'])
        except GraphError as exc:
            out['skipped'].append(f"{KINDS[rep['kind']][0]}: {exc}")
            continue
        if res:
            seen.add(res[0])
            out['created' if res[1] else 'updated'] += 1
    for r in conn.execute("SELECT id FROM relation_claims WHERE lead_id=? AND origin='gleif_rr' AND period='aktuell' AND status<>'verworfen'",
                          (lead_id,)).fetchall():
        if r['id'] not in seen:
            try:
                set_period(conn, r['id'], 'historisch', 'GLEIF Level 2')
                out['historic'] += 1
            except GraphError as exc:
                out['skipped'].append(str(exc))
    return out


# ---------------------------------------------------------------- Aus der Recherche ableiten

def derive(conn, lead_id):
    """Hypothesen aus Kandidaten und CRM-Kontakten mit Beleg v2: ``works_for`` (mit Rolle) und ``member_of`` (Abteilung laut
    Titel). Nie ``reports_to``. Kein CRM-Kontakt wird angelegt. Gesperrte Firma: keine Personenkanten, vorhandene werden gelöscht.
    → {'created', 'updated', 'skipped': {grund: n}, 'removed'}"""
    from .research.roles import normalize as role_of
    lead = _lead(conn, lead_id)
    reason = lock_reason(conn, lead)
    if reason:
        return {'created': 0, 'updated': 0, 'skipped': {'gesperrt': 1}, 'removed': purge_lead_people(conn, lead_id, reason), 'lock': reason}
    out = {'created': 0, 'updated': 0, 'skipped': {}, 'removed': 0, 'lock': ''}

    def skip(why):
        out['skipped'][why] = out['skipped'].get(why, 0) + 1

    people = [('contact', r) for r in conn.execute('SELECT * FROM decision_contacts WHERE lead_id=?', (lead_id,))]
    known = {_norm(r['full_name']) for _k, r in people}
    for r in conn.execute("SELECT * FROM contact_candidates WHERE lead_id=? ORDER BY id", (lead_id,)):
        if r['status'] == 'verworfen':
            out['removed'] += conn.execute('DELETE FROM relation_claims WHERE (src_candidate_id=? OR dst_candidate_id=?) AND origin=?',
                                           (r['id'], r['id'], 'recherche')).rowcount
            continue
        if _norm(r['full_name']) in known:
            continue  # bereits im CRM: die Kante hängt am Kontakt
        people.append(('cand', r))
    for kind, r in people:
        try:
            ev = json.loads(r['evidence_json'] or '{}') if 'evidence_json' in r.keys() else {}
        except ValueError:
            ev = {}
        refs = ev.get('refs') or {}
        if check_ref(refs.get('full_name')) or check_ref(refs.get('job_title')):
            skip('ohne Beleg v2')
            continue
        period = 'historisch' if kind == 'cand' and r['status'] == 'historisch' else 'aktuell'
        role = role_of(r['job_title']) or {}
        note = (r['status_reason'] or '')[:300] if kind == 'cand' and r['status'] == 'widerspruechlich' else ''
        src = (kind, r['id'])
        if period == 'historisch':  # Person nicht mehr dort: vorhandene aktuelle Kanten werden historisch (Prüfhistorie bleibt)
            for k in ('works_for', 'member_of'):
                for c in conn.execute(f"SELECT * FROM relation_claims WHERE kind=? AND src_{COLUMN[kind]}=? AND period='aktuell'", (k, r['id'])).fetchall():
                    try:
                        set_period(conn, c['id'], 'historisch', 'recherche')
                    except GraphError:
                        conn.execute('DELETE FROM relation_claims WHERE id=?', (c['id'],))  # historische Fassung gibt es schon
        try:
            cid, created = add_claim(conn, lead_id, 'works_for', src, ('lead', lead_id), evidence={'full_name': refs['full_name'],
                                     'job_title': refs['job_title']}, origin='recherche', period=period, role_key=role.get('role', ''),
                                     title=r['job_title'] or '', level=role.get('level', ''), note=note)
        except GraphError:
            skip('gleichnamige Person – bitte prüfen')  # R6.9: keine Kante von einem CRM-Kontakt auf einen anderen umhängen
            continue
        out['created' if created else 'updated'] += 1
        dept = role.get('department', '')
        unit = ensure_unit(conn, lead_id, dept) if dept else None
        if unit:
            dref = dict(refs['job_title'], field='department', normalized=dept)
            try:
                _cid, created = add_claim(conn, lead_id, 'member_of', src, ('unit', unit), evidence={'department': dref}, origin='recherche',
                                          period=period, role_key=role.get('role', ''), title=r['job_title'] or '', level=role.get('level', ''),
                                          note='Abteilung aus dem Titel abgeleitet – im Gespräch bestätigen.')
            except GraphError:
                skip('gleichnamige Person – bitte prüfen')
                continue
            out['created' if created else 'updated'] += 1
    _audit(conn, lead_id, 'graph_abgeleitet', f"{out['created']} neu, {out['updated']} aktualisiert")
    return out


# ---------------------------------------------------------------- Menschliche Prüfung

def review(conn, claim_id, decision, actor='', note=''):
    """Bestätigen, verwerfen oder wieder öffnen. Bestätigen nur mit vollständigem Beleg und ohne Sperre."""
    if decision not in DECISIONS:
        raise GraphError('Entscheidung: confirm, reject oder reopen.')
    row = conn.execute('SELECT * FROM relation_claims WHERE id=?', (claim_id,)).fetchone()
    if not row:
        raise LookupError('Beziehung nicht gefunden.')
    new = DECISIONS[decision]
    lead = _lead(conn, row['lead_id'])
    if new == 'bestaetigt':
        problems = evidence_problems(row['kind'], json.loads(row['evidence_json'] or '{}'))
        if problems:
            raise GraphError('Ohne vollständigen Beleg keine Bestätigung: ' + '; '.join(problems))
        src, dst = _endpoint(row, 'src'), _endpoint(row, 'dst')
        if (src[0] in PERSON_KINDS or dst[0] in PERSON_KINDS) and lock_reason(conn, lead):
            from .workday import ContactLocked
            raise ContactLocked('Kontaktsperre: Personenbeziehungen dieser Firma werden nicht bestätigt.')
        if KINDS[row['kind']][4] and row['period'] == 'aktuell':
            edges = hierarchy_edges(conn, row['kind'], exclude_id=row['id'])
            if creates_cycle(edges, _identity(conn, *src), _identity(conn, *dst)):
                raise GraphError('Diese Kante würde einen Zyklus bilden.')
    conn.execute("UPDATE relation_claims SET status=?, reviewed_at=datetime('now'), updated_at=datetime('now') WHERE id=?", (new, claim_id))
    conn.execute('INSERT INTO claim_reviews(claim_id, decision, old_status, new_status, actor, note) VALUES (?,?,?,?,?,?)',
                 (claim_id, decision, row['status'], new, str(actor or '')[:120], str(note or '')[:300]))
    return {'id': claim_id, 'status': new}


def set_period(conn, claim_id, period, actor=''):
    """Aktuell ↔ historisch (z. B. Person hat die Firma verlassen). Eine Rückkehr nach „aktuell“ prüft wieder Zyklen."""
    if period not in PERIODS:
        raise GraphError('Zeitraum: aktuell oder historisch.')
    row = conn.execute('SELECT * FROM relation_claims WHERE id=?', (claim_id,)).fetchone()
    if not row:
        raise LookupError('Beziehung nicht gefunden.')
    if row['period'] == period:
        return {'id': claim_id, 'period': period}
    src, dst = _endpoint(row, 'src'), _endpoint(row, 'dst')
    key = claim_key(conn, row['lead_id'], row['kind'], src, dst, period)
    if conn.execute('SELECT 1 FROM relation_claims WHERE claim_key=?', (key,)).fetchone():
        raise GraphError('Diese Beziehung gibt es für den Zeitraum schon.')
    if period == 'aktuell' and KINDS[row['kind']][4] and row['status'] != 'verworfen':
        if creates_cycle(hierarchy_edges(conn, row['kind'], exclude_id=row['id']), _identity(conn, *src), _identity(conn, *dst)):
            raise GraphError('Diese Kante würde einen Zyklus bilden.')
    conn.execute("UPDATE relation_claims SET period=?, claim_key=?, updated_at=datetime('now') WHERE id=?", (period, key, claim_id))
    conn.execute('INSERT INTO claim_reviews(claim_id, decision, old_status, new_status, actor, note) VALUES (?,?,?,?,?,?)',
                 (claim_id, 'period', row['period'], period, str(actor or '')[:120], ''))
    return {'id': claim_id, 'period': period}


def delete_claim(conn, claim_id):
    row = conn.execute('SELECT lead_id, kind FROM relation_claims WHERE id=?', (claim_id,)).fetchone()
    if not row:
        raise LookupError('Beziehung nicht gefunden.')
    conn.execute('DELETE FROM relation_claims WHERE id=?', (claim_id,))
    _audit(conn, row['lead_id'], 'graph_kante_geloescht', row['kind'])
    return {'deleted': True}


# ---------------------------------------------------------------- Sperre, Löschung (R4.6)

PERSON_CLAUSE = ('(src_contact_id IS NOT NULL OR src_candidate_id IS NOT NULL OR dst_contact_id IS NOT NULL '
                 'OR dst_candidate_id IS NOT NULL)')


def purge_lead_people(conn, lead_id, why='Sperre'):
    """Sperre erreicht den Graph: alle Personenkanten der Firma löschen (Organisationskanten bleiben)."""
    if not _has_tables(conn):
        return 0
    n = conn.execute(f'DELETE FROM relation_claims WHERE lead_id=? AND {PERSON_CLAUSE}', (lead_id,)).rowcount
    if n:
        _audit(conn, lead_id, 'graph_personen_geloescht', f'{mehrzahl(n, "Personenbeziehung", "Personenbeziehungen")} gelöscht: {why}')
    return n


def purge_locked(conn):
    """Nach einer neuen Sperre (auch aus einer Wiederherstellung): Personenkanten gesperrter Firmen und Personen mit gesperrter
    E-Mail-Adresse löschen."""
    if not _has_tables(conn):
        return 0
    from .company_data import check_suppressed
    removed = 0
    for lid in [r[0] for r in conn.execute(f'SELECT DISTINCT lead_id FROM relation_claims WHERE {PERSON_CLAUSE}')]:
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()
        if lead is not None and lock_reason(conn, lead):
            removed += purge_lead_people(conn, lid)
    for r in conn.execute("SELECT id, business_email FROM decision_contacts WHERE business_email<>''").fetchall():
        if check_suppressed(conn, email=r['business_email']):
            removed += conn.execute('DELETE FROM relation_claims WHERE src_contact_id=? OR dst_contact_id=?', (r['id'], r['id'])).rowcount
    return removed


def _has_tables(conn):
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='relation_claims'").fetchone())


# ---------------------------------------------------------------- Prüfung und Ansicht

def audit(conn, lead_id=None):
    """Invarianten auf dem Bestand prüfen. → {'unbelegt_bestaetigt': n, 'zyklen': [arten], 'berichtslinie_ohne_wortlaut': n}"""
    where, args = ('WHERE lead_id=?', (lead_id,)) if lead_id else ('', ())
    unbelegt = no_line = 0
    for r in conn.execute(f'SELECT * FROM relation_claims {where}', args):
        refs = json.loads(r['evidence_json'] or '{}')
        if r['status'] == 'bestaetigt' and evidence_problems(r['kind'], refs):
            unbelegt += 1
        if r['kind'] == 'reports_to' and evidence_problems('reports_to', refs):
            no_line += 1
    cycles = [k for k in ('reports_to', 'direct_parent') if has_cycle(hierarchy_edges(conn, k))]
    return {'unbelegt_bestaetigt': unbelegt, 'zyklen': cycles, 'berichtslinie_ohne_wortlaut': no_line}


def _ref_view(refs):
    out = []
    for name, ref in sorted((refs or {}).items()):
        if not isinstance(ref, dict):
            continue
        loc = ref.get('locator') or {}
        out.append({'field': name, 'value': ref.get('value', ''), 'source_url': ref.get('source_url', ''),
                    'quote': str(loc.get('quote', ''))[:300], 'kind': loc.get('kind', ''), 'page': loc.get('page'),
                    'path': loc.get('path'), 'extractor': ref.get('extractor', ''), 'fetched_at': ref.get('fetched_at', ''),
                    'complete': not check_ref(ref)})
    return out


def claim_view(conn, r):
    refs = json.loads(r['evidence_json'] or '{}')
    src, dst = _endpoint(r, 'src'), _endpoint(r, 'dst')
    problems = evidence_problems(r['kind'], refs)
    return {'id': r['id'], 'kind': r['kind'], 'label': KINDS[r['kind']][0], 'source': node_id(*src), 'target': node_id(*dst),
            'status': r['status'], 'period': r['period'], 'role_key': r['role_key'], 'title': r['title'], 'level': r['level'],
            'origin': r['origin'], 'exception': r['exception'], 'note': r['note'], 'evidence': _ref_view(refs),
            'evidence_complete': not problems, 'evidence_problems': problems, 'reviewed_at': r['reviewed_at'],
            'created_at': r['created_at']}


def graph(conn, lead_id):
    """Knoten und Kanten der Firmenakte für die Graph-Ansicht. Knoten ohne belegte Kante gelten als „unbekannt“ (offen)."""
    lead = _lead(conn, lead_id)
    lock = lock_reason(conn, lead)
    claims = [claim_view(conn, r) for r in conn.execute(
        "SELECT * FROM relation_claims WHERE lead_id=? ORDER BY period, kind, id", (lead_id,))]
    nodes = {f'lead:{lead_id}': {'id': f'lead:{lead_id}', 'kind': 'lead', 'label': lead['company'], 'state': 'bestaetigt', 'own': True}}

    def add(kind, ident):
        nid = node_id(kind, ident)
        if nid in nodes:
            return
        if kind == 'lead':
            row = conn.execute('SELECT company FROM leads WHERE id=?', (ident,)).fetchone()
            nodes[nid] = {'id': nid, 'kind': kind, 'label': row['company'] if row else '?'}
        elif kind == 'org':
            row = conn.execute('SELECT name, lei, lead_id FROM org_refs WHERE id=?', (ident,)).fetchone()
            nodes[nid] = {'id': nid, 'kind': kind, 'label': row['name'] if row else '?', 'lei': row['lei'] if row else '',
                          'lead_id': row['lead_id'] if row else None}
        elif kind == 'unit':
            row = conn.execute('SELECT name FROM org_units WHERE id=?', (ident,)).fetchone()
            nodes[nid] = {'id': nid, 'kind': kind, 'label': row['name'] if row else '?'}
        else:
            row = _person_row(conn, kind, ident)
            nodes[nid] = {'id': nid, 'kind': kind, 'label': row['full_name'] if row else '?', 'title': row['job_title'] if row else '',
                          'crm': kind == 'contact', 'candidate_status': row['status'] if row is not None and kind == 'cand' else ''}

    for c in claims:
        add(*parse_node(c['source']))
        add(*parse_node(c['target']))
    if not lock:
        for r in conn.execute('SELECT id FROM decision_contacts WHERE lead_id=?', (lead_id,)):
            add('contact', r['id'])  # CRM-Kontakt ohne belegte Kante: offen
    for r in conn.execute('SELECT id FROM org_units WHERE lead_id=?', (lead_id,)):
        add('unit', r['id'])
    for nid, n in nodes.items():
        if n.get('own'):
            continue
        mine = [c for c in claims if nid in (c['source'], c['target']) and c['status'] != 'verworfen']
        n['state'] = ('bestaetigt' if any(c['status'] == 'bestaetigt' and c['period'] == 'aktuell' for c in mine) else
                      'hypothese' if any(c['period'] == 'aktuell' for c in mine) else
                      'historisch' if mine else 'unbekannt')
    return {'lead_id': lead_id, 'company': lead['company'], 'lock': lock, 'nodes': list(nodes.values()), 'edges': claims,
            'kinds': {k: v[0] for k, v in KINDS.items()}, 'audit': audit(conn, lead_id),
            'legend': {'bestaetigt': 'durchgezogen – von dir bestätigt, mit Beleg', 'hypothese': 'gestrichelt – Hypothese, noch nicht geprüft',
                       'unbekannt': 'offen (hohl) – Beziehung unbekannt', 'historisch': 'grau – früher, nicht aktuell'},
            'notice': 'Eine Rolle oder Beziehung ist keine Kontakterlaubnis und sagt nichts über Entscheidungsbefugnis. '
                      'Berichtslinien nur mit ausdrücklichem Beleg, nie aus Titeln.'}


def export(conn, lead_id):
    """Export der Firmenakte als Graph (JSON): nur bestätigte Kanten, keine ungeprüften Kandidaten (bleiben außerhalb des CRM),
    gesperrte Firma: keine Personen. Recht: nur Verwaltung und Vertrieb (auth.EXPORT_PATTERNS)."""
    g = graph(conn, lead_id)
    edges = [e for e in g['edges'] if e['status'] == 'bestaetigt' and 'cand:' not in (e['source'][:5], e['target'][:5])]
    if g['lock']:
        edges = [e for e in edges if not ({e['source'].split(':')[0], e['target'].split(':')[0]} & set(PERSON_KINDS))]
    used = {e['source'] for e in edges} | {e['target'] for e in edges} | {f'lead:{lead_id}'}
    nodes = [n for n in g['nodes'] if n['id'] in used]
    return {'format': 'signaldesk-organisationsgraph/1', 'company': g['company'], 'nodes': nodes, 'edges': edges,
            'excluded': {'hypothesen_und_verworfene': sum(1 for e in g['edges'] if e['status'] != 'bestaetigt'),
                         'kandidaten': sum(1 for n in g['nodes'] if n['kind'] == 'cand')},
            'notice': 'Nur bestätigte, belegte Beziehungen. Keine Kontakterlaubnis.'}


def _audit(conn, lead_id, action, detail):
    from .company_data import _audit as audit_log
    audit_log(conn, 'org_graph', lead_id, action, detail)


# ---------------------------------------------------------------- HTTP

def _actor(h):
    user = getattr(h, 'user', None)
    return (user['username'] if user and 'username' in user.keys() else '') if user else ''


def route(h, conn, method, path, db_path=None):
    m = re.fullmatch(r'/api/leads/(\d+)/graph(?:/(derive|claims|export|buying-center|strategy))?', path)
    if m:
        lid, what = int(m.group(1)), m.group(2)
        if what is None and method == 'GET':
            h._send(200, graph(conn, lid))
        elif what == 'derive' and method == 'POST':
            result = derive(conn, lid)
            result['konzern'] = sync_parents(conn, db_path, lid)  # R3.3: gemeldete Mütter aus GLEIF Level 2
            conn.commit()
            h._send(200, result | {'graph': graph(conn, lid)})
        elif what == 'claims' and method == 'POST':
            data = h._body()
            h._send(201, add_manual(conn, lid, data))
            conn.commit()
        elif what == 'export' and method == 'GET':
            g = export(conn, lid)
            h._send_raw(200, json.dumps(g, ensure_ascii=False, indent=2).encode('utf-8'), 'application/json', f'organisationsgraph-{lid}.json')
        elif what == 'buying-center' and method == 'GET':
            from .buying_center import buying_center
            h._send(200, buying_center(conn, lid))
        elif what == 'strategy' and method == 'GET':
            from .buying_center import contact_strategy
            h._send(200, contact_strategy(conn, lid))
        else:
            return False
        return True
    m = re.fullmatch(r'/api/graph/claims/(\d+)(?:/(review|period))?', path)
    if m:
        cid, what = int(m.group(1)), m.group(2)
        if what == 'review' and method == 'POST':
            data = h._body()
            if not isinstance(data, dict) or set(data) - {'decision', 'note'} or 'decision' not in data:
                raise GraphError('Entscheidung fehlt.')
            result = review(conn, cid, data['decision'], _actor(h), data.get('note', ''))
        elif what == 'period' and method == 'POST':
            data = h._body()
            if not isinstance(data, dict) or set(data) != {'period'}:
                raise GraphError('Zeitraum fehlt.')
            result = set_period(conn, cid, data['period'], _actor(h))
        elif what is None and method == 'DELETE':
            result = delete_claim(conn, cid)
        else:
            return False
        conn.commit()
        h._send(200, result)
        return True
    return False


MANUAL_KINDS = ('works_for', 'member_of', 'reports_to')


def add_manual(conn, lead_id, data):
    """Kante von Hand mit Fundstelle: {kind, source, target | unit, source_url, quote, value, period}. Bleibt Hypothese."""
    allowed = {'kind', 'source', 'target', 'unit', 'source_url', 'quote', 'value', 'period'}
    if not isinstance(data, dict) or set(data) - allowed or 'kind' not in data or 'source' not in data:
        raise GraphError('Angaben unvollständig.')
    kind = data['kind']
    if kind not in MANUAL_KINDS:
        raise GraphError('Von Hand nur: arbeitet für, gehört zu, berichtet an. Konzernkanten nur aus einer Meldung.')
    src = parse_node(data['source'])
    if src[0] not in PERSON_KINDS:
        raise GraphError('Quelle muss eine Person sein.')
    person = _person_row(conn, *src)
    if person is None or person['lead_id'] != lead_id:
        raise GraphError('Person nicht in dieser Firmenakte.')
    quote, url = data.get('quote', ''), data.get('source_url', '')
    if kind == 'works_for':
        dst = ('lead', lead_id)
        value = str(data.get('value') or person['full_name'])
        refs = {'full_name': manual_ref('full_name', person['full_name'], quote, url),
                'job_title': manual_ref('job_title', person['job_title'] or value, quote, url) if person['job_title'] else None}
        if refs['job_title'] is None:
            raise GraphError('arbeitet für: Die Person braucht eine Funktion, die im Wortlaut steht.')
    elif kind == 'member_of':
        unit_name = str(data.get('unit') or '').strip()
        unit = ensure_unit(conn, lead_id, unit_name)
        if not unit:
            raise GraphError('Abteilung angeben.')
        dst = ('unit', unit)
        refs = {'department': manual_ref('department', unit_name, quote, url)}
    else:
        dst = parse_node(data.get('target'))
        target = _person_row(conn, *dst) if dst[0] in PERSON_KINDS else None
        if target is None:
            raise GraphError('berichtet an: Ziel muss eine Person dieser Firma sein.')
        refs = {'reports_to': manual_ref('reports_to', re.sub(r'\s+', ' ', str(quote or '')).strip()[:600], quote, url)}
    cid, created = add_claim(conn, lead_id, kind, src, dst, evidence=refs, origin='manuell', period=data.get('period', 'aktuell'))
    return {'id': cid, 'created': created, 'claim': claim_view(conn, conn.execute('SELECT * FROM relation_claims WHERE id=?', (cid,)).fetchone())}
