"""Sicherer HTTP-Abruf mit IP-Pinning (Sprint 1) – nur Standardbibliothek.

Je Schritt (auch nach jeder Weiterleitung):
1. URL prüfen (Schema, Port, keine Zugangsdaten, keine IP-Literale/internen Namen).
2. robots.txt der Website prüfen (RFC 9309, zwischengespeichert, Weiterleitungen geprüft).
3. Namen EINMAL auflösen, jede Adresse muss öffentlich sein → Verbindung genau zu dieser geprüften Adresse
   (TLS weiterhin mit Zertifikatsprüfung auf den Hostnamen). Keine zweite Auflösung = keine DNS-Rebinding-Lücke.
4. Weiterleitungen selbst auswerten: höchstens 5, nur dieselbe Firma, jede neu geprüft.
5. Grenzen: Inhaltstyp, Content-Length, gestreamtes Lesen mit Höchstgröße, Gesamtzeit, gzip/deflate nur mit
   Größenbremse (gzip-Bomben). Kein Tarnen, keine Proxys, keine Wiederholungsschleifen.
6. Bedingter Abruf (R1.4): liegt eine frühere Fassung vor, gehen ETag/Last-Modified als If-None-Match/If-Modified-Since mit;
   HTTP 304 liefert ein Ergebnis ohne Inhalt, das ``research.fetchers.fetch`` aus dem Zwischenspeicher ergänzt.
"""
from __future__ import annotations

import datetime as dt
import http.client
import socket
import ssl
import time
import zlib
from urllib.parse import urljoin, urlsplit

from .. import policy as pol
from . import aia
from ..safe_urls import check_url, resolve_public, same_site
from .base import FetchError, FetchResult

NAME = 'http'


class _PinnedHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host, port, ip, timeout):
        super().__init__(host, port, timeout=timeout)
        self._ip = ip

    def connect(self):
        self.sock = socket.create_connection((self._ip, self.port), self.timeout)


class _PinnedHTTPSConnection(http.client.HTTPSConnection):
    def __init__(self, host, port, ip, timeout, context=None):
        super().__init__(host, port, timeout=timeout, context=context or ssl.create_default_context())
        self._ip = ip

    def connect(self):
        sock = socket.create_connection((self._ip, self.port), self.timeout)
        self.sock = self._context.wrap_socket(sock, server_hostname=self.host)  # Zertifikat gilt für den Namen, nicht die IP


MAX_ADDRESSES = 4  # höchstens so viele geprüfte Adressen je Abruf nacheinander versuchen


def _connect(cls, host, port, ips, policy, deadline):
    """Verbindet der Reihe nach mit den geprüften Adressen (Recherchequalität dev99). Viele Namen liefern zuerst eine
    IPv6-Adresse, die im Netz des Nutzers nicht erreichbar ist – dann zählt die nächste geprüfte Adresse, wie im Browser.
    Es wird nie eine ungeprüfte Adresse angesteuert (Pinning bleibt); TLS-Fehler werden nicht mit einer anderen Adresse
    wiederholt, weil das Zertifikat zum Namen gehört."""
    last = None
    for ip in ips[:MAX_ADDRESSES]:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        conn = cls(host, port, ip, min(policy.timeout, remaining))
        try:
            conn.connect()
            return conn, ip
        except ssl.SSLCertVerificationError as exc:
            conn.close()
            if cls is not _PinnedHTTPSConnection or exc.verify_code != aia.ISSUER_MISSING:
                raise
            # Website ohne Zwischenzertifikat: wie der Browser über AIA nachladen, die Kette bleibt voll geprüft (aia.py)
            ctx = aia.repair(host, port, ip, min(policy.timeout, max(0.1, deadline - time.monotonic())), policy)
            if ctx is None:
                raise
            conn = cls(host, port, ip, min(policy.timeout, max(0.1, deadline - time.monotonic())), context=ctx)
            try:
                conn.connect()
            except BaseException:
                conn.close()
                raise
            return conn, ip
        except ssl.SSLError:
            conn.close()
            raise
        except (socket.timeout, TimeoutError, ConnectionError, OSError) as exc:
            conn.close()
            last = exc
    if isinstance(last, (socket.timeout, TimeoutError)):
        raise FetchError('Zeitüberschreitung (keine Antwort).', 'timeout') from last
    if last is None:
        raise FetchError('Zeitüberschreitung (Gesamtbudget aufgebraucht).', 'timeout')
    raise FetchError(f'Nicht erreichbar ({last})', 'network') from last


def _now():
    return dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _single(url, policy, deadline, accept, limit_for, conditional=None):
    """Ein Abruf ohne Weiterleitung. Gibt (status, headers, body, ip) zurück. ``conditional``: Prüfmerkmale einer früheren
    Fassung (``etag``, ``last_modified``) → bedingter Abruf, der Server antwortet bei unveränderter Seite mit 304 ohne Inhalt."""
    p = urlsplit(url)
    port = p.port or (443 if p.scheme == 'https' else 80)
    ips = resolve_public(p.hostname, port)
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise FetchError('Zeitüberschreitung (Gesamtbudget aufgebraucht).', 'timeout')
    cls = _PinnedHTTPSConnection if p.scheme == 'https' else _PinnedHTTPConnection
    path = (p.path or '/') + (f'?{p.query}' if p.query else '')
    conn = None
    try:
        conn, ip = _connect(cls, p.hostname, port, ips, policy, deadline)
        headers = {'User-Agent': policy.user_agent, 'Accept': accept, 'Accept-Encoding': 'gzip, deflate',
                   'Accept-Language': 'de,en;q=0.5', 'Connection': 'close'}
        for key, name in (('etag', 'If-None-Match'), ('last_modified', 'If-Modified-Since')):
            value = (conditional or {}).get(key) or ''
            if value and '\r' not in value and '\n' not in value and len(value) <= 200:
                headers[name] = value
        conn.request('GET', path, headers=headers)
        resp = conn.getresponse()
        status, headers = resp.status, {k.lower(): v for k, v in resp.getheaders()}
        if 300 <= status < 400:  # Weiterleitung oder 304 „unverändert“: kein Inhalt lesen
            return status, headers, b'', ip
        ctype = (headers.get('content-type') or '').split(';')[0].strip().lower()
        limit = limit_for(ctype)
        declared = headers.get('content-length', '')
        if declared.isdigit() and int(declared) > limit:
            raise FetchError(f'Seite zu groß ({int(declared) // 1_000_000} MB angekündigt, erlaubt {limit // 1_000_000} MB).', 'size')
        chunks, size = [], 0
        while True:
            if time.monotonic() > deadline:
                raise FetchError('Zeitüberschreitung beim Lesen.', 'timeout')
            chunk = resp.read(65536)
            if not chunk:
                break
            size += len(chunk)
            if size > limit:
                raise FetchError('Seite zu groß.', 'size')
            chunks.append(chunk)
        return status, headers, b''.join(chunks), ip
    except (socket.timeout, TimeoutError) as exc:
        raise FetchError('Zeitüberschreitung (keine Antwort).', 'timeout') from exc
    except ssl.SSLCertVerificationError as exc:
        raise FetchError(f'TLS-Zertifikat ungültig: {exc.verify_message or exc}', 'tls') from exc
    except ssl.SSLError as exc:
        raise FetchError(f'TLS-Fehler: {exc.reason or exc}', 'network') from exc
    except (http.client.HTTPException, ConnectionError, OSError) as exc:
        if isinstance(exc, FetchError):
            raise
        raise FetchError(f'Nicht erreichbar ({exc})', 'network') from exc
    finally:
        if conn is not None:
            conn.close()


def _decode_content(body, encoding, policy):
    enc = (encoding or '').strip().lower()
    if enc in ('', 'identity'):
        return body
    if enc in ('gzip', 'x-gzip', 'deflate'):
        wbits = 16 + zlib.MAX_WBITS if 'gzip' in enc else zlib.MAX_WBITS
        d = zlib.decompressobj(wbits)
        try:
            out = d.decompress(body, policy.max_decoded + 1)
        except zlib.error:
            if enc == 'deflate':  # manche Server senden „deflate“ ohne zlib-Kopf
                d = zlib.decompressobj(-zlib.MAX_WBITS)
                out = d.decompress(body, policy.max_decoded + 1)
            else:
                raise FetchError('Ungültige gzip-Daten.', 'encoding')
        if len(out) > policy.max_decoded or d.unconsumed_tail:
            raise FetchError('Seite zu groß (entpackt über der Grenze – mögliche gzip-Bombe).', 'size')
        return out
    raise FetchError(f'Nicht unterstützte Kodierung „{enc}“.', 'encoding')


def robots_check(url, policy=pol.DEFAULT_POLICY):
    """True/False nach RFC 9309; Regeln je Website zwischengespeichert."""
    from ... import netpolicy
    if netpolicy.offline():
        raise FetchError(netpolicy.MESSAGE.format(what='der Website-Abruf'), kind='offline')
    rules = pol.ROBOTS.get(url, policy.robots_ttl)
    if rules is None:
        p = urlsplit(url)
        robots_url = f'{p.scheme}://{p.netloc}/robots.txt'
        try:
            res = fetch(robots_url, policy=_robots_policy(policy), origin=robots_url)
            rules = pol.rules_from_response(res.status, res.body)
        except FetchError as exc:
            if exc.kind in ('network', 'timeout', 'tls') and not exc.status:
                # Website selbst nicht erreichbar: kein robots-Verbot, sondern ein Verbindungsfehler (nicht zwischenspeichern)
                raise FetchError(f'Website nicht erreichbar ({exc})', exc.kind) from exc
            if exc.kind == 'redirect' and not exc.status:
                # RFC 9309 2.3.1.2: mehr als fünf Weiterleitungen oder eine Schleife → robots.txt „nicht verfügbar“ (wie 4xx)
                rules = pol.RobotsRules(allow_all=True, reason=f'robots.txt nicht verfügbar ({exc}) – Abruf erlaubt (RFC 9309)')
                pol.ROBOTS.put(url, rules)
                return rules.allowed(url), rules.reason
            rules = pol.rules_from_response(exc.status, b'') if exc.status else pol.RobotsRules(
                disallow_all=True, reason=f'robots.txt nicht prüfbar ({exc}) – vorsorglich gesperrt (RFC 9309)')
        pol.ROBOTS.put(url, rules)
    return rules.allowed(url), rules.reason


def _robots_policy(policy):
    from dataclasses import replace
    # robots.txt darf auf einen anderen Host weiterleiten (RFC 9309) – jede Station wird weiterhin geprüft (öffentlich, Port)
    return replace(policy, respect_robots=False, same_site_redirects=False, max_html=policy.max_robots,
                   allowed_types=policy.allowed_types + ('',),
                   extra={**{k: v for k, v in policy.extra.items() if k != 'conditional'}, 'robots': True})


def fetch(url, policy=pol.DEFAULT_POLICY, origin=None):
    """Seite abrufen. ``origin``: Weiterleitungen nur innerhalb dieser Firma (Standard: Firma der Start-URL)."""
    started = time.monotonic()
    deadline = started + policy.total_timeout
    current = check_url(url, policy.ports)
    origin = origin or current
    redirects, robots_note = [], 'nicht geprüft'
    accept = 'text/html,application/xhtml+xml,application/pdf;q=0.9,*/*;q=0.5'
    is_robots = policy.extra.get('robots')
    conditional = policy.extra.get('conditional') or None  # R1.4: nur für die Start-URL, nie nach einer Weiterleitung

    def limit_for(ctype):
        return policy.max_pdf if ctype == 'application/pdf' else policy.max_html

    for hop in range(policy.max_redirects + 1):
        if policy.same_site_redirects and not same_site(origin, current):
            raise FetchError(f'Weiterleitung auf fremde Domain ({urlsplit(current).hostname}) – nicht gefolgt.', 'redirect')
        if policy.respect_robots:
            ok, reason = robots_check(current, policy)
            if not ok:
                raise FetchError('robots.txt untersagt den Abruf dieser Seite.' + (f' ({reason})' if reason != 'robots.txt' else ''), 'robots')
            robots_note = 'erlaubt'
        status, headers, body, ip = _single(current, policy, deadline, accept, limit_for, conditional if hop == 0 else None)
        if status == 304:
            if not (conditional and hop == 0):
                raise FetchError('HTTP 304 ohne bedingte Anfrage.', 'http', status=304)
            return FetchResult(source_url=url, final_url=current, status=304, content_type='', body=b'', fetched_at=_now(),
                               fetcher=NAME, redirects=redirects, robots=robots_note if not is_robots else 'robots.txt', peer_ip=ip,
                               elapsed_ms=int((time.monotonic() - started) * 1000), etag=headers.get('etag', ''),
                               last_modified=headers.get('last-modified', ''))
        if 300 <= status < 400:
            loc = headers.get('location')
            if not loc:
                raise FetchError(f'Weiterleitung (HTTP {status}) ohne Ziel.', 'redirect')
            if hop >= policy.max_redirects:
                raise FetchError('Zu viele Weiterleitungen.', 'redirect')
            target = check_url(urljoin(current, loc), policy.ports)
            if target in redirects or target == current:
                raise FetchError('Weiterleitungsschleife erkannt.', 'redirect')
            redirects.append(current)
            current = target
            continue
        if status >= 400:
            ra = headers.get('retry-after', '')
            raise FetchError(f'HTTP {status}', 'http', status=status, retry_after=int(ra) if ra.isdigit() else None)
        ctype_full = headers.get('content-type', '')
        ctype = ctype_full.split(';')[0].strip().lower()
        if not is_robots and ctype not in policy.allowed_types:
            if not ctype:
                ctype = 'text/html'  # ohne Angabe wie Browser als HTML behandeln, Inhalt wird später geprüft
            else:
                raise FetchError(f'Inhaltstyp „{ctype}“ wird nicht ausgewertet.', 'content_type')
        body = _decode_content(body, headers.get('content-encoding'), policy)
        charset = ''
        if 'charset=' in ctype_full.lower():
            charset = ctype_full.lower().split('charset=', 1)[1].split(';')[0].strip(' "\'')
        return FetchResult(source_url=url, final_url=current, status=status, content_type=ctype, body=body, fetched_at=_now(),
                           fetcher=NAME, charset=charset, redirects=redirects, robots=robots_note if not is_robots else 'robots.txt',
                           peer_ip=ip, elapsed_ms=int((time.monotonic() - started) * 1000), etag=headers.get('etag', ''),
                           last_modified=headers.get('last-modified', ''))
    raise FetchError('Zu viele Weiterleitungen.', 'redirect')
