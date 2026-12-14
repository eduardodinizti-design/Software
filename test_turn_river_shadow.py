"""Sombra TURN/RIVER — detecção, massa pontual (degeneração nomeada), fail-closed contado,
e a PROVA DE INVARIÂNCIA: advise_postflop idêntico com e sem o sidecar."""
import copy
import json
import os
import tempfile
import unittest

import turn_river_shadow as trs
import turn_river_shadow_audit as trsa
import postflop_advisor as pa


def _res(street='TURN', rec='bet', **over):
    base = dict(status='ADVICE', recommended=rec, street=street, board_texture='dry',
                made='top_pair', category='value', caveats=['BARREL_TURN_SCARE'])
    base.update(over)
    return base


def _tbl(stack=40.0):
    return dict(seats={'hero': {'stack_bb': stack}}, positions={'hero': 'BTN'},
                pot={'pot_bb': 8.0}, to_call={'to_call_bb': 0.0})


class DetectTests(unittest.TestCase):
    def test_turn_is_turn_river(self):
        self.assertTrue(trs.is_turn_river(_res('TURN')))

    def test_river_is_turn_river(self):
        self.assertTrue(trs.is_turn_river(_res('RIVER')))

    def test_flop_is_not(self):
        self.assertFalse(trs.is_turn_river(_res('FLOP')))

    def test_street_from_board_len(self):
        self.assertTrue(trs.is_turn_river({}, board=['As', 'Kd', '2c', '7h']))      # 4 = turn
        self.assertFalse(trs.is_turn_river({}, board=['As', 'Kd', '2c']))           # 3 = flop


class RecordTests(unittest.TestCase):
    def test_none_when_flop(self):
        self.assertIsNone(trs.build_record(_res('FLOP'), board=['As', 'Kd', '2c']))

    def test_none_when_abstain(self):
        self.assertIsNone(trs.build_record(_res(status='ABSTAIN')))

    def test_barrel_flag_with_initiative(self):
        r = trs.build_record(_res('TURN', 'bet'), table_state=_tbl(), hero=['As', 'Kd'],
                             board=['As', 'Kd', '2c', '7h'], aggressor='hero')
        self.assertTrue(r['is_barrel'])
        self.assertEqual(r['barrel_level'], 2)

    def test_not_barrel_without_initiative(self):
        r = trs.build_record(_res('RIVER', 'bet'), aggressor='CO', hero=['As', 'Kd'],
                             board=['As', 'Kd', '2c', '7h', '9d'])
        self.assertFalse(r['is_barrel'])
        self.assertEqual(r['barrel_level'], 3)

    def test_policy_is_degenerate_point_mass(self):
        r = trs.build_record(_res('TURN', 'bet'), hero=['As', 'Kd'],
                             board=['As', 'Kd', '2c', '7h'])
        self.assertTrue(r['policy_degenerate'])
        self.assertEqual(r['policy'], [{'action': 'bet', 'frequency': 1.0}])
        self.assertEqual(r['sampled_action'], 'bet')     # massa pontual: amostra == recommended

    def test_overlays_captured(self):
        r = trs.build_record(_res('TURN', caveats=['BARREL_TURN', 'ANTISPEW_FOLD', 'NEUTRO']),
                             hero=['As', 'Kd'], board=['As', 'Kd', '2c', '7h'])
        self.assertIn('BARREL_TURN', r['overlays'])
        self.assertIn('ANTISPEW_FOLD', r['overlays'])
        self.assertNotIn('NEUTRO', r['overlays'])


class FailClosedTests(unittest.TestCase):
    def test_never_raises_and_counts(self):
        trs.reset_exception_count()
        # path inválido (dir impossível) força exceção de escrita -> engolida e contada.
        bad = '\x00/impossible/turn_river.jsonl'
        out = trs.log_decision(_res('TURN'), hero=['As', 'Kd'],
                               board=['As', 'Kd', '2c', '7h'], path=bad)
        self.assertIsNone(out)
        self.assertGreaterEqual(trs.exception_count(), 1)

    def test_garbage_input_no_raise(self):
        self.assertIsNone(trs.log_decision('not a dict'))
        self.assertIsNone(trs.log_decision(None, board=None))

    def test_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            out = trs.log_decision(_res('TURN'), hero=['As', 'Kd'],
                                   board=['As', 'Kd', '2c', '7h'], path=p,
                                   env={'NVT_TURNRIVER_SHADOW': 'off'})
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class LogAndAuditTests(unittest.TestCase):
    def test_writes_and_audits(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            for st, rec in (('TURN', 'bet'), ('RIVER', 'check'), ('TURN', 'bet')):
                trs.log_decision(_res(st, rec), table_state=_tbl(), hero=['As', 'Kd'],
                                 board=['As', 'Kd', '2c', '7h'][:4 if st == 'TURN' else 4],
                                 aggressor='hero', path=p)
            rows = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
            self.assertEqual(len(rows), 3)
            res = trsa.audit(p)
            self.assertEqual(res['n_spots'], 3)
            self.assertIn('TURN', res['by_street'])
            self.assertIn('degenerate_point_mass', res)
            txt = trsa.format_report(res)
            self.assertIn('TURN/RIVER', txt)
            self.assertIn('massa pontual', txt)


class AbstentionTests(unittest.TestCase):
    """Camille 14/12: abstenção do motor logada com MOTIVO (mapa de cobertura),
    SEPARADA da política, só quando o spot É turn/river."""

    def test_abstention_status_not_advice(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            out = trs.log_decision(_res(street='RIVER', status='ABSTAIN', recommended=None),
                                   table_state=_tbl(), hero=['As', 'Ks'],
                                   board=['Kd', '7s', '2h', '9c', '3d'], aggressor='hero', path=p)
            self.assertIsNotNone(out)
            self.assertEqual(out['event'], 'abstention')
            self.assertEqual(out['reason'], 'status=ABSTAIN')
            res = trsa.audit(p)
            self.assertEqual(res['n_spots'], 0)                 # não conta como decisão
            self.assertEqual(res['abstention']['n'], 1)
            self.assertIn('status=ABSTAIN', res['abstention']['by_reason'])
            self.assertIn('ABSTENÇÕES', trsa.format_report(res))

    def test_abstention_recommended_none(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            out = trs.log_decision(_res(street='TURN', recommended=None),
                                   table_state=_tbl(), hero=['As', 'Ks'],
                                   board=['Kd', '7s', '2h', '9c'], aggressor='hero', path=p)
            self.assertEqual(out['event'], 'abstention')
            self.assertEqual(out['reason'], 'recommended=None')

    def test_not_logged_when_not_turn_river(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            out = trs.log_decision(_res(street='FLOP', status='ABSTAIN', recommended=None),
                                   table_state=_tbl(), hero=['As', 'Ks'],
                                   board=['Kd', '7s', '2h'], aggressor='hero', path=p)  # flop: fora
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class ZeroImpactInvarianceTests(unittest.TestCase):
    """PROVA DE INVARIÂNCIA: a decisão viva é IDÊNTICA com e sem o sidecar."""

    SPOTS = [
        # (table_state, hero, board, kwargs) — turn e river, com e sem iniciativa.
        (dict(seats={'hero': {'stack_bb': 40.0}}, positions={'hero': 'BTN'},
              pot={'pot_bb': 8.0}, to_call={'to_call_bb': 0.0}),
         ['As', 'Kd'], ['Ah', '7d', '2c', '9s'], dict(aggressor='hero', street='TURN')),
        (dict(seats={'hero': {'stack_bb': 30.0}}, positions={'hero': 'BB'},
              pot={'pot_bb': 12.0}, to_call={'to_call_bb': 4.0}),
         ['Qs', 'Qd'], ['Ah', '7d', '2c', '9s', '3h'], dict(aggressor='CO', street='RIVER')),
    ]

    def test_log_does_not_mutate_result(self):
        r = _res('TURN', 'bet')
        snap = copy.deepcopy(r)
        with tempfile.TemporaryDirectory() as d:
            trs.log_decision(r, table_state=_tbl(), hero=['As', 'Kd'],
                             board=['Ah', '7d', '2c', '9s'], path=os.path.join(d, 't.jsonl'))
        self.assertEqual(r, snap)

    def test_engine_identical_with_and_without_sidecar(self):
        """Roda advise_postflop COM o sidecar ativo (mesmo o que engole exceção) e SEM, e
        assevera que o resultado é byte-idêntico. Remove o guard de pytest no escopo p/ o
        hook REALMENTE disparar."""
        had = os.environ.pop('PYTEST_CURRENT_TEST', None)
        orig = pa.turn_river_shadow.log_decision
        try:
            for ts, hero, board, kw in self.SPOTS:
                # SEM sidecar: neutraliza o log.
                pa.turn_river_shadow.log_decision = lambda *a, **k: None
                ref = pa.advise_postflop(ts, hero, board, **kw)
                ref_snap = copy.deepcopy(ref)
                # COM sidecar que ESCREVE num tmp (hook real dispara).
                with tempfile.TemporaryDirectory() as d:
                    pth = os.path.join(d, 't.jsonl')
                    pa.turn_river_shadow.log_decision = (
                        lambda *a, _p=pth, **k: orig(*a, **dict(k, path=_p)))
                    withx = pa.advise_postflop(ts, hero, board, **kw)
                self.assertEqual(withx, ref_snap)        # decisão viva IDÊNTICA
                # COM sidecar que EXPLODE: fail-closed, decisão ainda idêntica.
                pa.turn_river_shadow.log_decision = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom'))
                boom = pa.advise_postflop(ts, hero, board, **kw)
                self.assertEqual(boom, ref_snap)
        finally:
            pa.turn_river_shadow.log_decision = orig
            if had is not None:
                os.environ['PYTEST_CURRENT_TEST'] = had


if __name__ == '__main__':
    unittest.main()
