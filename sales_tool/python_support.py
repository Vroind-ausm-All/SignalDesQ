"""Unterstützte Python-Versionen (AP02: Python 3.10 gestrichen, 2.0.0-dev75).

Entscheidung vom 26.11.2026 (E5): Python 3.10 wurde mit 2.0.0-dev68 angekündigt und im darauf folgenden Release gestrichen.
Python 3.10 bekommt seit Oktober 2026 keine Sicherheitskorrekturen mehr. Nur Standardbibliothek und Syntax, die auch ältere
Interpreter noch lesen können – der Starter (``bootstrap``) und beide Server rufen ``require`` auf, bevor etwas anderes läuft,
damit ein zu altes Python eine klare Meldung bekommt statt eines Syntax- oder Importfehlers.
"""
from __future__ import annotations

import sys

MIN_PYTHON = (3, 11)          # Pflicht seit 2.0.0-dev75
NEXT_MIN_PYTHON = (3, 11)     # derzeit keine weitere Streichung angekündigt
RECOMMENDED_PYTHON = (3, 14)  # für neue Installationen


def _v(version_info):
    return tuple((version_info or sys.version_info)[:2])


def too_old(version_info=None):
    """Meldung, wenn die laufende Version nicht mehr unterstützt wird – sonst ''."""
    v = _v(version_info)
    if v >= MIN_PYTHON:
        return ''
    return (f'SignalDesk braucht Python {MIN_PYTHON[0]}.{MIN_PYTHON[1]} oder neuer (gefunden: {v[0]}.{v[1]}; '
            f'empfohlen: {RECOMMENDED_PYTHON[0]}.{RECOMMENDED_PYTHON[1]}). Python {v[0]}.{v[1]} bekommt keine '
            'Sicherheitskorrekturen mehr. Bitte eine neuere Version installieren – die Daten bleiben erhalten, '
            'SignalDesk richtet seine Umgebung beim nächsten Start neu ein.')


def require(version_info=None):
    """Bricht mit klarer Meldung ab, wenn Python zu alt ist."""
    msg = too_old(version_info)
    if msg:
        raise SystemExit(msg)


def notice(version_info=None):
    """Hinweis, wenn die laufende Version im nächsten Release nicht mehr unterstützt wird – sonst ''."""
    v = _v(version_info)
    if v >= NEXT_MIN_PYTHON or v < MIN_PYTHON:
        return ''
    return (f'Hinweis: SignalDesk läuft mit Python {v[0]}.{v[1]}. Die nächste Version von SignalDesk braucht Python '
            f'{NEXT_MIN_PYTHON[0]}.{NEXT_MIN_PYTHON[1]} oder neuer (empfohlen: {RECOMMENDED_PYTHON[0]}.{RECOMMENDED_PYTHON[1]}).')
