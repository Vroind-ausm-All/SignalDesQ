"""Kontingente je Organisation im Server für mehrere Organisationen (R6.6, Prüfbericht F10, 2.0.0-dev82).

Eine Organisation darf die anderen nicht ausbremsen. Drei Grenzen, einstellbar für die ganze Installation mit
``betreiber … einstellung <schlüssel> <wert>`` (0 = keine Grenze):

- ``kontingent_speicher_mb``: Platz der Organisation auf dem Server – Datenbank mit WAL, Bildschirmfotos, Firmenkatalog und
  hochgeladene Dateien (ohne die Sicherungssätze des Betreibers). Ist er voll, wird jede schreibende Anfrage abgewiesen
  (HTTP 507); lesen, exportieren und löschen (DELETE) bleibt möglich. Ein Upload wird schon abgewiesen, wenn er die Grenze
  überschreiten würde.
- ``kontingent_import_mb``: hochgeladene Daten je Organisation und Kalendertag (alle Anfragekörper, also Uploads, Importe und
  Formulare; HTTP 429). Der Zähler steht in der Datenbank der Organisation (``app_settings`` ``import_usage``) und übersteht
  einen Neustart.
- ``kontingent_auftraege``: offene Arbeitsschritte der Recherche-Aufträge (wartend oder laufend, auch pausiert oder in
  Quarantäne). Ein neuer Auftrag, der die Grenze überschreiten würde, wird nicht angelegt (HTTP 429) – egal ob er aus einer
  Anfrage, dem Planer oder dem Öffnen einer Firmenakte kommt (``research.jobs.submit``).

Geprüft wird nur für Organisationen, die der Server für mehrere Organisationen bedient (``register``). Einzelplatz und
Team-Betrieb haben keine Kontingente. Die Grenze einer Organisation wirkt nur auf sie: Zähler, Speicherstand und Aufträge
stehen in ihrer eigenen Datenbank bzw. ihrem eigenen Ordner.
"""
from __future__ import annotations

import datetime as dt
import json
import threading
import time
from pathlib import Path

from . import tenancy

SETTINGS = {  # Schlüssel → (Vorgabe, kleinster Wert außer 0, größter Wert)
    'kontingent_speicher_mb': (5120, 50, 1_000_000),
    'kontingent_import_mb': (2048, 1, 100_000),
    'kontingent_auftraege': (5000, 10, 1_000_000),
}
MB = 1024 * 1024
CACHE_SECONDS = 30            # Speicherstand höchstens alle 30 s neu zählen (Ordner mit vielen Bildschirmfotos)
USAGE_KEY = 'import_usage'
CLOCK = time.monotonic        # in Tests ersetzbar
TODAY = lambda: dt.date.today().isoformat()  # noqa: E731 – in Tests ersetzbar
READ_METHODS = ('GET', 'HEAD', 'OPTIONS', 'DELETE')  # DELETE gibt Platz frei und bleibt immer erlaubt

_DIRS: dict = {}               # Datenbankschlüssel → Verzeichnis der Installation
_SIZE: dict = {}               # Datenbankschlüssel → (Zeitpunkt, Bytes)
_LOCK = threading.Lock()


class Exceeded(Exception):
    """Kontingent erschöpft. ``status``: 429 (Import, Aufträge) oder 507 (Speicher); ``kind``: speicher, import, auftraege."""

    def __init__(self, message, kind, status):
        super().__init__(message)
        self.kind, self.status = kind, status


def check_setting(key, value):
    """Prüfung für ``accounts.set_setting`` (ValueError mit Grund)."""
    _, low, high = SETTINGS[key]
    if not (value.isdigit() and (int(value) == 0 or low <= int(value) <= high)):
        raise ValueError(f'{key}: {low} bis {high}, oder 0 für keine Grenze.')


def register(db_path, directory):
    """Organisation dem Verzeichnis zuordnen (Server für mehrere Organisationen, je Organisation einmal)."""
    _DIRS[tenancy.db_key(db_path)] = directory


def unregister_all():  # Tests
    _DIRS.clear()
    _SIZE.clear()


def limits(directory):
    """Grenzen in Bytes bzw. Schritten (0 = keine Grenze)."""
    from . import accounts
    out = {}
    for key, (default, _, _) in SETTINGS.items():
        raw = str(accounts.setting(directory, key, '') or '')
        value = int(raw) if raw.isdigit() else default
        out[key] = value * MB if key.endswith('_mb') else value
    return out


# ---------------------------------------------------------------- Speicher

def _size(path):
    p = Path(path)
    try:
        if p.is_file():
            return p.stat().st_size
        if p.is_dir():
            return sum(f.stat().st_size for f in p.rglob('*') if f.is_file())
    except OSError:  # Datei verschwindet während des Zählens (Aufräumen, Windows-Sperre): zählt nicht
        pass
    return 0


def storage_bytes(db_path, fresh=False):
    """Belegter Platz der Organisation (ohne Sicherungssätze und Altdatei der Zugangsdaten), höchstens 30 s alt."""
    key = tenancy.db_key(db_path)
    with _LOCK:
        hit = _SIZE.get(key)
    if hit and not fresh and CLOCK() - hit[0] < CACHE_SECONDS:
        return hit[1]
    files = tenancy.org_files(db_path)
    total = sum(_size(p) for name, p in files.items() if name not in ('sicherungen', 'zugangsdaten_altdatei'))
    with _LOCK:
        _SIZE[key] = (CLOCK(), total)
    return total


def _reserve(db_path, length):
    """Angenommenen Upload sofort mitzählen – zwei gleichzeitige Uploads können die Grenze nicht gemeinsam überschreiten."""
    key = tenancy.db_key(db_path)
    with _LOCK:
        if key in _SIZE:
            _SIZE[key] = (_SIZE[key][0], _SIZE[key][1] + length)


# ---------------------------------------------------------------- Import je Tag

def _usage(conn):
    row = conn.execute('SELECT value_json FROM app_settings WHERE key=?', (USAGE_KEY,)).fetchone()
    try:
        data = json.loads(row[0]) if row else {}
    except ValueError:
        data = {}
    return int(data.get('bytes') or 0) if data.get('date') == TODAY() else 0


def import_today(db_path):
    from .model import connect
    with connect(db_path) as conn:
        return _usage(conn)


def _count_import(db_path, length, limit):
    """Prüft und bucht ``length`` Bytes in einer Schreibsperre (gleichzeitige Anfragen derselben Organisation)."""
    from .model import connect
    with connect(db_path) as conn:
        conn.execute('BEGIN IMMEDIATE')
        used = _usage(conn)
        if limit and used + length > limit:
            conn.rollback()
            raise Exceeded(f'Import-Kontingent der Organisation für heute erschöpft: {_mb(used)} von {_mb(limit)} hochgeladen, '
                           f'diese Anfrage hätte {_mb(length)}. Morgen geht es weiter, oder der Betreiber erhöht die Grenze.',
                           'import', 429)
        conn.execute("""INSERT INTO app_settings(key, value_json) VALUES (?,?) ON CONFLICT(key) DO UPDATE
                        SET value_json=excluded.value_json, updated_at=datetime('now')""",
                     (USAGE_KEY, json.dumps({'date': TODAY(), 'bytes': used + length})))
        conn.commit()


def _mb(n):
    return f'{n / MB:.1f} MB'.replace('.', ',')


# ---------------------------------------------------------------- Prüfungen

def check_request(directory, db_path, method, content_length):
    """Vor jeder Anfrage einer Organisation (Server für mehrere Organisationen). Wirft ``Exceeded``."""
    if method in READ_METHODS:
        return
    raw = str(content_length or '0')
    length = int(raw) if raw.isdigit() else 0
    lim = limits(directory)
    if lim['kontingent_speicher_mb']:
        used = storage_bytes(db_path)
        if used + length > lim['kontingent_speicher_mb']:
            raise Exceeded(f'Speicher-Kontingent der Organisation erschöpft: {_mb(used)} von {_mb(lim["kontingent_speicher_mb"])} '
                           'belegt' + (f', die Anfrage bringt {_mb(length)} dazu' if length >= 64 * 1024 else '') + '. Lesen, exportieren '
                           'und löschen geht weiter; für neue Daten bitte Platz schaffen oder den Betreiber fragen.', 'speicher', 507)
    if length:
        _count_import(db_path, length, lim['kontingent_import_mb'])
        _reserve(db_path, length)


def check_tasks(conn, new):
    """Vor dem Anlegen eines Auftrags mit ``new`` Schritten (research.jobs.submit). Wirft ``Exceeded``."""
    key = tenancy.conn_key(conn)
    directory = _DIRS.get(key)
    if directory is None:
        return
    lim = limits(directory)
    if lim['kontingent_auftraege']:
        open_ = conn.execute("SELECT COUNT(*) FROM research_tasks WHERE status IN ('queued','running')").fetchone()[0]
        if open_ + new > lim['kontingent_auftraege']:
            raise Exceeded(f'Auftrags-Kontingent der Organisation erreicht: {open_} offene Arbeitsschritte, Grenze '
                           f'{lim["kontingent_auftraege"]}, dieser Auftrag hätte {new}. Bitte warten, bis Aufträge fertig sind, '
                           'oder Aufträge abbrechen.', 'auftraege', 429)
    if lim['kontingent_speicher_mb'] and storage_bytes(key) > lim['kontingent_speicher_mb']:
        raise Exceeded('Speicher-Kontingent der Organisation erschöpft – keine neuen Aufträge, bis Platz frei ist.', 'speicher', 507)


def usage(directory, db_path, fresh=False):
    """Stand für Oberfläche und Betreiber: Grenze, Verbrauch und Rest je Kontingent (0 = keine Grenze)."""
    from .model import connect
    lim = limits(directory)
    with connect(db_path) as conn:
        tasks = conn.execute("SELECT COUNT(*) FROM research_tasks WHERE status IN ('queued','running')").fetchone()[0] \
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name='research_tasks'").fetchone() else 0
        imported = _usage(conn)
    used = {'kontingent_speicher_mb': storage_bytes(db_path, fresh), 'kontingent_import_mb': imported, 'kontingent_auftraege': tasks}
    return {key: {'grenze': lim[key], 'belegt': used[key], 'rest': max(0, lim[key] - used[key]) if lim[key] else None,
                  'einheit': 'Bytes' if key.endswith('_mb') else 'Arbeitsschritte'} for key in SETTINGS}
