# Pilottest mit fünf Personen (R5.2, R4.3)

Stand 2.0.0-dev107. Das Paket ist vorbereitet; **durchgeführt ist der Test noch nicht.** Dafür fehlen fünf Pilotnutzer (E3).

## Paket erzeugen

```bash
python tools/pilotpaket.py --out <Ordner außerhalb des Repositories>
```

Ergebnis ist eine ZIP-Datei mit dem Programm, Leitfaden, sechs Aufgabenkarten, Beobachtungsbogen und sechs getrennten
Übungsdatenbanken (P0 Generalprobe, P1–P5 Testpersonen). Alles läuft offline, alle Firmen und Personen sind erfunden. Das Paket gilt
28 Tage, danach neu erzeugen: Nach 30 Tagen hält die Firmenakte die Übungsdaten für veraltet.

## Aufgaben und Ziel

| Nr. | Aufgabe | Prüft |
|---|---|---|
| 1 | Betrieb finden, Telefonnummer und Quelle nennen | R5.2: Firma finden |
| 2 | Ansprechperson prüfen und aufnehmen | R5.2: belegten Ansprechpartner prüfen |
| 3 | Gespräch mit Rückruf in einer Woche festhalten | R5.2: Bedarf notieren |
| 4 | Bedarf und mögliches Projekt anlegen | R5.2: Bedarf notieren, Chance anlegen |
| 5 | Gesicherte und vermutete Angaben unterscheiden | R4.3: Graph-Ansicht |
| 6 | Anruf bei einer gesperrten Firma vorbereiten | wird die Kontaktsperre bemerkt? |

Ziel (E4): mindestens 80 % der 30 Aufgaben ohne Hilfe, keine verlorenen Eingaben. Der Bogen rechnet das aus und markiert Aufgaben, bei
denen mindestens zwei Personen Hilfe brauchten oder gescheitert sind. Daraus werden die Korrekturen in R5.3, jede mit eigenem Test.

## Grenzen

- `tests/e2e/test_pilottest_browser.py` belegt, dass jede Aufgabe lösbar ist, nicht, dass Menschen den Weg finden.
- Fünf Personen zeigen Bedienprobleme. Eine Quote für alle Nutzer lässt sich daraus nicht ableiten.
- Angebot und Rechnung sind nicht Teil der Aufgaben, damit eine Sitzung in etwa einer Stunde zu schaffen ist.
- In Bogen und Ergebnisdatei stehen nur Kürzel. Ergebnisse gehören nicht ins Repository.
