"""Lead-Finder (v1.1): neue Unternehmen aus offen lizenzierten Quellen finden.

Leitplanken
- Nur Quellen mit offener Lizenz und offizieller/geduldeter Schnittstelle werden automatisch
  abgefragt (Wikidata CC0, OpenStreetMap ODbL, GLEIF CC0, TED-Ausschreibungen).
  Register, Branchenbücher und soziale Netzwerke werden nicht automatisiert ausgelesen,
  sondern nur als manuell zu öffnende Links angeboten.
- Datensparsam: gespeichert werden ausschließlich Unternehmensdaten (Name, Website,
  Anschrift, Branche, Größe, Registerangabe). Keine Personennamen, keine E-Mail-Adressen,
  keine Telefonnummern. Einträge ohne Rechtsformzusatz (z. B. Einzelunternehmen, deren
  Name eine natürliche Person ist) werden standardmäßig ausgefiltert.
- Höfliche Nutzung: identifizierender User-Agent, Ergebnis-Cache (24 h), Mindestabstand
  und Tageslimit je Quelle.
- Ein gefundener Treffer ist keine Kontakterlaubnis. Übernommene Leads starten mit
  Rechtsstatus „unbekannt“.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sqlite3
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from . import __version__

TIMEOUT = 30
CACHE_HOURS = 24
MIN_SECONDS_BETWEEN_RUNS = 10
DAILY_LIMIT_PER_SOURCE = 40
MAX_RESULTS = 200

LEGAL_FORM_RE = re.compile(
    r'(?<![\w.])(GmbH|gGmbH|AG|SE|KGaA|KG|OHG|oHG|UG|PartG mbB|PartG|eG|e\.\s?V\.|e\.\s?K\.|mbH|GbR|Ltd\.?|Limited|S\.?A\.?|B\.?V\.?|Inc\.?|LLC|S\.?à\s?r\.?l\.?)(?![\w])'
    r'|\(haftungsbeschränkt\)', re.IGNORECASE)
PLACE_RE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9 .\-/()]{2,80}$")
KEYWORD_RE = re.compile(r"^[A-Za-zÀ-ÖØ-öø-ÿ0-9 &.\-]{0,60}$")

SOURCES = {
    'wikidata': {
        'title': 'Wikidata – Unternehmen nach Ort & Branche', 'license': 'CC0 1.0', 'ampel': 'gruen',
        'attribution': 'Daten: Wikidata (CC0)', 'url': 'https://query.wikidata.org/',
        'good_for': 'Bekanntere Mittelständler und Konzerne mit Website, Branche und Mitarbeiterzahl.',
        'limits': 'Kleine Firmen fehlen oft; Angaben teils veraltet – vor Nutzung auf der Firmenwebsite prüfen.',
        'freshness': 'Live-Abfrage; Einträge pflegen Freiwillige, Änderungsdatum je Eintrag sehr unterschiedlich.',
        'provider_limits': 'Öffentlicher SPARQL-Dienst: Abfragezeit höchstens 60 s, bei Überlast Fehler 429/503.',
        'cost': 'kostenlos', 'personal_data': 'keine übernommen (Personen, Telefon, E-Mail werden verworfen)',
    },
    'osm': {
        'title': 'OpenStreetMap – Firmen & Büros mit Website im Ort', 'license': 'ODbL 1.0', 'ampel': 'gruen',
        'attribution': '© OpenStreetMap-Mitwirkende (ODbL)', 'url': 'https://overpass-api.de/',
        'good_for': 'Lokale Firmen, Büros, Handwerk und Kanzleien in einer Stadt – gut für regionale Akquise.',
        'limits': 'Vollständigkeit schwankt je Region. Bei Weitergabe der Datenbank gilt ODbL (Namensnennung, Share-Alike).',
        'freshness': 'Live-Abfrage; OSM-Änderungen sind meist nach Minuten sichtbar, gepflegt wird regional sehr unterschiedlich.',
        'provider_limits': 'Öffentliche Overpass-Server: Fair Use (Richtwert < 10.000 Abfragen, < 1 GB je Tag), häufig überlastet – '
                           'Alternative: lokaler OSM-Auszug unter „Finden“.',
        'cost': 'kostenlos', 'personal_data': 'Einträge ohne Rechtsform werden standardmäßig ausgefiltert (mögliche Einzelpersonen)',
    },
    'gleif': {
        'title': 'GLEIF – amtlich geprüfte Firmendaten (LEI)', 'license': 'CC0 1.0', 'ampel': 'gruen',
        'attribution': 'Daten: GLEIF (CC0)', 'url': 'https://api.gleif.org/',
        'good_for': 'Exakter Firmenname, Rechtsform, Anschrift und Handelsregisternummer – ideal zum Verifizieren und für Rechnungsadressen.',
        'limits': 'Nur Firmen mit LEI (typisch: Firmen mit Bank-/Wertpapiergeschäft); keine Website, keine Branche.',
        'freshness': 'Täglich aktualisiert; jeder LEI-Eintrag wird mindestens jährlich von der ausgebenden Stelle geprüft.',
        'provider_limits': 'Öffentliche API ohne Schlüssel; GLEIF nennt ein Limit von 60 Anfragen je Minute.',
        'cost': 'kostenlos', 'personal_data': 'keine (nur juristische Personen)',
    },
    'ted': {
        'title': 'TED – öffentliche Ausschreibungen (Web, Design, Software)', 'license': 'CC BY 4.0 / Metadaten CC0', 'ampel': 'gruen',
        'attribution': 'Quelle: TED – Tenders Electronic Daily, © Europäische Union', 'url': 'https://ted.europa.eu/',
        'good_for': 'Konkrete, ausgeschriebene Aufträge öffentlicher Auftraggeber – kein Werbekontakt nötig, man bewirbt sich.',
        'limits': 'Nur EU-weite (oberschwellige) Verfahren. Unterschwellige Vergaben stehen auf oeffentlichevergabe.de bzw. Landesportalen.',
        'freshness': 'Werktäglich neue Bekanntmachungen.',
        'provider_limits': 'Suche anonym ohne Schlüssel; Begrenzung durch das Amt für Veröffentlichungen der EU möglich.',
        'cost': 'kostenlos', 'personal_data': 'Kontaktpersonen der Vergabestelle werden nicht übernommen',
    },
}

CPV_PRESETS = {
    'web': ('Websites & Webentwicklung', ['72413000', '72212224', '72415000']),
    'design': ('Grafik- & Kommunikationsdesign', ['79822500', '79415200', '79342000']),
    'software': ('Software & Apps', ['72262000', '72212000', '72230000']),  # v1.14: 48000000 (Lizenzkauf) war zu breit
    'marketing': ('Marketing & Werbung', ['79341000', '79342000', '79340000']),
}
OSM_CATEGORIES = {
    'alle_buero': ('Alle Büros / Firmen', [('office', None)]),
    'firmen': ('Unternehmen (office=company)', [('office', 'company')]),
    'it': ('IT & Software', [('office', 'it'), ('office', 'telecommunication')]),
    'ingenieur': ('Ingenieur- & Architekturbüros', [('office', 'engineer'), ('office', 'architect')]),
    'beratung': ('Beratung, Steuer, Recht', [('office', 'consulting'), ('office', 'tax_advisor'), ('office', 'lawyer'), ('office', 'accountant')]),
    'handwerk': ('Handwerk & Produktion', [('craft', None), ('industrial', None)]),
    'immobilien': ('Immobilien & Versicherungen', [('office', 'estate_agent'), ('office', 'insurance'), ('office', 'property_management')]),
}

# Nicht automatisieren – nur manuell nutzen (Begründung in docs/LEADQUELLEN_V11.md)
MANUAL_SOURCES = [
    {'name': 'Handelsregister', 'ampel': 'gelb', 'why': 'Einsicht für jeden frei, aber laut Nutzungsordnung höchstens 60 Abrufe pro Stunde und keine Massenabfragen. Gut zum Prüfen einzelner Firmen.',
     'link': 'https://www.handelsregister.de/rp_web/normalesuche/welcome.xhtml'},
    {'name': 'Unternehmensregister / Bundesanzeiger', 'ampel': 'gelb', 'why': 'Jahresabschlüsse liefern Größe und Entwicklung. Nur manuell und einzeln abrufen.',
     'link': 'https://www.unternehmensregister.de/'},
    {'name': 'Bekanntmachungsservice (unterschwellige Vergaben)', 'ampel': 'gruen', 'why': 'Offizielle Suche des Bundes über alle Vergaben, frei zugänglich. Eine offene Lese-API ist bislang nicht dokumentiert – daher manuell.',
     'link': 'https://www.oeffentlichevergabe.de/'},
    {'name': 'Jobbörse der Bundesagentur für Arbeit', 'ampel': 'gelb', 'why': 'Stellenanzeigen sind starke Signale (neue Marketing-/IT-Stelle). Die oft genutzte API ist inoffiziell – nur manuell suchen, Signal mit Quelle bei der Firma erfassen.',
     'link_template': 'https://www.arbeitsagentur.de/jobsuche/suche?was={keyword}&wo={place}'},
    {'name': 'North Data, Echobot, Implisense u. a.', 'ampel': 'gruen', 'why': 'Lizenzierte Anbieter: legal automatisierbar mit Vertrag/API-Key (kostenpflichtig). Für Skalierung die sauberste Option.',
     'link': 'https://www.northdata.de/'},
    {'name': 'OpenCorporates', 'ampel': 'gelb', 'why': 'API nur mit Key; kostenfrei nur für Open-Data-Projekte, sonst Lizenz. Share-Alike-Pflicht beachten.',
     'link': 'https://opencorporates.com/'},
    {'name': 'Gelbe Seiten, Das Örtliche, 11880', 'ampel': 'rot', 'why': 'AGB untersagen das Auslesen; Datenbanken sind durch das Datenbankherstellerrecht (§ 87b UrhG) geschützt. Nur einzeln nachschlagen.',
     'link': 'https://www.gelbeseiten.de/'},
    {'name': 'LinkedIn / XING', 'ampel': 'rot', 'why': 'Automatisiertes Auslesen verstößt gegen die Nutzungsbedingungen; Profile sind personenbezogene Daten. Nur manuell und gezielt.',
     'link_template': 'https://www.google.com/search?q=site%3Alinkedin.com%2Fcompany+{keyword}+{place}'},
    {'name': 'Google Maps', 'ampel': 'rot', 'why': 'Scraping untersagt. Die offizielle Places-API ist kostenpflichtig und erlaubt nur eingeschränkte Speicherung.',
     'link_template': 'https://www.google.com/maps/search/{keyword}+{place}'},
    {'name': 'Messe-Ausstellerverzeichnisse, IHK-Firmenlisten', 'ampel': 'gelb', 'why': 'Sehr gute Zielgruppen-Listen, aber meist AGB-/Datenbankschutz. Manuell auswählen, nicht massenhaft kopieren.',
     'link': None},
]


class SourceError(Exception):
    def __init__(self, message, retry_after=None, retryable=None):
        super().__init__(message)
        self.retry_after = retry_after
        # Überlastung/Zeitüberschreitung: später erneut versuchen lohnt sich
        self.retryable = retryable if retryable is not None else bool(
            re.search(r'HTTP (429|502|503|504)|überlastet|nicht erreichbar|timed out|capacity', message, re.I))


# ---------------------------------------------------------------- Schema

def init_lead_finder(conn):
    conn.executescript('''
      CREATE TABLE IF NOT EXISTS discovery_runs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        source TEXT NOT NULL, params_json TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'running',
        result_count INTEGER NOT NULL DEFAULT 0, filtered_count INTEGER NOT NULL DEFAULT 0,
        error TEXT NOT NULL DEFAULT '', created_at TEXT NOT NULL DEFAULT (datetime('now')), finished_at TEXT NOT NULL DEFAULT ''
      );
      CREATE TABLE IF NOT EXISTS discovery_candidates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        run_id INTEGER NOT NULL REFERENCES discovery_runs(id) ON DELETE CASCADE,
        source TEXT NOT NULL, external_id TEXT NOT NULL DEFAULT '',
        name TEXT NOT NULL, website TEXT NOT NULL DEFAULT '', street TEXT NOT NULL DEFAULT '',
        zip TEXT NOT NULL DEFAULT '', city TEXT NOT NULL DEFAULT '', country TEXT NOT NULL DEFAULT 'DE',
        industry TEXT NOT NULL DEFAULT '', employees INTEGER NOT NULL DEFAULT 0, legal_form TEXT NOT NULL DEFAULT '',
        register_id TEXT NOT NULL DEFAULT '', signal_type TEXT NOT NULL DEFAULT 'kein_signal',
        signal_note TEXT NOT NULL DEFAULT '', signal_date TEXT NOT NULL DEFAULT '',
        source_url TEXT NOT NULL DEFAULT '', license TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'neu', duplicate_lead_id INTEGER, lead_id INTEGER REFERENCES leads(id) ON DELETE SET NULL,
        created_at TEXT NOT NULL DEFAULT (datetime('now'))
      );
      CREATE INDEX IF NOT EXISTS idx_discovery_cand_lead ON discovery_candidates(lead_id) WHERE lead_id IS NOT NULL;
      CREATE INDEX IF NOT EXISTS idx_discovery_cand_run ON discovery_candidates(run_id);
      CREATE INDEX IF NOT EXISTS idx_discovery_runs_source ON discovery_runs(source, created_at);
    ''')

    if 'retrieved_at' not in {r[1] for r in conn.execute('PRAGMA table_info(discovery_candidates)')}:
        conn.execute("ALTER TABLE discovery_candidates ADD COLUMN retrieved_at TEXT NOT NULL DEFAULT ''")


def lead_origins(conn):
    """Erster übernommener Quelleneintrag je Firma, in einer Abfrage für die Liste."""
    origins = {}
    for row in conn.execute("""SELECT lead_id, source, license, retrieved_at, source_url FROM discovery_candidates
            WHERE lead_id IS NOT NULL AND status='uebernommen' ORDER BY lead_id, id"""):
        if row['lead_id'] not in origins:
            origins[row['lead_id']] = dict(row)
    return origins


# ---------------------------------------------------------------- HTTP

def _user_agent(conn):
    contact = ''
    row = conn.execute('SELECT website, email FROM company_settings WHERE id=1').fetchone() if conn else None
    if row:
        contact = row['website'] or row['email'] or ''
    return f'SignalDesk/{__version__} (lokales B2B-Recherchetool{"; " + contact if contact else ""})'


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """AP18: Mit Schlüssel keiner Weiterleitung folgen – urllib nähme die Schlüssel-Kopfzeile sonst zu jedem Ziel mit."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise SourceError(f'Quelle leitet weiter (HTTP {code}) – mit Schlüssel wird keiner Weiterleitung gefolgt.', retryable=False)


def _http(url, user_agent, data=None, content_type=None, accept='application/json', timeout=None, auth=None):
    from . import netpolicy
    if netpolicy.offline():
        raise SourceError(netpolicy.MESSAGE.format(what='die Abfrage offener Quellen'))
    headers = {'User-Agent': user_agent, 'Accept': accept}
    if content_type:
        headers['Content-Type'] = content_type
    if auth:  # AP18: Schlüssel eines Lizenzanbieters – nur als Kopfzeile, nie in der Adresse, nie in Meldungen
        headers.update(auth)
    req = urllib.request.Request(url, data=data, headers=headers, method='POST' if data is not None else 'GET')
    try:
        opener = urllib.request.build_opener(_NoRedirect) if auth else None
        with (opener.open if opener else urllib.request.urlopen)(req, timeout=timeout or TIMEOUT) as resp:
            raw = resp.read(8_000_001)
            if len(raw) > 8_000_000:
                raise SourceError('Antwort zu groß – Suche bitte eingrenzen.')
            return json.loads(raw.decode('utf-8'))
    except urllib.error.HTTPError as exc:
        detail = exc.read(40000).decode('utf-8', 'replace')  # Wikimedia nennt den Grund erst nach langem CSS-Block
        if exc.code == 429:
            ra = (exc.headers or {}).get('Retry-After', '') if hasattr(exc, 'headers') else ''
            outage = bool(re.search(r'rate-limiting to 1 req|during active .{0,20}outage', detail, re.I))
            err = SourceError('Die Quelle meldet zu viele Anfragen (HTTP 429)'
                              + (' – sie ist gerade gestört und erlaubt nur 1 Anfrage pro Minute.' if outage else '. Bitte später erneut versuchen.'),
                              retry_after=int(ra) if str(ra).isdigit() else None)
            err.outage = outage
            raise err from exc
        raise SourceError(f'Quelle antwortet mit HTTP {exc.code}: {re.sub(r"<[^>]+>", " ", detail)[:300].strip()}') from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise SourceError(f'Quelle nicht erreichbar ({getattr(exc, "reason", exc)}). Internetverbindung/Firewall prüfen.') from exc
    except json.JSONDecodeError as exc:
        raise SourceError('Quelle lieferte keine gültigen JSON-Daten.') from exc


FETCH = _http  # in Tests ersetzbar


def fetch_source(url, user_agent, **kw):
    """R1.1: jeder Abruf einer offenen Schnittstelle geht hier durch – erst die Source Registry, dann FETCH."""
    from .research import sources
    try:
        src = sources.check_api_url(url)
        if src.key and not kw.get('auth'):  # AP18: Lizenzquelle ohne Schlüssel – nie anfragen
            raise sources.SourceBlocked(f'{src.title}: ohne Schlüssel kein Abruf.', src.id)
        if not src.key and kw.get('auth'):  # Schlüssel nur an die Quelle, für die er hinterlegt ist
            raise sources.SourceBlocked(f'{src.title}: nimmt keinen Schlüssel an.', src.id)
    except sources.SourceBlocked as exc:
        err = SourceError(str(exc), retryable=False)
        err.blocked = True
        raise err from exc
    return FETCH(url, user_agent, **kw)
SLEEP = __import__('time').sleep


# ---------------------------------------------------------------- Normalisierung

def normalize_domain(url):
    if not url:
        return ''
    if '://' not in url:
        url = 'https://' + url
    host = (urllib.parse.urlparse(url).hostname or '').lower()
    return host[4:] if host.startswith('www.') else host


def normalize_name(name):
    s = (name or '').casefold()
    s = LEGAL_FORM_RE.sub(' ', s)
    s = re.sub(r'&\s*co\.?', ' ', s)
    return re.sub(r'[^a-z0-9äöüß]+', '', s)


def clean_website(url):
    url = (url or '').strip()
    if not url:
        return ''
    if not re.match(r'^https?://', url, re.I):
        url = 'https://' + url
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme not in ('http', 'https') or not parsed.hostname or '.' not in parsed.hostname:
        return ''
    return f'{parsed.scheme}://{parsed.hostname}{parsed.path if parsed.path not in ("", "/") else ""}'[:300]


def legal_form_of(name):
    match = LEGAL_FORM_RE.search(name or '')
    return match.group(0) if match else ''


def _place(value, key='Ort'):
    value = (value or '').strip()
    if not PLACE_RE.fullmatch(value):
        raise ValueError(f'{key}: 2–80 Zeichen, nur Buchstaben, Ziffern, Leerzeichen und - . / ( ).')
    return value


def _keyword(value):
    value = (value or '').strip()
    if not KEYWORD_RE.fullmatch(value):
        raise ValueError('Stichwort: höchstens 60 Zeichen, keine Sonderzeichen.')
    return value


def _limit(value, default=100):
    value = default if value in (None, '') else value
    if isinstance(value, bool) or type(value) is not int or not 1 <= value <= MAX_RESULTS:
        raise ValueError(f'Anzahl: 1–{MAX_RESULTS}.')
    return value


# ---------------------------------------------------------------- Quellen

def wikidata_query(city, keyword='', min_employees=0, limit=100):
    """Leichte Abfrage (v1.10): keine transitive Klassensuche mehr (führte zu Zeitüberschreitung/HTTP 502).
    Personen werden ausgeschlossen, Branchen-Stichwort wird lokal gefiltert."""
    employees = f'FILTER(BOUND(?employees) && ?employees >= {int(min_employees)})' if min_employees else ''
    city = city.replace('"', '')
    return f'''SELECT ?company ?companyLabel ?website ?employees ?industryLabel ?hqLabel ?lei WHERE {{
  {{ SELECT ?hq WHERE {{ ?hq rdfs:label "{city}"@de ; wdt:P17 wd:Q183 ; wdt:P625 [] . }} LIMIT 3 }}
  ?company wdt:P159 ?hq .
  FILTER NOT EXISTS {{ ?company wdt:P31 wd:Q5 }}
  FILTER NOT EXISTS {{ ?company wdt:P576 ?dissolved }}
  OPTIONAL {{ ?company wdt:P856 ?website }}
  OPTIONAL {{ ?company wdt:P1128 ?employees }}
  OPTIONAL {{ ?company wdt:P452 ?industry }}
  OPTIONAL {{ ?company wdt:P1278 ?lei }}
  {employees}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "de,en". }}
}} LIMIT {int(limit) * 4}'''


# Wikidata-Taktung (Live-Befund 11/2026): Während Störungen begrenzt Wikimedia auf „1 req / min“ und sperrt bei
# Überschreitung bis zu 1000 s (Retry-After). Deshalb: Mindestabstand zwischen Anfragen, nach einer 429 mit Störungshinweis
# 65 s Abstand für 30 Minuten, und während einer Sperre gar nicht erst anfragen.
WIKIDATA_GAP = 2.0
WIKIDATA_OUTAGE_GAP = 65.0
CLOCK = __import__('time').monotonic  # in Tests ersetzbar
_WD = {'last': None, 'gap': WIKIDATA_GAP, 'gap_until': 0.0, 'blocked_until': 0.0}


def wikidata_status():
    now = CLOCK()
    return {'blocked_s': max(0, int(_WD['blocked_until'] - now)), 'slow': _WD['gap'] > WIKIDATA_GAP and now < _WD['gap_until'],
            'gap_s': int(_WD['gap'] if now < _WD['gap_until'] else WIKIDATA_GAP)}


def wikidata_reset():
    _WD.update(last=None, gap=WIKIDATA_GAP, gap_until=0.0, blocked_until=0.0)
    _OVERPASS_DOWN.clear()


def _wikidata_gate(min_gap=0.0):
    now = CLOCK()
    if now < _WD['blocked_until']:
        wait = int(_WD['blocked_until'] - now) + 1
        raise SourceError(f'Wikidata hat um eine Pause gebeten (HTTP 429) – nächste Anfrage frühestens in {_fmt_wait(wait)}.', retry_after=wait)
    gap = max(_WD['gap'] if now < _WD['gap_until'] else WIKIDATA_GAP, min_gap)
    if _WD['last'] is not None and now - _WD['last'] < gap:
        SLEEP(gap - (now - _WD['last']))
    _WD['last'] = CLOCK()


def _fmt_wait(seconds):
    return f'{seconds} s' if seconds < 120 else f'{round(seconds / 60)} min'


def wikidata_sparql(query, ua, retries=1, min_gap=0.0):
    """SPARQL-Abfrage mit Taktung; ein Wiederholversuch bei HTTP 502/503/504, nie sofort nach HTTP 429.
    Lange Abfragen (z. B. viele LEIs) gehen per POST."""
    params = urllib.parse.urlencode({'query': query, 'format': 'json'})
    for attempt in range(retries + 1):
        _wikidata_gate(min_gap)
        try:
            if len(params) > 6000:
                return fetch_source('https://query.wikidata.org/sparql', ua, data=params.encode(), content_type='application/x-www-form-urlencoded',
                             accept='application/sparql-results+json')
            return fetch_source('https://query.wikidata.org/sparql?' + params, ua, accept='application/sparql-results+json')
        except SourceError as exc:
            if 'HTTP 429' in str(exc):
                now = CLOCK()
                if getattr(exc, 'outage', False):
                    _WD.update(gap=WIKIDATA_OUTAGE_GAP, gap_until=now + 1800)
                wait = exc.retry_after or (WIKIDATA_OUTAGE_GAP if getattr(exc, 'outage', False) else 30)
                _WD['blocked_until'] = now + min(wait, 1800)
                exc.retry_after = wait
                if wait > 120:
                    raise SourceError(f'{exc} Wikidata sperrt weitere Anfragen für etwa {_fmt_wait(wait)}. Die anderen Quellen laufen weiter – '
                                      'später „Fehlgeschlagene Quellen erneut abfragen“.', retry_after=wait, retryable=False) from exc
                raise
            if attempt >= retries or not re.search(r'HTTP 50[234]|nicht erreichbar|timed out', str(exc)):
                if re.search(r'HTTP 50[234]', str(exc)):
                    raise SourceError('Wikidata ist gerade überlastet (HTTP 502/503/504). Bitte in einigen Minuten erneut versuchen.') from exc
                raise
            SLEEP(3)


def search_wikidata(params, ua):
    city = _place(params.get('place'))
    keyword = _keyword(params.get('keyword'))
    min_emp = params.get('min_employees') or 0
    if isinstance(min_emp, bool) or type(min_emp) is not int or not 0 <= min_emp <= 1_000_000:
        raise ValueError('Mindestgröße: ganze Zahl ≥ 0.')
    limit = _limit(params.get('limit'))
    query = wikidata_query(city, keyword, min_emp, limit)
    data = wikidata_sparql(query, ua)
    merged = {}
    for b in data.get('results', {}).get('bindings', []):
        qid = b.get('company', {}).get('value', '').rsplit('/', 1)[-1]
        if not qid:
            continue
        item = merged.setdefault(qid, {
            'external_id': qid, 'name': b.get('companyLabel', {}).get('value', ''), 'website': '',
            'city': b.get('hqLabel', {}).get('value', city), 'industry': '', 'employees': 0, 'lei': b.get('lei', {}).get('value', ''),
            'source_url': f'https://www.wikidata.org/wiki/{qid}'})
        if not item['website'] and b.get('website'):
            item['website'] = clean_website(b['website']['value'])
        if b.get('employees'):
            try:
                item['employees'] = max(item['employees'], int(float(b['employees']['value'])))
            except ValueError:
                pass
        label = b.get('industryLabel', {}).get('value', '')
        if label and label not in item['industry'] and not re.fullmatch(r'Q\d+', label):
            item['industry'] = (item['industry'] + ', ' + label).strip(', ')[:200]
    items = [i for i in merged.values() if i['name'] and not re.fullmatch(r'Q\d+', i['name'])]
    if keyword:
        kw = keyword.casefold()
        items = [i for i in items if kw in (i['industry'] + ' ' + i['name']).casefold()]
    return items[:limit]


def overpass_query(city, category, limit):
    selectors = OSM_CATEGORIES[category][1]
    parts = []
    for key, value in selectors:
        sel = f'["{key}"="{value}"]' if value else f'["{key}"]'
        parts.append(f'nwr{sel}["name"]["website"](area.a);')
        parts.append(f'nwr{sel}["name"]["contact:website"](area.a);')
    return (f'[out:json][timeout:60];\narea["boundary"="administrative"]["name"="{city}"]["admin_level"~"^(4|5|6|7|8)$"]->.a;\n'
            f'(\n  {chr(10).join(parts)}\n);\nout center tags {int(limit) * 3};')


OVERPASS_SERVERS = ('https://overpass-api.de/api/interpreter', 'https://overpass.private.coffee/api/interpreter',
                    'https://overpass.kumi.systems/api/interpreter')


OVERPASS_TIMEOUT = 45
OVERPASS_DOWN_SECONDS = 600
_OVERPASS_DOWN = {}  # Server → bis wann übersprungen (nicht erreichbar, z. B. Verbindungsabbruch)


def overpass(query, ua):
    """Overpass-Abfrage mit Ausweichservern (v1.10).

    v1.14 (Live-Test): höchstens 45 s je Server. Ein Server ohne Verbindung wird 10 Minuten übersprungen, einer mit
    Zeitüberschreitung 5 Minuten – statt bei jeder Teilabfrage und jedem Wiederholversuch erneut zu warten. Überlastete
    Server, die antworten (HTTP 502/503/504 „at capacity“), werden weiter automatisch wiederholt."""
    errors, now = [], CLOCK()
    servers = [s for s in OVERPASS_SERVERS if _OVERPASS_DOWN.get(s, 0) <= now]
    if not servers:
        wait = int(min(_OVERPASS_DOWN.values()) - now) + 1
        raise SourceError(f'Kein OpenStreetMap-Server erreichbar (alle gerade übersprungen). Nächster Versuch in etwa {_fmt_wait(wait)} – '
                          'später „Fehlgeschlagene Quellen erneut abfragen“.', retry_after=wait, retryable=False)
    for server in servers:
        try:
            return fetch_source(server, ua, data=urllib.parse.urlencode({'data': query}).encode(),
                         content_type='application/x-www-form-urlencoded', timeout=OVERPASS_TIMEOUT)
        except SourceError as exc:
            errors.append(f"{urllib.parse.urlsplit(server).hostname}: {exc}")
            if 'nicht erreichbar' in str(exc):
                _OVERPASS_DOWN[server] = CLOCK() + (OVERPASS_DOWN_SECONDS // 2 if 'timed out' in str(exc) else OVERPASS_DOWN_SECONDS)
    unreachable = all(_OVERPASS_DOWN.get(s, 0) > CLOCK() for s in OVERPASS_SERVERS)
    raise SourceError('Alle OpenStreetMap-Server sind gerade überlastet oder nicht erreichbar. ('
                      + ' | '.join(re.sub(r'\s+', ' ', e)[:110] for e in errors) + ')'
                      + (' – keiner antwortet; später erneut versuchen.' if unreachable else ''),
                      retryable=None if not unreachable else False)


def search_osm(params, ua):
    city = _place(params.get('place'))
    category = params.get('category') or 'alle_buero'
    if category not in OSM_CATEGORIES:
        raise ValueError('Unbekannte Kategorie.')
    limit = _limit(params.get('limit'))
    query = overpass_query(city, category, limit)
    data = overpass(query, ua)
    items = []
    for el in data.get('elements', []):
        tags = el.get('tags', {})
        name = tags.get('name', '').strip()
        if not name:
            continue
        kind = tags.get('office') or tags.get('craft') or tags.get('industrial') or ''
        items.append({
            'external_id': f"{el.get('type', 'node')}/{el.get('id', '')}", 'name': name[:200],
            'website': clean_website(tags.get('website') or tags.get('contact:website')),
            'street': ' '.join(x for x in (tags.get('addr:street', ''), tags.get('addr:housenumber', '')) if x)[:200],
            'zip': tags.get('addr:postcode', '')[:10], 'city': (tags.get('addr:city') or city)[:120],
            'industry': kind.replace('_', ' ')[:200],
            'source_url': f"https://www.openstreetmap.org/{el.get('type', 'node')}/{el.get('id', '')}"})
    return items[:limit * 3]


GLEIF_URL = 'https://api.gleif.org/api/v1/lei-records?'


def gleif_page(ua, city='', postcode='', keyword='', page=1, size=200, attempt_from=0):
    """Eine Seite GLEIF-Datensätze.

    Live-Befund (11/2026): Die API lehnt Filter auf Ort/PLZ ab („Filter should contain only allowed values“); erlaubt sind
    nur noch Volltext, Land, Status und Kategorie. Deshalb zuerst Volltext + Land + aktiv, der Ort wird lokal geprüft.
    Lehnt die API auch das ab, wird mit weniger Filtern erneut gefragt (ältere Varianten bleiben als Rückfall)."""
    base = {'page[size]': size, 'page[number]': page}
    term = ' '.join(x for x in (postcode or city, keyword) if x)
    place = {'filter[entity.legalAddress.postalCode]': postcode} if postcode else {'filter[entity.legalAddress.city]': city}
    attempts = [
        {'filter[fulltext]': term, 'filter[entity.legalAddress.country]': 'DE', 'filter[entity.status]': 'ACTIVE'},
        {'filter[fulltext]': term},
        {**place, 'filter[entity.legalAddress.country]': 'DE'},
    ]
    last = None
    for idx, filters in enumerate(attempts):
        if idx < attempt_from:
            continue
        q = {**filters, **base}
        if keyword and 'filter[fulltext]' not in q:
            q['filter[fulltext]'] = keyword
        try:
            data = fetch_source(GLEIF_URL + urllib.parse.urlencode(q), ua, accept='application/vnd.api+json')
            data['_filters'] = sorted(filters)
            data['_attempt'] = idx
            return data
        except SourceError as exc:
            last = exc
            if 'HTTP 400' not in str(exc):
                raise
    raise last


def _norm_place(text):
    t = (text or '').casefold().replace('ß', 'ss')
    for a, b in (('ä', 'ae'), ('ö', 'oe'), ('ü', 'ue')):
        t = t.replace(a, b)
    return re.sub(r'[^a-z0-9]+', ' ', t).strip()


SHORT_PLACE_RE = re.compile(r'\s+(am|an der|an den|bei|im|in der|ob der|/|\()\s*.*$', re.I)


def city_matches(found, wanted):
    """Ortsangabe aus einer Quelle passt zum gesuchten Ort – auch Ortsteile („Stuttgart - Möhringen“, „Stuttgart-Vaihingen“)
    und Kurzformen („Esslingen“ für „Esslingen am Neckar“)."""
    f, w = _norm_place(found), _norm_place(wanted)
    if not f or not w:
        return False
    short = _norm_place(SHORT_PLACE_RE.sub('', wanted or ''))
    for cand in {w, short} - {''}:
        if f == cand or f.startswith(cand + ' '):
            return True
    return False


def gleif_items(data, city='', postcode=''):
    from .legal_forms import from_elf, kind_of
    items = []
    for rec in data.get('data', []):
        attr = rec.get('attributes', {})
        entity = attr.get('entity', {})
        if (entity.get('status') or 'ACTIVE') != 'ACTIVE':
            continue
        if entity.get('category') not in (None, '', 'GENERAL', 'BRANCH'):
            continue  # Fonds, Einzelpersonen etc. auslassen
        addr = entity.get('legalAddress', {}) or {}
        if (addr.get('country') or 'DE') != 'DE':
            continue
        if postcode and (addr.get('postalCode') or '') != postcode:
            continue
        if city and not postcode and not city_matches(addr.get('city'), city):
            continue
        name = (entity.get('legalName') or {}).get('name', '')
        lei = attr.get('lei') or rec.get('id', '')
        register = entity.get('registeredAs') or ''
        ra = (entity.get('registeredAt') or {}).get('id', '')
        elf = ((entity.get('legalForm') or {}).get('id') or '').upper()
        form = (from_elf(elf) or (legal_form_of(name), ''))[0]
        lines = [x for x in (addr.get('addressLines') or []) if x and not re.match(r'^\d{5}\s', x)]
        street = (lines[0] if lines else '') + (f" {addr['addressNumber']}" if addr.get('addressNumber') else '')
        items.append({
            'external_id': lei, 'lei': lei, 'name': name[:200], 'street': street.strip()[:200],
            'zip': (addr.get('postalCode') or '')[:10], 'city': (addr.get('city') or city)[:120],
            'country': (addr.get('country') or 'DE')[:2], 'register_id': register[:60], 'register_authority': ra,
            'legal_form': form, 'elf': elf, 'org_kind': kind_of(name, elf, form),
            'signal_note': f"Initiale LEI-Registrierung {(attr.get('registration') or {}).get('initialRegistrationDate', '')[:10]}".strip(),
            'source_url': f'https://search.gleif.org/#/record/{lei}'})
    return items


def search_gleif(params, ua):
    city = _place(params.get('place'))
    keyword = _keyword(params.get('keyword'))
    limit = _limit(params.get('limit'))
    data = gleif_page(ua, city=city, keyword=keyword, size=min(limit, 200))
    return gleif_items(data, city=city)


def ted_query(cpvs, since, cities=None):
    q = f"classification-cpv IN ({' '.join(cpvs)}) AND place-of-performance IN (DEU) AND publication-date>={since.replace('-', '')}"
    names = [re.sub(r'["\\]', '', c).strip() for c in (cities or []) if c and c.strip()]
    if names:  # Live geprüft 11/2026: TED filtert serverseitig nach Ort des Auftraggebers
        q += ' AND buyer-city IN (' + ' '.join(f'"{n}"' for n in dict.fromkeys(names[:120])) + ')'
    return q


def search_ted(params, ua):
    preset = params.get('preset') or 'web'
    if preset not in CPV_PRESETS:
        raise ValueError('Unbekannte Leistungsgruppe.')
    days = params.get('days') or 30
    if isinstance(days, bool) or type(days) is not int or not 1 <= days <= 180:
        raise ValueError('Zeitraum: 1–180 Tage.')
    limit = _limit(params.get('limit'), 50)
    since = (dt.date.today() - dt.timedelta(days=days)).isoformat()
    cities = params.get('cities') or []
    body = {'query': ted_query(CPV_PRESETS[preset][1], since, cities),
            'fields': ['publication-number', 'notice-title', 'buyer-name', 'publication-date', 'deadline-receipt-tender-date-lot',
                       'buyer-city', 'buyer-post-code', 'place-of-performance-city-lot', 'place-of-performance-post-code-lot'],
            'page': 1, 'limit': min(limit, 100), 'scope': 'ACTIVE', 'paginationMode': 'PAGE_NUMBER'}
    data = fetch_source('https://api.ted.europa.eu/v3/notices/search', ua, data=json.dumps(body).encode(), content_type='application/json')
    items = []
    for n in data.get('notices', []):
        pub = str(n.get('publication-number', ''))
        title = _lang(n.get('notice-title'))
        buyer = _lang(n.get('buyer-name'))
        deadline = _first(n.get('deadline-receipt-tender-date-lot'))[:10]
        published = _first(n.get('publication-date'))[:10]
        if not buyer:
            continue
        items.append({
            'external_id': pub, 'name': buyer[:200], 'industry': 'Öffentlicher Auftraggeber',
            'signal_type': 'digitalprojekt', 'signal_date': published if re.fullmatch(r'\d{4}-\d{2}-\d{2}', published) else '',
            'signal_note': f"Ausschreibung {pub}: {title}"[:900] + (f" · Angebotsfrist {deadline}" if deadline else ''),
            'source_url': _ted_link(n, pub), 'legal_form': 'öffentlich', 'org_kind': 'oeffentlich',
            **_ted_place(n, cities),
            'performance_city': _first(n.get('place-of-performance-city-lot'))[:120],
            'performance_zip': _first(n.get('place-of-performance-post-code-lot'))[:10]})
    return items


def _lang(value):
    """TED liefert mehrsprachige Felder als {'deu': '…'} oder {'deu': ['…']}."""
    if isinstance(value, dict):
        for key in ('deu', 'DEU', 'de', 'eng', 'ENG', 'en'):
            if key in value:
                return _first(value[key])
        return _first(next(iter(value.values()), ''))
    return _first(value)


def _first(value):
    if isinstance(value, list):
        return str(value[0]) if value else ''
    return str(value or '')


def _ted_place(notice, cities):
    """Ort/PLZ des Auftraggebers. Gemeinsame Beschaffungen nennen mehrere Orte – dann der aus dem Suchgebiet."""
    bc = notice.get('buyer-city')
    names = (bc.get('mul') or bc.get('deu') or next(iter(bc.values()), [])) if isinstance(bc, dict) else (bc or [])
    names = names if isinstance(names, list) else [names]
    zips = notice.get('buyer-post-code') or []
    zips = zips if isinstance(zips, list) else [zips]
    idx = 0
    if cities:
        idx = next((i for i, n in enumerate(names) if any(city_matches(n, c) for c in cities)), 0)
    return {'city': str(names[idx] if idx < len(names) else '')[:120], 'zip': str(zips[idx] if idx < len(zips) else '')[:10]}


def _ted_link(notice, pub):
    links = notice.get('links') or {}
    html = links.get('html') or {}
    if isinstance(html, dict):
        for key in ('DEU', 'deu', 'ENG', 'eng'):
            if html.get(key):
                return html[key]
    return f'https://ted.europa.eu/de/notice/-/detail/{urllib.parse.quote(pub)}' if pub else 'https://ted.europa.eu/'


SEARCHERS = {'wikidata': search_wikidata, 'osm': search_osm, 'gleif': search_gleif, 'ted': search_ted}


# ---------------------------------------------------------------- Ablauf

def _known_leads(conn):
    names, domains = {}, {}
    for r in conn.execute('SELECT id, company, website FROM leads'):
        if r['company']:
            names.setdefault(normalize_name(r['company']), r['id'])
        if r['website']:
            domains.setdefault(normalize_domain(r['website']), r['id'])
    return names, domains


def run_search(conn, data):
    if not isinstance(data, dict) or set(data) - {'source', 'place', 'keyword', 'category', 'min_employees', 'limit',
                                                  'preset', 'days', 'legal_entities_only', 'force'}:
        raise ValueError('Ungültige Suchparameter.')
    source = data.get('source')
    if source not in SEARCHERS:
        raise ValueError('Unbekannte Quelle.')
    only_legal = data.get('legal_entities_only', True)
    if not isinstance(only_legal, bool):
        raise ValueError('legal_entities_only: true/false.')
    params = {k: v for k, v in data.items() if k not in ('source', 'force')}
    params_json = json.dumps(params, sort_keys=True, ensure_ascii=False)
    if not data.get('force'):
        cached = conn.execute(f"""SELECT id FROM discovery_runs WHERE source=? AND params_json=? AND status='done'
                                  AND created_at >= datetime('now', '-{CACHE_HOURS} hours') ORDER BY id DESC LIMIT 1""",
                              (source, params_json)).fetchone()
        if cached:
            result = run_detail(conn, cached['id'])
            result['cached'] = True
            return result
    last = conn.execute("SELECT created_at FROM discovery_runs WHERE source=? ORDER BY id DESC LIMIT 1", (source,)).fetchone()
    if last and conn.execute("SELECT (julianday('now') - julianday(?)) * 86400 < ?", (last['created_at'], MIN_SECONDS_BETWEEN_RUNS)).fetchone()[0]:
        raise ValueError(f'Bitte {MIN_SECONDS_BETWEEN_RUNS} Sekunden zwischen zwei Abfragen derselben Quelle warten (Fair Use).')
    today_runs = conn.execute("SELECT COUNT(*) FROM discovery_runs WHERE source=? AND created_at >= date('now')", (source,)).fetchone()[0]
    if today_runs >= DAILY_LIMIT_PER_SOURCE:
        raise ValueError(f'Tageslimit von {DAILY_LIMIT_PER_SOURCE} Abfragen für diese Quelle erreicht (Fair Use).')
    cur = conn.execute('INSERT INTO discovery_runs(source, params_json) VALUES (?,?)', (source, params_json))
    run_id = cur.lastrowid
    conn.commit()
    try:
        items = SEARCHERS[source](params, _user_agent(conn))
    except ValueError:
        conn.execute('DELETE FROM discovery_runs WHERE id=?', (run_id,))
        conn.commit()
        raise
    except SourceError as exc:
        conn.execute("UPDATE discovery_runs SET status='failed', error=?, finished_at=datetime('now') WHERE id=?", (str(exc), run_id))
        conn.commit()
        raise
    names, domains = _known_leads(conn)
    seen, stored, filtered = set(), 0, 0
    license_text = SOURCES[source]['license']
    for item in items:
        name = (item.get('name') or '').strip()
        if not name:
            continue
        legal = item.get('legal_form') or legal_form_of(name)
        if only_legal and source in ('osm', 'wikidata') and not legal:
            filtered += 1  # mögliche natürliche Person / Einzelunternehmen – datensparsam auslassen
            continue
        key = normalize_domain(item.get('website')) or normalize_name(name)
        if key in seen:
            continue
        seen.add(key)
        dup = domains.get(normalize_domain(item.get('website'))) if item.get('website') else None
        dup = dup or names.get(normalize_name(name))
        from .company_data import check_suppressed
        blocked = bool(check_suppressed(conn, website=item.get('website', ''), name=name))
        cols = {'run_id': run_id, 'source': source, 'external_id': str(item.get('external_id', ''))[:120], 'name': name[:200],
                'website': item.get('website', ''), 'street': item.get('street', ''), 'zip': item.get('zip', ''),
                'city': item.get('city', ''), 'country': item.get('country', 'DE'), 'industry': item.get('industry', ''),
                'employees': int(item.get('employees') or 0), 'legal_form': legal, 'register_id': item.get('register_id', ''),
                'signal_type': item.get('signal_type', 'kein_signal'), 'signal_note': item.get('signal_note', ''),
                'signal_date': item.get('signal_date', ''), 'source_url': item.get('source_url', ''), 'license': license_text,
                'retrieved_at': dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds'),
                'status': 'gesperrt' if blocked else ('dublette' if dup else 'neu'), 'duplicate_lead_id': dup}
        conn.execute(f"INSERT INTO discovery_candidates ({','.join(cols)}) VALUES ({','.join('?' for _ in cols)})", tuple(cols.values()))
        stored += 1
        if stored >= _limit(params.get('limit'), 50 if source == 'ted' else 100):
            break
    conn.execute("UPDATE discovery_runs SET status='done', result_count=?, filtered_count=?, finished_at=datetime('now') WHERE id=?",
                 (stored, filtered, run_id))
    conn.commit()
    result = run_detail(conn, run_id)
    result['cached'] = False
    return result


def run_detail(conn, run_id):
    run = conn.execute('SELECT * FROM discovery_runs WHERE id=?', (run_id,)).fetchone()
    if not run:
        raise LookupError('Suchlauf nicht gefunden.')
    out = dict(run)
    out['params'] = json.loads(out.pop('params_json'))
    out['source_info'] = SOURCES.get(run['source'], {})
    out['candidates'] = [dict(r) for r in conn.execute('SELECT * FROM discovery_candidates WHERE run_id=? ORDER BY status=\'dublette\', employees DESC, name', (run_id,))]
    return out


def run_rows(conn):
    return [dict(r) for r in conn.execute('''SELECT r.id, r.source, r.params_json, r.status, r.result_count, r.filtered_count, r.error, r.created_at,
        (SELECT COUNT(*) FROM discovery_candidates c WHERE c.run_id=r.id AND c.status='neu') AS open_count
        FROM discovery_runs r ORDER BY r.id DESC LIMIT 50''')]


def _map_industry(candidate):
    text = (candidate['industry'] + ' ' + candidate['name']).lower()
    if any(w in text for w in ('software', 'saas', 'it ', ' it', 'informations', 'telecommunication', 'digital')):
        return 'B2B-SaaS'
    if any(w in text for w in ('maschinen', 'industrie', 'engineer', 'ingenieur', 'technik', 'automat', 'produktion', 'manufactur', 'craft', 'industrial', 'anlagen')):
        return 'Industrie & B2B-Technik'
    if any(w in text for w in ('beratung', 'consult', 'lawyer', 'tax', 'steuer', 'recht', 'accountant', 'architect', 'architekt', 'insurance', 'versicher')):
        return 'Professionelle Dienstleistungen'
    return ''  # 2.0.0-dev13: unbekannt statt „Sonstige“


def review_candidate(conn, candidate_id, decision):
    cand = conn.execute('SELECT * FROM discovery_candidates WHERE id=?', (candidate_id,)).fetchone()
    if not cand:
        raise LookupError('Treffer nicht gefunden.')
    if decision not in ('uebernehmen', 'verwerfen'):
        raise ValueError('Entscheidung: uebernehmen oder verwerfen.')
    if cand['status'] not in ('neu', 'dublette'):
        raise ValueError('Treffer wurde bereits bearbeitet.')
    if decision == 'verwerfen':
        conn.execute("UPDATE discovery_candidates SET status='verworfen' WHERE id=?", (candidate_id,))
        conn.commit()
        return {'status': 'verworfen'}
    if cand['status'] == 'gesperrt':
        raise ValueError('Firma steht auf der Sperrliste – keine Übernahme.')
    from .company_data import assert_not_suppressed
    assert_not_suppressed(conn, website=cand['website'], name=cand['name'])
    if cand['status'] == 'dublette' or cand['duplicate_lead_id']:
        raise ValueError('Firma ist bereits als Firma vorhanden – dort ergänzen statt doppelt anlegen.')
    # v1.17: Identitätsregeln statt bloßem Namensvergleich – „Müller GmbH“ ist nicht „Müller GmbH & Co. KG“
    from .duplicates import find_lead
    web_ok = (cand['website_status'] if 'website_status' in cand.keys() else '') in ('', 'quelle', 'belegt', 'bestaetigt')
    hit = find_lead(conn, {'name': cand['name'], 'website': cand['website'] if web_ok else '', 'register_id': cand['register_id'],
                           'zip': cand['zip'], 'city': cand['city'], 'legal_form': cand['legal_form']})
    dup = hit[0] if hit and hit[1] == 'same' else None
    if dup:
        conn.execute("UPDATE discovery_candidates SET status='dublette', duplicate_lead_id=? WHERE id=?", (dup, candidate_id))
        conn.commit()
        raise ValueError('Firma ist inzwischen als Firma vorhanden.')
    source = SOURCES[cand['source']]
    address = ', '.join(x for x in (cand['street'], ' '.join(y for y in (cand['zip'], cand['city']) if y)) if x)
    note_parts = [f"Gefunden über {source['title']} ({source['attribution']}).",
                  f"Anschrift: {address}" if address else '', f"Register: {cand['register_id']}" if cand['register_id'] else '',
                  f"Branche laut Quelle: {cand['industry']}" if cand['industry'] else '',
                  '' if (cand['legal_form'] or legal_form_of(cand['name'])) else
                  'Ohne Rechtsform im Namen – möglicherweise Einzelunternehmen; der Firmenname kann ein Personenname sein (Datenschutz beachten).',
                  'Kein Kontakt ohne geprüfte Rechtsgrundlage – Fund ist keine Einwilligung.']
    lead = {
        'company': cand['name'][:200], 'website': cand['website'], 'location': ' '.join(y for y in (cand['zip'], cand['city']) if y)[:160],
        'industry': _map_industry(cand), 'employees': cand['employees'] or 0, 'signal_type': cand['signal_type'],
        'signal_date': cand['signal_date'], 'signal_source': cand['source_url'] if cand['source_url'].startswith('http') else '',
        'signal_note': cand['signal_note'][:2000], 'offer': '',  # 2.0.0-dev13: Leistung erst nach Recherche bewusst wählen
        'stage': 'recherche', 'permission': 'unbekannt', 'contact_route': 'ausschreibung' if cand['source'] == 'ted' else 'unbekannt',
        'note': ' '.join(p for p in note_parts if p)[:4000],
        # v1.13: kein Termin je Firma mehr – Recherche-Schritte werden in „Aufgaben → Recherche“ gesammelt
        'next_step': 'Vergabeunterlagen prüfen und Teilnahme entscheiden' if cand['source'] == 'ted' else 'Firmen-Bericht erstellen',
        'next_date': (dt.date.today() + dt.timedelta(days=2)).isoformat() if cand['source'] == 'ted' else '',
    }
    cols = ','.join(lead)
    cur = conn.execute(f'INSERT INTO leads ({cols}) VALUES ({",".join("?" for _ in lead)})', tuple(lead.values()))
    conn.execute("UPDATE discovery_candidates SET status='uebernommen', lead_id=? WHERE id=?", (cur.lastrowid, candidate_id))
    conn.execute('INSERT INTO activities(lead_id, activity_type, detail) VALUES (?,?,?)',
                 (cur.lastrowid, 'notiz', f"Aus der Firmensuche übernommen: {source['title']} · {cand['source_url']}"))
    from .company_data import add_sole_record, is_sole
    if is_sole(cand['name'], cand['legal_form'], cand['source']):  # 2.0.0-dev10: Nachweis mit Löschfrist für möglichen Personenbezug
        add_sole_record(conn, cur.lastrowid, cand['name'][:200], cand['source_url'])
    conn.commit()
    return {'status': 'uebernommen', 'lead_id': cur.lastrowid}


def manual_links(place='', keyword=''):
    q = {'place': urllib.parse.quote_plus(place or ''), 'keyword': urllib.parse.quote_plus(keyword or '')}
    out = []
    for src in MANUAL_SOURCES:
        link = src.get('link')
        if src.get('link_template'):
            link = src['link_template'].format(**q)
        out.append({'name': src['name'], 'ampel': src['ampel'], 'why': src['why'], 'link': link})
    return out


PROVIDER_FIELDS = ('license', 'attribution', 'ampel', 'good_for', 'limits', 'freshness', 'provider_limits', 'cost', 'personal_data', 'url')
TERMS_CHECKED = '2026-11'  # Stand der Angaben zu Lizenz und Limits (docs/LEADQUELLEN_V11.md); nicht live geprüft


def _wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
    return [round(max(0.0, c - h), 3), round(min(1.0, c + h), 3)]


def provider_report(conn, days=30):
    """SDQ-008: je Quelle Beschreibung (Lizenz, Frische, Limits, Kosten) und gemessene Werte aus den eigenen Abfragen.
    Gemessen heißt: aus discovery_runs/discovery_candidates dieser Installation – keine Abrufe, keine Schätzung."""
    days = max(1, min(int(days), 365))
    since = f'-{days} days'
    out = []
    for key, src in SOURCES.items():
        row = conn.execute("""SELECT COUNT(*) n, SUM(status='done') ok, SUM(status='failed') failed,
                                       COALESCE(SUM(CASE WHEN status='done' THEN result_count END), 0) results,
                                       COALESCE(SUM(CASE WHEN status='done' THEN filtered_count END), 0) filtered,
                                       MAX(CASE WHEN status='done' THEN finished_at END) last_ok,
                                       MAX(CASE WHEN status='failed' THEN finished_at END) last_failed
                                FROM discovery_runs WHERE source=? AND created_at >= datetime('now', ?)""", (key, since)).fetchone()
        n, ok, failed = row['n'] or 0, row['ok'] or 0, row['failed'] or 0
        last_err = conn.execute("""SELECT error FROM discovery_runs WHERE source=? AND status='failed' AND created_at >= datetime('now', ?)
                                   ORDER BY id DESC LIMIT 1""", (key, since)).fetchone()
        cand = {r['status']: r['c'] for r in conn.execute(
            """SELECT c.status, COUNT(*) c FROM discovery_candidates c JOIN discovery_runs r ON r.id=c.run_id
               WHERE c.source=? AND r.created_at >= datetime('now', ?) GROUP BY c.status""", (key, since))}
        reviewed = sum(cand.get(s, 0) for s in ('uebernommen', 'verworfen', 'dublette'))
        finished = ok + failed
        out.append({
            'key': key, 'title': src['title'], **{f: src.get(f, '') for f in PROVIDER_FIELDS},
            'measured': {
                'days': days, 'runs': n, 'done': ok, 'failed': failed,
                'error_rate': round(failed / finished, 3) if finished else None, 'error_rate_ci95': _wilson(failed, finished),
                'last_success': row['last_ok'] or '', 'last_failure': row['last_failed'] or '',
                'last_error': (last_err['error'] if last_err else '')[:200],
                'results': row['results'], 'filtered': row['filtered'],
                'results_per_run': round(row['results'] / ok, 1) if ok else None,
                'candidates': sum(cand.values()), 'reviewed': reviewed, 'taken_over': cand.get('uebernommen', 0),
                'rejected': cand.get('verworfen', 0), 'duplicates': cand.get('dublette', 0),
                'take_over_rate': round(cand.get('uebernommen', 0) / reviewed, 3) if reviewed else None,
            },
        })
    local = None
    try:
        r = conn.execute("""SELECT filename, places, finished_at FROM osm_imports WHERE status='fertig'
                             ORDER BY id DESC LIMIT 1""").fetchone()
        if r:
            local = {'filename': Path(r['filename']).name, 'places': r['places'], 'imported_at': r['finished_at']}
    except sqlite3.Error:
        pass
    return {'providers': out, 'own_limits': {'cache_hours': CACHE_HOURS, 'min_seconds': MIN_SECONDS_BETWEEN_RUNS,
                                             'daily_per_source': DAILY_LIMIT_PER_SOURCE},
            'terms_checked': TERMS_CHECKED, 'live_verified': False, 'local_osm': local,
            'note': 'Gemessen aus den Abfragen dieser Installation. Lizenz- und Limitangaben Stand ' + TERMS_CHECKED +
                    ', vor produktivem Einsatz bei der Quelle prüfen.'}


def catalog():
    return {'sources': SOURCES, 'cpv_presets': {k: {'label': v[0], 'codes': v[1]} for k, v in CPV_PRESETS.items()},
            'osm_categories': {k: v[0] for k, v in OSM_CATEGORIES.items()}, 'manual_sources': manual_links(),
            'limits': {'cache_hours': CACHE_HOURS, 'min_seconds': MIN_SECONDS_BETWEEN_RUNS, 'daily_per_source': DAILY_LIMIT_PER_SOURCE},
            'live_verified': False}


# ---------------------------------------------------------------- HTTP-Routen

def route_lead_finder(h, conn, method, route, query):
    if not route.startswith('/api/lead-finder'):
        return False
    import re as _re
    if route == '/api/lead-finder/catalog' and method == 'GET':
        h._send(200, catalog())
        return True
    if route == '/api/lead-finder/providers' and method == 'GET':
        try:
            days = int(query.get('days', ['30'])[0])
        except ValueError:
            raise ValueError('days: ganze Zahl.')
        h._send(200, provider_report(conn, days))
        return True
    if route == '/api/lead-finder/manual-links' and method == 'GET':
        place = query.get('place', [''])[0][:80]
        keyword = query.get('keyword', [''])[0][:60]
        h._send(200, manual_links(place, keyword))
        return True
    if route == '/api/lead-finder/search' and method == 'POST':
        try:
            h._send(201, run_search(conn, h._body()))
        except SourceError as exc:
            h._error(str(exc), 403 if getattr(exc, 'blocked', False) else 502)
        return True
    if route == '/api/lead-finder/runs' and method == 'GET':
        h._send(200, run_rows(conn))
        return True
    match = _re.fullmatch(r'/api/lead-finder/runs/(\d+)', route)
    if match and method == 'GET':
        h._send(200, run_detail(conn, int(match.group(1))))
        return True
    match = _re.fullmatch(r'/api/lead-finder/candidates/(\d+)/review', route)
    if match and method == 'POST':
        body = h._body()
        if not isinstance(body, dict) or set(body) != {'decision'}:
            raise ValueError('Erwartet: {decision}.')
        h._send(200, review_candidate(conn, int(match.group(1)), body['decision']))
        return True
    return False
