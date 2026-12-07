"""2.0.0-dev86 (AP17, U4): Contact Explorer und Company Compare – zwei Arbeitsansichten, nur lesend.

Contact Explorer: Personen über alle Firmen, **getrennt** nach Kontakten im CRM (``decision_contacts``) und Kandidaten, die noch
auf die menschliche Prüfung warten (``contact_candidates``, Regel 5). Die Ansicht legt nichts an und übernimmt nichts: Prüfen und
Übernehmen bleibt in der Firmenakte (``candidates.review`` ist der einzige Weg ins CRM). Kontaktwege werden nicht gezeigt, nur ob
eine Durchwahl hinterlegt ist; bei Kandidaten auch das nicht. Jede Zeile trägt die Kontaktsperre der Firma bzw. der Person –
gefunden ist nicht erlaubt (Regel 3).

Company Compare: zwei bis vier Firmen nebeneinander mit dem, was die Akte schon weiß (Phase, Sperre, Prüfsiegel, Kanal-Ampel,
Datenstand, offene Chancen, Ansprechpartner). Es wird nichts abgerufen und nichts geändert; der Datenstand nennt nur, wann zuletzt
geprüft wurde.
"""
from . import akte_belege, kanal_ampel
from .candidates import view_row
from .decision_finder import DECISION_ROLES, VERIFICATION_STATES

LIMIT = 2000  # je Liste; darüber hinaus sagt die Antwort ehrlich „gekürzt“


def _locks(conn, lead_ids):
    """Sperrgrund je Firma (leer = keine Sperre). Eine Prüfung je Firma, nicht je Person."""
    from .workday import contact_lock
    out = {}
    for lid in lead_ids:
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()
        if lead:
            out[lid] = contact_lock(conn, lead)
    return out


def contacts(conn):
    rows = conn.execute(f"""SELECT c.*, l.company, l.stage FROM decision_contacts c JOIN leads l ON l.id=c.lead_id
                            ORDER BY lower(c.full_name), c.id LIMIT {LIMIT + 1}""").fetchall()
    cands = conn.execute(f"""SELECT k.*, l.company, l.stage FROM contact_candidates k JOIN leads l ON l.id=k.lead_id
                             WHERE k.status IN ('kandidat','widerspruechlich') ORDER BY lower(k.full_name), k.id
                             LIMIT {LIMIT + 1}""").fetchall()
    locks = _locks(conn, {r['lead_id'] for r in rows[:LIMIT]} | {r['lead_id'] for r in cands[:LIMIT]})
    people = []
    for c in rows[:LIMIT]:
        people.append({
            'id': c['id'], 'lead_id': c['lead_id'], 'company': c['company'], 'stage': c['stage'],
            'full_name': c['full_name'], 'job_title': c['job_title'] or '',
            'decision_role': c['decision_role'] if c['decision_role'] in DECISION_ROLES else 'unbekannt',
            'verification_status': (c['verification_status'] if 'verification_status' in c.keys() else '') or 'ungeprueft',
            'source_host': _host(c['source_url']), 'has_phone': bool(c['business_phone']), 'do_not_call': bool(c['do_not_call']),
            'lock': locks.get(c['lead_id'], ''), 'person_lock': kanal_ampel.person_lock(conn, c),
            'updated_at': (c['updated_at'] or '')[:10]})
    open_c = []
    for k in cands[:LIMIT]:
        v = view_row(k)
        open_c.append({
            'id': v['id'], 'lead_id': v['lead_id'], 'company': v['company'], 'stage': v['stage'],
            'full_name': v['full_name'], 'job_title': v.get('job_title') or '', 'role_hint': v.get('role_hint') or '',
            'status': v['status'], 'status_reason': v.get('status_reason') or '', 'source_host': _host(v.get('source_url')),
            'evidence_v2': v['evidence_v2'], 'evidence_fields': v['evidence_fields'],
            'expires_at': (v.get('expires_at') or '')[:10], 'created_at': (v.get('created_at') or '')[:10],
            'lock': locks.get(v['lead_id'], '')})
    return {'contacts': people, 'candidates': open_c, 'roles': list(DECISION_ROLES), 'statuses': list(VERIFICATION_STATES),
            'truncated': len(rows) > LIMIT or len(cands) > LIMIT, 'limit': LIMIT,
            'notice': 'Nur Anzeige. Kandidaten werden in der Firmenakte geprüft und übernommen; gefunden heißt nicht erlaubt.'}


def _host(url):
    from urllib.parse import urlsplit
    try:
        return (urlsplit(str(url or '')).hostname or '')
    except ValueError:
        return ''


def compare(conn, ids):
    """Zwei bis vier Firmen nebeneinander. ids: Liste von Zahlen in der gewünschten Reihenfolge."""
    if not isinstance(ids, list) or not 1 <= len(ids) <= 4 or len(set(ids)) != len(ids):
        raise ValueError('Ein bis vier verschiedene Firmen wählen.')
    out, missing = [], []
    for lid in ids:
        lead = conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()
        if not lead:
            missing.append(lid)
            continue
        out.append(_company(conn, lead))
    return {'companies': out, 'missing': missing,
            'notice': 'Nur Anzeige aus der Akte – nichts wird abgerufen oder geändert. Belegt heißt nicht erlaubt.'}


def _company(conn, lead):
    from .chances import _view, open_chances
    from .model import as_lead
    from .workday import contact_lock
    lock = contact_lock(conn, lead)
    seals = akte_belege.seals(conn, lead)
    fresh = akte_belege.freshness(conn, lead)
    chances = open_chances(conn, lead['id'])
    confirmed = any(_view(conn, r)['need_confirmed'] for r in chances)  # Bedarf je Chance (erste Chance: Bedarfsanalyse)
    n = lambda sql: conn.execute(sql, (lead['id'],)).fetchone()[0]  # noqa: E731
    task = conn.execute("""SELECT title, due_date FROM tasks WHERE lead_id=? AND done=0
                           ORDER BY CASE WHEN due_date='' THEN 1 ELSE 0 END, due_date, id LIMIT 1""", (lead['id'],)).fetchone()
    v = as_lead(lead)
    keep = ('id', 'company', 'industry', 'employees', 'location', 'city', 'website', 'stage', 'permission', 'contact_route',
            'signal_type', 'signal_source', 'offer', 'next_step', 'next_date', 'score')
    d = {k: v.get(k) for k in keep}
    d.update({
        'lock': lock,
        'identity': {'sealed': seals['identity']['sealed'], 'label': seals['identity']['label'],
                     'basis': [b['label'] for b in seals['identity']['basis']], 'missing': seals['identity']['missing']},
        'people': {'sealed': seals['contacts']['sealed'], 'label': seals['contacts']['label'], 'missing': seals['contacts']['missing'],
                   'crm': n('SELECT COUNT(*) FROM decision_contacts WHERE lead_id=?'),
                   'candidates': n("SELECT COUNT(*) FROM contact_candidates WHERE lead_id=? AND status IN ('kandidat','widerspruechlich')")},
        'channels': [{'key': c['key'], 'label': c['label'], 'color': c['color'], 'state': c['state'], 'reason': c['reason']}
                     for c in kanal_ampel.channels(conn, lead, None, lock)],
        'fresh': {'state': fresh['state'], 'detail': fresh['detail'], 'checked_at': (fresh['checked_at'] or '')[:10]},
        'chances': {'open': len(chances), 'need_confirmed': bool(confirmed)},
        'tasks_open': n('SELECT COUNT(*) FROM tasks WHERE lead_id=? AND done=0'),
        'next_task': {'title': task['title'], 'due': task['due_date']} if task else None,
    })
    return d


def route(h, conn, method, path, query):
    if path == '/api/explorer/contacts' and method == 'GET':
        h._send(200, contacts(conn))
        return True
    if path == '/api/explorer/compare' and method == 'GET':
        raw = (query.get('firmen') or [''])[0]
        try:
            ids = [int(x) for x in raw.split(',') if x.strip()]
            h._send(200, compare(conn, ids))
        except ValueError as exc:
            h._error(str(exc) if 'Firmen' in str(exc) else 'Ungültige Firmenauswahl.')
        return True
    return False
