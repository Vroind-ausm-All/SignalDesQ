"""Rollenerkennung im Impressum an erfundenen Schreibweisen messen (Recherchequalität, 2.0.0-dev99).

Misst je Programmstand: richtig erkannte Fälle (genau die erwarteten Personen), Fehlfunde in den Gegenproben und
Personen mit Beleg für Name UND Funktion. Vorher/nachher: ``--code`` auf einen Arbeitsbaum des alten Stands zeigen.

    python tools/bench_impressum_rollen.py [--code PFAD] [--label TEXT] [--out DATEI.json]
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIXTURE = ROOT / 'tests' / 'fixtures' / 'impressum_rollen' / 'varianten.json'
URL = 'https://lumen-fiktiv.example/impressum'


def measure(imprint, data):
    head = data['kopf']
    right, persons, with_ref, misses = 0, 0, 0, []
    for case in data['positiv']:
        text = head.format(firma=case['firma']) + case['zeilen'] + '\nTelefon: 0711 123456\n'
        res = imprint.extract(text, (), 'lumen-fiktiv.example', True, case['firma'])
        got = sorted(p['name'] for p in res.get('representatives') or [])
        if got == sorted(case['erwartet']):
            right += 1
        else:
            misses.append({'zeilen': case['zeilen'], 'erwartet': case['erwartet'], 'gefunden': got})
        if hasattr(imprint, '_person_refs'):
            imprint._person_refs(res, text, URL)
        for p in res.get('representatives') or []:
            persons += 1
            with_ref += bool(p.get('evidence_refs'))
    false = []
    for case in data['negativ']:
        text = head.format(firma=case['firma']) + case['zeilen'] + '\nTelefon: 0711 123456\n'
        res = imprint.extract(text, (), 'lumen-fiktiv.example', True, case['firma'])
        if res.get('representatives'):
            false.append({'zeilen': case['zeilen'], 'gefunden': [p['name'] for p in res['representatives']]})
    return {'faelle': len(data['positiv']), 'richtig': right, 'gegenproben': len(data['negativ']),
            'fehlfunde': len(false), 'personen': persons, 'personen_mit_beleg': with_ref,
            'nicht_erkannt': misses, 'fehlfund_zeilen': false}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--code', default=str(ROOT), help='Wurzel des zu messenden Programmstands')
    ap.add_argument('--label', default='')
    ap.add_argument('--out', default='')
    a = ap.parse_args(argv)
    sys.path.insert(0, str(Path(a.code).resolve()))
    from sales_tool import __version__, imprint
    data = json.loads(FIXTURE.read_text(encoding='utf-8'))
    rep = {'stand': a.label or __version__, 'methode': getattr(imprint, 'METHOD', ''), **measure(imprint, data)}
    text = json.dumps(rep, ensure_ascii=False, indent=1)
    if a.out:
        Path(a.out).write_text(text + '\n', encoding='utf-8')
    print(f"{rep['stand']}: {rep['richtig']}/{rep['faelle']} richtig, {rep['fehlfunde']}/{rep['gegenproben']} Fehlfunde, "
          f"{rep['personen_mit_beleg']}/{rep['personen']} Personen mit Beleg")
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
