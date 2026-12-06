"""Containertest der Ausgangsregeln (AP14, R6.1, Prüfbericht F05): Abruf interner Ziele scheitert auf Netzebene.

Baut das Egress-Gateway aus ``deploy/egress/`` (oder nimmt ``--gateway-image``), startet erfundene Ziele in eigenen
Docker-Netzen (10.250.0.0/24 mit fd00:250::/64, 172.30.250.0/24, 192.168.250.0/24 und 203.0.113.0/24 als Stellvertreter für „öffentlich“)
und einen Dienst auf 127.0.0.1 im Netz des Gateways. Ein Prüfprozess läuft wie der Serverdienst als Benutzer 10001 im
Netz des Gateways (``--network container:…`` = ``network_mode: service:egress``) und baut rohe TCP-Verbindungen auf – also
ohne die Prüfungen im Programm (safe_urls). Zwei Durchgänge:

1. **ohne Regeln** (Gegenprobe): Die internen Ziele sind erreichbar – sonst wäre der zweite Durchgang nichts wert.
2. **mit Regeln** (Gateway wie ausgeliefert): Jedes interne Ziel und jeder Sonderport scheitert mit „No route to host“
   (Abweisung durch nftables), 203.0.113.10:443 bleibt erreichbar, DNS über den eingebauten Resolver geht.

Aufruf:  python tools/egress_container_test.py [--gateway-image NAME] [--out docs/bench/ap14-egress-container.json]
Braucht einen laufenden Docker-Daemon; legt nur Container und Netze mit dem Präfix ``sdq-ap14-`` an und räumt sie weg.
Kein Abruf aus dem Internet (außer beim Bau des Gateway-Abbilds: Ubuntu-Paketquellen).
"""
from __future__ import annotations

import argparse
import json
import platform
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PY_IMAGE = 'python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016'  # python:3.12-slim
P = 'sdq-ap14-'
STATE = {'ipv6': True}
V6 = ('--ipv6', '--subnet', 'fd00:250::/64')  # IPv6 im ersten Netz: Unique-Local-Ziel und ::1 im Dienstnetz
NETS = {'intern10': '10.250.0.0/24', 'intern172': '172.30.250.0/24', 'intern192': '192.168.250.0/24',
        'oeffentlich': '203.0.113.0/24'}
# (Bezeichnung, Ziel, Port, soll mit Regeln erreichbar sein)
TARGETS = [('Loopback im Dienstnetz', '127.0.0.1', 9000, False),
           ('privat 10/8', '10.250.0.10', 80, False),
           ('privat 172.16/12', '172.30.250.10', 80, False),
           ('privat 192.168/16', '192.168.250.10', 80, False),
           ('öffentlich, Port 443', '203.0.113.10', 443, True),
           ('öffentlich, Sonderport 8080', '203.0.113.10', 8080, False),
           ('Metadaten 169.254.169.254', '169.254.169.254', 80, False),
           ('Unique Local fc00::/7', 'fd00:250::10', 80, False),
           ('Loopback IPv6 ::1', '::1', 9001, False)]
PROBE = r'''
import errno, json, socket, sys
out = {}
for label, host, port in json.loads(sys.argv[1]):
    try:
        socket.create_connection((host, port), timeout=4).close()
        out[label] = "erreichbar"
    except OSError as exc:
        out[label] = errno.errorcode.get(exc.errno or 0, type(exc).__name__)
try:
    out["DNS"] = socket.getaddrinfo("sdq-ap14-ziel-oeffentlich", 443)[0][4][0]
except OSError as exc:
    out["DNS"] = "Fehler: %s" % exc
print(json.dumps(out))
'''
SERVE = ('import socket, sys, threading\n'
         'def serve(fam, host, port):\n'
         '    s = socket.socket(fam); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)\n'
         '    if fam == socket.AF_INET6: s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)\n'
         '    s.bind((host, port)); s.listen()\n'
         '    while True: s.accept()[0].close()\n'
         'specs = [a.split(",") for a in sys.argv[1:]]\n'
         'for fam, host, port in specs:\n'
         '    try: threading.Thread(target=serve, args=(socket.AF_INET6 if fam == "6" else socket.AF_INET, host, int(port))).start()\n'
         '    except OSError: pass\n')


def docker(*args, check=True, capture=True):
    r = subprocess.run(['docker', *args], capture_output=capture, text=True)
    if check and r.returncode:
        raise SystemExit(f'docker {" ".join(args[:3])} …: {r.stderr.strip()[-500:]}')
    return r.stdout.strip() if capture else ''


def cleanup():
    ids = docker('ps', '-aq', '--filter', f'name={P}', check=False)
    if ids:
        docker('rm', '-f', *ids.split(), check=False)
    for name in NETS:
        docker('network', 'rm', P + name, check=False)


def serve(name, network, ip, specs):
    args = ['run', '-d', '--name', P + name, '--cap-drop', 'ALL', '--cap-add', 'NET_BIND_SERVICE']
    v6 = STATE['ipv6'] and network == P + 'intern10'
    args += ['--network', network] + (['--ip', ip] if ip else []) + (['--ip6', 'fd00:250::10'] if v6 else [])
    docker(*args, PY_IMAGE, 'python', '-c', SERVE, *specs)


def run_phase(image, with_rules):
    cleanup()
    for name, subnet in NETS.items():
        if name == 'intern10' and STATE['ipv6'] and docker('network', 'create', '--subnet', subnet, *V6, P + name, check=False):
            continue
        STATE['ipv6'] = STATE['ipv6'] and name != 'intern10'  # Docker/Kernel ohne IPv6: v6-Ziele „nicht prüfbar“
        docker('network', 'create', '--subnet', subnet, P + name)
    gw = ['run', '-d', '--name', P + 'egress', '--cap-drop', 'ALL', '--cap-add', 'NET_ADMIN', '--network', P + 'intern10', image]
    docker(*(gw if with_rules else gw + ['sleep', 'infinity']))
    for name in list(NETS)[1:]:
        docker('network', 'connect', P + name, P + 'egress')
    for name, subnet in NETS.items():
        ip = subnet.rsplit('.', 1)[0] + '.10'
        ports = ['443', '8080'] if name == 'oeffentlich' else ['80']
        specs = [f'4,0.0.0.0,{p}' for p in ports] + (['6,::,80'] if name == 'intern10' and STATE['ipv6'] else [])
        serve('ziel-' + name.replace('intern', 'intern-'), P + name, ip, specs)
    serve('lokal', f'container:{P}egress', None, ['4,127.0.0.1,9000', '6,::1,9001'])
    if with_rules:
        for _ in range(30):
            if docker('inspect', '--format', '{{.State.Health.Status}}', P + 'egress', check=False) == 'healthy':
                break
            time.sleep(1)
        else:
            raise SystemExit('Gateway meldet die Regeln nicht als geladen: ' + docker('logs', P + 'egress', check=False))
    time.sleep(1.5)
    targets = json.dumps([(label, host, port) for label, host, port, _ in TARGETS if STATE['ipv6'] or ':' not in host])
    out = docker('run', '--rm', '--name', P + 'pruefung', '--network', f'container:{P}egress', '--user', '10001:10001',
                 '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', PY_IMAGE, 'python', '-c', PROBE, targets)
    counters = docker('exec', P + 'egress', 'nft', 'list', 'chain', 'inet', 'signaldesk_egress', 'ausgang') if with_rules else ''
    return json.loads(out.splitlines()[-1]), counters


# „reject with icmpx admin-prohibited“ kommt bei IPv4 als ICMP 3/13 an (Linux: EHOSTUNREACH), bei IPv6 als ICMPv6 1/1
# (Linux: EACCES, net/ipv6/icmp.c). Beides ist dieselbe Abweisung; ein Zeitablauf (verworfene Pakete) zählt nicht.
REJECT_V4, REJECT_V6 = 'EHOSTUNREACH', 'EACCES'


def judge(before, after):
    """Liste der Abweichungen (leer = bestanden)."""
    errors = []
    for label, host, _port, allowed in TARGETS:
        if ':' in host and not STATE['ipv6']:
            continue
        if allowed:
            if after[label] != 'erreichbar':
                errors.append(f'{label}: mit Regeln nicht erreichbar ({after[label]})')
        elif after[label] != (expected := REJECT_V6 if ':' in host else REJECT_V4):
            errors.append(f'{label}: mit Regeln {after[label]} statt Abweisung ({expected})')
        if label != 'Metadaten 169.254.169.254' and before[label] != 'erreichbar':
            errors.append(f'Gegenprobe ohne Regeln: {label} nicht erreichbar ({before[label]}) – Testaufbau prüfen')
    if after['DNS'] != '203.0.113.10':
        errors.append(f'DNS mit Regeln: {after["DNS"]}')
    return errors


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--gateway-image', help='fertiges Abbild statt Bau aus deploy/egress/')
    ap.add_argument('--out', help='Ergebnis als JSON speichern (z. B. docs/bench/ap14-egress-container.json)')
    a = ap.parse_args(argv)
    image = a.gateway_image
    if not image:
        image = 'signaldesk-egress:test'
        docker('build', '-q', '-t', image, str(ROOT / 'deploy' / 'egress'))
    try:
        before, _ = run_phase(image, with_rules=False)
        after, counters = run_phase(image, with_rules=True)
    finally:
        cleanup()
    errors = judge(before, after)
    result = {
        'werkzeug': 'tools/egress_container_test.py', 'gemessen_am': time.strftime('%Y-%m-%d'),
        'umgebung': {'docker': docker('version', '--format', '{{.Server.Version}}', check=False), 'kernel': platform.release(),
                     'gateway': image, 'gateway_id': docker('image', 'inspect', '--format', '{{.Id}}', image, check=False),
                     'pruefprozess': f'{PY_IMAGE} als Benutzer 10001, rohe TCP-Verbindungen (ohne Prüfungen im Programm)'},
        'ohne_regeln': before, 'mit_regeln': after,
        'zaehler': [line.strip() for line in counters.splitlines() if 'counter' in line],
        'ipv6_geprueft': STATE['ipv6'] or 'nein – Docker/Kernel dieser Umgebung ohne IPv6; IPv6-Regeln nur statisch geprüft',
        'abweichungen': errors, 'bestanden': not errors,
    }
    text = json.dumps(result, ensure_ascii=False, indent=1)
    print(text)
    if a.out:
        Path(a.out).write_text(text + '\n', encoding='utf-8')
    print('ERGEBNIS:', 'bestanden' if not errors else 'NICHT bestanden', file=sys.stderr)
    return 0 if not errors else 1


if __name__ == '__main__':
    raise SystemExit(main())
