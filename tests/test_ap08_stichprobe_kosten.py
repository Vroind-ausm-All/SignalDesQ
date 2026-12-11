"""AP08 (2.0.0-dev93): Stichprobe der Impressum-Funde, Kosten je geprüftem Kontakt, Leistungsbericht und Verbesserung (R5.5).

Abnahme laut Arbeitsplan: Kennzahl mit Zähler und Nenner; R5.5 mit Nachweis „Baseline → Verbesserung“. Dazu: Stichprobe ohne
gesperrte Firmen, ohne gespeicherte Namen, Fristen und Sperren erreichen sie. Alle Abrufe laufen gegen die Attrappe aus dem
AP07-Test – kein Test verbindet sich nach außen. Alle Firmen, Personen und Domains sind erfunden (.example).
"""
import contextlib
import datetime as dt
import json
import random
import sqlite3
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'tools'))

from test_ap07_impressum_breite import NAMES, Base, domain  # noqa: E402

from sales_tool import candidates, imprint_batch as ib, impressum_stichprobe as st  # noqa: E402
from sales_tool.company_data import add_suppression  # noqa: E402
from sales_tool.model import connect  # noqa: E402
from sales_tool.research import evidence  # noqa: E402
from sales_tool.server import SCHEMA_VERSION, prepare_database  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


class CostBase(Base):
    N = 120

    def wide(self, crm_every=4, **data):
        """Breitenlauf über N Domains; jede crm_every-te gehört zu einer CRM-Firma (deren Personen werden Kandidaten)."""
        with self.conn() as conn:
            add_suppression(conn, 'register', ('Amtsgericht Stuttgart', 'HRB 999999'), 'Widerspruch (Test)')  # Domain 42: Sperre nach dem Abruf
            if crm_every:
                conn.executemany("INSERT INTO leads(company, website, stage, contact_route) VALUES (?,?,'recherche','unbekannt')",
                                 [(f'Fiktiv Nummer{i} GmbH', 'https://' + domain(i)) for i in range(0, self.N, crm_every)])
                conn.commit()
            run = ib.create_wide_run(conn, {'quelle': 'liste', 'domains': '\n'.join(domain(i) for i in range(self.N)), 'parallel': 2, **data},
                                     self.db, start=False)
        self.go(run['id'])
        return run['id']


class KennzahlTests(CostBase):
    def test_cost_per_checked_contact_has_numerator_and_denominator(self):
        self.wide()
        with self.conn() as conn:
            rows = conn.execute('SELECT pages, bytes, wall_ms, cpu_ms FROM batch_items').fetchall()
            self.assertTrue(all(r['pages'] in (1, 2) and r['bytes'] > 0 and r['wall_ms'] >= 0 and r['cpu_ms'] >= 0 for r in rows))
            k = st.kennzahl(conn)
            self.assertEqual(k['zaehler']['domains'], self.N)
            self.assertEqual(k['zaehler']['abrufe'], sum(r['pages'] for r in rows))
            self.assertEqual(k['nenner']['gepruefte_kontakte'], 0)  # gefunden ist nicht geprüft
            self.assertIsNone(k['je_kontakt'])
            self.assertIn('Noch kein geprüfter Kontakt', k['hinweis'])
            ids = [r[0] for r in conn.execute("SELECT id FROM contact_candidates WHERE status='kandidat' ORDER BY id")]
            self.assertEqual(len(ids), self.N // 4)  # je CRM-Firma (jede vierte Domain) ein Geschäftsführer als Kandidat
            for cid in ids[:10]:
                candidates.review(conn, cid, 'accept')
            candidates.review(conn, ids[10], 'reject')  # verworfen zählt nicht
            conn.commit()
            k = st.kennzahl(conn)
            self.assertEqual(k['nenner'], {'gepruefte_kontakte': 10, 'uebernommene_kandidaten': 10, 'in_stichprobe_bestaetigt': 0})
            self.assertEqual(k['je_kontakt']['abrufe'], round(k['zaehler']['abrufe'] / 10, 2))
            self.assertEqual(k['je_kontakt']['domains'], round(self.N / 10, 2))
            self.assertIsNotNone(k['je_domain']['laufzeit_ms']['p95'])
            # Frist abgelaufen: Kandidaten weg, der Zähler bleibt (er enthält keine Personendaten)
            candidates.purge_expired(conn, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=800))
            conn.commit()
            self.assertEqual(st.kennzahl(conn)['nenner']['uebernommene_kandidaten'], 10)

    def test_contacts_confirmed_in_sample_count_once(self):
        self.wide(crm_every=4)
        with self.conn() as conn:
            s = st.draw(conn, {'art': 'personen', 'groesse': 20}, rng=random.Random(3))
            for it in s['items']:
                st.mark(conn, it['id'], {'verdict': 'richtig', 'seconds': 9})
            rows = conn.execute('SELECT candidate_id FROM impressum_stichprobe_items').fetchall()
            from_items = sum(1 for r in rows if r['candidate_id'] is None)
            k = st.kennzahl(conn)
            self.assertEqual(k['nenner']['in_stichprobe_bestaetigt'], from_items)  # Kandidaten zählen erst mit der Übernahme
            self.assertEqual(k['je_kontakt']['pruefzeit_s'], 9.0)


class SampleTests(CostBase):
    def test_sample_draws_findings_but_never_locked_firms_and_stores_no_names(self):
        self.wide()
        with self.conn() as conn:
            add_suppression(conn, 'domain', domain(5), 'Widerspruch (Test)')
            conn.execute("UPDATE leads SET permission='nicht_kontaktieren' WHERE website=?", ('https://' + domain(8),))
            conn.commit()
            seen = set()
            for seed in range(4):
                for art in ('personen', 'werte'):
                    v = st.draw(conn, {'art': art, 'groesse': 100}, rng=random.Random(seed))
                    self.assertTrue(all(i['available'] for i in v['items']))
                    seen |= {i['company'] for i in v['items']}
            self.assertNotIn(domain(5), seen)
            self.assertNotIn('Fiktiv Nummer8 GmbH', seen)
            self.assertNotIn(domain(42), seen)  # nach dem Abruf gesperrt
            dump = '\n'.join(' '.join(str(x) for x in r) for r in conn.execute('SELECT * FROM impressum_stichprobe_items'))
            self.assertFalse(any(n in dump for n in NAMES), 'Stichprobe darf keine Namen speichern')
            v = st.draw(conn, {'art': 'werte', 'groesse': 20}, rng=random.Random(9))
            for i in v['items']:
                self.assertIn(i['label'], st.FIELDS.values())
                self.assertTrue(evidence.found_in(i['value'], i['excerpt'], 'register_number' if i['label'] == 'Registernummer' else ''))

    def test_verdicts_give_precision_with_range_and_review_time(self):
        self.wide()
        with self.conn() as conn:
            v = st.draw(conn, {'art': 'werte', 'groesse': 20}, rng=random.Random(1))
            ids = [i['id'] for i in v['items']]
            for n, iid in enumerate(ids[:15]):
                st.mark(conn, iid, {'verdict': 'falsch' if n < 3 else 'richtig', 'seconds': 10 + n})
            st.mark(conn, ids[15], {'verdict': 'unklar', 'seconds': 99999})
            m = st.view(conn, v['id'])['metrics']
            self.assertEqual((m['richtig'], m['falsch'], m['unklar'], m['offen']), (12, 3, 1, 4))
            self.assertEqual(m['praezision']['value'], 0.8)
            self.assertEqual(m['praezision']['ci95'], evidence_wilson(12, 15))
            self.assertIn('Kleine Basis', m['hinweis'])
            self.assertEqual(conn.execute('SELECT seconds FROM impressum_stichprobe_items WHERE id=?', (ids[15],)).fetchone()[0], 3600)
            st.mark(conn, ids[0], {'verdict': ''})  # Urteil zurücknehmen
            self.assertEqual(st.view(conn, v['id'])['metrics']['falsch'], 2)
            for bad in ({'verdict': 'vielleicht'}, {'verdict': 'richtig', 'seconds': -1}, {'name': 'x'}):
                with self.assertRaises(ValueError):
                    st.mark(conn, ids[1], bad)
            with self.assertRaises(ValueError):
                st.draw(conn, {'art': 'werte', 'groesse': 33})

    def test_lock_and_deadline_reach_the_sample(self):
        self.wide(crm_every=0)  # nur Domains ohne CRM-Firma: Personen mit Löschfrist am Eintrag
        with self.conn() as conn:
            v = st.draw(conn, {'art': 'personen', 'groesse': 20}, rng=random.Random(2))
            first = v['items'][0]
            add_suppression(conn, 'domain', first['company'], 'Widerspruch (Test)')
            conn.commit()
            row = st.view(conn, v['id'])['items'][0]
            self.assertFalse(row['available'])
            self.assertNotIn('value', row)
            with self.assertRaises(ValueError):
                st.mark(conn, first['id'], {'verdict': 'richtig'})
            candidates.purge_expired(conn, dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=800))
            conn.commit()
            items = st.view(conn, v['id'])['items']
            self.assertFalse(any(i['available'] for i in items), 'nach Ablauf der Frist ist keine Person mehr sichtbar')

    def test_too_few_findings_is_an_error_not_an_empty_sample(self):
        with self.conn() as conn:
            with self.assertRaises(ValueError):
                st.draw(conn, {'art': 'personen', 'groesse': 20})
            self.assertEqual(conn.execute('SELECT COUNT(*) FROM impressum_stichproben').fetchone()[0], 0)

    def test_benchmark_reads_sample_and_kennzahl(self):
        import research_benchmark as rb
        self.wide()
        with self.conn() as conn:
            v = st.draw(conn, {'art': 'werte', 'groesse': 20}, rng=random.Random(5))
            for i in v['items'][:6]:
                st.mark(conn, i['id'], {'verdict': 'richtig', 'seconds': 4})
        rep = rb.sample_report(self.db)
        self.assertEqual(rep['praezision']['werte']['praezision']['k'], 6)
        self.assertEqual(rep['kennzahl']['zaehler']['domains'], self.N)
        md = rb.sample_markdown(rep)
        self.assertIn('| werte | 6 | 6 | 100.0% |', md)
        self.assertFalse(any(n in md for n in NAMES))
        out = Path(self.tmp.name) / 'stichprobe.json'
        self.assertEqual(rb.main(['stichprobe', '--db', str(self.db), '--out', str(out)]), 0)
        self.assertEqual(json.loads(out.read_text(encoding='utf-8'))['kennzahl']['zaehler']['domains'], self.N)


def evidence_wilson(k, n):
    from sales_tool.research.benchmark import wilson
    return wilson(k, n)


class ImprovementTests(unittest.TestCase):
    """R5.5: Baseline → Verbesserung ist festgehalten und die Verbesserung ändert keine Ergebnisse."""

    def test_baseline_and_improvement_documented(self):
        for name in ('ap08-kontaktkosten.json', 'ap08-kontaktkosten-parallel2.json'):
            d = json.loads((ROOT / 'docs' / 'bench' / name).read_text(encoding='utf-8'))
            self.assertIn('dev92', d['baseline']['label'])
            self.assertIn('dev93', d['messung']['label'])
            v = d['vergleich']
            self.assertLess(v['Prozess-CPU']['faktor'], 0.5)
            self.assertEqual(v['Netzabrufe']['faktor'], 1.0)  # nicht weniger abgerufen, sondern weniger Aufwand je Abruf
            self.assertEqual(v['Geprüfte Kontakte']['faktor'], 1.0)  # gleiche Ergebnisse
            self.assertEqual(d['messung']['kennzahl']['nenner']['gepruefte_kontakte'], d['messung']['gepruefte_kontakte'])
            h = d['hochrechnung']
            self.assertEqual(h['domains'], 300_000)
            self.assertFalse(h['annahme_d2']['erreichbar_mit_einstellung'])
            self.assertIn('nicht hochrechenbar', h['kontakte'])

    def test_cached_normalisation_gives_same_verdicts(self):
        text = 'Impressum\nFiktiv Probe GmbH\nRegisternummer: HRB 712345\nGeschäftsführer: Lea Nordmann'
        fields = {'legal_name': {'value': 'Fiktiv Probe GmbH', 'excerpt': 'Fiktiv Probe GmbH'},
                  'register_number': {'value': 'HRB712345'}, 'city': {'value': 'Erfundenstadt'}}
        for _ in range(3):  # wiederholt gegen denselben Text: Zwischenspeicher darf nichts verfälschen
            checked, rejected = evidence.validate_fields(fields, text, 'https://probe.example/impressum')
            self.assertEqual(rejected, ['city'])
            self.assertTrue(checked['legal_name'] and checked['register_number'])
        self.assertFalse(evidence.found_in('Fiktiv Probe GmbH', 'Andere Firma GmbH'))

    def test_projection_against_plan_assumptions(self):
        import bench_kontaktkosten as bk
        m = {'domains': 100, 'netzabrufe': 200, 'je_domain': {'prozess_cpu_ms': 2.0}}
        h = bk.projection(m)
        self.assertEqual(h['kalendertage_je_tagesbudget'], {'200': 3000, '1000': 600, '5000': 120})
        self.assertEqual(h['annahme_d2']['noetiges_tagesbudget_seiten'], 21429)
        plan = json.loads((ROOT / 'docs' / 'plan' / 'open_intelligence.json').read_text(encoding='utf-8'))
        d2 = next(p for p in plan['arbeitsplan']['datenbasis']['phasen'] if p['id'] == 'D2')
        self.assertEqual(d2['wochen'], bk.ANNAHMEN['d2_fenster'])  # Annahme stammt aus dem Plan


class MigrationTests(unittest.TestCase):
    def test_schema_55_gets_cost_columns_and_sample_tables(self):
        import tempfile
        from tmpclean import cleanup_tmp
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        try:
            db = Path(tmp.name) / 'alt.sqlite3'
            prepare_database(db)
            with contextlib.closing(sqlite3.connect(db)) as c, c:
                c.execute('DROP TABLE impressum_stichprobe_items')
                c.execute('DROP TABLE impressum_stichproben')
                c.execute('DROP INDEX IF EXISTS idx_batch_items_candrun')
                for col in ('pages', 'bytes', 'wall_ms', 'cpu_ms', 'candidate_run_id', 'contacts_confirmed'):
                    c.execute(f'ALTER TABLE batch_items DROP COLUMN {col}')
                c.execute('PRAGMA user_version = 55')
            prepare_database(db)
            with contextlib.closing(connect(db)) as c:
                self.assertEqual(c.execute('PRAGMA user_version').fetchone()[0], SCHEMA_VERSION)
                self.assertGreaterEqual(SCHEMA_VERSION, 56)
                cols = {r[1] for r in c.execute('PRAGMA table_info(batch_items)')}
                self.assertTrue({'pages', 'bytes', 'wall_ms', 'cpu_ms', 'candidate_run_id', 'contacts_confirmed'} <= cols)
                self.assertEqual(st.kennzahl(c)['zaehler']['domains'], 0)
        finally:
            cleanup_tmp(tmp)


if __name__ == '__main__':
    unittest.main()
