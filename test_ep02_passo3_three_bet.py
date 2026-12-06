"""E-P0-2 (Passo 3): pote 3bet ALCANÇÁVEL no vivo. Testa a CLASSIFICAÇÃO nos dois
construtores (Suprema + protobuf) + o portão por SPR no advisor. Tudo OFFLINE/sintético.

Defesa anti-sombra-Stable: insere o DIRETÓRIO DESTE ARQUIVO no início do sys.path ANTES
de importar, e afirma o símbolo NOVO (_InitiativeTracker.preflop_raises) — se o import
resolvesse para o Stable (sem o fix), o assert falha em vez de testar o código errado."""
import os
import sys
_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

import unittest

import postflop_advisor
import protobuf_state as P
import suprema_state as S
from postflop_advisor import advise_postflop
from ppp_cards import encode_card


def _local(mod):
    """True se o módulo veio DESTE worktree (não da sombra Stable)."""
    try:
        return os.path.dirname(os.path.abspath(mod.__file__)) == _HERE
    except Exception:
        return False


# TRAVA anti-sombra: na SUÍTE COMPLETA, outro teste pode inserir o Stable no sys.path e importar
# estes módulos ANTES (sys.modules cacheia o 1º import). Por classe, SKIP (com motivo) quando o
# módulo não veio do worktree -> nunca testa a sombra em silêncio; ISOLADO eles rodam e provam o fix.
# O símbolo novo preflop_raises confirma o protobuf do worktree quando ele é local.
_S_LOCAL = _local(S)
_P_LOCAL = _local(P) and hasattr(P._InitiativeTracker, 'preflop_raises')
_PA_LOCAL = _local(postflop_advisor)

_SB = 250000
_BB = 2 * _SB


# ---------------- Protobuf (cross-frame) ----------------
def _ppl(seat, stack_bb, *, bet_bb=0.0, act=0, cards=None, uid=None):
    return dict(seat=seat, uid=uid or (1000 + seat), name='v',
                stack=int(stack_bb * _BB), bet=int(bet_bb * _BB),
                cards=(cards or []), sit=0, act=act, hascard=1)


def _pentry(players, *, dealer=2, sbseat=2, bbseat=3, board=None):
    t = dict(dealer=dealer, sbseat=sbseat, bbseat=bbseat, sb=_SB)
    if board:
        t['board'] = board
    return dict(ts=0, room='r', players=players, table=t)


def _pc(h):
    return [encode_card(h[0:2]), encode_card(h[2:4])]


_FLOP = [encode_card('2c'), encode_card('7d'), encode_card('Kh')]


@unittest.skipUnless(_P_LOCAL, 'sombra-Stable: protobuf_state não veio do worktree (sys.modules cache)')
class ProtobufClassify(unittest.TestCase):
    def setUp(self):
        P.reset_initiative()

    def _hero_v(self, *, hero_bet, v_bet, hero_act, v_act, board=None, third=False):
        pl = [_ppl(2, 40, bet_bb=hero_bet, act=hero_act, cards=_pc('AsKd'), uid=2),
              _ppl(3, 40, bet_bb=v_bet, act=v_act, uid=3)]
        if third:
            pl.append(_ppl(4, 40, bet_bb=v_bet, act=v_act, uid=4))
            return _pentry(pl, dealer=2, sbseat=3, bbseat=4, board=board)   # 3-handed: SB/BB != BTN
        return _pentry(pl, board=board)

    def test_hu_2_raises_three_bet(self):
        k = 'tA'
        # open (hero raise 2.5bb), depois 3bet (vilão 8bb) — 2 raises OBSERVADOS cross-frame
        P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=1.0, hero_act=7, v_act=9), table_key=k)
        P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=8.0, hero_act=3, v_act=7), table_key=k)
        self.assertEqual(P._INITIATIVE.preflop_raises(k), 2)
        st, _ = P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=8.0, hero_act=3, v_act=7, board=_FLOP), table_key=k)
        self.assertIsNotNone(st, 'construtor abstido')
        self.assertEqual(st['pot_type'], 'three_bet')

    def test_single_raise_none(self):
        k = 'tB'
        P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=1.0, hero_act=7, v_act=9), table_key=k)
        self.assertEqual(P._INITIATIVE.preflop_raises(k), 1)
        st, _ = P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=2.5, hero_act=7, v_act=3, board=_FLOP), table_key=k)
        self.assertIsNotNone(st)
        self.assertIsNone(st['pot_type'])

    def test_multiway_vence_three_bet(self):
        k = 'tC'
        # 2 raises observados MAS 3 na mão -> precedência multiway
        P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=1.0, hero_act=7, v_act=9, third=True), table_key=k)
        P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=8.0, hero_act=3, v_act=7, third=True), table_key=k)
        self.assertGreaterEqual(P._INITIATIVE.preflop_raises(k), 2)
        st, _ = P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=8.0, hero_act=3, v_act=7, board=_FLOP, third=True), table_key=k)
        self.assertIsNotNone(st)
        self.assertEqual(st['pot_type'], 'multiway')

    def test_single_snapshot_offline_none(self):
        k = 'tD'
        # entra direto no FLOP (sem observar o pré) -> raise_count 0 -> None
        st, _ = P.build_table_state(self._hero_v(hero_bet=0.0, v_bet=0.0, hero_act=0, v_act=0, board=_FLOP), table_key=k)
        self.assertIsNotNone(st)
        self.assertEqual(P._INITIATIVE.preflop_raises(k), 0)
        self.assertIsNone(st['pot_type'])

    def test_re_leitura_nao_conta_duas_vezes(self):
        k = 'tE'
        P.build_table_state(self._hero_v(hero_bet=2.5, v_bet=1.0, hero_act=7, v_act=9), table_key=k)
        f3 = self._hero_v(hero_bet=2.5, v_bet=8.0, hero_act=3, v_act=7)
        P.build_table_state(f3, table_key=k)
        P.build_table_state(f3, table_key=k)   # MESMO 3bet reobservado
        P.build_table_state(f3, table_key=k)
        self.assertEqual(P._INITIATIVE.preflop_raises(k), 2)   # não virou 3/4


# ---------------- Suprema (stateful) ----------------
def _su(seat, uid, *, cr, chips=0, cards=None, role=0, sitout=False):
    return str(uid), dict(seat=seat, uid=uid, coins=10000, cards=(cards if cards is not None else None),
                          chips=chips, chips_round=cr, sitout=sitout, role=role)


def _move(*recs):
    return {"event": "moveturn", "data": {"game_seat": dict(recs)}}


def _info(shared, gamers=2):
    return {"event": "gameinfo", "data": {"game_info": {"gamers_count": gamers, "dealer_seat": 2,
                                                        "shared_cards": shared, "pot": 0, "state": 3}}}


_SU_FLOP = [36, 59, 39]   # 4c Jh 7c


@unittest.skipUnless(_S_LOCAL, 'sombra-Stable: suprema_state não veio do worktree (sys.modules cache)')
class SupremaClassify(unittest.TestCase):
    def _open(self):
        return _move(_su(2, 100, cr=1000, chips=1000, cards=[78, 62]),   # hero AA abre 2bb
                     _su(3, 101, cr=500, chips=500))                     # vilão BB

    def _threebet(self):
        return _move(_su(2, 100, cr=1000, chips=1000, cards=[78, 62]),
                     _su(3, 101, cr=4000, chips=4000))                   # vilão 3bet 8bb

    def test_hu_2_raises_three_bet(self):
        t = S.SupremaTable(bb_chips=500)
        t.feed_json(_info([]))
        t.feed_json(self._open())
        t.feed_json(self._threebet())
        self.assertEqual(t._pf_raise_count, 2)
        t.feed_json(_info(_SU_FLOP))
        st, hero = t.to_table_state()
        self.assertIsNotNone(st, 'abstido: %r' % (hero,))
        self.assertEqual(st['pot_type'], 'three_bet')

    def test_single_raise_none(self):
        t = S.SupremaTable(bb_chips=500)
        t.feed_json(_info([]))
        t.feed_json(self._open())
        self.assertEqual(t._pf_raise_count, 1)
        t.feed_json(_info(_SU_FLOP))
        st, _ = t.to_table_state()
        self.assertIsNotNone(st)
        self.assertIsNone(st['pot_type'])

    def test_multiway_vence(self):
        t = S.SupremaTable(bb_chips=500)
        t.feed_json(_info([], gamers=3))
        t.feed_json(_move(_su(2, 100, cr=1000, chips=1000, cards=[78, 62]),
                          _su(3, 101, cr=500, chips=500),
                          _su(6, 102, cr=500, chips=500)))
        t.feed_json(_move(_su(2, 100, cr=1000, chips=1000, cards=[78, 62]),
                          _su(3, 101, cr=4000, chips=4000),
                          _su(6, 102, cr=4000, chips=4000)))
        self.assertGreaterEqual(t._pf_raise_count, 2)
        t.feed_json(_info(_SU_FLOP))
        st, _ = t.to_table_state()
        self.assertIsNotNone(st)
        self.assertEqual(st['pot_type'], 'multiway')

    def test_entrou_no_posflop_none(self):
        # board JÁ presente quando chega o 1º moveturn -> loop pré não roda -> raise_count 0
        t = S.SupremaTable(bb_chips=500)
        t.feed_json(_info(_SU_FLOP))
        t.feed_json(_move(_su(2, 100, cr=0, chips=4000, cards=[78, 62]),
                          _su(3, 101, cr=0, chips=4000)))
        # mesmo ciclo de vida de _pf_max_bet: só existe após 1º incremento -> getattr (produção idem)
        self.assertEqual(getattr(t, '_pf_raise_count', 0), 0)
        st, _ = t.to_table_state()
        self.assertIsNotNone(st)
        self.assertIsNone(st['pot_type'])

    def test_re_leitura_nao_conta_duas_vezes(self):
        t = S.SupremaTable(bb_chips=500)
        t.feed_json(_info([]))
        t.feed_json(self._open())
        t.feed_json(self._threebet())
        t.feed_json(self._threebet())   # MESMO 3bet reobservado
        self.assertEqual(t._pf_raise_count, 2)


# ---------------- Advisor: portão por SPR (AC-5) ----------------
def _st(pot, to_call, stack=40.0):
    return dict(pot=dict(pot_bb=pot), to_call=dict(to_call_bb=to_call),
                seats=dict(hero=dict(stack_bb=stack, occupied=True)),
                positions=dict(hero='BTN'))


@unittest.skipUnless(_PA_LOCAL, 'sombra-Stable: postflop_advisor não veio do worktree (sys.modules cache)')
class SprGate(unittest.TestCase):
    HERO = ['As', 'Kc']
    BOARD = ['Ad', '9h', '3d']     # top pair aces

    def test_spr_presente_roda_branch(self):
        # spr = 20/8 = 2.5 (<=4) -> top pair comete no ramo 3bet
        r = advise_postflop(_st(8, 2, 20), self.HERO, self.BOARD, pot_type='three_bet')
        self.assertIn('TOP_PAIR_COMMITS_LOW_SPR', r['caveats'])
        self.assertEqual(r['recommended'], 'call')

    def test_spr_none_rebaixa_identico_a_base(self):
        # stack None -> spr None -> 'three_bet' rebaixado p/ None ANTES do dispatch:
        # decisão deve ser IDÊNTICA à base (pot_type=None), não a do ramo 3bet.
        demoted = advise_postflop(_st(10, 2, None), self.HERO, self.BOARD, pot_type='three_bet')
        base = advise_postflop(_st(10, 2, None), self.HERO, self.BOARD, pot_type=None)
        self.assertEqual(demoted, base)
        self.assertNotIn('TOP_PAIR_COMMITS_LOW_SPR', demoted.get('caveats', []))


if __name__ == '__main__':
    unittest.main()
