"""Release-Signatur (AP14, R6.3, Prüfbericht F07): Ed25519 über die Bytes des Release-ZIPs, offline prüfbar.

Verfahren: Die CI signiert das gebaute ZIP mit dem privaten Schlüssel aus dem GitHub-Secret ``SIGNALDESK_RELEASE_SIGNING_KEY``
(Format wie die Sicherungsschlüssel: ``sdq-ed25519-privat-v1 <64 Hex-Zeichen>``). Der öffentliche Schlüssel liegt im
Repository unter ``deploy/release-signatur.pub``. Die Signatur ``<zip>.sig`` sind die 64 rohen Bytes – prüfbar mit diesem
Werkzeug (braucht ``cryptography``, Variante „team“) oder ganz ohne Python mit OpenSSL ≥ 3.0:

    python tools/release_signatur.py pem deploy/release-signatur.pub > release.pem
    openssl pkeyutl -verify -pubin -inkey release.pem -rawin -in SignalDesk-<v>.zip -sigfile SignalDesk-<v>.zip.sig

Ist das Secret nicht gesetzt (Forks, Pull Requests, bevor der Eigentümer einen Schlüssel angelegt hat), signiert die CI mit
einem nur für diesen Lauf erzeugten Schlüssel: eine **Probesignatur**. Sie prüft den Weg (Signieren → Prüfen bei der
Installation), ist aber kein Herkunftsnachweis; gegen ``deploy/release-signatur.pub`` geprüft scheitert sie.

Befehle:
  schluessel-erzeugen --ordner DIR   Schlüsselpaar für den Eigentümer anlegen (nie im Repository)
  signieren ZIP                      ``<zip>.sig`` schreiben (Secret aus der Umgebung, sonst Probesignatur)
  pruefen ZIP [--oeffentlicher-schluessel PUB] [--signatur SIG]   Prüfsumme (``<zip>.sha256``) und Signatur prüfen
  pem PUB                            öffentlichen Schlüssel als PEM ausgeben (für OpenSSL)
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sales_tool import schluessel  # noqa: E402

ENV_KEY = 'SIGNALDESK_RELEASE_SIGNING_KEY'
RELEASE_PUB = ROOT / 'deploy' / 'release-signatur.pub'
PRIV_HEADER, PUB_HEADER = 'sdq-ed25519-privat-v1', 'sdq-ed25519-oeffentlich-v1'
SPKI_PREFIX = bytes.fromhex('302a300506032b6570032100')  # DER-Kopf eines Ed25519-Schlüssels (RFC 8410)


class PackageError(ValueError):
    """Paket, Prüfsumme oder Signatur stimmt nicht – nicht entpacken."""


def _private_raw(text):
    parts = text.split()
    if len(parts) != 2 or parts[0] != PRIV_HEADER or len(parts[1]) != 64:
        raise SystemExit(f'Privater Schlüssel hat nicht das Format „{PRIV_HEADER} <64 Hex-Zeichen>“.')
    return bytes.fromhex(parts[1])


def pub_text(raw):
    return f'{PUB_HEADER} {raw.hex()}\n'


def pem(raw):
    body = base64.b64encode(SPKI_PREFIX + raw).decode('ascii')
    return f'-----BEGIN PUBLIC KEY-----\n{body}\n-----END PUBLIC KEY-----\n'


def sig_path(zip_path):
    return Path(str(zip_path) + '.sig')


def verify(zip_path, public_key_path=RELEASE_PUB, signature_path=None):
    """Prüfsumme (falls ``<zip>.sha256`` daneben liegt) und Ed25519-Signatur prüfen – vor dem Entpacken.
    Gibt ``{'sha256', 'key_id'}`` zurück; ``PackageError`` bei jeder Abweichung."""
    zip_path = Path(zip_path)
    data = zip_path.read_bytes()  # Bytes, nicht Text: keine Zeilenende-Umwandlung unter Windows
    digest = hashlib.sha256(data).hexdigest()
    sha_file = Path(str(zip_path) + '.sha256')
    if sha_file.exists() and sha_file.read_text(encoding='utf-8').split()[0] != digest:
        raise PackageError(f'Prüfsumme stimmt nicht mit {sha_file.name} überein – Paket verändert oder unvollständig geladen.')
    signature_path = Path(signature_path) if signature_path else sig_path(zip_path)
    if not signature_path.exists():
        raise PackageError(f'Signatur fehlt: {signature_path.name}. Ohne Signatur nicht installieren.')
    signature = signature_path.read_bytes()
    if len(signature) != 64:
        raise PackageError('Signaturdatei hat nicht 64 Bytes – beschädigt oder falsches Format.')
    try:
        key_id, raw = schluessel.public_key(path=public_key_path)
        schluessel.verify_bytes(raw, signature, data, 'Signatur ungültig – Paket verändert oder nicht mit diesem Schlüssel signiert. '
                                                      'Nicht entpacken.')
    except (schluessel.SignatureError, ValueError) as exc:
        raise PackageError(str(exc)) from exc
    return {'sha256': digest, 'key_id': key_id}


def cmd_generate(a):
    folder = Path(a.ordner).expanduser().resolve()
    if folder == ROOT or ROOT in folder.parents:
        raise SystemExit('Abbruch: Der Schlüsselordner liegt im Repository. Privater Schlüssel nie ins Repository (Regel 10).')
    if not schluessel.signing_available():
        raise SystemExit('Dafür braucht es das Paket „cryptography“ (pip install --require-hashes -r requirements-lock-team.txt).')
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives import serialization
    raw = ed25519.Ed25519PrivateKey.generate().private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                                                             serialization.NoEncryption())
    priv, pub = folder / 'release-ed25519.key', folder / 'release-ed25519.pub'
    if priv.exists() or pub.exists():
        raise SystemExit(f'Abbruch: In {folder} liegt schon ein Release-Schlüssel – nicht überschreiben.')
    schluessel._private_write(priv, f'{PRIV_HEADER} {raw.hex()}\n')
    pub.write_text(pub_text(schluessel.public_from_private(raw)), encoding='ascii')
    print(f'Angelegt: {priv} (geheim, 0600) und {pub}.\n'
          f'1. {pub.name} nach deploy/release-signatur.pub kopieren und einchecken.\n'
          f'2. Inhalt von {priv.name} als GitHub-Secret {ENV_KEY} hinterlegen (gh secret set {ENV_KEY} < {priv}).\n'
          '3. Den privaten Schlüssel zusätzlich offline verwahren (Passwort-Manager/Tresor) und hier löschen.')


def cmd_sign(a):
    zip_path = Path(a.zip)
    secret = os.environ.get(ENV_KEY, '').strip()
    if secret:
        raw, kind = _private_raw(secret), 'release'
        pub = schluessel.public_from_private(raw)
        if not RELEASE_PUB.exists():
            raise SystemExit(f'Abbruch: Secret {ENV_KEY} ist gesetzt, aber deploy/release-signatur.pub fehlt – erst einchecken.')
        if schluessel.public_key(path=RELEASE_PUB)[1] != pub:
            raise SystemExit(f'Abbruch: Secret {ENV_KEY} passt nicht zu deploy/release-signatur.pub.')
        pub_file = RELEASE_PUB
    else:
        raw, kind = os.urandom(32), 'probe'  # nur für diesen Lauf; wird nirgends gespeichert
        pub = schluessel.public_from_private(raw)
        pub_file = zip_path.parent / 'probe-signatur.pub'
        pub_file.write_text(pub_text(pub), encoding='ascii')
    sig_path(zip_path).write_bytes(schluessel.sign_bytes(raw, zip_path.read_bytes()))
    label = ('Release-Signatur mit dem Schlüssel aus dem Secret' if kind == 'release' else
             f'PROBESIGNATUR mit einem Einmal-Schlüssel ({ENV_KEY} nicht gesetzt) – prüft nur den Weg, KEIN Herkunftsnachweis')
    print(f'{sig_path(zip_path).name}: {label}; Schlüssel {schluessel._pub_id(pub)}, prüfen mit {pub_file.name}')
    for var, text in (('GITHUB_OUTPUT', f'art={kind}\npub={pub_file.as_posix()}\n'),
                      ('GITHUB_STEP_SUMMARY', f'**Signatur:** {label} (`{schluessel._pub_id(pub)}`)\n')):
        if os.environ.get(var):
            with open(os.environ[var], 'a', encoding='utf-8') as fh:
                fh.write(text)


def cmd_verify(a):
    try:
        info = verify(a.zip, a.oeffentlicher_schluessel, a.signatur)
    except PackageError as exc:
        print(f'ABGELEHNT: {exc}')
        return 1
    print(f'Gültig: {Path(a.zip).name} – sha256 {info["sha256"]}, signiert mit Schlüssel {info["key_id"]}.')
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest='cmd', required=True)
    g = sub.add_parser('schluessel-erzeugen')
    g.add_argument('--ordner', required=True)
    s = sub.add_parser('signieren')
    s.add_argument('zip')
    v = sub.add_parser('pruefen')
    v.add_argument('zip')
    v.add_argument('--oeffentlicher-schluessel', default=str(RELEASE_PUB))
    v.add_argument('--signatur')
    p = sub.add_parser('pem')
    p.add_argument('pub')
    a = ap.parse_args(argv)
    if a.cmd == 'pem':
        sys.stdout.write(pem(schluessel.public_key(path=a.pub)[1]))
        return 0
    return {'schluessel-erzeugen': cmd_generate, 'signieren': cmd_sign, 'pruefen': cmd_verify}[a.cmd](a) or 0


if __name__ == '__main__':
    raise SystemExit(main())
