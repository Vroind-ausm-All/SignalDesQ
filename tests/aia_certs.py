"""Erfundene Testzertifikate für die AIA-Prüfung (nur zur Laufzeit erzeugt, Schlüssel nie im Repository).

Erzeugt auch tests/fixtures/aia/zertifikate.json (nur öffentliche Zertifikate, DER als Base64; keine .pem-Dateien im Repository,\ntests/test_ap14_lieferkette.py): python tests/aia_certs.py tests/fixtures/aia
"""
import datetime as dt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID, AuthorityInformationAccessOID

AIA_URL = 'http://ca-fiktiv.example/zwischen.cer'


def name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn), x509.NameAttribute(NameOID.ORGANIZATION_NAME, 'Fiktiv Test')])


def build(subject, issuer, key, sign_key, ca, san=None, aia=None, days=36500):
    now = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(key.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(now).not_valid_after(now + dt.timedelta(days=days))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if ca:
        b = b.add_extension(x509.KeyUsage(False, False, False, False, False, True, True, False, False), critical=True)
    else:
        b = b.add_extension(x509.KeyUsage(True, False, False, False, False, False, False, False, False), critical=True)
        b = b.add_extension(x509.ExtendedKeyUsage([x509.oid.ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
    b = b.add_extension(x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False)
    b = b.add_extension(x509.AuthorityKeyIdentifier.from_issuer_public_key(sign_key.public_key()), critical=False)
    if san:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DNSName(h) for h in san]), critical=False)
    if aia:
        b = b.add_extension(x509.AuthorityInformationAccess([x509.AccessDescription(
            AuthorityInformationAccessOID.CA_ISSUERS, x509.UniformResourceIdentifier(aia))]), critical=False)
    return b.sign(sign_key, hashes.SHA256())


def chain(host='aia-fiktiv.example'):
    rk, ik, lk = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    root = build(name('Fiktiv Wurzel'), name('Fiktiv Wurzel'), rk, rk, True)
    inter = build(name('Fiktiv Zwischen'), name('Fiktiv Wurzel'), ik, rk, True, aia=None)
    leaf = build(name(host), name('Fiktiv Zwischen'), lk, ik, False, san=[host], aia=AIA_URL)
    pem = lambda c: c.public_bytes(serialization.Encoding.PEM)
    key = lk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    return {'root': pem(root), 'inter': pem(inter), 'leaf': pem(leaf), 'leaf_key': key,
            'inter_der': inter.public_bytes(serialization.Encoding.DER), 'root_der': root.public_bytes(serialization.Encoding.DER)}


if __name__ == '__main__':
    import base64
    import json
    import sys
    from pathlib import Path
    out = Path(sys.argv[1])
    c = chain()
    data = {'hinweis': 'Nur öffentliche, erfundene Testzertifikate (DER, Base64) – keine Schlüssel. Erzeugt mit: python tests/aia_certs.py tests/fixtures/aia'}
    for k, field in (('root', 'wurzel'), ('inter', 'zwischen'), ('leaf', 'website')):
        data[field] = base64.b64encode(x509.load_pem_x509_certificate(c[k]).public_bytes(serialization.Encoding.DER)).decode()
    (out / 'zertifikate.json').write_text(json.dumps(data, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
