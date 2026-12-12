# Vergleich der Firmenrecherche in dev94 und dev95

Messung vom 12.12.2026. Dieselben 100 unabhängig ausgewählten Verzeichniseinträge aus Handwerk (34), Beratung (33) und Werkzeugmaschinenbau (33). Die private Referenzliste und die Ergebnisse je Firma liegen außerhalb des Repositorys. Die beiden Läufe vergleichen die Produktwege unter realen Abrufbedingungen.

| Beobachtung | dev94 | dev95 |
|---|---:|---:|
| Erstimport aus Name und PLZ/Ort (von 100) | 100 | 100 |
| Nach erneutem Import als vorhanden erkannt | 100 | 100 |
| Strukturierter Ort im importierten Datensatz | 0 | 87 |
| Website-Vorschlag aus dem Suchschritt (von 100) | 21 | 19 |
| Davon gleicher Host wie im Verzeichnis | 15 | 14 |
| Davon abweichender Host | 4 | 3 |
| Automatisch übernommene Website | 0 | 0 |
| Suchschritt mit Abruffehler | 54 | 56 |
| Ausgelesenes Impressum bei 94 vorgegebenen Links | 58 | 56 |
| Fälle mit extrahierter Registernummer (von 100) | 52 | 42 |
| Fälle mit mindestens einer extrahierten beruflichen Rolle | 40 | 31 |

**Einordnung.** Zwei Chargen mit je 50 Einträgen in einer frischen Datenbank. Die Website-Suche erhielt nur Firmenname und Ortsangabe. Der zweite Versuch nutzte die 94 bekannten Verzeichnislinks zur Impressumsprüfung und in dev95 den Namen des gesuchten Rechtsträgers. Sechs Einträge hatten keinen Verzeichnislink. Je Lauf höchstens sechs parallele Firmen, Zeitlimit 40 Sekunden für die Website-Suche und 32 Sekunden für die Impressumsprüfung. Externe Server und deren Abrufregeln können sich zwischen den Läufen ändern. Bei feststehenden Eingaben ist die Ortsübernahme reproduzierbar.

Bei zwei zuvor gemischten Konzernimpressen passten Name und Registernummer im neuen Lauf zum zuvor gegengelesenen Anbieterabschnitt. Eine geschäftliche Rolle in Klammern wurde wiedergefunden. Ein weiterer bekannter Fall war durch die Abrufregeln der Website gesperrt. Die automatisierten Regressionstests decken diese Struktur mit erfundenen Unternehmen ab.

**Fachliche Abnahme offen.** Sieben Anbieterangaben sind separat nachgelesen. Für 0/100 Fälle liegen zwei unabhängige menschliche Bestätigungen vor. Die neue Pilotprüfung verweigert die Endmessung der unfertigen Referenzliste. Gleiche Hosts sind kein Nachweis für denselben Rechtsträger. Aus dieser Messung lassen sich daher weder eine belastbare Zuordnungspräzision noch der Rollen-Recall für den Markt ableiten. Sichtungskosten und Arbeitsminuten der fachlichen Prüfung sind offen.
