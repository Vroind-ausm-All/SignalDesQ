# Website-Suche in dev96

## Auswertung der gespeicherten Messung

Der Blindlauf in dev95 erhielt nur Firmennamen und Ortsangaben. Bei 56 von 100 Firmen blieb die Suche wegen mindestens eines Abruffehlers unvollständig. 35 Berichte meldeten einen, 12 meldeten zwei, 7 meldeten drei und 2 meldeten vier fehlgeschlagene Domainprüfungen. Das ergibt 88 fehlgeschlagene Domainprüfungen. Die einzelnen Ursachen lassen sich aus diesen alten Berichten nicht rekonstruieren.

Für dieselben 56 Firmen liefert der **separate Lauf mit vorgegebenen Verzeichnislinks** folgende Beobachtungen. Andere Startadressen können zu anderen Ergebnissen führen.

| Ergebnis am Verzeichnislink | Firmen |
|---|---:|
| Impressum ausgelesen | 25 |
| Abruf wegen robots.txt gesperrt | 11 |
| TLS-Fehler | 5 |
| Kein auswertbares Impressum | 5 |
| Kein Verzeichnislink | 3 |
| Kein DNS-Eintrag | 2 |
| HTTP 401 bzw. 403 | 2 |
| Weiterleitungsfehler | 2 |
| Verbindungsfehler | 1 |

## Reproduzierbare Gegenprobe

Für eine erfundene Firma wurden die 21 beobachteten technischen Fehler der Verzeichnislink-Prüfung erneut an den normalen Suchschritt des Firmenberichts übergeben. Beide Versionen erhielten dieselben Antworttypen, pro Fall eine Domain und keine weiteren Merkmale. Die Wiedergabe erfolgte lokal. Die Berichte enthielten keine automatisch bestätigte Website.

| Firmenbericht bei identischen Fehlern | dev95 | dev96 |
|---|---:|---:|
| Prüfung als unvollständig eingestuft | 21/21 | 21/21 |
| Konkreter Fehlertyp im Bericht maschinenlesbar erhalten | 0/21 | 21/21 |

Separate Regressionstests prüfen die sichtbaren Hinweise in Bericht und Sichtung, ein mehrdeutiges Impressum, blockierte Impressumslinks, erfolglose Standardpfade, eine später erreichbare Fundstelle und den Offline-Modus. Die Messung belegt die verbesserte Diagnose. Für Trefferquote und Zuordnungspräzision bleibt die unabhängige Endmessung offen.

[Vergleich dev94 und dev95](P0_DEV95.md)
