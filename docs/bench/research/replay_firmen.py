"""Spielt einen privaten Bestand eingefrorener Firmenwebsites über einen gewählten App-Stand ab."""
import argparse
import gzip
import hashlib
import inspect
import json
import re
import socket
import sqlite3
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit


def jsonl(path):
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def url_key(url):
    parts = urlsplit(url)
    return (parts.scheme, (parts.hostname or '').lower().removeprefix('www.'), parts.port,
            parts.path or '/', parts.query)


def frozen_fetch(folder, records):
    from sales_tool.research.fetchers.base import FetchError
    pages = {}
    for record in records:
        for requested, page in record['pages'].items():
            pages[url_key(requested)] = page
            if page.get('url'):
                pages.setdefault(url_key(page['url']), page)

    def fetch(url, origin=None):
        page = pages.get(url_key(url))
        if page is None:
            raise FetchError('Seite außerhalb der Aufnahme', 'source')
        if 'error' in page:
            raise FetchError('Gespeicherter Abruffehler', page['error'], page.get('status'))
        digest = page['sha']
        if not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('Ungültiger Belegschlüssel.')
        body = gzip.decompress((folder / (digest + '.gz')).read_bytes())
        if hashlib.sha256(body).hexdigest() != digest:
            raise ValueError('Seiteninhalt und Prüfsumme passen nicht zusammen.')
        return page['url'], page['type'], body
    return fetch


def populate(conn, osm, cases):
    from sales_tool.server import import_leads
    if osm:
        with closing(sqlite3.connect(osm.resolve().as_uri() + '?mode=ro', uri=True)) as raw:
            # Nur die PLZ-Bereiche mit URLs werden von der lokalen Suchfunktion gelesen.
            columns = 'osm_id,name,website,zip,zip_guess,kind_key,kind,import_id'
            for pc in sorted({c['zip'] for c in cases}):
                rows = raw.execute(f"SELECT {columns} FROM osm_places WHERE (zip=? OR zip_guess=?) AND website<>''", (pc, pc))
                conn.executemany(f'INSERT OR IGNORE INTO osm_places ({columns}) VALUES (?,?,?,?,?,?,?,?)', rows)
    for start in range(0, len(cases), 50):
        import_leads(conn, {'rows': [{'company': c['name'], 'location': c['zip'] + ' ' + c['city']}
                                     for c in cases[start:start + 50]]})
    conn.commit()
    if conn.execute('SELECT COUNT(*) FROM leads').fetchone()[0] != len(cases):
        raise ValueError('Die Testfälle wurden beim Import zusammengeführt.')


def imprint_at(url, company):
    from sales_tool import imprint
    from sales_tool.research.fetchers.base import FetchError
    if not url:
        return {}
    # dev94 kannte das Argument zur Auswahl des Anbieterabschnitts noch nicht.
    params = {'expected_company': company} if 'expected_company' in inspect.signature(imprint.research_domain).parameters else {}
    try:
        return imprint.research_domain(url, include_persons=True, **params)
    except FetchError:
        return {}


def review_proposal(conn, db, lead_id, search_step):
    """Bestätigung und Impressumsprüfung wie in der Firmenakte, synchron in der temporären Datenbank."""
    from sales_tool import report
    status, note, refs = search_step
    if refs.get('website_suggestion'):
        request = report.create_reports(conn, {'lead_ids': [lead_id]}, db, start=False)
        report._set(conn, request['queued'][0]['report_id'], 'webfinden', status=status, detail=note, ref=refs)
        report.decide_suggestion(conn, lead_id, {'decision': 'bestaetigen'})
    lead = conn.execute('SELECT * FROM leads WHERE id=?', (lead_id,)).fetchone()
    status, _, refs = report._step_impressum(conn, db, lead)
    if status != 'fertig':
        return []
    item = conn.execute('SELECT result_json FROM batch_items WHERE id=?', (refs['imprint_item'],)).fetchone()
    return json.loads(item['result_json']).get('representatives') or []


def measure(conn, db, case, published_start):
    from sales_tool import report
    from sales_tool.candidates import evidence_problems
    from sales_tool.company_data import normalize_domain
    from sales_tool.research import homepage, identity
    lead = conn.execute('SELECT * FROM leads WHERE company=?', (case['name'],)).fetchone()
    domains = []
    search = homepage.search

    def observe(candidate, targets, *args, **kwargs):
        domains.extend(normalize_domain(domain) for domain, _ in targets)
        return search(candidate, targets, *args, **kwargs)

    with patch.object(homepage, 'search', observe):
        search_step = report._step_webfinden(conn, db, lead)
    saved = conn.execute('SELECT website FROM leads WHERE id=?', (lead['id'],)).fetchone()[0]
    proposed = saved or (search_step[2].get('website_suggestion') or {}).get('url', '')
    # Erst nach der Namenssuche werden Verzeichnislink und separat archivierte Zielseite verwendet.
    expected = normalize_domain(case['website'])
    same = bool(expected and expected == normalize_domain(proposed))
    result = imprint_at(published_start, case['name'])
    people = result.get('representatives') or []
    count = sum(not evidence_problems(p) for p in people)
    legal = ((result.get('fields') or {}).get('legal_name') or {}).get('value', '')
    family = identity.legal_family(case['name'])
    same_operator = bool(legal and family and identity.legal_family(legal) == family
                         and identity.core_name(legal) == identity.core_name(case['name']))
    route_people = review_proposal(conn, db, lead['id'], search_step) if same else []
    return dict(id=case['id'], bekannte_domain_im_suchraum=bool(expected and expected in domains),
                vorschlag=bool(proposed), verzeichnishost=same, automatisch=bool(saved),
                impressum=result.get('status') == 'ok', mit_rolle=bool(people), mit_doppelbeleg=bool(count),
                anzahl_belegte_rollen=count, mit_doppelbeleg_und_anbietername=bool(count and same_operator),
                vorschlag_und_belegte_rolle=any(not evidence_problems(p) for p in route_people),
                ziele=len(domains))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('code', 'faelle', 'aufnahmen'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--osm', type=Path, help='Lokaler OSM-Bestand. Ohne Angabe bleibt der Standortindex leer.')
    parser.add_argument('--einzelfaelle', type=Path, help='Optionale lokale JSON mit Fallkürzeln und Ergebniszahlen')
    args = parser.parse_args()
    sys.path.insert(0, str(args.code.resolve()))
    from sales_tool import imprint
    from sales_tool.model import connect
    from sales_tool.research import safe_urls
    from sales_tool.server import prepare_database
    cases = json.loads(args.faelle.read_text(encoding='utf-8'))
    records = jsonl(args.aufnahmen / 'index-plus.jsonl')
    starts = {r['id']: r.get('start', '') for r in records}
    if not cases or len(cases) != len(records) or len(starts) != len(cases) or {c['id'] for c in cases} != set(starts):
        raise ValueError('Die Fallkürzel müssen eindeutig sein und zu den Aufnahmen passen.')
    fetch = frozen_fetch(args.aufnahmen, records + jsonl(args.aufnahmen / 'weitere.jsonl'))
    with (tempfile.TemporaryDirectory() as tmp,
          patch.object(imprint, 'FETCH', fetch), patch.object(imprint, 'SLEEP', lambda _: None),
          patch.object(safe_urls, 'dns_available', return_value=True),
          patch.object(socket, 'getaddrinfo', side_effect=AssertionError('DNS im Replay')),
          patch.object(socket.socket, 'connect', side_effect=AssertionError('Netz im Replay'))):
        db = Path(tmp) / 'vergleich.sqlite3'
        prepare_database(db)
        with closing(connect(db)) as conn:
            populate(conn, args.osm, cases)
            rows = [measure(conn, db, c, starts[c['id']]) for c in cases]
    if args.einzelfaelle:
        args.einzelfaelle.write_text(json.dumps(rows, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: sum(row[key] for row in rows) for key in rows[0] if key != 'id'}))


if __name__ == '__main__':
    main()
