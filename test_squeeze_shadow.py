"""Sombra do squeeze — detecção, amostragem com semente, registro, kill-switch, impacto
ZERO na decisão, e o replay do auditor (frequência realizada × política)."""
import copy
import json
import os
import tempfile
import unittest

import squeeze_shadow as ss
import squeeze_shadow_audit as ssa


def _advice(**over):
    base = dict(status='ADVICE', recommended='three_bet', validated=True, node_id='n1',
                mix=[dict(action='three_bet', frequency=0.6),
                     dict(action='call', frequency=0.1),
                     dict(action='fold', frequency=0.3)],
                caveats=['SQUEEZE_VALOR_PURO'])
    base.update(over)
    return base


def _table(stack=40.0, to_call=3.0, pot=7.0):
    return dict(positions={'hero': 'BTN', 's1': 'CO', 's2': 'SB'},
                seats={'hero': {'stack_bb': stack}},
                to_call={'to_call_bb': to_call}, pot={'pot_bb': pot})


SQ_SPOT = dict(spot='vs_open', opener='CO', callers=1)


class DetectTests(unittest.TestCase):
    def test_vs_open_with_caller_is_squeeze(self):
        self.assertTrue(ss.is_squeeze_spot(dict(spot='vs_open', opener='CO', callers=1)))

    def test_vs_open_no_caller_not_squeeze(self):
        self.assertFalse(ss.is_squeeze_spot(dict(spot='vs_open', opener='CO', callers=0)))

    def test_first_in_not_squeeze(self):
        self.assertFalse(ss.is_squeeze_spot(dict(spot='first_in', limpers=2)))

    def test_vs_open_shove_with_caller_is_squeeze(self):
        self.assertTrue(ss.is_squeeze_spot(dict(spot='vs_open_shove', opener='HJ', callers=2)))

    def test_junk_spot(self):
        self.assertFalse(ss.is_squeeze_spot(None))
        self.assertFalse(ss.is_squeeze_spot({}))


class MixTests(unittest.TestCase):
    def test_normalize_sums_to_one(self):
        norm = ss._normalize_mix([dict(action='a', frequency=2), dict(action='b', frequency=2)])
        self.assertAlmostEqual(sum(i['frequency'] for i in norm), 1.0)
        self.assertAlmostEqual(norm[0]['frequency'], 0.5)

    def test_accepts_freq_key(self):
        norm = ss._normalize_mix([dict(action='a', freq=1.0)])
        self.assertEqual(norm, [dict(action='a', frequency=1.0)])

    def test_zero_sum_is_empty(self):
        self.assertEqual(ss._normalize_mix([dict(action='a', frequency=0.0)]), [])

    def test_ignores_malformed(self):
        norm = ss._normalize_mix([dict(action='a', frequency=1.0), 'x', dict(frequency=1.0),
                                  dict(action='b', frequency='nan_text')])
        self.assertEqual(norm, [dict(action='a', frequency=1.0)])


class SampleTests(unittest.TestCase):
    def test_deterministic(self):
        mix = _advice()['mix']
        a = ss.sample_action(mix, 12345)
        b = ss.sample_action(mix, 12345)
        self.assertEqual(a, b)

    def test_empty_mix_none(self):
        self.assertIsNone(ss.sample_action([], 1))

    def test_distribution_is_honored(self):
        # mistura ~60/40; sobre muitas sementes a realizada aproxima a política.
        mix = [dict(action='x', frequency=0.6), dict(action='y', frequency=0.4)]
        n = 4000
        xs = sum(ss.sample_action(mix, s) == 'x' for s in range(n))
        self.assertAlmostEqual(xs / n, 0.6, delta=0.03)


class RecordTests(unittest.TestCase):
    def test_none_when_not_squeeze(self):
        self.assertIsNone(ss.build_record(_advice(), spot=dict(spot='first_in'),
                                          table_state=_table(), hero_cards=['Ah', 'Kh']))

    def test_none_when_abstain(self):
        self.assertIsNone(ss.build_record(_advice(status='ABSTAIN'), spot=SQ_SPOT,
                                          table_state=_table(), hero_cards=['Ah', 'Kh']))

    def test_none_when_empty_mix(self):
        self.assertIsNone(ss.build_record(_advice(mix=[]), spot=SQ_SPOT,
                                          table_state=_table(), hero_cards=['Ah', 'Kh']))

    def test_record_shape(self):
        rec = ss.build_record(_advice(), spot=SQ_SPOT, table_state=_table(),
                              hero_cards=['Ah', 'Kh'], mode='chip_ev', stage='mid')
        self.assertEqual(rec['kind'], 'squeeze_shadow')
        self.assertEqual(rec['hero_cards'], 'AhKh')
        self.assertEqual(rec['hero_pos'], 'BTN')
        self.assertEqual(rec['stack_bb'], 40.0)
        self.assertEqual(rec['spot'], 'vs_open')
        self.assertEqual(rec['callers'], 1)
        self.assertEqual(rec['squeeze_kind'], 'valor_puro')
        self.assertIn(rec['sampled_action'], ('three_bet', 'call', 'fold'))
        self.assertAlmostEqual(sum(i['frequency'] for i in rec['policy']), 1.0)
        self.assertIsInstance(rec['seed'], int)

    def test_seed_argument_wins(self):
        rec = ss.build_record(_advice(), spot=SQ_SPOT, table_state=_table(),
                              hero_cards=['Ah', 'Kh'], seed=777)
        self.assertEqual(rec['seed'], 777)
        self.assertEqual(rec['sampled_action'], ss.sample_action(_advice()['mix'], 777))

    def test_seed_env_override(self):
        os.environ['NVT_SQUEEZE_SEED'] = '999'
        try:
            rec = ss.build_record(_advice(), spot=SQ_SPOT, table_state=_table(),
                                  hero_cards=['Ah', 'Kh'])
            self.assertEqual(rec['seed'], 999)
        finally:
            del os.environ['NVT_SQUEEZE_SEED']

    def test_overlays_captured(self):
        adv = _advice(exploit=dict(base='call', to='three_bet', reason='THREEBET_BLUFF_VS_FOLD3BET'),
                      caveats=['SQUEEZE_VALOR_PURO', 'EXPLOIT_PREFLOP_THREEBET_BLUFF_VS_FOLD3BET'])
        rec = ss.build_record(adv, spot=SQ_SPOT, table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertEqual(rec['overlays']['exploit']['to'], 'three_bet')
        self.assertIn('EXPLOIT_PREFLOP_THREEBET_BLUFF_VS_FOLD3BET', rec['overlays']['caveats'])


class ZeroImpactTests(unittest.TestCase):
    def test_result_not_mutated(self):
        adv = _advice()
        snap = copy.deepcopy(adv)
        with tempfile.TemporaryDirectory() as d:
            ss.log_decision(adv, spot=SQ_SPOT, table_state=_table(), hero_cards=['Ah', 'Kh'],
                            path=os.path.join(d, 'sq.jsonl'))
        self.assertEqual(adv, snap)   # a sombra NÃO toca no result

    def test_never_raises_on_garbage(self):
        # Entradas malformadas não podem derrubar a decisão viva.
        self.assertIsNone(ss.log_decision('not a dict', spot=SQ_SPOT))
        self.assertIsNone(ss.log_decision(_advice(), spot='not a dict'))
        self.assertIsNone(ss.log_decision(None, spot=None))


class LogTests(unittest.TestCase):
    def test_writes_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'sq.jsonl')
            rec = ss.log_decision(_advice(), spot=SQ_SPOT, table_state=_table(),
                                  hero_cards=['Ah', 'Kh'], path=p)
            self.assertIsNotNone(rec)
            with open(p, encoding='utf-8') as fh:
                rows = [json.loads(l) for l in fh if l.strip()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['kind'], 'squeeze_shadow')

    def test_kill_switch_off(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'sq.jsonl')
            out = ss.log_decision(_advice(), spot=SQ_SPOT, table_state=_table(),
                                  hero_cards=['Ah', 'Kh'], path=p, env={'NVT_SQUEEZE_SHADOW': 'off'})
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_non_squeeze_not_logged(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'sq.jsonl')
            out = ss.log_decision(_advice(), spot=dict(spot='first_in'), table_state=_table(),
                                  hero_cards=['Ah', 'Kh'], path=p)
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class AuditTests(unittest.TestCase):
    def _make_log(self, d):
        p = os.path.join(d, 'sq.jsonl')
        # 500 spots da mesma política 60/40 (valor_puro), sementes variadas -> realizada ~ política.
        mix = [dict(action='three_bet', frequency=0.6), dict(action='fold', frequency=0.4)]
        for s in range(500):
            ss.log_decision(_advice(mix=copy.deepcopy(mix), recommended='three_bet'),
                            spot=SQ_SPOT, table_state=_table(),
                            hero_cards=['A%d' % (s % 9 + 2), 'Kh'], path=p, seed=s)
        return p

    def test_realized_matches_policy(self):
        with tempfile.TemporaryDirectory() as d:
            res = ssa.audit(self._make_log(d))
            self.assertEqual(res['coverage']['n_spots'], 500)
            pa = res['overall']['per_action']
            self.assertAlmostEqual(pa['three_bet']['policy_freq'], 0.6, delta=0.01)
            self.assertAlmostEqual(pa['three_bet']['realized_freq'], 0.6, delta=0.06)
            self.assertLess(res['overall']['l1_distance'], 0.2)

    def test_report_renders(self):
        with tempfile.TemporaryDirectory() as d:
            txt = ssa.format_report(ssa.audit(self._make_log(d)))
            self.assertIn('SOMBRA DO SQUEEZE', txt)
            self.assertIn('COBERTURA', txt)
            self.assertIn('valor_puro', txt)

    def test_empty_log_report(self):
        with tempfile.TemporaryDirectory() as d:
            txt = ssa.format_report(ssa.audit(os.path.join(d, 'none.jsonl')))
            self.assertIn('sem spots logados', txt)


class AbstentionTests(unittest.TestCase):
    def test_reason_status(self):
        rec = ss.build_abstention(_advice(status='ABSTAIN'), spot=SQ_SPOT,
                                  table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertEqual(rec['kind'], 'abstention')
        self.assertEqual(rec['reason'], 'status=ABSTAIN')
        self.assertEqual(rec['motor'], 'squeeze')
        self.assertEqual(rec['spot'], 'vs_open')
        self.assertEqual(rec['hero_pos'], 'BTN')

    def test_reason_recommended_none(self):
        rec = ss.build_abstention(_advice(recommended=None), spot=SQ_SPOT,
                                  table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertEqual(rec['reason'], 'recommended=None')

    def test_reason_sem_mix(self):
        rec = ss.build_abstention(_advice(mix=[]), spot=SQ_SPOT,
                                  table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertEqual(rec['reason'], 'sem_mix_amostravel')

    def test_none_when_not_squeeze(self):
        self.assertIsNone(ss.build_abstention(_advice(status='ABSTAIN'),
                                              spot=dict(spot='first_in')))

    def test_none_when_has_policy(self):
        # ADVICE com mix amostrável NÃO é abstenção.
        self.assertIsNone(ss.build_abstention(_advice(), spot=SQ_SPOT,
                                              table_state=_table(), hero_cards=['Ah', 'Kh']))

    def test_log_writes_abstention_on_squeeze(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'sq.jsonl')
            rec = ss.log_decision(_advice(status='ABSTAIN'), spot=SQ_SPOT,
                                  table_state=_table(), hero_cards=['Ah', 'Kh'], path=p)
            self.assertEqual(rec['kind'], 'abstention')
            with open(p, encoding='utf-8') as fh:
                rows = [json.loads(l) for l in fh if l.strip()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['reason'], 'status=ABSTAIN')

    def test_abstention_not_logged_off_family(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'sq.jsonl')
            out = ss.log_decision(_advice(status='ABSTAIN'), spot=dict(spot='first_in'),
                                  table_state=_table(), hero_cards=['Ah', 'Kh'], path=p)
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_abstention_does_not_mutate_result(self):
        adv = _advice(status='ABSTAIN')
        snap = copy.deepcopy(adv)
        with tempfile.TemporaryDirectory() as d:
            ss.log_decision(adv, spot=SQ_SPOT, table_state=_table(), hero_cards=['Ah', 'Kh'],
                            path=os.path.join(d, 'sq.jsonl'))
        self.assertEqual(adv, snap)

    def test_audit_separates_abstentions(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'sq.jsonl')
            # 3 políticas + 2 abstenções (motivos distintos) no MESMO log.
            for s in range(3):
                ss.log_decision(_advice(), spot=SQ_SPOT, table_state=_table(),
                                hero_cards=['A%d' % s, 'Kh'], path=p, seed=s)
            ss.log_decision(_advice(status='ABSTAIN'), spot=SQ_SPOT, table_state=_table(),
                            hero_cards=['Qh', 'Qd'], path=p)
            ss.log_decision(_advice(mix=[]), spot=SQ_SPOT, table_state=_table(),
                            hero_cards=['Jh', 'Jd'], path=p)
            res = ssa.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 3)         # política NÃO poluída
            self.assertEqual(res['abstentions']['n'], 2)
            self.assertEqual(res['abstentions']['by_reason']['status=ABSTAIN'], 1)
            self.assertEqual(res['abstentions']['by_reason']['sem_mix_amostravel'], 1)
            txt = ssa.format_report(res)
            self.assertIn('ABSTENÇÕES', txt)


if __name__ == '__main__':
    unittest.main()
