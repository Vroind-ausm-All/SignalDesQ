"""Internes Dokument (Markdown) als gestaltetes PDF ausgeben.

    python tools/doku_pdf.py docs/quellen/DATEI.md            # schreibt docs/quellen/DATEI.pdf

Braucht Playwright mit Chromium (wie die Browser-Tests) und ruft nichts aus dem Netz ab. Unterstützt wird nur, was die eigenen
Dokumente nutzen: Überschriften, Absätze, Listen, Zitate, Tabellen, Fettschrift, Kursivschrift, Code und https-Links.
Steht vor einer Tabelle ``<!-- balken: Einheit -->``, erscheint statt der Tabelle ein Balkendiagramm aus Spalte 1 und 2 mit den
übrigen Spalten als Beschriftung; auf GitHub bleibt es eine normale Tabelle. ``:name:`` als Code zeigt das Symbol aus
``sales_tool/public/icons.svg``; ein Bild in eigener Zeile muss als PNG neben dem Dokument liegen.
"""
from __future__ import annotations

import base64
import re
import sys
from html import escape
from pathlib import Path

SYMBOLE = Path(__file__).resolve().parents[1] / 'sales_tool' / 'public' / 'icons.svg'
CSS = """
@page { size: A4; margin: 19mm 17mm 18mm }
:root { --ink:#191919; --muted:#5c6470; --line:#d9dee6; --soft:#f3f6fa; --accent:#1d5fae; --bar:#257de0; --bar-soft:#a9c8ee }
* { box-sizing: border-box }
body { font: 9.6pt/1.5 Inter, "DejaVu Sans", Arial, sans-serif; color: var(--ink); margin: 0 }
header.titel { border-top: 5pt solid var(--accent); padding: 9mm 0 5mm; margin-bottom: 5mm; border-bottom: .6pt solid var(--line) }
h1 { font-size: 25pt; line-height: 1.15; margin: 0 0 3mm; letter-spacing: -.02em }
header.titel p { color: var(--muted); margin: 0 0 1mm; font-size: 10.5pt }
h2 { font-size: 16pt; line-height: 1.25; margin: 9mm 0 3mm; letter-spacing: -.01em; break-after: avoid }
h3 { font-size: 11.8pt; margin: 6mm 0 1.5mm; color: var(--accent); break-after: avoid }
p { margin: 0 0 2.6mm; orphans: 3; widows: 3 } p.vor { break-after: avoid } ol { break-inside: avoid }
ul, ol { margin: 0 0 3mm; padding-left: 5mm } li { margin-bottom: 1.1mm; break-inside: avoid }
blockquote { margin: 3mm 0 4mm; padding: 3.5mm 5mm; background: var(--soft); border-left: 3pt solid var(--accent); break-inside: avoid }
blockquote p { margin: 0; font-size: 10.6pt }
code { font: 8.4pt "DejaVu Sans Mono", monospace; overflow-wrap: anywhere }
a { color: var(--accent); text-decoration: none; overflow-wrap: anywhere }
table { width: 100%; border-collapse: collapse; margin: 1mm 0 5mm; font-size: 8.3pt; line-height: 1.4 }
thead { display: table-header-group } tr { break-inside: avoid }
th { text-align: left; background: var(--soft); border-bottom: 1pt solid var(--accent); font-weight: 600 }
th, td { padding: 1.7mm 2mm; vertical-align: top; overflow-wrap: break-word; hyphens: auto }
th, td:last-child { hyphens: manual } td { border-bottom: .5pt solid var(--line) } .r { text-align: right; font-variant-numeric: tabular-nums }
figure { margin: 2mm 0 6mm; break-inside: avoid } figcaption { font-size: 8.3pt; color: var(--muted); margin-bottom: 2.5mm }
.zeile { display: grid; grid-template-columns: 62mm 1fr; align-items: center; column-gap: 3mm; margin-bottom: 1.5mm; font-size: 8.6pt }
.spur { display: flex; align-items: center; gap: 2mm } .balken { height: 4.2mm; background: var(--bar-soft); border-radius: 0 1mm 1mm 0 }
.zeile.hervor .balken { background: var(--bar) } .wert { font-variant-numeric: tabular-nums; white-space: nowrap }
.wert span { color: var(--muted) }
.sym { display: block; width: 6.5mm; height: 6.5mm } .sym.bild { width: 22mm; height: 15mm }
figure.foto img { display: block; width: 100%; border: .6pt solid var(--line) } figure.foto figcaption { margin: 1.5mm 0 0 }
"""


def inline(text):
    """Zeichenformate einer Zeile; der Text selbst wird immer maskiert."""
    parts = re.split(r'(`[^`]+`)', text)
    out = []
    for part in parts:
        symbol = re.fullmatch(r'`:([a-z-]+):`', part)
        if symbol:
            cls = 'sym bild' if symbol[1].startswith('bild-') else 'sym'
            out.append(f'<svg class="{cls}" role="img" aria-label="{symbol[1]}"><use href="#i-{symbol[1]}"/></svg>')
            continue
        if len(part) > 2 and part.startswith('`') and part.endswith('`'):
            out.append(f'<code>{escape(part[1:-1])}</code>')
            continue
        s = re.sub(r'(?<=\d) (?=[%€$])|(?<=§) (?=\d)', '\u00a0', escape(part))  # Zahl und Einheit nicht trennen
        s = re.sub(r'\[([^\]]+)\]\((https://[^)\s]+)\)', r'<a href="\2">\1</a>', s)
        s = re.sub(r'\*\*(.+?)\*\*', r'<strong>\1</strong>', s)
        s = re.sub(r'(?<![\w*])\*([^*\s][^*]*)\*(?![\w*])', r'<em>\1</em>', s)
        out.append(s)
    return ''.join(out)


def _cells(line):
    return [c.strip() for c in line.strip().strip('|').split('|')]


def _table(rows):
    head, align, body = _cells(rows[0]), _cells(rows[1]), [_cells(r) for r in rows[2:]]
    bad = [r for r in body if len(r) != len(head)]
    if bad:
        raise ValueError(f'Tabelle „{head[0]}“: Zeile mit falscher Spaltenzahl: {bad[0]}')
    cls = [' class="r"' if a.endswith(':') else '' for a in align]
    row = lambda tag, cells: '<tr>' + ''.join(f'<{tag}{c}>{inline(x)}</{tag}>' for c, x in zip(cls, cells)) + '</tr>'  # noqa: E731
    return f'<table><thead>{row("th", head)}</thead><tbody>{"".join(row("td", r) for r in body)}</tbody></table>'


def _bars(rows, unit):
    head, body = _cells(rows[0]), [_cells(r) for r in rows[2:]]
    top = max(float(r[1].replace('.', '').replace(',', '.')) for r in body)
    out = [f'<figure><figcaption>{inline(unit)}; in Klammern: {inline(", ".join(head[2:]))}</figcaption>']
    for r in body:
        width = 78 * float(r[1].replace('.', '').replace(',', '.')) / top
        hervor = ' hervor' if r[0].startswith('**') else ''
        out.append(f'<div class="zeile{hervor}"><div>{inline(r[0])}</div><div class="spur"><div class="balken" style="width:{width:.1f}%">'
                   f'</div><div class="wert">{inline(r[1])} <span>({inline(", ".join(r[2:]))})</span></div></div></div>')
    return ''.join(out) + '</figure>'


def _foto(alt, name, folder):
    """Bild als eingebettete Daten; nur PNG unterhalb des Dokumentordners."""
    path = (folder / name).resolve()
    # „:“ steht in Internetadressen und Laufwerken; Windows meldet dafür sonst erst beim Öffnen einen eigenen Fehler.
    if ':' in name or path.suffix != '.png' or not path.is_relative_to(folder.resolve()):
        raise ValueError(f'Bild nicht erlaubt: {name}')
    data = base64.b64encode(path.read_bytes()).decode()
    return f'<figure class="foto"><img alt="{escape(alt)}" src="data:image/png;base64,{data}"><figcaption>{inline(alt)}</figcaption></figure>'


def to_html(markdown, folder=Path('.')):
    """Markdown → vollständige HTML-Seite. Alles bis zur ersten ##-Überschrift bildet den Titelblock."""
    lines, out, i, bars, title = markdown.split('\n'), [], 0, '', 'Dokument'
    in_head = False
    while i < len(lines):
        line = lines[i]
        m = re.match(r'(#{1,3}) (.+)', line)
        block = lambda test: next((n for n in range(i, len(lines)) if not test(lines[n])), len(lines))  # noqa: B023, E731
        if m:
            level = len(m[1])
            if level == 1:
                title, in_head = m[2], True
                out.append('<header class="titel">')
            elif in_head:
                in_head = False
                out.append('</header>')
            out.append(f'<h{level}>{inline(m[2])}</h{level}>')
        elif re.fullmatch(r'!\[([^\]]+)\]\(([^)]+)\)', line):
            out.append(_foto(*re.fullmatch(r'!\[([^\]]+)\]\(([^)]+)\)', line).groups(), folder))
        elif line.startswith('<!-- balken:'):
            bars = line[len('<!-- balken:'):].replace('-->', '').strip()
        elif line.startswith('|'):
            end = block(lambda x: x.startswith('|'))
            out.append(_bars(lines[i:end], bars) if bars else _table(lines[i:end]))
            bars, i = '', end
            continue
        elif line.startswith('> '):
            end = block(lambda x: x.startswith('>'))
            out.append('<blockquote><p>' + inline(' '.join(x[1:].strip() for x in lines[i:end])) + '</p></blockquote>')
            i = end
            continue
        elif re.match(r'(- |\d+\. )', line):
            tag, pat = ('ul', r'- ') if line.startswith('- ') else ('ol', r'\d+\. ')
            end = block(lambda x: re.match(pat, x))  # noqa: B023
            out.append(f'<{tag}>' + ''.join(f'<li>{inline(re.sub("^" + pat, "", x))}</li>' for x in lines[i:end]) + f'</{tag}>')
            i = end
            continue
        elif line.strip():
            before = line.rstrip('*').endswith(':') or re.fullmatch(r'\*\*[^*]+\*\*', line)  # gehört zum folgenden Block
            out.append(('<p class="vor">' if before else '<p>') + inline(line) + '</p>')
        i += 1
    if in_head:
        out.append('</header>')
    sprite = SYMBOLE.read_text(encoding='utf-8').replace('<svg ', '<svg style="display:none" ', 1) if 'class="sym' in ''.join(out) else ''
    return (f'<!doctype html><html lang="de"><head><meta charset="utf-8"><title>{escape(title)}</title><style>{CSS}</style></head>'
            f'<body>{sprite}{"".join(out)}</body></html>'), title


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or not args[0].endswith('.md'):
        print(__doc__)
        return 2
    source = Path(args[0])
    html, title = to_html(source.read_text(encoding='utf-8'), source.parent)
    from playwright.sync_api import sync_playwright
    foot = ('<div style="font:7pt Inter,Arial,sans-serif;color:#5c6470;width:100%;padding:0 17mm;display:flex;justify-content:space-between">'
            f'<span>SignalDesk · {escape(title)}</span><span>Seite <span class="pageNumber"></span> von <span class="totalPages"></span></span></div>')
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page()
        page.set_content(html)
        page.pdf(path=str(source.with_suffix('.pdf')), prefer_css_page_size=True, print_background=True, display_header_footer=True,
                 header_template='<span></span>', footer_template=foot, tagged=True, outline=True)
        browser.close()
    print(f'{source.with_suffix(".pdf")} geschrieben')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
