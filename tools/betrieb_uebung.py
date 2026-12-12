"""Betriebsübung mit Protokoll (2.0.0-dev88, AP15: R6.8, R7.1, R7.4, F12).

Spielt mit einer **erfundenen** Installation in einem temporären Ordner drei Fälle durch und schreibt ein Protokoll:

A. Restore auf leerem System: Sicherung (verschlüsselt, signiert, geprüft), Anker extern ablegen, Satz an einen zweiten Ort
   kopieren, Server „verloren“ (Datenordner gelöscht), Schlüsselordner zurücklegen, ``gesamt-wiederherstellen`` in einen leeren
   Ordner, dann Anmeldung und Datenabruf über den Mehrmandanten-Server, Zeilenzahlen gegen das Manifest, Kette gegen den Anker.
B. Alarmkette: Webhook-Empfänger auf 127.0.0.1; ausbleibende Sicherung → Alarm, nach Sicherung und Anker → Entwarnung,
   gekürztes Protokoll → Alarm „anker“, Probemeldung ``alarm-test``.
C. Rollback nach missglücktem Update: Sicherung vor dem Update, eine Organisation danach auf unbekanntem Schema → ``/readyz``
   nicht bereit und Alarm; Organisation aus dem Satz vor dem Update zurückspielen → bereit und Entwarnung.

Alle Befehle laufen über ``sales_tool.betreiber`` wie auf dem Server. Keine Abrufe nach außen, keine echten Daten.

    python tools/betrieb_uebung.py --md docs/uebungen/AP15_BETRIEBSUEBUNG.md --json docs/bench/ap15-uebung.json
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
import platform
import secrets
import shutil
import sqlite3
import sys
import tempfile
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sales_tool import __version__, accounts, auth, backup_crypto, betreiber, ops, schluessel, tenancy  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.multi_server import make_multi_handler  # noqa: E402

PW = 'Uebungs-Passphrase-2026'
SET_PW = 'Sicherungs-Passphrase-Uebung-2026'
TOKEN = secrets.token_hex(8)  # je Lauf neu; darf in keinem Protokoll auftauchen


class Receiver:
    """Webhook-Empfänger auf 127.0.0.1 (steht für den Alarmdienst des Betreibers)."""

    def __init__(self):
        self.messages = []
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self):  # noqa: N802
                n = int(self.headers.get('Content-Length') or 0)
                outer.messages.append({'path': self.path, 'body': json.loads(self.rfile.read(n) or b'{}')})
                self.send_response(204)
                self.end_headers()

            def log_message(self, *a):
                pass

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), H)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f'http://127.0.0.1:{self.server.server_port}/hook/{TOKEN}'

    def close(self):
        self.server.shutdown()
        self.server.server_close()


def betreiber_cli(root, *args, env=None):
    """Betreiber-Befehl wie auf dem Server; Rückgabe (Rückgabewert, JSON-Ausgabe)."""
    buf = io.StringIO()
    old = {k: os.environ.get(k) for k in (env or {})}
    os.environ.update(env or {})
    try:
        with contextlib.redirect_stdout(buf):
            code = betreiber.main(['--root', str(root), *args])
    finally:
        for k, v in old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    text = buf.getvalue()
    try:
        return code, json.loads(text)
    except json.JSONDecodeError:
        return code, text.strip()


def build_installation(root):
    d = tenancy.Directory(root)
    for slug, name, firms in (('nord', 'Nord Fiktiv', ('Alpha Fiktiv GmbH', 'Beta Beispiel KG')), ('sued', 'Süd Fiktiv', ('Gamma Demo AG',))):
        org = d.create(slug, name, actor='betreiber:uebung')
        with connect(org['db_path']) as conn:
            for f in firms:
                conn.execute("INSERT INTO leads(company, stage, website) VALUES (?, 'qualifiziert', ?)", (f, f'https://{f.split()[0].lower()}.example'))
            conn.commit()
    for user, org in (('erika', 'nord'), ('toni', 'sued')):
        accounts.create_account(d, user, PW, user.title() + ' Fiktiv', actor='betreiber:uebung')
        accounts.set_membership(d, user, org, 'vertrieb', actor='betreiber:uebung')
    return d


def check_restored_workspace(root, user):
    import csv
    import io
    d = tenancy.Directory(root)
    auth._FAILS.clear()
    server = ThreadingHTTPServer(('127.0.0.1', 0), make_multi_handler(d))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_port}'
    try:
        with urllib.request.urlopen(base + '/readyz', timeout=10) as r:
            ready = r.status
        req = urllib.request.Request(base + '/api/zentral/login', method='POST', headers={'Content-Type': 'application/json'},
                                     data=json.dumps({'username': user, 'password': PW}).encode())
        with urllib.request.urlopen(req, timeout=10) as r:
            cookie = '; '.join(c.split(';', 1)[0] for c in r.headers.get_all('Set-Cookie') or [])
        def read_json(path):
            req = urllib.request.Request(base + path, headers={'Cookie': cookie})
            with urllib.request.urlopen(req, timeout=10) as response:
                return json.load(response)

        data = read_json('/api/leads')
        items = data if isinstance(data, list) else data.get('items') or data.get('leads') or []
        # „example“ trifft die Test-Websites beider Organisationen. Die Sitzung bestimmt den sichtbaren Bestand.
        search = read_json('/api/suche?q=example')
        hits = [hit for group in search['groups'] if group['key'] == 'firmen' for hit in group['items']]
        details = [read_json(f"/api/leads/{hit['lead_id']}/file")['lead']['company'] for hit in hits]
        export = urllib.request.Request(base + '/api/research-center/export.csv', headers={'Cookie': cookie})
        with urllib.request.urlopen(export, timeout=10) as r:
            table = csv.DictReader(io.StringIO(r.read().decode('utf-8-sig')), delimiter=';')
            exported = sorted(row['Firma'] for row in table)
        return {'ready': ready, 'firms': sorted(x['company'] for x in items), 'export': exported,
                'search': sorted(hit['title'] for hit in hits), 'details': sorted(details)}
    finally:
        server.shutdown()
        server.server_close()


def rows(db_path, table):
    with contextlib.closing(sqlite3.connect(db_path)) as c:
        return c.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0]


class Protocol:
    def __init__(self):
        self.steps, self.t0 = [], time.monotonic()

    def step(self, case, what, ok, detail=''):
        self.steps.append({'fall': case, 'schritt': what, 'ok': bool(ok), 'detail': str(detail)[:300],
                           's': round(time.monotonic() - self.t0, 2)})
        if not ok:
            print(f'NICHT BESTANDEN: {case} – {what}: {detail}', file=sys.stderr)
        return ok


def case_a(base, p):
    root, anchors, second = base / 'srv' / 'signaldesk', base / 'anker', base / 'zweiter-ort'
    build_installation(root)
    env = {'SIGNALDESK_SICHERUNG_PASSWORT': SET_PW}
    # Reihenfolge wie in signaldesk-sicherung.service: Anker VOR der Sicherung – so ist er ein Präfix des Satzes
    code, out = betreiber_cli(root, 'anker-ablegen', '--nach', str(anchors))
    p.step('A', 'Protokoll-Anker extern ablegen (vor der Sicherung)', code == 0 and out['ok'], Path(out.get('datei') or '').name)
    anchor_file = Path(out['datei'])
    code, out = betreiber_cli(root, 'sichern', '--verschluesselt', '--pruefen', '--ziel', str(base / 'sicherungen'), env=env)
    p.step('A', 'Sicherung verschlüsselt anlegen und Wiederherstellungstest', code == 0 and out['pruefung']['ok'], f"Satz {out.get('name')}")
    name = out['name']
    manifest = json.loads((base / 'sicherungen' / name / 'manifest.json').read_text(encoding='utf-8'))
    code, out = betreiber_cli(root, 'sicherung-kopieren', name, '--ziel', str(base / 'sicherungen'), '--nach', str(second))
    p.step('A', 'Satz an zweiten Ort kopieren, Prüfsummen nachgerechnet', code == 0, f'{name} → zweiter Ort')
    # Server verloren: Datenordner und lokale Sicherungen weg; Schlüsselordner liegt verwahrt außerhalb
    kept_keys = base / 'verwahrt.schluessel'
    shutil.copytree(schluessel.key_dir(root), kept_keys)
    shutil.rmtree(root.parent)
    shutil.rmtree(base / 'sicherungen')
    p.step('A', 'Ausfall simuliert: Datenordner, Schlüsselordner und lokale Sicherungen gelöscht', not root.exists())
    new_root = base / 'ersatz' / 'signaldesk'
    new_root.parent.mkdir(parents=True)
    shutil.copytree(kept_keys, schluessel.key_dir(new_root))
    t = time.monotonic()
    code, out = betreiber_cli(new_root, 'gesamt-wiederherstellen', str(second / name), '--ja', env=env)
    p.step('A', 'gesamt-wiederherstellen in leeren Ordner (Signatur, Prüfsummen, Zeilenzahlen, Migration)',
           code == 0 and sorted(out.get('organizations') or []) == ['nord', 'sued'], f'{time.monotonic() - t:.2f} s')
    d = tenancy.Directory(new_root)
    want = {f['slug']: f['rows'].get('leads') for f in manifest['files'] if f.get('slug')}
    got = {o['slug']: rows(o['db_path'], 'leads') for o in d.list(include_archived=True)}
    p.step('A', 'Zeilenzahlen der Firmen gleich dem Manifest', got == want, json.dumps(got))
    for user, org, expected in (('erika', 'Nord', ['Alpha Fiktiv GmbH', 'Beta Beispiel KG']), ('toni', 'Süd', ['Gamma Demo AG'])):
        workspace = check_restored_workspace(new_root, user)
        p.step('A', f'{org}: Anmeldung und eigene Firmenliste nach Restore', workspace['ready'] == 200 and workspace['firms'] == expected,
               f"/readyz {workspace['ready']}, {len(workspace['firms'])} Firmen sichtbar")
        p.step('A', f'{org}: Gleiche Suche findet nur eigene Firmen', workspace['search'] == expected)
        p.step('A', f'{org}: Aus Treffern geöffnete Firmenakten zeigen den eigenen Bestand', workspace['details'] == expected)
        p.step('A', f'{org}: Rechercheexport enthält ausschließlich die eigenen Firmen', workspace['export'] == expected,
               f"{len(workspace['export'])} Firmen im CSV")
    code, out = betreiber_cli(new_root, 'protokoll-pruefen', '--anker', str(anchor_file))
    p.step('A', 'Wiederhergestelltes Verwaltungsprotokoll gegen den externen Anker von vor der Sicherung geprüft',
           code == 0 and out['anchor_ok'], f"{out.get('events')} Einträge")
    return new_root, anchors


def case_b(base, p):
    root, anchors, sets = base / 'b' / 'signaldesk', base / 'b-anker', base / 'b-sicherungen'
    build_installation(root)
    rec = Receiver()
    env = {'SIGNALDESK_ALARM_WEBHOOK': rec.url}
    try:
        code, out = betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), '--anker-ziel', str(anchors), env=env)
        names = sorted(x['name'] for x in out['probleme'])
        p.step('B', 'Ohne Sicherung und Anker: Alarm, Rückgabewert 1', code == 1 and names == ['anker', 'sicherung'], ', '.join(names))
        p.step('B', 'Webhook hat den Alarm erhalten', len(rec.messages) == 1 and rec.messages[0]['body']['status'] == 'alarm')
        code, _ = betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), '--anker-ziel', str(anchors), env=env)
        p.step('B', 'Gleicher Alarm 15 min später: nicht erneut gemeldet (erst nach 24 h)', code == 1 and len(rec.messages) == 1)
        betreiber_cli(root, 'sichern', '--pruefen', '--ziel', str(sets))
        betreiber_cli(root, 'anker-ablegen', '--nach', str(anchors))
        code, _ = betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), '--anker-ziel', str(anchors), env=env)
        p.step('B', 'Nach Sicherung und Anker: Entwarnung gemeldet, Rückgabewert 0',
               code == 0 and len(rec.messages) == 2 and rec.messages[1]['body']['status'] == 'entwarnung')
        with contextlib.closing(sqlite3.connect(root / 'organisationen.sqlite3')) as c:  # jemand kürzt das Protokoll
            c.execute('DELETE FROM audit_events WHERE id=(SELECT MAX(id) FROM audit_events)')
            c.commit()
        code, out = betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), '--anker-ziel', str(anchors), env=env)
        p.step('B', 'Gekürztes Protokoll: Alarm „anker“ gemeldet', code == 1 and [x['name'] for x in out['probleme']] == ['anker']
               and rec.messages[-1]['body']['status'] == 'alarm')
        code, out = betreiber_cli(root, 'anker-ablegen', '--nach', str(anchors))
        p.step('B', 'Neuer Anker über gekürztes Protokoll verweigert', code == 1 and out['datei'] is None)
        code, _ = betreiber_cli(root, 'alarm-test', '--ziel', str(sets), env=env)
        p.step('B', 'alarm-test: Probemeldung angekommen', code == 0 and rec.messages[-1]['body']['status'] == 'test')
        log = (root / 'alarme.jsonl').read_text(encoding='utf-8')
        p.step('B', 'Alarmprotokoll ohne Webhook-Token und ohne Kennungen der Organisationen',
               TOKEN not in log and 'nord' not in log and 'sued' not in log, f'{len(log.splitlines())} Zeilen')
        bodies = json.dumps([m['body'] for m in rec.messages], ensure_ascii=False)
        p.step('B', 'Meldungen ohne Kennungen der Organisationen und ohne Personendaten', 'nord' not in bodies and 'erika' not in bodies)
    finally:
        rec.close()
    return len(rec.messages)


def case_c(base, p):
    root, sets = base / 'c' / 'signaldesk', base / 'c-sicherungen'
    d = build_installation(root)
    rec = Receiver()
    env = {'SIGNALDESK_ALARM_WEBHOOK': rec.url}
    try:
        code, out = betreiber_cli(root, 'sichern', '--pruefen', '--ziel', str(sets))
        before = out['name']
        p.step('C', 'Vor dem Update: Sicherung mit Wiederherstellungstest', code == 0 and out['pruefung']['ok'], before)
        betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), env=env)  # Ausgangszustand ok
        with connect(d.path_for('sued')) as conn:  # „Update“ schreibt Daten und hinterlässt ein Schema, das der Code nicht kennt
            conn.execute("INSERT INTO leads(company, stage) VALUES ('Nach Update Fiktiv GmbH', 'recherche')")
            conn.execute(f'PRAGMA user_version={ops._schema_version() + 1}')
            conn.commit()
        code, out = betreiber_cli(root, 'zustand', '--ziel', str(sets))
        p.step('C', 'Missglücktes Update: Zustand „nicht_bereit“', code == 1 and out['status'] == 'nicht_bereit')
        code, out = betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), env=env)
        p.step('C', 'Alarm „organisationen“ beim Webhook', code == 1 and rec.messages and rec.messages[-1]['body']['status'] == 'alarm'
               and [x['name'] for x in rec.messages[-1]['body']['probleme']] == ['organisationen'])
        code, out = betreiber_cli(root, 'zurueckspielen', before, 'sued', '--ziel', str(sets), '--ja')
        p.step('C', 'Rollback: Organisation aus dem Satz vor dem Update zurückgespielt (aktueller Stand vorher gesichert)', code == 0,
               str(out)[:160] if code else 'zurückgespielt')
        with connect(d.path_for('sued')) as conn:
            firms = sorted(r[0] for r in conn.execute('SELECT company FROM leads'))
        p.step('C', 'Stand vor dem Update wieder da', firms == ['Gamma Demo AG'], ', '.join(firms))
        code, out = betreiber_cli(root, 'zustand', '--ziel', str(sets))
        p.step('C', 'Zustand wieder „bereit“', code == 0 and out['status'] == 'bereit')
        code, _ = betreiber_cli(root, 'ueberwachen', '--ziel', str(sets), env=env)
        p.step('C', 'Entwarnung beim Webhook', code == 0 and rec.messages[-1]['body']['status'] == 'entwarnung')
    finally:
        rec.close()


def markdown(result):
    lines = [f"# Betriebsübung AP15 – Protokoll ({result['datum']})", '',
             'Erzeugt von `python tools/betrieb_uebung.py`. Erfundene Installation in einem temporären Ordner, keine echten Daten, '
             'keine Abrufe nach außen. Webhook-Empfänger auf 127.0.0.1 steht für den Alarmdienst des Betreibers.', '',
             f"- SignalDesk {result['version']}, Python {result['python']}, {result['system']}",
             f"- Ergebnis: **{'bestanden' if result['ok'] else 'NICHT bestanden'}** ({result['bestanden']} von {result['schritte']} Schritten)",
             f"- Dauer gesamt: {result['dauer_s']} s", '',
             '| Fall | Schritt | Ergebnis | Angabe | nach s |', '|---|---|---|---|---|']
    names = {'A': 'A Restore auf leerem System', 'B': 'B Alarmkette', 'C': 'C Rollback nach Update'}
    for s in result['protokoll']:
        lines.append(f"| {names[s['fall']]} | {s['schritt']} | {'ok' if s['ok'] else '**fehlgeschlagen**'} | {s['detail'].replace('|', '/')} | {s['s']} |")
    lines += ['', '**Nicht Teil dieser Übung:** echter Server, echter Speicher am zweiten Ort, echter Alarmdienst hinter dem Webhook, '
              'Rollback eines Releases auf den Code der Vorversion. Die Übung auf dem Staging-Server steht in '
              '`docs/INCIDENT_UND_ROLLBACK.md` (Abschnitt Übungen) und ist offen (E6).', '']
    return '\n'.join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--md', help='Protokoll als Markdown schreiben')
    ap.add_argument('--json', help='Protokoll als JSON schreiben')
    args = ap.parse_args(argv)
    if not backup_crypto.available():
        print('Die Übung braucht das Paket cryptography (Variante „team“, wie auf dem Server).', file=sys.stderr)
        return 2
    p = Protocol()
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        case_a(base, p)
        case_b(base, p)
        case_c(base, p)
    result = {'format': 'signaldesk-betriebsuebung-1', 'datum': time.strftime('%Y-%m-%d'), 'version': __version__,
              'python': platform.python_version(), 'system': f'{platform.system()} {platform.machine()}',
              'ok': all(s['ok'] for s in p.steps), 'schritte': len(p.steps), 'bestanden': sum(s['ok'] for s in p.steps),
              'dauer_s': round(time.monotonic() - p.t0, 1), 'protokoll': p.steps}
    if args.md:
        Path(args.md).parent.mkdir(parents=True, exist_ok=True)
        Path(args.md).write_text(markdown(result), encoding='utf-8')
    if args.json:
        Path(args.json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.json).write_text(json.dumps(result, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    print(json.dumps({k: v for k, v in result.items() if k != 'protokoll'}, ensure_ascii=False))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    sys.exit(main())
