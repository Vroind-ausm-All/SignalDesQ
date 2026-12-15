"""Adapter für die HVD-Schnittstelle des Registerportals (AP18, 2.0.0-dev100) – aus, solange sie nicht live ist.

Die Durchführungsverordnung (EU) 2023/138 zählt Unternehmensregister zu den hochwertigen Datensätzen (Anhang, Nr. 5): Grunddaten
einer Firma sollen über eine Schnittstelle frei abrufbar sein. Ein amtlicher Leseendpunkt des deutschen Registerportals samt
Spezifikation ist bis zum Stand dieses Moduls nicht veröffentlicht (Probe dev97, Recherche dev100). Darum gilt:

- ``ENDPOINT`` ist leer → ``live()`` ist falsch → jeder Abruf wird abgewiesen, bevor eine Verbindung entsteht.
- Die Quelle ``registerportal_hvd`` steht in der Source Registry als ``ungeprueft`` mit einem Platzhalter-Host (``.invalid``). Auch
  mit gesetztem Endpunkt sperrt die Registry, bis der Eigentümer die Quelle nach Prüfung freigibt (E2).
- Abgerufen wird nur über ``lead_finder.fetch_source`` (Registry, Größen- und Zeitgrenze, Offline-Modus).
- Übernommen werden nur Grunddaten der Firma (Felder der Registry) mit JSON-Pfad als Fundstelle; Vertretungsberechtigte,
  Gesellschafter und andere Personenangaben werden verworfen (Regel 5).

Die Feldzuordnung ``FELDER`` folgt den Attributnamen der Verordnung und ist eine **Annahme**, bis die Spezifikation vorliegt. Beim
Einschalten: Endpunkt und Host eintragen, ``FELDER`` und ``LOOKUP_PATH`` an der Spezifikation prüfen, Attrappen-Test anpassen,
Registry-Eintrag prüfen und freigeben lassen.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import re
import urllib.parse

from . import sources

ENDPOINT = ''          # amtlicher Leseendpunkt (https://…); leer = nicht live
SPEC_URL = ''          # veröffentlichte Spezifikation
LOOKUP_PATH = '/unternehmen?registergericht={court}&registernummer={number}'  # Annahme bis zur Spezifikation
TIMEOUT = 20
MAX_VALUE = 300

# Feld der Registry → Schlüssel in der Antwort (Attribute laut Anhang Nr. 5 der DVO (EU) 2023/138; Annahme bis zur Spezifikation)
FELDER = {
    'name': 'companyName',
    'rechtsform': 'companyLegalForm',
    'anschrift': 'companyRegisteredAddress',
    'registergericht': 'registerCourt',
    'registernummer': 'companyRegistrationNumber',
    'status': 'companyStatus',
    'eintragungsdatum': 'companyRegistrationDate',
    'euid': 'euid',
}
COURT_RE = re.compile(r'[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß .()/-]{1,59}')
NUMBER_RE = re.compile(r'(HRA|HRB|GnR|PR|VR|GsR)\s?\d{1,7}\s?[A-Z]{0,3}')


def live():
    return bool(ENDPOINT)


def status(key=None):
    """Für Einstellungen → Datenquellen: live? geprüft? an? – und warum nicht."""
    src = sources.REGISTRY[sources.HVD]
    reason = ('Der amtliche Endpunkt ist noch nicht veröffentlicht – der Adapter ist aus.' if not live() else
              '' if sources.enabled(src.id, key) else sources._reason(src))
    return {'source': src.id, 'live': live(), 'review': src.review, 'enabled': live() and sources.enabled(src.id, key),
            'reason': reason, 'fields': list(FELDER), 'spec_url': SPEC_URL}


def _clean(text):
    if isinstance(text, dict):  # Anschrift als Objekt: Teile in fester Reihenfolge
        text = ', '.join(str(text[k]).strip() for k in ('street', 'postalCode', 'city', 'country') if str(text.get(k, '')).strip())
    if isinstance(text, (str, int)) and not isinstance(text, bool) and str(text).strip():
        return re.sub(r'\s+', ' ', str(text)).strip()[:MAX_VALUE]
    return None


def parse(data):
    """Grunddaten aus einer Antwort – nur Felder aus ``FELDER``, je Wert mit JSON-Pfad. Alles andere bleibt liegen."""
    record = data
    if isinstance(data, dict) and isinstance(data.get('data'), list):
        record = data['data'][0] if data['data'] else {}
        prefix = 'data.0.'
    else:
        prefix = ''
    if not isinstance(record, dict):
        return {}
    allowed = set(sources.REGISTRY[sources.HVD].fields)
    out = {}
    for name, key in FELDER.items():
        if name in allowed and key in record:
            value = _clean(record[key])
            if value is not None:
                out[name] = {'value': value, 'json_path': prefix + key}
    return out


def lookup(conn, court, number):
    """Eine Firma nach Registergericht und Nummer abfragen. Abgewiesen, solange nicht live oder nicht freigegeben."""
    from .. import lead_finder as lf, tenancy
    if not live():
        raise sources.SourceBlocked('HVD-Schnittstelle des Registerportals ist noch nicht live – kein Abruf.', sources.HVD)
    key = tenancy.conn_key(conn)
    src = sources.assert_allowed(sources.HVD, key)
    court, number = str(court or '').strip(), re.sub(r'\s+', ' ', str(number or '').strip())
    if not COURT_RE.fullmatch(court) or not NUMBER_RE.fullmatch(number):
        raise ValueError('Registergericht (z. B. „Stuttgart“) und Nummer (z. B. „HRB 12345“) angeben.')
    url = ENDPOINT.rstrip('/') + LOOKUP_PATH.format(court=urllib.parse.quote(court, safe=''), number=urllib.parse.quote(number, safe=''))
    with tenancy.use(key) if not key.startswith(':memory:') else contextlib.nullcontext():
        data = lf.fetch_source(url, lf._user_agent(conn), timeout=TIMEOUT)
    digest = hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False).encode('utf-8')).hexdigest()
    return {'source': src.id, 'values': parse(data), 'response_sha256': digest, 'license': src.license, 'url': url}
