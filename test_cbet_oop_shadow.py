"""Sombra C-BET OOP — detecção, classe de mão, registro degenerado, fail-closed, kill-switch,
INVARIÂNCIA (decisão viva idêntica com/sem o sidecar) e auditoria."""
import copy
import os
import tempfile
import unittest

import cbet_oop_shadow as cs
import cbet_oop_shadow_audit as ca


def _ts_oop(to_call=0.0):
    return {'positions': {'hero': 'BB', 'co': 'CO'},
            'seats': {'hero': {'stack_bb': 40.0}},
            'to_call': {'to_call_bb': to_call}, 'pot': {'pot_bb': 6.0}}


def _ts_ip():
    return {'positions': {'hero': 'BTN', 'bb': 'BB'},
            'seats': {'hero': {'stack_bb': 40.0}},
            'to_call': {'to_call_bb': 0.0}, 'pot': {'pot_bb': 6.0}}


def _advice(rec='bet', **o):
    base = dict(status='ADVICE', recommended=rec, caveats=['POSTFLOP_HEURISTIC_NO_SOLVER'],
                sizing={'size_bb': 2.0, 'basis': 'cbet'})
    base.update(o)
    return base


FLOP = ['Kd', '7s', '2h']


class DetectTests(unittest.TestCase):
    def test_oop_cbet_detected(self):
        self.assertTrue(cs.is_cbet_oop_spot(table_state=_ts_oop(), board=FLOP, street='FLOP', aggressor='hero'))

    def test_ip_not_oop(self):
        self.assertFalse(cs.is_cbet_oop_spot(table_state=_ts_ip(), board=FLOP, street='FLOP', aggressor='hero'))

    def test_facing_bet_not_cbet(self):
        self.assertFalse(cs.is_cbet_oop_spot(table_state=_ts_oop(to_call=2.0), board=FLOP, street='FLOP', aggressor='hero'))

    def test_no_initiative_not_cbet(self):
        # sem iniciativa, OOP apostando seria DONK — não é c-bet, não logar.
        self.assertFalse(cs.is_cbet_oop_spot(table_state=_ts_oop(), board=FLOP, street='FLOP', aggressor='CO'))

    def test_indeterminate_position_not_logged(self):
        ts = {'to_call': {'to_call_bb': 0.0}}   # sem positions -> _hero_in_position None
        self.assertFalse(cs.is_cbet_oop_spot(table_state=ts, board=FLOP, street='FLOP', aggressor='hero'))

    def test_turn_not_cbet(self):
        self.assertFalse(cs.is_cbet_oop_spot(table_state=_ts_oop(), board=FLOP + ['9c'],
                                             street='TURN', aggressor='hero'))


class HandClassTests(unittest.TestCase):
    def test_hand_class_string(self):
        hc = cs.hand_class(['Ks', 'Qs'], FLOP)   # top pair de K
        self.assertIsInstance(hc, str)
        self.assertTrue(hc)

    def test_hand_class_robust_on_garbage(self):
        self.assertEqual(cs.hand_class(None, None), 'desconhecida')


class RecordTests(unittest.TestCase):
    def test_none_when_not_cbet_oop(self):
        self.assertIsNone(cs.build_record(_advice(), table_state=_ts_ip(), hero=['Ks', 'Qs'],
                                          board=FLOP, street='FLOP', aggressor='hero'))

    def test_point_mass_record(self):
        rec = cs.build_record(_advice('bet'), table_state=_ts_oop(), hero=['Ks', 'Qs'],
                              board=FLOP, street='FLOP', aggressor='hero', mode='chip_ev')
        self.assertEqual(rec['kind'], 'cbet_oop_shadow')
        self.assertEqual(rec['policy_kind'], 'point_mass')
        self.assertEqual(rec['sampled_action'], 'bet')
        self.assertEqual(rec['policy'], [{'action': 'bet', 'frequency': 1.0}])
        self.assertIn('hand_class', rec)
        self.assertNotIn('v2_node', rec)          # nós v2 são só do c-bet IP
        self.assertIsNotNone(rec['board_texture'])


class FailClosedTests(unittest.TestCase):
    def test_result_not_mutated(self):
        adv = _advice()
        snap = copy.deepcopy(adv)
        with tempfile.TemporaryDirectory() as d:
            cs.log_decision(adv, table_state=_ts_oop(), hero=['Ks', 'Qs'], board=FLOP,
                            street='FLOP', aggressor='hero', path=os.path.join(d, 'c.jsonl'))
        self.assertEqual(adv, snap)

    def test_never_raises_on_garbage(self):
        self.assertIsNone(cs.log_decision('nao-dict', table_state=_ts_oop(), board=FLOP,
                                          street='FLOP', aggressor='hero'))
        self.assertIsNone(cs.log_decision(_advice(), table_state=None, board=None,
                                          street=None, aggressor=None))

    def test_counts_exception_fail_closed(self):
        class BoomDict(dict):
            def get(self, *a, **k):
                raise RuntimeError('boom')
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision(BoomDict(x=1), table_state=_ts_oop(), hero=['Ks', 'Qs'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p)
            self.assertIsNone(out)
            self.assertTrue(any(r.get('event') == 'hook_exception' for r in cs.load_records(p)))

    def test_kill_switch_off(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision(_advice(), table_state=_ts_oop(), hero=['Ks', 'Qs'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p, env={'NVT_CBET_OOP_SHADOW': '0'})
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))


class InvarianceTests(unittest.TestCase):
    """Replay de invariância: a decisão viva é IDÊNTICA com e sem o sidecar."""

    def _spot(self):
        return dict(table_state=_ts_oop(), hero=['Kd', 'Jd'], board=FLOP,
                    street='FLOP', aggressor='hero', mode='chip_ev')

    def test_engine_decision_unchanged_by_sidecar(self):
        import postflop_advisor as pa
        sp = self._spot()
        r1 = pa.advise_postflop(sp['table_state'], sp['hero'], sp['board'],
                                street=sp['street'], aggressor=sp['aggressor'], mode=sp['mode'])
        r1_snap = copy.deepcopy(r1)
        with tempfile.TemporaryDirectory() as d:
            cs.log_decision(r1, table_state=sp['table_state'], hero=sp['hero'], board=sp['board'],
                            street=sp['street'], aggressor=sp['aggressor'], mode=sp['mode'],
                            path=os.path.join(d, 'c.jsonl'))
        self.assertEqual(r1, r1_snap)                          # sidecar NÃO mutou o resultado
        r2 = pa.advise_postflop(sp['table_state'], sp['hero'], sp['board'],
                                street=sp['street'], aggressor=sp['aggressor'], mode=sp['mode'])
        self.assertEqual(r2, r1_snap)                          # motor determinístico, inalterado


class AbstentionTests(unittest.TestCase):
    """Camille 14/12: abstenção do motor logada com MOTIVO (mapa de cobertura),
    SEPARADA da política, só quando o spot É da família (c-bet OOP)."""

    def test_abstention_logged_with_reason(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision({'status': 'ABSTAIN', 'recommended': None, 'caveats': ['NO_RULE']},
                                  table_state=_ts_oop(), hero=['Ah', 'Kh'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p)
            self.assertIsNotNone(out)
            self.assertEqual(out['event'], 'abstention')
            self.assertEqual(out['reason'], 'recommended=None')
            res = ca.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 0)
            self.assertEqual(res['coverage']['abstentions'], 1)
            self.assertIn('recommended=None', res['abstention']['by_reason'])
            self.assertIn('ABSTENÇÕES', ca.format_report(res))

    def test_abstention_not_logged_when_not_family(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision({'status': 'ABSTAIN', 'recommended': None},
                                  table_state=_ts_ip(), hero=['Ah', 'Kh'], board=FLOP,
                                  street='FLOP', aggressor='hero', path=p)   # IP: não é c-bet OOP
            self.assertIsNone(out)
            self.assertFalse(os.path.exists(p))

    def test_decision_not_marked_abstention(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            out = cs.log_decision(_advice('bet'), table_state=_ts_oop(), hero=['Ah', 'Kh'],
                                  board=FLOP, street='FLOP', aggressor='hero', path=p)
            self.assertNotEqual(out.get('event'), 'abstention')
            self.assertEqual(ca.audit(p)['coverage']['abstentions'], 0)


class AuditTests(unittest.TestCase):
    def test_audit_groups_and_counts(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, 'c.jsonl')
            cs.log_decision(_advice('bet'), table_state=_ts_oop(), hero=['Ks', 'Qs'], board=FLOP,
                            street='FLOP', aggressor='hero', path=p)
            cs.log_decision(_advice('check'), table_state=_ts_oop(), hero=['5c', '4c'],
                            board=FLOP, street='FLOP', aggressor='hero', path=p)
            res = ca.audit(p)
            self.assertEqual(res['coverage']['n_spots'], 2)
            self.assertIn('by_hand_class', res)
            txt = ca.format_report(res)
            self.assertIn('C-BET OOP', txt)
            self.assertIn('CLASSE DE MÃO', txt)

    def test_empty_report(self):
        with tempfile.TemporaryDirectory() as d:
            txt = ca.format_report(ca.audit(os.path.join(d, 'none.jsonl')))
            self.assertIn('sem spots logados', txt)


class CensusCorpusTests(unittest.TestCase):
    """CENSO da família cbet-OOP sobre o corpus curado (fixtures/guia_posflop_fixtures.json)
    replayado pela decisão viva (advise_postflop) via sidecar, classificado pela RÉGUA
    HOMOLOGADA. Trava o snapshot do RESÍDUO homologado (cbet_oop 83,7% régua 15/12).
    Pula se o corpus/engine não estiverem no worktree."""

    @classmethod
    def setUpClass(cls):
        if not os.path.exists(ca.CORPUS_DEFAULT):
            raise unittest.SkipTest('corpus curado ausente no worktree')
        try:
            import scorecard_guia_posflop  # noqa: F401
            import postflop_advisor        # noqa: F401
            import postflop_eval           # noqa: F401
        except Exception as exc:           # noqa: BLE001
            raise unittest.SkipTest('motor/guia ausentes: %s' % exc)
        cls.res = ca.census_corpus()

    def test_cobertura_100_spots(self):
        self.assertEqual(self.res['n_spots'], 100)           # nós cbet-OOP confirmados
        self.assertEqual(self.res['rec_dist'], {'check': 59, 'bet': 41})

    def test_concordancia_bate_homologado(self):
        c = self.res['concordancia']
        self.assertEqual((c['agree'], c['total']), (83, 100))
        self.assertEqual(c['pct'], 83.0)                     # ~ régua homologada 83,7%

    def test_divergencias_por_tipo_regua(self):
        d = self.res['div_by_type']
        self.assertEqual(d.get('sobreagressao_valor_sem_portao'), 6)
        self.assertEqual(d.get('sobreagressao_semibluff_sem_portao'), 4)
        self.assertEqual(d.get('sobreagressao_ar_sem_portao_vs_checkfold'), 3)
        self.assertEqual(d.get('sobreagressao_ar_sem_portao'), 1)
        self.assertEqual(d.get('freio_oop_conforme_regua'), 3)
        self.assertEqual(sum(d.values()), 17)
        # régua: sem overfold e sem buraco de cobertura (motor opina em 100%)
        self.assertNotIn('overfold', d)
        self.assertNotIn('abstencao_motor', d)

    def test_divergentes_batem_com_contagem(self):
        self.assertEqual(len(self.res['divergent']), 17)
        self.assertEqual(len(self.res['divergent']) + self.res['concordancia']['agree'],
                         self.res['n_spots'])

    def test_format_census_roda(self):
        txt = ca.format_census(self.res)
        self.assertIn('CENSO', txt)
        self.assertIn('PORTÃO DE VILÃO', txt)


if __name__ == '__main__':
    unittest.main()
