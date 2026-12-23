"""Übungsdatenbank für den Pilottest (R5.2, R4.3). Alle Firmen und Personen sind erfunden, Adressen enden auf .example.

Die Personen durchlaufen denselben Weg wie in der App: Auslesen aus einem Text, Kandidat mit Fundstelle, Übernahme nur durch einen
Menschen. Hier wird nur die eine Verbindung bestätigt, die Aufgabe 5 als „gesichert“ braucht.
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

ZIEL = 'Nordlicht Elektro Fiktiv GmbH'         # Aufgaben 1 bis 4
GRAPH = 'Hafenkante Maschinenbau Fiktiv GmbH'   # Aufgabe 5
GESPERRT = 'Rosental Metallbau Fiktiv GmbH'     # Aufgabe 6
TELEFON = '+49 711 0000120'
PERSON = 'Jule Beispiel'

ORTE = (('Esslingen', '73728'), ('Stuttgart', '70173'), ('Ludwigsburg', '71634'), ('Reutlingen', '72764'))
# Beifang: ähnliche Namen, gleiche Branche oder gleicher Ort – die Zielfirma ist weder die erste noch die einzige passende
WEITERE = (
    ('Nordstern Sanitär Fiktiv GmbH', 'Sanitär', 0), ('Nordwind Lüftung Fiktiv GmbH', 'Lüftung', 1), ('Elektro Seidel Fiktiv GmbH', 'Elektro', 0),
    ('Blitzwerk Elektro Fiktiv GmbH', 'Elektro', 0), ('Neckartal Elektro Fiktiv GmbH', 'Elektro', 2), ('Rosenberg Metall Fiktiv GmbH', 'Metallbau', 1),
    ('Holzhof Tischlerei Fiktiv GmbH', 'Tischlerei', 3), ('Farbklang Malerbetrieb Fiktiv GmbH', 'Maler', 1), ('Kesselwerk Heizung Fiktiv GmbH', 'Heizung', 0),
    ('Steinbruch Galabau Fiktiv GmbH', 'Gartenbau', 2), ('Lichtblick Optik Fiktiv GmbH', 'Augenoptik', 1), ('Taktgeber Druckerei Fiktiv GmbH', 'Druck', 3),
    ('Weitblick Vermessung Fiktiv GmbH', 'Vermessung', 0), ('Dachstein Bedachung Fiktiv GmbH', 'Dachdecker', 2), ('Sonnenhang Catering Fiktiv GmbH', 'Catering', 1),
    ('Kupferkanne Kälte Fiktiv GmbH', 'Kältetechnik', 3), ('Fahrwerk Kfz Fiktiv GmbH', 'Kfz', 0), ('Glasklar Fensterbau Fiktiv GmbH', 'Fensterbau', 2),
    ('Waldkante Zimmerei Fiktiv GmbH', 'Zimmerei', 3), ('Ankerplatz Logistik Fiktiv GmbH', 'Logistik', 1),
)


def _web(company):
    return 'https://' + company.lower().replace(' fiktiv gmbh', '').replace(' ', '-').replace('ä', 'ae').replace('ü', 'ue') + '.example'


def _lead(conn, company, industry, ort, **more):
    city, plz = ORTE[ort]
    row = {'company': company, 'legal_name': company, 'legal_form': 'GmbH', 'industry': industry, 'city': city, 'zip': plz, 'location': city,
           'website': _web(company), 'stage': 'recherche', **more}
    return conn.execute(f"INSERT INTO leads({','.join(row)}) VALUES ({','.join('?' * len(row))})", list(row.values())).lastrowid


def _impressum(conn, lid, company, ort, street, number, phone):
    """Firmendaten mit Fundstelle: jeder Wert steht wörtlich im Auszug."""
    from sales_tool.company_data import add_fact
    city, plz = ORTE[ort]
    url = _web(company) + '/impressum'
    for field, value, quote in (
            ('legal_name', company, f'Angaben gemäß § 5 DDG: {company}'),
            ('street', street, f'{street}, {plz} {city}'), ('zip', plz, f'{street}, {plz} {city}'), ('city', city, f'{street}, {plz} {city}'),
            ('register_court', 'Amtsgericht Stuttgart', f'Registergericht: Amtsgericht Stuttgart, {number}'),
            ('register_number', number, f'Registergericht: Amtsgericht Stuttgart, {number}'), ('business_phone', phone, f'Telefon: {phone}')):
        add_fact(conn, lid, field, value, 'impressum_html', url, quote, 'regel:impressum-v1', 'hoch', 'bestaetigt')
    conn.execute("""UPDATE leads SET street=?, register_court='Amtsgericht Stuttgart', register_number=?, business_phone=?, imprint_url=?,
                    imprint_checked_at=datetime('now') WHERE id=?""", (street, number, phone, url, lid))


def _team(conn, lid, company, text):
    from sales_tool import candidates
    from sales_tool.public_contacts import extract_public_contacts
    run = conn.execute("INSERT INTO contact_research_runs(lead_id, status, pages_json, finished_at) VALUES (?, 'done', ?, datetime('now'))",
                       (lid, json.dumps([{'url': _web(company) + '/team', 'title': 'Team'}]))).lastrowid
    people = extract_public_contacts({'pages': [{'url': _web(company) + '/team', 'raw_text': text}]})['people']
    stored = candidates.store_all(conn, run, lid, people)['stored']
    if stored != len(text.splitlines()):
        raise SystemExit(f'Übungsdaten: {company} – {stored} statt {len(text.splitlines())} Personen erkannt.')


def anlegen(path):
    """Legt eine neue Übungsdatenbank an und gibt die Nummern der drei Aufgabenfirmen zurück."""
    from sales_tool import org_graph
    from sales_tool.company_data import suppress_lead
    from sales_tool.model import connect
    from sales_tool.server import prepare_database
    path = Path(path)
    if path.exists():
        raise SystemExit(f'{path} gibt es schon – nichts überschrieben.')
    prepare_database(path)
    with connect(path) as conn:
        for company, industry, ort in WEITERE[:9]:
            _lead(conn, company, industry, ort)
        ziel = _lead(conn, ZIEL, 'Elektro', 0, permission='telefon_einzelfall', stage='kontakt',
                     permission_evidence=f'Rückrufbitte über das Kontaktformular am {dt.date.today():%d.%m.%Y} (erfunden, nur für den Pilottest)')
        _impressum(conn, ziel, ZIEL, 0, 'Musterweg 12', 'HRB 700120', TELEFON)
        _team(conn, ziel, ZIEL, f'Geschäftsführer: Timo Muster\nIT-Leitung: {PERSON}')
        for company, industry, ort in WEITERE[9:]:
            _lead(conn, company, industry, ort)
        graph = _lead(conn, GRAPH, 'Maschinenbau', 1)
        _impressum(conn, graph, GRAPH, 1, 'Beispielkai 4', 'HRB 700240', '+49 711 0000240')
        _team(conn, graph, GRAPH, 'Geschäftsführerin: Anna Probe\nMarketingleitung: Max Erfunden\nIT-Leitung: Carla Exempel')
        claim = conn.execute("""SELECT r.id FROM relation_claims r JOIN contact_candidates c ON c.id=r.src_candidate_id
                                WHERE r.lead_id=? AND r.kind='works_for' AND c.full_name='Anna Probe'""", (graph,)).fetchone()
        org_graph.review(conn, claim['id'], 'confirm', 'Pilottest', 'für Aufgabe 5 vorab bestätigt')
        gesperrt = _lead(conn, GESPERRT, 'Metallbau', 3, permission='nicht_kontaktieren', stage='gesperrt', business_phone='+49 7121 0000360')
        suppress_lead(conn, gesperrt, 'Widerspruch (erfunden, nur für den Pilottest)')
        conn.commit()
        conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
    return {'ziel': ziel, 'graph': graph, 'gesperrt': gesperrt}
