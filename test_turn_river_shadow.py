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
        """PROVA DE INVARIÂNCIA — a decisão viva é IDÊNTICA com e sem o sidecar.
        Dois regimes, conforme o hook do sidecar esteja ou não ligado em postflop_advisor:

        (A) HOOK PRESENTE (base nativa do sidecar): troca o log_decision (neutro /
            real-que-escreve / que-explode) e assevera que advise_postflop é byte-idêntico.

        (B) HOOK AUSENTE (esta base — frente/f68 off 7cc2345; o hook vive numa linha
            divergente e postflop_advisor é READ-ONLY para a F68): o sidecar é
            DOWNSTREAM e PURO; o motor sequer o chama, então provamos que (i) o motor é
            determinístico e (ii) rodar log_decision sobre a saída do motor — gravando de
            verdade E explodindo (fail-closed) — NÃO altera a saída recomputada."""
        had = os.environ.pop('PYTEST_CURRENT_TEST', None)
        hook = getattr(pa, 'turn_river_shadow', None)
        try:
            if hook is not None:
                orig = hook.log_decision
                try:
                    for ts, hero, board, kw in self.SPOTS:
                        pa.turn_river_shadow.log_decision = lambda *a, **k: None
                        ref = pa.advise_postflop(ts, hero, board, **kw)
                        ref_snap = copy.deepcopy(ref)
                        with tempfile.TemporaryDirectory() as d:
                            pth = os.path.join(d, 't.jsonl')
                            pa.turn_river_shadow.log_decision = (
                                lambda *a, _p=pth, **k: orig(*a, **dict(k, path=_p)))
                            withx = pa.advise_postflop(ts, hero, board, **kw)
                        self.assertEqual(withx, ref_snap)        # decisão viva IDÊNTICA
                        pa.turn_river_shadow.log_decision = \
                            lambda *a, **k: (_ for _ in ()).throw(RuntimeError('boom'))
                        boom = pa.advise_postflop(ts, hero, board, **kw)
                        self.assertEqual(boom, ref_snap)
                finally:
                    pa.turn_river_shadow.log_decision = orig
            else:
                # Regime B: hook ausente. Invariância = determinismo do motor + pureza do
                # sidecar downstream (observá-lo não pode tocar a decisão viva).
                for ts, hero, board, kw in self.SPOTS:
                    ref = pa.advise_postflop(ts, hero, board, **kw)
                    ref_snap = copy.deepcopy(ref)
                    with tempfile.TemporaryDirectory() as d:
                        pth = os.path.join(d, 't.jsonl')
                        trs.reset_exception_count()
                        trs.log_decision(ref, table_state=ts, hero=hero, board=board,
                                         aggressor=kw.get('aggressor'), path=pth)
                        # sidecar que EXPLODE (path inválido): engolido, contado, saída intacta.
                        trs.log_decision(ref, table_state=ts, hero=hero, board=board,
                                         aggressor=kw.get('aggressor'),
                                         path='\x00/impossible/t.jsonl')
                    self.assertEqual(ref, ref_snap)                      # result NÃO mutado
                    self.assertEqual(pa.advise_postflop(ts, hero, board, **kw), ref_snap)
                    self.assertGreaterEqual(trs.exception_count(), 1)    # fail-closed contou
        finally:
            if had is not None:
                os.environ['PYTEST_CURRENT_TEST'] = had


class CensusRulerTests(unittest.TestCase):
    """RÉGUA HOMOLOGADA do censo F68 (classify_node): solver nos marginais · agressão-extra
    só com portão de vilão · freio vs station/desconhecido. Unitário (sem replay)."""

    def _node(self, rec, made=None, caveats=(), aggressor='hero', board=('As', 'Kd', '2c', '7h')):
        return dict(recommended=rec, made=made, caveats=list(caveats), aggressor=aggressor,
                    board=list(board), hero=['As', 'Kd'])

    def test_value_bet_is_conforme(self):
        n = self._node('bet', made='two_pair', caveats=['TURN_BARREL_VALUE'])
        c = trsa.classify_node(n)
        self.assertEqual(c['klass'], 'conforme')
        self.assertTrue(c['value'])
        self.assertFalse(c['is_bluff'])

    def test_top_pair_bet_is_value_not_bluff(self):
        # Regressão: CBET_BLUFF_BLOCKED é FREIO, não blefe; top_pair apostado é VALOR.
        n = self._node('bet', made='top_pair',
                       caveats=['TURN_BARREL_MIDDLE', 'CBET_BLUFF_BLOCKED_MULTIWAY_3OPP'])
        c = trsa.classify_node(n)
        self.assertFalse(c['is_bluff'])
        self.assertTrue(c['braked'])            # bluff_blocked conta como freio
        self.assertEqual(c['klass'], 'conforme')

    def test_bluff_barrel_without_villain_gate_is_divergente(self):
        n = self._node('bet', made='air', caveats=['TURN_BARREL_BLUFF',
                                                   'SINGLE_FRAME_NO_VILLAIN_MODEL'])
        c = trsa.classify_node(n)
        self.assertTrue(c['is_bluff'])
        self.assertFalse(c['villain_gated'])
        self.assertEqual(c['klass'], 'divergente')
        self.assertEqual(c['div_type'], 'agressao_bluff_sem_portao_de_vilao')

    def test_bluff_barrel_with_villain_read_is_conforme(self):
        n = self._node('bet', made='air', caveats=['TURN_BARREL_BLUFF', 'VILLAIN_READ_FOLD_HAPPY'])
        c = trsa.classify_node(n)
        self.assertTrue(c['villain_gated'])
        self.assertEqual(c['klass'], 'conforme')

    def test_passive_is_conforme(self):
        for rec in ('check', 'call', 'fold'):
            c = trsa.classify_node(self._node(rec, made='second_pair'))
            self.assertEqual(c['klass'], 'conforme')
            self.assertFalse(c['is_aggr'])

    def test_abstention_is_guarda(self):
        c = trsa.classify_node(self._node(None, made=None))
        self.assertEqual(c['klass'], 'abstencao_por_guarda')

    def test_structural_pendencies_flagged(self):
        n = self._node('check', made='air',
                       caveats=['EXPLORATORY_NOT_FOR_EXECUTION', 'POSTFLOP_HEURISTIC_NO_SOLVER',
                                'SINGLE_FRAME_NO_VILLAIN_MODEL'])
        c = trsa.classify_node(n)
        self.assertTrue(c['no_solver'] and c['no_villain'] and c['exploratory'])


class CensusDedupTests(unittest.TestCase):
    def test_dedup_keeps_last_per_node_and_only_turn_river(self):
        decs = [
            dict(room='r', hand_id=1, board=['As', 'Kd', '2c'], recommended='bet'),        # flop: fora
            dict(room='r', hand_id=1, board=['As', 'Kd', '2c', '7h'], recommended='check'),  # turn v1
            dict(room='r', hand_id=1, board=['As', 'Kd', '2c', '7h'], recommended='bet'),    # turn v2 (fica)
            dict(room='r', hand_id=1, board=['As', 'Kd', '2c', '7h', '9s'], recommended='call'),  # river
        ]
        nodes = trsa.dedup_tr_nodes(decs)
        self.assertEqual(len(nodes), 2)                      # só turn + river
        turn = [n for n in nodes if len(n['board']) == 4][0]
        self.assertEqual(turn['recommended'], 'bet')          # último frame do nó


if __name__ == '__main__':
    unittest.main()
