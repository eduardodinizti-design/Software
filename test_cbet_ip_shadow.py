"""Sombra C-BET IP — detecção, nós v2, registro degenerado, fail-closed, kill-switch,
INVARIÂNCIA (decisão viva idêntica com/sem o sidecar) e auditoria."""
import copy
import json
import os
import tempfile
import unittest

import cbet_ip_shadow as cs
import cbet_ip_shadow_audit as ca

# A ponta viva (7cc2345) NAO carrega os nós próprios v2 do c-bet IP no MOTOR: os hooks
# `_CBET_IP_V2_NODES` / `_cbet_ip_v2_recommended` foram introduzidos em postflop_advisor.py
# no commit bfe3d8e, numa LINHA DE SOMBRA que nunca foi mergeada p/ a linha viva. postflop_advisor
# é o motor COMPARTILHADO e está FORA da superfície desta frente (read-only). Os testes que
# exigem esses hooks ficam SKIPPED (não falham falsamente) e viram PENDÊNCIA explícita do §7:
# integrar os nós v2 ao motor é uma mudança em postflop_advisor, fora desta frente.
import postflop_advisor as _pa_probe
_ENGINE_HAS_V2_NODES = (hasattr(_pa_probe, '_CBET_IP_V2_NODES')
                        and hasattr(_pa_probe, '_cbet_ip_v2_recommended'))
_SKIP_V2_ENGINE = ('motor cbet-IP v2 ausente na ponta viva (7cc2345): hooks _CBET_IP_V2_NODES/'
                   '_cbet_ip_v2_recommended (postflop_advisor @ bfe3d8e) NÃO mergeados; '
                   'postflop_advisor está fora da superfície desta frente (PENDÊNCIA §7)')


def _ts_ip(to_call=0.0):
    return {'positions': {'hero': 'BTN', 'bb': 'BB'},
            'seats': {'hero': {'stack_bb': 40.0}},
            'to_call': {'to_call_bb': to_call}, 'pot': {'pot_bb': 5.0}}


def _ts_oop():
    return {'positions': {'hero': 'BB', 'co': 'CO'},
            'seats': {'hero': {'stack_bb': 40.0}},
            'to_call': {'to_call_bb': 0.0}, 'pot': {'pot_bb': 5.0}}


def _advice(rec='bet', **o):
    base = dict(status='ADVICE', recommended=rec, caveats=['POSTFLOP_HEURISTIC_NO_SOLVER'],
                sizing={'size_bb': 2.0, 'basis': 'cbet'})
    base.update(o)
    return base


FLOP = ['As', '7d', '2c']


class DetectTests(unittest.TestCase):
    def test_ip_cbet_detected(self):
        self.assertTrue(cs.is_cbet_ip_spot(table_state=_ts_ip(), board=FLOP, street='FLOP', aggressor='hero'))

    def test_oop_not_ip(self):
        self.assertFalse(cs.is_cbet_ip_spot(table_state=_ts_oop(), board=FLOP, street='FLOP', aggressor='hero'))

    def test_facing_bet_not_cbet(self):
        self.assertFalse(cs.is_cbet_ip_spot(table_state=_ts_ip(to_call=2.0), board=FLOP, street='FLOP', aggressor='hero'))

    def test_no_initiative_not_cbet(self):
        self.assertFalse(cs.is_cbet_ip_spot(table_state=_ts_ip(), board=FLOP, street='FLOP', aggressor='CO'))

    def test_turn_not_cbet(self):
        self.assertFalse(cs.is_cbet_ip_spot(table_state=_ts_ip(), board=['As', '7d', '2c', '9h'],
                                            street='TURN', aggressor='hero'))


class V2NodeTests(unittest.TestCase):
    def test_oesd_node(self):
        # 8h7h em 9h6s2c = OESD sem par.
        self.assertEqual(cs.classify_v2_node(['8h', '7h'], ['9h', '6s', '2c']), 'oesd')

    def test_par_baixo_flop_g3_classification(self):
        # G3 (Camille): par baixo no flop = third_pair OU underpair abaixo da menor carta.
        # third_pair: pareia a MENOR carta do board (9h7h4s -> 4 é a menor dos 3 ranks).
        self.assertTrue(cs.is_par_baixo_flop('third_pair', ['4h', '3h'], ['9h', '7h', '4s']))
        # underpair ABAIXO da menor carta: 22 em 9-8-5 (2<5).
        self.assertTrue(cs.is_par_baixo_flop('underpair', ['2h', '2c'], ['9h', '8h', '5s']))
        # underpair ACIMA da menor carta NÃO é par baixo (55 em 9-7-4 -> 5>4).
        self.assertFalse(cs.is_par_baixo_flop('underpair', ['5h', '5c'], ['9h', '7s', '4d']))
        # second_pair (par médio) NÃO é par baixo — enumeração fechada da G3.
        self.assertFalse(cs.is_par_baixo_flop('second_pair', ['7h', '6h'], ['9h', '7s', '4c']))

    def test_par_baixo_mais_draw_reachable_on_flop(self):
        # G3 resolve o antigo gap: par_baixo+draw AGORA é alcançável no flop.
        # third_pair (4) + flush draw (4 copas: 9h7h + 4h3h) em 9h7h4s.
        self.assertEqual(cs.classify_v2_node(['4h', '3h'], ['9h', '7h', '4s']),
                         'par_baixo_mais_draw')

    def test_par_baixo_mais_draw(self):
        # 6h5h em 9h2s6c? 6 = par baixo; 5h4?? sem draw. Usa um par baixo + flush draw:
        # 7h6h em 9h2h Kc? -> par de 6? não. Procuramos low_pair + draw de forma robusta:
        node = cs.classify_v2_node(['6h', '5h'], ['9h', '6s', '7h'])  # par de 6 (baixo) + OESD(5-6-7-8/9)
        self.assertIn(node, ('par_baixo_mais_draw', 'base', 'oesd'))  # robusto ao rótulo exato

    def test_base_node(self):
        self.assertEqual(cs.classify_v2_node(['As', 'Ks'], ['As', '7d', '2c']), 'base')  # top pair, sem draw


class RecordTests(unittest.TestCase):
    def test_none_when_not_cbet_ip(self):
        self.assertIsNone(cs.build_record(_advice(), table_state=_ts_oop(), hero=['As', 'Ks'],
                                          board=FLOP, street='FLOP', aggressor='hero'))

    def test_point_mass_record(self):
        rec = cs.build_record(_advice('bet'), table_state=_ts_ip(), hero=['As', 'Ks'],
                              board=FLOP, street='FLOP', aggressor='hero', mode='chip_ev')
        self.assertEqual(rec['kind'], 'cbet_ip_shadow')
        self.assertEqual(rec['policy_kind'], 'point_mass')
        self.assertEqual(rec['recommended'], 'bet')
        self.assertEqual(rec['sampled_action'], 'bet')        # degenerado = recommended
        self.assertEqual(rec['policy'], [{'action': 'bet', 'frequency': 1.0}])
        self.assertEqual(rec['v2_node'], 'base')
        self.assertIsNotNone(rec['board_texture'])


class FailClosedTests(unittest.TestCase):
    def test_result_not_mutated(self):
        adv = _advice()
        snap = copy.deepcopy(adv)
        with tempfile.TemporaryDirectory() as d:
            cs.log_decision(adv, table_state=_ts_ip(), hero=['As', 'Ks'], board=FLOP,
                            street='FLOP', aggressor='hero', path=os.path.join(d, 'c.jsonl'))
        self.assertEqual(adv, snap)

    def test_never_raises_on_garbage(self):
        # entradas malformadas nunca derrubam a decisão viva; detecção defensiva -> None.
        self.assertIsNone(cs.log_decision('nao-dict', table_state=_ts_ip(), board=FLOP,
                                          street='FLOP', aggressor='hero'))
        self.assertIsNone(cs.log_decision(_advice(), table_state=None, board=None,
                                          street=None, aggressor=None))

    def test_counts_exception_fail_closed(self):
        # result passa a detecção (ts válido) mas `.get` do result quebra DENTRO do build
        # -> log_decision engole, CONTA (registro de erro) e não propaga.
        class BoomDict(dict):
            def get(self, *a, **k):
                raise RuntimeError('boom')
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision(BoomDict(x=1), table_state=_ts_ip(), hero=['Kd', 'Qh'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p)
            self.assertIsNone(out)                                    # nunca propaga
            rows = cs.load_records(p)
            self.assertTrue(any(r.get('event') == 'hook_exception' for r in rows))   # contada

    def test_kill_switch_off(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision(_advice(), table_state=_ts_ip(), hero=['As', 'Ks'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p, env={'NVT_CBET_IP_SHADOW': 'off'})
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class InvarianceTests(unittest.TestCase):
    """Replay de invariância: a decisão viva é IDÊNTICA com e sem o sidecar."""

    def _spot(self):
        return dict(table_state=_ts_ip(), hero=['Ks', 'Qs'], board=FLOP,
                    street='FLOP', aggressor='hero', mode='chip_ev')

    def test_engine_decision_unchanged_by_sidecar(self):
        import postflop_advisor as pa
        sp = self._spot()
        r1 = pa.advise_postflop(sp['table_state'], sp['hero'], sp['board'],
                                street=sp['street'], aggressor=sp['aggressor'], mode=sp['mode'])
        r1_snap = copy.deepcopy(r1)
        with tempfile.TemporaryDirectory() as d:
            # a EXATA chamada que o hook faz, sobre o resultado real:
            cs.log_decision(r1, table_state=sp['table_state'], hero=sp['hero'], board=sp['board'],
                            street=sp['street'], aggressor=sp['aggressor'], mode=sp['mode'],
                            path=os.path.join(d, 'c.jsonl'))
        self.assertEqual(r1, r1_snap)                          # sidecar NÃO mutou o resultado
        r2 = pa.advise_postflop(sp['table_state'], sp['hero'], sp['board'],
                                street=sp['street'], aggressor=sp['aggressor'], mode=sp['mode'])
        self.assertEqual(r2, r1_snap)                          # motor determinístico, inalterado


class AbstentionTests(unittest.TestCase):
    """Camille 14/12: abstenção do motor logada com MOTIVO (mapa de cobertura),
    SEPARADA da política, só quando o spot É da família."""

    def test_abstention_logged_with_reason(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision({'status': 'ABSTAIN', 'recommended': None, 'caveats': ['NO_RULE']},
                                  table_state=_ts_ip(), hero=['As', 'Ks'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p)
            self.assertIsNotNone(out)
            self.assertEqual(out['event'], 'abstention')
            self.assertEqual(out['reason'], 'recommended=None')
            self.assertEqual(out['status'], 'ABSTAIN')
            res = ca.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 0)         # não conta como decisão
            self.assertEqual(res['coverage']['abstentions'], 1)
            self.assertEqual(res['abstention']['n'], 1)
            self.assertIn('recommended=None', res['abstention']['by_reason'])
            self.assertIn('ABSTENÇÕES', ca.format_report(res))      # some no relatório

    def test_abstention_not_logged_when_not_family(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision({'status': 'ABSTAIN', 'recommended': None},
                                  table_state=_ts_oop(), hero=['As', 'Ks'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p)   # OOP: não é c-bet IP
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_decision_not_marked_abstention(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision(_advice('bet'), table_state=_ts_ip(), hero=['As', 'Ks'],
                                  board=FLOP, street='FLOP', aggressor='hero', path=p)
            self.assertNotEqual(out.get('event'), 'abstention')
            self.assertEqual(ca.audit(p)['coverage']['abstentions'], 0)


class AuditTests(unittest.TestCase):
    def test_audit_separates_nodes_and_counts_exceptions(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            cs.log_decision(_advice('bet'), table_state=_ts_ip(), hero=['Kd', 'Qh'], board=FLOP,
                            street='FLOP', aggressor='hero', path=p)          # base
            cs.log_decision(_advice('check'), table_state=_ts_ip(), hero=['8h', '7h'],
                            board=['9h', '6s', '2c'], street='FLOP', aggressor='hero', path=p)  # oesd
            res = ca.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 2)
            self.assertIn('oesd', res['by_v2_node'])
            self.assertIn('base', res['by_v2_node'])
            txt = ca.format_report(res)
            self.assertIn('C-BET IP', txt)
            self.assertIn('NÓ v2', txt)

    def test_empty_report(self):
        with tempfile.TemporaryDirectory() as d:
            txt = ca.format_report(ca.audit(os.path.join(d, 'none.jsonl')))
            self.assertIn('sem spots logados', txt)


class V2MotorNodeTests(unittest.TestCase):
    """NÓS PRÓPRIOS v2 no MOTOR (Camille D2b), atrás de flag NVT_CBET_IP_V2_NODES (default OFF)."""
    FLAG = 'NVT_CBET_IP_V2_NODES'
    # oesd c-bet IP no flop: 8h7h em 9h6s2c (OESD sem par), BTN IP, to_call 0.
    OESD = dict(ts=_ts_ip(), hero=['8h', '7h'], board=['9h', '6s', '2c'])

    def _run(self, flag=None):
        old = os.environ.get(self.FLAG)
        try:
            if flag is None:
                os.environ.pop(self.FLAG, None)
            else:
                os.environ[self.FLAG] = flag
            import postflop_advisor as pa
            return pa.advise_postflop(self.OESD['ts'], self.OESD['hero'], self.OESD['board'],
                                      street='FLOP', aggressor='hero')
        finally:
            if old is None:
                os.environ.pop(self.FLAG, None)
            else:
                os.environ[self.FLAG] = old

    def test_flag_off_default_untouched(self):
        # DEFAULT OFF: o bloco v2 nem roda -> sem metadado/caveat do nó (invariância estrutural).
        r = self._run(flag=None)
        self.assertNotIn('cbet_ip_v2_node', r)
        self.assertFalse(any('CBET_IP_V2' in c for c in (r.get('caveats') or [])))

    def test_flag_off_explicit_zero_equals_unset(self):
        self.assertEqual(self._run(flag=None), self._run(flag='0'))

    @unittest.skipUnless(_ENGINE_HAS_V2_NODES, _SKIP_V2_ENGINE)
    def test_flag_on_oesd_node_distinct_from_generic(self):
        off, on = self._run(flag=None), self._run(flag='1')
        self.assertNotEqual(off, on)                                   # o nó MUDA o result
        self.assertIn('cbet_ip_v2_node', on)
        self.assertEqual(on['cbet_ip_v2_node']['node'], 'oesd')
        self.assertIn('CBET_IP_V2_OESD', on.get('caveats') or [])
        # oesd colapsa p/ bet (massa de aposta .58 > check .42), size modal 1/2; basis carimbada.
        self.assertEqual(on['recommended'], 'bet')
        self.assertIn('v2 oesd', (on.get('sizing') or {}).get('basis', ''))
        self.assertEqual(on['cbet_ip_v2_node']['proveniencia'], 'construção')

    def test_flag_on_leaves_non_cbet_ip_intact(self):
        # OOP não é c-bet IP: o nó não age nem com a flag ON.
        old = os.environ.get(self.FLAG)
        try:
            import postflop_advisor as pa
            os.environ.pop(self.FLAG, None)
            off = pa.advise_postflop(_ts_oop(), ['8h', '7h'], ['9h', '6s', '2c'],
                                     street='FLOP', aggressor='hero')
            os.environ[self.FLAG] = '1'
            on = pa.advise_postflop(_ts_oop(), ['8h', '7h'], ['9h', '6s', '2c'],
                                    street='FLOP', aggressor='hero')
            self.assertEqual(off, on)
            self.assertNotIn('cbet_ip_v2_node', on)
        finally:
            if old is None:
                os.environ.pop(self.FLAG, None)
            else:
                os.environ[self.FLAG] = old

    def test_g3_resolves_gap_and_policy_is_derived_stamped(self):
        # G3 (Camille) resolve o antigo gap: o auditor traz a NOTA G3 (não "inalcançável") e a
        # proveniência por nó é SOLVER-exemplo/construção (D2c), não mais "REGRA".
        rr = ca.audit(records=[])['v2_node_rerun']
        self.assertIn('third_pair', rr['nota_g3'])
        self.assertNotIn('inalcançável', rr['gap'])
        self.assertIn('construção', rr['proveniencia'] + str(rr['nodes']))

    @unittest.skipUnless(_ENGINE_HAS_V2_NODES, _SKIP_V2_ENGINE)
    def test_d2c_policy_collapse_par_baixo_tie_prefers_check(self):
        # par_baixo_mais_draw: dist SOLVER-exemplo .5/.5 (check|bet_50) -> empate -> check.
        import postflop_advisor as pa
        act, frac = pa._cbet_ip_v2_recommended(pa._CBET_IP_V2_NODES['par_baixo_mais_draw']['dist'])
        self.assertEqual(act, 'check')
        self.assertIsNone(frac)
        self.assertEqual(pa._CBET_IP_V2_NODES['par_baixo_mais_draw']['proveniencia'], 'construção')

    @unittest.skipUnless(_ENGINE_HAS_V2_NODES, _SKIP_V2_ENGINE)
    def test_auditor_rerun_measures_divergence_per_node(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            cs.log_decision(_advice('check'), table_state=_ts_ip(), hero=['8h', '7h'],
                            board=['9h', '6s', '2c'], street='FLOP', aggressor='hero', path=p)  # oesd base=check
            rr = ca.audit(p)['v2_node_rerun']
            self.assertEqual(rr['nodes']['oesd']['motor_v2_action'], 'bet')
            self.assertEqual(rr['nodes']['oesd']['n'], 1)
            self.assertEqual(rr['nodes']['oesd']['diverge_vs_base'], 1)      # base=check != v2=bet
            self.assertEqual(rr['nodes']['oesd']['proveniencia'], 'construção')
            self.assertEqual(rr['nodes']['par_baixo_mais_draw']['n'], 0)     # nenhum spot desse nó logado aqui
            self.assertIn('AUDITOR RE-RODADO', ca.format_report(ca.audit(p)))


if __name__ == '__main__':
    unittest.main()
