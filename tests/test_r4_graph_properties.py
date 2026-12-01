"""R4.2 Property-Tests für den Organisationsgraph: Zyklenfreiheit der Hierarchien und Belegpflicht unter beliebigen Folgen
von Operationen. Mit Hypothesis (Prüfwerkzeug, tools/requirements-lock-dev.txt; in der CI im Job „audit“), ohne Hypothesis
mit einem festen Zufallsgenerator der Standardbibliothek – die Eigenschaften laufen also in jeder Variante. Nur erfundene Daten."""
import os
import random
import sys
import tempfile
import unittest
from pathlib import Path

from sales_tool import org_graph as og
from sales_tool.model import connect
from sales_tool.research.roles import RULES
from sales_tool.server import prepare_database

sys.path.insert(0, str(Path(__file__).parent))
from tmpclean import cleanup_tmp  # noqa: E402

try:
    from hypothesis import HealthCheck, given, settings, strategies as st
    HAVE_HYPOTHESIS = True
except ImportError:  # Variante „basis“: nur Standardbibliothek
    HAVE_HYPOTHESIS = False
    if os.environ.get('SIGNALDESK_REQUIRE_HYPOTHESIS') == '1':  # CI-Job „audit“: Überspringen wäre ein stilles Grün
        raise

URL = 'https://beispiel.example/team'
NAMES = ('Anna Beispiel', 'Ben Muster', 'Carla Meyer', 'Dora Probe', 'Emil Fiktiv')
TITLES = tuple(sorted({label for _k, label, *_ in RULES}))
N_ORGS = 4


class World:
    """Eine Datenbank für alle Beispiele; je Beispiel eine frische Firma (Hierarchien sind je Firma bzw. je Konzern getrennt)."""

    def __init__(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = str(Path(self.tmp.name) / 'p.sqlite3')
        prepare_database(self.db)
        self.conn = connect(self.db)
        self.n = 0

    def fresh(self):
        self.n += 1
        lid = self.conn.execute('INSERT INTO leads(company, website) VALUES (?, ?)', (f'Beispiel {self.n} GmbH', f'https://b{self.n}.example')).lastrowid
        people = [('contact', self.conn.execute('INSERT INTO decision_contacts(lead_id, full_name, job_title) VALUES (?,?,?)',
                                                (lid, n, 'Leitung')).lastrowid) for n in NAMES]
        own = og.ensure_org(self.conn, f'Beispiel {self.n} GmbH', lead_id=lid)
        orgs = [('org', own)] + [('org', og.ensure_org(self.conn, f'Holding {self.n}-{i} AG')) for i in range(N_ORGS - 1)]
        return lid, people, orgs

    def close(self):
        self.conn.close()
        cleanup_tmp(self.tmp)


def apply_ops(world, ops):
    """ops: (art, a, b, belegt, Zeitraum, bestätigen). Verstöße müssen abgewiesen werden; danach gelten die Invarianten."""
    conn = world.conn
    lid, people, orgs = world.fresh()
    for kind, a, b, good, period, confirm in ops:
        if kind == 'reports_to':
            src, dst = people[a % len(people)], people[b % len(people)]
            names = (NAMES[a % len(NAMES)], NAMES[b % len(NAMES)])
            quote = f'{names[0]} berichtet an {names[1]}.' if good else f'{names[0]}, {TITLES[(a + b) % len(TITLES)]}; {names[1]}'
            ev = {'reports_to': og.manual_ref('reports_to', quote, quote, URL)}
            origin = 'manuell'
        else:
            src, dst = orgs[a % len(orgs)], orgs[b % len(orgs)]
            rec = f'StartNode {src[1]} IS_DIRECTLY_CONSOLIDATED_BY EndNode {dst[1]}'
            ev = {'parent': og.text_ref('parent', f'EndNode {dst[1]}', rec, 'https://gleif.example/rr', 'gleif-rr-v1')} if good else {}
            origin = 'gleif_rr'
        try:
            cid, _ = og.add_claim(conn, lid, kind, src, dst, evidence=ev, origin=origin, period=period)
        except og.GraphError:
            continue
        assert good, 'unbelegte Hierarchiekante wurde angenommen'
        if confirm:
            try:
                og.review(conn, cid, 'confirm')
            except og.GraphError:
                pass
        if confirm and period == 'historisch':
            try:
                og.set_period(conn, cid, 'aktuell')
            except og.GraphError:
                pass
    result = og.audit(conn, lid)
    assert result['zyklen'] == [], result
    assert result['unbelegt_bestaetigt'] == 0, result
    assert result['berichtslinie_ohne_wortlaut'] == 0, result
    for k in ('reports_to', 'direct_parent'):
        assert not og.has_cycle(og.hierarchy_edges(conn, k)), k
    return lid


def random_ops(rng, size):
    return [(rng.choice(('reports_to', 'direct_parent', 'ultimate_parent')), rng.randrange(8), rng.randrange(8), rng.random() < 0.7,
             rng.choice(og.PERIODS), rng.random() < 0.6) for _ in range(size)]


class CycleHelperTests(unittest.TestCase):
    def test_creates_cycle_matches_has_cycle(self):
        rng = random.Random(4711)
        for _ in range(400):
            nodes = list(range(rng.randint(1, 7)))
            edges = []
            for _ in range(rng.randint(0, 10)):
                a, b = rng.choice(nodes), rng.choice(nodes)
                if og.creates_cycle(edges, a, b):
                    self.assertTrue(og.has_cycle(edges + [(a, b)]))
                else:
                    edges.append((a, b))
                    self.assertFalse(og.has_cycle(edges))


class StdlibPropertyTests(unittest.TestCase):
    """Gleiche Eigenschaften ohne Hypothesis: 120 zufällige Operationsfolgen mit festem Startwert (reproduzierbar)."""

    def test_random_operation_sequences_keep_invariants(self):
        world = World()
        try:
            rng = random.Random(20261126)
            for _ in range(120):
                apply_ops(world, random_ops(rng, rng.randint(1, 14)))
        finally:
            world.close()

    def test_titles_never_prove_a_reporting_line(self):
        world = World()
        try:
            lid, people, _orgs = world.fresh()
            for title in TITLES:
                quote = f'{NAMES[0]}, {title}. {NAMES[1]}, {title}.'
                with self.assertRaises(og.GraphError, msg=title):
                    og.add_claim(world.conn, lid, 'reports_to', people[0], people[1],
                                 evidence={'reports_to': og.manual_ref('reports_to', quote, quote, URL)})
            self.assertEqual(og.derive(world.conn, lid)['created'], 0)
            self.assertFalse(world.conn.execute("SELECT 1 FROM relation_claims WHERE kind='reports_to'").fetchone())
        finally:
            world.close()


@unittest.skipUnless(HAVE_HYPOTHESIS, 'Hypothesis nicht installiert (Prüfwerkzeug) – Standardbibliotheks-Fassung oben läuft trotzdem')
class HypothesisPropertyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world = World()

    @classmethod
    def tearDownClass(cls):
        cls.world.close()

    if HAVE_HYPOTHESIS:
        OP = st.tuples(st.sampled_from(('reports_to', 'direct_parent', 'ultimate_parent')), st.integers(0, 7), st.integers(0, 7),
                       st.booleans(), st.sampled_from(og.PERIODS), st.booleans())

        @settings(max_examples=150, deadline=None, derandomize=True, suppress_health_check=[HealthCheck.too_slow])
        @given(st.lists(OP, min_size=1, max_size=16))
        def test_operation_sequences_keep_invariants(self, ops):
            apply_ops(self.world, ops)

        @settings(max_examples=150, deadline=None, derandomize=True)
        @given(st.dictionaries(st.sampled_from(('full_name', 'job_title', 'x')),
                               st.one_of(st.none(), st.just({}), st.just({'v': 2}),
                                         st.builds(lambda v: og.manual_ref('full_name', v, f'Team: {v}', URL), st.sampled_from(NAMES))),
                               max_size=3))
        def test_confirm_only_with_complete_evidence(self, refs):
            conn = self.world.conn
            lid, people, _orgs = self.world.fresh()
            import json
            cid, _ = og.add_claim(conn, lid, 'works_for', people[0], ('lead', lid), evidence={}, origin='manuell')
            conn.execute('UPDATE relation_claims SET evidence_json=? WHERE id=?', (json.dumps(refs), cid))
            ok = not og.evidence_problems('works_for', refs)
            try:
                og.review(conn, cid, 'confirm')
                confirmed = True
            except og.GraphError:
                confirmed = False
            assert confirmed == ok, (refs, confirmed)
            assert og.audit(conn, lid)['unbelegt_bestaetigt'] == 0


if __name__ == '__main__':
    unittest.main()
