# Betriebshandbuch: SignalDesk als Server für mehrere Organisationen (ab 2.0.0-dev63, Registrierung ab dev64)

Dieses Handbuch beschreibt den Betrieb auf einem eigenen Linux-Server: ein Dienst, eine Datenbank je Organisation, zentrale
Anmeldung mit zweitem Faktor, tägliche geprüfte Sicherung. Für den Einzelplatz und das kleine Team auf einem Rechner gilt
weiterhin [BETRIEB_UND_TEAM.md](BETRIEB_UND_TEAM.md).

**Stand:** Alles hier ist umgesetzt und automatisch getestet (`tests/test_sdq017_operations.py`,
`tests/test_sdq021_security.py`, `tests/test_sdq020_deploy.py`, `tests/test_sdq027_signup.py`). Es ist **nicht** auf einem echten Server mit echten
Organisationen erprobt und nicht extern sicherheitsgeprüft. Vor dem ersten Kunden: Probebetrieb, Wiederherstellung einmal
von Hand durchspielen, externe Prüfung.

## 1. Bausteine

| Datei | Zweck |
|---|---|
| `deploy/signaldesk-mandanten.service` | Dienst (systemd), gehärtet, nur Datenordner und Protokollordner beschreibbar |
| `deploy/signaldesk-sicherung.service` + `.timer` | täglich 02:15 Uhr: verschlüsselter Sicherungssatz und Wiederherstellungstest |
| `deploy/umgebung.beispiel` | Pfade und öffentlicher Hostname (keine Passwörter) |
| `deploy/Caddyfile.beispiel`, `deploy/nginx.beispiel.conf` | TLS-Proxy davor |
| `python -m sales_tool.betreiber` | Verwaltung: Organisationen, Konten, Sicherungen, Protokoll |

## 2. Einrichten (einmalig)

```
sudo useradd --system --home /opt/signaldesk --shell /usr/sbin/nologin signaldesk
sudo mkdir -p /opt/signaldesk /srv/signaldesk /srv/signaldesk.schluessel /var/log/signaldesk /var/backups/signaldesk /etc/signaldesk
# Release entpacken nach /opt/signaldesk, dann:
cd /opt/signaldesk && sudo python3 -m venv .venv && sudo .venv/bin/pip install --require-hashes -r requirements-lock-team.txt
sudo cp deploy/umgebung.beispiel /etc/signaldesk/umgebung        # Hostnamen eintragen
sudo install -m 0640 -o root -g signaldesk /dev/null /etc/signaldesk/sicherung.geheim
sudoedit /etc/signaldesk/sicherung.geheim                           # SIGNALDESK_SICHERUNG_PASSWORT=… (mind. 12 Zeichen)
sudo chown -R signaldesk:signaldesk /srv/signaldesk /srv/signaldesk.schluessel /var/log/signaldesk /var/backups/signaldesk
sudo chmod 0700 /srv/signaldesk /srv/signaldesk.schluessel /var/backups/signaldesk
sudo cp deploy/signaldesk-*.service deploy/signaldesk-sicherung.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now signaldesk-mandanten signaldesk-sicherung.timer
```

Das Passwort der Sicherung **zusätzlich getrennt vom Server aufbewahren** (Passwort-Manager, Tresor). Ohne es ist keine
Sicherung wiederherstellbar.

**Schlüsselordner (ab dev68):** `/srv/signaldesk.schluessel` liegt neben dem Datenordner, nie darin (anderer Ort:
`SIGNALDESK_SCHLUESSEL_ORDNER`). Darin legt SignalDesk beim ersten Bedarf an:

- `mfa.key` – Server-Schlüssel der TOTP-Geheimnisse. Die Geheimnisse stehen nur verschlüsselt im Verzeichnis; eine Kopie der
  Datenbank oder eines Sicherungssatzes reicht nicht, um Codes zu erzeugen. Ältere Klartext-Einträge werden beim ersten Start
  verschlüsselt.
- `sicherung-ed25519.key` / `.pub` – Signaturschlüssel der Sicherungssätze (Paket `cryptography`, Variante „team“).

`betreiber … schluessel` zeigt Ordner und Kennungen. Den Ordner **getrennt vom Server verwahren** (wie das Passwort der
Sicherung) und den öffentlichen Schlüssel zusätzlich beim Protokoll-Anker ablegen. Ohne `mfa.key` müssen alle Konten den
zweiten Faktor neu einrichten (`zwei-faktor-zuruecksetzen`); der Dienst startet dann nicht und nennt den fehlenden Schlüssel.
SignalDesk legt einen fehlenden Schlüssel nie still neu an, solange verschlüsselte Geheimnisse da sind.

Proxy: `deploy/Caddyfile.beispiel` nach `/etc/caddy/Caddyfile` (oder die nginx-Datei) und Hostnamen anpassen. Der Proxy
muss den Host-Header unverändert weiterreichen und `X-Forwarded-Proto: https` setzen; Caddy macht beides von selbst.

Bricht der Dienst mit `MemoryDenyWriteExecute` ab (nur bei zusätzlich installierten Paketen mit JIT denkbar), diese eine Zeile
entfernen.

## 3. Erste Organisation und erstes Konto

Alle Befehle als Benutzer `signaldesk`, `R=/srv/signaldesk`:

```
sudo -u signaldesk .venv/bin/python -m sales_tool.betreiber --root $R anlegen studio-nord "Studio Nord"
sudo -u signaldesk .venv/bin/python -m sales_tool.betreiber --root $R konto-anlegen erika "Erika Beispiel"   # fragt Passwort ab
sudo -u signaldesk .venv/bin/python -m sales_tool.betreiber --root $R mitglied erika studio-nord admin
sudo -u signaldesk .venv/bin/python -m sales_tool.betreiber --root $R zwei-faktor-pflicht an
sudo systemctl restart signaldesk-mandanten   # neue Organisation laden (Migration, Planer)
```

Mit eingeschalteter Pflicht richtet jede Person bei der ersten Anmeldung den zweiten Faktor ein (Authenticator-App,
Schlüssel abtippen) und bekommt zehn Wiederherstellungscodes. Ohne Pflicht kann jede Person ihn unter „Zwei-Faktor-Anmeldung“
selbst einschalten.

**Verwaltungskonten** (Rolle `admin` in einer aktiven Organisation) brauchen den zweiten Faktor immer, auch ohne Pflicht für
alle (ab 2.0.0-dev80). Übergangsfrist: 14 Tage ab dem ersten Start mit dev80 bzw. ab der Ernennung zur Verwaltung, einstellbar
mit `betreiber … einstellung mfa_frist_tage N` (0–90; 0 = sofort). Während der Frist zeigt die Anmeldung einen Hinweis mit
Datum. Danach führt die Anmeldung nur noch zur Einrichtung des zweiten Faktors; bis dahin ist keine Organisation erreichbar,
auch nicht über eine bestehende Sitzung. Abschalten kann die Verwaltung den zweiten Faktor nicht; nach
`zwei-faktor-zuruecksetzen` muss sie ihn bei der nächsten Anmeldung sofort neu einrichten.

### Registrierung, Einladungen und Tarif (ab 2.0.0-dev64)

SignalDesk **verschickt keine E-Mails**. Bestätigungs- und Einladungslinks landen als `.eml`-Datei im Postausgang
`/srv/signaldesk/postausgang/` (nur für den Dienstbenutzer lesbar) und in der Liste `betreiber … postausgang`. Der Betreiber
gibt den Link von Hand weiter, bis ein echter Versand freigegeben und eingerichtet ist.

```
sudo -u signaldesk … betreiber --root $R einstellung public_url https://app.example.org   # Adresse in den Links
sudo -u signaldesk … betreiber --root $R einstellung registrierung offen                  # Standard: aus
sudo -u signaldesk … betreiber --root $R einstellung testphase_tage 30
sudo -u signaldesk … betreiber --root $R einstellung leerlauf_minuten 60                  # Abmelden nach Leerlauf (0 = aus)
sudo -u signaldesk … betreiber --root $R konto-email erika erika@studio-nord.example
sudo -u signaldesk … betreiber --root $R anlegen studio-sued "Studio Süd" --admin erika
sudo -u signaldesk … betreiber --root $R postausgang --anzahl 20
sudo -u signaldesk … betreiber --root $R tarif studio-nord                                 # Stand ansehen
sudo -u signaldesk … betreiber --root $R tarif studio-nord --plan team --status aktiv --bis 2027-11-30
```

- **Registrierung:** Konto und Organisation entstehen erst mit dem Link (24 Stunden gültig, einmalig). Die Antwort verrät
  nicht, ob es eine Adresse schon gibt. Höchstens 5 Anfragen je IP und Stunde, 3 je Adresse und Tag.
- **Einladungen:** Verwaltung einer Organisation lädt unter `/anmelden` → „Mitglieder und Einladungen“ ein (7 Tage, einmalig,
  zurückziehbar, höchstens 50 je Tag). Die letzte Verwaltung kann nicht entfernt werden.
- **Tarif:** Selbst registrierte Organisationen beginnen mit einer Testphase. Danach (oder nach Ablauf von `--bis`) sind sie
  **nur lesbar**: Ansehen und Export gehen, Ändern liefert HTTP 402. Es wird nichts gelöscht. Vom Betreiber angelegte
  Organisationen haben keinen Tarif und keine Grenze. Zahlungen laufen nicht über SignalDesk (Anbieter „manuell“); die Tarife
  `test`, `solo`, `team` und ihre Mitgliedergrenzen sind Platzhalter ohne Preise. Solange eine Organisation nur lesbar
  ist, ruhen auch ihre wiederkehrenden Aufträge (ab dev65); sie laufen weiter, sobald der Tarif wieder gilt.
- **Leerlauf (ab dev65):** Eine Sitzung, die `leerlauf_minuten` lang (Standard 60, erlaubt 5 bis 720, 0 = aus) keine
  Anfrage hatte, wird gelöscht; danach ist eine neue Anmeldung nötig. Arbeit in einer Organisation hält die zentrale
  Sitzung (Wechsel der Organisation) mit am Leben. Unabhängig davon enden Sitzungen spätestens nach 12 Stunden.
  Der Einzelplatz- und Team-Betrieb ohne Verzeichnis ist davon nicht betroffen.

## 4. Überwachen

| Prüfung | Aufruf | Erwartung |
|---|---|---|
| Prozess lebt | `curl -fsS http://127.0.0.1:8765/healthz` | `{"status": "ok", …}` |
| Bereit | `curl -sS http://127.0.0.1:8765/readyz` | HTTP 200, `bereit`; 503 bei Fehler (Verzeichnis nicht beschreibbar, Organisation nicht lesbar oder falsches Schema, < 512 MB frei) |
| Sicherung | `/readyz` → `sicherung` | Warnung, wenn die letzte **geprüfte** Sicherung älter als 26 Stunden ist |
| Sicherungslauf | `systemctl status signaldesk-sicherung` | `status=0/SUCCESS`; 1 heißt: Wiederherstellungstest fehlgeschlagen |
| Gesamt | `sudo -u signaldesk … betreiber --root $R zustand --ziel /var/backups/signaldesk` | Rückgabewert 0 |

Von außen (über den Proxy) liefert `/readyz` nur das Ergebnis, keine Einzelheiten. Ein externer Überwachungsdienst kann
`https://app.example.org/healthz` und `/readyz` abfragen.

## 5. Protokolle

- **Betriebsprotokoll** `/var/log/signaldesk/betrieb.jsonl`: eine JSON-Zeile je Anfrage (`ts`, `rid`, `method`, `route`,
  `status`, `ms`, `org`) sowie `start`, `stopp`, `beendet` und `serverfehler`. Zahlen und lange Kennungen im Pfad sind durch
  `:id` ersetzt; Abfrageparameter, Cookies, IP-Adressen und Inhalte stehen nicht darin. Rotation: 10 Dateien × 10 MB.
  Jede Antwort trägt die Anfrage-Nummer im Kopf `X-Request-ID`. Bei einer Fehlermeldung „Interner Serverfehler“ steht sie
  auch in der Antwort, damit ein Fall im Protokoll gefunden wird.
- **Verwaltungs- und Anmeldeprotokoll** (im Verzeichnis, Tabelle `audit_events`): wer wann Konten, Mitgliedschaften,
  Organisationen, Sicherungen, Exporte und den zweiten Faktor geändert hat, dazu Anmeldungen und Fehlversuche (mit IP).
  Ansehen: `betreiber … protokoll --anzahl 50 [--konto erika]`. Hash-Kette nachrechnen: `betreiber … protokoll-pruefen`
  (Rückgabewert 1, wenn ein Eintrag verändert oder entfernt wurde). Die Kette erkennt Änderungen an einzelnen Einträgen,
  nicht das Austauschen der ganzen Datei – dagegen helfen die Sicherungssätze an einem getrennten Ort.

## 6. Sicherung und Wiederherstellung

Ein **Sicherungssatz** ist ein Ordner `JJJJMMTT-HHMMSS` mit dem Verzeichnis (`organisationen.sqlite3`), jeder Organisation
(auch archivierte) unter `orgs/` und `manifest.json` (Prüfsumme und Zeilenzahl jeder Tabelle). Mit `--verschluesselt` ist
jede Datei mit AES-256-GCM verschlüsselt (`.sdenc`).

Der **Wiederherstellungstest** (`--pruefen` bzw. `sicherung-pruefen NAME`) entschlüsselt jede Datei in einen
temporären Ordner, prüft Prüfsumme, `integrity_check` und alle Zeilenzahlen gegen das Manifest und migriert eine Kopie
auf das aktuelle Schema. Das Ergebnis steht in `pruefung.json` und im Protokoll.

**Signatur (ab dev68):** Jeder Satz bekommt `manifest.sig`, eine Ed25519-Signatur über `manifest.json` (das die Prüfsummen
aller Dateien enthält). Prüfen, Zurückspielen und `gesamt-wiederherstellen` verlangen eine gültige Signatur des eigenen
Schlüssels. Eine falsche Signatur wird nie angenommen. Ein Satz ohne Signatur (vor dev68 angelegt) nur mit
`--unsigniert-zulassen`; das steht im Protokoll. Ein anderer vertrauenswürdiger Schlüssel: `--oeffentlicher-schluessel DATEI`.
Ohne `cryptography` (Variante „basis“) entstehen unsignierte Sätze; solange die Installation keinen Schlüssel hat, gelten sie
wie bisher.

Eine Organisation zurückspielen (die anderen bleiben unberührt):

```
sudo -u signaldesk … betreiber --root $R sicherungen --ziel /var/backups/signaldesk
sudo -u signaldesk … betreiber --root $R zurueckspielen 20261124-021500 studio-nord --ziel /var/backups/signaldesk --ja
```

Dabei gelten die Regeln der lokalen Wiederherstellung: Der aktuelle Stand wird vorher gesichert
(`…-vor-wiederherstellung`), und eine Sicherung ohne inzwischen festgeschriebene Rechnungen wird abgelehnt (GoBD).
Nach jeder Wiederherstellung sind alle Anmeldungen der Organisation beendet. Wartende Recherche-Aufträge und
Sammelprüfungen aus der Sicherung stehen in **Quarantäne**, bis die Verwaltung sie unter Einstellungen → Sicherung freigibt
(jede Firma wird dabei erneut gegen die Sperren geprüft) oder verwirft. Ein Manifest mit falschem Format, falscher Version,
fremdem Dateinamen, unpassender Schema-Version oder der Datenbank einer anderen Organisation wird abgelehnt.

**Ganze Installation** (Server verloren, ab dev65): Release und Umgebung wie in Abschnitt 2 einrichten, den Satz vom
zweiten Ort holen und in einen **leeren** Ordner wiederherstellen:

```
SIGNALDESK_SICHERUNG_PASSWORT=… sudo -E -u signaldesk … betreiber --root /srv/signaldesk-neu \
    gesamt-wiederherstellen /mnt/zweiter-ort/20261124-021500 --ja
```

Vorher die verwahrte Kopie des Schlüsselordners als `/srv/signaldesk-neu.schluessel` zurücklegen (öffentlicher Schlüssel für
die Signatur, `mfa.key` für die Zwei-Faktor-Anmeldung) – oder nur den öffentlichen Schlüssel mit
`--oeffentlicher-schluessel DATEI` angeben.

`gesamt-wiederherstellen` prüft zuerst alle Prüfsummen, legt Verzeichnis und Organisationen (auch archivierte) an ihren
Platz, prüft `integrity_check` und Zeilenzahlen gegen das Manifest und migriert jede Organisation. Ein nicht leerer Ordner
wird nie überschrieben; das Passwort wird nur bei verschlüsselten Sätzen abgefragt. Danach den Dienst mit `--root` auf den
neuen Ordner starten und `/readyz` prüfen. Den Ablauf vor dem ersten Kunden einmal üben (in einen Probeordner).

**Aufbewahrung:** Sätze werden nicht automatisch gelöscht. `betreiber … sicherungen-aufraeumen --behalten 30` entfernt
ältere Sätze nur auf ausdrücklichen Aufruf; der neueste geprüfte Satz bleibt immer.

**Zweiter Ort (ab dev65):** `betreiber … sicherung-kopieren 20261124-021500 --nach /mnt/zweiter-ort [--ziel …]` kopiert einen
Satz in einen anderen Ordner (eingehängter Datenträger, Netzlaufwerk), rechnet dort alle Prüfsummen nach und benennt erst
dann um. Ein vorhandener Satz gleichen Namens wird nicht überschrieben. Hochladen zu einem Anbieter übernimmt SignalDesk
nicht; der Ordner kann aber z. B. per rclone oder restic weitergegeben werden. Beispiel für die nächtliche Sicherung:

```
sudo -u signaldesk … betreiber --root $R sichern --verschluesselt --pruefen --ziel /var/backups/signaldesk
sudo -u signaldesk … betreiber --root $R sicherung-kopieren "$(ls /var/backups/signaldesk | grep -v unfertig | tail -1)" \
    --ziel /var/backups/signaldesk --nach /mnt/zweiter-ort
```

## 7. Häufige Fälle

| Fall | Vorgehen |
|---|---|
| Passwort vergessen | `betreiber … passwort-setzen erika` (beendet alle Sitzungen des Kontos) |
| Telefon verloren, keine Codes | Person zweifelsfrei erkennen, dann `betreiber … zwei-faktor-zuruecksetzen erika`; bei Pflicht richtet sie ihn bei der nächsten Anmeldung neu ein |
| Person verlässt eine Organisation | `betreiber … entziehen erika studio-nord` (wirkt sofort) |
| Verdacht auf fremden Zugriff | `betreiber … konto-sperren erika`, dann `protokoll --konto erika` ansehen |
| Organisation kündigt | `betreiber … export studio-nord --out studio-nord.zip.sdenc --verschluesselt`, Passwort getrennt übergeben, danach `archivieren` |
| Update | Dienst stoppen, Sicherung mit Prüfung von Hand (`sichern --verschluesselt --pruefen`), Release ersetzen, Dienst starten (migriert alle Organisationen), `/readyz` prüfen |

## 7a. Grenzen im Server für mehrere Organisationen (ab dev65, Sicherheitsprüfung vom 24.11.2026)

- **Proxy:** Der Dienst glaubt `X-Forwarded-For` nur von `--vertrauter-proxy` (Vorlage: `127.0.0.1`). Der Proxy setzt den
  Header auf die echte Client-IP (nginx: `$remote_addr`). Ohne den Schalter zählt die direkte Verbindung – hinter einem Proxy
  teilen sich dann alle Nutzer ein IP-Budget für Fehlversuche.
- **Gesperrt** (serverseitig, auch über die API): älterer Website-Abruf ohne IP-Pinning, Browser für Recherche und
  Website-Bewertung, Kalender- und Postfachserver auf lokalen oder privaten Adressen und außerhalb von 443/993,
  Wiederherstellen einer Datei über die Weboberfläche (nur `betreiber … zurueckspielen`).
- **Zusätzlich auf dem Server:** Ausgangsregeln der Firewall (keine Verbindungen in interne Netze und zu Metadaten-Adressen),
  weil Kalender und Postfach den Namen beim Verbinden erneut auflösen.
- **Sitzungen:** Passwortwechsel, Zurücksetzen, Sperre und Änderungen am zweiten Faktor beenden alle Sitzungen des Kontos in
  allen Organisationen. Die Zwei-Faktor-Pflicht wirkt sofort.
- **Protokoll-Anker:** `betreiber … protokoll-anker > anker-$(date +%F).json` regelmäßig außerhalb des Servers ablegen;
  `protokoll-pruefen --anker DATEI` zeigt, ob das Protokoll seitdem gekürzt wurde.
- `/readyz` von außen wird höchstens alle 30 Sekunden neu berechnet; vom Server selbst (Überwachung) immer frisch.

## 7b. Kontingente je Organisation (ab 2.0.0-dev82)

Eine Organisation darf die anderen nicht ausbremsen. Drei Grenzen gelten für jede Organisation einzeln; eingestellt werden sie
für die ganze Installation (wie `mfa_frist_tage`), `0` heißt keine Grenze:

| Einstellung | Vorgabe | Bereich | Was zählt | Bei Überschreitung |
|---|---|---|---|---|
| `kontingent_speicher_mb` | 5120 | 50–1 000 000 | Datenbank mit WAL, Bildschirmfotos, Firmenkatalog, hochgeladene Dateien (ohne Sicherungssätze) | HTTP 507 für jede schreibende Anfrage; lesen, exportieren und löschen (`DELETE`) geht weiter. Ein Upload, der die Grenze überschreiten würde, wird vorher abgewiesen. |
| `kontingent_import_mb` | 2048 | 1–100 000 | alle Anfragekörper der Organisation je Kalendertag (Uploads, Importe, Formulare) | HTTP 429 bis zum nächsten Tag |
| `kontingent_auftraege` | 5000 | 10–1 000 000 | offene Arbeitsschritte der Recherche-Aufträge (wartend, laufend, pausiert, in Quarantäne) | HTTP 429; der neue Auftrag wird nicht angelegt – egal ob aus der Oberfläche, dem Planer oder beim Öffnen einer Firmenakte |

```bash
sudo -u signaldesk ./.venv/bin/python -m sales_tool.betreiber --root /var/lib/signaldesk einstellung kontingent_import_mb 500
sudo -u signaldesk ./.venv/bin/python -m sales_tool.betreiber --root /var/lib/signaldesk kontingent studio-nord   # Grenze, belegt, Rest
```

Die Meldung an die Nutzer ist deutsch und nennt Verbrauch und Grenze (Feld `error`, dazu `kontingent`: `speicher`, `import`
oder `auftraege`). Angemeldete Nutzer sehen ihren Stand unter `GET /api/kontingent`. Der Speicherstand wird höchstens alle
30 Sekunden neu gezählt; angenommene Uploads zählen sofort mit. Der Import-Zähler steht in der Datenbank der Organisation und
übersteht einen Neustart (eine Wiederherstellung setzt ihn auf den Stand der Sicherung). Einzelplatz und Team-Betrieb haben
keine Kontingente.

### Lastprofil

`python tools/load_test.py [--orgs 3] [--clients 4] [--sekunden 20] [--ohne-laut] [--out DATEI]` startet in einem
temporären Ordner einen eigenen Server (nur 127.0.0.1, ohne Planer, alle Organisationen im Offline-Modus, erfundene Firmen)
und lässt je Organisation mehrere Nutzer gleichzeitig arbeiten: 60 % Firmenliste lesen, 15 % Firma anlegen, 15 % Kennzahlen,
10 % Upload 256 KB. Eine „laute“ Organisation lädt stattdessen ständig 1 MB hoch und legt Berichtsaufträge an, bis ihre
Kontingente (im Test: Import 20 MB, Aufträge 50) greifen. Ausgabe je Organisation: Anfragen, Status, Median, 95. Perzentil,
Maximum. Der Rückgabewert ist 1, sobald ein Serverfehler (5xx außer 507) auftritt.

Messung 2.0.0-dev82 (3 Organisationen × 4 Nutzer, 20 s; Linux-VM mit 4 Kernen, Python 3.13, Server und Last auf demselben
Rechner, ohne TLS-Proxy; `docs/bench/ap13-lastprofil.json`, `docs/bench/ap13-lastprofil-ohne-laut.json`):

| Lauf | Organisation | Anfragen | Status | Median | 95 % | Maximum |
|---|---|---|---|---|---|---|
| mit lauter Organisation | org0 (laut) | 126 | 77 × 202, 49 × 429 | 619 ms | 979 ms | 1104 ms |
| | org1 | 88 | 63 × 200, 18 × 201, 7 × 202 | 783 ms | 1679 ms | 1727 ms |
| | org2 | 90 | 68 × 200, 14 × 201, 8 × 202 | 801 ms | 1688 ms | 1799 ms |
| ohne laute Organisation | org0–org2 | je 62–63 | nur 2xx | 1284–1323 ms | 2101–2107 ms | 2180–2291 ms |

Ergebnis: Die Kontingente greifen (429 für die laute Organisation), die anderen bekommen keine Fehler, und kein Lauf hatte
einen Serverfehler. Die laute Organisation macht die anderen nicht langsamer – sie sind im Gegenteil schneller als im Lauf
ohne sie, weil abgewiesene Anfragen kurz sind und es dann insgesamt weniger gleichzeitige teure Anfragen gibt.
**Offener Befund:** Eine einzelne Anfrage braucht 10–17 ms, bei 12 gleichzeitigen Nutzern liegt der Median um 1 s. In dieser
Umgebung bremsen sich gleichzeitige Threads eines Python-Prozesses stark gegenseitig aus (schon vor dev82 so). Ob das auf dem
Zielserver auch so ist, zeigt erst eine Messung im Staging; mögliche Abhilfen (Zahl gleichzeitiger Anfragen begrenzen, mehrere
Prozesse) sind eine Entscheidung für den Betrieb.

## 8. Was noch fehlt

- Kein Betrieb mit echten Organisationen, keine externe Sicherheitsprüfung. Der Lasttest (`tools/load_test.py`) läuft nur
  lokal; eine Messung auf einem Staging-Server mit TLS-Proxy fehlt.
- Der zweite Ort ist ein Ordner; Hochladen zu einem Speicheranbieter und Zeitplan (cron/systemd-Timer) richtet der
  Betreiber ein. Die Wiederherstellung der ganzen Installation ist getestet, aber noch nicht auf einem echten Server geübt.
- Kein WebAuthn/Passkey, kein OIDC/Single Sign-on (das Geheimnis des zweiten Faktors liegt seit 2.0.0-dev68 verschlüsselt mit
  `mfa.key` im Verzeichnis).
- Kein E-Mail-Versand (nur Postausgang als Datei), kein Zahlungsanbieter, keine festgelegten Preise.
- Kein Container-Abbild und keine Metriken im Prometheus-Format; Überwachung über `/healthz`, `/readyz` und die Protokolle.
- Für Datenschutz und Vertrag (Auftragsverarbeitung, TOMs, Verzeichnis der Verarbeitungstätigkeiten, Aufbewahrungsfristen
  für Protokolle) gibt es Bausteine, aber keine geprüften Unterlagen.
