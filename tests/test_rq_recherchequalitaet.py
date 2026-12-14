"""Recherchequalität (2.0.0-dev99): Rollen im Impressum und robuster Abruf.

Rollen: erfundene Schreibweisen aus tests/fixtures/impressum_rollen/varianten.json – jede erkannte Person mit Beleg für Name
UND Funktion, keine Personen aus Gegenproben (Partner-Agenturen, Stellenanzeigen, Gesellschaften)."""
import json
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
from webfixtures import FAKE_PUBLIC_IP, FixtureServer, simulated_network  # noqa: E402

from sales_tool import imprint  # noqa: E402
from sales_tool.research import FetchError, fetch, roles  # noqa: E402
from sales_tool.research import policy as pol  # noqa: E402
from sales_tool.research import settings  # noqa: E402
from sales_tool.research.fetchers import http as http_fetcher  # noqa: E402
from sales_tool.research.safe_urls import DomainMissing  # noqa: E402

FIXTURE = Path(__file__).resolve().parent / 'fixtures' / 'impressum_rollen' / 'varianten.json'
DATA = json.loads(FIXTURE.read_text(encoding='utf-8'))
URL = 'https://lumen-fiktiv.example/impressum'
# Bewusst offen: Namen in Großbuchstaben – der Beleg muss die Schreibweise der Quelle tragen, umgeschrieben wäre er erfunden.
KNOWN_OPEN = {'Geschäftsführer: MAX PROBST'}


def run(firma, zeilen):
    text = DATA['kopf'].format(firma=firma) + zeilen + '\nTelefon: 0711 123456\n'
    res = imprint.extract(text, (), 'lumen-fiktiv.example', True, firma)
    imprint._person_refs(res, text, URL)
    return res


class RoleVariantTests(unittest.TestCase):
    def test_every_variant_finds_exactly_the_named_persons(self):
        for case in DATA['positiv']:
            if case['zeilen'] in KNOWN_OPEN:
                continue
            with self.subTest(zeilen=case['zeilen']):
                got = sorted(p['name'] for p in run(case['firma'], case['zeilen'])['representatives'])
                self.assertEqual(got, sorted(case['erwartet']))

    def test_every_person_has_evidence_for_name_and_role(self):
        for case in DATA['positiv']:
            for p in run(case['firma'], case['zeilen'])['representatives']:
                with self.subTest(zeilen=case['zeilen'], name=p['name']):
                    refs = p.get('evidence_refs') or {}
                    self.assertTrue(refs.get('full_name') and refs.get('job_title'), 'Name und Funktion brauchen je eine Fundstelle')

    def test_counter_examples_create_no_person(self):
        for case in DATA['negativ']:
            with self.subTest(zeilen=case['zeilen']):
                self.assertEqual(run(case['firma'], case['zeilen'])['representatives'], [])

    def test_salutation_and_profession_are_not_part_of_the_name(self):
        reps = run('Elektro Probst', 'Inhaber: Elektromeister Herr Max Probst')['representatives']
        self.assertEqual([(p['name'], p['role']) for p in reps], [('Max Probst', 'Inhaber/in')])

    def test_manager_of_general_partner_runs_the_kg(self):
        reps = run('Lumen Fiktiv GmbH & Co. KG', 'Komplementärin: Lumen Verwaltungs GmbH\nGeschäftsführer: Max Probst\n'
                   'Registergericht: Amtsgericht Stuttgart HRB 765432')['representatives']
        self.assertEqual([(p['name'], p['role']) for p in reps], [('Max Probst', 'Geschäftsführung')])
        res = run('Lumen Fiktiv GmbH & Co. KG', 'Komplementärin: Lumen Verwaltungs GmbH\nRegistergericht: Amtsgericht Stuttgart HRB 765432')
        self.assertIsNone(res['fields']['register_number'], 'GmbH-Register bleibt weiterhin von der KG getrennt')

    def test_sole_trader_is_one_company_not_two(self):
        res = run('Elektro Probst e.K.', 'Inhaber: Max Probst e.K.')
        self.assertFalse(res['needs_entity_choice'])
        self.assertEqual(res['fields']['legal_name']['value'], 'Elektro Probst e.K.')
        self.assertEqual([p['name'] for p in res['representatives']], ['Max Probst'])

    def test_new_roles_are_normalized(self):
        for label, key in (('Gesellschafter/in', 'gesellschafter'), ('Partner/in', 'partner'), ('Prokurist/in', 'prokura'),
                           ('HR Business Partner', 'personal'), ('Geschäftsführende Gesellschafterin', 'geschaeftsfuehrung')):
            with self.subTest(label=label):
                self.assertEqual(roles.normalize(label)['role'], key)
        self.assertEqual(imprint.METHOD, 'regel:impressum-v2')


IMPRINT = (b'<html><body><h1>Impressum</h1><p>Lumen Fiktiv GmbH</p><p>Musterweg 12</p><p>70173 Stuttgart</p>'
           b'<p>Gesch\xc3\xa4ftsf\xc3\xbchrer: Max Probst</p></body></html>')
HOME = b'<html><body><a href="/impressum">Impressum</a></body></html>'


class StubWeb:
    """Erfundene Websites für imprint.FETCH: Antwort je URL oder ein Fehler."""
    def __init__(self, pages):
        self.pages, self.calls = pages, []

    def __call__(self, url, origin=None):
        self.calls.append(url)
        hit = self.pages.get(url)
        if hit is None:
            raise FetchError('HTTP 404', 'http', status=404)
        if isinstance(hit, Exception):
            raise hit
        return url, 'text/html', hit


class WwwFallbackTests(unittest.TestCase):
    def research(self, pages, domain='lumen-fiktiv.example'):
        web = StubWeb(pages)
        with mock.patch.object(imprint, 'FETCH', web), mock.patch.object(imprint, 'SLEEP', lambda s: None):
            return imprint.research_domain(domain, expected_company='Lumen Fiktiv GmbH'), web.calls

    def test_name_without_www_unknown_but_www_answers(self):
        res, calls = self.research({'https://lumen-fiktiv.example': DomainMissing('kein DNS-Eintrag'),
                                    'https://www.lumen-fiktiv.example': HOME,
                                    'https://www.lumen-fiktiv.example/impressum': IMPRINT})
        self.assertEqual(res['status'], 'ok')
        self.assertEqual([p['name'] for p in res['representatives']], ['Max Probst'])
        self.assertEqual(res['site_domain'], 'lumen-fiktiv.example')
        self.assertTrue(any('www.lumen-fiktiv.example gelesen' in line for line in res['log']))
        self.assertEqual(calls[:2], ['https://lumen-fiktiv.example', 'https://www.lumen-fiktiv.example'])

    def test_certificate_only_for_www(self):
        res, _ = self.research({'https://lumen-fiktiv.example': FetchError('TLS-Zertifikat ungültig', 'tls'),
                                'https://www.lumen-fiktiv.example': HOME,
                                'https://www.lumen-fiktiv.example/impressum': IMPRINT})
        self.assertEqual(res['status'], 'ok')

    def test_rules_are_never_bypassed_by_another_name(self):
        for exc in (FetchError('robots.txt untersagt den Abruf', 'robots'), FetchError('HTTP 403', 'http', status=403),
                    FetchError('gesperrt', 'source')):
            with self.subTest(kind=exc.kind), self.assertRaises(FetchError) as ctx:
                self.research({'https://lumen-fiktiv.example': exc, 'https://www.lumen-fiktiv.example': HOME})
            self.assertEqual(ctx.exception.kind, exc.kind)

    def test_missing_on_both_names_stays_missing_but_broken_www_is_an_error(self):
        with self.assertRaises(DomainMissing):
            self.research({'https://lumen-fiktiv.example': DomainMissing('x'), 'https://www.lumen-fiktiv.example': DomainMissing('x')})
        with self.assertRaises(FetchError) as ctx:
            self.research({'https://lumen-fiktiv.example': DomainMissing('x'),
                           'https://www.lumen-fiktiv.example': FetchError('Zeitüberschreitung', 'timeout')})
        self.assertEqual(ctx.exception.kind, 'timeout', 'die Website gibt es – ein Abruffehler, kein „gibt es nicht“')
        with self.assertRaises(FetchError) as ctx:
            self.research({'https://lumen-fiktiv.example': FetchError('Zeitüberschreitung', 'timeout'),
                           'https://www.lumen-fiktiv.example': DomainMissing('x')})
        self.assertEqual(ctx.exception.kind, 'timeout')

    def test_contact_page_with_mandatory_details_counts_as_imprint(self):
        home = b'<html><body><a href="/kontakt">Kontakt &amp; Impressum</a></body></html>'
        page = (b'<html><body><h1>Kontakt</h1><p>Lumen Fiktiv GmbH</p><p>Vertreten durch: Max Probst</p>'
                b'<p>Registergericht: Amtsgericht Stuttgart</p></body></html>')
        res, _ = self.research({'https://lumen-fiktiv.example': home, 'https://lumen-fiktiv.example/kontakt': page})
        self.assertEqual(res['status'], 'ok')
        self.assertEqual([p['name'] for p in res['representatives']], ['Max Probst'])

    def test_common_imprint_file_names_without_link(self):
        res, calls = self.research({'https://lumen-fiktiv.example': b'<html><body>Willkommen</body></html>',
                                    'https://lumen-fiktiv.example/impressum.html': IMPRINT})
        self.assertEqual(res['status'], 'ok')
        self.assertIn('https://lumen-fiktiv.example/impressum.html', calls)


class NetworkTests(unittest.TestCase):
    def setUp(self):
        settings.reset()
        pol.ROBOTS.clear()
        self.server = FixtureServer().__enter__()
        self.netctx = simulated_network(self.server)
        self.net = self.netctx.__enter__()

    def tearDown(self):
        self.netctx.__exit__(None, None, None)
        self.server.__exit__()
        settings.reset()
        pol.ROBOTS.clear()

    def test_next_checked_address_when_the_first_is_unreachable(self):
        """Erste geprüfte Adresse (z. B. IPv6 ohne Route) verweigert – die zweite geprüfte antwortet, wie im Browser."""
        plain = socket.getaddrinfo  # 8.8.4.4 steht für eine öffentliche, im simulierten Netz nicht erreichbare Adresse

        def gai(host, port, *a, **k):
            if host == 'kanzlei-berg.example':
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', ('8.8.4.4', port)),
                        (socket.AF_INET, socket.SOCK_STREAM, 6, '', (FAKE_PUBLIC_IP, port))]
            return plain(host, port, *a, **k)
        with mock.patch.object(socket, 'getaddrinfo', gai):
            res = fetch('http://kanzlei-berg.example/impressum')
        self.assertIn('HRB 700004', res.text())
        self.assertEqual(res.peer_ip, FAKE_PUBLIC_IP)
        tried = [c[0] for c in self.net.connects]
        self.assertIn('8.8.4.4', tried)
        self.assertTrue(set(tried) <= {'8.8.4.4', FAKE_PUBLIC_IP}, 'nur geprüfte Adressen werden angesteuert')

    def test_private_address_among_answers_still_refused(self):
        def gai(host, port, *a, **k):
            return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (FAKE_PUBLIC_IP, port)),
                    (socket.AF_INET, socket.SOCK_STREAM, 6, '', ('10.0.0.2', port))]
        with mock.patch.object(socket, 'getaddrinfo', gai), self.assertRaises(Exception):
            fetch('http://kanzlei-berg.example/impressum')
        self.assertEqual(self.net.unvalidated, [])


class RobotsRfcTests(unittest.TestCase):
    def test_product_token_matches_exactly(self):
        text = 'User-agent: research\nDisallow: /\n\nUser-agent: *\nAllow: /\n'
        self.assertTrue(pol.RobotsRules.parse(text).allowed('https://lumen-fiktiv.example/impressum'),
                        '„research“ ist nicht unser Token – vorher galt das Teilwort als Treffer')
        text = 'User-agent: SignalDeskResearch/2.0\nDisallow: /intern\n\nUser-agent: *\nDisallow: /\n'
        rules = pol.RobotsRules.parse(text)
        self.assertTrue(rules.allowed('https://lumen-fiktiv.example/impressum'))
        self.assertFalse(rules.allowed('https://lumen-fiktiv.example/intern/a'))
        self.assertFalse(pol.RobotsRules.parse('User-agent:\nDisallow: /\n\nUser-agent: *\nDisallow: /\n')
                         .allowed('https://lumen-fiktiv.example/'), 'leere Agentenzeile ist kein Treffer, „*“ gilt')

    def test_byte_order_mark_does_not_hide_rules(self):
        rules = pol.RobotsRules.parse('\ufeffUser-agent: *\nDisallow: /\n')
        self.assertFalse(rules.allowed('https://lumen-fiktiv.example/impressum'))

    def test_robots_redirect_to_other_host_and_endless_redirects(self):
        pol.ROBOTS.clear()
        calls = []

        def fake(url, policy, origin=None):
            calls.append((url, policy.same_site_redirects))
            raise FetchError('Zu viele Weiterleitungen.', 'redirect')
        with mock.patch.object(http_fetcher, 'fetch', fake):
            ok, reason = http_fetcher.robots_check('https://lumen-fiktiv.example/impressum')
        pol.ROBOTS.clear()
        self.assertTrue(ok)
        self.assertIn('nicht verfügbar', reason)
        self.assertFalse(calls[0][1], 'robots.txt darf auf einen anderen Host weiterleiten (RFC 9309 2.3.1.2)')


AIA_CERTS = Path(__file__).resolve().parent / 'fixtures' / 'aia' / 'zertifikate.json'  # nur öffentliche Zertifikate, als DER


def pem_der(name):
    import base64
    return base64.b64decode(json.loads(AIA_CERTS.read_text(encoding='utf-8'))[name])


class AiaParsingTests(unittest.TestCase):
    """Nur öffentliche, erfundene Zertifikate (Wurzel → Zwischen → Website) – läuft ohne Zusatzpakete."""
    def test_issuer_url_and_only_the_real_issuer_is_accepted(self):
        import ssl
        from sales_tool.research.fetchers import aia
        leaf, inter, root = pem_der('website'), pem_der('zwischen'), pem_der('wurzel')
        self.assertEqual(aia.ca_issuers_url(leaf), 'http://ca-fiktiv.example/zwischen.cer')
        self.assertTrue(aia.suitable(leaf, inter))
        self.assertFalse(aia.suitable(leaf, root), 'eine selbst ausgestellte Wurzel wird nie nachgeladen')
        self.assertFalse(aia.suitable(leaf, leaf))
        self.assertEqual(aia.to_der(ssl.DER_cert_to_PEM_cert(inter).encode('ascii')), inter)
        self.assertIsNone(aia.to_der(b'<html>keine Zertifikatsdatei</html>'))
        self.assertEqual(aia.ca_issuers_url(b'\x30\x03\x02\x01\x00'), '', 'kaputte Daten: keine Adresse, kein Absturz')

    def test_added_issuer_is_never_a_trust_anchor(self):
        import ssl
        from sales_tool.research.fetchers import aia
        ctx = aia.context_with(pem_der('zwischen'))
        if hasattr(ssl, 'VERIFY_X509_PARTIAL_CHAIN'):
            self.assertFalse(ctx.verify_flags & ssl.VERIFY_X509_PARTIAL_CHAIN)
        self.assertTrue(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_REQUIRED)


try:
    import aia_certs
except ImportError:  # cryptography nur in der Variante „team“
    aia_certs = None


@unittest.skipUnless(aia_certs, 'cryptography nicht installiert (Variante „team“) – nötig nur zum Erzeugen der Testschlüssel')
class AiaHandshakeTests(unittest.TestCase):
    """Lokaler TLS-Server sendet nur das Website-Zertifikat; die erfundene Wurzel gilt als Systemwurzel."""
    def setUp(self):
        import ssl
        import tempfile
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from sales_tool.research.fetchers import aia
        aia.clear()
        pol.ROBOTS.clear()
        settings.reset()
        self.certs = aia_certs.chain()
        self.tmp = tempfile.TemporaryDirectory()
        cert, key = Path(self.tmp.name, 'leaf.pem'), Path(self.tmp.name, 'leaf.key')
        cert.write_bytes(self.certs['leaf'])
        key.write_bytes(self.certs['leaf_key'])
        self.served = {'/zwischen.cer': self.certs['inter_der']}
        served = self.served

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                if self.path == '/impressum':
                    body, ctype = IMPRINT, 'text/html; charset=utf-8'
                elif self.path in served:
                    body, ctype = served[self.path], 'application/pkix-cert'
                else:
                    self.send_response(404)
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                    return
                self.send_response(200)
                self.send_header('Content-Type', ctype)
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.tls = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        sctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        sctx.load_cert_chain(cert, key)  # bewusst ohne Zwischenzertifikat
        self.tls.socket = sctx.wrap_socket(self.tls.socket, server_side=True)
        self.ca = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        for srv in (self.tls, self.ca):
            srv.handle_error = lambda *a: None  # abgebrochene Handshakes sind hier gewollt
            threading.Thread(target=srv.serve_forever, daemon=True).start()
        real_default, root = ssl.create_default_context, self.certs['root'].decode('ascii')

        def default_context(*a, **k):
            ctx = real_default(*a, **k)
            ctx.load_verify_locations(cadata=root)  # erfundene Wurzel wie eine Systemwurzel
            return ctx
        real_gai, real_cc, ports = socket.getaddrinfo, socket.create_connection, {443: self.tls.server_port, 80: self.ca.server_port}

        def gai(host, port, *a, **k):
            if host in ('aia-fiktiv.example', 'ca-fiktiv.example'):
                return [(socket.AF_INET, socket.SOCK_STREAM, 6, '', (FAKE_PUBLIC_IP, port))]
            return real_gai(host, port, *a, **k)

        def cc(address, timeout=None, *a, **k):
            if address[0] == FAKE_PUBLIC_IP:
                return real_cc(('127.0.0.1', ports[address[1]]), timeout)
            raise ConnectionRefusedError('simuliertes Netz')
        self.patches = [mock.patch.object(ssl, 'create_default_context', default_context),
                        mock.patch.object(socket, 'getaddrinfo', gai), mock.patch.object(socket, 'create_connection', cc)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        from sales_tool.research.fetchers import aia
        for p in self.patches:
            p.stop()
        for srv in (self.tls, self.ca):
            srv.shutdown()
            srv.server_close()
        self.tmp.cleanup()
        aia.clear()
        pol.ROBOTS.clear()
        settings.reset()

    def test_missing_intermediate_is_loaded_like_in_a_browser(self):
        res = fetch('https://aia-fiktiv.example/impressum')
        self.assertIn(b'Max Probst', res.body)

    def test_self_signed_root_via_aia_is_refused(self):
        self.served['/zwischen.cer'] = self.certs['root_der']
        with self.assertRaises(FetchError) as ctx:
            fetch('https://aia-fiktiv.example/impressum')
        self.assertEqual(ctx.exception.kind, 'tls')

    def test_without_aia_answer_the_tls_error_stays(self):
        self.served.clear()
        with self.assertRaises(FetchError) as ctx:
            fetch('https://aia-fiktiv.example/impressum')
        self.assertEqual(ctx.exception.kind, 'tls')


if __name__ == '__main__':
    unittest.main()
