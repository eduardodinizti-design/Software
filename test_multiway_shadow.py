"""Sombra MULTIWAY — detecção (n_opp>=2), massa pontual (degeneração nomeada), fail-closed
contado, e a PROVA DE INVARIÂNCIA: advise_postflop idêntico com e sem o sidecar."""
import copy
import json
import os
import tempfile
import unittest

import multiway_shadow as mw
import multiway_shadow_audit as mwa
import postflop_advisor as pa


def _res(rec='bet', street='FLOP', **over):
    base = dict(status='ADVICE', recommended=rec, street=street, board_texture='dry',
                made='top_pair', category='value', caveats=['MULTIWAY_PENALTY_3WAY'])
    base.update(over)
    return base


def _tbl(stack=40.0, opps=2):
    seats = {'hero': {'stack_bb': stack}}
    for i in range(opps):
        seats['v%d' % i] = {'stack_bb': 40.0, 'in_hand': True}
    return dict(seats=seats, positions={'hero': 'BTN'},
                pot={'pot_bb': 10.0}, to_call={'to_call_bb': 0.0})


class DetectTests(unittest.TestCase):
    def test_multiway_true_two_opps(self):
        self.assertTrue(mw.is_multiway(2))
        self.assertTrue(mw.is_multiway(3))

    def test_not_multiway_hu(self):
        self.assertFalse(mw.is_multiway(1))
        self.assertFalse(mw.is_multiway(0))
        self.assertFalse(mw.is_multiway(None))


class RecordTests(unittest.TestCase):
    def test_none_when_hu(self):
        self.assertIsNone(mw.build_record(_res(), n_opp=1))

    def test_none_when_abstain(self):
        self.assertIsNone(mw.build_record(_res(status='ABSTAIN'), n_opp=3))

    def test_record_fields(self):
        r = mw.build_record(_res('bet'), n_opp=2, table_state=_tbl(), hero=['As', 'Kd'],
                            board=['Ah', '7d', '2c'])
        self.assertEqual(r['n_opp'], 2)
        self.assertEqual(r['n_players'], 3)
        self.assertEqual(r['recommended'], 'bet')
        self.assertEqual(r['kind'], 'multiway_shadow')

    def test_policy_is_degenerate_point_mass(self):
        r = mw.build_record(_res('bet'), n_opp=3, hero=['As', 'Kd'], board=['Ah', '7d', '2c'])
        self.assertTrue(r['policy_degenerate'])
        self.assertEqual(r['policy'], [{'action': 'bet', 'frequency': 1.0}])
        self.assertEqual(r['sampled_action'], 'bet')

    def test_overlays_captured(self):
        r = mw.build_record(_res(caveats=['MULTIWAY_PENALTY', 'NEUTRO', 'BLUFF_BLOCKED']),
                            n_opp=2, hero=['As', 'Kd'], board=['Ah', '7d', '2c'])
        self.assertIn('MULTIWAY_PENALTY', r['overlays'])
        self.assertIn('BLUFF_BLOCKED', r['overlays'])
        self.assertNotIn('NEUTRO', r['overlays'])


class FailClosedTests(unittest.TestCase):
    def test_never_raises_and_counts(self):
        mw.reset_exception_count()
        bad = '\x00/impossible/multiway.jsonl'
        out = mw.log_decision(_res(), n_opp=2, hero=['As', 'Kd'], board=['Ah', '7d', '2c'], path=bad)
        self.assertIsNone(out)
        self.assertGreaterEqual(mw.exception_count(), 1)

    def test_garbage_no_raise(self):
        self.assertIsNone(mw.log_decision('x', n_opp=2))
        self.assertIsNone(mw.log_decision(None, n_opp=None))

    def test_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'm.jsonl')
            out = mw.log_decision(_res(), n_opp=2, hero=['As', 'Kd'], board=['Ah', '7d', '2c'],
                                  path=p, env={'NVT_MULTIWAY_SHADOW': 'off'})
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class LogAndAuditTests(unittest.TestCase):
    def test_writes_and_audits(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'm.jsonl')
            for n, rec in ((2, 'bet'), (3, 'check'), (2, 'bet')):
                mw.log_decision(_res(rec), n_opp=n, table_state=_tbl(opps=n), hero=['As', 'Kd'],
                                board=['Ah', '7d', '2c'], path=p)
            rows = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
            self.assertEqual(len(rows), 3)
            res = mwa.audit(p)
            self.assertEqual(res['n_spots'], 3)
            self.assertIn(2, res['by_n_opp'])
            txt = mwa.format_report(res)
            self.assertIn('MULTIWAY', txt)
            self.assertIn('massa pontual', txt)


class AbstentionTests(unittest.TestCase):
    """Camille 14/12: abstenção do motor logada com MOTIVO (mapa de cobertura),
    SEPARADA da política, só quando o spot É multiway (n_opp>=2)."""

    def test_abstention_status_not_advice(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'm.jsonl')
            out = mw.log_decision(_res(status='ABSTAIN', recommended=None), n_opp=2,
                                  table_state=_tbl(), hero=['As', 'Ks'], board=['Kd', '7s', '2h'],
                                  aggressor='hero', path=p)
            self.assertIsNotNone(out)
            self.assertEqual(out['event'], 'abstention')
            self.assertEqual(out['reason'], 'status=ABSTAIN')
            self.assertEqual(out['n_opp'], 2)
            res = mwa.audit(p)
            self.assertEqual(res['n_spots'], 0)                 # não conta como decisão
            self.assertEqual(res['abstention']['n'], 1)
            self.assertIn('status=ABSTAIN', res['abstention']['by_reason'])
            self.assertIn('ABSTENÇÕES', mwa.format_report(res))

    def test_abstention_recommended_none(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'm.jsonl')
            out = mw.log_decision(_res(recommended=None), n_opp=3, table_state=_tbl(opps=3),
                                  hero=['As', 'Ks'], board=['Kd', '7s', '2h'], aggressor='hero', path=p)
            self.assertEqual(out['event'], 'abstention')
            self.assertEqual(out['reason'], 'recommended=None')

    def test_not_logged_when_not_multiway(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'm.jsonl')
            out = mw.log_decision(_res(status='ABSTAIN', recommended=None), n_opp=1,  # HU: fora
                                  table_state=_tbl(opps=1), hero=['As', 'Ks'], board=['Kd', '7s', '2h'],
                                  aggressor='hero', path=p)
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class ZeroImpactInvarianceTests(unittest.TestCase):
    """PROVA DE INVARIÂNCIA: a decisão viva é IDÊNTICA com e sem o sidecar."""

    SPOTS = [
        (dict(seats={'hero': {'stack_bb': 40.0}, 'v0': {'stack_bb': 40.0, 'in_hand': True},
                     'v1': {'stack_bb': 40.0, 'in_hand': True}},
              positions={'hero': 'BTN'}, pot={'pot_bb': 10.0}, to_call={'to_call_bb': 0.0}),
         ['As', 'Kd'], ['Ah', '7d', '2c'], dict(aggressor='hero', street='FLOP')),
        (dict(seats={'hero': {'stack_bb': 30.0}, 'v0': {'stack_bb': 30.0, 'in_hand': True},
                     'v1': {'stack_bb': 30.0, 'in_hand': True}},
              positions={'hero': 'BB'}, pot={'pot_bb': 14.0}, to_call={'to_call_bb': 5.0}),
         ['Qs', 'Qd'], ['Ah', '7d', '2c', '9s'], dict(aggressor='CO', street='TURN')),
    ]

    def test_log_does_not_mutate_result(self):
        r = _res('bet')
        snap = copy.deepcopy(r)
        with tempfile.TemporaryDirectory() as d:
            mw.log_decision(r, n_opp=2, table_state=_tbl(), hero=['As', 'Kd'],
                            board=['Ah', '7d', '2c'], path=os.path.join(d, 'm.jsonl'))
        self.assertEqual(r, snap)

    def test_engine_identical_with_and_without_sidecar(self):
        had = os.environ.pop('PYTEST_CURRENT_TEST', None)
        orig = pa.multiway_shadow.log_decision
        try:
            for ts, hero, board, kw in self.SPOTS:
                pa.multiway_shadow.log_decision = lambda *a, **k: None
                ref = pa.advise_postflop(ts, hero, board, **kw)
                ref_snap = copy.deepcopy(ref)
                with tempfile.TemporaryDirectory() as d:
                    pth = os.path.join(d, 'm.jsonl')
                    pa.multiway_shadow.log_decision = (
                        lambda *a, _p=pth, **k: orig(*a, **dict(k, path=_p)))
                    withx = pa.advise_postflop(ts, hero, board, **kw)
                self.assertEqual(withx, ref_snap)
                pa.multiway_shadow.log_decision = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom'))
                boom = pa.advise_postflop(ts, hero, board, **kw)
                self.assertEqual(boom, ref_snap)
        finally:
            pa.multiway_shadow.log_decision = orig
            if had is not None:
                os.environ['PYTEST_CURRENT_TEST'] = had


if __name__ == '__main__':
    unittest.main()
