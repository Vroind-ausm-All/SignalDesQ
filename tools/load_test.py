"""Lasttest für den Server für mehrere Organisationen (R6.6, AP13, 2.0.0-dev82) – nur lokal, nur 127.0.0.1.

Startet in einem temporären Ordner einen Server mit ``--orgs`` erfundenen Organisationen und lässt je Organisation
``--clients`` Nutzer gleichzeitig arbeiten (Profil unten). Eine Organisation („laut“) überschreitet absichtlich ihre
Kontingente für Import und Aufträge. Gemessen wird, ob die anderen davon etwas merken: Antwortzeiten (Median, 95. Perzentil,
Maximum), Durchsatz und Fehler je Organisation.

Profil je Nutzer (Schleife bis zum Ende der Laufzeit):
  60 % GET /api/leads · 15 % POST /api/leads (neue Firma) · 15 % GET /api/stats · 10 % Upload 256 KB (OpenStreetMap-Upload;
  der Inhalt ist kein echter Auszug, der Einleseauftrag scheitert daran im Hintergrund)
Die laute Organisation lädt stattdessen je Schleife 1 MB hoch und legt einen Firmen-Bericht an (Auftrag). Alle Organisationen
stehen im Offline-Modus: Aufträge bleiben wartend, nichts wird aus dem Internet abgerufen.

Aufruf:  python tools/load_test.py [--orgs 3] [--clients 4] [--sekunden 20] [--out docs/bench/ap13-lastprofil.json]
Keine echten Websites, keine Abhängigkeit außer der Standardbibliothek.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import os
import platform
import random
import socket
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sales_tool import __version__, accounts, netpolicy, tenancy  # noqa: E402
from sales_tool.model import connect  # noqa: E402

PW = 'Lange-Passphrase-7391'
LIMITS = {'kontingent_import_mb': '20', 'kontingent_auftraege': '50', 'kontingent_speicher_mb': '5120'}


class Session:
    def __init__(self, base):
        self.base, self.cookies = base, {}

    def call(self, path, method='GET', body=None, raw=None):
        headers = {'Cookie': '; '.join(f'{k}={v}' for k, v in self.cookies.items())}
        data = None
        if body is not None:
            data, headers['Content-Type'] = json.dumps(body).encode(), 'application/json'
        if raw is not None:
            data, headers['Content-Type'] = raw, 'application/octet-stream'
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers)
        try:
            res = urllib.request.urlopen(req, timeout=30)
        except urllib.error.HTTPError as exc:
            res = exc
        for c in res.headers.get_all('Set-Cookie') or []:
            name, _, rest = c.partition('=')
            self.cookies[name] = rest.split(';', 1)[0]
        res.read()
        return res.status


def setup(root, orgs):
    d = tenancy.Directory(root)
    for k, v in LIMITS.items():
        accounts.set_setting(d, k, v)
    slugs = [f'org{i}' for i in range(orgs)]
    for slug in slugs:
        db = d.create(slug, f'Fiktiv {slug}')['db_path']
        with contextlib.closing(connect(db)) as conn:
            netpolicy.set_offline(conn, True)
            conn.executemany('INSERT INTO leads(company) VALUES (?)', [(f'Fiktiv {slug} Firma {i} GmbH',) for i in range(200)])
            conn.commit()
        accounts.create_account(d, 'nutzer-' + slug, PW)
        accounts.set_membership(d, 'nutzer-' + slug, slug, 'vertrieb')
    return d, slugs


def login(base, slug):
    """Anmelden vor dem Start der Last (nacheinander) – Anmeldung und Passwort-Hash gehören nicht zum Profil."""
    s = Session(base)
    codes = (s.call('/api/zentral/login', 'POST', {'username': 'nutzer-' + slug, 'password': PW}),
             s.call('/api/zentral/enter', 'POST', {'slug': slug}))
    if codes != (200, 200):
        raise SystemExit(f'Anmeldung für {slug} gescheitert: {codes}')
    return s


def start_server(root):
    """Server als eigener Prozess (wie im Betrieb, ohne Planer), nur 127.0.0.1. Gibt (Prozess, Basisadresse) zurück."""
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', 0))
        port = probe.getsockname()[1]
    proc = subprocess.Popen([sys.executable, '-m', 'sales_tool.multi_server', '--root', str(root), '--port', str(port),
                             '--host', '127.0.0.1', '--no-scheduler', '--log-level', 'ERROR'], cwd=ROOT,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f'http://127.0.0.1:{port}'
    for _ in range(300):
        try:
            with urllib.request.urlopen(base + '/healthz', timeout=2):
                return proc, base
        except OSError:
            if proc.poll() is not None:
                raise SystemExit('Server ließ sich nicht starten.')
            time.sleep(0.1)
    proc.terminate()
    raise SystemExit('Server antwortet nicht.')


def worker(s, slug, loud, until, out, seed):
    rnd = random.Random(seed)
    small, big, n = b'x' * 256 * 1024, b'x' * 1024 * 1024, 0
    while time.monotonic() < until:
        n += 1
        if loud:
            plan = [('POST', '/api/osm/upload?filename=last.osm.pbf', None, big),
                    ('POST', '/api/reports', {'lead_ids': [rnd.randint(1, 200)]}, None)]
        else:
            r = rnd.random()
            plan = [('GET', '/api/leads', None, None) if r < .60 else
                    ('POST', '/api/leads', {'company': f'Last {slug} {seed}-{n} GmbH'}, None) if r < .75 else
                    ('GET', '/api/stats', None, None) if r < .90 else
                    ('POST', '/api/osm/upload?filename=last.osm.pbf', None, small)]
        for method, path, body, raw in plan:
            t0 = time.perf_counter()
            try:
                status = s.call(path, method, body, raw)
            except OSError:
                status = 0  # Verbindung abgebrochen (z. B. großer Upload sofort abgewiesen)
            out.append((slug, path.split('?')[0], status, (time.perf_counter() - t0) * 1000))


def pct(values, p):
    if not values:
        return None
    values = sorted(values)
    return round(values[min(len(values) - 1, int(round(p / 100 * (len(values) - 1))))], 1)


def summarize(samples, seconds, slugs, loud):
    orgs = {}
    for slug in slugs:
        rows = [r for r in samples if r[0] == slug]
        ms = [r[3] for r in rows]
        codes = {}
        for r in rows:
            codes[str(r[2])] = codes.get(str(r[2]), 0) + 1
        orgs[slug] = {'rolle': 'laut (überschreitet Kontingente)' if slug == loud else 'normal', 'anfragen': len(rows),
                      'je_sekunde': round(len(rows) / seconds, 1), 'status': dict(sorted(codes.items())),
                      'ms_median': round(statistics.median(ms), 1) if ms else None, 'ms_p95': pct(ms, 95), 'ms_max': pct(ms, 100),
                      'abgewiesen_kontingent': codes.get('429', 0) + codes.get('507', 0), 'serverfehler_5xx': sum(
                          v for k, v in codes.items() if k.startswith('5') and k != '507')}
    return orgs


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--orgs', type=int, default=3)
    ap.add_argument('--clients', type=int, default=4, help='gleichzeitige Nutzer je Organisation')
    ap.add_argument('--sekunden', type=float, default=20)
    ap.add_argument('--ohne-laut', action='store_true', help='Vergleichslauf ohne die laute Organisation')
    ap.add_argument('--out', help='Ergebnis als JSON speichern')
    args = ap.parse_args(argv)
    with tempfile.TemporaryDirectory(prefix='sdq-last-', ignore_cleanup_errors=True) as tmp:
        d, slugs = setup(Path(tmp) / 'm', args.orgs)
        loud = None if args.ohne_laut else slugs[0]
        server, base = start_server(d.root)
        samples, threads = [], []
        sessions = [(slug, c, login(base, slug)) for slug in slugs for c in range(args.clients)]
        until = time.monotonic() + args.sekunden
        for slug, c, s in sessions:
            t = threading.Thread(target=worker, args=(s, slug, slug == loud, until, samples, 1000 * slugs.index(slug) + c))
            t.start()
            threads.append(t)
        for t in threads:
            t.join()
        server.terminate()
        server.wait(timeout=30)
    result = {
        'werkzeug': 'tools/load_test.py', 'version': __version__, 'gemessen_am': time.strftime('%Y-%m-%d'),
        'umgebung': {'python': platform.python_version(), 'system': f'{platform.system()} {platform.release()}',
                     'cpu_kerne': os.cpu_count(), 'hinweis': 'Server als eigener Prozess (ohne Planer), Lastclients als Threads '
                                                              'im Messprozess, beide auf demselben Rechner über 127.0.0.1, ohne TLS-Proxy; '
                                                              'Werte gelten nur für diese Umgebung.'},
        'profil': {'organisationen': args.orgs, 'nutzer_je_organisation': args.clients, 'sekunden': args.sekunden,
                   'kontingente': LIMITS, 'laute_organisation': loud},
        'ergebnis': summarize(samples, args.sekunden, slugs, loud),
    }
    text = json.dumps(result, ensure_ascii=False, indent=1)
    print(text)
    if args.out:
        Path(args.out).write_text(text + '\n', encoding='utf-8')
    errors = sum(o['serverfehler_5xx'] for o in result['ergebnis'].values())
    return 1 if errors else 0


if __name__ == '__main__':
    sys.exit(main())
