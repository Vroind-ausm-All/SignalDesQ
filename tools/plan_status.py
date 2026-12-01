"""Open-Intelligence-Plan (R0–R7): Planquelle prüfen und Dokumente daraus erzeugen.

    python tools/plan_status.py            # prüfen und Zusammenfassung ausgeben
    python tools/plan_status.py --write    # docs/MASTERPLAN_OPEN_INTELLIGENCE.md, docs/STATUS_UND_ROADMAP.md und den Plan-Abschnitt in docs/ROADMAP.md erzeugen
    python tools/plan_status.py --check    # Fehler, wenn die Planquelle ungültig oder ein erzeugtes Dokument veraltet ist

Quelle: docs/plan/open_intelligence.json (einzige Stelle, an der Status, Abhängigkeiten und Abnahmen gepflegt werden).
Nur Standardbibliothek; läuft unter Python 3.10 bis 3.14.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / 'docs' / 'plan' / 'open_intelligence.json'
MASTERPLAN = ROOT / 'docs' / 'MASTERPLAN_OPEN_INTELLIGENCE.md'
ROADMAP = ROOT / 'docs' / 'ROADMAP.md'
STATUS_DOC = ROOT / 'docs' / 'STATUS_UND_ROADMAP.md'
SERVER = ROOT / 'sales_tool' / 'server.py'
BEGIN, END = '<!-- plan:roadmap:begin (erzeugt von tools/plan_status.py) -->', '<!-- plan:roadmap:end -->'

PHASE_ORDER = {'R0': 0, 'R1': 1, 'R2': 2, 'R3': 2, 'R4': 3, 'R5': 4, 'R6': 5, 'R7': 6}  # R3 parallel zu R2; R6 schließt vor R7
STATUS = ('offen', 'teilweise', 'erledigt', 'blockiert')
PRIO = ('P0', 'P1', 'P2')
OWNERS = ('Engineering', 'Eigentümer', 'Betrieb', 'Extern', 'Recht', 'Steuerberatung')
PACKAGE_KEYS = {'id', 'titel', 'prio', 'status', 'verantwortlich', 'inhalt', 'basis', 'neu', 'abhaengig_von', 'abnahme'}
OPTIONAL_KEYS = {'nachweis', 'weich_abhaengig_von'}
PATH_PREFIXES = ('sales_tool/', 'tools/', 'tests/', 'docs/', '.claude/', '.github/', 'deploy/')
# 2.0.0-dev72: UX-Programm U1–U10 neben R1–R7 (Auftrag „Product Design & UX Architecture 2.0“)
UX_IDS = [f'U{i}' for i in range(1, 11)]
UX_KEYS = {'id', 'titel', 'status', 'inhalt', 'basis', 'bezug', 'abnahme'}
# 01.12.2026: Arbeitsplan – größere Arbeitspakete AP01… je etwa ein Arbeitsfenster von fünf Stunden, mit Bezug auf R-, U-, F- und D-Pakete
AP_KEYS = {'id', 'titel', 'status', 'fenster', 'bezug', 'abhaengig_von', 'skills', 'ziel', 'aufgaben', 'abnahme'}
D_IDS = [f'D{i}' for i in range(5)]


def load(path=SOURCE):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def phase_of(pid):
    return pid.split('.')[0]


def _path_of(entry):
    """„sales_tool/x.py (Erklärung)“ → „sales_tool/x.py“; None, wenn kein prüfbarer Pfad."""
    p = entry.split(' (')[0].strip()
    if not p.startswith(PATH_PREFIXES) or any(c in p for c in '*<>') or ' ' in p:
        return None
    return p


def _test_ref_problem(ref):
    """„tests/datei.py::Klasse::test_name“ → '' wenn vorhanden, sonst der Grund."""
    parts = ref.split('::')
    if len(parts) != 3 or not parts[0].startswith('tests/') or not parts[2].startswith('test_'):
        return 'Format tests/datei.py::Klasse::test_name'
    path = ROOT / parts[0]
    if not path.exists():
        return 'Datei fehlt'
    text = path.read_text(encoding='utf-8')
    if not re.search(rf'^class {re.escape(parts[1])}\b', text, re.M):
        return 'Klasse fehlt'
    if not re.search(rf'^    def {re.escape(parts[2])}\(', text, re.M):
        return 'Test fehlt'
    return ''


def validate(plan):
    """Gibt eine Liste von Fehlern zurück (leer = gültig)."""
    err = []
    phases = plan.get('phasen', [])
    ids = [p['id'] for p in phases]
    if ids != list(PHASE_ORDER):
        err.append(f'Phasen müssen genau {", ".join(PHASE_ORDER)} in dieser Reihenfolge sein, gefunden: {ids}')
    for ph in phases:
        for dep in ph.get('abhaengig_von', []):
            if dep not in PHASE_ORDER or PHASE_ORDER[dep] >= PHASE_ORDER.get(ph['id'], 99):
                err.append(f"{ph['id']}: Phasenabhängigkeit {dep} liegt nicht vor dieser Phase")
        if not ph.get('abnahme'):
            err.append(f"{ph['id']}: keine Abnahme")
    decisions = {d['id'] for d in plan.get('entscheidungen', [])}
    pkgs = plan.get('pakete', [])
    pid_list = [p.get('id') for p in pkgs]
    dup = {x for x in pid_list if pid_list.count(x) > 1}
    if dup:
        err.append(f'doppelte Paket-IDs: {sorted(dup)}')
    known = set(pid_list)
    for p in pkgs:
        pid = p.get('id', '?')
        missing = PACKAGE_KEYS - set(p)
        extra = set(p) - PACKAGE_KEYS - OPTIONAL_KEYS
        if missing:
            err.append(f'{pid}: fehlende Felder {sorted(missing)}')
            continue
        if extra:
            err.append(f'{pid}: unbekannte Felder {sorted(extra)}')
        if not re.fullmatch(r'R[0-7]\.\d+', pid):
            err.append(f'{pid}: ID muss „R<Phase>.<Nummer>“ sein')
            continue
        if p['status'] not in STATUS:
            err.append(f"{pid}: Status {p['status']!r} unbekannt")
        if p['prio'] not in PRIO:
            err.append(f"{pid}: Priorität {p['prio']!r} unbekannt")
        if p['verantwortlich'] not in OWNERS:
            err.append(f"{pid}: Verantwortlich {p['verantwortlich']!r} unbekannt")
        if not p['abnahme']:
            err.append(f'{pid}: keine Abnahme')
        if p['status'] in ('erledigt', 'teilweise') and not p.get('nachweis'):
            err.append(f"{pid}: Status {p['status']} ohne Nachweis")
        if p['status'] == 'erledigt' and not re.search(r'\d+\.\d+\.\d+-dev\d+|v1\.\d+', p.get('nachweis', '')):
            err.append(f'{pid}: erledigt ohne Version im Nachweis')
        for key in ('abhaengig_von', 'weich_abhaengig_von'):
            for dep in p.get(key, []):
                if dep in decisions:
                    continue
                if dep not in known:
                    err.append(f'{pid}: Abhängigkeit {dep} unbekannt')
                elif PHASE_ORDER[phase_of(dep)] > PHASE_ORDER[phase_of(pid)]:
                    err.append(f'{pid}: hängt von {dep} aus einer späteren Phase ab')
                elif dep == pid:
                    err.append(f'{pid}: hängt von sich selbst ab')
        for entry in p['basis'] + p['neu']:
            if not isinstance(entry, str) or not entry.strip():
                err.append(f'{pid}: leerer Eintrag in basis/neu')
        for entry in p['basis']:
            path = _path_of(entry)
            if path and not (ROOT / path).exists():
                err.append(f'{pid}: Grundlage {path} existiert nicht')
    # Zyklen in den harten Abhängigkeiten
    graph = {p['id']: [d for d in p.get('abhaengig_von', []) if d in known] for p in pkgs if 'id' in p}
    state = {}

    def visit(n, trail):
        if state.get(n) == 1:
            err.append('Zyklus: ' + ' → '.join(trail + [n]))
            return
        if state.get(n) == 2:
            return
        state[n] = 1
        for d in graph.get(n, []):
            visit(d, trail + [n])
        state[n] = 2
    for n in graph:
        visit(n, [])
    for ph in PHASE_ORDER:
        if not any(phase_of(p['id']) == ph for p in pkgs if 'id' in p):
            err.append(f'{ph}: keine Arbeitspakete')
    for f in plan.get('sicherheitsbefunde', []):
        if not f.get('pakete') or any(x not in known for x in f['pakete']):
            err.append(f"{f['id']}: kein oder unbekanntes Paket")
        if f.get('verantwortlich') not in OWNERS:
            err.append(f"{f['id']}: Verantwortlich fehlt oder unbekannt")
        if not f.get('gate_tests'):
            err.append(f"{f['id']}: kein Gate-Test")
        if not f.get('offen'):
            err.append(f"{f['id']}: offener Nachweis nicht beschrieben (sonst „–“)")
        for ref in f.get('gate_tests', []):
            problem = _test_ref_problem(ref)
            if problem:
                err.append(f"{f['id']}: Gate-Test {ref}: {problem}")
    if [f['id'] for f in plan.get('sicherheitsbefunde', [])] != [f'F{i:02d}' for i in range(1, 13)]:
        err.append('Sicherheitsbefunde müssen genau F01–F12 abdecken')
    for k in plan.get('kennzahlen', []):
        if k.get('gate') not in PHASE_ORDER:
            err.append(f"Kennzahl {k.get('name')}: Gate-Phase fehlt")
    for t in plan.get('technologien', []):
        if t.get('paket') not in known:
            err.append(f"Technologie {t.get('repo')}: Paket {t.get('paket')} unbekannt")
    for s in plan.get('skills', []):
        if s.get('paket') not in known:
            err.append(f"Skill {s.get('name')}: Paket {s.get('paket')} unbekannt")
        if s.get('status') == 'vorhanden' and not (ROOT / '.claude' / 'skills' / s['name'] / 'SKILL.md').exists():
            err.append(f"Skill {s['name']}: als vorhanden geführt, aber keine SKILL.md")
        if s.get('status') == 'offen' and (ROOT / '.claude' / 'skills' / s['name'] / 'SKILL.md').exists():
            err.append(f"Skill {s['name']}: SKILL.md existiert, Status noch „offen“")
    for d in plan.get('entscheidungen', []):
        if d.get('benoetigt_fuer') not in known:
            err.append(f"Entscheidung {d.get('id')}: Paket {d.get('benoetigt_fuer')} unbekannt")
        if d.get('verantwortlich') not in OWNERS:
            err.append(f"Entscheidung {d.get('id')}: Verantwortlich unbekannt")
    for r in plan.get('reifeprofil', []):
        if any(x not in PHASE_ORDER for x in r.get('phasen', [])):
            err.append(f"Reifeprofil {r.get('dimension')}: unbekannte Phase")
    for r in plan.get('roadmap_bezug', []):
        if any(x not in known and x not in PHASE_ORDER for x in r.get('jetzt', [])):
            err.append(f"Roadmap-Bezug {r.get('bisher')}: unbekanntes Ziel")
    err += validate_ux(plan.get('ux_programm', {}), known)
    err += validate_arbeitsplan(plan)
    return err


def validate_arbeitsplan(plan):
    """Arbeitspakete: Felder, Status wie oben, Bezüge und Abhängigkeiten bekannt, keine Zyklen, jedes offene R-/U-Paket des
    Engineerings oder Betriebs ist einem Arbeitspaket zugeordnet."""
    ap = plan.get('arbeitsplan')
    if not ap:
        return ['Arbeitsplan fehlt']
    err = []
    pkgs = ap.get('pakete', [])
    ids = [p.get('id') for p in pkgs]
    if ids != [f'AP{i:02d}' for i in range(1, len(pkgs) + 1)]:
        err.append('Arbeitspakete müssen AP01, AP02, … lückenlos in dieser Reihenfolge sein')
    if [d.get('id') for d in ap.get('datenbasis', {}).get('phasen', [])] != D_IDS:
        err.append(f'Datenbasis muss genau {D_IDS[0]}–{D_IDS[-1]} enthalten')
    r_ids = {p['id'] for p in plan['pakete']}
    u_ids = {p['id'] for p in plan.get('ux_programm', {}).get('pakete', [])}
    f_ids = {f['id'] for f in plan.get('sicherheitsbefunde', [])}
    e_ids = {d['id'] for d in plan.get('entscheidungen', [])}
    skills = {s['name'] for s in plan.get('skills', [])}
    known_ref = r_ids | u_ids | f_ids | set(D_IDS)
    for p in pkgs:
        pid = p.get('id', '?')
        missing, extra = AP_KEYS - set(p), set(p) - AP_KEYS - {'nachweis'}
        if missing or extra:
            err.append(f'{pid}: fehlende Felder {sorted(missing)} / unbekannte Felder {sorted(extra)}')
            continue
        if p['status'] not in STATUS:
            err.append(f"{pid}: Status {p['status']!r} unbekannt")
        if not isinstance(p['fenster'], int) or not 1 <= p['fenster'] <= 3:
            err.append(f'{pid}: fenster muss 1–3 sein (größere Pakete teilen)')
        if not p['abnahme'] or not p['aufgaben']:
            err.append(f'{pid}: keine Abnahme oder keine Aufgaben')
        if p['status'] in ('erledigt', 'teilweise') and not p.get('nachweis'):
            err.append(f"{pid}: Status {p['status']} ohne Nachweis")
        if p['status'] == 'erledigt' and not re.search(r'\d+\.\d+\.\d+-dev\d+', p.get('nachweis', '')):
            err.append(f'{pid}: erledigt ohne Version im Nachweis')
        for ref in p['bezug']:
            if ref not in known_ref:
                err.append(f'{pid}: Bezug {ref} unbekannt')
        for dep in p['abhaengig_von']:
            if dep not in e_ids and dep not in ids:
                err.append(f'{pid}: Abhängigkeit {dep} unbekannt')
            elif dep in ids and ids.index(dep) >= ids.index(pid):
                err.append(f'{pid}: hängt von {dep} ab, das später kommt')
        for s in p['skills']:
            if s not in skills:
                err.append(f'{pid}: Skill {s} unbekannt')
    covered = {r for p in pkgs for r in p.get('bezug', [])}
    for p in plan['pakete'] + plan.get('ux_programm', {}).get('pakete', []):
        if p['status'] != 'erledigt' and p.get('verantwortlich', 'Engineering') in ('Engineering', 'Betrieb') and p['id'] not in covered:
            err.append(f"{p['id']}: offen, aber keinem Arbeitspaket zugeordnet")
    return err


def validate_ux(ux, known):
    """UX-Programm: genau U1–U10, gleiche Statusregeln wie die R-Pakete, Bezüge nur auf bekannte R-Pakete."""
    err = []
    pkgs = ux.get('pakete', [])
    if [p.get('id') for p in pkgs] != UX_IDS:
        err.append(f'UX-Programm muss genau {UX_IDS[0]}–{UX_IDS[-1]} in dieser Reihenfolge enthalten')
    for p in pkgs:
        pid = p.get('id', '?')
        missing, extra = UX_KEYS - set(p), set(p) - UX_KEYS - {'nachweis'}
        if missing or extra:
            err.append(f'{pid}: fehlende Felder {sorted(missing)} / unbekannte Felder {sorted(extra)}')
            continue
        if p['status'] not in STATUS:
            err.append(f"{pid}: Status {p['status']!r} unbekannt")
        if not p['abnahme']:
            err.append(f'{pid}: keine Abnahme')
        if p['status'] in ('erledigt', 'teilweise') and not p.get('nachweis'):
            err.append(f"{pid}: Status {p['status']} ohne Nachweis")
        if p['status'] == 'erledigt' and not re.search(r'\d+\.\d+\.\d+-dev\d+', p.get('nachweis', '')):
            err.append(f'{pid}: erledigt ohne Version im Nachweis')
        for ref in p['bezug']:
            if ref not in known:
                err.append(f'{pid}: Bezug {ref} unbekannt')
        for entry in p['basis']:
            path = _path_of(entry)
            if path and not (ROOT / path).exists():
                err.append(f'{pid}: Grundlage {path} existiert nicht')
    return err


# ---------------------------------------------------------------- Ausgabe

def _cell(text):
    return str(text).replace('|', '\\|').replace('\n', ' ')


def _join(items, empty='–'):
    return '<br>'.join(_cell(x) for x in items) if items else empty


def _ref(entry):
    """Datei in Code-Schrift, Erklärung in Klammern dahinter normal; reiner Text bleibt Text."""
    head, _, tail = entry.partition(' (')
    if head.startswith(('sales_tool/', 'tools/', 'tests/', 'docs/', '.claude/', '.github/', 'deploy/', 'CLAUDE.md', 'requirements')) or head.endswith(('.py', '.md', '.js')):
        return f'`{head}`' + (f' ({tail}' if tail else '')
    return _cell(entry)


def counts(pkgs):
    return {s: sum(1 for p in pkgs if p['status'] == s) for s in STATUS}


def _count_text(c):
    return ' · '.join(f'{n} {s}' for s, n in c.items() if n) or '–'


def _ready(all_pkgs, mine, n=3):
    """Startbereit: offen oder teilweise, alle harten Abhängigkeiten erledigt (Entscheidungen zählen als offen). P0 zuerst."""
    order = {'P0': 0, 'P1': 1, 'P2': 2}
    done = {p['id'] for p in all_pkgs if p['status'] == 'erledigt'}
    ready = [p for p in mine if p['status'] in ('offen', 'teilweise') and all(d in done for d in p['abhaengig_von'])]
    ready.sort(key=lambda p: (order[p['prio']], p['status'] != 'teilweise', int(p['id'].split('.')[1])))
    return ready[:n]


def mermaid(plan):
    lines = ['```mermaid', 'flowchart LR']
    for ph in plan['phasen']:
        lines.append(f'  {ph["id"]}["{ph["id"]} · {ph["name"]}<br>{ph["aufwand"]}"]')
    for ph in plan['phasen']:
        for dep in ph['abhaengig_von']:
            style = '-->' if ph['kritischer_pfad'] and dep != 'R6' and next(x for x in plan['phasen'] if x['id'] == dep)['kritischer_pfad'] else '-.->'
            lines.append(f'  {dep} {style} {ph["id"]}')
    lines.append('```')
    return '\n'.join(lines)


def render_masterplan(plan):
    pkgs = plan['pakete']
    by_phase = {ph['id']: [p for p in pkgs if phase_of(p['id']) == ph['id']] for ph in plan['phasen']}
    total = counts(pkgs)
    L = [f"# Masterplan: {plan['titel']}", '',
         '> **Erzeugt aus [`plan/open_intelligence.json`](plan/open_intelligence.json) mit `python tools/plan_status.py --write` – nicht von Hand ändern.**',
         f"> Quelle: [Architektur- und Masterplan vom 25.11.2026]({plan['quelle'].replace('docs/', '')}) · Referenzstand {plan['referenzstand']} · "
         f"eingearbeitet in {plan['eingearbeitet_in']}. Status je Paket: {', '.join(f'**{k}** = {v}' for k, v in plan['status_werte'].items())}.",
         '',
         f"**Empfohlener Kurs.** {plan['kurs']}", '',
         f"**Produktversprechen.** {plan['produktversprechen']}", '',
         f"**Wirtschaftlicher Kernindikator.** {plan['kernindikator']} **Priorisierung:** {plan['priorisierung']}", '',
         f"**Stand aller {len(pkgs)} Arbeitspakete:** {_count_text(total)}.", '',
         '## Inhalt', '',
         '1. [Unverhandelbare Regeln](#unverhandelbare-regeln)', '2. [Phasen und kritischer Pfad](#phasen-und-kritischer-pfad)',
         '3. [Arbeitspakete je Phase](#arbeitspakete-je-phase)', '4. [Sicherheitsbefunde F01–F12](#sicherheitsbefunde-f01f12)',
         '5. [Kennzahlen und Gates](#kennzahlen-und-gates)', '6. [Reifeprofil](#reifeprofil)', '7. [Technologieregister](#technologieregister)',
         '8. [Skills](#skills)', '9. [Entscheidungen außerhalb des Engineerings](#entscheidungen-außerhalb-des-engineerings)',
         '10. [Bezug zur bisherigen Roadmap](#bezug-zur-bisherigen-roadmap)', '11. [UX-Programm U1–U10](#ux-programm-u1u10)',
         '12. [So wird der Plan gepflegt](#so-wird-der-plan-gepflegt)', '',
         '## Unverhandelbare Regeln', '']
    L += [f'{i}. {r}' for i, r in enumerate(plan['regeln'], 1)]
    L += ['', '## Phasen und kritischer Pfad', '',
          'Durchgezogene Pfeile: kritischer Pfad R0 → R1 → R2 → R4 → R5 → R7. Gestrichelt: parallel (R3 nach R1; R6 beginnt nach R0 und muss vor R7 abgeschlossen sein).', '',
          mermaid(plan), '',
          '| Phase | Name | Aufwand* | Beginnt nach | Ziel | Abnahme (Gate) | Pakete |', '|---|---|---|---|---|---|---|']
    for ph in plan['phasen']:
        L.append(f"| **{ph['id']}** | {_cell(ph['name'])} | {_cell(ph['aufwand'])} | {', '.join(ph['abhaengig_von']) or '–'} | {_cell(ph['ziel'])}"
                 f"{' ' + _cell(ph['hinweis']) if ph.get('hinweis') else ''} | {_join(ph['abnahme'])} | {_count_text(counts(by_phase[ph['id']]))} |")
    L += ['', '\\* Grobe Schätzung des Plans für einen Entwickler mit Claude-Unterstützung, ohne Garantie; R0–R6 seriell etwa 13–21 Wochen. '
          'Abhängigkeiten und Freigaben gehen vor Kalenderdaten.', '', '## Arbeitspakete je Phase', '']
    for ph in plan['phasen']:
        L += [f"### {ph['id']} – {ph['name']}", '', f"*{_cell(ph['ziel'])}*", '',
              '| ID | Paket | Prio | Status | Verantwortlich | Abhängig von | Abnahme |', '|---|---|---|---|---|---|---|']
        for p in by_phase[ph['id']]:
            deps = p['abhaengig_von'] + [f'({d}, weich)' for d in p.get('weich_abhaengig_von', [])]
            L.append(f"| **{p['id']}** | {_cell(p['titel'])} | {p['prio']} | {p['status']} | {p['verantwortlich']} | {', '.join(deps) or '–'} | {_join(p['abnahme'])} |")
        L.append('')
        for p in by_phase[ph['id']]:
            L.append(f"- **{p['id']} {_cell(p['titel'])}.** {_cell(p['inhalt'])}")
            if p['basis']:
                L.append(f"  Baut auf: {', '.join(_ref(b) for b in p['basis'])}.")
            if p['neu']:
                L.append(f"  Neu: {', '.join(_ref(n) for n in p['neu'])}.")
            if p.get('nachweis'):
                L.append(f"  Stand: {_cell(p['nachweis'])}.")
        L.append('')
    L += ['## Sicherheitsbefunde F01–F12', '',
          'Prüfbericht vom 24.11.2026 (geprüft auf dev64). Stand laut dev65-Dokumentation, nicht unabhängig nachgeprüft – das ist Paket R6.10.', '',
          'Gate-Tests laufen in jeder CI; die Planprüfung stellt sicher, dass jeder genannte Test existiert. Weg der Nachprüfung: '
          '[SICHERHEITS_NACHPRUEFUNG.md](SICHERHEITS_NACHPRUEFUNG.md).', '',
          '| Befund | Thema | Stand dev65 | Verantwortlich | Gate-Tests | Offener Nachweis | Pakete |', '|---|---|---|---|---|---|---|']
    L += [f"| {f['id']} | {_cell(f['thema'])} | {_cell(f['stand_dev65'])} | {f['verantwortlich']} | "
          f"{_join(['`' + t.split('::', 1)[0].replace('tests/', '') + '` ' + t.split('::')[-1] for t in f['gate_tests']])} | {_cell(f['offen'])} | {', '.join(f['pakete'])} |"
          for f in plan['sicherheitsbefunde']]
    L += ['', '**Release-Regel:** Keine öffentliche Registrierung oder Produktivfreigabe bei offenen hohen/kritischen Befunden, fehlender '
          'Gegenprüfung oder ungetesteter Wiederherstellung. SHA-256 allein authentifiziert keine Updates.', '',
          '## Kennzahlen und Gates', '', 'Vorgeschlagene Abnahmegrenzen, keine Ergebnisse; vom Eigentümer zu bestätigen (Entscheidung E4).', '',
          '| Kennzahl | Ziel für Pilot/Beta | Messmethode | Gate in Phase |', '|---|---|---|---|']
    L += [f"| {_cell(k['name'])} | {_cell(k['ziel'])} | {_cell(k['methode'])} | {k['gate']} |" for k in plan['kennzahlen']]
    L += ['', '## Reifeprofil', '', 'Arbeitsbewertung des Plans (0 = fehlt … 100 = produktiv unabhängig nachgewiesen), keine Gesamtnote.', '',
          '| Dimension | Ist (Schätzung) | Ziel Beta | Phasen |', '|---|---|---|---|']
    L += [f"| {_cell(r['dimension'])} | {r['ist'] if r['ist'] is not None else _cell(r.get('hinweis', '–'))} | "
          f"{r['ziel_beta'] if r['ziel_beta'] is not None else '–'} | {', '.join(r['phasen'])} |" for r in plan['reifeprofil']]
    L += ['', '## Technologieregister', '',
          'Kandidaten, keine Installationsliste. Jede neue Abhängigkeit braucht Lizenz-, Sicherheits-, Performance- und Plattformprüfung '
          '(Softwarelizenz, Modellgewicht-Lizenz und Datenrechte getrennt) und einen Eintrag in `docs/BESTANDTEILE.md`.', '',
          '| Repository (GitHub) | Verwendung | Prio | Paket |', '|---|---|---|---|']
    L += [f"| {_cell(t['repo'])} | {_cell(t['zweck'])} | {t['prio']} | {t['paket']} |" for t in plan['technologien']]
    L += ['', 'Bereits geprüft und verworfen bzw. optional: Scrapling und Trafilatura (optional, im Benchmark langsamer), Extruct (Installationsproblem '
          'unter Python 3.13), DuckDB (schnellerer Import, deutlich mehr Speicher). Änderung nur mit neuer Messung.', '',
          '## Skills', '', 'Skills steuern die Arbeit von Claude Code; sie sind keine Laufzeitfunktion und keine Sicherheitsgrenze.', '',
          '| Skill (`.claude/skills/`) | Status | Auslöser / Prüfung | Paket |', '|---|---|---|---|']
    L += [f"| {s['name']} | {s['status']} | {_cell(s['ausloeser'])} | {s['paket']} |" for s in plan['skills']]
    L += ['', '## Entscheidungen außerhalb des Engineerings', '', '| ID | Verantwortlich | Entscheidung / Nachweis | Benötigt für |', '|---|---|---|---|']
    L += [f"| {d['id']} | {d['verantwortlich']} | {_cell(d['thema'])} | {d['benoetigt_fuer']} |" for d in plan['entscheidungen']]
    L += ['', '## Bezug zur bisherigen Roadmap', '', '| Bisher | Jetzt |', '|---|---|']
    L += [f"| {_cell(r['bisher'])} | {', '.join(r['jetzt'])} |" for r in plan['roadmap_bezug']]
    L += render_ux(plan['ux_programm'])
    L += ['', '## So wird der Plan gepflegt', '',
          '1. Status, Nachweis oder Abhängigkeit nur in `docs/plan/open_intelligence.json` ändern.',
          '2. `python tools/plan_status.py --write` erzeugt diese Datei und den Plan-Abschnitt in `docs/ROADMAP.md` neu.',
          '3. `tests/test_plan_structure.py` prüft Felder, Abhängigkeiten (keine späteren Phasen, keine Zyklen), Pfade der Grundlagen, '
          'F01–F12-Abdeckung, Skills, Versionsangaben und ob die erzeugten Dokumente aktuell sind.',
          '4. „erledigt“ verlangt einen Nachweis mit Version und Test; „teilweise“ einen Nachweis, was schon da ist.', '']
    return '\n'.join(L)


def render_ux(ux):
    pkgs = ux['pakete']
    L = ['', '## UX-Programm U1–U10', '', f"Quelle: {_cell(ux['quelle'])}. {_cell(ux['hinweis'])}", '',
         f"Stand aller {len(pkgs)} UX-Pakete: {_count_text(counts(pkgs))}.", '',
         '| ID | Paket | Status | Bezug zu R | Abnahme |', '|---|---|---|---|---|']
    L += [f"| **{p['id']}** | {_cell(p['titel'])} | {p['status']} | {', '.join(p['bezug']) or '–'} | {_join(p['abnahme'])} |" for p in pkgs]
    L.append('')
    for p in pkgs:
        L.append(f"- **{p['id']} {_cell(p['titel'])}.** {_cell(p['inhalt'])}")
        if p['basis']:
            L.append(f"  Baut auf: {', '.join(_ref(b) for b in p['basis'])}.")
        if p.get('nachweis'):
            L.append(f"  Stand: {_cell(p['nachweis'])}.")
    return L


def render_roadmap_section(plan):
    pkgs = plan['pakete']
    L = [BEGIN, '', '## Open-Intelligence-Plan R0–R7 (ab 2.0.0-dev66)', '',
         f"Phasenplan aus dem Architektur- und Masterplan vom 25.11.2026. Vollständige Pakete, Abnahmen und Zuordnungen: "
         f"[MASTERPLAN_OPEN_INTELLIGENCE.md](MASTERPLAN_OPEN_INTELLIGENCE.md); Status wird in "
         f"[`plan/open_intelligence.json`](plan/open_intelligence.json) gepflegt. Stand aller {len(pkgs)} Pakete: {_count_text(counts(pkgs))}.", '',
         '| Phase | Name | Beginnt nach | Pakete | Startbereit (Abhängigkeiten erledigt, P0 zuerst) | Gate |', '|---|---|---|---|---|---|']
    for ph in plan['phasen']:
        mine = [p for p in pkgs if phase_of(p['id']) == ph['id']]
        nxt = ', '.join(f"{p['id']} {p['titel']}" for p in _ready(pkgs, mine)) or '– (wartet auf Vorphasen)'
        L.append(f"| **{ph['id']}** | {_cell(ph['name'])} | {', '.join(ph['abhaengig_von']) or '–'} | {_count_text(counts(mine))} | {_cell(nxt)} | {_cell(ph['abnahme'][0])} |")
    blocked = [p for p in pkgs if p['status'] == 'blockiert']
    L += ['', 'Kritischer Pfad: R0 → R1 → R2 → R4 → R5 → Freigabe. R3 läuft nach R1 parallel, R6-Betriebsmaßnahmen beginnen früh. '
          'Kein öffentlicher Start vor bestandener R6-Nachprüfung.', '',
          '**Wartet auf Entscheidungen oder Nachweise außerhalb des Engineerings:** '
          + '; '.join(f"{p['id']} ({p['verantwortlich']})" for p in blocked) + '.', '',
          f"**UX-Programm U1–U10 (ab 2.0.0-dev72):** {_count_text(counts(plan['ux_programm']['pakete']))} – Pakete und Abnahmen im "
          '[Masterplan](MASTERPLAN_OPEN_INTELLIGENCE.md#ux-programm-u1u10), Bestandsaufnahme in [UX_BESTANDSAUFNAHME.md](UX_BESTANDSAUFNAHME.md).', '',
          f"**Arbeitspakete für die nächsten Sitzungen:** {_count_text(counts(plan['arbeitsplan']['pakete']))} – Status quo, offene Aufgaben "
          'und Arbeitspakete je etwa fünf Stunden in [STATUS_UND_ROADMAP.md](STATUS_UND_ROADMAP.md).', '', END]
    return '\n'.join(L)


def _decided(plan):
    return {d['id'] for d in plan['entscheidungen'] if d.get('entschieden') or 'entschieden' in d.get('thema', '')}


def ap_ready(plan):
    """Startbereite Arbeitspakete: nicht erledigt, alle Arbeitspakete davor erledigt, Entscheidungen getroffen. Reihenfolge wie im Plan."""
    pkgs = plan['arbeitsplan']['pakete']
    done = {p['id'] for p in pkgs if p['status'] == 'erledigt'} | _decided(plan)
    return [p for p in pkgs if p['status'] != 'erledigt' and all(d in done for d in p['abhaengig_von'])]


def _code_state():
    """Version und Schema aus dem Code – nicht aus der Planquelle, damit es nur eine Versionswahrheit gibt."""
    version = re.search(r"__version__ = ['\"]([^'\"]+)['\"]", (ROOT / 'sales_tool' / '__init__.py').read_text(encoding='utf-8'))
    schema = re.search(r'^SCHEMA_VERSION = (\d+)', SERVER.read_text(encoding='utf-8'), re.M)
    return (version.group(1) if version else '?'), (schema.group(1) if schema else '?')


def _open_note(p):
    """Was an einem Paket noch offen ist: Text nach „Offen:“ im Nachweis, sonst die erste Abnahme."""
    m = re.search(r'Offen:\s*(.+?)(?:\. 2\.0\.0-dev|$)', p.get('nachweis', ''), re.S)
    return m.group(1).strip().rstrip('.') if m else p['abnahme'][0]


def render_status(plan):
    ap = plan['arbeitsplan']
    aps = ap['pakete']
    version, schema = _code_state()
    by_ref = {}
    for p in aps:
        for r in p['bezug']:
            by_ref.setdefault(r, []).append(p['id'])
    ready = ap_ready(plan)
    L = ['# Status, offene Aufgaben und Arbeitspakete', '',
         '> **Erzeugt aus [`plan/open_intelligence.json`](plan/open_intelligence.json) mit `python tools/plan_status.py --write` – nicht von Hand ändern.** '
         'Diese Datei ist der Einstieg für jede Arbeitssitzung. Status wird nur in der Planquelle gepflegt (CLAUDE.md Regel 11); '
         'Pakete, Abnahmen und Nachweise im Detail stehen im [Masterplan](MASTERPLAN_OPEN_INTELLIGENCE.md).', '',
         f"Code-Stand: **{version}**, Schema **{schema}** (aus `sales_tool/__init__.py` und `sales_tool/server.py`). "
         f"Arbeitsplan Stand {ap['stand']}.", '',
         '## Inhalt', '',
         '1. [So arbeitet eine Sitzung](#so-arbeitet-eine-sitzung)', '2. [Status quo](#status-quo)',
         '3. [Offene Aufgaben](#offene-aufgaben)', '4. [Restliche Roadmap](#restliche-roadmap)',
         '5. [Arbeitspakete](#arbeitspakete)', '6. [Was nur der Eigentümer liefern kann](#was-nur-der-eigentümer-liefern-kann)', '',
         '## So arbeitet eine Sitzung', '',
         f"{_cell(ap['fenster'])}", '',
         '1. Diese Datei lesen und das erste **startbereite** Arbeitspaket nehmen (Tabelle unten). Startbereit heißt: alle Arbeitspakete, '
         'von denen es abhängt, sind erledigt und nötige Entscheidungen getroffen.',
         '2. Die genannten Skills laden, auf dem eigenen Branch arbeiten, die Abnahme erfüllen; vor dem Commit `qa-release-gate`.',
         '3. In `docs/plan/open_intelligence.json` den Status des Arbeitspakets und der berührten R-/U-Pakete mit Nachweis (Version, Test) setzen, '
         'dann `python tools/plan_status.py --write`.',
         '4. Reicht ein Fenster nicht: Status „teilweise“ und im Nachweis festhalten, was fertig ist und was die nächste Sitzung tut. '
         'Nichts gilt als fertig, was nicht in der Sitzung gelaufen ist.', '',
         '**Jetzt startbereit:** ' + ('; '.join(f"{p['id']} {_cell(p['titel'])}" for p in ready) or '– (alles wartet auf Eingaben)') + '.', '',
         '## Status quo', '']
    L += [f'- {_cell(x)}' for x in ap['lage']]
    L += ['', '| Phase | Name | Pakete | Gate |', '|---|---|---|---|']
    for ph in plan['phasen']:
        mine = [p for p in plan['pakete'] if phase_of(p['id']) == ph['id']]
        L.append(f"| **{ph['id']}** | {_cell(ph['name'])} | {_count_text(counts(mine))} | {_cell(ph['abnahme'][0])} |")
    L += ['', f"Alle {len(plan['pakete'])} R-Pakete: {_count_text(counts(plan['pakete']))}. "
          f"UX-Programm: {_count_text(counts(plan['ux_programm']['pakete']))}. "
          f"Arbeitspakete: {_count_text(counts(aps))}.", '',
          '**Sicherheitsbefunde F01–F12** (Prüfbericht vom 24.11.2026, [`SICHERHEITSPRUEFUNG_2026-11-24.md`](SICHERHEITSPRUEFUNG_2026-11-24.md)):', '',
          '| Befund | Offen | Pakete | Arbeitspaket |', '|---|---|---|---|']
    for f in plan['sicherheitsbefunde']:
        L.append(f"| **{f['id']}** | {_cell(f['offen'])} | {', '.join(f['pakete'])} | {', '.join(by_ref.get(f['id'], [])) or '–'} |")
    L += ['', '## Offene Aufgaben', '',
          'Alle R- und U-Pakete, die nicht erledigt sind, mit dem, was fehlt, und dem Arbeitspaket, das sie abarbeitet.', '',
          '| ID | Paket | Status | Verantwortlich | Was fehlt | Arbeitspaket |', '|---|---|---|---|---|---|']
    for p in plan['pakete'] + plan['ux_programm']['pakete']:
        if p['status'] == 'erledigt':
            continue
        L.append(f"| **{p['id']}** | {_cell(p['titel'])} | {p['status']} | {p.get('verantwortlich', 'Engineering')} | "
                 f"{_cell(_open_note(p))} | {', '.join(by_ref.get(p['id'], [])) or '–'} |")
    db = ap['datenbasis']
    L += ['', '## Restliche Roadmap', '',
          'Kritischer Pfad R4 → R5 → R7; R6 parallel und vor R7 abgeschlossen. Kein öffentlicher Start vor bestandener unabhängiger Nachprüfung (R6.10).', '',
          '| Phase | Name | Noch offen | Startbereit |', '|---|---|---|---|']
    for ph in plan['phasen']:
        mine = [p for p in plan['pakete'] if phase_of(p['id']) == ph['id']]
        rest = [p for p in mine if p['status'] != 'erledigt']
        if not rest:
            continue
        nxt = ', '.join(p['id'] for p in _ready(plan['pakete'], mine)) or '–'
        L.append(f"| **{ph['id']}** | {_cell(ph['name'])} | {', '.join(p['id'] for p in rest)} | {nxt} |")
    L += ['', f"**Datenbasis und USP (D0–D4).** Quelle: {_cell(db['quelle'])}. {_cell(db['kernaussage'])}", '',
          '| Phase | Name | Wochen | Inhalt | Gate | Arbeitspakete |', '|---|---|---|---|---|---|']
    for d in db['phasen']:
        L.append(f"| **{d['id']}** | {_cell(d['name'])} | {d['wochen']} | {_cell(d['inhalt'])} | {_cell(d['gate'])} | {', '.join(d['pakete'])} |")
    L += ['', '## Arbeitspakete', '',
          'Reihenfolge = empfohlene Reihenfolge. Pakete ohne gegenseitige Abhängigkeit können auch parallel in getrennten Sitzungen laufen.', '',
          '| AP | Titel | Status | Fenster | Bezug | Hängt ab von | Startbereit |', '|---|---|---|---|---|---|---|']
    ready_ids = {p['id'] for p in ready}
    for p in aps:
        L.append(f"| **{p['id']}** | {_cell(p['titel'])} | {p['status']} | {p['fenster']} | {', '.join(p['bezug'])} | "
                 f"{', '.join(p['abhaengig_von']) or '–'} | {'ja' if p['id'] in ready_ids else '–'} |")
    for p in aps:
        L += ['', f"### {p['id']} – {_cell(p['titel'])}", '',
              f"**Status:** {p['status']} · **Fenster:** {p['fenster']} · **Bezug:** {', '.join(p['bezug'])} · "
              f"**Hängt ab von:** {', '.join(p['abhaengig_von']) or '–'} · **Skills:** {', '.join(p['skills'])}", '',
              f"**Ziel.** {_cell(p['ziel'])}", '', '**Aufgaben**', '']
        L += [f'- {_cell(x)}' for x in p['aufgaben']]
        L += ['', '**Abnahme**', '']
        L += [f'- {_cell(x)}' for x in p['abnahme']]
        if p.get('nachweis'):
            L += ['', f"**Stand:** {_cell(p['nachweis'])}"]
    L += ['', '## Was nur der Eigentümer liefern kann', '']
    L += [f'- {_cell(x)}' for x in ap['fragen_an_eigentuemer']]
    open_dec = [d for d in plan['entscheidungen'] if d['id'] not in _decided(plan)]
    L += ['', 'Offene Entscheidungen: ' + '; '.join(f"{d['id']} {_cell(d['thema'])} ({d['verantwortlich']})" for d in open_dec) + '.', '']
    return '\n'.join(L)


def apply_roadmap(text, section):
    if BEGIN in text and END in text:
        return text[:text.index(BEGIN)] + section + text[text.index(END) + len(END):]
    anchor = '\n## Status je Maßnahme'
    i = text.index(anchor)
    return text[:i] + '\n' + section + '\n' + text[i:]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--write', action='store_true')
    ap.add_argument('--check', action='store_true')
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(errors='replace')
    plan = load()
    errors = validate(plan)
    if errors:
        print('Planquelle ungültig:')
        for e in errors:
            print(' -', e)
        return 1
    outputs = ((MASTERPLAN, render_masterplan(plan)),
               (ROADMAP, apply_roadmap(ROADMAP.read_text(encoding='utf-8'), render_roadmap_section(plan))),
               (STATUS_DOC, render_status(plan)))
    if a.write:
        for path, text in outputs:
            path.write_text(text, encoding='utf-8')
        print('geschrieben:', ', '.join(str(p.relative_to(ROOT)) for p, _ in outputs))
    elif a.check:
        stale = [str(p.relative_to(ROOT)) for p, want in outputs
                 if not p.exists() or p.read_text(encoding='utf-8') != want]
        if stale:
            print('veraltet:', ', '.join(stale), '– python tools/plan_status.py --write')
            return 1
    c = counts(plan['pakete'])
    print(f"{len(plan['pakete'])} Pakete in {len(plan['phasen'])} Phasen: {_count_text(c)}")
    print(f"UX-Programm: {len(plan['ux_programm']['pakete'])} Pakete: {_count_text(counts(plan['ux_programm']['pakete']))}")
    print('Startbereite Arbeitspakete:', ', '.join(p['id'] for p in ap_ready(plan)) or '–')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
