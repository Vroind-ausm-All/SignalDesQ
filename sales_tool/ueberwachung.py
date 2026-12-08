"""Überwachung und Alarm einer Installation für mehrere Organisationen (2.0.0-dev88, AP15: R6.8, R7.4, F12).

- **Protokoll-Anker extern ablegen** (``store_anchor``): Der Stand der Hash-Kette (``audit_trail.anchor``) kommt als JSON-Datei in
  einen Ordner außerhalb des Datenordners (eigener Datenträger, eingehängter Speicher). Vorher wird die Kette gegen den
  zuletzt abgelegten Anker geprüft: Fehlt seitdem ein Eintrag am Ende oder wurde einer verändert, entsteht kein neuer Anker,
  und das Ergebnis ist ein Fehler (der alte Anker bleibt der Beweis). Vorhandene Anker werden nie überschrieben.
- **Zustand sammeln** (``collect``): ``ops.readiness`` (Verzeichnis, Organisationen, Speicher, letzte geprüfte Sicherung) plus
  Anker – keiner abgelegt, älter als ``MAX_ANCHOR_AGE_HOURS`` oder passt nicht mehr zur Kette. Jede Prüfung, die nicht „ok“
  ist, gilt als Alarm, auch die ausbleibende Sicherung (in ``/readyz`` nur eine Warnung).
- **Alarm melden** (``notify``): immer als JSON-Zeile in ``<root>/alarme.jsonl`` und über den Rückgabewert (systemd meldet einen
  fehlgeschlagenen Lauf); optional per HTTPS-POST an einen Webhook des Betreibers (``SIGNALDESK_ALARM_WEBHOOK``, nie auf der
  Befehlszeile). Gemeldet wird ein Zustandswechsel (neuer Alarm, anderes Problem, Entwarnung) und ein anhaltender Alarm
  erneut nach ``REPEAT_HOURS``. Kein Mailversand, keine Nachrichtendienste aus dem Programm (Regel 4): Wohin der Webhook
  weiterleitet, entscheidet der Betreiber.

Die Meldung enthält nur Prüfungsnamen, Stufe und kurze Angaben ohne Kennungen der Organisationen, ohne Personendaten und ohne
Geheimnisse; vom Webhook wird nur der Hostname protokolliert, nie die Adresse mit ihrem Token.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlsplit

from . import __version__, audit_trail, ops

FORMAT = 'signaldesk-alarm-1'
ANCHOR_RE = re.compile(r'^protokoll-anker-(\d{8}-\d{6})(-\d+)?\.json$')
MAX_ANCHOR_AGE_HOURS = 26  # täglich abgelegt plus Puffer, wie die Sicherung
REPEAT_HOURS = 24
STATE_FILE = 'alarm-zustand.json'
LOG_FILE = 'alarme.jsonl'
WEBHOOK_ENV = 'SIGNALDESK_ALARM_WEBHOOK'
TIMEOUT = 10


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _iso(t):
    return t.strftime('%Y-%m-%dT%H:%M:%SZ')


# ---------------------------------------------------------------- Protokoll-Anker (F12)

def _anchor_dir(directory, dest):
    folder = Path(dest).expanduser().resolve()
    root = Path(directory.root).resolve()
    if folder == root or root in folder.parents:
        raise ValueError('Der Ablageort für Protokoll-Anker muss außerhalb des Datenordners liegen (anderer Datenträger oder Speicher).')
    return folder


def latest_anchor(dest):
    """(Pfad, Inhalt) des jüngsten Ankers im Ordner oder (None, None). Unlesbare Dateien zählen als Fehler, nicht als „kein Anker“."""
    folder = Path(dest).expanduser()
    if not folder.is_dir():
        return None, None
    names = sorted((f for f in folder.iterdir() if ANCHOR_RE.match(f.name)), key=lambda f: f.name)
    if not names:
        return None, None
    path = names[-1]
    return path, json.loads(path.read_text(encoding='utf-8'))


def store_anchor(directory, dest):
    """Kette gegen den letzten abgelegten Anker prüfen, dann den neuen Stand ablegen (nie überschreiben)."""
    folder = _anchor_dir(directory, dest)
    folder.mkdir(parents=True, exist_ok=True)
    prev_path, prev = latest_anchor(folder)
    check = audit_trail.verify_anchor(directory, prev) if prev else audit_trail.verify(directory)
    if not check['ok']:
        return {'ok': False, 'datei': None, 'vorheriger_anker': prev_path.name if prev_path else None, 'pruefung': check}
    anchor = audit_trail.anchor(directory)
    stamp = _now().strftime('%Y%m%d-%H%M%S')
    path, n = folder / f'protokoll-anker-{stamp}.json', 1
    while path.exists():
        n += 1
        path = folder / f'protokoll-anker-{stamp}-{n}.json'
    tmp = folder / f'.{path.name}.unfertig'
    tmp.write_text(json.dumps(anchor, ensure_ascii=False, indent=1), encoding='utf-8')
    os.replace(tmp, path)
    return {'ok': True, 'datei': str(path), 'vorheriger_anker': prev_path.name if prev_path else None, 'anker': anchor, 'pruefung': check}


# ---------------------------------------------------------------- Zustand

def collect(directory, backup_target=None, anchor_dir=None, now=None):
    """Alle Prüfungen ohne Kennungen der Organisationen. ``status``: ``ok`` oder ``alarm``."""
    now = now or _now()
    checks = list(ops.readiness(directory, detail=False, backup_target=backup_target)['checks'])
    if anchor_dir:
        try:
            path, saved = latest_anchor(_anchor_dir(directory, anchor_dir))
            if saved is None:
                checks.append({'name': 'anker', 'ok': False, 'level': 'fehler', 'info': 'noch kein Protokoll-Anker abgelegt'})
            else:
                res = audit_trail.verify_anchor(directory, saved)
                created = dt.datetime.fromisoformat(saved['created_at'].replace('Z', '+00:00'))
                age = (now - created).total_seconds() / 3600
                if not res['ok']:
                    checks.append({'name': 'anker', 'ok': False, 'level': 'fehler', 'info': res['reason']})
                elif age > MAX_ANCHOR_AGE_HOURS:
                    checks.append({'name': 'anker', 'ok': False, 'level': 'warnung', 'info': f'letzter Anker vor {age:.0f} h'})
                else:
                    checks.append({'name': 'anker', 'ok': True, 'level': 'ok', 'info': f'letzter Anker vor {age:.0f} h'})
        except (OSError, ValueError, KeyError) as exc:
            checks.append({'name': 'anker', 'ok': False, 'level': 'fehler', 'info': f'Ablageort nicht lesbar ({exc.__class__.__name__})'})
    problems = [c for c in checks if not c['ok']]
    return {'status': 'alarm' if problems else 'ok', 'version': __version__, 'checks': checks,
            'probleme': [{'name': c['name'], 'level': c['level'], 'info': c['info']} for c in problems]}


# ---------------------------------------------------------------- Melden

def check_webhook(url):
    """HTTPS an einen öffentlichen Server; HTTP nur an 127.0.0.1/localhost (Weiterleitung auf demselben Rechner). Wirft ValueError."""
    if not isinstance(url, str) or not url or len(url) > 1000:
        raise ValueError('Webhook-Adresse fehlt oder ist zu lang.')
    p = urlsplit(url.strip())
    local = p.hostname in ('127.0.0.1', 'localhost', '::1')
    if p.scheme != 'https' and not (p.scheme == 'http' and local):
        raise ValueError('Webhook nur über HTTPS (HTTP nur an 127.0.0.1).')
    if not p.hostname:
        raise ValueError('Webhook-Adresse unvollständig.')
    if not local:
        from .research.safe_urls import check_url, resolve_public
        from .website_analyzer import CrawlError
        try:
            if p.port not in (None, 443):  # die Ausgangsregeln (deploy/egress) erlauben HTTPS nur auf 443
                raise ValueError('nur Port 443')
            check_url(f'https://{p.hostname}/', ports=(443,))
            resolve_public(p.hostname, 443)
        except (CrawlError, ValueError) as exc:
            raise ValueError(f'Webhook: nur öffentliche Server erlaubt ({exc}).') from exc
    return url.strip(), p.hostname


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # Weiterleitungen nicht folgen – das Ziel ist fest eingestellt
        return None


def _post(url, payload):
    req = urllib.request.Request(url, method='POST', data=json.dumps(payload, ensure_ascii=False).encode('utf-8'),
                                 headers={'Content-Type': 'application/json; charset=utf-8', 'User-Agent': 'SignalDesk-Alarm'})
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=TIMEOUT) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def _load_state(root):
    try:
        return json.loads((Path(root) / STATE_FILE).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def _key(result):
    return sorted(f"{p['name']}:{p['level']}" for p in result['probleme'])


def notify(directory, result, webhook=None, now=None, repeat_hours=REPEAT_HOURS, kind=None):
    """Meldung bei Zustandswechsel oder anhaltendem Alarm nach ``repeat_hours``; ``kind='test'`` meldet immer (Alarmkette prüfen).

    Rückgabe: {'gesendet': bool, 'grund', 'meldung', 'protokoll': Pfad, 'webhook': {...} oder None, 'ok': bool}.
    ``ok`` ist False, wenn der Webhook nicht angenommen hat (dann wird beim nächsten Lauf erneut gemeldet)."""
    now = now or _now()
    root = Path(directory.root)
    state = _load_state(root)
    key, last_status = _key(result), state.get('status', 'ok')
    if kind == 'test':
        status, reason = 'test', 'Probe der Alarmkette'
    elif result['status'] == 'alarm':
        last_sent = state.get('gesendet_at')
        due = not last_sent or (now - dt.datetime.fromisoformat(last_sent.replace('Z', '+00:00'))).total_seconds() / 3600 >= repeat_hours
        if last_status != 'alarm' or state.get('key') != key:
            status, reason = 'alarm', 'neuer Alarm'
        elif due or not state.get('zugestellt', True):
            status, reason = 'alarm', 'Alarm hält an'
        else:
            return {'gesendet': False, 'grund': 'bereits gemeldet', 'ok': True, 'webhook': None, 'meldung': None}
    elif last_status == 'alarm':
        status, reason = 'entwarnung', 'alle Prüfungen wieder in Ordnung'
    else:
        return {'gesendet': False, 'grund': 'alles in Ordnung', 'ok': True, 'webhook': None, 'meldung': None}
    message = {'format': FORMAT, 'at': _iso(now), 'status': status, 'grund': reason, 'version': result.get('version', __version__),
               'probleme': result['probleme'] if status != 'test' else []}
    out = {'gesendet': True, 'grund': reason, 'meldung': message, 'protokoll': str(root / LOG_FILE), 'webhook': None, 'ok': True}
    if webhook:
        try:
            url, host = check_webhook(webhook)
            code = _post(url, message)
            out['webhook'] = {'host': host, 'status': code, 'ok': 200 <= code < 300}
        except (ValueError, urllib.error.URLError, TimeoutError, OSError) as exc:
            reason_text = getattr(exc, 'reason', exc)
            out['webhook'] = {'host': urlsplit(str(webhook)).hostname or '', 'status': None, 'ok': False,
                              'fehler': str(reason_text)[:200].replace(str(webhook), '<webhook>')}
        out['ok'] = out['webhook']['ok']
    line = {**message, 'webhook': {k: v for k, v in (out['webhook'] or {}).items()} or None}
    with open(root / LOG_FILE, 'a', encoding='utf-8') as f:
        f.write(json.dumps(line, ensure_ascii=False) + '\n')
    if status != 'test':
        new_state = {'status': 'alarm' if status == 'alarm' else 'ok', 'key': key if status == 'alarm' else [], 'zugestellt': out['ok'],
                     'gesendet_at': _iso(now)}
        tmp = root / f'.{STATE_FILE}.unfertig'
        tmp.write_text(json.dumps(new_state, ensure_ascii=False), encoding='utf-8')
        os.replace(tmp, root / STATE_FILE)
    return out


def run(directory, backup_target=None, anchor_dir=None, webhook=None, now=None):
    """Ein Überwachungslauf (Timer): sammeln, bei Bedarf melden. Rückgabewert 1 bei Alarm oder nicht zugestellter Meldung."""
    result = collect(directory, backup_target, anchor_dir, now=now)
    sent = notify(directory, result, webhook=webhook, now=now)
    code = 0 if result['status'] == 'ok' and sent['ok'] else 1
    return {**result, 'meldung': sent}, code
