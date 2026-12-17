# Bestandteile und Lizenzen (SBOM)

Automatisch erzeugt mit `tools/make_sbom.py` für SignalDesk 2.0.0-dev103 (maschinenlesbar: `sbom/signaldesk.cdx.json`, CycloneDX 1.5). Nicht von Hand ändern.

**SignalDesk selbst:** MIT-Lizenz, Kern ohne Fremdpakete (nur Python-Standardbibliothek).

## Laufzeit und mitgelieferte Daten

| Bestandteil | Version | Lizenz | Nötig? | Hinweis |
|---|---|---|---|---|
| CPython | 3.11–3.14 | PSF-2.0 | ja | Python-Laufzeit (vom Nutzer installiert bzw. per winget/python.org) |
| Chromium (Playwright-Download) | zur Playwright-Version passend | BSD-3-Clause | optional | Nur Variante browser/team/voll: Browser für JavaScript-Seiten, lädt `playwright install chromium` |
| gemeinden_de.json | 2026-11-06 | CC-BY-4.0 | ja | GeoNames Postal Codes DE (https://download.geonames.org/export/zip/) |
| Geist 400 (geist-400.woff2) | 5.3.0 | OFL-1.1 | ja | @fontsource/geist-sans 5.3.0, files/geist-sans-latin-400-normal.woff2 |
| Geist 500 (geist-500.woff2) | 5.3.0 | OFL-1.1 | ja | @fontsource/geist-sans 5.3.0, files/geist-sans-latin-500-normal.woff2 |
| Geist 600 (geist-600.woff2) | 5.3.0 | OFL-1.1 | ja | @fontsource/geist-sans 5.3.0, files/geist-sans-latin-600-normal.woff2 |
| JetBrains Mono 400 (jetbrains-mono-400.woff2) | 5.3.0 | OFL-1.1 | ja | @fontsource/jetbrains-mono 5.3.0, files/jetbrains-mono-latin-400-normal.woff2 |
| JetBrains Mono 500 (jetbrains-mono-500.woff2) | 5.3.0 | OFL-1.1 | ja | @fontsource/jetbrains-mono 5.3.0, files/jetbrains-mono-latin-500-normal.woff2 |

## Gebündelte JavaScript-Bibliotheken

Lokal im Paket (kein CDN), Prüfsumme in `sales_tool/public/vendor/VENDOR.json`.

| Bibliothek | Version | Lizenz | Datei | Zweck |
|---|---|---|---|---|
| cytoscape | 3.35.0 | MIT | sales_tool/public/vendor/cytoscape.min.js | Graph-Ansicht der Firmenakte (Organisation, Buying Center) |

## Python-Pakete je Installationsvariante

Feste Versionen mit SHA-256-Prüfsummen in `requirements-lock-*.txt`; installiert nur, wenn die Variante es verlangt.

| Paket | Version | Lizenz | Variante(n) | veröffentlicht |
|---|---|---|---|---|
| babel | 2.18.0 | BSD-3-Clause | research | 2026-02-01 |
| certifi | 2026.10.23 | MPL-2.0 | research | 2026-10-23 |
| cffi | 2.1.1 | MIT-0 | team | 2026-08-03 |
| charset-normalizer | 3.5.2 | MIT | research | 2026-09-30 |
| courlan | 1.4.0 | Apache-2.0 | research | 2026-06-01 |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | team | 2026-09-30 |
| dateparser | 1.5.0 | BSD-3-Clause | research | 2026-11-04 |
| greenlet | 3.5.6 | MIT AND PSF-2.0 | browser | 2026-09-14 |
| htmldate | 1.11.0 | Apache-2.0 | research | 2026-10-02 |
| justext | 3.0.2 | BSD-2-Clause | research | 2025-02-25 |
| lxml-html-clean | 0.4.7 | BSD-3-Clause | research | 2026-11-26 |
| lxml | 6.1.3 | BSD-3-Clause | research | 2026-09-02 |
| playwright | 1.64.1 | Apache-2.0 | browser | 2026-11-11 |
| pycparser | 3.12 | BSD-3-Clause | team | 2026-10-22 |
| pyee | 13.0.1 | MIT | browser |  |
| python-dateutil | 4.0.0 | BSD-3-Clause | research | 2026-11-01 |
| pytz | 2026.6 | MIT | research | 2026-10-29 |
| rapidfuzz | 3.14.6 | MIT | research | 2026-08-30 |
| regex | 2026.11.9 | Apache-2.0 AND CNRI-Python | research | 2026-11-09 |
| tld | 0.13.2 | MPL-1.1 OR GPL-2.0-only OR LGPL-2.1-or-later | research | 2026-03-06 |
| trafilatura | 2.3.1 | Apache-2.0 | research | 2026-10-06 |
| typing-extensions | 4.16.0 | PSF-2.0 | browser |  |
| tzdata | 2026.6 | Apache-2.0 | research | 2026-10-28 |
| tzlocal | 5.4.5 | MIT | research | 2026-10-22 |
| urllib3 | 2.8.0 | MIT | research | 2026-09-15 |

## Abgefragte Online-Quellen (zur Laufzeit, nur auf Auftrag)

| Quelle | Adresse | Datenlizenz |
|---|---|---|
| GLEIF API / Golden Copy | https://api.gleif.org/ | CC0-1.0 |
| Wikidata SPARQL | https://query.wikidata.org/ | CC0-1.0 |
| OpenStreetMap Overpass | https://overpass-api.de/ | ODbL-1.0 |
| OpenStreetMap Nominatim | https://nominatim.openstreetmap.org/ | ODbL-1.0 |
| TED – Tenders Electronic Daily | https://api.ted.europa.eu/ | CC-BY-4.0 |
| GeoNames Postal Codes | https://download.geonames.org/export/zip/ | CC-BY-4.0 |

**Copyleft-Hinweis:** Keine Bibliothek verlangt GPL/AGPL. `tld` ist mehrfach lizenziert (MPL-1.1 ODER GPL-2.0 ODER LGPL-2.1+) – SignalDesk nutzt es unter MPL-1.1, und nur in der Variante „voll“. MPL-2.0 (certifi) betrifft nur Änderungen an diesen Dateien selbst. ODbL (OpenStreetMap) gilt für die abgefragten **Daten** (Namensnennung „© OpenStreetMap-Mitwirkende“, Share-Alike bei Weitergabe einer Datenbank), nicht für den Programmcode.
