"""Suchtext → sichtbare, entfernbare Filter der Firmenliste (2.0.0-dev87, AP21, U8).

„A-Firmen überfällig mit Opt-in in Phase Angebot Maschinenbau“ wird zu: Passung A · Fälligkeit überfällig ·
Kontakterlaubnis Opt-in · Phase Angebot · Suche „maschinenbau“. Erkannt werden nur feste Wörter. Es gibt kein Sprachmodell und
keine Schätzung. Was nicht erkannt wird, bleibt als Suchtext stehen, sichtbar und entfernbar wie jeder Filter.
Werte stammen nur aus ``focus.FACETS`` und ``model.STAGES``. Unbekanntes wird nie zu einem Filter. Nur lesend: Die
Übersetzung ändert nichts und ruft nichts ab.
"""
from __future__ import annotations

import re

from .focus import FACETS
from .model import STAGES

MAX_LEN = 200
STAGE_LABELS = {'recherche': 'Recherche', 'qualifiziert': 'Qualifiziert', 'kontakt': 'Kontakt geprüft', 'antwort': 'Rückmeldung',
                'termin': 'Termin', 'angebot': 'Angebot', 'gewonnen': 'Gewonnen', 'verloren': 'Verloren', 'gesperrt': 'Gesperrt'}
FACET_LABELS = {'passung': 'Passung', 'faellig': 'Fälligkeit', 'erlaubnis': 'Kontakterlaubnis'}
VALUE_LABELS = {'faellig': {'ueber': 'überfällig', 'heute': 'heute fällig', 'woche': 'in den nächsten 7 Tagen', 'ohne': 'ohne Datum'},
                'erlaubnis': {'unbekannt': 'ungeklärt', 'opt_in': 'Opt-in', 'bestandskunde_pruefen': 'Bestandskunde (prüfen)',
                              'telefon_einzelfall': 'Telefon im Einzelfall', 'nicht_kontaktieren': 'nicht kontaktieren'}}

# (Muster, Schlüssel, Wert). Reihenfolge zählt: längere, eindeutigere Ausdrücke zuerst; ein Treffer verbraucht seinen Text.
RULES = [
    (r'(?:passung|klasse)\s*(?:ist\s*)?:?\s*([abcx])\s*(?:und|oder|,|/)\s*([abcx])\b', 'passung', None),
    (r'(?:passung|klasse)\s*(?:ist\s*)?:?\s*([abcx?])(?![\w])', 'passung', None),
    (r'\b([abc])\s*-?\s*(?:firmen|kunden|leads|kandidaten)\b', 'passung', None),
    (r'\bpassung\s+(?:unklar|unbekannt|offen)\b', 'passung', '?'),
    (r'\b(?:ausgeschlossen|ausschluss)\b', 'passung', 'X'),
    (r'\b(?:überfällig|ueberfaellig|überfaellig|ueberfällig)\b', 'faellig', 'ueber'),
    (r'\b(?:heute\s+fällig|fällig\s+heute|heute\s+faellig|faellig\s+heute)\b', 'faellig', 'heute'),
    (r'\b(?:(?:fällig\s+)?diese\s+woche(?:\s+fällig)?)\b', 'faellig', 'woche'),
    (r'\b(?:ohne\s+(?:termin|datum|nächsten\s+schritt|naechsten\s+schritt|wiedervorlage))\b', 'faellig', 'ohne'),
    (r'\b(?:opt[\s-]?in|einwilligung)\b', 'erlaubnis', 'opt_in'),
    (r'\bbestandskunden?\b', 'erlaubnis', 'bestandskunde_pruefen'),
    (r'\btelefon\s+(?:im\s+)?einzelfall\b', 'erlaubnis', 'telefon_einzelfall'),
    (r'\b(?:nicht\s+kontaktieren|kontaktsperre|gesperrte?)\b', 'erlaubnis', 'nicht_kontaktieren'),
    (r'\b(?:erlaubnis\s+(?:ungeklärt|unbekannt|offen)|ungeklärte?\s+erlaubnis)\b', 'erlaubnis', 'unbekannt'),
]
STAGE_WORDS = {'recherche': 'recherche', 'qualifiziert': 'qualifiziert', 'qualifizierte': 'qualifiziert', 'kontakt geprüft': 'kontakt',
               'rückmeldung': 'antwort', 'antwort': 'antwort', 'termin': 'termin', 'termine': 'termin', 'angebot': 'angebot',
               'angebote': 'angebot', 'gewonnen': 'gewonnen', 'gewonnene': 'gewonnen', 'verloren': 'verloren', 'verlorene': 'verloren'}
STOP = {'firmen', 'firma', 'alle', 'zeige', 'zeig', 'mir', 'mit', 'in', 'im', 'der', 'die', 'das', 'und', 'oder', 'phase', 'phasen',
        'sind', 'ist', 'nur', 'bitte', 'liste', 'filter', 'filtern', 'von', 'für', 'fuer', 'den', 'dem', 'des', 'ein', 'eine',
        'fällig', 'faellig', 'passung', 'erlaubnis', 'kontakterlaubnis', 'status', 'wo', 'welche', 'leads', 'kunden'}


def _add(found, key, value):
    allowed = STAGES if key == 'phase' else FACETS[key]
    if value in allowed and (key, value) not in found:
        found.append((key, value))


def label(key, value):
    if key == 'phase':
        return f'Phase {STAGE_LABELS.get(value, value)}'
    if key == 'suche':
        return f'Suche „{value}“'
    return f"{FACET_LABELS[key]} {VALUE_LABELS.get(key, {}).get(value, value)}"


def parse(text):
    """Text → {'filters': [{key, value, label}], 'search': str}. Die Firmenliste kennt nur eine Phase: die erste gilt."""
    t = ' ' + re.sub(r'\s+', ' ', str(text or '')[:MAX_LEN].lower()) + ' '
    found = []
    for pattern, key, value in RULES:
        for m in list(re.finditer(pattern, t)):
            values = [value] if value else [g.upper() for g in m.groups() if g]
            for v in values:
                _add(found, key, v)
            t = t.replace(m.group(0), ' ', 1)
    m = re.search(r'\bphase\s*:?\s*(' + '|'.join(sorted(map(re.escape, STAGE_WORDS), key=len, reverse=True)) + r')\b', t)
    if not m:
        m = re.search(r'\b(' + '|'.join(sorted(map(re.escape, STAGE_WORDS), key=len, reverse=True)) + r')\b', t)
    if m:
        _add(found, 'phase', STAGE_WORDS[m.group(1)])
        t = t.replace(m.group(0), ' ', 1)
    words = [w for w in re.findall(r'[\wäöüß&.-]+', t) if w not in STOP and len(w) > 1]
    search = ' '.join(words)[:80]
    filters = [{'key': k, 'value': v, 'label': label(k, v)} for k, v in found]
    if search:
        filters.append({'key': 'suche', 'value': search, 'label': label('suche', search)})
    return {'filters': filters, 'search': search, 'recognized': len(found)}


def route(h, conn, method, path, query):
    if path != '/api/suche/filter' or method != 'GET':
        return False
    h._send(200, parse((query.get('q') or [''])[0]))
    return True
