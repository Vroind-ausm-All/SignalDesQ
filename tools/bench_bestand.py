"""AP06-Messung (2.0.0-dev91): Abgleich lokaler Bestand an einem erfundenen Bestand (500.000 OSM, 100.000 GLEIF, 2.000 CRM).

Aufruf: python tools/bench_bestand.py ARBEITSORDNER [--json docs/bench/ap06-abgleich.json]
Alle Namen, Domains und LEIs sind erfunden; nichts wird abgerufen. Der Arbeitsordner wird überschrieben."""
import json
import platform
import random
import resource
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sales_tool.model import connect, init_db
from sales_tool.research import catalog as cat
from sales_tool import bestand
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
db = out / 'b.sqlite3'
for f in out.glob('b.sqlite3*'): f.unlink()
for f in out.glob('*catalog*'): f.unlink()
rnd = random.Random(6)
W = ['Fiktiv', 'Muster', 'Beispiel', 'Probe', 'Test', 'Demo', 'Schein', 'Erfund']
X = ['Bau', 'Elektro', 'Holz', 'Metall', 'Druck', 'Garten', 'Kfz', 'Back', 'Maler', 'Dach', 'Glas', 'Logistik']
plz = ['%05d' % rnd.randint(1067, 99998) for _ in range(5000)]
name = lambda i: f"{rnd.choice(W)} {rnd.choice(X)} {i % 9000}"
conn = connect(db); init_db(conn)
conn.executemany("INSERT INTO osm_places(osm_id, name, kind_key, kind, website, zip, city, import_id) VALUES (?,?,?,?,?,?,?,1)",
                 ((f'node/{i}', name(i), 'craft', 'electrician', f'w{i % 200000}.example' if i % 3 == 0 else '', rnd.choice(plz), '') for i in range(500000)))
conn.executemany("INSERT INTO leads(company, website, zip) VALUES (?,?,?)", ((name(i) + ' GmbH', f'w{i}.example', rnd.choice(plz)) for i in range(2000)))
conn.commit()
csvp = out / 'l1.csv'
with open(csvp, 'w', encoding='utf-8') as f:
    f.write('LEI,Entity.LegalName,Entity.LegalAddress.City,Entity.LegalAddress.PostalCode,Entity.LegalAddress.Country,Entity.EntityStatus,Registration.RegistrationStatus\n')
    for i in range(100000):
        base = f'BENCH{i:013d}'
        chk = 98 - int(''.join(str(int(c, 36)) for c in base + '00')) % 97
        f.write(f'{base}{chk:02d},{name(i)} GmbH,Ort,{rnd.choice(plz)},DE,ACTIVE,ISSUED\n')
r = cat.import_file(cat.catalog_path(db), csvp, 'golden', ('DE',), filename='l1.csv'); assert r['status'] == 'fertig', r
rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t = time.monotonic(); res = bestand.run(conn, db); secs = round(time.monotonic() - t, 1)
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
report = {'paket': 'AP06', 'datum': time.strftime('%Y-%m-%d'), 'daten': 'erfunden (500.000 OSM-Betriebe, 100.000 GLEIF-Firmen, 2.000 CRM-Firmen)',
          'umgebung': f'Entwicklungsumgebung, {platform.system()} {platform.machine()}, Python {platform.python_version()}',
          'sekunden': secs, 'spitzen_ram_mb_vor': round(rss0 / 1024), 'spitzen_ram_mb_nach': round(rss / 1024),
          'datensaetze': res['datensaetze'], 'verknuepfungen': res['verknuepfungen'],
          'hinweis': 'Nicht an echten Daten gemessen; der Deutschland-Auszug fehlt (AP05). Hochrechnung auf 4 Mio. OSM-Einträge nicht belegt.'}
text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
print(text, end='')
if '--json' in sys.argv:
    Path(sys.argv[sys.argv.index('--json') + 1]).write_text(text, encoding='utf-8')
