"""Sombra ICM/PKO — gatilho por modo, multiplicadores documentados (ICM encolhe commit,
bounty alarga coleta), gap de dados nomeado, impacto ZERO na decisão, e o replay do auditor
separando bounty × pressão ICM."""
import copy
import json
import os
import tempfile
import unittest

import icm_pko_shadow as ips
import icm_pko_shadow_audit as ipsa


def _advice(**over):
    base = dict(status='ADVICE', recommended='call', validated=True,
                mix=[dict(action='call', frequency=0.5),
                     dict(action='fold', frequency=0.3),
                     dict(action='all_in', frequency=0.2)])
    base.update(over)
    return base


def _table(hero_stack=20.0, villain_stack=15.0, to_call=12.0, pot=6.0, bounties=None):
    t = dict(positions={'hero': 'BTN', 's1': 'CO'},
             seats={'hero': {'stack_bb': hero_stack}, 's1': {'stack_bb': villain_stack}},
             to_call={'to_call_bb': to_call}, pot={'pot_bb': pot})
    if bounties is not None:
        t['bounties'] = bounties
    return t


SHOVE_SPOT = dict(spot='vs_open_shove', opener='CO', callers=0, allin=True)
OPEN_SPOT = dict(spot='vs_open', opener='CO', callers=0)


class TriggerTests(unittest.TestCase):
    def test_modes(self):
        self.assertTrue(ips.is_icm_pko_spot('icm'))
        self.assertTrue(ips.is_icm_pko_spot('pko'))
        self.assertTrue(ips.is_icm_pko_spot('pko_icm'))
        self.assertFalse(ips.is_icm_pko_spot('chip_ev'))

    def test_chip_ev_not_logged(self):
        rec = ips.build_record(_advice(), mode='chip_ev', stage='bubble', spot=SHOVE_SPOT,
                               table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertIsNone(rec)

    def test_abstain_not_logged(self):
        self.assertIsNone(ips.build_record(_advice(status='ABSTAIN'), mode='icm', stage='bubble',
                                           spot=SHOVE_SPOT, table_state=_table()))


class IcmFactorTests(unittest.TestCase):
    def test_icm_shrinks_commit(self):
        # Bolha, modo icm, hero coberto (villain_stack grande) -> rp>0 -> COMMIT AGREGADO
        # encolhe e o fold cresce (o invariante da restrição ICM). Usa um spot NÃO call-off
        # (open, to_call pequeno) p/ o commit encolher uniforme, sem a penalidade extra de call.
        rec = ips.build_record(_advice(), mode='icm', stage='bubble', spot=OPEN_SPOT,
                               table_state=_table(hero_stack=20.0, villain_stack=40.0,
                                                  to_call=2.5),
                               hero_cards=['Ah', 'Kh'])
        base = {i['action']: i['frequency'] for i in rec['policy_base']}
        adj = {i['action']: i['frequency'] for i in rec['policy_adjusted']}
        self.assertGreater(rec['context']['rp'], 0.0)
        self.assertFalse(rec['context']['is_calloff'])
        self.assertLess(adj['call'] + adj['all_in'], base['call'] + base['all_in'])  # commit ↓
        self.assertGreater(adj['fold'], base['fold'])      # fold cresceu (renormalização)
        self.assertTrue(any(f['origin'] == 'icm' for f in rec['factors']))

    def test_calloff_extra_penalty(self):
        # Em call-off (facing all-in), 'call' leva penalidade EXTRA sobre o commit.
        rec = ips.build_record(_advice(), mode='icm', stage='bubble', spot=SHOVE_SPOT,
                               table_state=_table(hero_stack=20.0, villain_stack=40.0,
                                                  to_call=18.0),
                               hero_cards=['Ah', 'Kh'])
        self.assertTrue(rec['context']['is_calloff'])
        icm_factors = {f['action']: f['value'] for f in rec['factors'] if f['origin'] == 'icm'}
        self.assertLess(icm_factors['call'], icm_factors['all_in'])   # call mais punido


class BountyFactorTests(unittest.TestCase):
    def test_bounty_widens_collect_when_covering(self):
        # Hero cobre (20>=15) + bounty presente -> coleta (call/all_in) alarga.
        rec = ips.build_record(_advice(), mode='pko', stage='mid', spot=SHOVE_SPOT,
                               table_state=_table(hero_stack=20.0, villain_stack=15.0,
                                                  to_call=12.0, pot=10.0),
                               hero_cards=['Ah', 'Kh'], bounty_bb=8.0)
        base = {i['action']: i['frequency'] for i in rec['policy_base']}
        adj = {i['action']: i['frequency'] for i in rec['policy_adjusted']}
        self.assertTrue(rec['context']['bounty_covers'])
        self.assertTrue(rec['context']['has_bounty'])
        self.assertGreater(adj['call'], base['call'])       # call-off alargou
        self.assertTrue(any(f['name'] == 'bounty_widen' for f in rec['factors']))

    def test_no_coverage_bounty_neutral(self):
        # Vilão cobre o hero (hero 15 < villain 40) -> bounty neutro, sem alargar.
        rec = ips.build_record(_advice(), mode='pko', stage='mid', spot=SHOVE_SPOT,
                               table_state=_table(hero_stack=15.0, villain_stack=40.0),
                               hero_cards=['Ah', 'Kh'], bounty_bb=8.0)
        self.assertFalse(rec['context']['bounty_covers'])
        self.assertFalse(rec['context']['has_bounty'])
        self.assertTrue(any(f['name'] == 'bounty_neutral' for f in rec['factors']))

    def test_bounty_data_gap_named(self):
        # Modo PKO sem bounty_bb -> data_gap nomeado 'bounty' (spec §5).
        rec = ips.build_record(_advice(), mode='pko', stage='mid', spot=SHOVE_SPOT,
                               table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertIn('bounty', rec['context']['data_gap'])


class RecordShapeTests(unittest.TestCase):
    def test_shape_and_seed(self):
        rec = ips.build_record(_advice(), mode='pko_icm', stage='ft', spot=SHOVE_SPOT,
                               table_state=_table(), hero_cards=['Ah', 'Kh'], seed=42)
        self.assertEqual(rec['kind'], 'icm_pko_shadow')
        self.assertEqual(rec['seed'], 42)
        self.assertIn(rec['sampled_action'], ('call', 'fold', 'all_in'))
        self.assertIn(rec['sampled_base'], ('call', 'fold', 'all_in'))
        self.assertAlmostEqual(sum(i['frequency'] for i in rec['policy_adjusted']), 1.0, places=4)
        self.assertAlmostEqual(sum(i['frequency'] for i in rec['policy_base']), 1.0, places=4)

    def test_seed_env_override(self):
        os.environ['NVT_ICM_PKO_SEED'] = '123'
        try:
            rec = ips.build_record(_advice(), mode='icm', stage='bubble', spot=SHOVE_SPOT,
                                   table_state=_table(), hero_cards=['Ah', 'Kh'])
            self.assertEqual(rec['seed'], 123)
        finally:
            del os.environ['NVT_ICM_PKO_SEED']


class ZeroImpactTests(unittest.TestCase):
    def test_result_not_mutated(self):
        adv = _advice()
        snap = copy.deepcopy(adv)
        with tempfile.TemporaryDirectory() as d:
            ips.log_decision(adv, mode='pko_icm', stage='ft', spot=SHOVE_SPOT,
                             table_state=_table(bounties={'s1': 5}), hero_cards=['Ah', 'Kh'],
                             bounty_bb=8.0, path=os.path.join(d, 'x.jsonl'))
        self.assertEqual(adv, snap)

    def test_never_raises_on_garbage(self):
        # Entrada malformada nunca derruba a decisão viva. (result não-dict / mode inválido ->
        # None; spot-lixo ainda loga: o gatilho ICM/PKO é por MODO, não por spot.)
        self.assertIsNone(ips.log_decision('nope', mode='icm', spot=SHOVE_SPOT))
        self.assertIsNone(ips.log_decision(_advice(), mode=None, spot=None))
        self.assertIsNone(ips.log_decision(None, mode=None, spot=None))
        with tempfile.TemporaryDirectory() as d:  # spot-lixo não crasha; loga sem campos de spot
            rec = ips.log_decision(_advice(), mode='icm', stage='bubble', spot='nope',
                                   table_state=_table(), hero_cards=['Ah', 'Kh'],
                                   path=os.path.join(d, 'x.jsonl'))
            self.assertIsNotNone(rec)
            self.assertIsNone(rec['spot'])


class LogTests(unittest.TestCase):
    def test_writes_jsonl(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.jsonl')
            rec = ips.log_decision(_advice(), mode='pko_icm', stage='ft', spot=SHOVE_SPOT,
                                   table_state=_table(), hero_cards=['Ah', 'Kh'], path=p)
            self.assertIsNotNone(rec)
            with open(p, encoding='utf-8') as fh:
                rows = [json.loads(l) for l in fh if l.strip()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['kind'], 'icm_pko_shadow')

    def test_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.jsonl')
            out = ips.log_decision(_advice(), mode='icm', stage='bubble', spot=SHOVE_SPOT,
                                   table_state=_table(), hero_cards=['Ah', 'Kh'], path=p,
                                   env={'NVT_ICM_PKO_SHADOW': 'off'})
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_chip_ev_not_written(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.jsonl')
            out = ips.log_decision(_advice(), mode='chip_ev', stage='bubble', spot=SHOVE_SPOT,
                                   table_state=_table(), hero_cards=['Ah', 'Kh'], path=p)
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class AuditTests(unittest.TestCase):
    def _make_log(self, d):
        p = os.path.join(d, 'x.jsonl')
        # 120 spots PKO-ICM com bounty (cobre) na bolha; 120 icm puro sem bounty, sem pressão.
        for s in range(120):
            ips.log_decision(_advice(), mode='pko_icm', stage='bubble', spot=SHOVE_SPOT,
                             table_state=_table(hero_stack=25.0, villain_stack=18.0, pot=10.0),
                             hero_cards=['A%d' % (s % 9 + 2), 'Kh'], bounty_bb=8.0, path=p, seed=s)
        for s in range(120):
            ips.log_decision(_advice(), mode='icm', stage='mid', spot=OPEN_SPOT,
                             table_state=_table(hero_stack=40.0, villain_stack=40.0, to_call=2.5),
                             hero_cards=['Q%d' % (s % 9 + 2), 'Jh'], path=p, seed=1000 + s)
        return p

    def test_audit_separates_cuts(self):
        with tempfile.TemporaryDirectory() as d:
            res = ipsa.audit(self._make_log(d))
            self.assertEqual(res['coverage']['n_spots'], 240)
            self.assertEqual(res['coverage']['n_with_bounty'], 120)
            self.assertEqual(res['coverage']['n_with_icm_pressure'], 120)
            # a política ajustada se realiza (L1 pequeno em amostra grande)
            self.assertLess(res['overall']['adjusted']['l1_distance'], 0.2)

    def test_report_renders(self):
        with tempfile.TemporaryDirectory() as d:
            txt = ipsa.format_report(ipsa.audit(self._make_log(d)))
            self.assertIn('SOMBRA ICM/PKO', txt)
            self.assertIn('CORTE (a) BOUNTY', txt)
            self.assertIn('CORTE (b) PRESSÃO ICM', txt)

    def test_empty_report(self):
        with tempfile.TemporaryDirectory() as d:
            txt = ipsa.format_report(ipsa.audit(os.path.join(d, 'none.jsonl')))
            self.assertIn('sem spots logados', txt)


class AbstentionTests(unittest.TestCase):
    def test_reason_status(self):
        rec = ips.build_abstention(_advice(status='ABSTAIN'), mode='icm', stage='bubble',
                                   spot=SHOVE_SPOT, table_state=_table(), hero_cards=['Ah', 'Kh'])
        self.assertEqual(rec['kind'], 'abstention')
        self.assertEqual(rec['motor'], 'icm_pko')
        self.assertEqual(rec['reason'], 'status=ABSTAIN')
        self.assertEqual(rec['mode'], 'icm')

    def test_reason_sem_mix(self):
        rec = ips.build_abstention(_advice(mix=[]), mode='pko', spot=SHOVE_SPOT)
        self.assertEqual(rec['reason'], 'sem_mix_amostravel')

    def test_none_when_chip_ev(self):
        self.assertIsNone(ips.build_abstention(_advice(status='ABSTAIN'), mode='chip_ev'))

    def test_none_when_has_policy(self):
        self.assertIsNone(ips.build_abstention(_advice(), mode='icm', spot=SHOVE_SPOT,
                                               table_state=_table()))

    def test_log_writes_abstention(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.jsonl')
            rec = ips.log_decision(_advice(status='ABSTAIN'), mode='icm', stage='bubble',
                                   spot=SHOVE_SPOT, table_state=_table(), hero_cards=['Ah', 'Kh'],
                                   path=p)
            self.assertEqual(rec['kind'], 'abstention')
            with open(p, encoding='utf-8') as fh:
                rows = [json.loads(l) for l in fh if l.strip()]
            self.assertEqual(rows[0]['reason'], 'status=ABSTAIN')

    def test_abstention_not_logged_chip_ev(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.jsonl')
            out = ips.log_decision(_advice(status='ABSTAIN'), mode='chip_ev', spot=SHOVE_SPOT,
                                   table_state=_table(), path=p)
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_abstention_does_not_mutate(self):
        adv = _advice(status='ABSTAIN')
        snap = copy.deepcopy(adv)
        with tempfile.TemporaryDirectory() as d:
            ips.log_decision(adv, mode='icm', stage='bubble', spot=SHOVE_SPOT,
                             table_state=_table(), path=os.path.join(d, 'x.jsonl'))
        self.assertEqual(adv, snap)

    def test_audit_separates_abstentions(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'x.jsonl')
            for s in range(5):
                ips.log_decision(_advice(), mode='pko_icm', stage='bubble', spot=SHOVE_SPOT,
                                 table_state=_table(hero_stack=25.0, villain_stack=18.0, pot=10.0),
                                 hero_cards=['A%d' % s, 'Kh'], bounty_bb=8.0, path=p, seed=s)
            ips.log_decision(_advice(status='ABSTAIN'), mode='icm', stage='bubble',
                             spot=SHOVE_SPOT, table_state=_table(), hero_cards=['Qh', 'Qd'], path=p)
            res = ipsa.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 5)        # política intacta
            self.assertEqual(res['abstentions']['n'], 1)
            self.assertEqual(res['abstentions']['by_reason']['status=ABSTAIN'], 1)
            self.assertIn('ABSTENÇÕES', ipsa.format_report(res))


if __name__ == '__main__':
    unittest.main()
