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
| `deploy/signaldesk-ueberwachung.service` + `.timer` | alle 15 min: Prüfungen von `/readyz` und Protokoll-Anker, Alarm an Webhook und Protokoll (ab dev88, Abschnitt 4a) |
| `deploy/umgebung.beispiel` | Pfade und öffentlicher Hostname (keine Passwörter) |
| `deploy/Caddyfile.beispiel`, `deploy/nginx.beispiel.conf` | TLS-Proxy davor, mit Rate-Limit je Client-IP (ab dev83; Caddy braucht dafür ein Zusatzmodul, Abschnitt 7d) |
| `deploy/egress/egress.nft` + `deploy/signaldesk-egress.service` | Ausgangsregeln (nftables): Default-Deny für den Dienst, keine internen Ziele (ab dev83, Abschnitt 7c) |
| `deploy/docker-compose.staging.yml` + `deploy/egress/Dockerfile` | Staging-Vorlage mit Docker: Egress-Gateway, Dienst ohne eigenes Netz, nginx (Abschnitt 7e) |
| `python -m sales_tool.betreiber` | Verwaltung: Organisationen, Konten, Sicherungen, Protokoll |

## 2. Einrichten (einmalig)

```
sudo useradd --system --home /opt/signaldesk --shell /usr/sbin/nologin signaldesk
sudo mkdir -p /opt/signaldesk /srv/signaldesk /srv/signaldesk.schluessel /var/log/signaldesk /var/backups/signaldesk /etc/signaldesk
# Release vorher prüfen (Abschnitt 2a), dann entpacken nach /opt/signaldesk, dann:
cd /opt/signaldesk && sudo python3 -m venv .venv && sudo .venv/bin/pip install --require-hashes -r requirements-lock-team.txt
sudo cp deploy/umgebung.beispiel /etc/signaldesk/umgebung        # Hostnamen eintragen
sudo install -m 0640 -o root -g signaldesk /dev/null /etc/signaldesk/sicherung.geheim
sudo install -m 0640 -o root -g signaldesk /dev/null /etc/signaldesk/alarm.geheim      # SIGNALDESK_ALARM_WEBHOOK=https://… (Abschnitt 4a)
sudoedit /etc/signaldesk/sicherung.geheim                           # SIGNALDESK_SICHERUNG_PASSWORT=… (mind. 12 Zeichen)
sudo chown -R signaldesk:signaldesk /srv/signaldesk /srv/signaldesk.schluessel /var/log/signaldesk /var/backups/signaldesk
sudo chmod 0700 /srv/signaldesk /srv/signaldesk.schluessel /var/backups/signaldesk
sudo install -m 0644 deploy/egress/egress.nft /etc/signaldesk/egress.nft   # Ausgangsregeln (Abschnitt 7c)
sudo cp deploy/signaldesk-*.service deploy/signaldesk-sicherung.timer deploy/signaldesk-ueberwachung.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now signaldesk-egress signaldesk-mandanten signaldesk-sicherung.timer signaldesk-ueberwachung.timer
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

## 2a. Release-Paket vor dem Entpacken prüfen (ab 2.0.0-dev83)

Zu einem signierten Release gehören `<zip>.sha256` (Prüfsumme) und `<zip>.sig` (Ed25519-Signatur über die ZIP-Bytes, 64 Bytes).
Für die Produktionsprüfung den zuvor unabhängig bestätigten öffentlichen Schlüssel aus `deploy/release-signatur.pub` oder einem bereits geprüften früheren Release verwenden. Solange dieser Schlüssel fehlt, bleibt die Herkunft des Produktionspakets unbestätigt.

```
# mit Python und cryptography (Variante „team“, z. B. das .venv einer bestehenden Installation):
python tools/release_signatur.py pruefen SignalDesk-<v>.zip --oeffentlicher-schluessel deploy/release-signatur.pub
# ganz ohne Python, OpenSSL ≥ 3.0:
python tools/release_signatur.py pem deploy/release-signatur.pub > release.pem      # einmalig, oder PEM aus dem Repository-Stand
sha256sum -c SignalDesk-<v>.zip.sha256
openssl pkeyutl -verify -pubin -inkey release.pem -rawin -in SignalDesk-<v>.zip -sigfile SignalDesk-<v>.zip.sig
```

Erwartung: „Gültig: …“ bzw. „Signature Verified Successfully“. Alles andere heißt: **nicht entpacken**. Ein verändertes Byte,
eine falsche oder fehlende Signatur, ein fremder Schlüssel oder eine falsche Prüfsumme werden abgelehnt
(`tests/test_ap14_lieferkette.py`; in der CI prüft `tools/install_check.py` vor dem Entpacken und zusätzlich, dass eine Kopie
mit einem veränderten Byte abgelehnt wird).

**Verfahren und Begründung:** Ed25519 wie bei den Sicherungssätzen (`sales_tool/schluessel.py`, gleiches Schlüsselformat,
keine neue Abhängigkeit). Gewählt statt einer GitHub-Attestierung (Sigstore), weil die Prüfung offline und ohne GitHub-Konto
geht, auch mit OpenSSL allein, und keine weitere Action mit Schreibrechten nötig ist. Normale CI-Läufe signieren ausschließlich mit einem Einmalschlüssel über `signieren --probe`. Das zugehörige öffentliche Prüfmaterial liegt beim Testpaket. Für die Produktionssignatur verwahrt der Betreiber seinen Schlüssel im eigenen Tresor.

**Freigabe auf zwei Rechnern**

1. Den öffentlichen Ed25519-Schlüssel im SignalDesk-Format über einen getrennten Weg bestätigen und unter `deploy/release-signatur.pub` veröffentlichen. Die vorherige Schlüsselversion für vorhandene Pakete aufbewahren.
2. Commit und SHA-256 der freigegebenen ZIP im Signierprotokoll erfassen. Im Tresor die unveränderten ZIP-Bytes mit Ed25519 signieren. Die rohe Signatur (64 Bytes) neben der ZIP als `<zip>.sig` ablegen. Alternativ kann ein isolierter Signierprozess `python tools/release_signatur.py signieren <zip>` mit dem vom Tresor bereitgestellten Prozesswert `SIGNALDESK_RELEASE_SIGNING_KEY` verwenden. Der Befehl bricht bei fehlendem oder abweichendem Schlüssel ab.
3. Auf dem zweiten Rechner Schlüsselkennung über den vereinbarten unabhängigen Kanal abgleichen. Prüfsumme, Signatur und Neuinstallation mit `python tools/install_check.py <zip> --variant basis --oeffentlicher-schluessel deploy/release-signatur.pub --report installation.json` prüfen. Commit, Hash, Schlüsselkennung, Testsystem und Prüfergebnis festhalten. Schlüsselwechsel und Wiederherstellung mit dem Betreiber absprechen.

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

## 4a. Alarm und Protokoll-Anker (ab 2.0.0-dev88, AP15)

Ablauf bei einem Alarm, Einstufung und Rollback: [INCIDENT_UND_ROLLBACK.md](INCIDENT_UND_ROLLBACK.md).

- **Protokoll-Anker extern:** `betreiber … anker-ablegen --nach /mnt/signaldesk-anker` (Vorgabe `SIGNALDESK_ANKER_ZIEL`)
  prüft die Hash-Kette gegen den letzten Anker dort und legt einen neuen `protokoll-anker-<Zeit>.json` ab; vorhandene Anker
  werden nie überschrieben. Ist das Protokoll seit dem letzten Anker gekürzt oder verändert, legt der Befehl nichts ab und
  endet mit 1. Das Ziel muss außerhalb des Datenordners liegen (eigene Platte, Netzlaufwerk, nur für `signaldesk`
  beschreibbar, nicht löschbar). Die Sicherung legt den Anker unmittelbar vor jedem Satz ab (`ExecStartPre`), so passt er zur
  Wiederherstellung.
- **Überwachung:** `betreiber … ueberwachen --ziel /var/backups/signaldesk --anker-ziel /mnt/signaldesk-anker` prüft alles aus
  `/readyz`, ob die letzte geprüfte Sicherung jünger als 26 Stunden ist und ob der jüngste Anker vorhanden, jünger als 26 Stunden
  und zum Protokoll passend ist. Rückgabewert 1 bei Alarm. Gemeldet wird ein neuer oder veränderter Alarm sofort, ein
  anhaltender alle 24 Stunden, eine Entwarnung einmal; jede Meldung steht in `$SIGNALDESK_ROOT/alarme.jsonl`
  (Format `signaldesk-alarm-1`, ohne Kennungen der Organisationen). Der Timer `signaldesk-ueberwachung.timer` ruft das alle
  15 Minuten auf: `systemctl enable --now signaldesk-ueberwachung.timer`.
- **Webhook:** `/etc/signaldesk/alarm.geheim` mit `SIGNALDESK_ALARM_WEBHOOK=https://…` (0640, root:signaldesk). Nur HTTPS auf
  Port 443 an öffentliche Adressen, HTTP nur an 127.0.0.1; Weiterleitungen werden nicht verfolgt. Wird eine Meldung nicht
  angenommen, wiederholt der nächste Lauf sie. Kein Mailversand.
- **Probe:** `betreiber … alarm-test` schickt eine Probemeldung an den Webhook (Rückgabewert 1, wenn sie nicht ankommt).
- **Übung:** `python tools/betrieb_uebung.py --md protokoll.md` spielt Restore auf leerem System, Alarmkette und Rollback mit
  einer erfundenen Installation durch; Ergebnis im Repository: `docs/uebungen/AP15_BETRIEBSUEBUNG.md`.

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

## 7c. Ausgangsregeln: Egress Default-Deny (ab 2.0.0-dev83, R6.1)

Im Programm prüfen `safe_urls.resolve_public` (Website-Abruf mit IP-Pinning) und `hosting.check_service_host` (Kalender,
Postfach) jede Adresse. `deploy/egress/egress.nft` ist die zweite, davon unabhängige Grenze auf Netzebene: Für den Benutzer
des Dienstes sind nur **neue Verbindungen zu öffentlichen Adressen auf TCP 80, 443 und 993** erlaubt, dazu DNS an **genau einen**
Resolver (`SIGNALDESK_DNS` in `/etc/signaldesk/umgebung`, mit systemd-resolved `127.0.0.53`). Abgewiesen werden alle
internen Bereiche – 10/8, 172.16/12, 192.168/16, 127/8, 169.254/16 (Metadaten), 100.64/10, 0/8, Multicast und reserviert;
IPv6 ::1, fc00::/7, fe80::/10, IPv4-gemappte, NAT64- und 6to4-Adressen – und alles, was nicht ausdrücklich erlaubt ist.
Antworten auf eingehende Verbindungen (Proxy → Dienst) bleiben erlaubt; andere Benutzer des Rechners betrifft die Tabelle nicht.

- `signaldesk-egress.service` lädt die Regeln (`nft -D sd_user=signaldesk -D dns_server=… -f /etc/signaldesk/egress.nft`).
  `signaldesk-mandanten.service` verlangt diese Einheit: ohne Regeln kein Start, Regeln gestoppt → Dienst gestoppt.
- Zusätzlich sperrt `IPAddressDeny=` in `signaldesk-mandanten.service` interne Netze außer Loopback. Läuft der Proxy auf
  einem anderen Rechner im internen Netz oder fragt der Dienst einen Resolver dort direkt, diese Adresse mit
  `IPAddressAllow=` freigeben.
- Prüfen: `sudo nft list table inet signaldesk_egress` (Zähler je Regel). Ein Abruf eines internen Ziels endet im Programm
  sofort mit „No route to host“.
- Folgen: Eine lokale KI (Ollama auf 127.0.0.1) ist für den Dienst nicht erreichbar; im Server für mehrere Organisationen ist
  das Sprachmodell ohnehin aus. DNS über den erlaubten Resolver bleibt ein schmaler Kanal nach außen (Namensauflösung).
- **Fetch-Gateway:** Einen eigenen Abrufprozess gibt es nicht. Der kontrollierte Abruf (IP-Pinning, robots.txt, Grenzen) läuft
  im Dienst; die Netzregeln gelten für den ganzen Dienst. Eine Trennung des Abrufs in einen eigenen Prozess mit eigenem
  Benutzer ist offen (Entscheidung Betrieb/Engineering).

**Containertest** (`python tools/egress_container_test.py [--out DATEI]`, CI-Job „egress“): Gateway aus `deploy/egress/Dockerfile`,
erfundene Ziele in eigenen Docker-Netzen, Prüfprozess als Benutzer 10001 mit rohen TCP-Verbindungen (ohne die Prüfungen im
Programm). Ohne Regeln sind die Ziele erreichbar (Gegenprobe), mit Regeln wird jedes interne Ziel und jeder Sonderport auf
Netzebene abgewiesen, 203.0.113.10:443 (Stellvertreter für „öffentlich“) und DNS gehen. Lauf vom 06.12.2026 in der
Entwicklungsumgebung (Docker 29.9.2): bestanden, `docs/bench/ap14-egress-container.json` (dort ohne IPv6). Lauf im CI-Job
„egress“ auf einem GitHub-Runner mit IPv6: bestanden, `docs/bench/ap14-egress-container-ci.json` – fc00::/7 und ::1 werden
abgewiesen; Linux meldet die IPv6-Abweisung als EACCES (IPv4: EHOSTUNREACH). Ein Test auf dem echten Staging-Server steht
aus (E6).

## 7d. Rate-Limit je Client am Proxy und Lastprobe (ab 2.0.0-dev83, R6.4)

`deploy/nginx.beispiel.conf` begrenzt je Client-IP auf 20 Anfragen/s mit Puffer 60 (eine Seite lädt rund 30 Dateien auf einmal),
Anmeldung, Code und Registrierung auf 1/s mit Puffer 5 und 30 gleichzeitige Verbindungen; darüber HTTP 429. Das kommt zu den
Grenzen im Dienst hinzu (Fehlversuche je IP, Kontingente je Organisation). `deploy/Caddyfile.beispiel` enthält dieselben
Werte, braucht aber ein Caddy mit dem Zusatzmodul `github.com/mholt/caddy-ratelimit` (Bau mit xcaddy, Version und Lizenz prüft
der Betrieb vor dem Bau). Ohne das Modul startet Caddy mit dieser Datei absichtlich nicht.

**Lastprobe gegen den eigenen Staging-Server** (nur lesend, ohne Anmeldung):

```
python tools/load_test.py --ziel https://staging.example.org --nur-eigener-server [--ca staging-ca.pem] --clients 8 --sekunden 15 --out probe.json
```

Ohne `--nur-eigener-server` nimmt das Werkzeug nur 127.0.0.1/localhost an. Die TLS-Prüfung bleibt immer an. Für „je Client“
die Probe gleichzeitig von zwei Rechnern starten: Jede IP muss ihr eigenes Budget bekommen. Lokale Probe der Vorlage vom
06.12.2026 (Abschnitt 7e, alles auf einem Rechner, selbst signiertes Zertifikat): zwei Clients mit verschiedenen IPs bekamen
gleichzeitig je genau 360 Anfragen in 15 s durch (Puffer 60 + 20/s), alles darüber 429, keine Verbindungsfehler –
`docs/bench/ap14-proxy-lastprobe.json`. **Das ist kein Staging-Nachweis:** Die Messung auf dem echten Staging-Server mit echtem
Zertifikat und echter Netzstrecke bleibt beim Betrieb (E6); danach Rate und Puffer festlegen.

## 7e. Staging mit Docker (Vorlage, ab 2.0.0-dev83)

`deploy/docker-compose.staging.yml` setzt die Bausteine zusammen: `egress` (einziger Container mit `NET_ADMIN`, lädt
`egress.nft` und wartet; fällt es aus, haben Dienst und Proxy kein Netz), `signaldesk` (Benutzer 10001, nur lesbares
Dateisystem, keine Capabilities, Netz von `egress`) und `proxy` (nginx mit `nginx.beispiel.conf`, spricht den Dienst über
127.0.0.1 an). Abbilder per Digest gepinnt; das Gateway installiert `nftables` in fester Version aus dem signierten
Ubuntu-Archiv. Vorbereitung und Aufruf stehen am Kopf der Datei. Der Dienst läuft dort in der Variante „basis“ (Sicherungssätze
unsigniert); ein Abbild mit der Variante „team“ gibt es noch nicht. Verwaltung: `docker compose … exec signaldesk python -m
sales_tool.betreiber --root /srv/signaldesk …`.

Fremde Bestandteile der Vorlage (nicht im Programm, nicht in der SBOM; Rückbau: Compose-Datei und `deploy/egress/` nicht
verwenden, der Dienst läuft dann wie in Abschnitt 2 unter systemd):

| Bestandteil | Stand | Herkunft | Lizenz |
|---|---|---|---|
| `ubuntu:24.04` (Basis des Gateways) | Digest `sha256:168a88cc…`, 23.11.2026 | Docker Hub, offizielles Abbild | Pakete unter freien Lizenzen (Ubuntu) |
| `nftables` | 1.0.9-1ubuntu0.2 | Ubuntu-Archiv (signiert) | GPL-2.0 |
| `python:3.12-slim` (Dienst, Containertest) | Digest `sha256:5b5fe805…`, Python 3.12.16 | Docker Hub, offizielles Abbild | PSF-2.0 (Python), Debian-Pakete |
| `nginx:1.28-alpine` (Proxy) | Digest `sha256:a8b39bd9…`, nginx 1.28.3 | Docker Hub, offizielles Abbild | BSD-2-Clause (nginx) |

Digests anheben nur bewusst (Skill `dependency-security`): neues Abbild ziehen, Digest in Compose-Datei, Dockerfile und
`tools/egress_container_test.py` eintragen, Containertest laufen lassen.

## 8. Was noch fehlt

- Kein Betrieb mit echten Organisationen, keine externe Sicherheitsprüfung. Lasttest und Proxy-Probe (`tools/load_test.py`)
  liefen nur lokal; die Messung auf einem echten Staging-Server mit TLS-Proxy und der Egress-Test dort fehlen (E6).
- Release-Signatur: Solange der Eigentümer keinen Schlüssel eingerichtet hat (Abschnitt 2a), signiert die CI nur zur Probe.
- Der zweite Ort und der Ablageort der Protokoll-Anker sind Ordner; Hochladen zu einem Speicheranbieter und Zeitplan für das
  Kopieren richtet der Betreiber ein. Wiederherstellung auf leerem System, Alarmkette und Rollback sind als Übung mit
  erfundenen Daten im Repository protokolliert (`docs/uebungen/AP15_BETRIEBSUEBUNG.md`), aber noch nicht auf einem echten
  Server mit echtem Alarmdienst geübt (E6).
- Kein WebAuthn/Passkey, kein OIDC/Single Sign-on (das Geheimnis des zweiten Faktors liegt seit 2.0.0-dev68 verschlüsselt mit
  `mfa.key` im Verzeichnis).
- Kein E-Mail-Versand (nur Postausgang als Datei), kein Zahlungsanbieter, keine festgelegten Preise.
- Kein eigenes Container-Abbild des Dienstes (die Staging-Vorlage nutzt das Python-Abbild mit dem entpackten Release) und keine Metriken im Prometheus-Format; Überwachung über `/healthz`, `/readyz` und die Protokolle.
- Für Datenschutz und Vertrag (Auftragsverarbeitung, TOMs, Verzeichnis der Verarbeitungstätigkeiten, Aufbewahrungsfristen
  für Protokolle) gibt es Bausteine, aber keine geprüften Unterlagen.
