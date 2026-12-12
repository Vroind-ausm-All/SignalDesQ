# OpenStreetMap nutzbar machen – manuell und offline

Stand 2.0.0-dev9. Hintergrund: Im Praxistest ([`PRAXISTEST_70191.md`](PRAXISTEST_70191.md)) waren die öffentlichen OpenStreetMap-Server bei jedem Versuch überlastet oder nicht erreichbar. Deshalb fragt SignalDesk sie nicht mehr von selbst ab.

## Wie es jetzt läuft

- **OpenStreetMap ist auf „manuell“ gestellt.** Eine Firmensuche fragt keinen öffentlichen OpenStreetMap-Server mehr ab, außer du kreuzt „OpenStreetMap jetzt online abfragen“ an.
- **Mit eingelesener Datei** nutzt jede Suche den lokalen Bestand: offline, sofort, ohne Fehlversuche.
- **Ohne Datei** meldet die Suche bei OpenStreetMap „läuft manuell“ und zeigt, was zu tun ist.

Alles dazu steht unter „Einstellungen → Datenquellen → OpenStreetMap nutzbar machen“ (seit 2.0.0-dev51; vorher auf der Seite „Firmen finden“). Den Stand siehst du in „Finden → Neue Suche“ in der Statuszeile.

## Drei Wege, nach Aufwand

| Weg | Aufwand | Geeignet für |
|---|---|---|
| **Lokaler Auszug** (`.osm.pbf` von download.geofabrik.de) | einmal etwa 10 Minuten: laden, einlesen | ganze Stadt, Landkreis, Region; danach beliebig viele Suchen offline |
| **Handexport aus Overpass Turbo** (`.json` oder `.geojson`) | etwa 2 Minuten je Gebiet | eine PLZ oder ein Ort, wenn du nichts Großes laden willst |
| **Online abfragen** (wie bisher) | keiner | Ausnahme; scheitert oft |

### Lokaler Auszug, Schritt für Schritt

1. `download.geofabrik.de` öffnen: Europe → Germany → Baden-Württemberg → Regierungsbezirk Stuttgart.
2. Die Datei `stuttgart-regbez-latest.osm.pbf` laden (ein Regierungsbezirk hat meist 100–300 MB).
3. In SignalDesk „Datei einlesen“ wählen. Gespeichert werden nur benannte Betriebe, nicht die ganze Karte.
4. Suchen wie gewohnt. Für frische Daten später einen neuen Auszug einlesen; gleiche Einträge werden ersetzt, nicht verdoppelt.

SignalDesk braucht dafür kein Zusatzprogramm.

### Handexport, Schritt für Schritt

1. Ort oder PLZ in die Suche eintragen.
2. „Abfrage in Overpass Turbo öffnen“ anklicken – die Abfrage ist schon fertig eingetragen.
3. Im Browser „Ausführen“, dann „Export“ → „Rohdaten“ oder „GeoJSON“ speichern.
4. Die Datei in SignalDesk einlesen.

## Ganz Deutschland (2.0.0-dev81, AP05)

Für ganz Deutschland (Datei `germany-latest.osm.pbf`, rund 4,6 GB) gibt es zwei Befehle ohne Oberfläche. Der Upload in der
Oberfläche reicht dafür nicht (Grenze 4 GB; die Datei wird nach dem Einlesen gelöscht, ein Fortsetzen braucht sie aber).

| Befehl | Was er tut |
|---|---|
| `python -m sales_tool.research.osm_local zaehlen <datei.osm.pbf> [--json ergebnis.json]` | zählt Betriebe, mit Website und mit Rechtsform im Namen – gesamt und je Bundesland; speichert nichts, gibt nur Zahlen aus |
| `python -m sales_tool.research.osm_local einlesen <datei.osm.pbf> --db <datenbank> [--max-mb 2000]` | liest die Betriebe in den lokalen Bestand; mit Fortschritt in Prozent, Speichergrenze und Fortsetzen |

**Einlesen unterbrochen?** Überschreitet SignalDesk die Speichergrenze, endet der Lauf mit „speichergrenze“ und nennt das Byte,
bis zu dem alles gespeichert ist. Strg+C beendet ihn mit „abgebrochen“. In beiden Fällen setzt derselbe Befehl mit derselben
Datei dort fort (gleicher Dateiname und gleiche Größe); `--neu` beginnt von vorn. Gleiche Einträge werden ersetzt, nicht verdoppelt.

**Bundesland:** über die PLZ des Eintrags (Ortsverzeichnis, Kreisschlüssel); ohne PLZ über die nächste Ortsmitte in höchstens
10 km (Näherung, als „koordinate“ ausgewiesen); sonst „unbekannt“. Einträge mit `addr:country` ungleich DE zählen als „Ausland“.

### Ergebnis des Deutschland-Laufs

1.174.905 benannte OSM-Betriebseinträge, davon 519.743 mit Website und 56.034 mit erkannter Rechtsform im Namen. Zählung 1.339 Sekunden bei 63 MiB Spitzen-RAM. Import 2.163 Sekunden bei 140,5 MiB, Datenbank 309,1 MB.

Die SQLite-Datenbank enthält dieselbe Zahl an Betriebseinträgen und Websites wie die Zählung. Ein Kartenobjekt kann einen Standort derselben Firma bezeichnen. Die Zahl der Rechtsträger und die Abdeckung gegenüber einem Firmenregister erfordern einen gesonderten Abgleich.

### Deutschland-Messung wiederholen

Der geprüfte Auszug umfasst 4.900.989.900 Byte und enthält den Datenstand vom 11. Dezember 2026 um 21:21 UTC.
In einer separaten Windows-Probe mit absichtlich auf 1 MB gesetzter Grenze stoppte der Import nach Byte 192.
Beim zweiten Aufruf setzte er an derselben Stelle fort und erreichte Byte 82.022. Beide Läufe verwendeten dieselbe
Importkennung. Der Vergleich mit der vom Anbieter veröffentlichten MD5-Prüfsumme steht im [Messprotokoll](bench/d0-osm.json).
Der Auszug stammt von [Geofabrik](https://download.geofabrik.de/europe/germany.html). Kartenmaterial
© [OpenStreetMap-Mitwirkende, ODbL 1.0](https://www.openstreetmap.org/copyright).

1. SignalDesk beenden und eine Sicherung erstellen. Mindestens 15 GB freien Platz einplanen (Auszug, Datenbank, Sicherung).
2. `germany-latest.osm.pbf` von `download.geofabrik.de` (Europe → Germany) laden.
3. Im Ordner des Repositorys ausführen:
   `python tools/osm_d0.py deutschland <pfad>/germany-latest.osm.pbf --db <datenbank> --max-mb 2000`
   Die Datenbank ist beim Einzelplatz `~/.akquise-tool/akquise.sqlite3` (oder der beim Start mit `--db` genannte Pfad), im
   Server für mehrere Organisationen die `signaldesk.sqlite3` der Organisation. Das Werkzeug zählt zuerst (ein Durchlauf) und
   liest dann ein (zwei Durchläufe: Betriebe, danach die Lage der Gebäudeumrisse). Die oben gemessenen Zeiten gelten für den verwendeten Windows-Rechner.
4. Bricht der Lauf an der Speichergrenze ab, denselben Befehl noch einmal starten (gezählt wird dann erneut, eingelesen wird ab
   der gespeicherten Stelle). Steht im Ergebnis „teilweise“, ist das ein Teilergebnis, kein Befund.
5. Ergebnis: `docs/bench/d0-osm.json`, Abschnitt `deutschland` – Zahlen je Bundesland, Dauer, Spitzen-RAM, Datenbankgröße; keine
   Namen. Die Datei einchecken und im Arbeitspaket AP05 in `docs/plan/open_intelligence.json` den Nachweis ergänzen (Datum des
   Auszugs, Gesamtzahl, Dauer, Spitzen-RAM, DB-Größe), dann `python tools/plan_status.py --write`.

Die Messung am erfundenen Auszug wiederholt `python tools/osm_d0.py bench 1000000` (Abschnitt `synthetisch`, rund drei Minuten).

## Ganze Stadt oder nur eine PLZ?

| Eingabe | Umkreis | Ergebnis |
|---|---|---|
| `70191` | nur dieser Ort | genau diese PLZ |
| `Stuttgart` | nur dieser Ort | die ganze Stadt mit allen ihren Postleitzahlen |
| `70191` oder `Stuttgart` | 5 bis 75 km | alles im Umkreis um die Ortsmitte |

Für die ganze Stadt gilt beim lokalen Bestand: Ein Betrieb zählt dazu, wenn seine PLZ zur Stadt gehört oder sein Ortsname passt. Betriebe ganz ohne Adresse zählen nur, wenn sie höchstens 5 km von der Ortsmitte liegen.

**Viele Firmen übernehmen:** Der Knopf „Alle Treffer übernehmen“ übernimmt alle offenen Treffer des aktuellen Filters, je Durchgang bis 1.000.

**Viele Firmen auf einmal:** Das Budget je Lauf steht auf 300 neue Firmen und lässt sich im Suchformular bis 5.000 hochsetzen. Es wird auf die gewählten Quellen verteilt. Für ganz Stuttgart meldete GLEIF im Praxistest allein 3.281 Firmen.

## Was gespeichert wird

Name, Art des Betriebs, Anschrift, Website, allgemeine Telefonnummer, Öffnungszeiten, Lage. Keine E-Mail-Adressen, keine Betreibernamen, keine Wohnadressen. Nicht aufgenommen werden öffentliche Einrichtungen, Spielplätze, Parkplätze, Stillgelegtes und alles ohne Namen.

Daten: © OpenStreetMap-Mitwirkende, ODbL 1.0. Die Quelle wird bei jeder übernommenen Firma genannt.

## Grenzen

- **PLZ-Schätzung:** Betriebe ohne PLZ-Angabe bekommen die PLZ des nächsten Betriebs mit PLZ, wenn er höchstens 250 m entfernt liegt. An PLZ-Grenzen kann das danebenliegen; solche Treffer sind in der Suche als geschätzt ausgewiesen. Ohne Nachbarn in 250 m bleibt die PLZ unbekannt und der Betrieb fehlt in der PLZ-genauen Suche.
- **Lage der Gebäudeumrisse** ist der erste Eckpunkt des Umrisses, nicht die Gebäudemitte – auf Gebäudegröße genau.
- **Betriebe ohne Rechtsform im Namen** sind seit 2.0.0-dev9 standardmäßig dabei und als „ohne Rechtsform“ gekennzeichnet. Dahinter kann ein Einzelunternehmen stehen, der Firmenname kann ein Personenname sein – solche Daten haben Personenbezug. Im Suchformular abschaltbar.
- **Telefon und Öffnungszeiten** stammen ungeprüft aus OpenStreetMap und sind so gekennzeichnet. Feiertage, Zeiten über Mitternacht und Sonderformen („nach Vereinbarung“) werden nicht ausgewertet; dann steht „nicht sicher lesbar“.
- Die Zeitangabe für einen Regierungsbezirk ist eine Schätzung. Der Leser wurde zusätzlich mit Dateien aus `osmium` geprüft. Die Messungen am Deutschland-Auszug und an erzeugten Daten stehen im [Messprotokoll](bench/d0-osm.json).
