"""AP14 (2.0.0-dev83): Lieferkette und Staging-Bausteine – R6.3 (Release-Signatur), R6.1 (Egress Default-Deny), R6.4 (Proxy).

- Release-Signatur: Ed25519 über die Bytes des ZIPs (tools/release_signatur.py), geprüft vor dem Entpacken
  (tools/install_check.py). Verändertes Paket, falsche Signatur, fremder Schlüssel oder falsche Prüfsumme → abgelehnt.
  Diese Tests brauchen ``cryptography`` (Variante „team“) und werden sonst übersprungen; in der CI prüft der Job „install“
  denselben Weg mit echter Signatur und Gegenprobe.
- Ausgangsregeln: statische Prüfung von deploy/egress/egress.nft, systemd-Einheiten und Compose-Datei. Der Containertest
  selbst (tools/egress_container_test.py) läuft im CI-Job „egress“ mit Docker.
- Proxy: Rate-Limit je Client-IP in den Beispielen, Proxy-Probe in tools/load_test.py nur gegen den eigenen Server.
Kein Netz außer 127.0.0.1 (Attrappe im Test).
"""
import argparse
import hashlib
import http.server
import ipaddress
import os
import re
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import install_check  # noqa: E402
import load_test  # noqa: E402
import release_signatur  # noqa: E402
from sales_tool import schluessel  # noqa: E402

DEPLOY = ROOT / 'deploy'
WORKFLOW = (ROOT / '.github' / 'workflows' / 'tests.yml').read_text(encoding='utf-8')
CRYPTO = schluessel.signing_available()


def job(name):
    m = re.search(rf'(?ms)^  {name}:\n(.*?)(?=^  \w[\w-]*:\n|\Z)', WORKFLOW)
    return m.group(1) if m else ''


@unittest.skipUnless(CRYPTO, 'cryptography nicht installiert – Release-Signatur prüft der CI-Job „install“')
class ReleaseSignatureTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.zip = self.dir / 'SignalDesk-9.9.9.zip'
        # Bytes mit \r\n: die Signatur gilt für die Bytes, keine Zeilenende-Umwandlung (Windows)
        self.zip.write_bytes(b'PK\x03\x04' + b'Zeile\r\n' * 5000 + os.urandom(64))
        self.zip.with_name(self.zip.name + '.sha256').write_text(
            f'{hashlib.sha256(self.zip.read_bytes()).hexdigest()}  {self.zip.name}\n', encoding='utf-8')
        self.key = os.urandom(32)
        self.pub = self.dir / 'release.pub'
        self.pub.write_text(release_signatur.pub_text(schluessel.public_from_private(self.key)), encoding='ascii')
        self.sig = release_signatur.sig_path(self.zip)
        self.sig.write_bytes(schluessel.sign_bytes(self.key, self.zip.read_bytes()))

    def test_valid_package_passes(self):
        info = release_signatur.verify(self.zip, self.pub)
        self.assertEqual(info['sha256'], hashlib.sha256(self.zip.read_bytes()).hexdigest())

    def test_tampered_package_is_rejected(self):
        data = bytearray(self.zip.read_bytes())
        data[100] ^= 1
        self.zip.write_bytes(bytes(data))
        self.zip.with_name(self.zip.name + '.sha256').unlink()  # auch ohne Prüfsummendatei: die Signatur fällt
        with self.assertRaisesRegex(release_signatur.PackageError, 'Signatur ungültig'):
            release_signatur.verify(self.zip, self.pub)

    def test_checksum_mismatch_is_rejected(self):
        self.zip.with_name(self.zip.name + '.sha256').write_text('0' * 64 + '  x.zip\n', encoding='utf-8')
        with self.assertRaisesRegex(release_signatur.PackageError, 'Prüfsumme'):
            release_signatur.verify(self.zip, self.pub)

    def test_wrong_key_missing_or_broken_signature_is_rejected(self):
        other = self.dir / 'fremd.pub'
        other.write_text(release_signatur.pub_text(schluessel.public_from_private(os.urandom(32))), encoding='ascii')
        with self.assertRaisesRegex(release_signatur.PackageError, 'Signatur ungültig'):
            release_signatur.verify(self.zip, other)
        self.sig.write_bytes(self.sig.read_bytes()[:-1])
        with self.assertRaisesRegex(release_signatur.PackageError, '64 Bytes'):
            release_signatur.verify(self.zip, self.pub)
        self.sig.unlink()
        with self.assertRaisesRegex(release_signatur.PackageError, 'Signatur fehlt'):
            release_signatur.verify(self.zip, self.pub)

    def test_install_check_verifies_before_unpacking(self):
        """Schritt 0 von install_check: gültig + Gegenprobe; manipuliert → kein Entpacken (Rückgabe 1, ZIP wird nie geöffnet)."""
        checks = []

        def ok(name, cond, detail=''):
            checks.append((name, bool(cond)))
            return cond

        a = argparse.Namespace(zip=str(self.zip), oeffentlicher_schluessel=str(self.pub), signatur=None)
        with redirect_stdout(StringIO()):
            self.assertTrue(install_check.check_package(a, self.dir, ok))
        self.assertEqual(checks, [('Prüfsumme und Signatur vor dem Entpacken', True), ('Verändertes Paket wird abgelehnt', True)])
        data = bytearray(self.zip.read_bytes())
        data[-1] ^= 1
        self.zip.write_bytes(bytes(data))
        with mock.patch.object(install_check.zipfile, 'ZipFile', side_effect=AssertionError('entpackt')), redirect_stdout(StringIO()):
            rc = install_check.main([str(self.zip), '--oeffentlicher-schluessel', str(self.pub)])
        self.assertEqual(rc, 1)

    def test_probe_signature_without_secret(self):
        with mock.patch.dict(os.environ, {release_signatur.ENV_KEY: '', 'GITHUB_OUTPUT': str(self.dir / 'out')}), \
                redirect_stdout(StringIO()) as out:
            release_signatur.main(['signieren', str(self.zip), '--probe'])
        self.assertIn('PROBESIGNATUR', out.getvalue())
        self.assertIn('KEIN Herkunftsnachweis', out.getvalue())
        self.assertIn('art=probe', (self.dir / 'out').read_text(encoding='utf-8'))
        release_signatur.verify(self.zip, self.dir / 'probe-signatur.pub')
        with self.assertRaises(release_signatur.PackageError):  # gegen den alten (echten) Schlüssel: keine Release-Signatur
            release_signatur.verify(self.zip, self.pub)

    def test_secret_must_match_checked_in_public_key(self):
        with mock.patch.dict(os.environ, {release_signatur.ENV_KEY: ''}), self.assertRaisesRegex(SystemExit, 'Produktionssignatur abgebrochen'):
            release_signatur.main(['signieren', str(self.zip)])
        secret = f'{release_signatur.PRIV_HEADER} {os.urandom(32).hex()}'
        with mock.patch.dict(os.environ, {release_signatur.ENV_KEY: secret}), \
                mock.patch.object(release_signatur, 'RELEASE_PUB', self.pub), self.assertRaisesRegex(SystemExit, 'passt nicht'):
            release_signatur.main(['signieren', str(self.zip)])
        secret = f'{release_signatur.PRIV_HEADER} {self.key.hex()}'
        with mock.patch.dict(os.environ, {release_signatur.ENV_KEY: secret, 'GITHUB_OUTPUT': ''}), \
                mock.patch.object(release_signatur, 'RELEASE_PUB', self.pub), redirect_stdout(StringIO()) as out:
            release_signatur.main(['signieren', str(self.zip)])
        self.assertIn('Release-Signatur', out.getvalue())
        release_signatur.verify(self.zip, self.pub)

    def test_key_generation_refuses_repository(self):
        with self.assertRaisesRegex(SystemExit, 'Repository'):
            release_signatur.main(['schluessel-erzeugen', '--ordner', str(ROOT / 'deploy' / 'schluessel')])
        with redirect_stdout(StringIO()):
            release_signatur.main(['schluessel-erzeugen', '--ordner', str(self.dir / 'k')])
        priv = (self.dir / 'k' / 'release-ed25519.key').read_text(encoding='ascii')
        self.assertTrue(priv.startswith(release_signatur.PRIV_HEADER))
        if os.name != 'nt':
            self.assertEqual((self.dir / 'k' / 'release-ed25519.key').stat().st_mode & 0o777, 0o600)
        with self.assertRaisesRegex(SystemExit, 'schon'):
            release_signatur.main(['schluessel-erzeugen', '--ordner', str(self.dir / 'k')])

    def test_pem_matches_cryptography(self):
        """Für die Prüfung ohne Python (openssl pkeyutl -verify -rawin) – gleiche PEM-Form wie cryptography sie schreibt."""
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
        raw = schluessel.public_from_private(self.key)
        expected = ed25519.Ed25519PublicKey.from_public_bytes(raw).public_bytes(
            serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode('ascii')
        self.assertEqual(release_signatur.pem(raw), expected)


class ReleaseSignatureCiTests(unittest.TestCase):
    def test_ci_signs_and_install_verifies_before_unpacking(self):
        install, release = job('install'), job('release')
        for name, text in (('install', install), ('release', release)):
            with self.subTest(name):
                self.assertNotIn('secrets.SIGNALDESK_RELEASE_SIGNING_KEY', text)
                self.assertIn('signieren --probe', text)
                self.assertIn('pip install --require-hashes -q -r requirements-lock-team.txt', text)
                self.assertIn('tools/release_signatur.py signieren', text)
        self.assertLess(install.index('release_signatur.py signieren'), install.index('install_check.py'))
        self.assertIn('--oeffentlicher-schluessel ${{ steps.sign.outputs.pub }}', install)
        self.assertLess(release.index('cmp a/*.zip b/*.zip'), release.index('signieren'), 'erst reproduzierbar, dann signieren')
        self.assertIn('release_signatur.py pruefen', release)
        self.assertNotRegex(WORKFLOW, r'sdq-ed25519-privat-v1 [0-9a-f]', 'kein Schlüssel im Workflow')
        # Ausgaben eines Schritts gibt es erst nach seinem Ende: im Schritt „sign“ selbst wäre steps.sign.outputs leer
        # (CI-Lauf von 2.0.0-dev83: „--oeffentlicher-schluessel: expected one argument“).
        for name, text in (('install', install), ('release', release)):
            sign_step = re.split(r'\n {6}[-#]', text.split('id: sign', 1)[1], maxsplit=1)[0]
            with self.subTest(step=name):
                self.assertNotIn('steps.sign.outputs', sign_step)

    def test_no_private_key_in_repository(self):
        pub = DEPLOY / 'release-signatur.pub'
        if pub.exists():  # erst nach dem Einchecken durch den Eigentümer
            self.assertRegex(pub.read_text(encoding='ascii'), r'^sdq-ed25519-oeffentlich-v1 [0-9a-f]{64}\n$')
        import build_release
        for rel in set(build_release.git_files()) | set(build_release.release_files()):
            self.assertFalse(rel.endswith(('.key', '.pem', '.sig')), f'Schlüssel- oder Signaturdatei im Repository: {rel}')


def _nft():
    return (DEPLOY / 'egress' / 'egress.nft').read_text(encoding='utf-8')


def _set(name):
    m = re.search(rf'set {name} \{{.*?elements = \{{(.*?)\}}', _nft(), re.S)
    return [ipaddress.ip_network(x.strip()) for x in m.group(1).split(',')]


class EgressConfigTests(unittest.TestCase):
    """R6.1: Die Ausgangsregeln sind Default-Deny für den Dienst; interne Ziele sind gesperrt, bevor ein Port erlaubt wird."""

    def test_internal_ranges_are_blocked(self):
        v4, v6 = _set('intern_v4'), _set('intern_v6')
        for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '127.0.0.0/8', '169.254.0.0/16', '100.64.0.0/10', '0.0.0.0/8'):
            with self.subTest(net):
                self.assertTrue(any(ipaddress.ip_network(net).subnet_of(n) for n in v4), net)
        for net in ('::1/128', 'fc00::/7', 'fe80::/10', '::ffff:0:0/96', '::/128'):
            with self.subTest(net):
                self.assertTrue(any(ipaddress.ip_network(net).subnet_of(n) for n in v6), net)
        for addr in ('169.254.169.254', '127.0.0.53', '10.0.0.2', '172.17.0.1', '192.168.1.1', '::1', 'fd00::1', '::ffff:10.0.0.1'):
            with self.subTest(addr):
                ip = ipaddress.ip_address(addr)
                self.assertTrue(any(ip in n for n in (v4 if ip.version == 4 else v6)), addr)
        for addr in ('203.0.113.10', '93.184.215.14', '2606:4700::1'):  # öffentlich bzw. Stellvertreter: nicht in den Sperrlisten
            ip = ipaddress.ip_address(addr)
            self.assertFalse(any(ip in n for n in (v4 if ip.version == 4 else v6)), addr)

    def test_chain_is_default_deny_and_ordered(self):
        chain = re.search(r'chain ausgang \{(.*?)\n\t\}', _nft(), re.S).group(1)
        rules = [r.split('#')[0].strip() for r in chain.strip().splitlines() if r.split('#')[0].strip()]
        self.assertEqual(rules[0], 'type filter hook output priority filter; policy accept;')
        self.assertEqual(rules[1], 'ct state established,related accept')
        self.assertEqual(rules[2], 'meta skuid != $sd_user accept')
        self.assertIn('ct original ip daddr $dns_server ct original proto-dst 53 accept', rules[3])
        self.assertTrue(rules[4].startswith('ip daddr @intern_v4') and 'reject' in rules[4])
        self.assertTrue(rules[5].startswith('ip6 daddr @intern_v6') and 'reject' in rules[5])
        self.assertEqual(rules[6], 'meta l4proto tcp tcp dport { 80, 443, 993 } accept')
        self.assertTrue(rules[7].startswith('counter reject') and 'Default-Deny' in rules[7], 'letzte Regel: alles andere abweisen')
        self.assertEqual(len(rules), 8)
        self.assertNotRegex(_nft(), r'(?m)^\s*define ', 'Werte nur per -D beim Laden')

    def test_systemd_loads_rules_before_service(self):
        egress = (DEPLOY / 'signaldesk-egress.service').read_text(encoding='utf-8')
        self.assertIn('ExecStart=/usr/sbin/nft -D sd_user=signaldesk -D dns_server=${SIGNALDESK_DNS} -f /etc/signaldesk/egress.nft', egress)
        self.assertIn('Before=signaldesk-mandanten.service', egress)
        svc = (DEPLOY / 'signaldesk-mandanten.service').read_text(encoding='utf-8')
        self.assertIn('Requires=signaldesk-egress.service', svc)
        self.assertRegex(svc, r'After=.*signaldesk-egress\.service')
        deny = re.search(r'(?m)^IPAddressDeny=(.*)$', svc).group(1).split()
        for net in ('10.0.0.0/8', '172.16.0.0/12', '192.168.0.0/16', '169.254.0.0/16', 'fc00::/7'):
            self.assertIn(net, deny)
        self.assertIn('SIGNALDESK_DNS=', (DEPLOY / 'umgebung.beispiel').read_text(encoding='utf-8'))

    def test_compose_service_has_no_own_network(self):
        text = (DEPLOY / 'docker-compose.staging.yml').read_text(encoding='utf-8')
        blocks = dict(re.findall(r'(?ms)^  (\w+):\n(.*?)(?=^  \w+:\n|\Z)', text.split('services:', 1)[1]))
        self.assertEqual(set(blocks), {'egress', 'signaldesk', 'proxy'})
        self.assertIn('cap_add: [NET_ADMIN]', blocks['egress'])
        for name in ('signaldesk', 'proxy'):
            with self.subTest(name):
                self.assertIn('network_mode: "service:egress"', blocks[name])
                self.assertNotIn('cap_add', blocks[name])
                self.assertNotIn('ports:', blocks[name])
        self.assertIn('user: "10001:10001"', blocks['signaldesk'])
        self.assertIn('cap_drop: [ALL]', blocks['signaldesk'])
        dockerfile = (DEPLOY / 'egress' / 'Dockerfile').read_text(encoding='utf-8')
        self.assertIn('ENV SD_USER=10001 DNS_SERVER=127.0.0.11', dockerfile)
        self.assertIn('--vertrauter-proxy, 127.0.0.1', blocks['signaldesk'])

    def test_images_pinned_by_digest(self):
        import egress_container_test
        images = re.findall(r'(?m)^\s*image: (\S+)', (DEPLOY / 'docker-compose.staging.yml').read_text(encoding='utf-8'))
        images += re.findall(r'(?m)^FROM (\S+)', (DEPLOY / 'egress' / 'Dockerfile').read_text(encoding='utf-8'))
        external = [i for i in images if not i.startswith('signaldesk-egress:')]  # eigenes, lokal gebautes Abbild
        self.assertEqual(len(external), 3)
        for image in external:
            self.assertRegex(image, r'^[a-z0-9./-]+@sha256:[0-9a-f]{64}$')
        self.assertIn(egress_container_test.PY_IMAGE, images, 'Containertest prüft mit demselben Abbild wie das Staging')
        self.assertRegex((DEPLOY / 'egress' / 'Dockerfile').read_text(encoding='utf-8'), r'nftables=\d[\w.~+-]+')

    def test_ci_runs_container_test(self):
        self.assertIn('python tools/egress_container_test.py', job('egress'))
        import egress_container_test
        before = {label: 'erreichbar' for label, *_ in egress_container_test.TARGETS} | {'DNS': '203.0.113.10'}
        reject = lambda host: 'EACCES' if ':' in host else 'EHOSTUNREACH'  # ICMPv6 admin-prohibited → EACCES (CI-Lauf dev83)
        after = {label: ('erreichbar' if allowed else reject(host)) for label, host, _p, allowed in egress_container_test.TARGETS}
        after['DNS'] = '203.0.113.10'
        with mock.patch.dict(egress_container_test.STATE, ipv6=True):
            self.assertEqual(egress_container_test.judge(before, after), [])
            self.assertTrue(egress_container_test.judge(before, after | {'Loopback IPv6 ::1': 'ETIMEDOUT'}), 'IPv6 verworfen zählt nicht')
            self.assertTrue(egress_container_test.judge(before, after | {'Loopback IPv6 ::1': 'erreichbar'}))
        self.assertTrue(egress_container_test.judge(before, after | {'privat 10/8': 'erreichbar'}), 'interner Treffer muss auffallen')
        self.assertTrue(egress_container_test.judge(before, after | {'privat 10/8': 'ETIMEDOUT'}), 'nur Abweisung zählt')
        self.assertTrue(egress_container_test.judge(before | {'privat 10/8': 'ETIMEDOUT'}, after), 'Gegenprobe muss erreichen')


class ProxyRateLimitTests(unittest.TestCase):
    def test_nginx_limits_per_client_ip(self):
        nginx = (DEPLOY / 'nginx.beispiel.conf').read_text(encoding='utf-8')
        self.assertRegex(nginx, r'limit_req_zone\s+\$binary_remote_addr zone=sd_je_client:\S+ rate=\d+r/s;')
        self.assertRegex(nginx, r'limit_req_zone\s+\$binary_remote_addr zone=sd_anmeldung:\S+ rate=\d+r/s;')
        self.assertIn('limit_req_status  429;', nginx)
        self.assertRegex(nginx, r'location / \{\n\s+limit_req zone=sd_je_client')
        self.assertRegex(nginx, r'location ~ \^/api/\(zentral/\(login\|code\|registrieren\)\|auth/login\) \{\n\s+limit_req zone=sd_anmeldung')

    def test_caddy_names_module_and_limits_per_ip(self):
        caddy = (DEPLOY / 'Caddyfile.beispiel').read_text(encoding='utf-8')
        self.assertIn('github.com/mholt/caddy-ratelimit', caddy)
        self.assertIn('order rate_limit before reverse_proxy', caddy)
        self.assertEqual(caddy.count('key    {remote_host}'), 2)


class _Handler(http.server.BaseHTTPRequestHandler):
    count = 0

    def do_GET(self):  # noqa: N802 – Attrappe: jede dritte Anfrage „zu viele“
        type(self).count += 1
        self.send_response(429 if type(self).count % 3 == 0 else 200)
        self.send_header('Content-Length', '0')
        self.end_headers()

    def log_message(self, *args):
        pass


class LoadProbeTests(unittest.TestCase):
    def test_target_must_be_own_server(self):
        with self.assertRaisesRegex(SystemExit, 'nur-eigener-server'):
            load_test.check_target('https://staging.example.org', False)
        self.assertEqual(load_test.check_target('https://staging.example.org', True).hostname, 'staging.example.org')
        self.assertEqual(load_test.check_target('http://127.0.0.1:8080', False).port, 8080)
        for bad in ('ftp://127.0.0.1', 'https://127.0.0.1/pfad', 'https://127.0.0.1/?a=1'):
            with self.subTest(bad), self.assertRaises(SystemExit):
                load_test.check_target(bad, True)

    def test_probe_counts_rate_limit_answers(self):
        server = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        parts = load_test.check_target(f'http://127.0.0.1:{server.server_address[1]}', False)
        res = load_test.probe(parts, '/healthz', clients=2, seconds=1.0)
        self.assertGreater(res['anfragen'], 3)
        self.assertEqual(res['status'].get('429', 0), res['abgewiesen_rate_limit_429'])
        self.assertGreater(res['abgewiesen_rate_limit_429'], 0)
        self.assertEqual(sum(res['status'].values()), res['anfragen'])


if __name__ == '__main__':
    unittest.main()
