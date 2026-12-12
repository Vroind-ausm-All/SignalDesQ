"""Stichprobe und Kosten je geprüftem Kontakt (2.0.0-dev93, AP08 / D2, R5.5).

Zwei Fragen zum Impressum-Breitenlauf (AP07), beide aus der eigenen Datenbank beantwortet, ohne neuen Abruf:

1. **Wie oft stimmt ein Fund?** Eine Zufallsstichprobe aus den Funden – Firmenwerte (Name, Rechtsform, Register) oder
   Personen mit Funktion – prüft ein Mensch an der Quelle: richtig, falsch oder unklar. Daraus folgt die Präzision mit
   95-%-Bereich (Wilson). Recall lässt sich so nicht messen: Was der Lauf nicht gefunden hat, kommt in keiner Stichprobe vor –
   dafür braucht es die Referenzliste (E3).
2. **Was kostet ein geprüfter Kontakt?** Zähler: Laufzeit, Abrufe, Bytes und CPU aller abgearbeiteten Domains. Nenner: Kontakte,
   die ein Mensch geprüft hat – übernommene Kandidaten aus dem Breitenlauf und in der Stichprobe bestätigte Personen von Domains
   ohne CRM-Firma. Ohne geprüften Kontakt gibt es keinen Wert je Kontakt, nur die Summen.

Datenschutz: Die Stichprobe speichert keine Werte, sondern nur Verweise (Eintrag, Feld, Kandidat) und das Urteil. Angezeigt wird
der Fund, wie er gerade in der Datenbank steht. Läuft die Löschfrist einer Person ab oder kommt eine Sperre hinzu, ist der Fund
weg bzw. ausgeblendet – auch in der Stichprobe. Gesperrte Firmen werden nicht gezogen.
"""
from __future__ import annotations

import json
import random
import re

from .research.benchmark import wilson

SIZES = (20, 50, 100)
ARTEN = {'werte': 'Firmenwerte', 'personen': 'Personen mit Funktion'}
VERDICTS = ('richtig', 'falsch', 'unklar')
FIELDS = {'legal_name': 'Firmenname', 'legal_form': 'Rechtsform', 'register_number': 'Registernummer'}
MAX_SECONDS = 3600  # Prüferzeit je Fund: mehr gilt als „liegen gelassen“ und wird gekappt
SMALL = 30


def init_impressum_stichprobe(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS impressum_stichproben (
        id INTEGER PRIMARY KEY AUTOINCREMENT, art TEXT NOT NULL, groesse INTEGER NOT NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE TABLE IF NOT EXISTS impressum_stichprobe_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sample_id INTEGER NOT NULL REFERENCES impressum_stichproben(id) ON DELETE CASCADE,
        batch_item_id INTEGER, candidate_id INTEGER, feld TEXT NOT NULL DEFAULT '', idx INTEGER NOT NULL DEFAULT 0,
        verdict TEXT NOT NULL DEFAULT '', seconds REAL NOT NULL DEFAULT 0, reviewed_at TEXT NOT NULL DEFAULT ''
      );
      CREATE INDEX IF NOT EXISTS idx_impressum_stichprobe_items ON impressum_stichprobe_items(sample_id);
    ''')


# ---------------------------------------------------------------- Sperren

def _item_locked(conn, item):
    from .company_data import check_suppressed
    from .workday import contact_lock
    if item['status'] == 'gesperrt' or check_suppressed(conn, website=item['domain'], name=item['company_hint']):
        return True
    lead_id = item['lead_id']
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone() if lead_id else None
    return bool(lead and contact_lock(conn, lead))


def _candidate_locked(conn, cand):
    from .candidates import lock_reason
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (cand['lead_id'],)).fetchone()
    return not lead or bool(lock_reason(conn, lead, cand['business_email']))


def _wide_item(conn, item_id):
    return conn.execute('''SELECT b.* FROM batch_items b JOIN batch_runs r ON r.id=b.run_id
                           WHERE b.id=? AND r.kind='breite' ''', (item_id,)).fetchone()


# ---------------------------------------------------------------- Ziehen

def _pool(conn, art):
    if art == 'werte':
        return [('b', r[0]) for r in conn.execute('''SELECT b.id FROM batch_items b JOIN batch_runs r ON r.id=b.run_id
                                                      WHERE r.kind='breite' AND b.status='done' AND b.result_json<>'' ORDER BY b.id''')]
    cands = [('c', r[0]) for r in conn.execute('''SELECT c.id FROM contact_candidates c
                                                   WHERE c.status IN ('kandidat', 'bestaetigt', 'widerspruechlich')
                                                     AND c.run_id IN (SELECT candidate_run_id FROM batch_items WHERE candidate_run_id>0)
                                                   ORDER BY c.id''')]
    items = [('b', r[0]) for r in conn.execute('''SELECT b.id FROM batch_items b JOIN batch_runs r ON r.id=b.run_id
                                                   WHERE r.kind='breite' AND b.status='done' AND b.persons_until<>'' ORDER BY b.id''')]
    return cands + items


def _pick(conn, art, key, rng):
    """Ein Fund aus einem Eintrag bzw. Kandidaten – oder None, wenn gesperrt oder leer."""
    kind, ref = key
    if kind == 'c':
        cand = conn.execute('SELECT * FROM contact_candidates WHERE id=?', (ref,)).fetchone()
        return None if not cand or _candidate_locked(conn, cand) else {'candidate_id': ref}
    item = _wide_item(conn, ref)
    if not item or not item['result_json'] or _item_locked(conn, item):
        return None
    result = json.loads(item['result_json'])
    if art == 'werte':
        present = [k for k in FIELDS if ((result.get('fields') or {}).get(k) or {}).get('value')]
        return {'batch_item_id': ref, 'feld': rng.choice(present)} if present else None
    reps = result.get('representatives') or []
    return {'batch_item_id': ref, 'feld': 'person', 'idx': rng.randrange(len(reps))} if reps else None


def draw(conn, data, rng=None):
    """Zufallsstichprobe ziehen: je Eintrag bzw. Kandidat höchstens ein Fund, gesperrte Firmen nie."""
    if not isinstance(data, dict) or set(data) - {'art', 'groesse'}:
        raise ValueError('Erwartet: art, groesse.')
    art, size = data.get('art', 'personen'), data.get('groesse', 20)
    if art not in ARTEN:
        raise ValueError('Art: werte oder personen.')
    if size not in SIZES:
        raise ValueError('Stichprobe: 20, 50 oder 100 Funde.')
    rng = rng or random.SystemRandom()
    pool = _pool(conn, art)
    rng.shuffle(pool)
    picks = []
    for key in pool:
        if len(picks) >= size:
            break
        p = _pick(conn, art, key, rng)
        if p:
            picks.append(p)
    if len(picks) < 5:
        raise ValueError(f'Zu wenige {ARTEN[art]} für eine Stichprobe ({len(picks)}). Zuerst einen Breitenlauf durchführen.')
    sid = conn.execute('INSERT INTO impressum_stichproben(art, groesse) VALUES (?,?)', (art, size)).lastrowid
    conn.executemany('INSERT INTO impressum_stichprobe_items(sample_id, batch_item_id, candidate_id, feld, idx) VALUES (?,?,?,?,?)',
                     [(sid, p.get('batch_item_id'), p.get('candidate_id'), p.get('feld', 'person'), p.get('idx', 0)) for p in picks])
    conn.commit()
    return view(conn, sid)


# ---------------------------------------------------------------- Anzeigen und Urteilen

def _resolve(conn, row):
    """Den Fund so zeigen, wie er jetzt in der Datenbank steht. Gelöscht oder gesperrt → nicht mehr prüfbar."""
    gone = {'available': False}
    if row['candidate_id']:
        cand = conn.execute('SELECT * FROM contact_candidates WHERE id=?', (row['candidate_id'],)).fetchone()
        if not cand:
            return {**gone, 'reason': 'Kandidat gelöscht (Frist, Sperre oder verworfen).'}
        if _candidate_locked(conn, cand):
            return {**gone, 'reason': 'Firma gesperrt.'}
        lead = conn.execute('SELECT company, website FROM leads WHERE id=?', (cand['lead_id'],)).fetchone()
        return {'available': True, 'label': 'Person mit Funktion', 'value': cand['full_name'], 'detail': cand['job_title'],
                'company': lead['company'] if lead else '', 'source_url': cand['source_url'], 'excerpt': cand['evidence'][:400],
                'herkunft': 'Kandidat bei einer CRM-Firma'}
    item = _wide_item(conn, row['batch_item_id'])
    if not item or not item['result_json']:
        return {**gone, 'reason': 'Eintrag gelöscht.'}
    if _item_locked(conn, item):
        return {**gone, 'reason': 'Firma gesperrt.'}
    result = json.loads(item['result_json'])
    base = {'available': True, 'company': item['domain'], 'source_url': result.get('imprint_url') or ''}
    if row['feld'] == 'person':
        reps = result.get('representatives') or []
        if row['idx'] >= len(reps):
            return {**gone, 'reason': 'Personen gelöscht (Frist, Sperre oder als Kandidat übernommen).'}
        rep = reps[row['idx']]
        return {**base, 'label': 'Person mit Funktion', 'value': rep.get('name', ''), 'detail': rep.get('role', ''),
                'excerpt': (rep.get('excerpt') or '')[:400], 'herkunft': 'Domain ohne CRM-Firma'}
    f = (result.get('fields') or {}).get(row['feld']) or {}
    if not f.get('value'):
        return {**gone, 'reason': 'Wert nicht mehr vorhanden.'}
    detail = ''
    if row['feld'] == 'register_number':
        detail = ((result.get('fields') or {}).get('register_court') or {}).get('value') or ''
    return {**base, 'label': FIELDS[row['feld']], 'value': f['value'], 'detail': detail, 'excerpt': (f.get('excerpt') or '')[:400],
            'herkunft': 'Impressum'}


def _row(conn, r):
    return {'id': r['id'], 'verdict': r['verdict'], 'seconds': r['seconds'], 'reviewed_at': r['reviewed_at'], **_resolve(conn, r)}


def mark(conn, item_id, data):
    if not isinstance(data, dict) or set(data) - {'verdict', 'seconds'}:
        raise ValueError('Erwartet: verdict, seconds.')
    row = conn.execute('SELECT * FROM impressum_stichprobe_items WHERE id=?', (item_id,)).fetchone()
    if not row:
        raise LookupError('Eintrag nicht gefunden.')
    verdict = data.get('verdict', '')
    if verdict not in ('', *VERDICTS):
        raise ValueError('Urteil: richtig, falsch oder unklar.')
    seconds = data.get('seconds', 0)
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or seconds < 0:
        raise ValueError('seconds: Zahl ab 0.')
    if verdict and not _resolve(conn, row)['available']:
        raise ValueError('Dieser Fund ist nicht mehr prüfbar (gelöscht oder gesperrt).')
    conn.execute("UPDATE impressum_stichprobe_items SET verdict=?, seconds=?, reviewed_at=CASE WHEN ?='' THEN '' ELSE datetime('now') END WHERE id=?",
                 (verdict, round(min(float(seconds), MAX_SECONDS), 1) if verdict else 0, verdict, item_id))
    conn.commit()
    return _row(conn, conn.execute('SELECT * FROM impressum_stichprobe_items WHERE id=?', (item_id,)).fetchone())


def _pct(values, p):
    v = sorted(values)
    return round(v[min(len(v) - 1, int(round(p / 100 * (len(v) - 1))))], 1) if v else None


def metrics(rows):
    """Präzision nur aus „richtig“ und „falsch“; „unklar“ und Offenes zählen nicht."""
    ok = sum(1 for r in rows if r['verdict'] == 'richtig')
    bad = sum(1 for r in rows if r['verdict'] == 'falsch')
    secs = [r['seconds'] for r in rows if r['verdict'] and r['seconds'] > 0]
    n = ok + bad
    return {'richtig': ok, 'falsch': bad, 'unklar': sum(1 for r in rows if r['verdict'] == 'unklar'),
            'offen': sum(1 for r in rows if not r['verdict']), 'gesamt': len(rows),
            'praezision': {'value': round(ok / n, 3) if n else None, 'k': ok, 'n': n, 'ci95': wilson(ok, n)},
            'pruefzeit_s': {'p50': _pct(secs, 50), 'p95': _pct(secs, 95), 'n': len(secs)},
            'hinweis': f'Kleine Basis ({n} beurteilte Funde) – nur als grobe Richtung lesen.' if 0 < n < SMALL else ''}


def view(conn, sid):
    s = conn.execute('SELECT * FROM impressum_stichproben WHERE id=?', (sid,)).fetchone()
    if not s:
        raise LookupError('Stichprobe nicht gefunden.')
    rows = conn.execute('SELECT * FROM impressum_stichprobe_items WHERE sample_id=? ORDER BY id', (sid,)).fetchall()
    return {**dict(s), 'art_label': ARTEN[s['art']], 'items': [_row(conn, r) for r in rows], 'metrics': metrics(rows)}


def summary(conn):
    """Alle Stichproben zusammen, je Art – fließt in den Benchmark (tools/research_benchmark.py stichprobe)."""
    out = {}
    for art in ARTEN:
        rows = conn.execute('''SELECT i.* FROM impressum_stichprobe_items i JOIN impressum_stichproben s ON s.id=i.sample_id
                               WHERE s.art=?''', (art,)).fetchall()
        out[art] = metrics(rows)
    return out


def delete(conn, sid):
    if not conn.execute('DELETE FROM impressum_stichproben WHERE id=?', (sid,)).rowcount:
        raise LookupError('Stichprobe nicht gefunden.')
    conn.commit()
    return {'deleted': True}


# ---------------------------------------------------------------- Kosten je geprüftem Kontakt

def _percentiles(conn, col, where, n):
    if not n:
        return {'p50': None, 'p95': None}
    out = {}
    for p in (50, 95):
        off = min(n - 1, int(round(p / 100 * (n - 1))))
        out[f'p{p}'] = conn.execute(f'SELECT b.{col} FROM batch_items b JOIN batch_runs r ON r.id=b.run_id WHERE {where} '
                                    f'ORDER BY b.{col} LIMIT 1 OFFSET ?', (off,)).fetchone()[0]
    return out


def peak_rss_mb():
    try:
        import resource
        import sys
        rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        return round(rss / (1024 * 1024 if sys.platform == 'darwin' else 1024), 1)
    except (ImportError, AttributeError):  # Windows: nicht messbar
        return None


def kennzahl(conn, review_seconds=None, *, mit_prozessspeicher=True):
    """Kernindikator „Zeit und Kosten je geprüftem Ansprechpartner“ mit Zähler und Nenner.

    Gezählt werden Domains des Breitenlaufs mit erfasstem Aufwand (ab 2.0.0-dev93). Die Drosselpause zwischen Domains desselben
    Hosts und das Warten auf das Tagesbudget zählen nicht zur Laufzeit – sie kosten keine Rechenleistung, nur Kalenderzeit.
    Beim nachträglichen Bericht gibt es keinen Messwert für den Spitzenspeicher des damaligen Rechercheprozesses.
    """
    where = "r.kind='breite' AND b.finished_at<>'' AND (b.pages>0 OR b.wall_ms>0)"
    agg = conn.execute(f'''SELECT COUNT(*), COALESCE(SUM(b.pages),0), COALESCE(SUM(b.bytes),0), COALESCE(SUM(b.wall_ms),0),
                                  COALESCE(SUM(b.cpu_ms),0), COALESCE(SUM(b.contacts_confirmed),0)
                           FROM batch_items b JOIN batch_runs r ON r.id=b.run_id WHERE {where}''').fetchone()
    n, pages, nbytes, wall, cpu, confirmed = agg
    sampled = conn.execute('''SELECT COUNT(*) FROM impressum_stichprobe_items i JOIN impressum_stichproben s ON s.id=i.sample_id
                              WHERE s.art='personen' AND i.verdict='richtig' AND i.candidate_id IS NULL''').fetchone()[0]
    contacts = confirmed + sampled
    if review_seconds is None:
        review_seconds = summary(conn)['personen']['pruefzeit_s']['p50']
    totals = {'domains': n, 'abrufe': pages, 'bytes': nbytes, 'laufzeit_s': round(wall / 1000, 2), 'cpu_s': round(cpu / 1000, 2)}
    per = None
    if contacts:
        per = {'laufzeit_s': round(wall / 1000 / contacts, 3), 'cpu_s': round(cpu / 1000 / contacts, 3),
               'abrufe': round(pages / contacts, 2), 'bytes': round(nbytes / contacts),
               'pruefzeit_s': review_seconds, 'domains': round(n / contacts, 2)}
    return {
        'zaehler': totals,
        'nenner': {'gepruefte_kontakte': contacts, 'uebernommene_kandidaten': confirmed, 'in_stichprobe_bestaetigt': sampled},
        'je_kontakt': per,
        'je_domain': {'laufzeit_ms': _percentiles(conn, 'wall_ms', where, n), 'abrufe': _percentiles(conn, 'pages', where, n),
                      'bytes': _percentiles(conn, 'bytes', where, n), 'cpu_ms': _percentiles(conn, 'cpu_ms', where, n)},
        'spitzen_ram_mb': peak_rss_mb() if mit_prozessspeicher else None,
        'hinweis': ('Noch kein geprüfter Kontakt – Kosten je Kontakt erst nach Übernahme eines Kandidaten oder einer Stichprobe.'
                    if not contacts else
                    'Abrufe = Seiten im Budget (ohne robots.txt). Prüferzeit = Median der Stichprobe je Person, nicht der Übernahme.'),
    }


def overview(conn):
    samples = []
    for s in conn.execute('SELECT * FROM impressum_stichproben ORDER BY id DESC LIMIT 20'):
        rows = conn.execute('SELECT * FROM impressum_stichprobe_items WHERE sample_id=?', (s['id'],)).fetchall()
        samples.append({'id': s['id'], 'art': s['art'], 'art_label': ARTEN[s['art']], 'created_at': s['created_at'], 'metrics': metrics(rows)})
    return {'samples': samples, 'summary': summary(conn), 'kennzahl': kennzahl(conn), 'sizes': SIZES, 'arten': ARTEN}


def route_stichprobe(h, conn, method, route):
    if route == '/api/impressum-stichprobe':
        if method == 'GET':
            h._send(200, overview(conn))
            return True
        if method == 'POST':
            h._send(201, draw(conn, h._body()))
            return True
        return False
    m = re.fullmatch(r'/api/impressum-stichprobe/(\d+)', route)
    if m:
        if method == 'GET':
            h._send(200, view(conn, int(m.group(1))))
            return True
        if method == 'DELETE':
            h._send(200, delete(conn, int(m.group(1))))
            return True
        return False
    m = re.fullmatch(r'/api/impressum-stichprobe/eintrag/(\d+)', route)
    if m and method == 'POST':
        h._send(200, mark(conn, int(m.group(1)), h._body()))
        return True
    return False
