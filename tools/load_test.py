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

Proxy-Probe (AP14, R6.4) gegen einen laufenden EIGENEN Server hinter dem TLS-Proxy – ohne Anmeldung, ohne Schreibzugriff:
  python tools/load_test.py --ziel https://staging.example.org --nur-eigener-server [--ca staging-ca.pem] [--clients 8]
``--clients`` Verbindungen derselben Client-IP rufen so schnell wie möglich ``--pfad`` (Vorgabe /healthz) ab; gezählt werden
Status (429 = Rate-Limit des Proxys, alles andere hat der Dienst beantwortet), Antwortzeiten und angenommene Anfragen je Sekunde. Ein Ziel außer
127.0.0.1/localhost verlangt ``--nur-eigener-server`` – nur gegen Server laufen lassen, die man selbst betreibt. Das Limit
„je Client“ zeigt sich, wenn die Probe gleichzeitig von zwei Rechnern (zwei IPs) läuft: Jede IP bekommt ihr eigenes Budget.
Die TLS-Prüfung bleibt immer an; ein eigenes Staging-Zertifikat wird mit ``--ca`` vertraut.
"""
from __future__ import annotations

import argparse
import contextlib
import http.client
import ipaddress
import json
import os
import platform
import random
import socket
import ssl
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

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


def check_target(url, own_server):
    """Ziel der Proxy-Probe prüfen: http(s), ohne Pfad; außer Loopback nur mit ausdrücklicher Bestätigung."""
    parts = urlsplit(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname or parts.path not in ('', '/') or parts.query:
        raise SystemExit('--ziel: nur Schema und Host, z. B. https://staging.example.org')
    try:
        loopback = ipaddress.ip_address(parts.hostname).is_loopback
    except ValueError:
        loopback = parts.hostname == 'localhost'
    if not loopback and not own_server:
        raise SystemExit(f'Ziel {parts.hostname} ist nicht 127.0.0.1: nur gegen den eigenen Server, mit --nur-eigener-server bestätigen.')
    return parts


def probe(parts, path, clients, seconds, cafile=None):
    """Proxy-Probe: ``clients`` Verbindungen rufen ``path`` bis zum Ende der Laufzeit ab. Gibt die Messwerte zurück."""
    context = ssl.create_default_context(cafile=cafile) if parts.scheme == 'https' else None
    samples, until = [], time.monotonic() + seconds

    def run():
        conn = None
        while time.monotonic() < until:
            if conn is None:
                conn = (http.client.HTTPSConnection(parts.hostname, parts.port, timeout=15, context=context) if context
                        else http.client.HTTPConnection(parts.hostname, parts.port, timeout=15))
            t0 = time.perf_counter()
            try:
                conn.request('GET', path)
                res = conn.getresponse()
                res.read()
                status = res.status
                if res.getheader('Connection', '').lower() == 'close':
                    conn.close()
                    conn = None
            except (OSError, http.client.HTTPException):
                status, conn = 0, None
            samples.append((time.monotonic(), status, (time.perf_counter() - t0) * 1000))

    threads = [threading.Thread(target=run) for _ in range(clients)]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    start = min((s[0] for s in samples), default=0)
    codes, per_second = {}, {}
    for t, status, _ms in samples:
        codes[str(status)] = codes.get(str(status), 0) + 1
        if status not in (0, 429):  # vom Proxy durchgelassen (Antwort des Dienstes, auch 4xx)
            per_second[int(t - start)] = per_second.get(int(t - start), 0) + 1
    ms = [s[2] for s in samples]
    full = [per_second.get(i, 0) for i in range(int(seconds))]
    return {'anfragen': len(samples), 'status': dict(sorted(codes.items())), 'je_sekunde_gesamt': round(len(samples) / seconds, 1),
            'durchgelassen': sum(per_second.values()), 'durchgelassen_je_sekunde_median': statistics.median(full) if full else 0,
            'abgewiesen_rate_limit_429': codes.get('429', 0), 'fehler_ohne_antwort': codes.get('0', 0),
            'ms_median': round(statistics.median(ms), 1) if ms else None, 'ms_p95': pct(ms, 95), 'ms_max': pct(ms, 100)}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--orgs', type=int, default=3)
    ap.add_argument('--clients', type=int, default=4, help='gleichzeitige Nutzer je Organisation')
    ap.add_argument('--sekunden', type=float, default=20)
    ap.add_argument('--ohne-laut', action='store_true', help='Vergleichslauf ohne die laute Organisation')
    ap.add_argument('--out', help='Ergebnis als JSON speichern')
    ap.add_argument('--ziel', help='Proxy-Probe gegen diesen eigenen Server (z. B. https://staging.example.org) statt eigenem Testserver')
    ap.add_argument('--nur-eigener-server', action='store_true', help='bestätigt: das Ziel ist ein eigener Server (nötig außer 127.0.0.1)')
    ap.add_argument('--pfad', default='/healthz', help='abgerufener Pfad der Proxy-Probe (nur GET)')
    ap.add_argument('--ca', help='CA-Datei für das TLS-Zertifikat des Staging-Servers (Prüfung bleibt an)')
    args = ap.parse_args(argv)
    if args.ziel:
        parts = check_target(args.ziel, args.nur_eigener_server)
        if not args.pfad.startswith('/'):
            raise SystemExit('--pfad muss mit / beginnen.')
        result = {'werkzeug': 'tools/load_test.py --ziel', 'version': __version__, 'gemessen_am': time.strftime('%Y-%m-%d'),
                  'ziel': f'{parts.scheme}://{parts.hostname}' + (f':{parts.port}' if parts.port else '') + args.pfad,
                  'umgebung': {'python': platform.python_version(), 'system': f'{platform.system()} {platform.release()}',
                               'hinweis': 'Alle Verbindungen von einer Client-IP; Werte gelten nur für dieses Ziel und dieses Netz.'},
                  'profil': {'verbindungen': args.clients, 'sekunden': args.sekunden},
                  'ergebnis': probe(parts, args.pfad, args.clients, args.sekunden, args.ca)}
        text = json.dumps(result, ensure_ascii=False, indent=1)
        print(text)
        if args.out:
            Path(args.out).write_text(text + '\n', encoding='utf-8')
        return 0 if result['ergebnis']['anfragen'] else 1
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
