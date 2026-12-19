"""Sombra do 3bet — detecção, amostragem, registro, kill-switch, INVARIÂNCIA (decisão viva
idêntica com/sem o sidecar), FAIL-CLOSED contado, e o replay do auditor."""
import copy
import json
import os
import tempfile
import unittest

import three_bet_shadow as tb
import three_bet_shadow_audit as tba


def _advice(**over):
    base = dict(status='ADVICE', recommended='call', validated=True, node_id='vs3b|BB|25',
                mix=[dict(action='call', frequency=0.5), dict(action='fold', frequency=0.3),
                     dict(action='all_in', frequency=0.2)],
                caveats=['COMMIT_BAND_VS3BET'])
    base.update(over)
    return base


def _table(stack=25.0):
    return dict(positions={'hero': 'BB', 's1': 'CO'},
                seats={'hero': {'stack_bb': stack}},
                to_call={'to_call_bb': 7.0}, pot={'pot_bb': 11.0})


SPOT = dict(spot='vs_3bet', opener='CO', allin=False)


class DetectTests(unittest.TestCase):
    def test_vs_3bet_is_detected(self):
        self.assertTrue(tb.is_3bet_spot(dict(spot='vs_3bet', opener='CO')))

    def test_others_not(self):
        for s in (dict(spot='vs_open', callers=1), dict(spot='first_in'), None, {}):
            self.assertFalse(tb.is_3bet_spot(s))


class RecordTests(unittest.TestCase):
    def test_shape(self):
        rec = tb.build_record(_advice(), spot=SPOT, table_state=_table(),
                              hero_cards=['Ad', 'Qd'], mode='chip_ev', stage='mid')
        self.assertEqual(rec['kind'], '3bet_shadow')
        self.assertEqual(rec['hero_cards'], 'AdQd')
        self.assertEqual(rec['hero_pos'], 'BB')
        self.assertEqual(rec['spot'], 'vs_3bet')
        self.assertFalse(rec['allin'])
        self.assertIn(rec['sampled_action'], ('call', 'fold', 'all_in'))
        self.assertAlmostEqual(sum(i['frequency'] for i in rec['policy']), 1.0)

    def test_none_when_not_3bet(self):
        self.assertIsNone(tb.build_record(_advice(), spot=dict(spot='vs_open', callers=1),
                                          table_state=_table(), hero_cards=['Ad', 'Qd']))

    def test_none_when_abstain(self):
        self.assertIsNone(tb.build_record(_advice(status='ABSTAIN'), spot=SPOT,
                                          table_state=_table(), hero_cards=['Ad', 'Qd']))

    def test_seed_deterministic(self):
        a = tb.build_record(_advice(), spot=SPOT, table_state=_table(), hero_cards=['Ad', 'Qd'])
        b = tb.build_record(_advice(), spot=SPOT, table_state=_table(), hero_cards=['Ad', 'Qd'])
        self.assertEqual(a['seed'], b['seed'])
        self.assertEqual(a['sampled_action'], b['sampled_action'])


class InvarianceTests(unittest.TestCase):
    """REPLAY DE INVARIÂNCIA: a decisão viva é IDÊNTICA com e sem o sidecar.
    Sobre spots representativos, o `result` (recommended/mix/sizing) sai byte-idêntico
    depois de log_decision — a sombra nunca o toca."""

    _SPOTS = [
        (_advice(), SPOT, ['Ad', 'Qd']),
        (_advice(recommended='all_in', mix=[dict(action='all_in', frequency=1.0)]),
         dict(spot='vs_3bet', opener='BTN', allin=True), ['Ah', 'Ac']),
        (_advice(recommended='fold', mix=[dict(action='fold', frequency=1.0)],
                 sizing=dict(size_bb=7.0)), SPOT, ['7c', '2d']),
    ]

    def test_decisao_identica_com_e_sem_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, '3bet.jsonl')
            for result, spot, hero in self._SPOTS:
                sem = copy.deepcopy(result)          # decisão SEM o sidecar
                tb.log_decision(result, spot=spot, table_state=_table(), hero_cards=hero, path=p)
                self.assertEqual(result, sem)        # decisão COM o sidecar == idêntica
                # recommended/mix/sizing intocados explicitamente:
                self.assertEqual(result.get('recommended'), sem.get('recommended'))
                self.assertEqual(result.get('mix'), sem.get('mix'))
                self.assertEqual(result.get('sizing'), sem.get('sizing'))


class FailClosedTests(unittest.TestCase):
    def test_excecao_engolida_e_contada(self):
        orig = tb._append
        tb.reset_errors()
        try:
            calls = {'n': 0}

            def boom(path, rec):
                calls['n'] += 1
                if calls['n'] == 1:                  # falha no registro principal
                    raise RuntimeError('disco cheio')
                # 2ª chamada (registro de erro) pode suceder

            tb._append = boom
            out = tb.log_decision(_advice(), spot=SPOT, table_state=_table(),
                                  hero_cards=['Ad', 'Qd'], path='x')
            self.assertIsNone(out)                    # não propaga
            self.assertEqual(tb.error_count(), 1)     # CONTADO
        finally:
            tb._append = orig
            tb.reset_errors()

    def test_garbage_nunca_levanta(self):
        self.assertIsNone(tb.log_decision('x', spot=SPOT))
        self.assertIsNone(tb.log_decision(_advice(), spot='x'))
        self.assertIsNone(tb.log_decision(None, spot=None))


class LogAndKillSwitchTests(unittest.TestCase):
    def test_writes(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, '3bet.jsonl')
            self.assertIsNotNone(tb.log_decision(_advice(), spot=SPOT, table_state=_table(),
                                                 hero_cards=['Ad', 'Qd'], path=p))
            rows = [json.loads(l) for l in open(p, encoding='utf-8') if l.strip()]
            self.assertEqual(rows[0]['kind'], '3bet_shadow')

    def test_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, '3bet.jsonl')
            self.assertIsNone(tb.log_decision(_advice(), spot=SPOT, table_state=_table(),
                                              hero_cards=['Ad', 'Qd'], path=p,
                                              env={'NVT_3BET_SHADOW': 'off'}))
            self.assertFalse(os.path.exists(p))


class AuditTests(unittest.TestCase):
    def test_realized_matches_policy_and_errors_counted(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, '3bet.jsonl')
            mix = [dict(action='call', frequency=0.5), dict(action='fold', frequency=0.5)]
            for s in range(400):
                tb.log_decision(_advice(mix=copy.deepcopy(mix)), spot=SPOT, table_state=_table(),
                                hero_cards=['A%d' % (s % 9 + 2), 'Kd'], path=p, seed=s)
            # injeta um erro persistido
            tb._append(p, {'kind': '3bet_shadow_error', 'error': 'teste'})
            res = tba.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 400)
            self.assertEqual(res['coverage']['errors_persisted'], 1)
            self.assertLess(res['overall']['l1_distance'], 0.2)
            self.assertIn('3BET', tba.format_report(res))


class AbstentionTests(unittest.TestCase):
    def test_reason_status(self):
        rec = tb.build_abstention(_advice(status='ABSTAIN'), spot=SPOT, table_state=_table(),
                                  hero_cards=['Ah', 'Kh'])
        self.assertEqual(rec['kind'], 'abstention')
        self.assertEqual(rec['motor'], '3bet')
        self.assertEqual(rec['reason'], 'status=ABSTAIN')
        self.assertEqual(rec['spot'], 'vs_3bet')

    def test_reason_sem_mix(self):
        self.assertEqual(tb.build_abstention(_advice(mix=[]), spot=SPOT)['reason'],
                         'sem_mix_amostravel')

    def test_none_when_not_3bet(self):
        self.assertIsNone(tb.build_abstention(_advice(status='ABSTAIN'),
                                              spot=dict(spot='vs_open', callers=1)))

    def test_none_when_has_policy(self):
        self.assertIsNone(tb.build_abstention(_advice(), spot=SPOT, table_state=_table()))

    def test_log_writes_abstention(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            rec = tb.log_decision(_advice(status='ABSTAIN'), spot=SPOT, table_state=_table(),
                                  hero_cards=['Ah', 'Kh'], path=p)
            self.assertEqual(rec['kind'], 'abstention')
            with open(p, encoding='utf-8') as fh:
                rows = [json.loads(l) for l in fh if l.strip()]
            self.assertEqual(rows[0]['reason'], 'status=ABSTAIN')

    def test_not_logged_off_family(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            out = tb.log_decision(_advice(status='ABSTAIN'), spot=dict(spot='vs_open', callers=1),
                                  table_state=_table(), path=p)
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_audit_separates_abstentions(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 't.jsonl')
            for s in range(4):
                tb.log_decision(_advice(), spot=SPOT, table_state=_table(),
                                hero_cards=['A%d' % s, 'Kh'], path=p, seed=s)
            tb.log_decision(_advice(status='ABSTAIN'), spot=SPOT, table_state=_table(),
                            hero_cards=['Qh', 'Qd'], path=p)
            res = tba.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 4)
            self.assertEqual(res['abstentions']['n'], 1)
            self.assertEqual(res['abstentions']['by_reason']['status=ABSTAIN'], 1)
            self.assertIn('ABSTENÇÕES', tba.format_report(res))


if __name__ == '__main__':
    unittest.main()
