"""Registerdokumente per Upload (R3.4) und Konzernbeziehungen in der Firmenakte (R3.3), 2.0.0-dev73.

Registerdokumente:
- Zulässig bezogene Dokumente (Registerauszug als PDF, strukturierter Registerinhalt als XML, Gesellschafterliste,
  Bekanntmachung …) lädt ein Mensch in der Firmenakte hoch. SignalDesk ruft kein Registerportal ab (CLAUDE.md, Regel 7).
- Die Bytes gehen ausschließlich in den isolierten Dokument-Parser (``research.documents.parse``) – nie in einen Parser im
  Server-Prozess. Die Datei selbst wird nicht gespeichert, nur Prüfsumme, Metadaten und die Belege.
- Aus dem Text werden nur Firmenangaben vorgeschlagen (Registergericht, Registernummer, Firmenname, Rechtsform, USt-IdNr., LEI),
  jede mit Beleg v2 und Fundstelle (PDF-Seite, XML-Pfad, CSV-Zeile/Spalte, ZIP-Eintrag), gegengeprüft am selben Dokument.
  Vorschläge landen als ungeprüfte Feldbelege (``company_facts``); erst „bestätigt“ schreibt sie in die Firma.
- Personen (Geschäftsführung, Gesellschafter) werden nie übernommen – auch nicht als Kandidaten (Regel 5).
- Gesellschafterliste (2.0.0-dev76, AP03): Ein Gesellschafter mit Firma (Rechtsform), Registernummer und Mehrheitsbeteiligung
  (> 50 % laut Liste) wird als Mutter-Hypothese (``direct_parent``, Herkunft ``registerdokument``) in den Organisationsgraphen
  gelegt – mit Beleg v2 und Seite, nie bestätigt (bestätigen nur ``org_graph.review``). Ohne Prozentangabe oder mit höchstens
  50 % entsteht keine Kante, nur ein Hinweis. Gesellschafter ohne Firma und Registernummer (natürliche Personen) werden weder
  gespeichert noch genannt; der Hinweis zählt sie nicht einmal namentlich.
- Gesperrte Firma: kein Upload, keine Recherche (Regel 1/2).

Konzernbeziehungen: LEI der Firma (bestätigter Feldbeleg oder Treffer aus der Sichtung) → GLEIF Level 2 aus dem lokalen
Katalog (``research.catalog.group_relations``): gemeldete direkte/oberste Mutter mit Quelle, Stand und Fundstelle sowie
Meldeausnahmen. ``parent_reports`` liefert dieselben Meldungen im Format für den Organisationsgraphen (R4).
"""
from __future__ import annotations

import json
import re

from . import imprint
from .company_data import add_fact, check_suppressed
from .research import catalog as cat
from .research import documents
from .research import evidence as ev
from .workday import ContactLocked, contact_lock
from .texte import mehrzahl

MAX_UPLOAD = 10 * 1024 * 1024  # Registerdokumente sind klein; die Parser-Grenze (20 MB) bleibt die harte Obergrenze
EXTRACTOR = 'register_upload:v1'
SOURCE_TYPE = 'registerdokument'
DOC_TYPES = {
    'registerauszug': 'Registerauszug (aktuell oder chronologisch)',
    'strukturiert': 'Strukturierter Registerinhalt (XML)',
    'gesellschafterliste': 'Gesellschafterliste',
    'bekanntmachung': 'Bekanntmachung / Jahresabschluss',
    'sonstiges': 'Sonstiges Registerdokument',
}
CONTENT_TYPES = ('application/pdf', 'application/xml', 'text/xml', 'text/csv', 'text/plain', 'application/zip',
                 'application/x-zip-compressed', 'application/octet-stream')
SOURCE_LABELS = {'gleif_katalog': 'GLEIF-Katalog', SOURCE_TYPE: 'Registerdokument'}
MAX_PER_FIELD = 3  # mehrere Werte (z. B. Komplementär-GmbH im Auszug) → bis zu drei Vorschläge, ein Mensch wählt
LEI_RE = re.compile(r'\b([A-Z0-9]{18}[0-9]{2})\b')
NAME_LABEL_RE = re.compile(r'^\s*(?:Firma|Firmenname|Name der Gesellschaft|Bezeichnung)\s*[:]\s*(.+?)\s*$', re.I)
XML_NAME_TAGS = ('firma', 'bezeichnung', 'firmenname')
PCT_RE = re.compile(r'(?<![\d.,])(\d{1,3}(?:,\d{1,4})?)\s?(?:%|Prozent\b)')
ROW_RE = re.compile(r'\n[ \t]*\d{1,3}\.?\s+(?=[A-Za-zÄÖÜ])')  # nächste Zeile der Liste („2 Erika …“, „3.⏎Beispiel AG …“), nicht „1 – 600“
PARENT_MIN_SHARE = 50.0  # Mutter-Hypothese nur bei Mehrheit (> 50 %); weniger ist eine Beteiligung, keine Mutter
SHAREHOLDER_WINDOW = 400


def init_register_docs(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS source_documents (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lead_id INTEGER NOT NULL REFERENCES leads(id) ON DELETE CASCADE,
        origin TEXT NOT NULL DEFAULT 'upload', doc_type TEXT NOT NULL, filename TEXT NOT NULL DEFAULT '',
        kind TEXT NOT NULL, content_hash TEXT NOT NULL, bytes INTEGER NOT NULL DEFAULT 0, pages INTEGER NOT NULL DEFAULT 0,
        warnings_json TEXT NOT NULL DEFAULT '[]', refs_json TEXT NOT NULL DEFAULT '[]',
        uploaded_by TEXT NOT NULL DEFAULT '', uploaded_at TEXT NOT NULL DEFAULT (datetime('now')),
        UNIQUE(lead_id, content_hash)
    )''')
    conn.execute('CREATE INDEX IF NOT EXISTS idx_source_documents_lead ON source_documents(lead_id)')


# ---------------------------------------------------------------- Vorschläge mit Fundstelle

def _proposals(doc):
    """(Feld, Wert, wörtliche Stelle) in Lesereihenfolge. Der wörtliche Teil muss im Abschnitt stehen; der Wert ist ggf.
    die normalisierte Form (z. B. „HRB 1234“ aus „HRB-Nr. 1234“)."""
    out = []
    for seg in doc.segments:
        text, loc = seg['text'], seg['loc']
        for m in imprint.REG_NUM_RE.finditer(text):
            digits = re.sub(r'\s+', ' ', m.group(2)).strip()  # eigener Schritt: kein Backslash im f-String (Python 3.10/3.11)
            number = f'{m.group(1)} {digits}'
            out.append(('register_number', number, m.group(0).strip()))
        for m in imprint.COURT_RE.finditer(text):
            court = re.sub(r'\s+', ' ', m.group(1)).strip(' ,.;')
            out.append(('register_court', 'Amtsgericht ' + court, m.group(0).strip(' ,.;')))
        for m in imprint.VAT_RE.finditer(text):
            vat = ''.join(m.groups())
            if imprint.vat_checksum_ok(vat):
                out.append(('vat_id', vat, m.group(0)))
        for m in LEI_RE.finditer(text):
            if cat.lei_valid(m.group(1)):
                out.append(('lei', m.group(1), m.group(1)))
        name = None
        if loc.get('kind') == 'xml':
            tag = re.sub(r'\[\d+\]$', '', str(loc.get('path', '')).rsplit('/', 1)[-1]).split(':')[-1].lower()
            if any(t in tag for t in XML_NAME_TAGS) and not tag.startswith('@'):
                name = text.strip()
        elif (m := NAME_LABEL_RE.match(text)):
            name = m.group(1)
        if name and imprint._legal_form(name) and len(name) <= 200:
            out.append(('legal_name', name, name))
            out.append(('legal_form', imprint._legal_form(name), name))
    return out


def _where(loc):
    bits = []
    if loc.get('member'):
        bits.append(loc['member'])
    if loc['kind'] == 'pdf':
        bits.append(f"Seite {loc['page']}")
    elif loc['kind'] == 'xml':
        bits.append(f"XML {loc['path']}")
    elif loc['kind'] == 'csv':
        bits.append(f"Zeile {loc['row']}, Spalte {loc['column']}")
    elif loc['kind'] == 'doc_text':
        bits.append(f"Zeile {loc['line']}")
    return ' · '.join(bits)


def extract(doc, source_url):
    """Belegte Vorschläge: [{'field', 'value', 'ref'}]. Ohne Fundstelle (z. B. PDF ohne Seitenbaum) kein Vorschlag (Regel 6)."""
    seen, per_field, out = set(), {}, []
    for field, value, literal in _proposals(doc):
        if (field, value) in seen or per_field.get(field, 0) >= MAX_PER_FIELD:
            continue
        ref = documents.document_ref(field, literal, doc, source_url, EXTRACTOR, normalized=value if value != literal else '')
        if not ref or ev.check_ref(ref) or not documents.verify_document_ref(ref, doc):
            continue
        seen.add((field, value))
        per_field[field] = per_field.get(field, 0) + 1
        out.append({'field': field, 'value': value, 'ref': ref})
    return out


# ---------------------------------------------------------------- Gesellschafter → Mutter-Hypothese (AP03)

def _norm_name(name):
    return re.sub(r'\s+', ' ', str(name or '')).strip().casefold()


def _register_key(text):
    m = imprint.REG_NUM_RE.search(text or '')
    return f"{m.group(1)} {re.sub(r'[^0-9A-Z]', '', m.group(2))}" if m else ''


def shareholders(doc, own_names=(), own_numbers=()):
    """Gesellschafter mit Firma und Registernummer aus einer Gesellschafterliste (auch im Registerauszug-Paket):
    [{'name', 'register', 'court', 'share' (float oder None), 'literal', 'segment'}] und die Zahl der Beteiligungen ohne Firma.
    Gelesen wird nur, wenn das Dokument „Gesellschafterliste“ enthält. Die erste Registernummer im Dokument ist die Gesellschaft
    selbst (Kopf der Liste) und wird – wie die eigene Firma – nie als Gesellschafter gezählt. Personen werden nicht ausgelesen."""
    if 'gesellschafterliste' not in doc.text.lower():
        return [], 0
    first = next((k for k in (_register_key(s['text']) for s in doc.segments) if k), '')
    skip_numbers = {k for k in (first, *(_register_key(n) for n in own_numbers)) if k}
    skip_names = {_norm_name(n) for n in own_names if n}
    found, used_pct, all_pct = [], set(), 0
    for si, seg in enumerate(doc.segments):
        text = seg['text']
        all_pct += len(PCT_RE.findall(text))
        for m in imprint.COMPANY_RE.finditer(text):
            start, name = m.start(1), m.group(1)
            row = re.match(r'\d{1,3}\.?\s+', name)
            if row:
                start, name = start + row.end(), name[row.end():]
            if not imprint._legal_form(name) or _norm_name(name) in skip_names:
                continue
            stop = min(len(text), start + SHAREHOLDER_WINDOW)
            nxt = ROW_RE.search(text, m.end(1), stop)
            stop = nxt.start() if nxt else stop
            later = imprint.COMPANY_RE.search(text, m.end(1), stop)
            stop = later.start(1) if later else stop
            window = text[start:stop]
            reg = imprint.REG_NUM_RE.search(window)
            if not reg or _register_key(reg.group(0)) in skip_numbers:
                continue
            pct = PCT_RE.search(window, reg.end())
            end = pct.end() if pct else reg.end()
            court = imprint.COURT_RE.search(window[:end])
            share = float(pct.group(1).replace(',', '.')) if pct else None
            if pct:
                used_pct.add((si, start + pct.start()))
            found.append({'name': re.sub(r'\s+', ' ', name).strip(), 'register': _register_key(reg.group(0)),
                          'court': ('Amtsgericht ' + re.sub(r'\s+', ' ', court.group(1)).strip(' ,.;')) if court else '',
                          'share': share, 'literal': window[:end].strip(), 'segment': si})
    return found, max(0, all_pct - len(used_pct))


def parent_hypotheses(conn, lead, doc, source_url):
    """Mutter-Hypothesen aus einer Gesellschafterliste im Organisationsgraphen anlegen (nie bestätigt).
    → (Einträge für refs_json, Hinweise). Die Sperrprüfung liegt vor dem Lesen (``add_document``)."""
    from . import org_graph
    rows, others = shareholders(doc, (lead['company'], lead['legal_name']), (lead['register_number'],))
    refs, notes = [], []
    for sh in rows:
        label = sh['name'] + (f" ({sh['court']} {sh['register']})" if sh['court'] else f" ({sh['register']})")
        if sh['share'] is None or sh['share'] <= PARENT_MIN_SHARE:
            why = 'ohne Prozentangabe' if sh['share'] is None else f"mit {sh['share']:g} %"
            notes.append(f'Gesellschafter {label} {why} – keine Mutter-Hypothese (erst ab mehr als 50 %), bitte selbst prüfen.')
            continue
        ref = documents.document_ref('parent', sh['literal'], doc, source_url, EXTRACTOR, normalized=sh['name'])
        if not ref or ev.check_ref(ref) or not documents.verify_document_ref(ref, doc):
            notes.append(f'Gesellschafter {label}: keine Fundstelle mit Seite – keine Mutter-Hypothese (Regel 6).')
            continue
        try:
            claim_id, _created = org_graph.add_parent_from_report(
                conn, lead['id'], 'direct_parent', {'name': sh['name'], 'lei': '', 'country': ''}, {'parent': ref}, origin=SOURCE_TYPE,
                source=f"Registerdokument: {sh['court']} {sh['register']}".replace('  ', ' ').strip())
        except org_graph.GraphError as exc:
            notes.append(f'Gesellschafter {label}: {exc}')
            continue
        refs.append({'claim_id': claim_id, 'field': 'direct_parent', 'value': f"{label}, {sh['share']:g} %",
                     'where': _where(ref['locator']), 'ref': ref})
    if others:
        notes.append(f'{mehrzahl(others, "weitere Beteiligung", "weitere Beteiligungen")} ohne Firma und Registernummer – nicht übernommen (Personen werden nie '
                     'automatisch angelegt).')
    return refs, notes


# ---------------------------------------------------------------- Hochladen, Liste, Löschen

def _lead(conn, lead_id):
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    if not lead:
        raise LookupError('Firma nicht gefunden.')
    return lead


def _safe_name(filename):
    return re.sub(r'[^\w.\- ]', '_', str(filename or '').replace('\\', '/').rsplit('/', 1)[-1])[:120] or 'dokument'


def add_document(conn, lead_id, data, filename='', doc_type='registerauszug', user=''):
    """Dokument im isolierten Parser lesen, belegte Vorschläge als ungeprüfte Feldbelege anlegen. → Ansicht des Dokuments."""
    if doc_type not in DOC_TYPES:
        raise ValueError('Dokumentart: ' + ', '.join(DOC_TYPES))
    lead = _lead(conn, lead_id)
    reason = contact_lock(conn, lead)
    if reason:
        raise ContactLocked(f'Firma ist {reason} – keine Recherche, kein Upload.')
    if not data:
        raise ValueError('Leere Datei.')
    if len(data) > MAX_UPLOAD:
        raise ValueError(f'Registerdokument größer als {MAX_UPLOAD // 1024 ** 2} MB.')
    name = _safe_name(filename)
    doc = documents.parse(bytes(data), None, name)  # DocumentRejected ist ein ValueError → 400 mit Grund
    old = conn.execute('SELECT id FROM source_documents WHERE lead_id=? AND content_hash=?', (lead_id, doc.content_hash)).fetchone()
    if old:
        return {**document_view(conn, old['id']), 'duplicate': True}
    source_url = f'upload:{name}'
    found = extract(doc, source_url)
    warnings = list(doc.warnings)
    probe = {f['field']: f['value'] for f in found}
    hits = check_suppressed(conn, register_court=probe.get('register_court', ''), register_number=probe.get('register_number', ''),
                            name=probe.get('legal_name', ''))
    if hits:  # Hinweis; die Sperre selbst greift über die Sperrliste, sobald der Wert bestätigt ist
        warnings.append('Achtung: ' + ', '.join(f"{h['kind']} „{h['display']}“" for h in hits[:3]) + ' steht auf der Sperrliste.')
    refs = []
    for f in found:
        where = _where(f['ref']['locator'])
        fact_id = add_fact(conn, lead_id, f['field'], f['value'], SOURCE_TYPE, source_url,
                           excerpt=f"{where}: {f['ref']['locator']['quote']}", method=f'Registerdokument ({DOC_TYPES[doc_type]})',
                           quality='hoch')
        refs.append({'fact_id': fact_id, 'field': f['field'], 'value': f['value'], 'where': where, 'ref': f['ref']})
    parents, notes = parent_hypotheses(conn, lead, doc, source_url)
    refs += parents
    warnings += notes
    if not found and not parents:
        warnings.append('Keine Firmenangabe mit Fundstelle gefunden – kein negativer Befund, Dokument bitte selbst ansehen.')
    cur = conn.execute('''INSERT INTO source_documents (lead_id, doc_type, filename, kind, content_hash, bytes, pages, warnings_json,
                          refs_json, uploaded_by) VALUES (?,?,?,?,?,?,?,?,?,?)''',
                       (lead_id, doc_type, name, doc.kind, doc.content_hash, len(data), doc.pages,
                        json.dumps(warnings[:20], ensure_ascii=False), json.dumps(refs, ensure_ascii=False), str(user or '')[:80]))
    conn.execute("INSERT INTO activities(lead_id, activity_type, detail) VALUES (?, 'Recherche', ?)",
                 (lead_id, f'Registerdokument hochgeladen: {name} ({len(refs)} belegte Angaben)'))
    conn.commit()
    return document_view(conn, cur.lastrowid)


def document_view(conn, doc_id):
    r = conn.execute('SELECT * FROM source_documents WHERE id=?', (doc_id,)).fetchone()
    if not r:
        raise LookupError('Dokument nicht gefunden.')
    refs = json.loads(r['refs_json'] or '[]')
    facts = [x['fact_id'] for x in refs if 'fact_id' in x]
    claims = [x['claim_id'] for x in refs if 'claim_id' in x]
    status = {x['id']: x['status'] for x in conn.execute(
        f"SELECT id, status FROM company_facts WHERE id IN ({','.join('?' * len(facts)) or 'NULL'})", facts)}
    claim_status = {x['id']: x['status'] for x in conn.execute(
        f"SELECT id, status FROM relation_claims WHERE id IN ({','.join('?' * len(claims)) or 'NULL'})", claims)}
    for x in refs:
        x['status'] = claim_status.get(x['claim_id'], 'entfernt') if 'claim_id' in x else status.get(x['fact_id'], 'entfernt')
        x['label'] = FIELD_LABELS.get(x['field'], x['field'])
    return {'id': r['id'], 'lead_id': r['lead_id'], 'doc_type': r['doc_type'], 'doc_type_label': DOC_TYPES.get(r['doc_type'], r['doc_type']),
            'filename': r['filename'], 'kind': r['kind'], 'content_hash': r['content_hash'], 'bytes': r['bytes'], 'pages': r['pages'],
            'warnings': json.loads(r['warnings_json'] or '[]'), 'values': refs, 'uploaded_by': r['uploaded_by'],
            'uploaded_at': r['uploaded_at']}


def documents_for_lead(conn, lead_id):
    _lead(conn, lead_id)
    return [document_view(conn, r['id']) for r in conn.execute('SELECT id FROM source_documents WHERE lead_id=? ORDER BY id DESC', (lead_id,))]


def delete_document(conn, doc_id):
    """Dokument-Eintrag löschen; noch ungeprüfte Vorschläge daraus entfallen, bestätigte Werte bleiben (mit ihrem Beleg)."""
    d = document_view(conn, doc_id)
    ids = [x['fact_id'] for x in d['values'] if 'fact_id' in x and x['status'] == 'ungeprueft']
    if ids:
        conn.execute(f"DELETE FROM company_facts WHERE status='ungeprueft' AND id IN ({','.join('?' * len(ids))})", ids)
    # Mutter-Hypothesen aus diesem Dokument entfallen, wenn kein anderes Dokument der Akte sie trägt; geprüfte bleiben.
    other = {x.get('claim_id') for o in conn.execute('SELECT refs_json FROM source_documents WHERE lead_id=? AND id<>?',
                                                     (d['lead_id'], doc_id)) for x in json.loads(o['refs_json'] or '[]')}
    claims = [x['claim_id'] for x in d['values'] if 'claim_id' in x and x['status'] == 'hypothese' and x['claim_id'] not in other]
    if claims:
        from . import org_graph
        for cid in claims:
            org_graph.delete_claim(conn, cid)
        ids += claims
    conn.execute('DELETE FROM source_documents WHERE id=?', (doc_id,))
    conn.commit()
    return {'deleted': doc_id, 'removed_proposals': len(ids)}


FIELD_LABELS = {'register_number': 'Registernummer', 'register_court': 'Registergericht', 'legal_name': 'Firmenname',
                'legal_form': 'Rechtsform', 'vat_id': 'USt-IdNr.', 'lei': 'LEI', 'direct_parent': 'Mutter-Hypothese (Gesellschafter)'}


# ---------------------------------------------------------------- Konzernbeziehungen (R3.3)

def lead_lei(conn, lead_id):
    """LEI der Firma: bestätigter Feldbeleg, sonst Treffer aus der Sichtung (GLEIF). → {'lei', 'source'} oder None."""
    r = conn.execute("SELECT value, source_type FROM company_facts WHERE lead_id=? AND field='lei' AND status='bestaetigt' ORDER BY id DESC",
                     (lead_id,)).fetchone()
    if r:
        return {'lei': r['value'], 'source': 'bestätigter Feldbeleg (' + SOURCE_LABELS.get(r['source_type'], r['source_type']) + ')'}
    r = conn.execute("SELECT lei FROM discovery_candidates WHERE lead_id=? AND lei<>'' ORDER BY id DESC", (lead_id,)).fetchone()
    if r:
        return {'lei': r['lei'].upper(), 'source': 'GLEIF-Treffer aus der Sichtung'}
    return None


def set_lei(conn, db_path, lead_id, lei):
    """LEI von Hand eintragen: Prüfziffer und Eintrag im lokalen GLEIF-Katalog (Beleg: Katalogeintrag). Ein Mensch wählt sie
    aus, daher gilt der Feldbeleg als bestätigt."""
    _lead(conn, lead_id)
    lei = str(lei or '').strip().upper()
    if not cat.lei_valid(lei):
        raise ValueError('Keine gültige LEI (20 Zeichen, Prüfziffer nach ISO 17442).')
    ent = cat.entity(cat.catalog_path(db_path), lei)
    if not ent:
        raise ValueError('LEI nicht im lokalen GLEIF-Katalog – zuerst die Golden Copy laden (Finden → GLEIF-Katalog).')
    add_fact(conn, lead_id, 'lei', lei, 'gleif_katalog', f'https://search.gleif.org/#/record/{lei}',
             excerpt=f"{lei} · {ent['name']} · {ent['city']}", method='GLEIF-Katalog (von Hand gewählt)', quality='hoch', status='bestaetigt')
    conn.commit()
    return group_view(conn, db_path, lead_id)


def group_view(conn, db_path, lead_id):
    _lead(conn, lead_id)
    own = lead_lei(conn, lead_id)
    path = cat.catalog_path(db_path)
    rel = cat.group_relations(path, own['lei']) if own else {'parents': [], 'exceptions': [], 'level2': False}
    if not own:
        notice = 'Keine LEI bekannt – LEI eintragen (z. B. aus einem Registerdokument oder der GLEIF-Suche).'
    elif not rel['level2']:
        notice = ('GLEIF Level 2 noch nicht geladen – Beziehungen (RR-CDF) und Meldeausnahmen unter Finden → GLEIF-Katalog '
                  'hochladen. Ohne diese Daten ist „keine Mutter“ kein Befund.')
    elif not rel['parents'] and not rel['exceptions']:
        notice = 'Für diese LEI ist weder eine Mutter noch eine Meldeausnahme gemeldet.'
    else:
        notice = 'Nur gemeldete Konsolidierung (Rechnungslegung) – kein Rückschluss auf vollständiges Eigentum.'
    entity = cat.entity(path, own['lei']) if own else None
    return {'lei': own, 'entity': {k: entity[k] for k in ('name', 'city', 'country', 'reg_status', 'last_update')} if entity else None,
            'parents': rel['parents'], 'exceptions': rel['exceptions'], 'level2': rel['level2'], 'notice': notice}


def parent_reports(conn, db_path, lead_id):
    """Aktuell gemeldete Mütter und Ausnahmen im Format für den Organisationsgraphen (R4: ``org_graph.add_parent_from_report``):
    [{'kind', 'parent': {'name', 'lei', 'country'} oder None, 'evidence', 'origin': 'gleif_rr', 'exception', 'own_lei'}]."""
    g = group_view(conn, db_path, lead_id)
    own = (g['lei'] or {}).get('lei', '')
    out = [{'kind': p['kind'], 'parent': {'name': p['parent_name'] or p['parent_lei'], 'lei': p['parent_lei'], 'country': p['parent_country']},
            'evidence': {p['kind']: p['evidence']}, 'origin': 'gleif_rr', 'exception': '', 'own_lei': own}
           for p in g['parents'] if p['current']]
    out += [{'kind': e['kind'], 'parent': None, 'evidence': {e['kind']: e['evidence']} if e['evidence'] else {}, 'origin': 'gleif_rr',
             'exception': e['reason'] or 'ohne Angabe', 'own_lei': own} for e in g['exceptions']]
    return out


# ---------------------------------------------------------------- Schnittstelle

def _receive(h):
    raw_len = h.headers.get('Content-Length', '0')
    if not raw_len.isdigit() or not 0 < int(raw_len) <= MAX_UPLOAD:
        raise ValueError(f'Datei leer oder größer als {MAX_UPLOAD // 1024 ** 2} MB.')
    ctype = h.headers.get('Content-Type', '').split(';')[0].strip().lower()
    if ctype not in CONTENT_TYPES:
        raise ValueError('Bitte PDF, XML, CSV, Text oder ZIP senden.')
    data = h.rfile.read(int(raw_len))
    if len(data) != int(raw_len):
        raise ValueError('Übertragung abgebrochen.')
    return data


def route(h, conn, method, route_path, query, db_path):
    get = lambda k, d='': (query.get(k, [d]) or [d])[0]  # noqa: E731
    m = re.fullmatch(r'/api/leads/(\d+)/documents', route_path)
    if m and method == 'GET':
        h._send(200, {'documents': documents_for_lead(conn, int(m.group(1))), 'doc_types': DOC_TYPES, 'max_mb': MAX_UPLOAD // 1024 ** 2})
        return True
    if m and method == 'POST':
        lead_id = int(m.group(1))
        _lead(conn, lead_id)
        data = _receive(h)
        user = getattr(h, 'user', None)
        user = (user['username'] if user and 'username' in user.keys() else '') if user is not None else ''
        h._send(201, add_document(conn, lead_id, data, get('filename'), get('doc_type', 'registerauszug'), user))
        return True
    m = re.fullmatch(r'/api/documents/(\d+)', route_path)
    if m and method == 'DELETE':
        h._send(200, delete_document(conn, int(m.group(1))))
        return True
    m = re.fullmatch(r'/api/leads/(\d+)/group', route_path)
    if m and method == 'GET':
        h._send(200, group_view(conn, db_path, int(m.group(1))))
        return True
    m = re.fullmatch(r'/api/leads/(\d+)/lei', route_path)
    if m and method == 'POST':
        b = h._body()
        if not isinstance(b, dict) or set(b) != {'lei'}:
            raise ValueError('Erwartet: {lei}.')
        h._send(200, set_lei(conn, db_path, int(m.group(1)), b['lei']))
        return True
    return False
