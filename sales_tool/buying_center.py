"""Buying Center, vier getrennte Bewertungen und geprüfte Kontaktstrategie (Plan R4.4, R4.5).

Vier Bewertungen, die NIE zu einer Zahl verrechnet werden – ein hoher Wert in einer gleicht eine schwache andere nicht aus:

1. Unternehmenspassung  – Übereinstimmung mit dem Zielkundenprofil (``qualification.fit``, A/B/C).
2. Quellenqualität      – Wie gut sind Firmendaten und Beziehungen belegt und geprüft?
3. Rollenrelevanz       – Sind die für das Angebot wichtigen Rollen mit belegten Personen besetzt?
4. Bestätigter Bedarf   – Hat die Firma selbst einen Bedarf bestätigt (``workday.need_status``)?

Keine Bewertung erteilt eine Kontakterlaubnis (Regel 3: „Gefunden ist nicht erlaubt“). Die Kontaktsperre steht immer zuerst.
Rollen im Buying Center sind Hypothesen über Zuständigkeit; Entscheidungsbefugnis ist erst nach dem Gespräch belegt.
"""
from __future__ import annotations

import json

# Rollen im Buying Center für Website-/Digitalangebote: (Schlüssel, Bezeichnung, Rollen aus research.roles, Begründung)
SLOTS = (
    ('entscheidung', 'Entscheidung (Geschäftsleitung)', ('geschaeftsfuehrung', 'vorstand', 'inhaber', 'gruender'),
     'Unterschreibt meist Aufträge dieser Größe – Befugnis im Gespräch klären.'),
    ('fachbereich', 'Fachbereich (Marketing / Vertrieb)', ('marketing_leitung', 'marketing', 'vertrieb_leitung', 'vertrieb'),
     'Nutzt Website und Anfragen täglich, formuliert den Bedarf.'),
    ('technik', 'Technik (IT / Digitalisierung)', ('it_leitung', 'it'), 'Betrieb, Schnittstellen, Datenschutz-Technik.'),
    ('budget', 'Budget (Finanzen / Einkauf / Prokura)', ('finanzen_leitung', 'finanzen', 'einkauf_leitung', 'einkauf', 'prokura'),
     'Freigabe von Budget und Bestellung.'),
)
LEVELS = (('gut', 70), ('mittel', 40), ('schwach', 0))
CORE_FACTS = ('legal_name', 'legal_form', 'street', 'zip', 'city', 'register_court', 'register_number')
NOTICE = ('Vier getrennte Bewertungen – sie werden nicht verrechnet. Keine davon ist eine Kontakterlaubnis; '
          'maßgeblich bleiben Kontaktsperre, Rechtsstatus und ein bestätigter Bedarf vor jedem Angebot.')


def _level(score):
    if score is None:
        return 'unbekannt'
    for name, lo in LEVELS:
        if score >= lo:
            return name
    return 'schwach'


def _lead(conn, lead_id):
    row = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    if not row:
        raise LookupError('Firma nicht gefunden.')
    return row


def _claims(conn, lead_id):
    from .org_graph import claim_view
    return [claim_view(conn, r) for r in conn.execute("SELECT * FROM relation_claims WHERE lead_id=? AND status<>'verworfen'", (lead_id,))]


def _people(conn, lead_id):
    from .org_graph import _person_row, parse_node
    out = {}
    for c in _claims(conn, lead_id):
        if c['kind'] != 'works_for':
            continue
        kind, ident = parse_node(c['source'])
        row = _person_row(conn, kind, ident)
        if row is None:
            continue
        out[c['source']] = {'node': c['source'], 'name': row['full_name'], 'title': c['title'] or row['job_title'], 'role_key': c['role_key'],
                            'crm': kind == 'contact', 'status': c['status'], 'period': c['period'], 'claim_id': c['id'],
                            'evidence': c['evidence'][:2], 'evidence_complete': c['evidence_complete']}
    return list(out.values())


def source_quality(conn, lead_id, claims=None):
    """Belegqualität: Anteil geprüfter Kernfakten mit Quelle, Anteil vollständig belegter Beziehungen, Anteil bestätigter."""
    claims = _claims(conn, lead_id) if claims is None else claims
    facts = {r['field'] for r in conn.execute("""SELECT field FROM company_facts WHERE lead_id=? AND status='bestaetigt'
                                                 AND source_url<>'' AND excerpt<>''""", (lead_id,))}
    parts, detail = [], []
    core = sum(1 for f in CORE_FACTS if f in facts)
    parts.append(core / len(CORE_FACTS))
    detail.append(f'{core} von {len(CORE_FACTS)} Kernfakten geprüft und belegt')
    current = [c for c in claims if c['period'] == 'aktuell']
    if current:
        complete = sum(1 for c in current if c['evidence_complete'])
        confirmed = sum(1 for c in current if c['status'] == 'bestaetigt')
        parts += [complete / len(current), confirmed / len(current)]
        detail += [f'{complete} von {len(current)} Beziehungen mit vollständigem Beleg', f'{confirmed} von {len(current)} von dir bestätigt']
    else:
        detail.append('noch keine Beziehungen recherchiert')
    known = bool(facts) or bool(current)
    score = round(100 * sum(parts) / len(parts)) if known else None
    gaps = [f for f in CORE_FACTS if f not in facts]
    return {'key': 'quellen', 'label': 'Quellenqualität', 'score': score, 'level': _level(score), 'detail': detail,
            'gaps': gaps, 'basis': 'Firmendaten (geprüft, mit Fundstelle) und Beziehungen (Beleg v2, Prüfung)'}


def role_relevance(conn, lead_id, people=None):
    people = _people(conn, lead_id) if people is None else people
    current = [p for p in people if p['period'] == 'aktuell']
    slots, points = [], 0
    for key, label, roles, why in SLOTS:
        hits = [p for p in current if p['role_key'] in roles]
        confirmed = [p for p in hits if p['status'] == 'bestaetigt']
        state = 'belegt' if confirmed else ('hypothese' if hits else 'offen')
        points += {'belegt': 2, 'hypothese': 1, 'offen': 0}[state]
        slots.append({'key': key, 'label': label, 'state': state, 'why': why,
                      'people': [{'node': p['node'], 'name': p['name'], 'title': p['title'], 'status': p['status'], 'crm': p['crm'],
                                  'claim_id': p['claim_id']} for p in (confirmed or hits)][:4]})
    score = round(100 * points / (2 * len(SLOTS)))
    return {'key': 'rollen', 'label': 'Rollenrelevanz', 'score': score, 'level': _level(score), 'slots': slots,
            'detail': [f"{sum(s['state'] == 'belegt' for s in slots)} von {len(SLOTS)} Rollen bestätigt besetzt, "
                       f"{sum(s['state'] == 'hypothese' for s in slots)} als Hypothese, {sum(s['state'] == 'offen' for s in slots)} offen"],
            'basis': 'Nur aktuelle Beziehungen „arbeitet für“ mit Rolle aus dem Titel. Keine Aussage über Entscheidungsbefugnis.'}


def company_fit(conn, lead):
    from .qualification import fit
    f = fit(conn, lead)
    return {'key': 'passung', 'label': 'Unternehmenspassung', 'score': f['score'], 'grade': f['grade'],
            'level': {'A': 'gut', 'B': 'mittel', 'C': 'schwach', 'X': 'ausschluss'}.get(f['grade'], 'unbekannt'),
            'detail': [f['verdict']], 'missing': f['missing'], 'basis': 'Zielkundenprofil (Branche, Größe, Entfernung, Anlass, Website)'}


def confirmed_need(conn, lead_id):
    from .workday import need_status
    ns = need_status(conn, lead_id)
    return {'key': 'bedarf', 'label': 'Bestätigter Bedarf', 'confirmed': ns['confirmed'], 'level': 'bestaetigt' if ns['confirmed'] else 'offen',
            'score': None, 'detail': [f"bestätigt am {ns['confirmed_at'][:10]}" if ns['confirmed'] else
                                      ('Bedarfsanalyse begonnen, nicht bestätigt' if ns['problem'] else 'nicht bestätigt')],
            'basis': 'Nur was die Firma selbst bestätigt hat (Gespräch, Termin, schriftlich). Signale sind kein Bedarf.'}


def buying_center(conn, lead_id):
    """Buying Center mit vier getrennten Bewertungen. Kein Gesamtwert, keine Kontakterlaubnis."""
    from .workday import contact_lock
    lead = _lead(conn, lead_id)
    lock = contact_lock(conn, lead)
    claims = _claims(conn, lead_id)
    people = _people(conn, lead_id)
    assessments = [company_fit(conn, lead), source_quality(conn, lead_id, claims), role_relevance(conn, lead_id, people),
                   confirmed_need(conn, lead_id)]
    return {'lead_id': lead_id, 'company': lead['company'], 'lock': lock, 'assessments': assessments,
            'slots': assessments[2]['slots'], 'historic': [p for p in people if p['period'] == 'historisch'],
            'combined': None, 'contact_permission': False, 'notice': NOTICE}


# ---------------------------------------------------------------- Kontaktstrategie (R4.5)

def _stmt(kind, text, evidence=None, hypothesis=False):
    """Eine Aussage im Dossier: mit Beleg (Quelle + Wortlaut) ODER ausdrücklich als Hypothese/Vorschlag markiert."""
    ev = [e for e in (evidence or []) if e.get('source_url')]
    label = 'Beleg' if ev and not hypothesis else ('Hypothese' if kind in ('hypothese', 'gegenindiz', 'fakt') else 'Vorschlag')
    if kind == 'luecke':
        label = 'Lücke'
    return {'kind': kind, 'text': text, 'label': label, 'evidence': ev[:2]}


def contact_strategy(conn, lead_id):
    """Geprüfte Kontaktstrategie: Fakten (mit Beleg), Gegenindizien, Hypothesen, neutrale Frage, nächster Schritt, Lücken.
    Jede Aussage trägt einen Beleg oder ist als „Hypothese“, „Vorschlag“ bzw. „Lücke“ markiert."""
    bc = buying_center(conn, lead_id)
    lead = _lead(conn, lead_id)
    fit, quality, roles, need = bc['assessments']
    out = []
    labels = {'legal_name': 'Firmenname', 'legal_form': 'Rechtsform', 'city': 'Ort', 'register_court': 'Registergericht',
              'register_number': 'Registernummer', 'street': 'Straße', 'zip': 'PLZ'}
    for r in conn.execute("""SELECT field, value, source_url, excerpt FROM company_facts WHERE lead_id=? AND status='bestaetigt'
                             AND source_url<>'' ORDER BY id DESC""", (lead_id,)):
        if r['field'] in labels and not any(s['text'].startswith(labels[r['field']] + ':') for s in out):
            out.append(_stmt('fakt', f"{labels[r['field']]}: {r['value']}", [{'source_url': r['source_url'], 'quote': r['excerpt'][:200]}]))
    for slot in roles['slots']:
        for p in slot['people']:
            claim = conn.execute('SELECT * FROM relation_claims WHERE id=?', (p['claim_id'],)).fetchone()
            from .org_graph import claim_view
            ev = claim_view(conn, claim)['evidence'] if claim else []
            if p['status'] == 'bestaetigt':
                out.append(_stmt('fakt', f"{p['name']} – {p['title']} (laut Quelle)", ev))
                out.append(_stmt('hypothese', f"{p['name']} ist für „{slot['label']}“ zuständig – Zuständigkeit und Befugnis im Gespräch klären.",
                                 hypothesis=True))
            else:
                out.append(_stmt('hypothese', f"{p['name']} – {p['title']}: Rolle „{slot['label']}“ noch nicht geprüft.", ev, hypothesis=True))
    for r in conn.execute("""SELECT full_name, status_reason FROM contact_candidates WHERE lead_id=? AND status='widerspruechlich'""", (lead_id,)):
        out.append(_stmt('gegenindiz', f"{r['full_name']}: {r['status_reason'] or 'Quelle nennt einen anderen Arbeitgeber'}", hypothesis=True))
    for p in bc['historic']:
        out.append(_stmt('gegenindiz', f"{p['name']} war {p['title']} – laut Quelle nicht mehr aktuell.", p['evidence']))
    for r in conn.execute("""SELECT title, evidence, sources_json FROM buying_signals WHERE lead_id=? AND polarity='contra'
                             AND status<>'verworfen' ORDER BY id DESC LIMIT 3""", (lead_id,)):
        src = _first_source(r['sources_json'])
        out.append(_stmt('gegenindiz', r['title'], [{'source_url': src, 'quote': (r['evidence'] or '')[:200]}] if src else None,
                         hypothesis=not src))
    for r in conn.execute('SELECT hypothesis, strength FROM signal_correlations WHERE lead_id=? ORDER BY score DESC LIMIT 2', (lead_id,)):
        out.append(_stmt('hypothese', f"{r['hypothesis']} ({r['strength']})", hypothesis=True))
    out.append(_stmt('frage', _neutral_question(roles, need)))
    out.append(_stmt('naechster_schritt', _next_step(bc['lock'], lead, fit, quality, roles, need)))
    for g in quality['gaps'][:4]:
        out.append(_stmt('luecke', f"Kernfakt fehlt oder ist ungeprüft: {labels.get(g, g)}"))
    for slot in roles['slots']:
        if slot['state'] == 'offen':
            out.append(_stmt('luecke', f"Rolle unbekannt: {slot['label']}"))
    if not need['confirmed']:
        out.append(_stmt('luecke', 'Bedarf nicht bestätigt – kein Angebot vor der Bestätigung.'))
    return {'lead_id': lead_id, 'company': lead['company'], 'lock': bc['lock'], 'statements': out, 'assessments': bc['assessments'],
            'notice': 'Jede Aussage trägt einen Beleg oder ist als Hypothese, Vorschlag oder Lücke markiert. ' + NOTICE}


def _first_source(text):
    try:
        for s in json.loads(text or '[]'):
            url = s.get('url') if isinstance(s, dict) else s
            if isinstance(url, str) and url.startswith('http'):
                return url
    except ValueError:
        pass
    return ''


def _neutral_question(roles, need):
    slot = {s['key']: s for s in roles['slots']}
    if slot['entscheidung']['state'] != 'belegt':
        return 'Wer ist bei Ihnen außer Ihnen an einer Entscheidung zur Website beteiligt?'
    if not need['confirmed']:
        return 'Was soll Ihre Website in den nächsten zwölf Monaten vor allem leisten?'
    return 'Wie läuft bei Ihnen die Freigabe eines solchen Projekts ab – wer muss zustimmen?'


def _next_step(lock, lead, fit, quality, roles, need):
    """Reihenfolge: Sperre → Belegqualität → Bedarf → Rollen. Ein hoher Fit überspringt keinen dieser Schritte."""
    if lock:
        return f'Keine Ansprache: Kontaktsperre ({lock}).'
    if lead['permission'] in ('', 'unbekannt'):
        return 'Rechtsstatus Kontakt klären, bevor jemand angesprochen wird.'
    if quality['level'] in ('schwach', 'unbekannt'):
        return 'Belege prüfen: Impressum übernehmen und Beziehungen bestätigen – die Quellenqualität ist zu schwach für eine Ansprache.'
    if not need['confirmed']:
        return 'Bedarf im Gespräch klären und dokumentieren – erst danach ein Angebot.'
    if any(s['state'] == 'offen' for s in roles['slots']):
        return 'Offene Rollen im Gespräch erfragen (neutrale Frage oben).'
    return 'Angebot auf Grundlage des bestätigten Bedarfs vorbereiten.'
