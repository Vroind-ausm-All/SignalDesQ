"""AP21 (2.0.0-dev87): übrige UX-Standards U6, U7, U8 – ohne Browser geprüft.

- U8: Suchtext → sichtbare Filter. Nur feste Wörter, Werte nur aus focus.FACETS und model.STAGES; Unbekanntes bleibt Suchtext.
- U6: vier Dimensionen mit Begründung und Lücken; fehlende Daten sind „unbekannt“, nie „schwach“; die Sperre schlägt die
  Kontaktierbarkeit; nichts wird geschrieben.
- U7: Nutzungsrechte je Feld („unklar“ sichtbar), Widersprüche zwischen Belegen, Handänderungen protokolliert, Ereignisdatum.
Browserprüfung: tests/e2e/test_ap21_ux_browser.py. Nur erfundene Firmen (.example)."""
import json
import sys
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sales_tool import akte_belege, dimensionen, suchfilter  # noqa: E402
from sales_tool.company_data import add_fact, add_suppression  # noqa: E402
from sales_tool.focus import FACETS  # noqa: E402
from sales_tool.model import STAGES, connect  # noqa: E402
from sales_tool.server import make_handler, prepare_database  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / 'sales_tool' / 'public'


class Db(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.db = str(Path(self.tmp.name) / 'x.sqlite3')
        prepare_database(self.db)
        self.conn = connect(self.db)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def lead(self, company='Alpha Fiktiv GmbH', **kw):
        cols = {'company': company, 'website': 'https://alpha.example', **kw}
        lid = self.conn.execute(f"INSERT INTO leads({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(cols.values())).lastrowid
        self.conn.commit()
        return lid

    def row(self, lid):
        return self.conn.execute('SELECT * FROM leads WHERE id=?', (lid,)).fetchone()


class SearchFilterTests(unittest.TestCase):
    def labels(self, text):
        return [f['label'] for f in suchfilter.parse(text)['filters']]

    def test_sentence_becomes_visible_filters(self):
        r = suchfilter.parse('A-Firmen überfällig mit Opt-in in Phase Angebot Maschinenbau')
        self.assertEqual([(f['key'], f['value']) for f in r['filters']],
                         [('passung', 'A'), ('faellig', 'ueber'), ('erlaubnis', 'opt_in'), ('phase', 'angebot'), ('suche', 'maschinenbau')])
        self.assertEqual(r['recognized'], 4)
        self.assertTrue(all(f['label'] for f in r['filters']), 'jeder Filter hat eine sichtbare Bezeichnung')

    def test_values_only_from_known_lists(self):
        for text in ('passung a und b diese woche', 'gesperrte firmen ohne termin', 'b-kunden bestandskunde', 'Passung ?',
                     'klasse z', 'phase irgendwas', 'x' * 500, '<img src=x onerror=alert(1)>'):
            with self.subTest(text=text[:30]):
                for f in suchfilter.parse(text)['filters']:
                    if f['key'] == 'phase':
                        self.assertIn(f['value'], STAGES)
                    elif f['key'] != 'suche':
                        self.assertIn(f['value'], FACETS[f['key']])
        self.assertEqual([f['key'] for f in suchfilter.parse('klasse zett')['filters']], ['suche'], 'Unbekanntes wird nie zum Filter, bleibt Suchtext')

    def test_plain_words_stay_search(self):
        self.assertEqual(suchfilter.parse('Bäckerei Stuttgart'), {'filters': [{'key': 'suche', 'value': 'bäckerei stuttgart',
                         'label': 'Suche „bäckerei stuttgart“'}], 'search': 'bäckerei stuttgart', 'recognized': 0})

    def test_lock_words_map_to_permission(self):
        self.assertEqual(self.labels('gesperrte'), ['Kontakterlaubnis nicht kontaktieren'])
        self.assertEqual(self.labels('Kontaktsperre'), ['Kontakterlaubnis nicht kontaktieren'])

    def test_frontend_shows_every_filter_as_removable_chip(self):
        js = (PUBLIC / 'leadlist.js').read_text(encoding='utf-8')
        self.assertIn('data-ll-chip', js)
        self.assertIn('entfernen', js)
        self.assertIn('applyFilters', js)
        search = (PUBLIC / 'search.js').read_text(encoding='utf-8')
        self.assertIn('/suche/filter', search)


class DimensionTests(Db):
    def test_missing_data_is_unknown_never_weak(self):
        lid = self.lead('Leer Fiktiv GmbH', website='')
        d = dimensionen.for_lead(self.conn, self.row(lid))
        self.assertEqual([x['key'] for x in d['dimensions']], ['fit', 'signal', 'daten', 'kontakt'])
        for x in d['dimensions']:
            with self.subTest(dim=x['key']):
                self.assertNotEqual(x['level'], 'schwach', 'fehlende Daten sind nie negativ')
                self.assertTrue(x['gaps'], 'Lücken werden genannt')
        sig = d['dimensions'][1]
        self.assertTrue(any('eigene Prüfung' in g for g in sig['gaps']), 'fehlende eigene Prüfung als Lücke benannt, nicht geschätzt (AP11)')

    def test_lock_beats_contactability(self):
        lid = self.lead('Gesperrt Fiktiv AG', permission='opt_in', business_email='info@gesperrt.example')
        add_suppression(self.conn, 'domain', 'alpha.example', 'Widerspruch')
        self.conn.commit()
        d = dimensionen.for_lead(self.conn, self.row(lid))
        k = d['dimensions'][3]
        self.assertEqual((k['level'], k['value']), ('gesperrt', 'Kontaktsperre'))
        self.assertTrue(d['lock'])

    def test_read_only(self):
        lid = self.lead(industry='Maschinenbau', employees=40)
        before = self.conn.total_changes
        dimensionen.for_lead(self.conn, self.row(lid))
        self.assertEqual(self.conn.total_changes, before)
        src = (ROOT / 'sales_tool' / 'dimensionen.py').read_text(encoding='utf-8')
        for word in ('INSERT', 'UPDATE ', 'DELETE', 'commit'):
            self.assertNotIn(word, src)

    def test_signal_with_source_reasons(self):
        lid = self.lead(signal_type='stellenanzeige', signal_source='https://alpha.example/jobs')
        sig = dimensionen.for_lead(self.conn, self.row(lid))['dimensions'][1]
        self.assertEqual(sig['level'], 'gut')
        self.assertTrue(any('mit Quelle' in r for r in sig['reasons']))


class FieldMetaTests(Db):
    def test_license_unclear_for_websites_clear_for_gleif(self):
        lid = self.lead(legal_name='Alpha Fiktiv GmbH', city='Musterstadt')
        add_fact(self.conn, lid, 'legal_name', 'Alpha Fiktiv GmbH', 'impressum_html', 'https://alpha.example/impressum',
                 'Alpha Fiktiv GmbH, Musterweg 1', status='bestaetigt')
        add_fact(self.conn, lid, 'lei', '529900T8BM49AURSDO55', 'gleif_katalog', 'https://gleif.example/lei', 'LEI 529900T8BM49AURSDO55',
                 status='bestaetigt')
        self.conn.commit()
        fields = {f['field']: f for f in akte_belege.field_evidence(self.conn, self.row(lid))}
        self.assertEqual(fields['legal_name']['license']['state'], 'unklar')
        self.assertEqual(fields['lei']['license']['state'], 'klar')
        self.assertEqual(fields['city']['license']['state'], 'unklar', 'ohne Beleg: Herkunft unbekannt → unklar')
        self.assertIn('CC0', fields['lei']['license']['text'])

    def test_conflicting_sources_are_shown(self):
        lid = self.lead(city='Musterstadt')
        add_fact(self.conn, lid, 'city', 'Beispielheim', 'impressum_html', 'https://alpha.example/impressum', 'Sitz: Beispielheim')
        self.conn.commit()
        city = next(f for f in akte_belege.field_evidence(self.conn, self.row(lid)) if f['field'] == 'city')
        self.assertEqual([c['value'] for c in city['conflicts']], ['Beispielheim'])
        self.assertEqual(city['state'], 'ohne_beleg', 'der abweichende Beleg belegt den Wert nicht')

    def test_event_date_from_source(self):
        lid = self.lead(register_court='Amtsgericht Musterstadt')
        add_fact(self.conn, lid, 'register_court', 'Amtsgericht Musterstadt', 'registerdokument', 'upload:auszug.pdf',
                 'Seite 1: Amtsgericht Musterstadt', status='bestaetigt', published_at='2026-03-01')
        self.conn.commit()
        f = next(f for f in akte_belege.field_evidence(self.conn, self.row(lid)) if f['field'] == 'register_court')
        self.assertEqual(f['evidence']['published_at'], '2026-03-01')

    def test_manual_change_logged_via_http_only_when_value_changes(self):
        lid = self.lead(city='Musterstadt')
        fid = add_fact(self.conn, lid, 'city', 'Beispielheim', 'impressum_html', 'https://alpha.example/impressum', 'Sitz: Beispielheim')
        self.conn.commit()
        server = ThreadingHTTPServer(('127.0.0.1', 0), make_handler(self.db))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            def call(method, path, body=None):
                c = HTTPConnection('127.0.0.1', server.server_address[1], timeout=20)
                c.request(method, path, body=json.dumps(body).encode() if body is not None else None,
                          headers={'Content-Type': 'application/json'} if body is not None else {})
                r = c.getresponse()
                out = (r.status, json.loads(r.read() or b'{}'))
                c.close()
                return out
            manual = lambda: [tuple(r) for r in self.conn.execute(  # noqa: E731
                "SELECT field, old_value, new_value, status FROM change_events WHERE kind='manuell' ORDER BY id")]
            self.assertEqual(call('PATCH', f'/api/leads/{lid}', {'website': 'https://alpha.example'})[0], 200)
            self.assertEqual(manual(), [], 'gleicher Wert → kein Eintrag')
            self.assertEqual(call('PATCH', f'/api/leads/{lid}', {'website': 'https://alpha-neu.example', 'note': 'Notiz'})[0], 200)
            self.assertEqual(manual(), [('website', 'https://alpha.example', 'https://alpha-neu.example', 'erledigt')], 'nur Firmenangaben, nicht die Notiz')
            # Beleg von Hand bestätigen ändert den Wert → ebenfalls protokolliert
            from sales_tool.company_data import set_fact_status
            set_fact_status(self.conn, fid, 'bestaetigt')
            self.assertEqual(manual()[-1], ('city', 'Musterstadt', 'Beispielheim', 'erledigt'))
            st, f = call('GET', f'/api/leads/{lid}/file')
            self.assertEqual(st, 200)
            city = next(x for x in f['proof']['fields'] if x['field'] == 'city')
            self.assertEqual((city['manual']['old'], city['state']), ('Musterstadt', 'belegt'))
            self.assertEqual([d['key'] for d in f['dimensions']['dimensions']], ['fit', 'signal', 'daten', 'kontakt'])
            st, d = call('GET', f'/api/leads/{lid}/dimensionen')
            self.assertEqual((st, len(d['dimensions'])), (200, 4))
            st, s = call('GET', '/api/suche/filter?q=' + 'A-Firmen%20%C3%BCberf%C3%A4llig')
            self.assertEqual((st, [x['key'] for x in s['filters']]), (200, ['passung', 'faellig']))
        finally:
            server.shutdown()
            server.server_close()

    def test_frontend_marks_unclear_license(self):
        js = (PUBLIC / 'akte.js').read_text(encoding='utf-8')
        for want in ('Lizenz unklar', 'Widerspruch', 'Von Hand geändert', 'Ereignisdatum', 'dimsFold'):
            self.assertIn(want, js)


if __name__ == '__main__':
    unittest.main()
