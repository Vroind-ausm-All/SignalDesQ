# Release-Schlüssel anlegen und prüfen (R6.3)

Stand 2.0.0-dev103 · Anleitung für den Eigentümer (Entscheidung im Abschluss-Sheet vom 17.12.2026: „Schritt-für-Schritt-Anleitung“).

Ziel: Jede ausgelieferte ZIP-Datei trägt eine Ed25519-Signatur aus **deinem** Schlüssel. Der private Schlüssel liegt nur in deinem
Tresor, nie im Repository, nie im Chat und nie in einem Ticket. Im Repository liegt nur der öffentliche Schlüssel
`deploy/release-signatur.pub`; ihn darf jeder sehen.

Das Werkzeug ist `tools/release_signatur.py` (braucht das Paket `cryptography` aus `requirements-lock-team.txt`). Ohne Python
geht die Prüfung auch mit OpenSSL ≥ 3.0 (Schritt 6).

## Was du brauchst

- Rechner A: dein Arbeitsrechner mit SignalDesk-Quellstand und Python 3.11 oder neuer.
- Einen Passwort-Tresor (z. B. KeePassXC oder den Tresor deines Betriebs) für den privaten Schlüssel.
- Rechner B: ein **zweiter** Rechner (oder ein Kollege an seinem Rechner) für die unabhängige Kontrolle des Fingerabdrucks.
- Etwa 30 Minuten.

## 1. Schlüssel offline erzeugen (Rechner A)

1. Netzwerk am Rechner A trennen (WLAN aus, Kabel ab). Das ist kein Muss, verhindert aber, dass der Schlüssel während der Erzeugung
   irgendwohin gelangt.
2. Einen leeren Ordner **außerhalb** des Repositorys anlegen, z. B. `~/SignalDesk-Schluessel`. Das Werkzeug bricht ab, wenn der
   Ordner im Repository liegt.
3. Im Quellordner von SignalDesk:

   ```bash
   python tools/release_signatur.py schluessel-erzeugen --ordner ~/SignalDesk-Schluessel
   ```

   Es entstehen `release-ed25519.key` (geheim, nur für dich lesbar) und `release-ed25519.pub` (öffentlich).

## 2. Privaten Schlüssel in den Tresor

1. Den Inhalt von `release-ed25519.key` als neuen Eintrag „SignalDesk Release-Signatur“ in den Tresor kopieren (eine Zeile,
   beginnt mit `sdq-ed25519-privat-v1`).
2. Eine zweite Kopie des Tresors (oder einen Ausdruck in einem verschlossenen Umschlag) getrennt verwahren. Ohne Kopie lassen sich
   nach einem Verlust keine Updates mehr signieren, die bestehende Installationen annehmen.
3. Die Datei `release-ed25519.key` danach vom Rechner löschen und den Papierkorb leeren.

## 3. Fingerabdruck notieren (Rechner A)

```bash
python -c "import hashlib,sys; raw=bytes.fromhex(open(sys.argv[1]).read().split()[1]); print(hashlib.sha256(raw).hexdigest()[:16])" ~/SignalDesk-Schluessel/release-ed25519.pub
```

Die 16 Zeichen sind die Schlüssel-ID, die SignalDesk bei jeder Prüfung ausgibt. Notiere sie auf Papier.

## 4. Unabhängige Kontrolle (Rechner B)

1. `release-ed25519.pub` auf einem anderen Weg als dem Repository zu Rechner B bringen (USB-Stick oder persönlich übergeben – nicht
   über dieselbe E-Mail oder denselben Chat, über den später auch Updates kommen).
2. Auf Rechner B denselben Befehl wie in Schritt 3 ausführen.
3. Beide Werte vergleichen. Stimmen alle 16 Zeichen überein, ist die öffentliche Datei unverändert.
4. Datum, beide Rechner und die Schlüssel-ID in deinem Betriebsprotokoll festhalten (nicht im Repository).

## 5. Öffentlichen Schlüssel einchecken

1. `release-ed25519.pub` als `deploy/release-signatur.pub` ins Repository kopieren und committen.
2. In der CI den privaten Schlüssel **nur** als Secret `SIGNALDESK_RELEASE_SIGNING_KEY` hinterlegen (GitHub: Settings → Secrets
   and variables → Actions). Das Werkzeug bricht ab, wenn Secret und öffentliche Datei nicht zusammenpassen.
3. Alternativ signierst du jedes Release selbst auf Rechner A: Secret aus dem Tresor nur für diesen einen Befehl in die
   Umgebung laden und danach die Shell schließen.

   ```bash
   SIGNALDESK_RELEASE_SIGNING_KEY="$(…aus dem Tresor…)" python tools/release_signatur.py signieren dist/SignalDesk-<version>.zip
   ```

## 6. Release prüfen (jeder Empfänger)

Mit SignalDesk:

```bash
python tools/release_signatur.py pruefen SignalDesk-<version>.zip
python tools/install_check.py SignalDesk-<version>.zip --oeffentlicher-schluessel deploy/release-signatur.pub
```

Ohne Python, nur mit OpenSSL:

```bash
python tools/release_signatur.py pem deploy/release-signatur.pub > release.pem
openssl pkeyutl -verify -pubin -inkey release.pem -rawin -in SignalDesk-<version>.zip -sigfile SignalDesk-<version>.zip.sig
```

Die Ausgabe muss „Signature Verified Successfully“ lauten. Jede andere Ausgabe: Paket nicht entpacken.

## Wenn der Schlüssel verloren geht oder bekannt wird

1. Neues Schlüsselpaar nach Schritt 1–4 erzeugen.
2. Neuen öffentlichen Schlüssel einchecken und in den Versionshinweisen ausdrücklich nennen (mit neuer Schlüssel-ID).
3. Bei bekannt gewordenem Schlüssel: alle Betreiber informieren, dass Pakete mit der alten Schlüssel-ID nicht mehr installiert werden.

## Danach im Plan

R6.3 gilt erst als erledigt, wenn `deploy/release-signatur.pub` eingecheckt ist, die Kontrolle auf Rechner B protokolliert ist und
ein Release mit dem Tresorschlüssel signiert und mit `install_check.py` geprüft wurde.
