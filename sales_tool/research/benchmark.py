"""Recherche-Benchmark (SDQ-006): Wie vollständig und wie richtig findet SignalDesk Firmen?

Zwei Dateien, beide JSON:

Referenzliste (`signaldesk-research-reference/1`) – von Menschen geprüft, nie von SignalDesk erzeugt:
    {"format": "signaldesk-research-reference/1", "name": "...", "synthetic": false,
     "queries": [{"id": "q1", "description": "Steuerberater, PLZ 70173–70199", "complete": true, "method": "...",
                  "companies": [{"ref_id": "r1", "name": "Muster Steuerberatung GmbH", "zip": "70173", "city": "Stuttgart",
                                 "website": "muster-stb.de", "register_id": "HRB 12345", "lei": "", "status": "aktiv",
                                 "evidence": ["https://..."], "checked_by": ["AB", "CD"], "checked_on": "2026-11-20"}]}]}

    website/register_id: Text = geprüfter Wert · null = geprüft, gibt es nicht · Feld fehlt = nicht geprüft (zählt nicht).
    status: aktiv (gehört dazu) · geschlossen · ausser_bereich (falsche Branche/Ort) – wer diese findet, hat sicher falsch gefunden.
    complete: true nur, wenn die Liste das Gebiet abschließend erfasst. Sonst ist die Präzision nur eine untere Schranke.

Lauf (`signaldesk-research-run/1`) – was SignalDesk gefunden hat, z. B. per `export_run()` aus einer Datenbank:
    {"format": "signaldesk-research-run/1", "system": "SignalDesk 2.0.0-dev57",
     "queries": [{"id": "q1", "candidates": [{"cand_id": "c1", "name": "...", "zip": "...", "city": "...",
                                               "website": "...", "register_id": "...", "lei": "..."}]}]}

Zuordnung Lauf ↔ Referenz über `identity.decide()` OHNE Website – sonst würde eine falsch zugeordnete Website die Zuordnung
selbst verfälschen. Die Website wird danach getrennt bewertet. Nur „sicher dieselbe Firma“ zählt als Treffer; „möglich“ wird
gezählt, aber nicht als Treffer gewertet.

Grundsatz: Dieses Modul rechnet nur. Ergebnisse gibt es erst mit einer Referenzliste echter Prüfer; synthetische Listen
(`"synthetic": true`) prüfen nur das Werkzeug, und der Bericht sagt das in der ersten Zeile.
Personendaten gehören nicht in die Dateien: unbekannte Felder (z. B. E-Mail, Ansprechpartner) werden abgelehnt.
Ausnahme seit AP04: ``persons`` je Referenzfirma mit nur Name und Funktion (für Rollenpräzision und -Recall). Eine solche Liste
liegt außerhalb des Repositorys; ``public_summary`` gibt für das Repository nur Zahlen aus, ``misclassifications`` Namen nur für
die lokale Datei.
"""
from __future__ import annotations

import datetime as dt
import math
import re
import sqlite3

from . import identity

REF_FORMAT = 'signaldesk-research-reference/1'
RUN_FORMAT = 'signaldesk-research-run/1'
STATUSES = ('aktiv', 'geschlossen', 'ausser_bereich')
REF_FIELDS = {'ref_id', 'name', 'legal_form', 'street', 'zip', 'city', 'website', 'register_id', 'lei', 'status', 'evidence',
              'checked_by', 'checked_on', 'note', 'sector', 'size', 'persons'}
CAND_FIELDS = {'cand_id', 'name', 'legal_form', 'street', 'zip', 'city', 'website', 'register_id', 'lei', 'source', 'lead_id',
               'persons', 'evidence'}
# AP04: Schichtung der Referenzliste (R1.6) – Bereich und Größe; leer = „unbekannt“
SECTORS = ('handwerk', 'dienstleistung', 'industrie')
SIZES = ('klein', 'mittel', 'gross')
PERSON_FIELDS = {'name', 'role'}  # Personen in der Referenz: nur Name und Funktion, nie Kontaktwege
QUERY_FIELDS = {'id', 'description', 'complete', 'method', 'area', 'industry', 'companies'}
_DATE = re.compile(r'^\d{4}-\d{2}-\d{2}$')


# ---------------------------------------------------------------- Prüfen der Dateien

def _reviewers(entry):
    cb = entry.get('checked_by')
    if isinstance(cb, str):
        cb = [cb]
    return [c.strip() for c in (cb or []) if isinstance(c, str) and c.strip()]


def validate_reference(ref, pilot=False):
    """Gibt eine Liste von Fehlern zurück (leer = in Ordnung)."""
    errs = []
    pilot_firms, strata = set(), set()
    if not isinstance(ref, dict) or ref.get('format') != REF_FORMAT:
        return [f'format muss "{REF_FORMAT}" sein']
    queries = ref.get('queries')
    if not isinstance(queries, list) or not queries:
        return ['queries fehlt oder ist leer']
    seen_q = set()
    for qi, q in enumerate(queries):
        where = f'queries[{qi}]'
        if not isinstance(q, dict):
            errs.append(f'{where}: kein Objekt')
            continue
        qid = q.get('id')
        if not isinstance(qid, str) or not qid:
            errs.append(f'{where}: id fehlt')
        elif qid in seen_q:
            errs.append(f'{where}: id "{qid}" doppelt')
        seen_q.add(qid)
        for k in sorted(set(q) - QUERY_FIELDS):
            errs.append(f'{where}: unbekanntes Feld "{k}"')
        if not isinstance(q.get('complete'), bool):
            errs.append(f'{where}: complete muss true oder false sein')
        comps = q.get('companies')
        if not isinstance(comps, list):
            errs.append(f'{where}: companies fehlt')
            continue
        seen_r = set()
        for ci, c in enumerate(comps):
            w = f'{where}.companies[{ci}]'
            if not isinstance(c, dict):
                errs.append(f'{w}: kein Objekt')
                continue
            for k in sorted(set(c) - REF_FIELDS):
                errs.append(f'{w}: unbekanntes Feld "{k}" (Personendaten gehören nicht in die Referenzliste)')
            rid = c.get('ref_id')
            if not isinstance(rid, str) or not rid:
                errs.append(f'{w}: ref_id fehlt')
            elif rid in seen_r:
                errs.append(f'{w}: ref_id "{rid}" doppelt')
            seen_r.add(rid)
            if not (c.get('name') or '').strip():
                errs.append(f'{w}: name fehlt')
            if c.get('status') not in STATUSES:
                errs.append(f'{w}: status muss einer von {", ".join(STATUSES)} sein')
            if not _reviewers(c):
                errs.append(f'{w}: checked_by fehlt (wer hat geprüft?)')
            if pilot:
                pilot_firms.add(((c.get('name') or '').strip().casefold(), c.get('zip') or ''))
                if len({v.casefold() for v in _reviewers(c)}) < 2:
                    errs.append(f'{w}: zwei unterschiedliche Prüfkürzel erforderlich')
                if c.get('size') in SIZES and c.get('sector') in SECTORS:
                    strata.add((c['sector'], c['size']))
                else:
                    errs.append(f'{w}: Bereich und Größenklasse für die Endmessung erforderlich')
            if not _DATE.match(str(c.get('checked_on') or '')):
                errs.append(f'{w}: checked_on fehlt oder ist kein Datum JJJJ-MM-TT')
            ev = c.get('evidence')
            if not isinstance(ev, list) or not [e for e in ev if isinstance(e, str) and e.strip()]:
                errs.append(f'{w}: evidence fehlt (mindestens ein Beleg)')
            for key in ('website', 'register_id'):
                if key in c and c[key] is not None and not isinstance(c[key], str):
                    errs.append(f'{w}: {key} muss Text oder null sein')
            if c.get('sector', '') not in ('', *SECTORS):
                errs.append(f'{w}: sector muss einer von {", ".join(SECTORS)} sein')
            if c.get('size', '') not in ('', *SIZES):
                errs.append(f'{w}: size muss einer von {", ".join(SIZES)} sein')
            if 'persons' in c:
                ps = c['persons']
                if not isinstance(ps, list):
                    errs.append(f'{w}: persons muss eine Liste sein')
                    continue
                for pi, person in enumerate(ps):
                    if not isinstance(person, dict) or not str(person.get('name') or '').strip():
                        errs.append(f'{w}.persons[{pi}]: name fehlt')
                    elif set(person) - PERSON_FIELDS:
                        errs.append(f'{w}.persons[{pi}]: nur name und role erlaubt (keine Kontaktwege)')
    if pilot:
        if ref.get('synthetic') or len(pilot_firms) < 100:
            errs.append('Pilotprüfung erfordert mindestens 100 echte, unterschiedliche Firmeneinträge.')
        missing = [f'{sector}/{size}' for sector in SECTORS for size in SIZES if (sector, size) not in strata]
        if missing:
            errs.append('Unbesetzte Gruppen: ' + ', '.join(missing))
    return errs


def validate_run(run):
    errs = []
    if not isinstance(run, dict) or run.get('format') != RUN_FORMAT:
        return [f'format muss "{RUN_FORMAT}" sein']
    queries = run.get('queries')
    if not isinstance(queries, list):
        return ['queries fehlt']
    for qi, q in enumerate(queries):
        if not isinstance(q, dict) or not isinstance(q.get('id'), str):
            errs.append(f'queries[{qi}]: id fehlt')
            continue
        cands = q.get('candidates')
        if not isinstance(cands, list):
            errs.append(f'queries[{qi}]: candidates fehlt')
            continue
        for ci, c in enumerate(cands):
            if not isinstance(c, dict) or not (c.get('name') or '').strip():
                errs.append(f'queries[{qi}].candidates[{ci}]: name fehlt')
                continue
            for k in sorted(set(c) - CAND_FIELDS):
                errs.append(f'queries[{qi}].candidates[{ci}]: unbekanntes Feld "{k}"')
    return errs


# ---------------------------------------------------------------- Rechnen

def wilson(k, n, z=1.96):
    """95-%-Vertrauensbereich (Wilson) für k Treffer aus n. None bei n = 0."""
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def _rate(k, n):
    return {'value': round(k / n, 3) if n else None, 'k': k, 'n': n, 'ci95': wilson(k, n)}


def _ident(item):
    """Für die Zuordnung: alles außer der Website."""
    return {'name': item.get('name') or '', 'legal_form': item.get('legal_form') or '', 'zip': item.get('zip') or '',
            'city': item.get('city') or '', 'register_id': item.get('register_id') or '', 'lei': item.get('lei') or ''}


def _match(refs, cands):
    """Eins-zu-eins-Zuordnung, beste Paare zuerst. Gibt (pairs, dup_cands, possible_cands, unmatched_cands) zurück."""
    scored, possible = [], set()
    for ci, c in enumerate(cands):
        for ri, r in enumerate(refs):
            verdict, score, reason = identity.decide(_ident(r), _ident(c))
            if verdict == 'same':
                scored.append((-score, ri, ci, reason))
            elif verdict == 'possible':
                possible.add(ci)
    scored.sort()
    used_r, used_c, pairs = set(), set(), []
    for neg, ri, ci, reason in scored:
        if ri in used_r or ci in used_c:
            continue
        used_r.add(ri)
        used_c.add(ci)
        pairs.append((ri, ci, reason))
    dup = sorted({ci for _, ri, ci, _ in scored if ci not in used_c and ri in used_r})
    rest = [ci for ci in range(len(cands)) if ci not in used_c and ci not in dup]
    poss = [ci for ci in rest if ci in possible]
    unmatched = [ci for ci in rest if ci not in possible]
    return pairs, dup, poss, unmatched


def _field_verdict(ref_val_present, ref_val, cand_val, norm):
    """'nicht_geprueft' | 'richtig' | 'falsch' | 'fehlt' | 'ueberfluessig' | 'richtig_leer'"""
    if not ref_val_present:
        return 'nicht_geprueft'
    rv, cv = norm(ref_val or ''), norm(cand_val or '')
    if ref_val is None or not rv:
        return 'ueberfluessig' if cv else 'richtig_leer'
    if not cv:
        return 'fehlt'
    return 'richtig' if rv == cv else 'falsch'


_FIELDS = (('website', identity.norm_domain), ('register_id', identity.norm_register))


def _blank_counts():
    return {'refs_in_scope': 0, 'refs_out_of_scope': 0, 'found': 0, 'true_pos': 0, 'false_pos_known': 0, 'duplicates': 0,
            'possible_only': 0, 'unmatched': 0, 'unmatched_judgeable': 0,
            'fields': {f: {k: 0 for k in ('richtig', 'falsch', 'fehlt', 'ueberfluessig', 'richtig_leer', 'nicht_geprueft')}
                       for f, _ in _FIELDS},
            # AP04: Firmenzuordnung, Personen/Rollen und Belege (nur bei Treffern)
            'company_match': {'richtig': 0, 'bewertet': 0},
            'persons': {'gefunden': 0, 'richtig': 0, 'soll': 0},
            'evidence': {'belegt': 0, 'werte': 0}}


def _add(total, part):
    for k, v in part.items():
        if isinstance(v, dict):
            _add(total[k], v)
        else:
            total[k] += v


_TITLE = re.compile(r'\b(?:dr|prof|dipl|ing|med|rer|nat|phil|jur|mba)\b\.?|[.,]', re.I)


def norm_person(name):
    """Name zum Vergleich: ohne akademische Titel und Satzzeichen, klein, einfache Leerzeichen."""
    return ' '.join(_TITLE.sub(' ', str(name or '')).casefold().split())


def role_key(title):
    """Funktion → normalisierte Rolle (research/roles.py); unbekannt = „unklar“."""
    from . import roles
    hit = roles.normalize(title)
    return hit['role'] if hit else 'unklar'


def _score_persons(gold_list, found_list):
    """Richtig = Name in der Referenz UND gleiche normalisierte Rolle. Gibt (gefunden, richtig, soll, falsch, fehlt) zurück."""
    gold = {norm_person(p['name']): role_key(p.get('role')) for p in gold_list if norm_person(p.get('name'))}
    got = {}
    for p in found_list:
        n = norm_person(p.get('name'))
        if n and n not in got:
            got[n] = p.get('role') or 'unklar'
    right = {n for n, r in got.items() if gold.get(n) == r}
    false = sorted(f'{n} ({r})' for n, r in got.items() if n not in right)
    missed = sorted(f'{n} ({r})' for n, r in gold.items() if n not in right)
    return len(got), len(right), len(gold), false, missed


def _metrics(c, complete):
    m = {'recall': _rate(c['true_pos'], c['refs_in_scope'])}
    judged_fp = c['false_pos_known'] + c['duplicates'] + c['unmatched_judgeable']
    m['precision'] = _rate(c['true_pos'], c['true_pos'] + judged_fp)
    m['precision_kind'] = 'abschliessend' if complete else 'obere_schranke'
    # ohne abschließende Liste: im ungünstigsten Fall ist jeder nicht zugeordnete Kandidat falsch
    m['precision_lower_bound'] = _rate(c['true_pos'], c['found'])
    m['duplicate_rate'] = _rate(c['duplicates'], c['found'])
    m['company_match_precision'] = _rate(c['company_match']['richtig'], c['company_match']['bewertet'])
    m['role_precision'] = _rate(c['persons']['richtig'], c['persons']['gefunden'])
    m['role_recall'] = _rate(c['persons']['richtig'], c['persons']['soll'])
    m['evidence_coverage'] = _rate(c['evidence']['belegt'], c['evidence']['werte'])
    for f, _ in _FIELDS:
        d = c['fields'][f]
        scored = d['richtig'] + d['falsch'] + d['fehlt'] + d['ueberfluessig'] + d['richtig_leer']
        given = d['richtig'] + d['falsch'] + d['ueberfluessig']
        m[f] = {'accuracy': _rate(d['richtig'] + d['richtig_leer'], scored),
                'wrong_assignment_rate': _rate(d['falsch'] + d['ueberfluessig'], given),
                'coverage': _rate(d['richtig'] + d['falsch'], d['richtig'] + d['falsch'] + d['fehlt'])}
    return m


def evaluate(ref, run):
    """Wertet einen Lauf gegen die Referenz aus. Wirft ValueError bei ungültigen Dateien."""
    errs = validate_reference(ref) + validate_run(run)
    if errs:
        raise ValueError('; '.join(errs[:10]) + (f' (und {len(errs) - 10} weitere)' if len(errs) > 10 else ''))
    run_by_id = {q['id']: q.get('candidates') or [] for q in run['queries']}
    total, per_query, details = _blank_counts(), [], []
    all_complete = True
    reviewers_2 = refs_n = 0
    for q in ref['queries']:
        refs = q['companies']
        cands = run_by_id.get(q['id'], [])
        complete = bool(q.get('complete'))
        all_complete = all_complete and complete
        pairs, dup, poss, unmatched = _match(refs, cands)
        c = _blank_counts()
        c['refs_in_scope'] = sum(1 for r in refs if r['status'] == 'aktiv')
        c['refs_out_of_scope'] = len(refs) - c['refs_in_scope']
        c['found'] = len(cands)
        c['duplicates'] = len(dup)
        c['possible_only'] = len(poss)
        c['unmatched'] = len(unmatched) + len(poss)
        c['unmatched_judgeable'] = c['unmatched'] if complete else 0
        rows = []
        for ri, ci, reason in pairs:
            r, cand = refs[ri], cands[ci]
            if r['status'] != 'aktiv':
                c['false_pos_known'] += 1
                rows.append({'ref_id': r['ref_id'], 'cand_id': cand.get('cand_id', str(ci)), 'result': 'falsch_' + r['status'], 'reason': reason})
                continue
            c['true_pos'] += 1
            row = {'ref_id': r['ref_id'], 'cand_id': cand.get('cand_id', str(ci)), 'result': 'treffer', 'reason': reason}
            for f, norm in _FIELDS:
                v = _field_verdict(f in r, r.get(f), cand.get(f), norm)
                c['fields'][f][v] += 1
                row[f] = v
            # Company Match Precision: alle von SignalDesk genannten, geprüften Identitätswerte (Website, Register) stimmen
            claims = [row[f] for f, _ in _FIELDS if row[f] in ('richtig', 'falsch', 'ueberfluessig')]
            if claims:
                c['company_match']['bewertet'] += 1
                c['company_match']['richtig'] += all(v == 'richtig' for v in claims)
            if 'persons' in r:  # Feld fehlt = Personen nicht geprüft
                got, right, soll, false, missed = _score_persons(r['persons'], cand.get('persons') or [])
                for k, v in (('gefunden', got), ('richtig', right), ('soll', soll)):
                    c['persons'][k] += v
                row['persons_false'], row['persons_missed'] = false, missed
            ev = cand.get('evidence')
            if isinstance(ev, dict):  # nur Läufe mit Beleginformation (measure)
                vals = [bool(ev.get(f)) for f, _ in _FIELDS if (cand.get(f) or '').strip()]
                vals += [bool(p.get('evidence')) for p in cand.get('persons') or []]
                c['evidence']['werte'] += len(vals)
                c['evidence']['belegt'] += sum(vals)
                row['unbelegt'] = [f for f, _ in _FIELDS if (cand.get(f) or '').strip() and not ev.get(f)] + \
                    [p.get('name', '') for p in cand.get('persons') or [] if not p.get('evidence')]
            rows.append(row)
        matched_refs = {ri for ri, _, _ in pairs}
        for ri, r in enumerate(refs):
            refs_n += 1
            reviewers_2 += len({v.casefold() for v in _reviewers(r)}) >= 2
            if ri not in matched_refs and r['status'] == 'aktiv':
                rows.append({'ref_id': r['ref_id'], 'cand_id': '', 'result': 'nicht_gefunden'})
        for ci in dup:
            rows.append({'ref_id': '', 'cand_id': cands[ci].get('cand_id', str(ci)), 'result': 'dublette'})
        for ci in poss:
            rows.append({'ref_id': '', 'cand_id': cands[ci].get('cand_id', str(ci)), 'result': 'nur_moeglich'})
        for ci in unmatched:
            rows.append({'ref_id': '', 'cand_id': cands[ci].get('cand_id', str(ci)),
                         'result': 'falsch_gefunden' if complete else 'nicht_beurteilbar'})
        _add(total, c)
        per_query.append({'id': q['id'], 'description': q.get('description', ''), 'complete': complete, 'counts': c,
                          'metrics': _metrics(c, complete)})
        details.append({'id': q['id'], 'rows': rows})
    missing_runs = sorted(set(q['id'] for q in ref['queries']) - set(run_by_id))
    return {
        'reference': ref.get('name', ''), 'synthetic': bool(ref.get('synthetic')), 'system': run.get('system', ''),
        'match_engine': identity.engine(), 'evaluated_on': dt.date.today().isoformat(),
        'reviewer_coverage': {'entries': refs_n, 'two_or_more_reviewers': reviewers_2},
        'queries_without_run': missing_runs,
        'total': {'counts': total, 'metrics': _metrics(total, all_complete)},
        'queries': per_query, 'details': details,
    }


# ---------------------------------------------------------------- Bericht

def _pct(rate):
    if rate['value'] is None:
        return '–'
    ci = rate['ci95']
    value = f"{rate['value'] * 100:.1f}".replace('.', ',')
    return f"{value} % ({rate['k']}/{rate['n']}; 95 %: {ci[0] * 100:.0f}–{ci[1] * 100:.0f} %)"


def report_markdown(res):
    lines = []
    if res['synthetic']:
        lines += ['> **Synthetische Testdaten – kein Messergebnis.** Diese Auswertung prüft nur das Werkzeug.', '']
    lines += [f"# Recherche-Benchmark: {res['reference'] or 'ohne Namen'}", '',
              f"System: {res['system'] or 'unbekannt'} · Abgleich: {res['match_engine']} · ausgewertet am {res['evaluated_on']}", '',
              f"Referenzeinträge: {res['reviewer_coverage']['entries']}, davon von mindestens zwei Personen geprüft: "
              f"{res['reviewer_coverage']['two_or_more_reviewers']}", '']
    if res['queries_without_run']:
        lines += [f"Ohne Lauf (zählen mit 0 gefunden): {', '.join(res['queries_without_run'])}", '']
    t, m = res['total']['counts'], res['total']['metrics']
    prec_note = '' if m['precision_kind'] == 'abschliessend' else \
        ' – nicht abschließende Liste: obere Schranke, untere Schranke siehe nächste Zeile'
    lines += ['## Gesamt', '', '| Messgröße | Wert |', '|---|---|',
              f"| Vollständigkeit (Recall) | {_pct(m['recall'])} |",
              f"| Genauigkeit (Präzision){prec_note} | {_pct(m['precision'])} |",
              f"| Präzision, ungünstigster Fall | {_pct(m['precision_lower_bound'])} |",
              f"| Dubletten im Ergebnis | {_pct(m['duplicate_rate'])} |",
              f"| Website richtig (bei geprüften Treffern) | {_pct(m['website']['accuracy'])} |",
              f"| **Website falsch zugeordnet** | {_pct(m['website']['wrong_assignment_rate'])} |",
              f"| Registernummer richtig | {_pct(m['register_id']['accuracy'])} |",
              f"| Registernummer falsch zugeordnet | {_pct(m['register_id']['wrong_assignment_rate'])} |", '',
              f"Gefunden {t['found']} · Treffer {t['true_pos']} · sicher falsch (geschlossen/außerhalb) {t['false_pos_known']} · "
              f"Dubletten {t['duplicates']} · nur „möglich“ {t['possible_only']} · nicht zugeordnet {t['unmatched']}", '',
              '## Je Suche', '', '| Suche | abschließend | Recall | Präzision | Website falsch |', '|---|---|---|---|---|']
    for q in res['queries']:
        qm = q['metrics']
        lines.append(f"| {q['id']} {q['description']} | {'ja' if q['complete'] else 'nein'} | {_pct(qm['recall'])} | "
                     f"{_pct(qm['precision'])} | {_pct(qm['website']['wrong_assignment_rate'])} |")
    lines += ['', 'Treffer = sicher dieselbe Firma nach Name, Rechtsform, Ort, Register oder LEI (ohne Website). '
                  '„Nur möglich“ zählt nicht als Treffer.', '']
    return '\n'.join(lines)


# ---------------------------------------------------------------- Abstimm- und Testmenge (AP04)

SPLITS = ('abstimmung', 'test')
DEFAULT_SEED = 2026


def stratum(entry):
    return f"{entry.get('sector') or 'unbekannt'}/{entry.get('size') or 'unbekannt'}"


def pool_reference(ref, query_id=''):
    """Alle Suchen (oder nur ``query_id``) als eine Suche „alle“ – die Datenbank enthält die Recherche zur ganzen Liste.
    ref_id wird zu „Suche/Ref-Nr“; abschließend nur, wenn jede einbezogene Suche abschließend ist."""
    qs = [q for q in ref['queries'] if not query_id or q['id'] == query_id]
    if not qs:
        raise ValueError(f'Suche „{query_id}“ gibt es in der Referenzliste nicht.')
    comps = [{**c, 'ref_id': f"{q['id']}/{c['ref_id']}"} for q in qs for c in q['companies']]
    return {**ref, 'queries': [{'id': 'alle', 'description': '', 'complete': all(q.get('complete') for q in qs), 'method': '',
                                'companies': comps}]}


def split_reference(pooled, seed=DEFAULT_SEED):
    """Feste, geschichtete Trennung einer ``pool_reference``: je Schicht (Bereich/Größe) nach SHA-256(Seed, Suche/Ref-Nr) sortiert, dann
    abwechselnd Abstimm- und Testmenge – über alle Schichten fortlaufend. Gleicher Seed und gleiche Liste ergeben dieselbe
    Trennung; eine neue Zeile verschiebt nur die Einträge ihrer Schicht. → {"Suche/Ref-Nr": 'abstimmung'|'test'}"""
    import hashlib
    strata = {}
    for q in pooled['queries']:
        for c in q['companies']:
            key = c['ref_id']
            h = hashlib.sha256(f'{seed}|{key}'.encode()).hexdigest()
            strata.setdefault(stratum(c), []).append((h, key))
    out, i = {}, 0
    for name in sorted(strata):
        for _, key in sorted(strata[name]):
            out[key] = SPLITS[i % 2]
            i += 1
    return out


def select_split(pooled, run, keys):
    """Referenz und Lauf auf eine Menge beschränken. Kandidaten, die (sicher oder möglich) eine Firma der anderen Menge
    sind, fallen weg; nicht zuordenbare Kandidaten bleiben in beiden Mengen (ein Fehlfund zählt in jeder)."""
    q = pooled['queries'][0]
    inside = [c for c in q['companies'] if c['ref_id'] in keys]
    other = [c for c in q['companies'] if c['ref_id'] not in keys]
    cands = next((rq.get('candidates') or [] for rq in run['queries'] if rq['id'] == q['id']), [])
    keep = [c for c in cands if not any(identity.decide(_ident(o), _ident(c))[0] in ('same', 'possible') for o in other)]
    return ({**pooled, 'queries': [{**q, 'companies': inside}]},
            {**run, 'queries': [{'id': q['id'], 'candidates': keep}]})


# ---------------------------------------------------------------- Bericht für das Repository (nur Zahlen)

# E4 (bestätigt vom Eigentümer am 17.12.2026): Zielwerte des Plans; bewertet wird der Punktwert, der Wilson-Bereich steht daneben.
ZIELWERTE = {'company_match_precision': 0.95, 'role_precision': 0.95, 'role_recall': 0.70, 'evidence_coverage': 1.0}
ZIEL_MINUTEN_JE_KONTAKT = 3  # E4: Kernindikator, höchstens 3 Minuten je geprüftem Ansprechpartner (Messung im Pilot, R5.2)


def gates(metrics):
    """Ziel erreicht ja/nein je Kennzahl; ohne Nenner „keine Daten“ (None), nie „erreicht“."""
    out = {}
    for key, ziel in ZIELWERTE.items():
        value = (metrics.get(key) or {}).get('value')
        out[key] = {'ziel': ziel, 'wert': value, 'erreicht': None if value is None else value >= ziel}
    return out


def public_summary(res, split='', seed=None, strata=None):
    """Nur Zahlen und feste Begriffe – keine Firmen-, Personen- oder Ortsnamen, keine Beschreibungen, keine Einzelzeilen."""
    return {'format': 'signaldesk-research-measurement/1', 'synthetic': res['synthetic'], 'system': res['system'],
            'match_engine': res['match_engine'], 'evaluated_on': res['evaluated_on'], 'split': split, 'seed': seed,
            'strata': dict(sorted((strata or {}).items())), 'reviewer_coverage': res['reviewer_coverage'],
            'counts': res['total']['counts'], 'metrics': res['total']['metrics'], 'gates': gates(res['total']['metrics'])}


def summary_markdown(pub):
    m, t = pub['metrics'], pub['counts']
    lines = []
    if pub['synthetic']:
        lines += ['> **Synthetische Testdaten – kein Messergebnis.** Diese Auswertung prüft nur das Werkzeug.', '']
    prec_note = '' if m['precision_kind'] == 'abschliessend' else ' (nicht abschließende Liste: obere Schranke)'
    lines += ['# Referenzmessung', '',
              f"System: {pub['system'] or 'unbekannt'} · Abgleich: {pub['match_engine']} · ausgewertet am {pub['evaluated_on']} · "
              f"Menge: {pub['split'] or 'alle'} · Seed: {pub['seed']}", '',
              f"Referenzeinträge: {pub['reviewer_coverage']['entries']}, davon von mindestens zwei Personen geprüft: "
              f"{pub['reviewer_coverage']['two_or_more_reviewers']}", '',
              '| Schicht (Bereich/Größe) | Einträge |', '|---|---|']
    lines += [f'| {k} | {v} |' for k, v in pub['strata'].items()]
    lines += ['', '| Messgröße | Wert (Zähler/Nenner; 95-%-Wilson-Bereich) |', '|---|---|',
              f"| Company Match Precision | {_pct(m['company_match_precision'])} |",
              f"| Vollständigkeit (Recall Firmen) | {_pct(m['recall'])} |",
              f"| Präzision Firmen{prec_note} | {_pct(m['precision'])} |",
              f"| Präzision Firmen, ungünstigster Fall | {_pct(m['precision_lower_bound'])} |",
              f"| Rollenpräzision | {_pct(m['role_precision'])} |",
              f"| Rollen-Recall | {_pct(m['role_recall'])} |",
              f"| Evidenzabdeckung | {_pct(m['evidence_coverage'])} |",
              f"| Website falsch zugeordnet | {_pct(m['website']['wrong_assignment_rate'])} |",
              f"| Registernummer falsch zugeordnet | {_pct(m['register_id']['wrong_assignment_rate'])} |",
              f"| Dubletten im Ergebnis | {_pct(m['duplicate_rate'])} |", '',
              f"Gefunden {t['found']} · Treffer {t['true_pos']} · sicher falsch {t['false_pos_known']} · Dubletten {t['duplicates']} · "
              f"nur „möglich“ {t['possible_only']} · nicht zugeordnet {t['unmatched']}", '',
              'Definitionen: docs/RECHERCHE_BENCHMARK.md. Fehlklassifikationen stehen nur in der lokalen Liste, nicht hier.', '']
    names = {'company_match_precision': 'Company Match Precision', 'role_precision': 'Rollenpräzision', 'role_recall': 'Rollen-Recall',
             'evidence_coverage': 'Evidenzabdeckung'}
    lines += ['## Zielwerte (E4)', '', '| Messgröße | Ziel | erreicht |', '|---|---|---|']
    for key, g in pub.get('gates', {}).items():
        state = 'keine Daten' if g['erreicht'] is None else ('ja' if g['erreicht'] else 'nein')
        lines.append(f"| {names[key]} | ≥ {g['ziel'] * 100:.0f} % | {state} |")
    lines += ['', f'Kernindikator: höchstens {ZIEL_MINUTEN_JE_KONTAKT} Minuten je geprüftem Kontakt – gemessen im Pilot (R5.2).', '']
    return '\n'.join(lines)


def misclassifications(res, ref, run):
    """Fehlklassifikationen als Zeilen mit Namen – NUR für die lokale Datei außerhalb des Repositorys."""
    names_r = {c['ref_id']: c.get('name', '') for q in ref['queries'] for c in q['companies']}
    names_c = {c.get('cand_id', str(i)): c.get('name', '') for q in run['queries'] for i, c in enumerate(q.get('candidates') or [])}
    out = []
    for d in res['details']:
        for r in d['rows']:
            base = [r['ref_id'], names_r.get(r['ref_id'], ''), r['cand_id'], names_c.get(r['cand_id'], '')]
            if r['result'] != 'treffer':
                out.append(base + [r['result'], ''])
                continue
            for f, _ in _FIELDS:
                if r.get(f) in ('falsch', 'fehlt', 'ueberfluessig'):
                    out.append(base + [f'{f}_{r[f]}', ''])
            out += [base + ['person_falsch', p] for p in r.get('persons_false', [])]
            out += [base + ['person_fehlt', p] for p in r.get('persons_missed', [])]
            out += [base + ['ohne_beleg', v] for v in r.get('unbelegt', [])]
    return out


# ---------------------------------------------------------------- Lauf aus einer SignalDesk-Datenbank

def _lead_extras(conn, lead_id, website, register):
    """AP04: Personen (Kandidaten und Vertretungsberechtigte aus dem Impressum) und Belege je Wert eines Leads."""
    tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    persons = {}
    if 'contact_candidates' in tables:
        from ..candidates import evidence_problems
        import json
        for name, rk, title, ev in conn.execute(
                "SELECT full_name, role_key, job_title, evidence_json FROM contact_candidates WHERE lead_id=? AND "
                "status IN ('kandidat','bestaetigt','widerspruechlich') ORDER BY id", (lead_id,)):
            try:
                refs = (json.loads(ev or '{}') or {}).get('refs')
            except ValueError:
                refs = None
            persons.setdefault(norm_person(name), {'name': name, 'role': rk or role_key(title),
                                                   'evidence': not evidence_problems({'evidence_refs': refs})})
    facts = []
    if 'company_facts' in tables:
        facts = conn.execute("SELECT field, value, source_url, excerpt FROM company_facts WHERE lead_id=? AND "
                             "status IN ('ungeprueft','bestaetigt')", (lead_id,)).fetchall()
    for field, value, url, excerpt in facts:
        if field == 'representative':  # „Name (Rolle)“ aus dem Impressum
            m = re.match(r'^(.*?)\s*\(([^()]*)\)\s*$', value)
            name, title = (m.group(1), m.group(2)) if m else (value, '')
            persons.setdefault(norm_person(name), {'name': name, 'role': role_key(title), 'evidence': bool(url and excerpt)})
    reg_ok = any(f == 'register_number' and url and excerpt and identity.norm_register(v) == identity.norm_register(register)
                 for f, v, url, excerpt in facts) if register else False
    dom = identity.norm_domain(website or '')
    web_ok = False
    if dom:
        web_ok = any(f == 'imprint_url' and url and identity.norm_domain(v) == dom for f, v, url, _ in facts)
        if not web_ok and 'discovery_candidates' in tables:
            web_ok = any(identity.norm_domain(w) == dom and (st == 'quelle' or ev) for w, st, ev in conn.execute(
                "SELECT website, website_status, website_evidence FROM discovery_candidates WHERE lead_id=? AND "
                "website_status IN ('quelle','belegt','bestaetigt')", (lead_id,)))
    return [p for p in persons.values() if p['name'].strip()], {'website': web_ok, 'register_id': reg_ok}


def export_run(db_path, query_id, system='', since='', lead_ids=None, persons=False):
    """Firmen einer Datenbank als Lauf-Datei. Ohne ``persons`` nur Firmendaten – keine Personen, keine Kontaktwege.
    Mit ``persons`` (nur für ``measure``, Ergebnis bleibt im Speicher) zusätzlich Name und Rolle gefundener Personen und je
    Wert, ob ein Beleg vorliegt."""
    conn = sqlite3.connect(f'file:{db_path}?mode=ro', uri=True)
    try:
        cols = {r[1] for r in conn.execute('PRAGMA table_info(leads)')}
        want = [c for c in ('legal_name', 'legal_form', 'zip', 'city', 'register_number') if c in cols]
        sql = f"SELECT id, company, website, location{''.join(', ' + c for c in want)} FROM leads WHERE 1=1"
        args = []
        if since:
            sql += ' AND created_at >= ?'
            args.append(since)
        if lead_ids:
            sql += f" AND id IN ({','.join('?' * len(lead_ids))})"
            args += list(lead_ids)
        cands = []
        for row in conn.execute(sql + ' ORDER BY id', args):
            d = dict(zip(['id', 'company', 'website', 'location', *want], row))
            zip_code, city = (d.get('zip') or '').strip(), (d.get('city') or '').strip()
            if not (zip_code or city):
                m = re.match(r'^\s*(\d{5})?\s*(.*)$', d.get('location') or '')
                zip_code, city = (m.group(1) or ''), m.group(2).strip()
            reg = (d.get('register_number') or '').strip()
            cand = {'cand_id': f"lead-{d['id']}", 'lead_id': d['id'], 'name': d.get('legal_name') or d['company'],
                    'legal_form': d.get('legal_form') or '', 'zip': zip_code, 'city': city,
                    'website': d.get('website') or '', 'register_id': reg}
            if persons:
                cand['persons'], cand['evidence'] = _lead_extras(conn, d['id'], cand['website'], reg)
            cands.append(cand)
    finally:
        conn.close()
    return {'format': RUN_FORMAT, 'system': system, 'created_at': dt.datetime.now().isoformat(timespec='seconds'),
            'queries': [{'id': query_id, 'candidates': cands}]}


# ---------------------------------------------------------------- Referenzliste aus einer Tabelle (Vorlage referenzliste-vorlage.xlsx)

# Spaltenkopf (Anfang, klein geschrieben) → Feld. Die Vorlage nennt die Spalten auf Deutsch.
TABLE_COLUMNS = (('suche', 'query'), ('ref', 'ref_id'), ('firmenname', 'name'), ('name', 'name'), ('rechtsform', 'legal_form'),
                 ('straße', 'street'), ('strasse', 'street'), ('plz', 'zip'), ('ort', 'city'), ('website', 'website'),
                 ('registernummer', 'register_id'), ('lei', 'lei'), ('status', 'status'), ('beleg', 'evidence'),
                 ('prüfer', 'checked_by'), ('pruefer', 'checked_by'), ('prüfdatum', 'checked_on'), ('pruefdatum', 'checked_on'),
                 ('notiz', 'note'), ('bereich', 'sector'), ('größe', 'size'), ('groesse', 'size'), ('person', 'person'),
                 ('funktion', 'role'), ('rolle', 'role'))
NONE_WORDS = {'keine', 'kein', 'keine website', '-', 'null', 'none'}


def _column(header):
    h = str(header or '').strip().lower()
    for prefix, field in TABLE_COLUMNS:
        if h.startswith(prefix):
            return field
    return None


def _cell(value):
    if value is None:
        return ''
    if isinstance(value, (dt.date, dt.datetime)):
        return value.strftime('%Y-%m-%d')
    return str(value).strip()


def reference_from_table(rows, queries=None, name=''):
    """Referenzliste aus Tabellenzeilen (erste Zeile = Spaltenköpfe). ``queries``: {id: {description, complete, method}}.

    Leere Website/Registernummer = nicht geprüft (Feld fehlt), „keine“ = geprüft und gibt es nicht (null).
    Unbekannte Spalten werden abgelehnt, damit keine Personendaten in die Liste rutschen."""
    rows = [list(r) for r in rows]
    if not rows:
        raise ValueError('Tabelle ist leer.')
    fields = [_column(h) for h in rows[0]]
    unknown = [str(h) for h, f in zip(rows[0], fields) if f is None and str(h or '').strip()]
    if unknown:
        raise ValueError('Unbekannte Spalten (Personendaten gehören nicht in die Liste): ' + ', '.join(unknown))
    queries = dict(queries or {})
    by_query = {}
    for n, row in enumerate(rows[1:], start=2):
        values = {}
        for field, raw in zip(fields, row):
            if field:
                values.setdefault(field, []).append(_cell(raw))
        if not any(v for vs in values.values() for v in vs):
            continue  # Leerzeile
        one = {k: next((v for v in vs if v), '') for k, vs in values.items()}
        if 'zeile löschen' in one.get('name', '').lower():
            raise ValueError(f'Zeile {n}: Beispielzeile der Vorlage bitte löschen.')
        qid = one.pop('query', '') or 'q1'
        entry = {'ref_id': one.get('ref_id') or f'z{n}'}
        for key in ('name', 'legal_form', 'street', 'zip', 'city', 'lei', 'note', 'status', 'checked_on'):
            if one.get(key):
                entry[key] = one[key]
        for key in ('website', 'register_id'):
            if one.get(key):
                entry[key] = None if one[key].lower() in NONE_WORDS else one[key]
        if entry.get('zip', '').isdigit() and len(entry['zip']) == 4:  # Excel hat die führende Null der PLZ verschluckt
            entry['zip'] = '0' + entry['zip']
        if re.fullmatch(r'\d{5}(\.0+)?', entry.get('checked_on', '')):  # Excel-Datum als Tageszahl
            entry['checked_on'] = (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(entry['checked_on'])))).isoformat()
        for key, allowed in (('sector', SECTORS), ('size', SIZES)):
            if one.get(key):
                v = one[key].lower().replace('ß', 'ss')
                entry[key] = next((a for a in allowed if v.startswith(a[:5])), v)  # Unbekanntes meldet die Prüfung
        if any(values.get('person', [])):  # Person n / Funktion n paarweise; keine Person-Spalte gefüllt = nicht geprüft
            roles_ = values.get('role', [])
            entry['persons'] = [{'name': n, 'role': roles_[i] if i < len(roles_) else ''}
                                for i, n in enumerate(values['person']) if n]
        entry['evidence'] = [v for v in values.get('evidence', []) if v]
        entry['checked_by'] = [v for v in values.get('checked_by', []) if v]
        by_query.setdefault(qid, []).append(entry)
    out = []
    for qid in sorted(set(by_query) | set(queries)):
        meta = queries.get(qid, {})
        out.append({'id': qid, 'description': meta.get('description', ''), 'complete': bool(meta.get('complete', False)),
                    'method': meta.get('method', ''), 'companies': by_query.get(qid, [])})
    return {'format': REF_FORMAT, 'name': name or 'Referenzliste aus Tabelle', 'synthetic': False, 'queries': out}
