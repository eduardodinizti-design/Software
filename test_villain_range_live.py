"""P0-3 — villain_range no caminho REAL de decisão pós-flop, SEM INVENTAR ranges.

Antes: suprema_state/protobuf_state passavam villain_range=None SEMPRE -> equity=None ->
buckets nuts/strong/value mortos ao vivo (só a percepção por CLASSE DE BOARD funcionava).
Agora villain_range_from_state deriva o range dos ranges pré-flop JÁ CALIBRADOS do advisor
(open da posição do vilão, ou flat vs o open do hero). Fora do HU single-raised (3bet pot,
multiway, sem nó) devolve MOTIVO e o pós-flop fica na Fase 1 (equity=None, como antes) —
jamais um range chutado. OFFLINE/sintético."""
import unittest

import protobuf_state as P
from ppp_cards import encode_card
from preflop_advisor import PreflopAdvisor
from preflop_context import villain_range_from_state, ctx_from_state
from test_preflop_context import open_pack, pack_open_and_call

_SB = 250000
_BB = 2 * _SB


def _ci(h):
    return [encode_card(h[0:2]), encode_card(h[2:4])]


def _state(positions, stacks, *, aggressor, pot_type=None):
    seats = {k: dict(stack_bb=stacks.get(k)) for k in positions}
    return dict(positions=positions, seats=seats, aggressor=aggressor, pot_type=pot_type,
                pot={'pot_bb': 5}, to_call={'to_call_bb': 0})


class VillainRangeFromState(unittest.TestCase):
    def test_villain_opened_hu_usa_open_range(self):
        # vilão BTN abriu; hero BB deu flat -> range de OPEN do BTN (ranges calibrados, não inventa)
        adv = PreflopAdvisor(open_pack(['AA', 'KK'], pos='BTN', stack=25))
        st = _state({'hero': 'BB', 'seat1': 'BTN'}, {'hero': 25, 'seat1': 25}, aggressor='BTN')
        combos, meta = villain_range_from_state(adv, st)
        self.assertIsNotNone(combos)
        self.assertEqual(len(combos), 12)            # AA+KK
        self.assertEqual(meta['kind'], 'open')

    def test_hero_opened_villain_flat_usa_call_range(self):
        # hero BTN abriu; vilão BB pagou -> range de FLAT do BB vs open do BTN
        adv = PreflopAdvisor(pack_open_and_call(['AA', 'KK', 'AKs'], ['QQ', 'JJ'],
                                                opener='BTN', caller='BB', stack=25))
        st = _state({'hero': 'BTN', 'seat1': 'BB'}, {'hero': 25, 'seat1': 25}, aggressor='hero')
        combos, meta = villain_range_from_state(adv, st)
        self.assertIsNotNone(combos)
        self.assertEqual(len(combos), 12)            # QQ+JJ
        self.assertEqual(meta['kind'], 'call')

    def test_three_bet_pot_nao_rende_range(self):
        adv = PreflopAdvisor(open_pack(['AA', 'KK'], pos='BTN', stack=25))
        st = _state({'hero': 'BB', 'seat1': 'BTN'}, {'hero': 25, 'seat1': 25},
                    aggressor='BTN', pot_type='three_bet')
        combos, reason = villain_range_from_state(adv, st)
        self.assertIsNone(combos)
        self.assertEqual(reason, 'NOT_SINGLE_RAISED')

    def test_multiway_nao_rende_range(self):
        adv = PreflopAdvisor(open_pack(['AA', 'KK'], pos='BTN', stack=25))
        st = _state({'hero': 'BB', 'seat1': 'BTN', 'seat2': 'CO'},
                    {'hero': 25, 'seat1': 25, 'seat2': 25}, aggressor='BTN', pot_type='multiway')
        combos, reason = villain_range_from_state(adv, st)
        self.assertIsNone(combos)
        self.assertEqual(reason, 'NOT_HEADS_UP')

    def test_sem_advisor_devolve_motivo(self):
        st = _state({'hero': 'BB', 'seat1': 'BTN'}, {'hero': 25, 'seat1': 25}, aggressor='BTN')
        self.assertEqual(villain_range_from_state(None, st), (None, 'NO_ADVISOR'))

    def test_ctx_from_state_mapeia_chaves(self):
        st = _state({'hero': 'BB', 'seat1': 'BTN'}, {'hero': 20, 'seat1': 25}, aggressor='BTN')
        ctx = ctx_from_state(st)
        self.assertTrue(ctx['heads_up'] and ctx['single_raised'])
        self.assertFalse(ctx['hero_aggressor'])
        self.assertEqual(ctx['villain_position'], 'BTN')
        self.assertEqual(ctx['hero_position'], 'BB')
        self.assertEqual(ctx['villain_stack'], 25)


class ProtobufPostflopEquityE2E(unittest.TestCase):
    """Ponta-a-ponta: o PPPoker (protobuf) agora ENTREGA equity ao advisor num HU single-raised."""

    def setUp(self):
        P.reset_initiative()
        self.addCleanup(P.reset_initiative)

    def _entry(self, board, *, hero_act, v_act, v_bet_bb, hero='AsKd', pot_bb=6):
        # HU 25bb: vilão=seat0=dealer=SB (abridor HU), hero=seat1=BB.
        return dict(ts=0, room='t', table=dict(dealer=0, sbseat=0, bbseat=1, sb=_SB, board=board,
                    pot=int(pot_bb * _BB), tocall=0),
                    players=[dict(seat=0, uid=500, name='v', stack=int(25 * _BB),
                                  bet=int(v_bet_bb * _BB), act=v_act, hascard=1, cards=[]),
                             dict(seat=1, uid=501, name='hero', stack=int(25 * _BB), bet=0,
                                  act=hero_act, hascard=1, cards=_ci(hero))])

    def test_pppoker_entrega_villain_range_e_equity(self):
        adv = PreflopAdvisor(open_pack(['AA', 'KK', 'QQ', 'AKs', 'AKo'], pos='SB', stack=25))
        # pré: vilão SB abre 2.5bb (act=7), hero paga
        P.advise_from_protobuf(self._entry([], hero_act=3, v_act=7, v_bet_bb=2.5), adv, table_key='E')
        # flop Kh7s2d: hero tem AsKd (top pair) -> deve computar equity vs o open range do SB
        board = [encode_card('Kh'), encode_card('7s'), encode_card('2d')]
        a = P.advise_from_protobuf(self._entry(board, hero_act=2, v_act=2, v_bet_bb=0, pot_bb=6),
                                   adv, table_key='E')
        self.assertIsInstance(a, dict)
        self.assertEqual(a.get('pot_type'), None)                 # single-raised HU
        src = a.get('villain_range_source') or {}
        self.assertEqual(src.get('kind'), 'open', a.get('villain_range_source'))
        self.assertIsNotNone(a.get('equity'), 'equity deveria estar viva no HU single-raised')


if __name__ == "__main__":
    unittest.main()
