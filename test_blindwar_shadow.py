"""Sombra do blind war (BB×SB) — detecção dos 2 sub-casos, banda de iso (compl.2), NÓ PRÓPRIO
"BB vs raise do SB" verbatim (compl.1 EXPORTADO), ABSTENÇÃO (mapa de cobertura), INVARIÂNCIA,
FAIL-CLOSED contado, auditoria."""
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


class OwnNodeTests(unittest.TestCase):
    """Nó próprio "BB vs raise do SB" (complemento 1, EXPORTADO) — números VERBATIM, "—"=nulo."""

    def _freqs(self, policy):
        return {it['action']: round(it['frequency'], 6) for it in policy}

    def test_bucket_mais_proximo(self):
        self.assertEqual(bw._nearest_raise_bucket(30), 25)   # 30 mais perto de 25 que de 40
        self.assertEqual(bw._nearest_raise_bucket(25), 25)
        self.assertEqual(bw._nearest_raise_bucket(40), 40)
        self.assertEqual(bw._nearest_raise_bucket(50), 40)   # 50 entre 40 e 100 -> 40
        self.assertEqual(bw._nearest_raise_bucket(80), 100)
        self.assertIsNone(bw._nearest_raise_bucket(None))

    def test_node_25bb_verbatim_com_allin(self):
        node = bw.bb_vs_sb_raise_node(25)
        self.assertEqual(node['bucket_bb'], 25)
        self.assertEqual(node['proveniencia'], 'SOLVER')
        self.assertEqual(node['omitidas'], [])               # 25bb tem as 4 ações
        self.assertEqual(self._freqs(node['policy']),
                         {'fold': 0.03, 'call': 0.84, 'three_bet': 0.07, 'all_in': 0.06})

    def test_node_40bb_omite_fold_e_allin(self):
        node = bw.bb_vs_sb_raise_node(40)
        self.assertEqual(node['bucket_bb'], 40)
        self.assertEqual(set(node['omitidas']), {'fold', 'all_in'})   # "—" impresso
        acts = [it['action'] for it in node['policy']]
        self.assertNotIn('fold', acts)                      # NÃO inventa 0 p/ o "—"
        self.assertNotIn('all_in', acts)
        self.assertEqual(self._freqs(node['policy']), {'call': 0.87, 'three_bet': 0.13})

    def test_node_100bb_omite_allin(self):
        node = bw.bb_vs_sb_raise_node(100)
        self.assertEqual(node['omitidas'], ['all_in'])
        self.assertEqual(self._freqs(node['policy']),
                         {'fold': 0.28, 'call': 0.60, 'three_bet': 0.12})

    def test_raise_record_usa_no_proprio_sem_pendencia(self):
        rec = bw.build_record(_advice(), spot=RAISE_SPOT, table_state=_table(sb_bet=3.0, stack=40),
                              hero_cards=['Qd', 'Jd'])
        self.assertEqual(rec['subtype'], 'bb_vs_sb_raise')
        self.assertNotIn('pending_own_node', rec)           # resolvido, não mais pendência
        self.assertEqual(rec['node_source']['bucket_bb'], 40)
        self.assertEqual(rec['node_source']['proveniencia'], 'SOLVER')
        # política = NÓ (call/three_bet), não a defesa genérica do motor (raise/check)
        self.assertEqual(self._freqs(rec['policy']), {'call': 0.87, 'three_bet': 0.13})
        self.assertEqual(rec['sampled_action'] in ('call', 'three_bet'), True)
        # a defesa genérica do motor fica ao lado, p/ divergência
        self.assertTrue(any(it['action'] == 'raise' for it in rec['motor_mix_generico']))

    def test_raise_sem_stack_cai_na_generica(self):
        ts = _table(sb_bet=3.0)
        ts['seats']['hero'] = {}                            # stack desconhecido
        rec = bw.build_record(_advice(), spot=RAISE_SPOT, table_state=ts, hero_cards=['Qd', 'Jd'])
        self.assertEqual(rec['node_source']['status'], 'STACK_DESCONHECIDO')
        self.assertTrue(any(it['action'] == 'raise' for it in rec['policy']))   # defesa genérica


class AbstentionTests(unittest.TestCase):
    """Mapa de cobertura: spot da família + motor sem opinião -> kind='abstention'."""

    def test_status_nao_advice_vira_abstencao(self):
        rec = bw.build_record(_advice(status='NO_ADVICE', recommended=None),
                              spot=RAISE_SPOT, table_state=_table(sb_bet=3.0, stack=40),
                              hero_cards=['Qd', 'Jd'])
        self.assertEqual(rec['kind'], 'abstention')
        self.assertIn('NO_ADVICE', rec['reason'])
        self.assertEqual(rec['subtype'], 'bb_vs_sb_raise')
        self.assertEqual(rec['motor_status'], 'NO_ADVICE')
        # solver tem cobertura mesmo com o motor mudo -> node_referencia anexado
        self.assertEqual(rec['node_referencia']['bucket_bb'], 40)

    def test_mix_vazio_no_limp_vira_abstencao(self):
        rec = bw.build_record(_advice(mix=[], recommended=None), spot=LIMP_SPOT,
                              table_state=_table(sb_bet=1.0, stack=40), hero_cards=['7c', '2d'])
        self.assertEqual(rec['kind'], 'abstention')
        self.assertEqual(rec['reason'], 'recommended=None')
        self.assertEqual(rec['subtype'], 'bb_vs_sb_limp')

    def test_nao_familia_nao_gera_abstencao(self):
        ts = _table(sb_bet=3.0)
        ts['positions']['hero'] = 'CO'
        self.assertIsNone(bw.build_record(_advice(status='NO_ADVICE'), spot=RAISE_SPOT,
                                          table_state=ts, hero_cards=['Qd', 'Jd']))

    def test_abstencao_logada_com_kind(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'bw.jsonl')
            bw.log_decision(_advice(status='NO_ADVICE', recommended=None), spot=RAISE_SPOT,
                            table_state=_table(sb_bet=3.0, stack=40), hero_cards=['Qd', 'Jd'], path=p)
            rows = bw.load_records(p)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['kind'], 'abstention')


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
            # alguns spots de abstenção (motor mudo) -> mapa de cobertura, não poluem a política
            for s in range(7):
                bw.log_decision(_advice(status='NO_ADVICE', recommended=None), spot=RAISE_SPOT,
                                table_state=_table(sb_bet=3.0, stack=40),
                                hero_cards=['A%d' % (s % 9 + 2), 'Kd'], path=p, seed=s)
            res = bwa.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 300)               # abstenções fora
            self.assertEqual(res['coverage']['iso_band_logados'], 200)      # compl.2 nos limps
            self.assertEqual(res['coverage']['node_proprio_logados'], 100)  # compl.1 nos raises
            self.assertEqual(res['coverage']['abstencoes'], 7)              # mapa de cobertura
            self.assertEqual(res['coverage']['abstencoes_por_subtype'], {'bb_vs_sb_raise': 7})
            self.assertIn('bb_vs_sb_limp', res['by_subtype'])
            self.assertLess(res['overall']['l1_distance'], 0.2)
            self.assertIn('BLIND WAR', bwa.format_report(res))


if __name__ == '__main__':
    unittest.main()
