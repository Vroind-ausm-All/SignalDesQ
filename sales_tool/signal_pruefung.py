"""Bedarfssignale aus eigener Prüfung und ihre Bewertung (2.0.0-dev90, AP11, D3/U6/R4.4).

Quellen – nur Daten, die SignalDesk schon lokal hat; dieses Modul ruft nichts ab:
- **Website-Mängel:** auffällige, nicht verworfene Befunde der letzten Website-Bewertung (``website_findings``).
- **Ausschreibungen (TED):** übernommene TED-Bekanntmachungen, bei denen die Firma Auftraggeber ist (``discovery_candidates``).
- **Neue LEI / Neugründung:** Registrierungs- bzw. Gründungsdatum im lokalen GLEIF-Katalog (Level 1).
- **Konzernwechsel:** neu gemeldete oder nicht mehr gemeldete Mutter im GLEIF-Katalog (Level 2).
Offene Stellen auf der eigenen Karriereseite liefert weiter ``buying_signals.scan_career``.

Regeln:
- **Jedes Signal hat einen Beleg** (Beleg v2 mit Fundstelle, Quelle und Datum). Ohne Beleg wird nichts gespeichert.
- **Gesperrte Firmen werden nicht geprüft** (Kontaktsperre oder Sperrliste).
- **Signal ≠ Kontakterlaubnis:** Nichts hier ändert Phase, Kontakterlaubnis oder andere Firmenfelder (Projektregel 3).
- **Relevanz und Belegqualität getrennt:** Die Stärke eines Signals ist die schwächere der beiden Angaben – hohe Relevanz
  gleicht einen schwachen Beleg nicht aus.
"""
from __future__ import annotations

import datetime as dt
import re

from . import buying_signals as bs
from . import catalog as offer_catalog
from .research import evidence as ev

EXTRACTOR = 'signal_pruefung:v1'
WINDOW_DAYS = 365
MAX_WEBSITE = 5

# Bezug zum Angebot: Kategorie → Vorlagen aus catalog.VORLAGEN
OFFERS = {
    'website_design': ['brand', 'conversion'], 'website_web': ['conversion', 'pilot', 'care'], 'website_process': ['portal'],
    'ausschreibung': ['conversion', 'pilot'], 'neugruendung': ['brand', 'pilot'], 'neue_lei': [],
    'konzern_neu': ['brand', 'conversion'], 'konzern_ende': ['brand'],
}
TITLES = {'ausschreibung': 'Ausschreibung', 'neugruendung': 'Neugründung laut GLEIF', 'neue_lei': 'LEI neu vergeben',
          'konzern_neu': 'Neue Mutter gemeldet', 'konzern_ende': 'Mutter nicht mehr gemeldet'}
# Eigene Relevanz je Art: wie direkt deutet der Anlass auf einen Auftrag für eine Agentur hin?
BASE = {'tender': 40, 'website': 35, 'job': 30, 'register': 25, 'gleif_konzern': 25, 'neugruendung': 20, 'manual': 20, 'neue_lei': 10}
REL_LEVELS = ('gering', 'mittel', 'hoch')
PROOF_LEVELS = ('fehlt', 'schwach', 'mittel', 'gut')
STRENGTH = {0: 'ohne Beleg', 1: 'schwach', 2: 'mittel', 3: 'stark'}
KINDS = ('register', 'job', 'manual', 'website', 'tender', 'gleif')


def _today():
    return dt.date.today()


def _recent(iso):
    try:
        return (_today() - dt.date.fromisoformat(str(iso)[:10])).days <= WINDOW_DAYS
    except ValueError:
        return False


def _signal(lead, kind, category, title, evidence, published, source, **extra):
    return {'lead_id': lead['id'], 'company': lead['company'], 'kind': kind, 'category': category, 'title': title[:300],
            'summary': extra.pop('summary', ''), 'polarity': 'pro', 'evidence': evidence[:600], 'published_at': published[:10],
            'offers': OFFERS.get(category, []), 'source': source, **extra}


# ---------------------------------------------------------------- Quellen

def website_signals(conn, lead):
    audit = conn.execute("""SELECT id, url, finished_at FROM website_audits WHERE lead_id=? AND status='done'
                            ORDER BY id DESC LIMIT 1""", (lead['id'],)).fetchone()
    if not audit:
        return []
    out = []
    for f in conn.execute("""SELECT * FROM website_findings WHERE audit_id=? AND result='auffaellig' AND review_status<>'verworfen'
                             ORDER BY weight DESC, id LIMIT ?""", (audit['id'], MAX_WEBSITE)):
        text = (f['evidence'] or '').strip()
        url = f['source_url'] or audit['url']
        ref = ev.text_ref('website_befund', text[:300], text, url, EXTRACTOR, basis='website_finding',
                          fetched_at=audit['finished_at'] or '', review_status='bestaetigt' if f['review_status'] == 'bestaetigt' else 'ungeprueft')
        if not text or not ref:
            continue
        cat = 'website_' + (f['area'] if f['area'] in ('design', 'web', 'process') else 'web')
        offers = [f['offer']] if f['offer'] in offer_catalog.VORLAGEN else OFFERS[cat]
        out.append(_signal(lead, 'website', cat, f"Website-Befund: {f['label']}", text, audit['finished_at'] or '',
                           {'type': 'Website-Bewertung', 'url': url, 'ref': f"website_findings:{f['id']}", 'beleg': ref},
                           offers=offers, summary=f['question'] or '',
                           questions=[f['question']] if f['question'] else [],
                           contra=['Ein Befund auf der Website ist kein Auftrag – ob die Firma das ändern will, klärt nur das Gespräch.']))
    return out


def tender_signals(conn, lead):
    out = []
    for c in conn.execute("""SELECT * FROM discovery_candidates WHERE source='ted' AND (lead_id=? OR duplicate_lead_id=?)
                             AND status<>'verworfen' ORDER BY id DESC LIMIT 20""", (lead['id'], lead['id'])):
        if not _recent(c['signal_date']):
            continue
        note, pub = c['signal_note'] or '', c['external_id'] or ''
        ref = ev.text_ref('ausschreibung', pub, note, c['source_url'] or 'https://ted.europa.eu/', EXTRACTOR, basis='ted_notice',
                          published_at=c['signal_date']) if pub else None
        if not ref:
            continue
        title = re.sub(r'^Ausschreibung\s+\S+:\s*', '', note).split(' · ')[0]
        out.append(_signal(lead, 'tender', 'ausschreibung', f'Ausschreibung: {title}', note, c['signal_date'],
                           {'type': 'TED', 'url': c['source_url'], 'ref': f"ted:{pub}", 'beleg': ref},
                           summary='Öffentliche Ausschreibung der Firma als Auftraggeber.',
                           questions=['Wer bearbeitet die Ausschreibung, und bis wann läuft die Angebotsfrist?'],
                           contra=['Eine Ausschreibung ist ein Vergabeverfahren: Man bewirbt sich mit einem Angebot, eine Ansprache ersetzt das nicht.']))
    return out


def gleif_signals(conn, db_path, lead):
    from . import register_docs
    from .research import catalog as cat
    found = register_docs.lead_lei(conn, lead['id'])
    if not found:
        return []
    lei = found['lei']
    path = cat.catalog_path(db_path)
    ent = cat.entity(path, lei)
    if not ent:
        return []
    url = f'https://search.gleif.org/#/record/{lei}'
    out = []
    for field, category in (('created', 'neugruendung'), ('registered', 'neue_lei')):
        value = (ent.get(field) or '')[:10]
        if not _recent(value):
            continue
        ref = ev.json_ref(category, ent[field], ent, 0, [field], url, EXTRACTOR, published_at=value)
        if ref:
            label = 'Gründungsdatum' if field == 'created' else 'Erste LEI-Registrierung'
            out.append(_signal(lead, 'gleif', category, f'{TITLES[category]} ({fmt(value)})', f'{label} laut GLEIF: {value}', value,
                               {'type': 'GLEIF-Katalog', 'url': url, 'ref': f'gleif:{lei}:{field}', 'beleg': ref},
                               contra=['Eine LEI braucht jede Firma für bestimmte Geschäfte (z. B. Wertpapiere, Kredite) – kein Hinweis auf einen Auftrag.']
                               if category == 'neue_lei' else []))
            if category == 'neugruendung':
                break  # Gründung und erste LEI fallen oft zusammen – ein Anlass genügt
    rel = cat.group_relations(path, lei)
    for p in rel['parents']:
        neu = p['current'] and _recent(p['start_date'])
        ende = not p['current'] and _recent(p['as_of'])
        if not (neu or ende) or not p.get('evidence'):
            continue
        category = 'konzern_neu' if neu else 'konzern_ende'
        name = p['parent_name'] or p['parent_lei']
        when = (p['start_date'] if neu else p['as_of'])[:10]
        out.append(_signal(lead, 'gleif', category, f"{TITLES[category]}: {name} ({p['label']})",
                           f"{p['label']} laut GLEIF Level 2: {name}, LEI {p['parent_lei']}, Stand {p['as_of'][:10] or 'unbekannt'}", when,
                           {'type': 'GLEIF Level 2', 'url': p['evidence']['source_url'], 'ref': f"gleif:{lei}:{p['kind']}:{p['parent_lei']}",
                            'beleg': p['evidence']},
                           contra=['Gemeldet ist nur die Konsolidierung im Konzernabschluss, kein Eigentum oder Weisungsrecht.']))
    return out


def fmt(iso):
    try:
        return dt.date.fromisoformat(iso[:10]).strftime('%d.%m.%Y')
    except ValueError:
        return iso


def pruefen(conn, db_path, lead_id):
    """Alle eigenen Quellen für eine Firma prüfen und Signale mit Beleg speichern. → Zusammenfassung."""
    from .workday import contact_lock
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    if not lead:
        raise LookupError('Firma nicht gefunden.')
    lock = contact_lock(conn, lead)
    if lock:
        return {'lead_id': lead_id, 'gesperrt': True, 'grund': lock, 'neu': 0, 'zusammengefuehrt': 0, 'quellen': {}}
    found = {'website': website_signals(conn, lead), 'tender': tender_signals(conn, lead), 'gleif': gleif_signals(conn, db_path, lead)}
    new = merged = 0
    for items in found.values():
        for s in items:
            r = bs.upsert_signal(conn, s)
            merged += r['merged']
            new += not r['merged']
    conn.commit()
    return {'lead_id': lead_id, 'gesperrt': False, 'neu': new, 'zusammengefuehrt': merged,
            'quellen': {k: len(v) for k, v in found.items()}}


# ---------------------------------------------------------------- Bewertung

def _base(s):
    if s['kind'] == 'gleif':
        return BASE['gleif_konzern'] if s['category'].startswith('konzern') else BASE.get(s['category'], 10)
    return BASE.get(s['kind'], 20)


def relevance(s):
    """Eigene Relevanz: Art des Anlasses, Bezug zu einer Angebotsvorlage, Aktualität. Sagt nichts über den Beleg."""
    if s['status'] == 'verworfen':
        return {'stufe': 'verworfen', 'punkte': 0, 'gruende': ['Signal verworfen']}
    if s['polarity'] == 'contra' or s['category'] == 'aufloesung':
        return {'stufe': 'gegenhinweis', 'punkte': 0, 'gruende': ['Gegenhinweis – spricht gegen einen Anlass']}
    base, offers = _base(s), [o for o in s.get('offers', []) if o in offer_catalog.VORLAGEN]
    pts = base + (30 if offers else 0) + round(30 * (s['recency'] or 0))
    reasons = [f'Art des Anlasses: {base} von 40 Punkten']
    reasons.append(('Bezug zum Angebot: ' + ', '.join(offer_catalog.VORLAGEN[o]['title'] for o in offers)) if offers
                   else 'Kein Bezug zu einer Angebotsvorlage')
    reasons.append(f"Aktualität: {round(30 * (s['recency'] or 0))} von 30 Punkten"
                   + (f" (vor {s['age_days']} Tagen)" if s.get('age_days') is not None else ' (Datum unbekannt)'))
    level = 'hoch' if pts >= 65 else 'mittel' if pts >= 40 else 'gering'
    return {'stufe': level, 'punkte': min(100, pts), 'gruende': reasons}


def proof(s):
    """Belegqualität: vollständiger Beleg v2 mit Fundstelle, Prüfung durch einen Menschen. Unabhängig von der Relevanz."""
    refs = [x['beleg'] for x in s.get('sources', []) if isinstance(x, dict) and x.get('beleg')]
    complete = [r for r in refs if not ev.check_ref(r)]
    linked = any(x.get('url') or x.get('ref') for x in s.get('sources', []) if isinstance(x, dict))
    checked = s['status'] == 'bestaetigt'
    if complete and checked:
        return {'stufe': 'gut', 'gruende': ['Fundstelle vollständig belegt', 'von dir bestätigt']}
    if complete:
        return {'stufe': 'mittel', 'gruende': ['Fundstelle vollständig belegt', 'noch nicht geprüft']}
    if linked and checked:
        return {'stufe': 'mittel', 'gruende': ['Quelle genannt, ohne genaue Fundstelle', 'von dir bestätigt']}
    if linked:
        return {'stufe': 'schwach', 'gruende': ['Quelle genannt, ohne genaue Fundstelle', 'noch nicht geprüft']}
    return {'stufe': 'fehlt', 'gruende': ['Kein Beleg']}


def assess(s):
    """Relevanz, Belegqualität und Stärke eines Signals (Ansicht von ``buying_signals.signal_view``)."""
    rel, prf = relevance(s), proof(s)
    if rel['stufe'] in ('verworfen', 'gegenhinweis'):
        strength = rel['stufe']
    else:
        strength = STRENGTH[min(REL_LEVELS.index(rel['stufe']) + 1, PROOF_LEVELS.index(prf['stufe']))]
    offers = [{'key': o, 'title': offer_catalog.VORLAGEN[o]['title']} for o in s.get('offers', []) if o in offer_catalog.VORLAGEN]
    return {'relevanz': rel, 'beleg': prf, 'staerke': strength, 'angebote': offers}


# ---------------------------------------------------------------- HTTP

def route(h, conn, method, path, db_path):
    m = re.fullmatch(r'/api/leads/(\d+)/signale-pruefen', path)
    if m and method == 'POST':
        h._send(200, pruefen(conn, db_path, int(m.group(1))))
        return True
    if path == '/api/signals/pruefen' and method == 'POST':
        body = h._body()
        ids = body.get('lead_ids') if isinstance(body, dict) else None
        if ids is None:
            ids = [r['id'] for r in conn.execute("SELECT id FROM leads WHERE stage<>'gesperrt' ORDER BY id LIMIT 500")]
        if not isinstance(ids, list) or len(ids) > 500 or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
            raise ValueError('Erwartet: {lead_ids: [Zahlen]} mit höchstens 500 Firmen.')
        res = [pruefen(conn, db_path, i) for i in ids if conn.execute('SELECT 1 FROM leads WHERE id=?', (i,)).fetchone()]
        h._send(200, {'geprueft': sum(not r['gesperrt'] for r in res), 'gesperrt': sum(r['gesperrt'] for r in res),
                      'neu': sum(r['neu'] for r in res), 'zusammengefuehrt': sum(r['zusammengefuehrt'] for r in res)})
        return True
    return False

