"""Arbeitsansichten U4 (2.0.0-dev102): Recherche-Arbeitsplatz, Signalverlauf, Karte und Kennzahlen.

Alle vier sind lesend: Sie ändern keine Firmendaten, legen keine Aufgaben an und setzen keine Kontakterlaubnis. Steuern
(Fortsetzen, Pausieren, Abbrechen, erneut versuchen) läuft über die bestehenden Auftrags-Endpunkte (research/jobs.py).

- Recherche-Arbeitsplatz: alle Recherche-Schritte je Firma an einer Stelle – Fortschritt, Teilfehler, Sperre, zugehörige Aufträge.
- Signalverlauf: Kaufsignale je Firma über die Zeit (12 Monate), Trend aus zwei gleich langen Zeiträumen, Relevanz und
  Belegqualität getrennt (AP11); ohne Datum zählt das Funddatum und ist so beschriftet.
- Karte: Firmen an der Ortsmitte ihrer PLZ bzw. ihres Orts aus dem mitgelieferten Gemeindeverzeichnis – keine Kartenkacheln,
  kein Abruf nach außen. Die Lage ist eine Näherung (Ortsmitte), keine Adresse.
- Kennzahlen: Recherche, Vertrieb und Abrechnung mit Zähler und Nenner. Ohne Nenner keine Quote („keine Basis“).
"""
from __future__ import annotations

import datetime as dt
import json

ACTIVE = ('queued', 'running', 'paused', 'quarantaene')
RECENT_DAYS = 14
MAX_TASKS = 5000


# ---------------------------------------------------------------- Recherche-Arbeitsplatz

def _task_lead(conn, kind, payload, cache):
    from .research import jobs
    key = (kind, json.dumps(payload, sort_keys=True))
    if key in cache:
        return cache[key]
    lead = None
    if kind in jobs.LEAD_OF and payload.get(jobs.LEAD_OF[kind]) is not None:
        lead = jobs._lead_of(conn, kind, payload[jobs.LEAD_OF[kind]])
    elif kind == 'report' and payload.get('report_id') is not None:
        row = conn.execute('SELECT lead_id FROM company_reports WHERE id=?', (payload['report_id'],)).fetchone()
        lead = row['lead_id'] if row else None
    elif isinstance(payload.get('lead_id'), int):
        lead = payload['lead_id']
    cache[key] = lead
    return lead


def research_workspace(conn, today=None):
    """Recherche-Schritte je Firma: offene Aufträge und die der letzten 14 Tage."""
    from .research.jobs import CLOCK
    from .workday import contact_lock
    since = ((today or dt.datetime.now(dt.timezone.utc).replace(tzinfo=None)) - dt.timedelta(days=RECENT_DAYS)).strftime('%Y-%m-%d %H:%M:%S')
    jobs_ = {r['id']: dict(r) for r in conn.execute(
        f"SELECT * FROM research_jobs WHERE status IN ({','.join('?' * len(ACTIVE))}) OR updated_at>=? ORDER BY id DESC LIMIT 300",
        (*ACTIVE, since))}
    companies, other, cache, total = {}, {}, {}, 0
    if jobs_:
        rows = conn.execute(f"SELECT * FROM research_tasks WHERE job_id IN ({','.join('?' * len(jobs_))}) ORDER BY id DESC LIMIT ?",
                            (*jobs_, MAX_TASKS)).fetchall()
    else:
        rows = []
    for t in rows:
        total += 1
        lead = _task_lead(conn, t['kind'], json.loads(t['payload_json'] or '{}'), cache)
        job = jobs_[t['job_id']]
        step = {'id': t['id'], 'job_id': t['job_id'], 'kind': t['kind'], 'label': t['label'] or t['task_key'], 'status': t['status'],
                'attempts': t['attempts'], 'error': t['last_error'], 'note': t['note'], 'finished_at': t['finished_at'],
                'retry_in': max(0, int(t['next_attempt_at'] - CLOCK())) if t['status'] == 'queued' and t['next_attempt_at'] else 0}
        bucket = companies.setdefault(lead, {'steps': [], 'jobs': set()}) if lead else other.setdefault(t['job_id'], {'steps': [], 'jobs': {t['job_id']}})
        bucket['steps'].append(step)
        bucket['jobs'].add(job['id'])
    out = []
    leads = {r['id']: r for r in conn.execute(f"SELECT * FROM leads WHERE id IN ({','.join('?' * len(companies))})", tuple(companies))} if companies else {}
    for lid, b in companies.items():
        lead = leads.get(lid)
        if not lead:
            continue
        counts = {}
        for s in b['steps']:
            counts[s['status']] = counts.get(s['status'], 0) + 1
        failed = [s for s in b['steps'] if s['status'] == 'failed']
        open_ = sum(counts.get(k, 0) for k in ('queued', 'running', 'paused'))
        state = 'laeuft' if counts.get('running') else 'wartet' if counts.get('queued') else 'pausiert' if counts.get('paused') else \
                'teilfehler' if failed and len(failed) < len(b['steps']) else 'fehler' if failed else 'fertig'
        out.append({'lead_id': lid, 'company': lead['company'], 'website': lead['website'] or '', 'locked': contact_lock(conn, lead) or '',
                    'state': state, 'counts': counts, 'open': open_, 'failed': len(failed), 'total': len(b['steps']),
                    'last_error': failed[0]['error'] if failed else '', 'steps': b['steps'][:20],
                    'jobs': sorted(b['jobs'], reverse=True)})
    order = {'fehler': 0, 'teilfehler': 1, 'laeuft': 2, 'wartet': 3, 'pausiert': 4, 'fertig': 5}
    out.sort(key=lambda c: (order[c['state']], c['company'].lower()))
    used = {j for c in out for j in c['jobs']} | set(other)
    job_list = [{'id': j['id'], 'kind': j['kind'], 'label': j['label'], 'status': j['status'], 'total': j['total'], 'done': j['done'],
                 'failed': j['failed'], 'skipped': j['skipped'], 'updated_at': j['updated_at'], 'without_company': j['id'] in other}
                for j in jobs_.values() if j['id'] in used]
    summary = {k: sum(1 for c in out if c['state'] == k) for k in order}
    return {'companies': out, 'jobs': job_list, 'summary': summary, 'tasks': total, 'truncated': total >= MAX_TASKS,
            'window_days': RECENT_DAYS,
            'notice': 'Gezeigt werden laufende Aufträge und die der letzten 14 Tage. Eine gesperrte Firma wird nicht recherchiert; '
                      'ihre Schritte enden als „übersprungen“.'}


# ---------------------------------------------------------------- Signalverlauf

def _months(today, n=12):
    y, m = today.year, today.month
    out = []
    for _ in range(n):
        out.append(f'{y:04d}-{m:02d}')
        m -= 1
        if not m:
            y, m = y - 1, 12
    return list(reversed(out))


def signal_monitor(conn, today=None):
    """Kaufsignale je Firma über die Zeit. Trend: letzte 90 Tage gegen die 90 Tage davor (beide mit mindestens einem Signal
    nötig, sonst „neu“ bzw. „ruhig“); Stärke und Relevanz aus der eigenen Prüfung (signal_pruefung.assess)."""
    from .buying_signals import signal_view
    from .workday import contact_lock
    today = today or dt.date.today()
    months = _months(today)
    first = months[0] + '-01'
    per, timeline = {}, {m: {'pro': 0, 'contra': 0} for m in months}
    rows = conn.execute("""SELECT s.*, l.company AS lead_company FROM buying_signals s JOIN leads l ON l.id=s.lead_id
                           WHERE s.status<>'verworfen' AND s.suppressed=0
                             AND COALESCE(NULLIF(s.published_at,''), s.found_at) >= ? ORDER BY s.id""", (first,)).fetchall()
    for r in rows:
        s = signal_view(r)
        when = (s['published_at'] or s['found_at'] or '')[:10]
        month = when[:7]
        side = 'contra' if s['polarity'] == 'contra' else 'pro'
        if month in timeline:
            timeline[month][side] += 1
        c = per.setdefault(s['lead_id'], {'lead_id': s['lead_id'], 'company': r['lead_company'], 'months': {m: 0 for m in months},
                                          'pro': 0, 'contra': 0, 'recent': 0, 'before': 0, 'undated': 0, 'best': None, 'last': '', 'new': 0})
        if month in c['months']:
            c['months'][month] += 1
        c[side] += 1
        c['undated'] += 0 if s['published_at'] else 1
        c['new'] += 1 if s['is_new'] else 0
        try:
            age = (today - dt.date.fromisoformat(when)).days
        except ValueError:
            age = None
        if age is not None:
            c['recent'] += 1 if age <= 90 else 0
            c['before'] += 1 if 90 < age <= 180 else 0
        c['last'] = max(c['last'], when)
        rank = ({'stark': 3, 'mittel': 2, 'schwach': 1}.get(s['staerke'], 0), when)
        if side == 'pro' and (c['best'] is None or rank > c['best']['_rank']):
            c['best'] = {'_rank': rank, 'id': s['id'], 'title': s['title'], 'staerke': s['staerke'], 'relevanz': s['relevanz']['stufe'],
                         'beleg': s['beleg']['stufe'] if isinstance(s['beleg'], dict) else s['beleg'], 'at': when, 'dated': bool(s['published_at'])}
    out = []
    leads = {r['id']: r for r in conn.execute(f"SELECT * FROM leads WHERE id IN ({','.join('?' * len(per))})", tuple(per))} if per else {}
    for c in per.values():
        if c['best']:
            c['best'].pop('_rank')
        c['trend'] = ('neu' if c['recent'] and not c['before'] else 'ruhig' if not c['recent'] and c['before'] else
                      'zunehmend' if c['recent'] > c['before'] else 'abnehmend' if c['recent'] < c['before'] else 'gleich')
        c['series'] = [c['months'][m] for m in months]
        del c['months']
        c['locked'] = contact_lock(conn, leads[c['lead_id']]) or '' if c['lead_id'] in leads else ''
        out.append(c)
    out.sort(key=lambda c: c['last'], reverse=True)
    out.sort(key=lambda c: c['recent'], reverse=True)
    return {'months': months, 'timeline': [timeline[m] for m in months], 'companies': out, 'signals': len(rows),
            'unassigned': conn.execute("SELECT COUNT(*) FROM buying_signals WHERE lead_id IS NULL AND status<>'verworfen' AND suppressed=0").fetchone()[0],
            'notice': 'Ein Signal ist ein Hinweis, keine Kaufbereitschaft und keine Kontakterlaubnis. Trend: letzte 90 Tage gegen die '
                      '90 Tage davor. Signale ohne Veröffentlichungsdatum zählen mit dem Funddatum.'}


# ---------------------------------------------------------------- Karte

def geo_view(conn):
    """Firmen an der Ortsmitte ihrer PLZ bzw. ihres Orts (Gemeindeverzeichnis, offline). Gruppiert je Ort."""
    from . import gemeinden as gm
    from .workday import contact_lock
    if not gm.available():
        return {'available': False, 'places': [], 'without': 0, 'total': 0,
                'notice': 'Das Gemeindeverzeichnis fehlt – ohne es zeigt SignalDesk keine Karte (kein Abruf nach außen).'}
    places, without, cache, total = {}, [], {}, 0
    for r in conn.execute('SELECT * FROM leads ORDER BY id'):
        total += 1
        z = (r['zip'] or '').strip()
        city = (r['city'] or r['location'] or '').strip()
        key = (z, city.lower())
        if key not in cache:
            g = gm.by_postcode(z) if z else None
            if city and (not g or gm._norm(g['name']) != gm._norm(city)):
                g = gm.by_name(city, z) or g
            cache[key] = g
        g = cache[key]
        if not g:
            without.append({'lead_id': r['id'], 'company': r['company']})
            continue
        pkey = (round(g['lat'], 4), round(g['lon'], 4))
        p = places.setdefault(pkey, {'name': g['name'], 'lat': g['lat'], 'lon': g['lon'], 'land': gm.land_of_postcode(z) if z else '',
                                     'companies': []})
        p['companies'].append({'lead_id': r['id'], 'company': r['company'], 'stage': r['stage'], 'zip': z,
                               'locked': contact_lock(conn, r) or '', 'by': 'PLZ' if z else 'Ort'})
    out = sorted(places.values(), key=lambda p: (-len(p['companies']), p['name']))
    return {'available': True, 'places': out, 'without': len(without), 'without_sample': without[:50], 'total': total,
            'bounds': {'lat': [47.2, 55.1], 'lon': [5.8, 15.1]}, 'source': gm.meta(),
            'notice': 'Lage = Ortsmitte der PLZ bzw. des Orts aus dem mitgelieferten Gemeindeverzeichnis, keine Adresse. '
                      'Keine Kartenkacheln, kein Abruf nach außen. Ortsdaten: GeoNames (www.geonames.org), CC BY 4.0.'}


# ---------------------------------------------------------------- Kennzahlen

def _rate(k, n, label, basis, hint=''):
    return {'label': label, 'k': k, 'n': n, 'pct': round(100 * k / n) if n else None, 'basis': basis, 'hint': hint if n else 'keine Basis'}


def _count(conn, sql, args=()):
    try:
        return conn.execute(sql, args).fetchone()[0] or 0
    except Exception:  # noqa: BLE001 – Tabelle fehlt in einer sehr alten Datenbank: dann zählt sie nicht
        return 0


def kennzahlen(conn, today=None):
    from . import impressum_stichprobe, pilot
    from .model import STAGES
    today = today or dt.date.today()
    year = str(today.year)
    leads = _count(conn, 'SELECT COUNT(*) FROM leads')
    stages = {s: _count(conn, 'SELECT COUNT(*) FROM leads WHERE stage=?', (s,)) for s in STAGES}
    imprint = _count(conn, "SELECT COUNT(DISTINCT lead_id) FROM company_facts WHERE status='bestaetigt'")
    cand = {r[0]: r[1] for r in conn.execute('SELECT status, COUNT(*) FROM contact_candidates GROUP BY status')}
    decided = cand.get('bestaetigt', 0) + cand.get('verworfen', 0)
    crm = _count(conn, 'SELECT COUNT(*) FROM decision_contacts')
    st = impressum_stichprobe.summary(conn)
    pil = pilot.overview(conn)['samples']
    pm = pil[0]['metrics'] if pil else None
    kz = impressum_stichprobe.kennzahl(conn, mit_prozessspeicher=False)
    research = [
        _rate(imprint, leads, 'Firmen mit geprüften Firmendaten', 'Firmen im Bestand', 'bestätigte Angabe mit Fundstelle'),
        _rate(cand.get('bestaetigt', 0), decided, 'Übernommene Personen-Kandidaten', 'entschiedene Kandidaten (übernommen + verworfen)'),
    ]
    for art, label in (('firmen', 'Präzision Impressum (Firmendaten)'), ('personen', 'Präzision Impressum (Personen)')):
        m = st.get(art)
        if m:
            research.append(_rate(m['praezision']['k'], m['praezision']['n'], label, 'in der Stichprobe beurteilte Funde', m['hinweis']))
    if pm:
        w = pm['website_precision']
        research.append(_rate(w['hit'], w['of'], 'Trefferquote Websites (letzte Pilot-Stichprobe)', 'gezeigte Websites in der Stichprobe', pm['notice']))
    with_need = _count(conn, "SELECT COUNT(DISTINCT lead_id) FROM discovery WHERE confirmed_at<>''")
    contacted = sum(stages[s] for s in ('kontakt', 'antwort', 'termin', 'angebot', 'gewonnen', 'verloren'))
    sent = _count(conn, "SELECT COUNT(*) FROM proposals WHERE status IN ('gesendet_manuell','angenommen','abgelehnt') AND superseded_by IS NULL")
    won_offers = _count(conn, "SELECT COUNT(*) FROM proposals WHERE status='angenommen' AND superseded_by IS NULL")
    decided_leads = stages['gewonnen'] + stages['verloren']
    sales = [
        _rate(contacted, leads, 'Firmen im Kontakt oder weiter', 'Firmen im Bestand'),
        _rate(with_need, contacted, 'Bestätigter Bedarf', 'Firmen im Kontakt oder weiter', 'nur im Gespräch bestätigt'),
        _rate(won_offers, sent, 'Angenommene Angebote', 'versendete Angebote (ohne ersetzte Fassungen)'),
        _rate(stages['gewonnen'], decided_leads, 'Gewonnen', 'entschiedene Firmen (gewonnen + verloren)'),
    ]
    inv = conn.execute("""SELECT COUNT(*), COALESCE(SUM(net_cents),0) FROM invoices WHERE status IN ('offen','teilbezahlt','bezahlt')
                          AND kind='rechnung' AND substr(issue_date,1,4)=?""", (year,)).fetchone() if _count(conn, "SELECT COUNT(*) FROM sqlite_master WHERE name='invoices'") else (0, 0)
    paid = _count(conn, "SELECT COUNT(*) FROM invoices WHERE status='bezahlt' AND kind='rechnung' AND substr(issue_date,1,4)=?", (year,))
    billing = {'year': year, 'invoices': inv[0], 'net_eur': round(inv[1] / 100, 2),
               'paid': _rate(paid, inv[0], 'Bezahlte Rechnungen', f'festgeschriebene Rechnungen {year}')}
    return {'funnel': [{'stage': s, 'count': stages[s]} for s in STAGES], 'leads': leads, 'research': research, 'sales': sales,
            'billing': billing, 'kontaktkosten': {'je_kontakt': kz['je_kontakt'], 'nenner': kz['nenner'], 'hinweis': kz.get('hinweis', '')},
            'candidates': cand, 'crm_contacts': crm,
            'notice': 'Jede Quote mit Zähler und Nenner; ohne Nenner keine Zahl. Kleine Basis (unter 30) nur als grobe Richtung lesen. '
                      'Keine Prognose, keine Euro-Schätzung ohne Messwerte.'}


def route_arbeitsansichten(h, conn, method, route):
    if method != 'GET':
        return False
    fn = {'/api/ansichten/recherche': research_workspace, '/api/ansichten/signale': signal_monitor,
          '/api/ansichten/karte': geo_view, '/api/ansichten/kennzahlen': kennzahlen}.get(route)
    if not fn:
        return False
    h._send(200, fn(conn))
    return True
