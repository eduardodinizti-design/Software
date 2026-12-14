"""Sombra do blind war (BB×SB) — detecção dos 2 sub-casos, banda de iso (compl.2),
pendência do 4º nó (compl.1), INVARIÂNCIA, FAIL-CLOSED contado, auditoria."""
import copy
import json
import os
import tempfile
import unittest

import blindwar_shadow as bw
import blindwar_shadow_audit as bwa


def _advice(**over):
    base = dict(status='ADVICE', recommended='raise', validated=True, node_id='vslimp|BB|40',
                mix=[dict(action='raise', frequency=0.6), dict(action='check', frequency=0.4)],
                caveats=['BB_VS_SB'], sizing=dict(size_bb=3.0))
    base.update(over)
    return base


def _table(*, sb_bet, stack=40.0):
    return dict(positions={'hero': 'BB', 's1': 'SB'},
                seats={'hero': {'stack_bb': stack}},
                bets=[{'seat': 's1', 'bet_bb': sb_bet}],
                to_call={'to_call_bb': max(0.0, sb_bet - 1.0)}, pot={'pot_bb': 2.0})


LIMP_SPOT = dict(spot='first_in', opener=None)
RAISE_SPOT = dict(spot='vs_open', opener='SB')


class DetectTests(unittest.TestCase):
    def test_sb_limp(self):
        c = bw.classify_blindwar(LIMP_SPOT, _table(sb_bet=1.0))
        self.assertEqual(c['subtype'], 'bb_vs_sb_limp')

    def test_sb_raise(self):
        c = bw.classify_blindwar(RAISE_SPOT, _table(sb_bet=3.0))
        self.assertEqual(c['subtype'], 'bb_vs_sb_raise')

    def test_hero_nao_BB_nao_e_blindwar(self):
        ts = _table(sb_bet=3.0)
        ts['positions']['hero'] = 'BTN'
        self.assertIsNone(bw.classify_blindwar(RAISE_SPOT, ts))

    def test_outro_agressor_nao_e_blindwar(self):
        self.assertIsNone(bw.classify_blindwar(dict(spot='vs_open', opener='CO'), _table(sb_bet=3.0)))


class IsoBandTests(unittest.TestCase):
    def test_band_por_stack(self):
        self.assertEqual(bw.iso_band(25), (3.0, 3.5))
        self.assertEqual(bw.iso_band(40), (3.0, 3.5))
        self.assertEqual(bw.iso_band(100), (3.5, 4.0))
        lo, hi = bw.iso_band(70)                       # interpola entre 40 e 100
        self.assertTrue(3.0 < lo < 3.5 and 3.5 < hi < 4.0)

    def test_iso_band_logado_no_limp(self):
        rec = bw.build_record(_advice(), spot=LIMP_SPOT, table_state=_table(sb_bet=1.0, stack=100),
                              hero_cards=['Kd', 'Ts'])
        self.assertEqual(rec['subtype'], 'bb_vs_sb_limp')
        self.assertEqual(rec['iso_band_shadow']['band_x'], (3.5, 4.0))
        self.assertEqual(rec['iso_band_shadow']['size_atual_bb'], 3.0)   # size atual intocado


class PendingNodeTests(unittest.TestCase):
    def test_pendencia_4a_tabela_no_raise(self):
        rec = bw.build_record(_advice(), spot=RAISE_SPOT, table_state=_table(sb_bet=3.0),
                              hero_cards=['Qd', 'Jd'])
        self.assertEqual(rec['subtype'], 'bb_vs_sb_raise')
        self.assertEqual(rec['pending_own_node']['status'], 'PENDING_EXPORT')
        self.assertEqual(rec['pending_own_node']['node'], 'blindwar_bb_vs_sb_raise')


class InvarianceTests(unittest.TestCase):
    def test_decisao_identica_com_e_sem_sidecar(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bw.jsonl')
            for spot, ts in ((LIMP_SPOT, _table(sb_bet=1.0, stack=100)),
                             (RAISE_SPOT, _table(sb_bet=3.0, stack=40))):
                result = _advice()
                sem = copy.deepcopy(result)
                bw.log_decision(result, spot=spot, table_state=ts, hero_cards=['Kd', 'Ts'], path=p)
                self.assertEqual(result, sem)           # decisão idêntica com o sidecar
                self.assertEqual(result['sizing'], sem['sizing'])   # size NUNCA tocado


class FailClosedTests(unittest.TestCase):
    def test_excecao_engolida_e_contada(self):
        orig = bw._append
        bw.reset_errors()
        try:
            n = {'c': 0}

            def boom(path, rec):
                n['c'] += 1
                if n['c'] == 1:
                    raise RuntimeError('io')

            bw._append = boom
            self.assertIsNone(bw.log_decision(_advice(), spot=LIMP_SPOT,
                                              table_state=_table(sb_bet=1.0), hero_cards=['Kd', 'Ts'], path='x'))
            self.assertEqual(bw.error_count(), 1)
        finally:
            bw._append = orig
            bw.reset_errors()

    def test_garbage_nunca_levanta(self):
        self.assertIsNone(bw.log_decision('x', spot=LIMP_SPOT))
        self.assertIsNone(bw.log_decision(_advice(), spot=None, table_state=None))


class LogTests(unittest.TestCase):
    def test_kill_switch(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bw.jsonl')
            self.assertIsNone(bw.log_decision(_advice(), spot=LIMP_SPOT, table_state=_table(sb_bet=1.0),
                                              hero_cards=['Kd', 'Ts'], path=p, env={'NVT_BLINDWAR_SHADOW': '0'}))
            self.assertFalse(os.path.exists(p))

    def test_nao_blindwar_nao_loga(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bw.jsonl')
            ts = _table(sb_bet=3.0)
            ts['positions']['hero'] = 'CO'
            self.assertIsNone(bw.log_decision(_advice(), spot=RAISE_SPOT, table_state=ts,
                                              hero_cards=['Kd', 'Ts'], path=p))
            self.assertFalse(os.path.exists(p))


class AuditTests(unittest.TestCase):
    def test_coverage_e_complementos(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bw.jsonl')
            mix = [dict(action='raise', frequency=0.5), dict(action='check', frequency=0.5)]
            for s in range(200):
                bw.log_decision(_advice(mix=copy.deepcopy(mix)), spot=LIMP_SPOT,
                                table_state=_table(sb_bet=1.0, stack=100),
                                hero_cards=['K%d' % (s % 9 + 2), 'Td'], path=p, seed=s)
            for s in range(100):
                bw.log_decision(_advice(mix=copy.deepcopy(mix)), spot=RAISE_SPOT,
                                table_state=_table(sb_bet=3.0, stack=40),
                                hero_cards=['Q%d' % (s % 9 + 2), 'Jd'], path=p, seed=s)
            res = bwa.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 300)
            self.assertEqual(res['coverage']['iso_band_logados'], 200)      # compl.2 nos limps
            self.assertEqual(res['coverage']['pending_4a_tabela'], 100)     # compl.1 nos raises
            self.assertIn('bb_vs_sb_limp', res['by_subtype'])
            self.assertLess(res['overall']['l1_distance'], 0.2)
            self.assertIn('BLIND WAR', bwa.format_report(res))


if __name__ == '__main__':
    unittest.main()
