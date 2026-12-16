"""Fremder Text in Markdown-Dateien (AP22, 2.0.0-dev101, R6.9).

Markdown-Exporte (Dossier, Briefing, Kurzbericht, Abnahmeprotokoll, Kundenangebot, Recherchebericht) übernehmen Text aus Websites,
Importen und Dokumenten. Öffnet jemand die Datei in einem Programm, das HTML in Markdown darstellt, gilt dort die CSP von SignalDesk
nicht. Deshalb wird jeder eingesetzte Wert entschärft:

- eine Zeile – ein Zeilenumbruch kann keinen Absatz, keine Überschrift und keine Linkdefinition einschleusen;
- kein HTML – ``<`` vor einem Buchstaben, ``/``, ``!`` oder ``?`` wird ``&lt;`` (auch ``<javascript:…>`` ist damit kein Autolink);
- keine Links und Bilder – ``[``, ``]`` und ``\\`` bekommen einen Backslash;
- keine zusätzliche Tabellenspalte – ``|`` bekommt einen Backslash (Preistabelle im Kundenangebot).

Der Text bleibt lesbar; nur seine Wirkung als Markup fällt weg. Gegenstück im Browser: ``mdText`` in ``public/app.js``.
"""
import re

_LINES = re.compile(r'[\r\n\u2028\u2029\x0b\x0c\x85]+')
_TAG = re.compile(r'<(?=[A-Za-z/!?])')
_MARK = re.compile(r'([\\\[\]|])')


def text(value, default=''):
    """Ein fremder Wert für eine Markdown-Datei: eine Zeile, ohne HTML-Tag, ohne Link."""
    s = _LINES.sub(' ', '' if value is None else str(value)).strip()
    if not s:
        return default
    return _TAG.sub('&lt;', _MARK.sub(r'\\\1', s))
