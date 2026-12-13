"""Fehlende Zwischenzertifikate nachladen (Recherchequalität, 2.0.0-dev99) – nur Standardbibliothek.

Viele kleine Websites senden nur ihr eigenes Zertifikat, nicht das Zwischenzertifikat ihrer Zertifizierungsstelle. Browser laden
es über die Angabe „Zertifizierungsstellen-Aussteller“ (AIA, RFC 5280 4.2.2.1) im Zertifikat nach; Python bricht mit
„unable to get local issuer certificate“ ab. Hier geschieht dasselbe wie im Browser – ohne die Prüfung abzuschwächen:

- Das nachgeladene Zertifikat ist nur Baustein der Kette, nie Vertrauensanker: ``VERIFY_X509_PARTIAL_CHAIN`` wird gelöscht,
  die Kette muss wie immer bei einer Wurzel des Systems enden; selbst ausgestellte Zertifikate werden abgelehnt.
- Es muss genau der Aussteller des Website-Zertifikats sein (Aussteller = Inhaber, byteweise).
- Der Abruf läuft über den sicheren Abruf (öffentliche Adresse, Pinning, Größen- und Zeitgrenze), höchstens 16 KB.
- Hostname, Ablaufdatum und alle übrigen Prüfungen bleiben unverändert; bei jedem Zweifel bleibt es beim TLS-Fehler.
"""
from __future__ import annotations

import socket
import ssl
import threading
from dataclasses import replace

CA_ISSUERS = bytes.fromhex('06082b06010505073002')  # OID 1.3.6.1.5.5.7.48.2 (caIssuers), DER-kodiert
ISSUER_MISSING = 20  # X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT_LOCALLY
MAX_CERT = 16_000
_CACHE: dict = {}
_LOCK = threading.Lock()


def _tlv(data, pos):
    """Ein DER-Element ab ``pos`` → (Tag, Anfang des Inhalts, Ende). Wirft ValueError bei kaputten Daten."""
    if pos + 2 > len(data):
        raise ValueError('DER zu kurz')
    tag, length, pos = data[pos], data[pos + 1], pos + 2
    if length & 0x80:
        n = length & 0x7F
        if not 0 < n <= 4 or pos + n > len(data):
            raise ValueError('DER-Länge ungültig')
        length, pos = int.from_bytes(data[pos:pos + n], 'big'), pos + n
    if pos + length > len(data):
        raise ValueError('DER abgeschnitten')
    return tag, pos, pos + length


def parts(der):
    """Aussteller, Inhaber (rohe DER-Bytes) und Erweiterungen eines X.509-Zertifikats."""
    _, start, _ = _tlv(der, 0)                 # Certificate
    tag, pos, tbs_end = _tlv(der, start)       # TBSCertificate
    if tag != 0x30:
        raise ValueError('kein Zertifikat')
    fields = []
    while pos < tbs_end:
        tag, inner, end = _tlv(der, pos)
        fields.append((tag, der[pos:end], der[inner:end]))
        pos = end
    if fields and fields[0][0] == 0xA0:        # Version [0]
        fields = fields[1:]
    if len(fields) < 6:
        raise ValueError('Zertifikat unvollständig')
    issuer, subject = fields[2][1], fields[4][1]
    extensions = next((body for tag, _, body in fields[6:] if tag == 0xA3), b'')
    return issuer, subject, extensions


def ca_issuers_url(der):
    """Erste http(s)-Adresse des Ausstellers aus der AIA-Erweiterung oder ''."""
    try:
        _, _, ext = parts(der)
    except ValueError:
        return ''
    at = ext.find(CA_ISSUERS)
    while at >= 0:
        pos = at + len(CA_ISSUERS)
        try:
            tag, start, end = _tlv(ext, pos)
        except ValueError:
            return ''
        if tag == 0x86:  # GeneralName uniformResourceIdentifier [6]
            url = ext[start:end].decode('ascii', 'replace')
            if url.lower().startswith(('http://', 'https://')):
                return url
        at = ext.find(CA_ISSUERS, pos)
    return ''


def to_der(body):
    """Antwort einer Zertifizierungsstelle (DER oder PEM) → DER; anderes (z. B. PKCS#7) → None."""
    if body.lstrip().startswith(b'-----BEGIN CERTIFICATE-----'):
        try:
            return ssl.PEM_cert_to_DER_cert(body.decode('ascii').strip())
        except (ValueError, UnicodeDecodeError):
            return None
    return body if body[:1] == b'\x30' else None


def suitable(leaf, issuer_der):
    """Nur der Aussteller des Website-Zertifikats, und nie ein selbst ausgestelltes (Wurzel-)Zertifikat."""
    try:
        leaf_issuer, _, _ = parts(leaf)
        cand_issuer, cand_subject, _ = parts(issuer_der)
    except ValueError:
        return False
    return cand_subject == leaf_issuer and cand_issuer != cand_subject


def context_with(issuer_der):
    """Standard-Kontext plus das Zwischenzertifikat – ohne Teilketten: Vertrauen nur über die Wurzeln des Systems."""
    ctx = ssl.create_default_context()
    if hasattr(ssl, 'VERIFY_X509_PARTIAL_CHAIN'):
        ctx.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    ctx.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(issuer_der))
    return ctx


def peer_leaf(host, port, ip, timeout):
    """Zertifikat der Website lesen (nur Handshake, keine Anfrage) – zum Ablesen der AIA-Angabe, nicht zum Vertrauen."""
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    with socket.create_connection((ip, port), timeout) as sock, ctx.wrap_socket(sock, server_hostname=host) as tls:
        return tls.getpeercert(binary_form=True) or b''


def issuer_for(leaf, policy):
    """Zwischenzertifikat zum Website-Zertifikat laden (zwischengespeichert) oder None."""
    url = ca_issuers_url(leaf)
    if not url:
        return None
    with _LOCK:
        if url in _CACHE:
            der = _CACHE[url]
            return der if der and suitable(leaf, der) else None
    from . import http
    from .base import FetchError
    small = replace(policy, respect_robots=False, same_site_redirects=False, max_html=MAX_CERT, max_pdf=MAX_CERT,
                    allowed_types=('application/pkix-cert', 'application/x-x509-ca-cert', 'application/octet-stream',
                                   'application/x-pem-file', 'text/plain', ''), extra={'aia': True})
    try:
        res = http.fetch(url, small, origin=url)
        der = to_der(res.body or b'')
    except (FetchError, ValueError, OSError):
        der = None
    with _LOCK:
        if len(_CACHE) >= 64:
            _CACHE.clear()
        _CACHE[url] = der
    return der if der and suitable(leaf, der) else None


def repair(host, port, ip, timeout, policy):
    """Kontext mit nachgeladenem Zwischenzertifikat oder None (dann bleibt es beim ursprünglichen TLS-Fehler)."""
    if policy.extra.get('aia'):
        return None  # kein Nachladen für das Nachladen selbst
    try:
        leaf = peer_leaf(host, port, ip, timeout)
    except (OSError, ssl.SSLError, ValueError):
        return None
    der = issuer_for(leaf, policy) if leaf else None
    return context_with(der) if der else None


def clear():
    with _LOCK:
        _CACHE.clear()
