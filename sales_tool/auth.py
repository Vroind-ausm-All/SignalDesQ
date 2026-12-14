"""Vorbereitung Team-Betrieb (Phase 6): optionaler Login mit Rollen und Sitzungen.

Standard bleibt der lokale Einzelplatz ohne Login. Wird der Login eingeschaltet, braucht jede API-Anfrage
eine gültige Sitzung (HttpOnly-Cookie, SameSite=Strict). Passwörter werden mit scrypt gehasht (Standardbibliothek),
Sitzungs-Tokens nur als SHA-256-Hash gespeichert. Fehlversuche werden gebremst und protokolliert.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
import secrets
import threading
import time

from .company_data import _audit
from . import tenancy

ROLES = {
    'admin': 'Administration – alles inkl. Benutzer, Einstellungen, Backups',
    'vertrieb': 'Vertrieb & Recherche – Firmen, Recherche, Angebote; Buchhaltung nur lesen',
    'buchhaltung': 'Buchhaltung – Rechnungen und Ausgaben; Vertrieb nur lesen',
    'lesen': 'Nur lesen',
}
SESSION_HOURS = 12
COOKIE = 'sd_session'
MIN_PASSWORD = 12
# Passwortregel (2.0.0-dev68): mindestens 12 Zeichen, Groß- und Kleinbuchstaben und ein Sonderzeichen. Gilt beim Setzen
# und Ändern; bestehende Passwörter bleiben gültig, bis sie geändert werden.
PASSWORD_RULE = f'mindestens {MIN_PASSWORD} Zeichen, Groß- und Kleinbuchstaben und ein Sonderzeichen'
_FAILS = {}
_FAIL_LOCK = threading.Lock()
MAX_FAILS, FAIL_WINDOW = 5, 15 * 60
PUBLIC_API = {('GET', '/api/auth/status'), ('POST', '/api/auth/login'), ('POST', '/api/auth/setup')}
ADMIN_ONLY = (r'/api/auth/users.*', r'/api/auth/settings', r'/api/quality/settings', r'/api/backup.*', r'/api/accounting/settings')
# Zugänge zu Kalender und Postfach einrichten oder ändern: nur Verwaltung (SDQ-035, Prüfbericht F03). Ansehen, Testen,
# Abgleichen und Entwürfe ablegen bleiben für den Vertrieb.
ADMIN_WRITE = {('POST', '/api/caldav'), ('POST', '/api/imap')}
# R1.1 (2.0.0-dev69): Quellen ein- oder ausschalten nur durch die Verwaltung; ansehen dürfen alle angemeldeten Rollen.
# AP12 (F06): Aufträge aus der Quarantäne nach einer Wiederherstellung freigeben oder verwerfen – nur die Verwaltung.
# AP18 (2.0.0-dev100): Schlüssel eines Lizenzanbieters hinterlegen oder entfernen – nur die Verwaltung.
ADMIN_WRITE_PATTERNS = (r'/api/sources/.+', r'/api/research/quarantaene/.+', r'/api/lizenzen/.+')
ACCOUNTING = r'/api/accounting/.*|/rechnung/.*'
# R4.6 (2.0.0-dev74): Exporte mit Personenbezug (Organisationsgraph) nur für Verwaltung und Vertrieb – nicht „lesen“/„buchhaltung“
EXPORT_PATTERNS = (r'/api/leads/\d+/graph/export',)
# 2.0.0-dev86 (AP17, U5): Darstellung und Ansichtszustand gelten je Konto – auch die Rolle „lesen“ darf ihre eigene Wahl speichern
SELF_SERVICE = {('POST', '/api/auth/logout'), ('POST', '/api/auth/password'), ('PUT', '/api/ui/appearance'), ('PUT', '/api/ui/prefs')}


def init_auth(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE COLLATE NOCASE, display_name TEXT NOT NULL DEFAULT '',
        role TEXT NOT NULL, pw_hash TEXT NOT NULL, active INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL DEFAULT (datetime('now')), last_login_at TEXT NOT NULL DEFAULT ''
      );
      CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL DEFAULT (datetime('now')), expires_at TEXT NOT NULL
      );
    ''')
    if 'last_seen' not in {r[1] for r in conn.execute('PRAGMA table_info(sessions)')}:  # dev65: Abmelden nach Leerlauf
        conn.execute("ALTER TABLE sessions ADD COLUMN last_seen TEXT NOT NULL DEFAULT ''")
    if 'sec_stamp' not in {r[1] for r in conn.execute('PRAGMA table_info(sessions)')}:  # dev65: Widerrufsstand des Kontos
        conn.execute("ALTER TABLE sessions ADD COLUMN sec_stamp TEXT NOT NULL DEFAULT ''")


# ---------------------------------------------------------------- Passwörter

# SDQ-041 (Prüfbericht F09): scrypt nach OWASP Password Storage Cheat Sheet, Profil N=2^14, r=8, p=5 (16 MiB Speicher,
# fünffache Rechenzeit gegenüber p=1). Die Parameter stehen in jedem Hash; ältere Hashes werden beim nächsten
# erfolgreichen Login neu gebildet (``needs_rehash``).
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 14, 8, 5


def hash_password(password, salt=None):
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode('utf-8'), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return f'scrypt${SCRYPT_N}${SCRYPT_R}${SCRYPT_P}${salt.hex()}${digest.hex()}'


def needs_rehash(stored):
    """True, wenn der gespeicherte Hash nicht mit den aktuellen Parametern gebildet wurde."""
    try:
        algo, n, r, p, _, _ = (stored or '').split('$')
        return (algo, int(n), int(r), int(p)) != ('scrypt', SCRYPT_N, SCRYPT_R, SCRYPT_P)
    except ValueError:
        return True


def verify_password(password, stored):
    try:
        _, n, r, p, salt, digest = stored.split('$')
        calc = hashlib.scrypt(password.encode('utf-8'), salt=bytes.fromhex(salt), n=int(n), r=int(r), p=int(p), dklen=32)
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calc.hex(), digest)


_DUMMY_HASH = hash_password(secrets.token_hex(8))


def _is_special(ch):
    """Sonderzeichen: weder Buchstabe noch Ziffer noch Leerraum (z. B. - _ ! ? # € §)."""
    return not ch.isalnum() and not ch.isspace()


def _check_password_policy(password, username=''):
    if not isinstance(password, str) or len(password) < MIN_PASSWORD or len(password) > 200:
        raise ValueError(f'Passwort: {PASSWORD_RULE}.')
    missing = [what for what, ok in (('ein Großbuchstabe', any(c.isupper() for c in password)),
                                     ('ein Kleinbuchstabe', any(c.islower() for c in password)),
                                     ('ein Sonderzeichen', any(_is_special(c) for c in password))) if not ok]
    if missing:
        raise ValueError(f'Passwort: {PASSWORD_RULE}. Es fehlt: {", ".join(missing)}.')
    if username and username.casefold() in password.casefold():
        raise ValueError('Das Passwort darf den Benutzernamen nicht enthalten.')
    if len(set(password)) < 5:
        raise ValueError('Das Passwort ist zu einfach.')


def _check_username(username):
    if not isinstance(username, str) or not re.fullmatch(r'[A-Za-z0-9._-]{3,40}', username):
        raise ValueError('Benutzername: 3–40 Zeichen (Buchstaben, Ziffern, . _ -).')


# ---------------------------------------------------------------- Einstellungen

def auth_required(conn):
    from .quality import get_setting
    return bool(get_setting(conn, 'auth_required', False))


def has_users(conn):
    return conn.execute('SELECT 1 FROM users WHERE active=1 LIMIT 1').fetchone() is not None


def user_view(row):
    return {k: row[k] for k in ('id', 'username', 'display_name', 'role', 'active', 'created_at', 'last_login_at')} | {'active': bool(row['active'])}


def status(conn, user):
    return {'auth_required': auth_required(conn), 'has_users': has_users(conn), 'user': user_view(user) if user else None, 'roles': ROLES,
            'notice': 'Ohne Login ist SignalDesk ein lokaler Einzelplatz (nur 127.0.0.1). Für Team-Betrieb Login einschalten und hinter einem TLS-Proxy betreiben.'}


# ---------------------------------------------------------------- Sitzungen

def _token_hash(token):
    return hashlib.sha256(token.encode('ascii', 'ignore')).hexdigest()


def create_session(conn, user_id, sec_stamp=''):
    token = secrets.token_urlsafe(32)
    expires = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=SESSION_HOURS)).strftime('%Y-%m-%d %H:%M:%S')
    conn.execute("DELETE FROM sessions WHERE expires_at < datetime('now')")
    conn.execute("INSERT INTO sessions(token_hash, user_id, expires_at, last_seen, sec_stamp) VALUES (?,?,?,datetime('now'),?)",
                 (_token_hash(token), user_id, expires, sec_stamp or ''))
    conn.execute("UPDATE users SET last_login_at=datetime('now') WHERE id=?", (user_id,))
    conn.commit()
    return token


def session_user(conn, cookie_header, idle_minutes=None):
    """Benutzer zur Sitzung. Mit ``idle_minutes`` (nur Mehrmandanten-Betrieb) endet eine Sitzung, die so lange unbenutzt war."""
    token = _cookie(cookie_header)
    if not token:
        return None
    th = _token_hash(token)
    user = conn.execute('''SELECT u.* FROM sessions s JOIN users u ON u.id=s.user_id
                           WHERE s.token_hash=? AND s.expires_at > datetime('now') AND u.active=1''', (th,)).fetchone()
    if user and idle_minutes and not touch_idle(conn, th, idle_minutes):
        conn.commit()
        return None
    return user


def session_stamp(conn, cookie_header):
    """Widerrufsstand, mit dem die Sitzung eröffnet wurde ('' bei Einzelplatz/Team und alten Sitzungen)."""
    token = _cookie(cookie_header)
    row = conn.execute('SELECT sec_stamp FROM sessions WHERE token_hash=?', (_token_hash(token),)).fetchone() if token else None
    return row['sec_stamp'] if row else None


def end_all_sessions(conn):
    """Alle Sitzungen dieser Datenbank beenden (AP12: nach einer Wiederherstellung gilt keine Anmeldung aus der Sicherung)."""
    return conn.execute('DELETE FROM sessions').rowcount


def end_session(conn, cookie_header):
    token = _cookie(cookie_header)
    if token:
        conn.execute('DELETE FROM sessions WHERE token_hash=?', (_token_hash(token),))
        conn.commit()


def touch_idle(conn, token_hash, idle_minutes):
    """Leerlauf einer Sitzung der Organisation prüfen und ``last_seen`` fortschreiben (höchstens einmal je Minute).

    Gibt False zurück und löscht die Sitzung, wenn sie länger als ``idle_minutes`` unbenutzt war. Eine Sitzung ohne
    ``last_seen`` (vor dem Update angelegt) gilt ab jetzt als benutzt. Gegenstück für zentrale Sitzungen: ``accounts``."""
    gone = conn.execute("DELETE FROM sessions WHERE token_hash=? AND last_seen<>'' AND last_seen < datetime('now', ?)",
                        (token_hash, f'-{int(idle_minutes)} minutes')).rowcount
    if not gone:
        conn.execute("UPDATE sessions SET last_seen=datetime('now') WHERE token_hash=? AND "
                     "(last_seen='' OR last_seen < datetime('now', '-1 minutes'))", (token_hash,))
    conn.commit()
    return not gone


def _cookie(header):
    for part in (header or '').split(';'):
        k, _, v = part.strip().partition('=')
        if k == COOKIE and re.fullmatch(r'[A-Za-z0-9_-]{20,100}', v):
            return v
    return ''


def cookie_header(token, secure=False, clear=False):
    attrs = f"{COOKIE}={'' if clear else token}; Path=/; HttpOnly; SameSite=Strict; Max-Age={0 if clear else SESSION_HOURS * 3600}"
    return attrs + ('; Secure' if secure else '')


def logout(conn, cookie_header_value):
    token = _cookie(cookie_header_value)
    if token:
        conn.execute('DELETE FROM sessions WHERE token_hash=?', (_token_hash(token),))
        conn.commit()


# ---------------------------------------------------------------- Login & Benutzer

class Throttled(PermissionError):
    """Zu viele Fehlversuche (HTTP 429)."""


class NotLoggedIn(PermissionError):
    """Anmeldung erforderlich (HTTP 401)."""


def _throttled(key):
    now = time.monotonic()
    with _FAIL_LOCK:
        fails = [t for t in _FAILS.get(key, []) if now - t < FAIL_WINDOW]
        _FAILS[key] = fails
        return len(fails) >= MAX_FAILS


def _fail(key):
    with _FAIL_LOCK:
        _FAILS.setdefault(key, []).append(time.monotonic())


def login(conn, data, client=''):
    if not isinstance(data, dict) or set(data) != {'username', 'password'} or not all(isinstance(v, str) for v in data.values()):
        raise ValueError('Erwartet: {username, password}.')
    name = data['username'].casefold()[:40]
    key = f'{tenancy.conn_key(conn)}|{name}'  # SDQ-012: Sperre je Organisation – Fehlversuche bei A sperren „admin“ bei B nicht
    if _throttled(key) or _throttled('ip:' + client):
        raise Throttled('Zu viele Fehlversuche – bitte 15 Minuten warten.')
    user = conn.execute('SELECT * FROM users WHERE username=? AND active=1', (data['username'],)).fetchone()
    ok = verify_password(data['password'], user['pw_hash'] if user else _DUMMY_HASH)  # gleiche Laufzeit ohne Benutzer
    if not user or not ok:
        _fail(key)
        _fail('ip:' + client)
        _audit(conn, 'auth', 0, 'login_fehlgeschlagen', name)
        conn.commit()
        raise NotLoggedIn('Benutzername oder Passwort falsch.')
    with _FAIL_LOCK:
        _FAILS.pop(key, None)
    if needs_rehash(user['pw_hash']):  # nur mit richtigem Passwort; bei falschem bleibt der Datensatz unverändert
        conn.execute('UPDATE users SET pw_hash=? WHERE id=?', (hash_password(data['password']), user['id']))
    _audit(conn, 'auth', user['id'], 'login', user['username'])
    return user, create_session(conn, user['id'])


def setup_admin(conn, data):
    if has_users(conn):
        raise PermissionError('Es gibt bereits Benutzer – neue Benutzer legt die Administration an.')
    return create_user(conn, {**data, 'role': 'admin'}, actor=None)


def create_user(conn, data, actor):
    if not isinstance(data, dict) or set(data) - {'username', 'password', 'display_name', 'role'}:
        raise ValueError('Erwartet: {username, password, display_name, role}.')
    _check_username(data.get('username'))
    _check_password_policy(data.get('password'), data['username'])
    if data.get('role') not in ROLES:
        raise ValueError('Rolle: ' + ', '.join(ROLES))
    name = str(data.get('display_name') or data['username']).strip()[:80]
    if conn.execute('SELECT 1 FROM users WHERE username=?', (data['username'],)).fetchone():
        raise ValueError('Benutzername ist vergeben.')
    cur = conn.execute('INSERT INTO users(username, display_name, role, pw_hash) VALUES (?,?,?,?)',
                       (data['username'], name, data['role'], hash_password(data['password'])))
    _audit(conn, 'user', cur.lastrowid, 'angelegt', f"{data['username']} ({data['role']}) durch {actor['username'] if actor else 'Ersteinrichtung'}")
    conn.commit()
    return user_view(conn.execute('SELECT * FROM users WHERE id=?', (cur.lastrowid,)).fetchone())


def _active_admins(conn, exclude=None):
    return conn.execute("SELECT COUNT(*) FROM users WHERE role='admin' AND active=1 AND id<>?", (exclude or 0,)).fetchone()[0]


def update_user(conn, user_id, data, actor):
    if not isinstance(data, dict) or not data or set(data) - {'role', 'active', 'password', 'display_name'}:
        raise ValueError('Erwartet: {role?, active?, password?, display_name?}.')
    user = conn.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone()
    if not user:
        raise LookupError('Benutzer nicht gefunden.')
    out = {}
    if 'role' in data:
        if data['role'] not in ROLES:
            raise ValueError('Rolle: ' + ', '.join(ROLES))
        out['role'] = data['role']
    if 'active' in data:
        if not isinstance(data['active'], bool):
            raise ValueError('active: true/false.')
        out['active'] = int(data['active'])
    if 'display_name' in data:
        out['display_name'] = str(data['display_name']).strip()[:80]
    if 'password' in data:
        _check_password_policy(data['password'], user['username'])
        out['pw_hash'] = hash_password(data['password'])
    demoted = user['role'] == 'admin' and (out.get('role', 'admin') != 'admin' or out.get('active', 1) == 0)
    if demoted and _active_admins(conn, exclude=user_id) == 0:
        raise ValueError('Mindestens eine aktive Administration muss bleiben.')
    conn.execute(f"UPDATE users SET {', '.join(k + '=?' for k in out)} WHERE id=?", (*out.values(), user_id))
    if 'pw_hash' in out or out.get('active') == 0:
        conn.execute('DELETE FROM sessions WHERE user_id=?', (user_id,))
    _audit(conn, 'user', user_id, 'geaendert', f"{user['username']}: {', '.join(k for k in out if k != 'pw_hash') or ''}{' Passwort' if 'pw_hash' in out else ''} durch {actor['username']}")
    conn.commit()
    return user_view(conn.execute('SELECT * FROM users WHERE id=?', (user_id,)).fetchone())


def change_password(conn, user, data):
    if not isinstance(data, dict) or set(data) != {'old_password', 'new_password'}:
        raise ValueError('Erwartet: {old_password, new_password}.')
    if not verify_password(str(data['old_password']), user['pw_hash']):
        raise PermissionError('Bisheriges Passwort falsch.')
    _check_password_policy(data['new_password'], user['username'])
    conn.execute('UPDATE users SET pw_hash=? WHERE id=?', (hash_password(data['new_password']), user['id']))
    conn.execute('DELETE FROM sessions WHERE user_id=?', (user['id'],))
    _audit(conn, 'user', user['id'], 'passwort_geaendert', user['username'])
    conn.commit()


def set_auth_required(conn, data, actor):
    from .quality import put_setting
    if not isinstance(data, dict) or set(data) != {'auth_required'} or not isinstance(data['auth_required'], bool):
        raise ValueError('Erwartet: {auth_required: true/false}.')
    if data['auth_required']:
        if not actor or actor['role'] != 'admin':
            raise PermissionError('Login einschalten: bitte zuerst als Administration anmelden.')
        if _active_admins(conn) == 0:
            raise ValueError('Zuerst eine Administration anlegen.')
    put_setting(conn, 'auth_required', data['auth_required'])
    _audit(conn, 'auth', 0, 'login_pflicht_' + ('an' if data['auth_required'] else 'aus'), actor['username'] if actor else 'lokal')
    conn.commit()
    return {'auth_required': data['auth_required']}


# ---------------------------------------------------------------- Rechte

def allowed(role, method, route):
    """Rollenrechte je Route. Lesen ist für alle angemeldeten Rollen erlaubt."""
    if (method, route) in SELF_SERVICE:
        return True
    if role == 'admin':
        return True
    if any(re.fullmatch(p, route) for p in ADMIN_ONLY) or (method, route) in ADMIN_WRITE:
        return False
    if method not in ('GET', 'HEAD') and any(re.fullmatch(p, route) for p in ADMIN_WRITE_PATTERNS):
        return False
    if any(re.fullmatch(p, route) for p in EXPORT_PATTERNS):
        return role == 'vertrieb'
    if method in ('GET', 'HEAD'):
        return True
    if role == 'lesen':
        return False
    is_accounting = bool(re.fullmatch(ACCOUNTING, route))
    if role == 'buchhaltung':
        return is_accounting
    if role == 'vertrieb':
        return not is_accounting
    return False


def route_auth(h, conn, method, route, user):
    if not route.startswith('/api/auth/'):
        return False
    secure = h.headers.get('X-Forwarded-Proto', '') == 'https'
    if route == '/api/auth/status' and method == 'GET':
        h._send(200, status(conn, user))
        return True
    if route == '/api/auth/setup' and method == 'POST':
        u = setup_admin(conn, h._body())
        token = create_session(conn, u['id'])
        h._send(201, {'user': u}, {'Set-Cookie': cookie_header(token, secure)})
        return True
    if route == '/api/auth/login' and method == 'POST':
        u, token = login(conn, h._body(), h.client_address[0] if h.client_address else '')
        h._send(200, {'user': user_view(u)}, {'Set-Cookie': cookie_header(token, secure)})
        return True
    if route == '/api/auth/logout' and method == 'POST':
        logout(conn, h.headers.get('Cookie', ''))
        h._send(200, {'logged_out': True}, {'Set-Cookie': cookie_header('', secure, clear=True)})
        return True
    if route == '/api/auth/password' and method == 'POST':
        if not user:
            raise NotLoggedIn('Nicht angemeldet.')
        change_password(conn, user, h._body())
        h._send(200, {'changed': True, 'notice': 'Passwort geändert – bitte neu anmelden.'}, {'Set-Cookie': cookie_header('', secure, clear=True)})
        return True
    if route == '/api/auth/settings' and method == 'PUT':
        if has_users(conn) and auth_required(conn) and (not user or user['role'] != 'admin'):
            raise PermissionError('Nur die Administration kann den Login ein- oder ausschalten.')
        h._send(200, set_auth_required(conn, h._body(), user))
        return True
    if route == '/api/auth/users':
        if method == 'GET':
            h._send(200, [user_view(r) for r in conn.execute('SELECT * FROM users ORDER BY username')])
            return True
        if method == 'POST':
            if has_users(conn) and (not user or user['role'] != 'admin'):
                raise PermissionError('Benutzer anlegen: bitte als Administration anmelden.')
            h._send(201, create_user(conn, h._body(), user))
            return True
    m = re.fullmatch(r'/api/auth/users/(\d+)', route)
    if m and method == 'PATCH':
        if not user or user['role'] != 'admin':
            raise PermissionError('Benutzer ändern: bitte als Administration anmelden.')
        h._send(200, update_user(conn, int(m.group(1)), h._body(), user))
        return True
    return False
