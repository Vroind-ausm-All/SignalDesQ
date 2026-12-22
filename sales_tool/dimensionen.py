"""Vier erklärte Dimensionen je Firma (2.0.0-dev87, AP21, U6).

Zielkunden-Fit, Signalrelevanz, Datenqualität und Kontaktierbarkeit stehen getrennt nebeneinander, jede mit Begründung
(was dafür spricht bzw. was bekannt ist) und Lücken (was fehlt). Nichts wird neu berechnet oder geschätzt. Die Werte kommen aus
den vorhandenen Bausteinen: ``qualification.fit`` (Passung), ``buying_signals`` und das Kaufsignal der Firma,
``akte_belege`` (Belege je Feld, Prüfsiegel, Frische) und ``kanal_ampel`` (Kontaktwege, Sperre).

Regeln:
- **Fehlende Daten sind nie negativ.** Fehlt etwas, steht die Dimension auf „unbekannt“ (neutral) und die Lücke wird genannt.
  Sie fällt nicht auf „schlecht“.
- **Kontaktierbarkeit hebt nie die Kontaktsperre auf.** Bei Sperre steht die Dimension auf „gesperrt“, egal was die anderen sagen.
  Keine Dimension setzt eine Kontakterlaubnis (Projektregel 3: gefunden ist nicht erlaubt).
- **Signalrelevanz** zeigt nur, was belegt ist. Seit 2.0.0-dev90 (AP11) hat jedes Signal eine eigene Relevanz und eine getrennte
  Belegqualität (``signal_pruefung.assess``); die Stufe richtet sich nach der Stärke, also der schwächeren der beiden Angaben.
Nur lesend.
"""
from __future__ import annotations

from . import akte_belege, kanal_ampel, qualification
from .texte import mehrzahl

TONE = {'gut': 'is-done', 'mittel': 'is-attention', 'schwach': 'is-overdue', 'unbekannt': '', 'gesperrt': 'is-overdue'}
NOTICE = ('Vier getrennte Blickwinkel, keine Gesamtnote. Fehlende Angaben gelten als unbekannt, nicht als schlecht. '
          'Keine Dimension erlaubt eine Kontaktaufnahme.')


def _dim(key, label, level, value, reasons, gaps):
    return {'key': key, 'label': label, 'level': level, 'tone': TONE[level], 'value': value, 'reasons': reasons, 'gaps': gaps}


def fit_dim(conn, lead, lock):
    f = qualification.fit(conn, lead, None, lock)
    reasons = [f"{c['label']}: {c['detail']}" for c in f['criteria'] if c['status'] != 'unbekannt']
    reasons += [f"Ausschluss: {k['label']}" for k in f['knockouts']]
    gaps = [f"{c['label']}: {c['detail']}" for c in f['criteria'] if c['status'] == 'unbekannt']
    grade = f['grade']
    if grade is None:
        level, value = 'unbekannt', f"Datenlage unzureichend ({f['coverage_pct']} % bekannt)"
    else:
        level = {'A': 'gut', 'B': 'mittel', 'C': 'schwach', 'X': 'schwach'}[grade]
        value = f"Passung {grade} · {f['coverage_pct']} % der Kriterien bekannt"
    return _dim('fit', 'Zielkunden-Fit', level, value, reasons, gaps)


def signal_dim(conn, lead):
    rows = conn.execute("""SELECT polarity, status, COUNT(*) AS n FROM buying_signals
                           WHERE lead_id=? AND status<>'verworfen' AND category<>'aufloesung' GROUP BY polarity, status""",
                        (lead['id'],)).fetchall()
    count = lambda pol, st=None: sum(r['n'] for r in rows if r['polarity'] == pol and (st is None or r['status'] == st))  # noqa: E731
    pro_ok, pro, contra = count('pro', 'bestaetigt'), count('pro'), count('contra')
    stype = lead['signal_type'] or ''
    has_sig = stype not in ('', 'kein_signal')
    src = (lead['signal_source'] or '').startswith(('http://', 'https://'))
    reasons, gaps = [], []
    if has_sig:
        reasons.append(f"Anlass an der Firma eingetragen ({stype})" + (' mit Quelle' if src else ''))
        if not src:
            gaps.append('Eingetragener Anlass ohne Quelle')
    if pro_ok:
        reasons.append(mehrzahl(pro_ok, 'bestätigtes Kaufsignal', 'bestätigte Kaufsignale'))
    if pro - pro_ok:
        gaps.append(f'{mehrzahl(pro - pro_ok, "Hinweis", "Hinweise")} noch nicht geprüft')
    if contra:
        reasons.append(f'{mehrzahl(contra, "Gegenhinweis", "Gegenhinweise")}, z. B. eigene Stelle für die Aufgabe')
    from .buying_signals import signal_view
    views = [signal_view(r) for r in conn.execute("SELECT * FROM buying_signals WHERE lead_id=? AND status<>'verworfen'", (lead['id'],))]
    strong = [v for v in views if v['staerke'] == 'stark']
    medium = [v for v in views if v['staerke'] == 'mittel']
    weak = [v for v in views if v['staerke'] == 'schwach']
    if strong or medium:
        best = max(strong or medium, key=lambda v: v['relevanz']['punkte'])
        reasons.append(f"Stärkstes Signal: {best['title']} – Relevanz {best['relevanz']['stufe']}, Beleg {best['beleg']['stufe']}")
    if weak:
        gaps.append(f'{mehrzahl(len(weak), "Signal", "Signale")} nur schwach: Relevanz gering oder Beleg ohne Fundstelle bzw. ungeprüft')
    if not views:
        gaps.append('Noch keine eigene Prüfung der Signale (Firmenakte → Recherche → „Signale prüfen“)')
    if strong:
        level, value = ('mittel', 'Starkes Signal, Gegenhinweise vorhanden') if contra else ('gut', mehrzahl(len(strong), 'starkes Signal', 'starke Signale'))
    elif pro_ok or (has_sig and src):
        level, value = ('mittel', 'Anlass belegt, Gegenhinweise vorhanden') if contra >= max(1, pro_ok) else ('gut', 'Anlass belegt')
    elif pro or has_sig:
        level, value = 'unbekannt', 'Hinweise ohne Prüfung'
    else:
        level, value = 'unbekannt', 'Kein Anlass bekannt'
        gaps.insert(0, 'Kein Kaufsignal erfasst. Das heißt nicht, dass es keinen Anlass gibt.')
    return _dim('signal', 'Signalrelevanz', level, value, reasons, gaps)


def data_dim(conn, lead):
    fields = akte_belege.field_evidence(conn, lead)
    seals = akte_belege.seals(conn, lead, fields)
    fresh = akte_belege.freshness(conn, lead)
    proven = [f['label'] for f in fields if f['state'] == 'belegt']
    open_ = [f['label'] for f in fields if f['state'] != 'belegt']
    reasons = [f"{len(proven)} von {len(fields)} Angaben mit Fundstelle"] if fields else []
    reasons += [b['label'] for b in seals['identity']['basis']]
    if seals['contacts']['sealed']:
        reasons.append(seals['contacts']['label'])
    reasons.append(f"Datenstand: {fresh['detail']}")
    gaps = [f'Ohne bestätigten Beleg: {", ".join(open_)}'] if open_ else []
    gaps += seals['identity']['missing'] + seals['contacts']['missing']
    unclear = sorted({f['label'] for f in fields if f.get('license', {}).get('state') == 'unklar'})
    if unclear:
        gaps.append('Nutzungsrechte unklar: ' + ', '.join(unclear))
    if not fields:
        level, value = 'unbekannt', 'Keine Firmenangaben'
    elif seals['identity']['sealed'] and len(proven) * 2 >= len(fields):
        level, value = 'gut', f'{len(proven)}/{len(fields)} belegt, Identität belegt'
    elif proven:
        level, value = 'mittel', f'{len(proven)}/{len(fields)} belegt'
    else:
        level, value = 'unbekannt', 'Noch keine Angabe belegt'
    return _dim('daten', 'Datenqualität', level, value, reasons, gaps)


def contact_dim(conn, lead, lock):
    chans = kanal_ampel.channels(conn, lead, None, lock)
    reasons = [f"{c['label']}: {c['state']} – {c['reason']}" for c in chans]
    if lock:
        return _dim('kontakt', 'Kontaktierbarkeit', 'gesperrt', 'Kontaktsperre', [f'Sperre: {lock}'] + reasons, [])
    green = [c['label'] for c in chans if c['color'] == 'gruen']
    yellow = [c['label'] for c in chans if c['color'] == 'gelb']
    gaps = [f"{c['label']}: {c['reason']}" for c in chans if c['color'] != 'gruen']
    if green:
        level, value = 'gut', 'Weg frei: ' + ', '.join(green)
    elif yellow:
        level, value = 'mittel', 'Nur mit Prüfung: ' + ', '.join(yellow)
    else:
        level, value = 'unbekannt', 'Kein Weg geklärt'
    return _dim('kontakt', 'Kontaktierbarkeit', level, value, reasons, gaps)


def for_lead(conn, lead):
    from .workday import contact_lock
    lock = contact_lock(conn, lead)
    dims = [fit_dim(conn, lead, lock), signal_dim(conn, lead), data_dim(conn, lead), contact_dim(conn, lead, lock)]
    return {'lead_id': lead['id'], 'dimensions': dims, 'lock': lock, 'notice': NOTICE}


def route(h, conn, method, path):
    import re
    m = re.fullmatch(r'/api/leads/(\d+)/dimensionen', path)
    if not m or method != 'GET':
        return False
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (int(m.group(1)),)).fetchone()
    if not lead:
        h._error('Firma nicht gefunden', 404)
        return True
    h._send(200, for_lead(conn, lead))
    return True
