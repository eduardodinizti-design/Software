"""P0-2 — IDENTIFICAÇÃO DE POTES 3-BET no caminho REAL de decisão (ao vivo).

Antes: ambos os caminhos vivos faziam `pot_type = 'multiway' if >2 else None` -> NUNCA
marcavam `three_bet` -> o ramo HU 3bet-pot do advisor (SPR/ranges menores) e as portas de
c-bet/barril que EXCLUEM 3bet pot ficavam MORTAS ao vivo. Agora contam os RAISES pré-flop
(open=1, 3bet=2...) e marcam three_bet em HU com >=2. Espelha hand_history._decision_context.
Invariante de segurança: NUNCA superconta (call não escala o topo) -> jamais vira um pote
single-raised em three_bet; subcontar (perder nível entre frames) cai p/ single_raised (atual).
OFFLINE/sintético."""
import unittest

import protobuf_state as P
from ppp_cards import encode_card
from suprema_state import SupremaTable

_SB = 250000
_BB = 2 * _SB


def _ci(h):
    return [encode_card(h[0:2]), encode_card(h[2:4])]


# ---------- PROTOBUF (stateless, cross-frame) ----------
class ProtobufPotType3bet(unittest.TestCase):
    def setUp(self):
        P.reset_initiative()
        self.addCleanup(P.reset_initiative)

    def _pre(self, hero_act, hero_bet_bb, *, v_bet_bb=0.0, v_act=0, hero='AsKd'):
        return dict(ts=0, room='t', table=dict(dealer=0, sbseat=0, bbseat=1, sb=_SB, board=[]),
                    players=[dict(seat=0, uid=500, name='hero', stack=100 * _BB,
                                  bet=int(hero_bet_bb * _BB), act=hero_act, hascard=1, cards=_ci(hero)),
                             dict(seat=1, uid=501, name='v', stack=100 * _BB,
                                  bet=int(v_bet_bb * _BB), act=v_act, hascard=1, cards=[])])

    def _flop(self, hero='AsKd'):
        return dict(ts=0, room='t', table=dict(dealer=0, sbseat=0, bbseat=1, sb=_SB,
                    board=[encode_card('Kh'), encode_card('7s'), encode_card('2d')], tocall=0, pot=18 * _BB),
                    players=[dict(seat=0, uid=500, name='hero', stack=100 * _BB, bet=0, act=2,
                                  hascard=1, cards=_ci(hero)),
                             dict(seat=1, uid=501, name='v', stack=100 * _BB, bet=0, act=2,
                                  hascard=1, cards=[])])

    def test_single_raised_e_None(self):
        # hero abre 3bb; vilão PAGA (act=3, mesma aposta) -> 1 raise -> NÃO é 3bet pot
        P.build_table_state(self._pre(7, 3.0), table_key='S')
        P.build_table_state(self._pre(3, 3.0, v_bet_bb=3.0, v_act=3), table_key='S')
        st, _ = P.build_table_state(self._flop(), table_key='S')
        self.assertEqual(P._INITIATIVE.preflop_raises('S'), 1)
        self.assertIsNone(st['pot_type'])

    def test_three_bet_pot_HU(self):
        # hero abre 3bb (raise 1); vilão 3beta p/ 9bb (act=7, raise 2) -> three_bet
        P.build_table_state(self._pre(7, 3.0), table_key='T')
        P.build_table_state(self._pre(3, 3.0, v_bet_bb=9.0, v_act=7), table_key='T')
        st, _ = P.build_table_state(self._flop(), table_key='T')
        self.assertEqual(P._INITIATIVE.preflop_raises('T'), 2)
        self.assertEqual(st['pot_type'], 'three_bet')

    def test_4bet_tambem_e_three_bet(self):
        # open(3) -> 3bet(9) -> 4bet(22): 3 escaladas -> ainda categoria 3bet pot
        P.build_table_state(self._pre(7, 3.0), table_key='F')
        P.build_table_state(self._pre(3, 3.0, v_bet_bb=9.0, v_act=7), table_key='F')
        P.build_table_state(self._pre(7, 22.0, v_bet_bb=9.0, v_act=2), table_key='F')
        st, _ = P.build_table_state(self._flop(), table_key='F')
        self.assertGreaterEqual(P._INITIATIVE.preflop_raises('F'), 2)
        self.assertEqual(st['pot_type'], 'three_bet')

    def test_multiway_domina_sobre_3bet(self):
        # 3 jogadores na mão + 2 raises -> multiway (não three_bet)
        P.reset_initiative()
        # 3-handed: BTN=2, SB=0, BB=1 (posições distintas/adjacentes p/ não abster)
        tbl = dict(dealer=2, sbseat=0, bbseat=1, sb=_SB, board=[])
        pre = dict(ts=0, room='t', table=tbl, players=[
            dict(seat=2, uid=502, name='h', stack=100 * _BB, bet=int(3 * _BB), act=7, hascard=1, cards=_ci('AsKd')),
            dict(seat=0, uid=500, name='v1', stack=100 * _BB, bet=int(9 * _BB), act=7, hascard=1, cards=[]),
            dict(seat=1, uid=501, name='v2', stack=100 * _BB, bet=int(9 * _BB), act=3, hascard=1, cards=[])])
        P.build_table_state(pre, table_key='M')
        flop = dict(ts=0, room='t', table=dict(dealer=2, sbseat=0, bbseat=1, sb=_SB,
                    board=[encode_card('Kh'), encode_card('7s'), encode_card('2d')], pot=27 * _BB),
                    players=[dict(seat=2, uid=502, name='h', stack=100 * _BB, bet=0, act=2, hascard=1, cards=_ci('AsKd')),
                             dict(seat=0, uid=500, name='v1', stack=100 * _BB, bet=0, act=2, hascard=1, cards=[]),
                             dict(seat=1, uid=501, name='v2', stack=100 * _BB, bet=0, act=2, hascard=1, cards=[])])
        st, _ = P.build_table_state(flop, table_key='M')
        self.assertEqual(st['pot_type'], 'multiway')

    def test_mao_nova_zera_contagem(self):
        P.build_table_state(self._pre(7, 3.0), table_key='N')
        P.build_table_state(self._pre(3, 3.0, v_bet_bb=9.0, v_act=7), table_key='N')
        self.assertEqual(P._INITIATIVE.preflop_raises('N'), 2)
        # mão nova (cartas do hero mudam -> board vazio de novo): zera
        P.build_table_state(self._pre(2, 0.0, hero='QdQc'), table_key='N')
        self.assertEqual(P._INITIATIVE.preflop_raises('N'), 0)


# ---------- SUPREMA (stateful, stream de chips_round) ----------
class SupremaPotType3bet(unittest.TestCase):
    def _mk(self, bb_chips=500):
        return SupremaTable(bb_chips=bb_chips)

    def _pre_bet(self, t, seat, uid, chips_round, cards=None, role=0):
        t.feed_json({"route": "onMsg", "event": "moveturn", "data": {"game_seat": {
            str(uid): {"seat": seat, "uid": uid, "coins": 10000,
                       "cards": (cards if cards is not None else [0, 0]),
                       "chips_round": chips_round, "sitout": False, "role": role}}}})

    def test_conta_open_e_3bet(self):
        # open 3bb (1500) depois 3bet 9bb (4500) -> _pf_raises == 2
        t = self._mk()
        t.feed_json({"route": "onMsg", "event": "gameinfo",
                     "data": {"game_info": {"gamers_count": 2, "dealer_seat": 2, "shared_cards": [], "pot": 750, "state": 3}}})
        self._pre_bet(t, 2, 1754193, 1500, cards=[78, 62])   # hero abre 3bb
        self._pre_bet(t, 3, 388769, 4500)                    # vilão 3beta 9bb
        self.assertEqual(getattr(t, '_pf_raises', 0), 2)

    def test_call_nao_conta(self):
        # open 3bb; call 3bb (mesmo topo) -> só 1 raise
        t = self._mk()
        t.feed_json({"route": "onMsg", "event": "gameinfo",
                     "data": {"game_info": {"gamers_count": 2, "dealer_seat": 2, "shared_cards": [], "pot": 750, "state": 3}}})
        self._pre_bet(t, 2, 1754193, 1500, cards=[78, 62])
        self._pre_bet(t, 3, 388769, 1500)                    # call (não escala o topo)
        self.assertEqual(getattr(t, '_pf_raises', 0), 1)

    def test_multiway_mapeia_multiway(self):
        # 3-handed (fixture clássico) -> len(in_hand)>2 -> multiway, independente de raises
        from test_suprema_state import _preflop_AA_btn
        t = _preflop_AA_btn()
        t.feed_json({"route": "onMsg", "event": "gameinfo",
                     "data": {"game_info": {"dealer_seat": 2, "shared_cards": [36, 59, 39],
                                            "pot": 3000, "state": 4}}})
        st, _ = t.to_table_state()
        self.assertIsNotNone(st)
        self.assertEqual(st['pot_type'], 'multiway')

    def test_nova_mao_zera_pf_raises(self):
        t = self._mk()
        t.feed_json({"route": "onMsg", "event": "gameinfo",
                     "data": {"game_info": {"gamers_count": 2, "dealer_seat": 2, "shared_cards": [], "pot": 750, "state": 3}}})
        self._pre_bet(t, 2, 1754193, 1500, cards=[78, 62])
        self._pre_bet(t, 3, 388769, 4500)
        self.assertEqual(t._pf_raises, 2)
        t.feed_json({"event": "gamestart", "data": {"game_info": {"game_counter": 99}}})  # mão NOVA
        self.assertEqual(t._pf_raises, 0)


if __name__ == "__main__":
    unittest.main()
