"""Erzeugt synthetische GLEIF-Dateien (Golden-Copy-Spalten im CSV-Format) mit fiktiven Firmen – für Tests und Messung –
und gleicht die Spalten einer echten Golden-Copy-Datei mit den Spalten ab, die SignalDesk liest (R3.3, AP03).

python tools/make_gleif_sample.py <ziel.csv|ziel.zip> [anzahl]       Level 1 (LEI-CDF), zeilenweise geschrieben
python tools/make_gleif_sample.py --rr <ziel.csv> [anzahl]           Level 2: Beziehungen (RR-CDF) zu den Level-1-Firmen
python tools/make_gleif_sample.py --repex <ziel.csv> [anzahl]        Level 2: Meldeausnahmen (Reporting Exceptions)
python tools/make_gleif_sample.py --check <golden-copy.csv|.zip> …   Spaltenabgleich mit einer echten Datei (liest nur die Kopfzeile)

Alle Firmen, LEIs und Anschriften der Beispieldateien sind erfunden. Der Spaltenabgleich ruft nichts ab: Die Datei lädt ein
Mensch von https://www.gleif.org/de/lei-data/gleif-golden-copy/download-the-golden-copy (CC0) und gibt den Pfad an.
"""
import csv
import io
import random
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from sales_tool.research import catalog as cat  # noqa: E402

HEADER = ['LEI', 'Entity.LegalName', 'Entity.LegalAddress.FirstAddressLine', 'Entity.LegalAddress.AddressNumber', 'Entity.LegalAddress.City',
          'Entity.LegalAddress.PostalCode', 'Entity.LegalAddress.Country', 'Entity.RegistrationAuthority.RegistrationAuthorityEntityID',
          'Entity.LegalForm.EntityLegalFormCode', 'Entity.EntityCategory', 'Entity.EntityStatus', 'Entity.EntityCreationDate',
          'Registration.InitialRegistrationDate', 'Registration.LastUpdateDate', 'Registration.RegistrationStatus', 'Entity.LegalJurisdiction',
          'Entity.HeadquartersAddress.City', 'Entity.HeadquartersAddress.PostalCode', 'Entity.HeadquartersAddress.Country']
CITIES = [('Stuttgart', '70173'), ('Esslingen am Neckar', '73728'), ('Ludwigsburg', '71634'), ('Böblingen', '71032'), ('Ulm', '89073'),
          ('Hamburg', '20095'), ('München', '80331'), ('Köln', '50667'), ('Leipzig', '04109'), ('Mannheim', '68159')]
WORDS = ['Nord', 'Süd', 'Kabel', 'Werk', 'Licht', 'Stahl', 'Holz', 'Bau', 'Daten', 'Technik', 'Müller', 'Schmidt', 'Präzision', 'Feder',
         'Glas', 'Logistik', 'Druck', 'Medien', 'Energie', 'Wasser', 'Garten', 'Maschinen', 'Elektro', 'Kälte', 'Sonne']
FORMS = [('GmbH', '2HBR'), ('GmbH & Co. KG', '8Z6G'), ('AG', '6QQB'), ('UG (haftungsbeschränkt)', '2HBR'), ('e.V.', 'QZ3L')]


# Spalten, die research/catalog.py liest (Pflicht laut cat.*REQUIRED, sonst optional). Abgeglichen werden sie mit ``--check``.
LEVEL1_READ = ('LEI', 'Entity.LegalName', 'Entity.LegalForm.EntityLegalFormCode', 'Entity.LegalAddress.FirstAddressLine',
               'Entity.LegalAddress.AddressNumber', 'Entity.LegalAddress.City', 'Entity.LegalAddress.PostalCode',
               'Entity.LegalAddress.Country', 'Entity.RegistrationAuthority.RegistrationAuthorityEntityID', 'Entity.EntityCategory',
               'Entity.EntityStatus', 'Entity.EntityCreationDate', 'Registration.InitialRegistrationDate',
               'Registration.LastUpdateDate', 'Registration.RegistrationStatus')
RR_HEADER = ['Relationship.StartNode.NodeID', 'Relationship.StartNode.NodeIDType', 'Relationship.EndNode.NodeID',
             'Relationship.EndNode.NodeIDType', 'Relationship.RelationshipType', 'Relationship.RelationshipStatus',
             'Registration.InitialRegistrationDate', 'Registration.LastUpdateDate', 'Registration.RegistrationStatus',
             'Registration.ValidationSources', 'Relationship.Period.1.startDate', 'Relationship.Period.1.endDate',
             'Relationship.Period.1.periodType']
# Spalten wie in der echten Golden Copy (geprüft am Stand 2026-12-09, 12 Spalten: je fünf Gründe und Verweise)
REPEX_HEADER = ['LEI', 'Exception.Category'] + [f'Exception.Reason.{i}' for i in range(1, 6)] + \
    [f'Exception.Reference.{i}' for i in range(1, 6)]
# Gelesen, aber unter zwei möglichen Namen (je Fassung der GLEIF-Datei): eine der Alternativen genügt
ALTERNATIVES = {'rr': [('Relationship.Period.1.startDate', 'Relationship.Period1.startDate')],
                'repex': [cat.REPEX_CATEGORY, ('Exception.Reason.1', 'ExceptionReason', 'ExceptionReason.1'),
                          ('Exception.Reference.1', 'ExceptionReference', 'ExceptionReference.1')]}
READ = {'level1': (cat.REQUIRED, LEVEL1_READ),
        'rr': (cat.RR_REQUIRED, ('Relationship.RelationshipStatus', 'Registration.RegistrationStatus', 'Registration.LastUpdateDate',
                                 'Registration.ValidationSources')),
        'repex': (('LEI',), ())}


def lei(i):
    return f'5299{i:014d}XX'


def rows(n, seed=7, changed=None, inactive=(), skip=()):
    rnd = random.Random(seed)
    for i in range(n):
        if i in skip:
            continue
        city, zip_ = CITIES[i % len(CITIES)]
        form, elf = FORMS[i % len(FORMS)]
        name = f'{rnd.choice(WORDS)}{rnd.choice(WORDS).lower()} {rnd.choice(WORDS)} {i} {form}'
        if changed and i in changed:
            name = changed[i]
        country = 'AT' if i % 25 == 24 else 'DE'
        status = 'INACTIVE' if i in inactive else 'ACTIVE'
        upd = '2026-11-01T08:00:00Z' if (changed and i in changed) or i in inactive else '2025-03-01T08:00:00Z'
        yield [lei(i), name, f'Industriestraße {i % 90 + 1}', '', city.upper() if i % 7 == 0 else city, zip_, country, f'HRB {100000 + i}', elf,
               'GENERAL', status, '2001-01-01', '2019-05-01T00:00:00Z', upd, 'ISSUED', 'DE', city, zip_, country]


def write(path, n, seed=7, as_zip=None, **kw):
    path = Path(path)
    as_zip = path.suffix.lower() == '.zip' if as_zip is None else as_zip
    if as_zip:
        with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf, zf.open('20261101-gleif-concatenated-file-lei2.csv', 'w') as raw:
            f = io.TextIOWrapper(raw, encoding='utf-8', newline='')
            w = csv.writer(f)
            w.writerow(HEADER)
            w.writerows(rows(n, seed, **kw))
            f.flush()
            f.detach()
    else:
        with open(path, 'w', encoding='utf-8', newline='') as f:
            w = csv.writer(f)
            w.writerow(HEADER)
            w.writerows(rows(n, seed, **kw))
    return path


def rr_rows(n):
    """Jede zehnte Level-1-Firma ist Tochter der vorigen Zehnerfirma (direkt) und der Firma 0 (oberste Mutter)."""
    for i in range(1, n):
        if i % 10:
            continue
        for kind, parent in (('IS_DIRECTLY_CONSOLIDATED_BY', i - 10 if i > 10 else 0), ('IS_ULTIMATELY_CONSOLIDATED_BY', 0)):
            yield [lei(i), 'LEI', lei(parent), 'LEI', kind, 'ACTIVE', '2020-01-01T00:00:00Z', '2026-11-01T08:00:00Z', 'PUBLISHED',
                   'FULLY_CORROBORATED', '2020-01-01T00:00:00Z', '', 'ACCOUNTING_PERIOD']


def repex_rows(n):
    for i in range(5, n, 10):
        yield [lei(i), 'DIRECT_ACCOUNTING_CONSOLIDATION_PARENT', 'NATURAL_PERSONS'] + [''] * 9


def write_level2(path, kind, n):
    header, rows_ = (RR_HEADER, rr_rows(n)) if kind == 'rr' else (REPEX_HEADER, repex_rows(n))
    with open(path, 'w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows_)
    return Path(path)


def _header(path):
    """Kopfzeile einer CSV- oder ZIP-Datei (erster CSV-Eintrag), ohne die Datei ganz zu lesen."""
    path = Path(path)
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as zf:
            member = next((i for i in zf.infolist() if i.filename.lower().endswith('.csv')), None)
            if member is None:
                raise ValueError('ZIP ohne CSV-Eintrag.')
            with zf.open(member) as raw:
                line = raw.readline(200_000)
            return member.filename, next(csv.reader([line.decode('utf-8-sig')]))
    with open(path, encoding='utf-8-sig', newline='') as f:
        return path.name, next(csv.reader([f.readline(200_000)]))


def check(path):
    """Spaltenabgleich einer echten Golden-Copy-Datei: Art (Level 1, RR, REPEX), Dateistand aus dem Namen, fehlende Pflicht- und
    Lesespalten. → dict; ``ok`` nur, wenn alles, was SignalDesk liest, in der Datei steht."""
    name, header = _header(path)
    head = set(header)
    kind = 'rr' if all(c in head for c in cat.RR_REQUIRED) else 'repex' if 'LEI' in head and any(c in head for c in cat.REPEX_CATEGORY) and \
        'Entity.LegalName' not in head else 'level1' if all(c in head for c in cat.REQUIRED) else ''
    stamp = re.search(r'(20\d{2})(\d{2})(\d{2})(?:-(\d{4}))?', name)
    out = {'file': name, 'stand': f'{stamp.group(1)}-{stamp.group(2)}-{stamp.group(3)}' if stamp else 'unbekannt', 'art': kind or 'unbekannt',
           'spalten': len(header), 'fehlt_pflicht': [], 'fehlt_gelesen': []}
    if kind:
        required, read = READ[kind]
        out['fehlt_pflicht'] = [c for c in required if c not in head]
        alt = {c for group in ALTERNATIVES.get(kind, []) for c in group}
        out['fehlt_gelesen'] = [c for c in read if c not in head and c not in alt]
        out['fehlt_gelesen'] += [' oder '.join(g) for g in ALTERNATIVES.get(kind, []) if not any(c in head for c in g)]
    out['ok'] = bool(kind) and not out['fehlt_pflicht'] and not out['fehlt_gelesen']
    return out


def main(argv):
    if argv[:1] == ['--check']:
        results = [check(p) for p in argv[1:]]
        for r in results:
            print(f"{r['file']}: Art {r['art']}, Stand {r['stand']}, {r['spalten']} Spalten – "
                  + ('alle gelesenen Spalten vorhanden' if r['ok'] else
                     f"FEHLT Pflicht: {r['fehlt_pflicht'] or '–'}; FEHLT gelesen: {r['fehlt_gelesen'] or '–'}"))
        return 0 if results and all(r['ok'] for r in results) else 1
    if argv[:1] in (['--rr'], ['--repex']):
        count = int(argv[2]) if len(argv) > 2 else 100_000
        p = write_level2(argv[1], argv[0][2:], count)
        print(f'{p} · {argv[0][2:]} zu {count} Level-1-Firmen · {p.stat().st_size / 1e6:.1f} MB')
        return 0
    target = argv[0]
    count = int(argv[1]) if len(argv) > 1 else 100_000
    p = write(target, count)
    print(f'{p} · {count} Zeilen · {p.stat().st_size / 1e6:.1f} MB')
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
