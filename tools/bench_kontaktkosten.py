"""Kosten je geprüftem Kontakt im Impressum-Breitenlauf messen (2.0.0-dev93, AP08 / R5.5).

python tools/bench_kontaktkosten.py [--domains 1000] [--parallel 1] [--wiederholungen 3] [--label baseline]
    [--out docs/bench/ap08-kontaktkosten.json] [--vergleich docs/bench/ap08-kontaktkosten.json]

Was gemessen wird (alles lokal, kein Netz):
- ein Breitenlauf über erfundene Domains (Attrappe aus tests/test_ap07_impressum_breite.py, *.example); jede vierte Domain
  gehört zu einer CRM-Firma, deren Geschäftsführer dort Kandidat wird;
- ein **simulierter Prüfer** übernimmt jeden Kandidaten (candidates.review) – nur so entsteht ein Nenner; echte Prüferzeit
  misst erst die Stichprobe in der Oberfläche;
- Kennzahl wie in der App (impressum_stichprobe.kennzahl) plus Prozesswerte: Gesamtlaufzeit, Prozess-CPU, Spitzen-RAM,
  Netzabrufe der Attrappe;
- Hochrechnung für 300.000 Domains gegen die im Arbeitsplan festgehaltenen Annahmen des Strategiepapiers.

Die Attrappe liefert kleine Seiten ohne Netzlatenz. Übertragbar sind Abrufe je Domain und CPU je Domain (als Untergrenze);
Laufzeit im echten Netz und die Fundquote nicht.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import math
import platform
import statistics
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

from sales_tool import __version__  # noqa: E402

DOMAINS_300K = 300_000
DAILY_OPTIONS = (200, 1000, 5000)  # zulässige Werte der Einstellung „Seiten pro Tag“ (research.settings)
# Im Arbeitsplan (docs/plan/open_intelligence.json, datenbasis.phasen D2) festgehaltene Annahmen des Strategiepapiers. Die Zahlen
# des Papiers selbst liegen nicht im Repository; verglichen wird nur mit dem, was der Plan daraus übernommen hat.
ANNAHMEN = {'d2_wochen': 4, 'd2_fenster': 'W4–7', 'datenkosten_eur': 0,
            'quelle': 'docs/plan/open_intelligence.json – datenbasis.phasen D2 „Impressum in der Breite“ (W4–7) und kernaussage (Datenkosten 0 €)'}


def one_run(n, parallel):
    import test_ap07_impressum_breite as t07
    from sales_tool import candidates, imprint, imprint_batch as ib
    try:
        from sales_tool import impressum_stichprobe as st
    except ImportError:  # Baseline: Stand vor AP08 ohne Kennzahl – nur Prozesswerte
        st = None
    from sales_tool.model import connect
    from sales_tool.research import budget, pagecache, settings as rs
    from sales_tool.research.fetchers import http as hf
    from sales_tool.server import prepare_database
    t07.N = n
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        db = Path(tmp) / 'bench.sqlite3'
        prepare_database(db)
        budget.reset_usage()
        rs.reset()
        pagecache.clear()
        web = t07.FakeWeb()
        with contextlib.closing(connect(db)) as c:
            c.executemany("INSERT INTO leads(company, website, stage, contact_route) VALUES (?,?,'recherche','unbekannt')",
                          [(f'Fiktiv Nummer{i} GmbH', 'https://' + t07.domain(i)) for i in range(0, n, 4)])
            c.commit()
            run = ib.create_wide_run(c, {'quelle': 'liste', 'domains': '\n'.join(t07.domain(i) for i in range(n)),
                                         'parallel': parallel}, db, start=False)
        with mock.patch.object(hf, 'fetch', web.fetch), mock.patch.object(imprint, 'SLEEP', lambda s: None), \
                mock.patch.object(ib, 'WAIT', lambda s: None), mock.patch.object(ib, 'GATE', ib.HostGate()):
            c0, t0 = time.process_time(), time.perf_counter()
            ib._run(db, run['id'])
            wall, cpu = time.perf_counter() - t0, time.process_time() - c0
        with contextlib.closing(connect(db)) as c:
            ids = [r[0] for r in c.execute("SELECT id FROM contact_candidates WHERE status='kandidat' ORDER BY id")]
            for cid in ids:  # simulierter Prüfer: übernimmt jeden Kandidaten
                candidates.review(c, cid, 'accept')
            c.commit()
            k = st.kennzahl(c) if st else None
            status = {r[0]: r[1] for r in c.execute('SELECT status, COUNT(*) FROM batch_items GROUP BY status')}
        return {'gesamt_s': round(wall, 3), 'prozess_cpu_s': round(cpu, 3), 'netzabrufe': len(web.calls),
                'status': status, 'kandidaten_uebernommen': len(ids), 'kennzahl': k}


def _median(runs, path):
    vals = []
    for r in runs:
        v = r
        for p in path:
            v = v[p]
        vals.append(v)
    return round(statistics.median(vals), 3)


def measure(n=1000, parallel=1, repeat=3, label='messung'):
    runs = [one_run(n, parallel) for _ in range(repeat)]
    k = runs[-1]['kennzahl']
    contacts = k['nenner']['gepruefte_kontakte'] if k else runs[-1]['kandidaten_uebernommen']
    nbytes = k['zaehler']['bytes'] if k else None
    out = {
        'label': label, 'domains': n, 'parallel': parallel, 'wiederholungen': repeat,
        'gesamt_s_median': _median(runs, ('gesamt_s',)), 'prozess_cpu_s_median': _median(runs, ('prozess_cpu_s',)),
        'eintrag_cpu_s_median': round(statistics.median(r['kennzahl']['zaehler']['cpu_s'] for r in runs), 3) if k else None,
        'netzabrufe': runs[-1]['netzabrufe'], 'status': runs[-1]['status'],
        'gepruefte_kontakte': contacts, 'kennzahl': k,
    }
    out['je_domain'] = {'netzabrufe': round(out['netzabrufe'] / n, 3), 'bytes': round(nbytes / n) if k else None,
                        'prozess_cpu_ms': round(out['prozess_cpu_s_median'] * 1000 / n, 2),
                        'eintrag_cpu_ms': round(out['eintrag_cpu_s_median'] * 1000 / n, 3) if k else None}
    out['je_kontakt'] = ({'prozess_cpu_ms': round(out['prozess_cpu_s_median'] * 1000 / contacts, 2),
                          'netzabrufe': round(out['netzabrufe'] / contacts, 2), 'bytes': round(nbytes / contacts) if k else None}
                         if contacts else None)
    try:
        import resource
        out['spitzen_ram_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
    except ImportError:
        out['spitzen_ram_mb'] = None
    return out


def projection(m, domains=DOMAINS_300K):
    """Hochrechnung: Kalendertage hängen am Tagesbudget, Rechenzeit an CPU je Domain. Fundquote nicht übertragbar."""
    pages = m['netzabrufe'] / m['domains']  # in der Attrappe ist jeder Netzabruf eine Seite im Budget
    hosts_note = 'zusätzlich robots.txt je Host (zwischengespeichert), in der Attrappe nicht enthalten'
    days = {str(d): math.ceil(domains * pages / d) for d in DAILY_OPTIONS}
    need = math.ceil(domains * pages / (ANNAHMEN['d2_wochen'] * 7))
    return {
        'domains': domains, 'seiten_je_domain': round(pages, 2), 'seiten_gesamt': round(domains * pages), 'robots_txt': hosts_note,
        'kalendertage_je_tagesbudget': days,
        'annahme_d2': {'wochen': ANNAHMEN['d2_wochen'], 'fenster': ANNAHMEN['d2_fenster'], 'noetiges_tagesbudget_seiten': need,
                       'erreichbar_mit_einstellung': any(d >= need for d in DAILY_OPTIONS),
                       'urteil': (f'Mit dem höchsten Tagesbudget ({max(DAILY_OPTIONS)} Seiten) dauern {domains:,} Domains '
                                  f'{days[str(max(DAILY_OPTIONS))]} Tage – die Annahme von {ANNAHMEN["d2_wochen"]} Wochen braucht etwa '
                                  f'{need:,} Seiten am Tag.').replace(',', '.')},
        'rechenzeit_h': round(domains * m['je_domain']['prozess_cpu_ms'] / 1000 / 3600, 2),
        'datenkosten_eur': ANNAHMEN['datenkosten_eur'],
        'kontakte': 'nicht hochrechenbar: die Fundquote der Attrappe ist erfunden; echte Quote erst aus Stichprobe und Referenzliste (E3)',
        'quelle_annahmen': ANNAHMEN['quelle'],
    }


def compare(base, cur):
    def ratio(a, b):
        return round(b / a, 3) if a else None
    keys = (('gesamt_s_median', 'Gesamtlaufzeit'), ('prozess_cpu_s_median', 'Prozess-CPU'), ('netzabrufe', 'Netzabrufe'),
            ('gepruefte_kontakte', 'Geprüfte Kontakte'))
    return {label: {'vorher': base[k], 'nachher': cur[k], 'faktor': ratio(base[k], cur[k])} for k, label in keys}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--domains', type=int, default=1000)
    ap.add_argument('--parallel', type=int, default=1, choices=(1, 2, 3))
    ap.add_argument('--wiederholungen', type=int, default=3)
    ap.add_argument('--label', default='messung')
    ap.add_argument('--out', default='')
    ap.add_argument('--vergleich', default='', help='Datei einer früheren Messung (Baseline) zum Vergleich')
    a = ap.parse_args(argv)
    if not 10 <= a.domains <= 1000:
        ap.error('--domains: 10 bis 1000 (Größe der Attrappe)')
    m = measure(a.domains, a.parallel, a.wiederholungen, a.label)
    report = {'version': __version__, 'python': platform.python_version(), 'system': f'{platform.system()} {platform.machine()}',
              'cpu': platform.processor() or platform.machine(), 'messung': m, 'hochrechnung': projection(m)}
    if a.vergleich:
        base = json.loads(Path(a.vergleich).read_text(encoding='utf-8'))
        report['baseline'] = base.get('baseline') or base['messung']
        report['vergleich'] = compare(report['baseline'], m)
    text = json.dumps(report, indent=1, ensure_ascii=False) + '\n'
    if a.out:
        Path(a.out).write_text(text, encoding='utf-8')
    print(text)


if __name__ == '__main__':
    main()
