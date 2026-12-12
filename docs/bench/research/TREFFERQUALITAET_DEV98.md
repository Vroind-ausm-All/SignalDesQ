# Trefferqualität auf denselben 100 Firmen

Am 12. Dezember 2026 fand der Firmenbericht in 16 von 100 Fällen anhand von Firmenname und Ortsangabe einen Website-Vorschlag, der zur veröffentlichten Verzeichnisdomain und weiter zu einer Person mit belegter Rolle führte. Auf dem vorherigen Stand dev97 waren es 10. Alle sechs zusätzlichen Fälle stammen aus den 93 Firmen außerhalb der sieben bereits früher einzeln untersuchten Entwicklungsfälle. Die Auswertung diente der Entwicklung und ersetzt keine unabhängige Stichprobe.

## Woher der frühere Rückgang kam

Die gespeicherten **damaligen Live-Läufe** für dev94 und dev95 verwenden dieselbe Firmenliste. Drei frühere Website-Vorschläge fielen weg, einer kam hinzu (21 → 19). Bei zwei Verlusten meldete der Bericht Abruffehler, beim dritten einen Gegenbeleg. Bei der Rollenextraktion fielen zehn frühere Fälle weg, einer kam hinzu (40 → 31). Acht der zehn verlorenen Fälle hatten weiterhin ein lesbares Impressum. Bei je einem Fall verhinderten die Abrufregeln bzw. das Zeitlimit die Auswertung. [Ursprüngliche Messung](P0_DEV95.md)

Die **Wiedergabe auf denselben Seiten** trennt den Programmeffekt von den unterschiedlichen Abrufen. Zwischen dev94 und dev95 verloren hier sieben Fälle ihre extrahierte Rolle, einer kam hinzu. In fünf Verlustfällen verlangte die neuere Version die Auswahl unter mehreren erkannten Rechtsträgern. In zwei Fällen begrenzte sie die Auswertung auf einen einzelnen Anbieterabschnitt. Die Auswahl bei unklarer Firmenidentität bleibt erhalten. Zu einem beruflichen Ansprechpartner müssen Name und Funktion im Text belegt sein.

## Ergebnisse der gepaarten Wiedergabe

Alle vier Versionen erhielten dieselben 100 Firmen und dieselben gespeicherten Webantworten. Jede Zahl in den ersten sieben Zeilen zählt Firmenfälle. Das Verzeichnis führt für 94 Firmen eine Website.

| Messgröße | dev94 | dev95 | dev97 vor diesem PR | dev98 | Gewinn / Verlust gegenüber dev97 |
|---|---:|---:|---:|---:|---|
| Verzeichnisdomain unter den erzeugten Suchzielen | 38 | 39 | 39 | 49 | +10 / 0 |
| Firmenbericht liefert einen Website-Vorschlag | 19 | 17 | 17 | 20 | +3 / 0 |
| Vorschlag mit demselben Host wie im Verzeichnis | 17 | 16 | 16 | 19 | +3 / 0 |
| Bestätigter Vorschlag mit Verzeichnishost liefert in der Firmenakte eine Person mit belegter Rolle | 10 | 10 | 10 | 16 | +6 / 0 |
| Separat vorgegebene Verzeichnis-URL liefert mindestens eine extrahierte Rolle | 39 | 33 | 33 | 40 | +7 / 0 |
| Davon Fälle mit gültigen Textbelegen für Name und Funktion | 36 | 30 | 30 | 39 | +9 / 0 |
| Davon auch normalisierter Anbietername und Rechtsform wie im Verzeichnis | 23 | 24 | 24 | 32 | +8 / 0 |
| Einzelne Person-Rollen-Kandidaten mit beiden Textbelegen | 64 | 45 | 45 | 63 | +18 / 0 (Name und Rolle je Firma) |

Bei vier der sechs neu vollständig recherchierten Firmen war schon vorher die richtige Domain vorgeschlagen worden. Zwei kamen mit einem zusätzlichen passenden Website-Vorschlag hinzu. Über die vorgegebenen Links verteilen sich die 18 zusätzlichen namentlichen Rollen auf zehn Firmen. Alle 45 zuvor belegten Kombinationen aus Firma, Person und Rolle wurden wiedergefunden.

Ein Website-Vorschlag wich in beiden jüngsten Versionen vom Verzeichnishost ab. Seine Richtigkeit bleibt offen. Beide Versionen speicherten in dieser Stichprobe **null Websites automatisch**. In der getrennten Prüfung der 94 vorgegebenen Links lieferten beide 56 auswertbare Impressen. Eine Rolle konnte dort für 39 der 100 Firmen belegt werden. Die Zahl 16 beschreibt dagegen den gesamten Weg ab einem leeren Website-Feld, einschließlich der Prüfung des Vorschlags.

## Wo die zusätzlichen Treffer liegen

Die Zahlen je Branche zeigen den Weg vom vorherigen Stand dev97 zu dev98. Die mittlere Messspalte startet mit der vorgegebenen Verzeichnis-URL. Die letzte Spalte startet nur mit Firmenname und Ort.

| Branche | Firmen | Vorschlag mit Verzeichnishost | Belegte Rolle über Verzeichnislink | Passender Vorschlag führt zu belegter Rolle |
|---|---:|---:|---:|---:|
| Handwerk | 34 | 5 → 5 | 13 → 14 | 5 → 5 |
| Beratung und Dienstleistung | 33 | 8 → 11 | 12 → 16 | 5 → 9 |
| Industrie | 33 | 3 → 3 | 5 → 9 | 0 → 2 |

Alle drei zusätzlich passenden Website-Vorschläge stammen aus der Dienstleistungsgruppe. Zwei davon kamen über die mit Bindestrich verbundenen ersten beiden Namensteile, einer über die kurze .com-Domain. Ein Kontrolllauf mit leerem OSM-Index fand für dieselben Firmen die gleichen passenden Hosts und belegten Rollen. Ein zusätzlicher Treffer durch OpenStreetMap ließ sich in dieser Stichprobe somit nicht nachweisen. Im Handwerk liefert die Suche ab einem leeren Website-Feld weiterhin fünf Firmen mit belegter Rolle. Dort liegt der einzelne Zugewinn bei der Auswertung eines bereits bekannten Firmenlinks.

## Was im Produkt geändert wurde

- **Firmenbericht und Trefferprüfung** prüfen bei mehrteiligen Namen auch die ersten beiden Bestandteile mit Bindestrich sowie die kurze Markendomain unter `.com`. Ein eindeutiger lokaler OpenStreetMap-Treffer mit passendem Namenskern und passender PLZ kann eine zusätzliche Domain liefern. Abweichende bekannte Rechtsformen, mehrere unterschiedliche Standortdomains, Plattformdomains und gesperrte bzw. abgelehnte OSM-Hinweise scheiden aus. Ein Hinweis durchläuft dieselbe Impressumsprüfung wie die übrigen Ziele. Pro Firma gilt weiter die Grenze von zwölf. Die Zahl geplanter Ziele im Vergleich steigt von 850 auf 974.
- **Impressum** erkennt die gemeinsame Rollenüberschrift über einer Namensliste, mit Komma oder Semikolon fortgesetzte Zeilen, nachgestellte Funktionsbezeichnungen, mittlere Initialen und Klammerzusätze. Die Funktion und der Name müssen sich im Originaltext wiederfinden. Äquivalente Schreibweisen wie „und“ und „&“ werden bei der Auswahl des Anbieterabschnitts berücksichtigt. Mehrdeutige Zuordnungen bleiben offen. [Regressionstests mit erfundenen Unternehmen](../../../tests/test_recherche_trefferqualitaet.py)

## Quellen, Kontrolle und Wiederholung

Die unveränderte Auswahl umfasst 34 Handwerks-, 33 Beratungs- und 33 Industrieunternehmen. Die zuvor gespeicherten Auswahldateien für dev94 und dev95 sind bytegleich (SHA-256 `3670e992a8d3311b6254075e851d1c44886f861413005fb64d2cc54a0f6fa9e8`). Die veröffentlichten Firmenlinks stammen aus der [Elektro-Innung Esslingen-Nürtingen](https://www.elektroinnung-es-nt.de/unsere-innung/innungsbetriebe.html), dem [BDU](https://www.bdu.de/verband/mitgliederliste/) und dem [VDW](https://vdw.de/der-vdw/mitglieder/). Der lokale Standortbestand stammt aus dem [Deutschland-Auszug von Geofabrik](https://download.geofabrik.de/europe/germany.html) mit Stand 11.12.2026, © [OpenStreetMap-Mitwirkende, ODbL 1.0](https://www.openstreetmap.org/copyright).

1. Veröffentlichte Firmenauftritte einmal mit den regulären Abrufregeln der App einlesen. Bei den drei Links mit Unterpfad zusätzlich die Startseite desselben Hosts erfassen. Zu den aus den Firmennamen generierten Suchzielen kamen 18 weitere, unabhängig in OSM oder den Verzeichnissen veröffentlichte Hosts als mögliche Alternativen hinzu. Der gemeinsame Bestand enthält 156 verschiedene Antwortinhalte sowie die aufgezeichneten Fehler.
2. Beide Produktwege unverändert aufrufen. Der **Firmenbericht** beginnt mit Name und Ortsangabe. Das erwartete Vergleichsziel wird erst danach ausgewertet. Für die **Rollenprüfung** startet ein separater Lauf am veröffentlichten Firmenlink. Ein Übereinstimmen des Hosts ignoriert ausschließlich Groß-/Kleinschreibung und ein führendes `www.`. Bei gleichem Host bestätigt der Vergleich den tatsächlichen Vorschlag in einer temporären Firmenakte und startet dort „Impressum & Firmendaten“. Für den vollständigen Weg zählen nur Personen mit beiden Belegen im gespeicherten Prüfergebnis. Die Bestätigung im Vergleich verwendet den Verzeichnishost als Prüfmaßstab. Im laufenden Produkt entscheidet der Nutzer.
3. Die [Wiedergabe](replay_firmen.py) prüft die Inhalts-Hashes und sperrt Netzverbindungen. Seiten außerhalb des aufgenommenen Bestands bleiben unbeobachtet. Die früheren Live-Zahlen und diese kontrollierten Zahlen haben daher unterschiedliche Abrufbedingungen. Die exakten Vergleichsstände sind `a940fa1` (dev94), `c92bd37` (dev95) und `6cd32c8` (dev97).

```text
python docs/bench/research/replay_firmen.py --code PFAD_ZUM_APP_STAND --faelle auswahl.json --aufnahmen AUFNAHMEORDNER --osm DEUTSCHLANDBESTAND.sqlite3 --einzelfaelle lokale_ergebnisse.json
```

Der Aufnahmeordner enthält `index-plus.jsonl` (ein Eintrag je Fall), `weitere.jsonl` (zusätzliche Hosts) und die anhand ihres SHA-256 benannten komprimierten Antwortkörper. Firmenliste, Seiten und Einzelbelege verbleiben lokal. Die Messung belegt den Zugewinn auf diesem Bestand. Für eine Aussage zu marktweiter Präzision, Vollständigkeit aller Rollen oder Aktualität der Personen fehlen weiterhin unabhängig geprüfte Sollangaben.
