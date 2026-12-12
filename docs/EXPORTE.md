# Tabellen-Exporte – Inventar und Formelschutz

Stand 2.0.0-dev80 (AP12, Prüfbericht F11, R6.7). Quelle im Code: `sales_tool/exports.py::INVENTORY`.

Eine Tabellenkalkulation (Excel, LibreOffice) liest eine Zelle, die mit `=`, `+`, `-`, `@`, Tabulator oder Wagenrücklauf
beginnt, als Formel. Firmennamen, Notizen und Website-Texte stammen teils von außen. Deshalb gilt für jeden Export:

- **Apostroph:** `exports.safe_cell` setzt vor eine solche Zelle ein `'`. Reine Zahlen (auch negative wie `-12,50`) bleiben
  Zahlen. Alle Exporte schreiben über `exports.csv_text` (UTF-8 mit BOM, Semikolon, CRLF).
- **DATEV:** Im Buchungsstapel stünde das Apostroph im Buchungstext. Dort werden die Zeichen am Feldanfang entfernt
  (`datev._text`, `datev._beleg`). Der Stapel ist für DATEV gedacht, nicht zum Öffnen in Excel.

| Schlüssel | Ort | Weg | Schutz |
|---|---|---|---|
| `buchhaltung-rechnungen` | `sales_tool/accounting.py::export_csv` | Buchhaltung → Exporte, `GET /api/accounting/export/rechnungen.csv` | Apostroph |
| `buchhaltung-ausgaben` | `sales_tool/accounting.py::export_csv` | Buchhaltung → Exporte, `GET /api/accounting/export/ausgaben.csv` | Apostroph |
| `buchhaltung-buchungen` | `sales_tool/accounting.py::export_csv` | Buchhaltung → Exporte, `GET /api/accounting/export/buchungen.csv` | Apostroph |
| `datev-buchungsstapel` | `sales_tool/datev.py::buchungsstapel` | Buchhaltung → DATEV, `GET /api/accounting/export/datev.csv` | Zeichen am Feldanfang entfernt |
| `pilot-stichprobe` | `sales_tool/pilot.py::export_csv` | Recherchepilot, `GET /api/pilot/<id>/export.csv` | Apostroph |
| `recherche-uebersicht` | `sales_tool/research_center.py::export_csv` | Recherchezentrale, `GET /api/research-center/export.csv` | Apostroph |
| `benchmark-fehlklassifikationen` | `tools/research_benchmark.py::measure` | `python tools/research_benchmark.py measure …` (lokale Datei außerhalb des Repositorys) | Apostroph |
| `gleif-beispieldatei` | `tools/make_gleif_sample.py::main` | `python tools/make_gleif_sample.py …` (erfundene Testdaten) | nur feste, erfundene Werte – geprüft |

Keine Tabellen-Exporte sind: Organisationsgraph und Dossier (JSON, Markdown), Termine (ICS), E-Rechnung (XML),
Datenexport einer Organisation (SQLite in ZIP).

**Prüfung:** `tests/test_ap12_exports.py` füllt jeden Export mit Formel-Werten und prüft jede Zelle. Derselbe Test sucht im
Code nach Stellen, die Tabellen schreiben oder als CSV ausliefern; eine neue Stelle ohne Eintrag hier und in `INVENTORY`
macht ihn rot.

**Offen (organisatorisch):** Probeimport des DATEV-Stapels bei der Steuerberatung und Sichtprüfung in Excel und LibreOffice
(R5.6).

## Herkunft im Rechercheexport

Die Spalte „Herkunft des Firmenfunds“ nennt pro erfasstem Fund die Quelle, Lizenzangabe,
verfügbare Namensnennung, Abrufdatum und Fundstelle. Zusammengeführte Firmen können mehrere
Fundquellen haben. Bei fehlendem Herkunftseintrag wird dies ausgewiesen. Die Spalte bezieht
sich auf die Herkunft des Firmenfunds. Für angereicherte Einzelwerte enthält die Firmenakte
eigene Feldbelege. Der Export erteilt keine Kontakterlaubnis.

Für die Nutzung des Pilotexports prüft der Betreiber die konkreten Daten, seine Empfänger und
den Zweck. Für LEI-Referenzdaten gelten die [GLEIF-Bedingungen](https://www.gleif.org/en/meta/lei-data-terms-of-use).
Für OSM-Daten sind Namensnennung und [OpenStreetMap-Lizenz](https://www.openstreetmap.org/copyright)
zu berücksichtigen. Externe Verzeichnisse der internen Qualitätsstichprobe haben keine
dokumentierte Freigabe als Kundenbestand.
