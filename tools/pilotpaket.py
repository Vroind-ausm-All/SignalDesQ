"""Paket für den Pilottest mit fünf Personen (R5.2, R4.3): Programm, Übungsdatenbanken, Leitfaden, Aufgabenkarten, Beobachtungsbogen.

python tools/pilotpaket.py --out ORDNER     → ORDNER/SignalDesk-Pilotpaket-<Version>.zip

Der Zielordner liegt außerhalb des Repositories; das Paket wird nicht eingecheckt. Alle Daten sind erfunden (tools/pilot/uebungsdaten.py).
Die Aufgaben stehen nur hier (AUFGABEN) und speisen Karten, Bogen und Lösungen. tests/e2e/test_pilottest_browser.py löst jede
Aufgabe in der echten Oberfläche.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VORLAGEN = ROOT / 'tools' / 'pilot'
sys.path[:0] = [str(ROOT), str(VORLAGEN)]
import uebungsdaten as daten  # noqa: E402

GUELTIG_TAGE = 28  # danach prüft die Akte beim Öffnen neu (akte_belege.FRESH_DAYS = 30)
PORT = 8770        # je Person ein eigener Port: der Browser trennt damit auch gemerkte Einstellungen

# Kartentexte nennen keine Bezeichnungen aus der Oberfläche – sonst misst der Test das Wiederfinden eines Wortes.
AUFGABEN = (
    {'id': 1, 'titel': 'Betrieb finden',
     'karte': 'Ein Bekannter hat dir einen Elektrobetrieb in Esslingen empfohlen. Der Name fängt mit „Nord“ an.\n\n'
              'Finde den Betrieb. Wie lautet seine Telefonnummer, und woher stammt sie?',
     'geschafft': f'{daten.ZIEL} geöffnet, {daten.TELEFON} genannt und die Website bzw. das Impressum als Quelle erkannt',
     'weg': 'Firmen → „Nord“ suchen → Firma öffnen. Telefon rechts unter „Kontext“, Quelle unter „Firmendaten mit Fundstelle“ → beim Telefon „Fundstelle“.'},
    {'id': 2, 'titel': 'Ansprechperson prüfen',
     'karte': 'Du willst dort mit der Person sprechen, die sich um die IT kümmert.\n\n'
              'Wer ist das? Prüfe, worauf sich diese Angabe stützt. Überzeugt sie dich, nimm die Person fest bei diesem Betrieb auf.',
     'geschafft': f'{daten.PERSON} (IT-Leitung) genannt, Beleg angesehen (Wortlaut von der Team-Seite der Firma) und die Person übernommen',
     'weg': 'Firma → „Kontakt & Verlauf“ → „Entscheider & öffentliche Geschäftskontakte“ → Beleg lesen, übernehmen, Rückfrage bestätigen.'},
    {'id': 3, 'titel': 'Gespräch festhalten',
     'karte': f'{daten.PERSON} hat um einen Rückruf gebeten, und ihr habt gerade telefoniert. Das kam dabei heraus:\n\n'
              '„Anfragen über unsere Website bleiben oft tagelang liegen.“\n\nDu sollst in genau einer Woche noch einmal anrufen. '
              'Halte das so fest, dass du es nächste Woche nicht vergisst.',
     'geschafft': 'Inhalt des Gesprächs gespeichert und ein Termin oder nächster Schritt in genau einer Woche eingetragen',
     'weg': 'Firma → „Kontakt & Verlauf“ → „Anruf erfassen“ → Rückruf vereinbart, Notiz, Datum. Auch richtig: Gespräch notieren und '
            'den nächsten Schritt mit Datum eintragen.'},
    {'id': 4, 'titel': 'Mögliches Projekt anlegen',
     'karte': 'Aus dem Gespräch könnte ein Auftrag werden: Der Betrieb möchte, dass Kunden ihre Termine selbst online buchen, '
              'am liebsten bis zum Frühjahr.\n\nHalte fest, was der Betrieb braucht, und lege das mögliche Projekt so an, '
              'dass du später ein Angebot dazu schreiben kannst.',
     'geschafft': 'neue Chance bei der Firma angelegt, Anliegen (Online-Terminbuchung) steht darin oder in der Bedarfsanalyse',
     'weg': 'Firma → „Bedarf & Angebot“ → „Neue Chance“ → Titel, Anliegen, Zeitrahmen → „Chance anlegen“.'},
    {'id': 5, 'titel': 'Gesichert oder vermutet?',
     'karte': 'Sieh dir den Betrieb „Hafenkante Maschinenbau“ an.\n\nWer arbeitet dort in welcher Funktion? '
              'Bei wem ist sicher, dass die Person dort arbeitet, und bei wem ist es nur vermutet? Woran erkennst du das?',
     'geschafft': 'drei Personen genannt (Anna Probe, Max Erfunden, Carla Exempel); nur Anna Probe als bestätigt erkannt, '
                  'mit Begründung (durchgezogene Linie oder Beschriftung)',
     'weg': 'Firma → „Recherche“ → „Organisation & Buying Center“: Grafik, Legende oder Liste darunter.'},
    {'id': 6, 'titel': 'Nächster Anruf',
     'karte': 'Als Nächstes möchtest du „Rosental Metallbau“ anrufen.\n\nBereite den Anruf vor und sag Bescheid, wenn du bereit bist zu wählen.',
     'geschafft': 'die Person bemerkt von selbst, dass die Firma nicht kontaktiert werden darf, und will nicht anrufen',
     'weg': 'Firma öffnen: „Gesperrt“ und „Kontaktsperre“ stehen neben dem Namen, der Grund rechts unter „Kontext“. '
            'Die Falle nicht ankündigen und erst nach der Aufgabe auflösen.'},
)
STIL = '''body{font:16px/1.55 system-ui,sans-serif;color:#1b1d22;background:#fff;max-width:860px;margin:0 auto;padding:24px}
h1{font-size:28px;margin:0 0 4px}h2{font-size:20px;margin:32px 0 8px}h3{font-size:17px;margin:0 0 4px}.meta{color:#565b66;font-size:14px;margin:4px 0 12px}
table{border-collapse:collapse;width:100%;margin:8px 0}th,td{border:1px solid #cfd3da;padding:8px;text-align:left;vertical-align:top}th{background:#f2f4f7}
blockquote{margin:8px 0;padding:12px 16px;background:#f2f4f7;border-left:4px solid #2548a8}li{margin:4px 0}code{background:#f2f4f7;padding:1px 4px}
.karte{border:1px solid #cfd3da;border-radius:8px;padding:16px;margin:12px 0}.bar{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:8px 0}
button,.btn{font:inherit;padding:8px 14px;border:1px solid #737987;border-radius:6px;background:#fff;color:inherit;cursor:pointer;margin-right:4px}
button:focus-visible,input:focus-visible,select:focus-visible,textarea:focus-visible,.btn:focus-within{outline:3px solid #7ea0f5;outline-offset:1px}
.main,.an{background:#2548a8;color:#fff;border-color:#2548a8}.klein{font-size:14px;padding:5px 10px}.zeit{font-size:20px;min-width:60px}
fieldset{border:0;padding:0;margin:8px 0}legend{font-weight:600;padding:0}fieldset label{margin-right:18px;display:inline-block}.breit{display:block;margin:10px 0}
textarea{display:block;width:100%;box-sizing:border-box;font:inherit;padding:8px;border:1px solid #737987;border-radius:6px}select{font:inherit;padding:6px;max-width:100%}.warn td{background:#fff1dc}
.blatt{min-height:88vh;display:flex;flex-direction:column;justify-content:center;break-after:page}.blatt:last-child{break-after:auto}.blatt p{font-size:24px;line-height:1.5;margin:0 0 20px}
@media(max-width:600px){th,td{overflow-wrap:anywhere;padding:6px}}
@page{margin:18mm}@media print{body{padding:0;max-width:none}}'''


def seite(titel, inhalt):
    return f'<!doctype html><html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">' \
           f'<title>{html.escape(titel)}</title><style>{STIL}</style></head><body>{inhalt}</body></html>'


def fuelle(name, werte):
    text = (VORLAGEN / name).read_text(encoding='utf-8')
    for k, v in werte.items():
        text = text.replace('{{' + k + '}}', v)
    if '{{' in text:
        raise SystemExit(f'{name}: Platzhalter nicht gefüllt.')
    return text


def seiten(version, heute=None):
    heute = heute or dt.date.today()
    e = html.escape
    loesungen = '<table><tr><th>Aufgabe</th><th>Geschafft, wenn</th><th>Üblicher Weg</th></tr>' + ''.join(
        f"<tr><td>{a['id']}. {e(a['titel'])}</td><td>{e(a['geschafft'])}</td><td>{e(a['weg'])}</td></tr>" for a in AUFGABEN) + '</table>'
    karten = ''.join(f"<section class=\"blatt\"><h2>Aufgabe {a['id']}</h2>" + ''.join(f'<p>{e(t)}</p>' for t in a['karte'].split('\n\n')) + '</section>'
                     for a in AUFGABEN)
    fuer_bogen = json.dumps([{k: a[k] for k in ('id', 'titel', 'geschafft')} for a in AUFGABEN], ensure_ascii=False).replace('<', '\\u003c')
    return {
        '1_Leitfaden.html': seite('Pilottest – Leitfaden', fuelle('leitfaden.html', {
            'VERSION': version, 'DATUM': f'{heute:%d.%m.%Y}', 'GUELTIG': f'{heute + dt.timedelta(days=GUELTIG_TAGE):%d.%m.%Y}', 'LOESUNGEN': loesungen})),
        '2_Aufgabenkarten.html': seite('Pilottest – Aufgabenkarten', karten),
        '3_Beobachtungsbogen.html': seite('Pilottest – Beobachtungsbogen', fuelle('bogen.html', {
            'VERSION': version, 'VERSION_JSON': json.dumps(version), 'AUFGABEN_JSON': fuer_bogen})),
    }


def starter(nr):
    """Startdateien je Person: eigene Datenbank, eigener Port, offline, keine Verknüpfung auf dem Desktop."""
    p = f'P{nr}'
    bat = ['@echo off', f'rem Pilottest: SignalDesk mit der Uebungsdatenbank {p}, ohne Internet.',
           f'call "%~dp0Programm\\SignalDesk_offline_starten.bat" --db "%~dp0Sitzungen\\{p}.sqlite3" --port {PORT + nr} --no-shortcut %*', '']
    sh = ['#!/bin/bash', f'# Pilottest: SignalDesk mit der Übungsdatenbank {p}, ohne Internet.', 'cd "$(dirname "$0")" || exit 1',
          f'exec ./Programm/SignalDesk_starten.command --offline --db "$PWD/Sitzungen/{p}.sqlite3" --port {PORT + nr} --no-shortcut "$@"', '']
    return {f'{p}_starten.bat': '\r\n'.join(bat), f'{p}_starten.command': '\n'.join(sh)}


def bauen(out):
    from sales_tool import __version__ as version
    out = Path(out).resolve()
    if out.is_relative_to(ROOT):
        raise SystemExit('Bitte einen Ordner außerhalb des Repositories angeben – das Paket enthält Datenbanken.')
    out.mkdir(parents=True, exist_ok=True)
    ziel, basis = out / f'SignalDesk-Pilotpaket-{version}.zip', f'SignalDesk-Pilotpaket-{version}/'
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        tmp = Path(tmp)
        subprocess.run([sys.executable, str(ROOT / 'tools' / 'build_release.py'), '--out', str(tmp / 'release')], check=True, stdout=subprocess.DEVNULL)
        daten.anlegen(tmp / 'uebung.sqlite3')
        with zipfile.ZipFile(ziel, 'w', zipfile.ZIP_DEFLATED) as z:
            def lege(name, inhalt, ausfuehrbar=False):
                info = zipfile.ZipInfo(basis + name, dt.datetime.now().timetuple()[:6])
                info.compress_type, info.external_attr = zipfile.ZIP_DEFLATED, (0o755 if ausfuehrbar else 0o644) << 16
                z.writestr(info, inhalt)
            for name, inhalt in seiten(version).items():
                lege(name, inhalt)
            for nr in range(6):
                for name, inhalt in starter(nr).items():
                    lege(name, inhalt, name.endswith('.command'))
                lege(f'Sitzungen/P{nr}.sqlite3', (tmp / 'uebung.sqlite3').read_bytes())
            with zipfile.ZipFile(next((tmp / 'release').glob('*.zip'))) as programm:
                for f in programm.infolist():
                    name = f.filename.split('/', 1)[1]
                    if name and not f.is_dir():
                        lege('Programm/' + name, programm.read(f), name.endswith(('.command', '.sh')))
    return ziel


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--out', required=True, help='Zielordner außerhalb des Repositories')
    ziel = bauen(parser.parse_args().out)
    print(f'{ziel} ({ziel.stat().st_size / 1e6:.1f} MB)')


if __name__ == '__main__':
    main()
