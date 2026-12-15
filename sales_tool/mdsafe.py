"""Text und Links sicher in Markdown-Dokumente setzen (R6.9, 2.0.0-dev101).

Markdown-Dateien aus SignalDesk (Gesprächsdossier, Kurzbericht, Angebot, Abnahmeprotokoll) enthalten Text aus fremden Quellen:
Firmennamen aus OpenStreetMap oder GLEIF, Zitate von Websites, Fundstellen. Viele Markdown-Betrachter zeigen rohes HTML und
Links an. Ohne Schutz würde aus einem Websitezitat wie ``<img src=x onerror=…>`` oder ``[Hier](javascript:…)`` beim Kunden ein
aktives Element.

- ``text``: eine Zeile ohne Zeilenumbruch; ``<`` und ``>`` als HTML-Entität (kein Tag, keine spitze Klammer als Autolink),
  ``[`` und ``]`` mit Backslash (kein Link, kein Bild, keine Referenzdefinition am Zeilenanfang). Der Text bleibt lesbar.
- ``url``: nur http(s)-Adressen mit Host, sonst leer; Leerzeichen, spitze und eckige Klammern werden kodiert.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit


def text(value) -> str:
    s = re.sub(r'[\r\n  ]+', ' ', str(value if value is not None else '')).strip()
    return s.replace('<', '&lt;').replace('>', '&gt;').replace('[', '\\[').replace(']', '\\]')


def url(value) -> str:
    s = re.sub(r'\s+', '', str(value or ''))
    try:
        parts = urlsplit(s)
    except ValueError:
        return ''
    if parts.scheme.lower() not in ('http', 'https') or not parts.hostname:
        return ''
    return s.replace('<', '%3C').replace('>', '%3E').replace('[', '%5B').replace(']', '%5D').replace('(', '%28').replace(')', '%29')
