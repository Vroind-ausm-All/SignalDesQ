# Incident- und Rollbackplan (ab 2.0.0-dev88, AP15)

Gilt für den Server für mehrere Organisationen (`docs/BETRIEB_SERVER.md`). Einzelplatz und Team-Betrieb: Abschnitt 6.
Befehle kurz als `betreiber …` für `sudo -u signaldesk /opt/signaldesk/.venv/bin/python -m sales_tool.betreiber --root $R`.

## 1. Rollen und Erreichbarkeit

| Rolle | Aufgabe | Wer (beim Einrichten eintragen) |
|---|---|---|
| Bereitschaft | nimmt Alarme an, stuft ein, startet diesen Plan | _Name, Telefon, Vertretung_ |
| Betrieb | Server, Sicherung, Wiederherstellung, Rollback | _Name_ |
| Verantwortung Datenschutz | entscheidet über Meldung nach Art. 33 DSGVO (72 Stunden) und Information der Organisationen | _Name_ |
| Kontakt je Organisation | wird bei Ausfall oder Datenverlust informiert | Verwaltung der Organisation (Konto mit Rolle `admin`) |

Die Liste gehört in die Betriebsunterlagen außerhalb dieses Repositorys; hier stehen nur die Rollen. SignalDesk selbst versendet
keine E-Mails oder Nachrichten. Alarme laufen über den Webhook des Betreibers (Abschnitt 2), Informationen an Organisationen
schreibt ein Mensch.

## 2. Alarmkette

```
signaldesk-ueberwachung.timer (alle 15 min)
  └─ betreiber ueberwachen
       ├─ /readyz-Prüfungen: Verzeichnis beschreibbar, jede Organisation lesbar und auf aktuellem Schema, ≥ 512 MB frei,
       │   letzte geprüfte Sicherung ≤ 26 h
       ├─ Protokoll-Anker: vorhanden, ≤ 26 h alt, Kette passt noch dazu (nichts abgeschnitten oder verändert)
       └─ Meldung bei Wechsel sofort, anhaltender Alarm alle 24 h, nicht zugestellte Meldung beim nächsten Lauf
            ├─ immer: Zeile in $SIGNALDESK_ROOT/alarme.jsonl, Rückgabewert 1 → systemctl --failed
            └─ falls eingerichtet: HTTPS-POST an SIGNALDESK_ALARM_WEBHOOK (/etc/signaldesk/alarm.geheim)
                 → Alarmdienst des Betreibers (z. B. Bereitschaftstelefon, Chat, Ticket)
```

- **Einrichten:** `alarm.geheim` mit einer Zeile `SIGNALDESK_ALARM_WEBHOOK=https://…` (chmod 0640, root:signaldesk), Timer
  aktivieren, dann **`betreiber alarm-test`**. Die Probemeldung muss beim Alarmdienst ankommen. Das bei jeder Änderung am
  Alarmdienst und einmal im Quartal wiederholen.
- **Ziel des Webhooks:** nur HTTPS auf Port 443 an eine öffentliche Adresse (die Ausgangsregeln lassen nichts anderes zu); HTTP
  nur an 127.0.0.1, etwa für einen Weiterleitungsdienst auf demselben Rechner. Weiterleitungen werden nicht verfolgt.
- **Inhalt einer Meldung** (`signaldesk-alarm-1`): Zeit, Status (`alarm`, `entwarnung`, `test`), Grund, Version und je Problem
  Name, Stufe und eine kurze Angabe. Keine Kennungen der Organisationen, keine Personendaten, kein Token.
- **Von außen** zusätzlich `/healthz` und `/readyz` über den Proxy abfragen (fällt der ganze Rechner aus, meldet sich der
  Timer nicht mehr).

## 3. Einstufung

| Stufe | Beispiele | Reaktion |
|---|---|---|
| **S1 kritisch** | Dienst aus, Datenverlust, Verdacht auf Einbruch, Daten einer Organisation bei einer anderen sichtbar | sofort; Organisationen informieren; Datenschutz einbeziehen |
| **S2 hoch** | Alarm `organisationen` (Schema, nicht lesbar), `verzeichnis`, `anker` mit „gekürzt“/„verändert“, Sicherung seit > 26 h nicht geprüft | am selben Tag |
| **S3 normal** | `speicher` knapp, `anker` nur zu alt, einzelne Funktion gestört | nächster Arbeitstag |

Ein Alarm `anker` mit „gekürzt“ oder „verändert“ ist bis zur Klärung **S1-Verdacht** (jemand mit Schreibrechten hat das
Verwaltungsprotokoll angefasst): Server nicht neu aufsetzen, bevor die Dateien gesichert sind (Abschnitt 4, Schritt 2).

## 4. Ablauf eines Incidents

1. **Annehmen und festhalten:** Uhrzeit, Alarm (Zeile aus `alarme.jsonl`), wer übernimmt. Eine Notiz je Incident, fortlaufend.
2. **Sichern, bevor etwas geändert wird:** `betreiber sichern --verschluesselt --pruefen --ziel …` (wenn möglich), dazu
   `organisationen.sqlite3`, `alarme.jsonl` und `/var/log/signaldesk/betrieb.jsonl` kopieren.
3. **Eingrenzen:** `betreiber zustand --ziel …` (Einzelheiten mit Kennungen nur lokal), `betreiber protokoll-pruefen --anker
   <jüngster Anker>`, `journalctl -u signaldesk-mandanten`.
4. **Beheben:** je nach Fall Abschnitt 5 (Rollback) oder Wiederherstellung (`docs/BETRIEB_SERVER.md`, Abschnitt 6).
5. **Prüfen:** `betreiber ueberwachen` meldet Entwarnung, `/readyz` 200, Anmeldung einer Probe-Organisation.
6. **Nachbereiten:** Ursache, Dauer, betroffene Organisationen, Meldung nach Art. 33 ja/nein mit Begründung, Maßnahme mit
   Test, der den Fehler vorher gezeigt hätte (Regel 11).

## 5. Rollback

**Grundsatz:** Migrationen laufen nur vorwärts (`ALTER TABLE … ADD COLUMN`). Ein Rollback ist darum immer das Zurückspielen
des Sicherungssatzes von **vor** dem Update, nie ein Rückbau des Schemas von Hand. Vor jedem Update deshalb:

```
betreiber anker-ablegen --nach $SIGNALDESK_ANKER_ZIEL
betreiber sichern --verschluesselt --pruefen --ziel $SIGNALDESK_SICHERUNG_ZIEL     # Satzname notieren
```

### 5a. Release zurücknehmen (Code)

1. Dienst anhalten: `systemctl stop signaldesk-mandanten`.
2. Vorige Release-Version prüfen (Signatur und Prüfsumme, `docs/BETRIEB_SERVER.md` Abschnitt 2a) und nach `/opt/signaldesk`
   entpacken, `.venv` wie beim Einrichten.
3. **Vor dem Start** mit der alten Version `betreiber zustand --ziel …` aufrufen. Nennt er „Schema N statt M“, hat das neue
   Release das Schema erhöht: **erst 5b, dann starten.** (R7.1, 2.0.0-dev102: Bis einschließlich 2.0.0-dev101 kennzeichnete
   eine ältere Version beim Start eine neuere Datenbank still mit ihrem eigenen Schema; danach meldete `/readyz` „bereit“,
   obwohl die Datei von der neueren Version stammte. Ab 2.0.0-dev102 verweigert jede Version den Start auf einer neueren
   Datenbank – der Einzelplatz bricht ab, der Server überspringt die Organisation und sperrt sie mit 503, die übrigen
   arbeiten weiter. Bei einem Rollback auf 2.0.0-dev101 oder älter schützt nur diese Reihenfolge.)
4. Dienst starten, `betreiber ueberwachen`, Entwarnung abwarten.

### 5b. Migration zurücknehmen (Daten)

- **Eine Organisation** betroffen: `betreiber zurueckspielen <Satz vor dem Update> <slug> --ziel … --ja`. Der aktuelle Stand
  wird vorher gesichert (`…-vor-wiederherstellung`); spätere Sperren bleiben, festgeschriebene Rechnungen gehen nie verloren
  (GoBD: Ein Satz ohne sie wird abgelehnt – dann erst die Rechnungen klären), wartende Aufträge stehen in Quarantäne.
- **Alle** betroffen oder Server verloren: `betreiber gesamt-wiederherstellen <Satz> --ja` in einen **leeren** Ordner,
  Schlüsselordner daneben legen, Dienst mit `--root` auf den neuen Ordner. Danach `betreiber protokoll-pruefen --anker <Anker
  von vor dem Satz>`: Er muss passen. Ein jüngerer Anker zeigt, welche Protokolleinträge seit der Sicherung fehlen.
- Daten, die zwischen Sicherung und Rollback entstanden sind, fehlen danach. Die Organisationen darüber informieren.

## 6. Einzelplatz und Team-Betrieb

Kein Alarm aus dem Programm. Sicherung und Wiederherstellung unter Einstellungen → Sicherung; vor jedem Update eine Sicherung
anlegen. Rollback = Programmordner der Vorversion und Wiederherstellen der Sicherung von vor dem Update.

## 7. Übungen

| Datum | Umgebung | Fälle | Ergebnis | Protokoll |
|---|---|---|---|---|
| 08.12.2026 | Entwicklungsumgebung, erfundene Installation, Webhook-Empfänger auf 127.0.0.1 (`tools/betrieb_uebung.py`) | A Restore auf leerem System, B Alarmkette, C Rollback nach missglücktem Update | bestanden | [`docs/uebungen/AP15_BETRIEBSUEBUNG.md`](uebungen/AP15_BETRIEBSUEBUNG.md) |
| 15.12.2026 | Entwicklungsumgebung wie oben, dazu der Code der Vorversion aus git (`--vorversion auto`: `git archive` in eigenen Ordner, eigene Prozesse mit `python -I`) | D Release-Rollback auf die Vorversion: Sicherung mit alter Version, Update mit neuer, 5a-Prüfung vor dem Start, 5b mit alter Version, alte Version bereit | bestanden | [`docs/uebungen/AP15_BETRIEBSUEBUNG.md`](uebungen/AP15_BETRIEBSUEBUNG.md) |
| offen | Staging-Server (E6) mit echtem zweiten Ort, echtem Alarmdienst, echten Rollen und Release-Rollback auf die Vorversion | A, B, C, D | – | – |

Die Übung im Repository läuft in jeder Testrunde mit (`tests/test_ap15_betrieb.py`, Fall D in `tests/test_r71_rollback.py`,
sofern die git-Historie eine Vorversion enthält). Sie ersetzt nicht die Übung auf dem Staging-Server mit echtem Speicher,
echtem Alarmdienst, echten Rollen und einem signierten Release-Paket der Vorversion. Diese bleibt offen, bis es den Server gibt
(E6). Danach mindestens einmal im Jahr und nach jeder Änderung an Sicherung oder Alarm wiederholen.
