"""Belegte Firmenakte (AP09, 2.0.0-dev78): Prüfsiegel, Quelle je Feld und Frische beim Öffnen.

- **Quelle je Feld (U7):** Jede Firmenangabe der Akte wird dem Feldbeleg (``company_facts``) mit gleichem Wert zugeordnet:
  Quelle, Fundstelle (Auszug, URL bzw. Dokument und Seite), Fund- und Prüfdatum, Verfahren und Prüfsumme. Die Prüfsumme
  stammt aus dem Lauf, der den Beleg erzeugt hat (Impressum: Abrufbytes bzw. bei älteren Läufen der gelesene Text,
  Registerdokument: Dateibytes). Ohne passenden Beleg steht „ohne Beleg“ – nichts wird ergänzt oder geschätzt.
- **Prüfsiegel:** „Identität belegt“ nur über Register (Gericht UND Nummer), LEI oder Domain, jeweils mit bestätigtem,
  vollständigem Beleg; „Ansprechpartner belegt“ nur über CRM-Kontakte mit Fundstelle – Kandidaten zählen nie. Belegt heißt
  nicht erlaubt: das Siegel ändert weder Kontakterlaubnis noch Phase (Projektregel 3: gefunden ist nicht erlaubt).
- **Frische beim Öffnen:** Ist die letzte Prüfung von Impressum und Website älter als ``FRESH_DAYS``, reiht das Öffnen der
  Akte eine Neuprüfung in die vorhandene Warteschlange ein (``research.jobs``, Budget „Quick“, niedrige Priorität). Der Abruf
  läuft über ``imprint.research_domain`` → ``research.fetch`` (Source Registry, IP-Pinning, robots.txt, Tages- und
  Schrittbudget, Offline-Modus); die Sperre prüft die Warteschlange beim Ausführen erneut (``jobs.blocked_reason``).
  Ergebnisse sind nur Hinweise (``change_events``): Umfirmierung und andere Impressumsänderungen, Wechsel der Vertretung,
  nicht mehr erreichbare Website. Stammdaten, Feldbelege und Personen ändert die Neuprüfung nie.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import re

from .company_data import check_suppressed, normalize_domain
from .quality import local_check_time
from .research import jobs
from .texte import mehrzahl

ENABLED = False  # schaltet server.main() bzw. multi_server.main() ein; in Tests aus, damit nichts ungewollt abgerufen wird
KIND = 'akte_frische'
FRESH_DAYS = 30  # Neuprüfung beim Öffnen erst, wenn Impressum/Website länger als 30 Tage nicht geprüft wurden
RETRY_DAYS = 1   # nach einem gescheiterten oder übersprungenen Versuch frühestens am nächsten Tag erneut
FIELDS = (('legal_name', 'Firmenname'), ('legal_form', 'Rechtsform'), ('street', 'Straße'), ('zip', 'PLZ'), ('city', 'Ort'),
          ('register_court', 'Registergericht'), ('register_number', 'Registernummer'), ('vat_id', 'USt-IdNr.'),
          ('business_phone', 'Telefon (allgemein)'), ('business_email', 'E-Mail (allgemein)'), ('website', 'Website'), ('lei', 'LEI'))
SOURCE_LABELS = {'impressum_html': 'Impressum (Website)', 'impressum_pdf': 'Impressum (PDF)', 'website_strukturiert': 'Strukturierte Daten der Website',
                 'registerdokument': 'Registerdokument', 'gleif_katalog': 'GLEIF-Katalog'}
CONTACT_STATES_OK = ('ungeprueft', 'quelle_geprueft', 'rolle_bestaetigt')  # „veraltet“ zählt nicht


def _norm(field, value):
    from .quality import _norm as qnorm
    return qnorm(field, value)


# ---------------------------------------------------------------- Quelle je Feld

def _hashes(conn, lead_id, facts):
    """Prüfsumme je Feldbeleg aus dem erzeugenden Lauf: {fact_id: (sha256, art, fundort)}."""
    out, items = {}, {}
    for f in facts:
        bid = f['batch_item_id']
        if not bid:
            continue
        if bid not in items:
            row = conn.execute('SELECT result_json FROM batch_items WHERE id=?', (bid,)).fetchone()
            try:
                items[bid] = json.loads(row['result_json']) if row and row['result_json'] else {}
            except ValueError:
                items[bid] = {}
        res = items[bid]
        if res.get('raw_sha256') and f['source_url'] == res.get('imprint_url'):
            out[f['id']] = (res['raw_sha256'], 'Abrufbytes der Seite', '')
        else:
            ev = ((res.get('fields') or {}).get(f['field']) or {}).get('evidence') or {}
            if ev.get('content_hash'):
                out[f['id']] = (ev['content_hash'], 'gelesener Text der Seite', '')
    for doc in conn.execute('SELECT content_hash, refs_json FROM source_documents WHERE lead_id=?', (lead_id,)):
        try:
            refs = json.loads(doc['refs_json'] or '[]')
        except ValueError:
            continue
        for r in refs:
            if r.get('fact_id'):
                out[r['fact_id']] = (doc['content_hash'], 'Dateibytes des Dokuments', r.get('where', ''))
    return out


def _complete(fact):
    """Vollständiger Beleg: bestätigt, Quelle und wörtlicher Auszug vorhanden, Wert steht im Auszug."""
    from .research.evidence import found_in
    return bool(fact and fact['status'] == 'bestaetigt' and fact['source_url'] and fact['excerpt']
                and found_in(fact['value'], fact['excerpt'], fact['field']))


def _evidence(fact, hashes):
    url = fact['source_url']
    h = hashes.get(fact['id'])
    where = h[2] if h and h[2] else ''
    if not where and url.startswith('upload:'):
        where = fact['excerpt'].split(': ', 1)[0] if ': ' in fact['excerpt'] else ''
    return {'fact_id': fact['id'], 'status': fact['status'], 'complete': _complete(fact),
            'source': SOURCE_LABELS.get(fact['source_type'], fact['source_type']), 'url': url if url.startswith(('http://', 'https://')) else '',
            'document': url.split(':', 1)[1] if url.startswith('upload:') else '', 'where': where, 'excerpt': fact['excerpt'],
            'method': fact['method'], 'found_at': fact['found_at'], 'checked_at': fact['checked_at'],
            'published_at': fact['published_at'] if 'published_at' in fact.keys() else '',  # Ereignisdatum laut Quelle (U7), leer wenn unbekannt
            'sha256': h[0] if h else '', 'hash_of': h[1] if h else ''}


# 2.0.0-dev87 (AP21, U7): Nutzungsrechte je Feld aus der Source Registry. „unklar“ heißt: die Quelle legt keine Lizenz für
# die Daten fest (Firmen-Websites: je Website; Registerdokumente: Nutzungsordnung des Registers, vom Nutzer hochgeladen).
# Ohne Beleg ist die Herkunft unbekannt – auch das ist „unklar“, nicht „frei“.
SOURCE_REGISTRY = {'impressum_html': 'firmenwebsite', 'impressum_pdf': 'firmenwebsite', 'website_strukturiert': 'firmenwebsite',
                   'gleif_katalog': 'gleif', 'registerdokument': 'handelsregister'}
CLEAR_LICENSES = ('CC0', 'CC BY', 'ODbL')


def license_of(source_type):
    from .research import sources
    src = sources.REGISTRY.get(SOURCE_REGISTRY.get(source_type or '', ''))
    if not src:
        return {'state': 'unklar', 'text': 'Herkunft ohne Beleg – Nutzungsrechte unklar'}
    if src.license.startswith(CLEAR_LICENSES):
        return {'state': 'klar', 'text': f'{src.license} ({src.title})'}
    return {'state': 'unklar', 'text': f'Nutzungsrechte unklar: {src.license} ({src.title})'}


def _manual(conn, lead_id):
    """Letzte von Hand geänderte Werte je Feld (change_events, Art „manuell“, seit 2.0.0-dev87 protokolliert)."""
    out = {}
    for r in conn.execute("""SELECT field, old_value, new_value, detected_at FROM change_events
                             WHERE lead_id=? AND kind='manuell' ORDER BY id DESC""", (lead_id,)):
        out.setdefault(r['field'], {'old': r['old_value'], 'new': r['new_value'], 'at': r['detected_at']})
    return out


def log_manual(conn, lead_row, data):
    """Von Hand geänderte Firmenangaben protokollieren (nur Felder der Akte, nur echte Änderungen). Ändert keine Werte."""
    import time
    for key, _label in FIELDS:
        if key in data and key in lead_row.keys() and str(data[key] or '') != str(lead_row[key] or ''):
            conn.execute("""INSERT OR IGNORE INTO change_events(lead_id, kind, field, old_value, new_value, ref, status, decided_at)
                            VALUES (?, 'manuell', ?, ?, ?, ?, 'erledigt', datetime('now'))""",
                         (lead_row['id'], key, str(lead_row[key] or ''), str(data[key] or ''),
                          f"manuell:{lead_row['id']}:{key}:{time.time_ns()}"))


def field_evidence(conn, lead, facts=None):
    """Jede Firmenangabe mit ihrem Beleg – oder ausdrücklich ohne Beleg. Werte kommen nur aus dem Firmenprofil bzw. Feldbelegen."""
    lid = lead['id']
    facts = facts if facts is not None else conn.execute(
        """SELECT * FROM company_facts WHERE lead_id=? AND status IN ('bestaetigt','ungeprueft')
           ORDER BY (status='bestaetigt') DESC, id DESC""", (lid,)).fetchall()
    hashes = _hashes(conn, lid, facts)
    manual = _manual(conn, lid)
    site = normalize_domain(lead['website'] or '')
    out = []
    for key, label in FIELDS:
        if key == 'website':
            value = lead['website'] or ''
            # Beleg der Website: das Impressum DIESER Domain nennt den Firmennamen
            name = lead['legal_name'] or lead['company']
            match = next((f for f in facts if f['field'] == 'legal_name' and site and normalize_domain(f['source_url']) == site
                          and _norm('legal_name', f['value']) == _norm('legal_name', name)), None)
        elif key == 'lei':
            match = next((f for f in facts if f['field'] == 'lei'), None)
            value = match['value'] if match else ''
        else:
            value = lead[key] or ''
            match = next((f for f in facts if f['field'] == key and _norm(key, f['value']) == _norm(key, value)), None) if value else None
        if not value:
            continue
        ev = _evidence(match, hashes) if match else None
        # Widerspruch: ein Beleg derselben Angabe nennt einen anderen Wert (Website: über den Firmennamen geprüft, daher ohne)
        conflicts = [] if key == 'website' else [
            {'value': f['value'], 'source': SOURCE_LABELS.get(f['source_type'], f['source_type']), 'found_at': f['found_at'], 'status': f['status']}
            for f in facts if f['field'] == key and _norm(key, f['value']) != _norm(key, value)]
        # U7 (2.0.0-dev103, Entscheidung 17.12.2026): statt einer geschätzten Konfidenz die Zahl der Quellen, die denselben Wert nennen
        same = [match] if key in ('website', 'lei') else [f for f in facts if f['field'] == key and _norm(key, f['value']) == _norm(key, value)]
        sources = len({(f['source_type'], normalize_domain(f['source_url'] or '') or f['source_url'] or f['id']) for f in same if f})
        out.append({'field': key, 'label': label, 'value': value, 'state': 'belegt' if ev and ev['complete'] else ('ungeprueft' if ev else 'ohne_beleg'),
                    'evidence': ev, 'license': license_of(match['source_type'] if match else ''), 'conflicts': conflicts[:3],
                    'manual': manual.get(key), 'sources': sources})
    return out


# ---------------------------------------------------------------- Prüfsiegel

def seals(conn, lead, fields=None):
    """Zwei Siegel mit ehrlicher Begründung: was belegt ist (mit Beleg-Nummer) und was fehlt."""
    from .research import catalog as cat
    from .research.evidence import check_ref, found_in
    fields = fields if fields is not None else field_evidence(conn, lead)
    by = {f['field']: f for f in fields}
    ok = lambda k: bool(by.get(k) and by[k]['state'] == 'belegt')  # noqa: E731
    basis, missing = [], []
    if ok('register_court') and ok('register_number'):
        basis.append({'kind': 'register', 'label': f"Register {by['register_court']['value']} {by['register_number']['value']}",
                      'facts': [by['register_court']['evidence']['fact_id'], by['register_number']['evidence']['fact_id']]})
    else:
        gaps = [lbl for k, lbl in (('register_court', 'Registergericht'), ('register_number', 'Registernummer'))
                if not ok(k)]
        missing.append('Register: ' + ', '.join(gaps) + (' ohne bestätigten Beleg' if any(k in by for k in ('register_court', 'register_number')) else ' unbekannt'))
    if ok('lei') and cat.lei_valid(by['lei']['value']):
        basis.append({'kind': 'lei', 'label': f"LEI {by['lei']['value']}", 'facts': [by['lei']['evidence']['fact_id']]})
    else:
        missing.append('LEI: ' + ('ohne bestätigten Beleg' if 'lei' in by else 'keine bekannt'))
    if ok('website'):
        basis.append({'kind': 'domain', 'label': f"Domain {normalize_domain(lead['website'])} – Impressum nennt die Firma",
                      'facts': [by['website']['evidence']['fact_id']]})
    else:
        missing.append('Domain: ' + ('Impressum der Website nennt die Firma nicht belegt' if lead['website'] else 'keine Website'))
    identity = {'sealed': bool(basis), 'label': 'Identität belegt' if basis else 'Identität nicht belegt', 'basis': basis,
                'missing': [] if basis else missing}
    people, unbelegt = [], 0
    for c in conn.execute("""SELECT id, full_name, job_title, source_url, source_excerpt, evidence_json, verification_status
                             FROM decision_contacts WHERE lead_id=? ORDER BY id""", (lead['id'],)):
        if (c['verification_status'] or 'ungeprueft') not in CONTACT_STATES_OK:
            continue
        try:
            refs = (json.loads(c['evidence_json'] or '{}') or {}).get('refs') or {}
        except ValueError:
            refs = {}
        v2 = isinstance(refs, dict) and not check_ref(refs.get('full_name'))
        quote = c['source_excerpt'] or ''
        legacy = bool(str(c['source_url'] or '').startswith(('http://', 'https://')) and quote and found_in(c['full_name'], quote))
        if v2 or legacy:
            people.append({'contact_id': c['id'], 'name': c['full_name'], 'role': c['job_title'] or '',
                           'source_url': (refs.get('full_name') or {}).get('source_url') if v2 else c['source_url']})
        else:
            unbelegt += 1
    candidates = conn.execute("SELECT COUNT(*) FROM contact_candidates WHERE lead_id=? AND status IN ('kandidat','widerspruechlich')",
                              (lead['id'],)).fetchone()[0]
    gaps = []
    if not people:
        gaps.append(mehrzahl(unbelegt, 'Kontakt', 'Kontakte') + ' im CRM ohne Fundstelle' if unbelegt else 'kein bestätigter Ansprechpartner im CRM')
    if candidates:
        gaps.append(mehrzahl(candidates, 'Kandidat wartet auf Sichtung – zählt', 'Kandidaten warten auf Sichtung – zählen') + ' erst nach Übernahme')
    contacts = {'sealed': bool(people), 'label': 'Ansprechpartner belegt' if people else 'Ansprechpartner nicht belegt', 'basis': people,
                'missing': gaps}
    return {'identity': identity, 'contacts': contacts,
            'notice': 'Belegt heißt nicht erlaubt: Die Kontakterlaubnis steht getrennt unter „Kontaktstatus“.'}


# ---------------------------------------------------------------- Frische beim Öffnen

def _last_task(conn, lead_id):
    return conn.execute("""SELECT t.status, t.last_error, t.result_json, t.finished_at, t.started_at, t.note, j.created_at AS queued_at
                           FROM research_tasks t JOIN research_jobs j ON j.id=t.job_id
                           WHERE t.kind=? AND t.task_key=? ORDER BY t.id DESC LIMIT 1""", (KIND, f'frische:{lead_id}')).fetchone()


def _last_done(conn, lead_id):
    return conn.execute("""SELECT finished_at, result_json FROM research_tasks WHERE kind=? AND task_key=? AND status='done'
                           ORDER BY id DESC LIMIT 1""", (KIND, f'frische:{lead_id}')).fetchone()


def freshness(conn, lead, today=None):
    """Datenalter und Stand der Neuprüfung. Fehlende Prüfung ist „nie geprüft“, kein Befund."""
    from . import netpolicy, tenancy
    from .research import budget
    from .workday import contact_lock
    today = today or dt.date.today()
    lid = lead['id']
    done = _last_done(conn, lid)
    audit = conn.execute("SELECT finished_at FROM website_audits WHERE lead_id=? AND status='done' ORDER BY id DESC LIMIT 1", (lid,)).fetchone()
    stamps = {'imprint': lead['imprint_checked_at'] or '', 'recheck': done['finished_at'] if done else '',
              'website_audit': audit['finished_at'] if audit else ''}
    checks = [(local_check_time(value), value) for value in (stamps['imprint'], stamps['recheck'])]
    checked_time, checked = max((item for item in checks if item[0] is not None), default=(None, ''))
    checked_on = checked_time.date() if checked_time else None
    age = (today - checked_on).days if checked_on else None
    summary = {}
    if done:
        try:
            summary = json.loads(done['result_json'] or '{}')
        except ValueError:
            summary = {}
    hints = [dict(r) for r in conn.execute("""SELECT id, kind, field, old_value, new_value, source_url, excerpt, detected_at FROM change_events
                                              WHERE lead_id=? AND status='offen' ORDER BY id DESC LIMIT 10""", (lid,))]
    for h in hints:
        h['label'] = HINT_LABELS.get(h['field'], h['field'])
    task = _last_task(conn, lid)
    key = tenancy.conn_key(conn)
    if not lead['website']:
        state, detail = 'ohne_website', 'Keine Website – nichts neu zu prüfen.'
    elif contact_lock(conn, lead):
        state, detail = 'gesperrt', 'Gesperrte Firma: Website wird nicht abgerufen.'
    elif task and task['status'] in ('queued', 'running'):
        state, detail = 'laeuft', 'Neuprüfung läuft …' if task['status'] == 'running' else (task['note'] or 'Neuprüfung wartet auf einen freien Platz.')
    elif age is not None and age <= FRESH_DAYS:
        state, detail = 'aktuell', ('Heute geprüft' if age == 0 else 'Geprüft vor ' + mehrzahl(age, 'Tag', 'Tagen')) + f' – Neuprüfung beim Öffnen erst nach {FRESH_DAYS} Tagen.'
    elif netpolicy.offline(key):
        state, detail = 'offline', 'Offline-Modus – keine Neuprüfung.'
    elif budget.daily_exhausted(key):
        state, detail = 'budget', 'Tagesbudget der Organisation erreicht – Neuprüfung beim nächsten Öffnen ab morgen.'
    elif task and task['status'] in ('failed', 'skipped', 'cancelled'):
        state, detail = 'fehler', f"Letzte Neuprüfung nicht abgeschlossen: {task['last_error'] or task['status']} – kein Befund."
    else:
        state, detail = 'faellig', 'Neuprüfung fällig.' if checked else 'Impressum noch nie geprüft.'
    return {'state': state, 'detail': detail, 'checked_at': checked, 'checked_on': checked_on.isoformat() if checked_on else '', 'age_days': age, 'threshold_days': FRESH_DAYS,
            'stamps': stamps, 'last': {k: summary.get(k) for k in ('website', 'imprint', 'imprint_url', 'unchanged', 'hints', 'sha256')} if summary else None,
            'hints': hints, 'enabled': ENABLED}


def check_on_open(conn, db_path, lead_id, start=True, today=None):
    """Beim Öffnen der Akte: Neuprüfung einreihen, wenn fällig – sonst nichts. Blockiert nie (Auftrag im Hintergrund)."""
    from .workday import _lead
    lead = _lead(conn, lead_id)
    fresh = freshness(conn, lead, today)
    if not ENABLED or fresh['state'] not in ('faellig', 'fehler'):
        return {**fresh, 'queued': False}
    task = _last_task(conn, lead_id)
    if task and fresh['state'] == 'fehler':
        last = local_check_time(task['finished_at'] or task['queued_at'])
        if last and ((today or dt.date.today()) - last.date()).days < RETRY_DAYS:
            return {**fresh, 'queued': False}
    if check_suppressed(conn, website=lead['website'], name=lead['company']):
        return {**fresh, 'state': 'gesperrt', 'queued': False}
    from .kontingent import Exceeded
    try:
        jobs.submit(conn, KIND, f"Frische der Firmenakte: {lead['company']}"[:200],
                    [{'key': f'frische:{lead_id}', 'kind': KIND, 'label': lead['company'][:120], 'domain': normalize_domain(lead['website']),
                      'payload': {'lead_id': lead_id}}],
                    job_key=f'frische:{lead_id}', params={'mode': 'quick'}, priority=8, db_path=db_path, start=start, max_attempts=2)
    except Exceeded as exc:  # AP13: Kontingent erschöpft – die Akte öffnet trotzdem, nur ohne Neuprüfung
        return {**fresh, 'queued': False, 'detail': str(exc)}
    return {**freshness(conn, lead, today), 'queued': True}


HINT_LABELS = {'legal_name': 'Umfirmierung? Firmenname im Impressum geändert', 'representative': 'Wechsel der Vertretung (Geschäftsführung)?',
               'erreichbarkeit': 'Website nicht mehr erreichbar?', 'street': 'Anschrift geändert?', 'zip': 'PLZ geändert?', 'city': 'Ort geändert?',
               'legal_form': 'Rechtsform geändert?', 'register_court': 'Registergericht geändert?', 'register_number': 'Registernummer geändert?',
               'vat_id': 'USt-IdNr. geändert?', 'business_phone': 'Telefon geändert?', 'business_email': 'E-Mail geändert?',
               'overall': 'Website-Bewertung verändert', 'rubriken': 'Website-Rubriken verändert'}


def _ref(lead_id, field, value):
    return f"frische:{lead_id}:{field}:{hashlib.sha256(str(value).encode('utf-8')).hexdigest()[:16]}"


def _rep_names(conn, lead_id):
    names = set()
    for r in conn.execute("SELECT value FROM company_facts WHERE lead_id=? AND field='representative' AND status IN ('bestaetigt','ungeprueft')", (lead_id,)):
        names.add(re.sub(r'\s*\(.*\)\s*$', '', r['value']).strip())
    for r in conn.execute("SELECT full_name FROM decision_contacts WHERE lead_id=? AND data_provider='impressum'", (lead_id,)):
        names.add(r['full_name'].strip())
    return {n for n in names if n}


def compare(conn, lead, result):
    """Neu gelesenes Impressum mit dem Firmenprofil vergleichen → Hinweise (change_events). Ändert keine Stammdaten."""
    from .quality import CHANGE_FIELDS, _event
    fields = result.get('fields') or {}
    url = result.get('imprint_url') or lead['website']
    hints, unchanged = 0, []
    for f in CHANGE_FIELDS:
        new, old = (fields.get(f) or {}).get('value') or '', lead[f] or ''
        if not (new and old):
            continue
        if _norm(f, new) == _norm(f, old):
            unchanged.append(f)
        else:
            hints += _event(conn, lead['id'], 'impressum', f, old, new, _ref(lead['id'], f, new), url, (fields.get(f) or {}).get('excerpt', ''))
    known = _rep_names(conn, lead['id'])
    reps = [r for r in result.get('representatives') or [] if r.get('name')]
    now = {r['name'] for r in reps}
    if known and now:  # nur vergleichen, wenn beide Seiten etwas nennen – „nichts gefunden“ ist kein Wechsel
        if {n.casefold() for n in known} - {n.casefold() for n in now}:
            hints += _event(conn, lead['id'], 'impressum', 'representative', ', '.join(sorted(known)), ', '.join(sorted(now)),
                            _ref(lead['id'], 'representative', sorted(now)), url, ' | '.join(dict.fromkeys(r['excerpt'] for r in reps))[:600])
        else:
            unchanged.append('representative')
    return hints, unchanged


@jobs.handler(KIND)
def _job(db_path, payload, ctx):
    from . import imprint
    from .model import connect
    from .quality import _event
    from .research import budget, safe_urls
    from .website_analyzer import CrawlError
    with connect(db_path) as conn:
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (payload['lead_id'],)).fetchone()
        if not lead or not lead['website']:
            raise jobs.Skip('Firma ohne Website.')
    try:
        result = imprint.research_domain(lead['website'], include_persons=True, expected_company=lead['legal_name'] or lead['company'])
    except CrawlError as exc:
        kind, status = getattr(exc, 'kind', ''), getattr(exc, 'status', None)
        if kind == 'budget':
            raise
        if (kind == 'http' and status in (404, 410)) or (kind == 'dns_missing' and safe_urls.dns_available()):
            with connect(db_path) as conn:
                n = _event(conn, lead['id'], 'website', 'erreichbarkeit', 'erreichbar', f'nicht erreichbar: {exc}'[:300],
                           _ref(lead['id'], 'erreichbarkeit', f'{kind}{status}{dt.date.today():%Y-%m}'), lead['website'])
                conn.commit()
            return {'website': 'nicht_erreichbar', 'detail': str(exc)[:300], 'hints': n, 'checked_at': imprint._now()}
        if kind == 'robots':
            return {'_status': 'skipped', '_error': 'robots.txt untersagt den Abruf – nicht geprüft (kein Befund).'}
        if kind in ('timeout', 'network', 'dns'):
            raise jobs.Retry(f'nicht erreichbar ({exc}) – später erneut')
        return {'_status': 'failed', '_error': f'nicht geprüft: {exc}'}
    spent = budget.current()
    if result.get('status') != 'ok' and spent is not None and (spent.exhausted or spent.daily_refused):
        return {'_status': 'failed', '_error': 'Budget erreicht, bevor das Impressum gelesen war – Teilergebnis, kein Befund.'}
    with connect(db_path) as conn:
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (payload['lead_id'],)).fetchone()
        hints, unchanged = compare(conn, lead, result) if result.get('status') == 'ok' else (0, [])
        conn.commit()
    return {'website': 'erreichbar', 'imprint': 'gefunden' if result.get('status') == 'ok' else 'nicht gefunden',
            'imprint_url': result.get('imprint_url') or '', 'sha256': result.get('raw_sha256') or '', 'unchanged': unchanged,
            'hints': hints, 'checked_at': result.get('checked_at')}


def view(conn, lead):
    fields = field_evidence(conn, lead)
    return {'fields': fields, 'seals': seals(conn, lead, fields), 'freshness': freshness(conn, lead)}


def route(h, conn, method, route_, query, db_path):
    m = re.fullmatch(r'/api/leads/(\d+)/(belege|frische)', route_)
    if not m:
        return False
    from .workday import _lead
    lid = int(m.group(1))
    if m.group(2) == 'belege' and method == 'GET':
        h._send(200, view(conn, _lead(conn, lid)))
        return True
    if m.group(2) == 'frische' and method == 'POST':
        h._send(200, check_on_open(conn, db_path, lid))
        return True
    return False
