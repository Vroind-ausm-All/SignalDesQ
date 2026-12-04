"""Tabellen-Exporte: Inventar und einheitlicher Formelschutz (AP12, Prüfbericht F11, R6.7).

Eine Tabellenkalkulation liest eine Zelle, die mit ``=``, ``+``, ``-``, ``@``, Tabulator oder Wagenrücklauf beginnt, als Formel
(„CSV-Injection“). Firmennamen, Notizen und Website-Texte stammen teils von außen – ein Export darf sie nie als Formel
ausliefern. Regel: ``safe_cell`` setzt vor solche Zellen ein Apostroph; reine Zahlen (auch negative wie ``-12,50``) bleiben
Zahlen. Einzige Ausnahme ist der DATEV-Buchungsstapel: DATEV würde das Apostroph in den Buchungstext übernehmen, dort werden
die Zeichen am Feldanfang entfernt (``datev._text``, ``datev._beleg``).

``INVENTORY`` listet jeden CSV- und Tabellen-Export (auch Werkzeuge unter ``tools/``). ``tests/test_ap12_exports.py`` prüft
jeden Eintrag mit Formel-Werten und schlägt fehl, sobald im Code ein neuer Export auftaucht, der hier nicht steht.
Die Liste für Menschen steht in ``docs/EXPORTE.md``.
"""
from __future__ import annotations

import csv
import io
import re
from typing import NamedTuple

FORMULA_START = ('=', '+', '-', '@', '\t', '\r')
_NUMBER = re.compile(r'-?[\d.]+(,\d+)?')


class Export(NamedTuple):
    key: str
    where: str      # Datei::Funktion
    path: str       # Weg in der Oberfläche, Endpunkt oder Befehl
    protection: str


INVENTORY = (
    Export('buchhaltung-rechnungen', 'sales_tool/accounting.py::export_csv', 'GET /api/accounting/export/rechnungen.csv', 'Apostroph'),
    Export('buchhaltung-ausgaben', 'sales_tool/accounting.py::export_csv', 'GET /api/accounting/export/ausgaben.csv', 'Apostroph'),
    Export('buchhaltung-buchungen', 'sales_tool/accounting.py::export_csv', 'GET /api/accounting/export/buchungen.csv', 'Apostroph'),
    Export('datev-buchungsstapel', 'sales_tool/datev.py::buchungsstapel', 'GET /api/accounting/export/datev.csv',
           'Formelzeichen am Feldanfang entfernt (DATEV)'),
    Export('pilot-stichprobe', 'sales_tool/pilot.py::export_csv', 'GET /api/pilot/<id>/export.csv', 'Apostroph'),
    Export('recherche-uebersicht', 'sales_tool/research_center.py::export_csv', 'GET /api/research-center/export.csv', 'Apostroph'),
    Export('benchmark-fehlklassifikationen', 'tools/research_benchmark.py::measure',
           'python tools/research_benchmark.py measure … (lokale Datei)', 'Apostroph'),
    Export('gleif-beispieldatei', 'tools/make_gleif_sample.py::main', 'python tools/make_gleif_sample.py … (erfundene Testdaten)',
           'nur feste, erfundene Werte – geprüft'),
)


def safe_cell(value):
    """Zelleninhalt ohne Formelwirkung. None wird leer."""
    if value is None:
        return ''
    s = str(value)
    if s.startswith(FORMULA_START) and not _NUMBER.fullmatch(s):
        return "'" + s
    return s


def csv_text(rows, header=None, delimiter=';'):
    """CSV für Excel/LibreOffice (UTF-8 mit BOM, Semikolon, CRLF). Jede Zelle läuft durch ``safe_cell``."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator='\r\n', quoting=csv.QUOTE_MINIMAL)
    for row in ([header] if header else []) + list(rows):
        writer.writerow([safe_cell(v) for v in row])
    return '﻿' + buf.getvalue()
