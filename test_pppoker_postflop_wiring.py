"""CABEAMENTO PÓS-FLOP do PPPoker (P1 — Eduardo 26/11): o caminho protobuf agora LIGA os inputs que
o cérebro (advise_postflop) já sabia usar mas chegavam mortos -> INICIATIVA (aggressor), TIPO DE POTE
(pot_type) e CAMPO MOLE (soft_field), igual ao caminho da Suprema. Antes o PPPoker passava
aggressor=None/soft_field=False e ficava PASSIVO: nunca c-betava com iniciativa (gate anti-donk) e
over-foldava 2º par. Tudo OFFLINE/sintético: sem cliente, sem rede, sem clique. Não toca estratégia
(o cérebro é o mesmo) — só o cabeamento.

Também cobre a unificação de soft_field no table_advisor (OCR) — o helper _soft_field."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)
import unittest

import protobuf_state as P
from ppp_cards import encode_card as E

_SB = 50
_BB = 2 * _SB


def _pl(seat, *, act=2, cards=None, bet=0, stack_bb=80.0, hascard=1):
    return dict(seat=seat, uid=1000 + seat, name='p%d' % seat,
                stack=int(stack_bb * _BB), bet=int(bet * _BB),
                cards=(cards or []), sit=0, act=act, hascard=hascard)


def _hu_entry(hero_act, board, hero, *, hero_is_sb=True, pot_bb=6.0, v_bet_bb=0.0, tocall_bb=0.0):
    """HU flop. hero_is_sb=True -> hero é o SB (OOP para o advisor, que usa ordem pré-flop); o vilão é o
    dealer? Não: em HU o DEALER é o SB. hero=SB -> dealer=hero. hero=BB -> dealer=vilão."""
    hero_seat, v_seat = (1, 0)
    dealer = hero_seat if hero_is_sb else v_seat
    sbseat = hero_seat if hero_is_sb else v_seat
    bbseat = v_seat if hero_is_sb else hero_seat
    return dict(ts=0, room='r',
                table=dict(dealer=dealer, sbseat=sbseat, bbseat=bbseat, sb=_SB,
                           minraise=_BB, maxraise=100 * _BB, stage=2,
                           board=[E(c) for c in board], tocall=int(tocall_bb * _BB),
                           pot=int(pot_bb * _BB)),
                players=[
                    _pl(v_seat, act=2, bet=v_bet_bb),
                    _pl(hero_seat, act=hero_act, cards=[E(hero[0]), E(hero[1])]),
                ])


def _multi_entry(hero_act, board, hero):
    """3-handed, hero no BTN (dealer=2); SB=0, BB=1. Pote MULTIWAY."""
    return dict(ts=0, room='r',
                table=dict(dealer=2, sbseat=0, bbseat=1, sb=_SB, minraise=_BB, maxraise=100 * _BB,
                           stage=2, board=[E(c) for c in board], tocall=0, pot=int(6.0 * _BB)),
                players=[_pl(0, act=2), _pl(1, act=2),
                         _pl(2, act=hero_act, cards=[E(hero[0]), E(hero[1])])])


class _Fake:
    """O advise_from_protobuf no PÓS-FLOP chama advise_postflop direto (não o advisor pré-flop);
    o advisor é só um placeholder exigido pela assinatura."""


class BuildTableStateWiring(unittest.TestCase):
    def test_aggressor_hero_quando_ultimo_ato_e_raise(self):
        # _actionType==7 (bet/raise) no hero = INICIATIVA (no instante da decisão o hero ainda não
        # agiu nesta rua -> o act dele é o raise pré-flop). Vira aggressor='hero'.
        st, _ = P.build_table_state(_hu_entry(7, ['Kh', '7s', '2d'], ['7h', '7c']))
        self.assertEqual(st['aggressor'], 'hero')

    def test_aggressor_none_quando_hero_so_pagou(self):
        # act==3 (call) -> SEM iniciativa -> None (comportamento conservador antigo, sem chutar).
        st, _ = P.build_table_state(_hu_entry(3, ['Kh', '7s', '2d'], ['7h', '7c']))
        self.assertIsNone(st['aggressor'])

    def test_pot_type_multiway_com_mais_de_dois(self):
        st, _ = P.build_table_state(_multi_entry(7, ['Kh', '7s', '2d'], ['Ad', 'Kd']))
        self.assertEqual(st['pot_type'], 'multiway')

    def test_pot_type_none_heads_up(self):
        st, _ = P.build_table_state(_hu_entry(7, ['Kh', '7s', '2d'], ['7h', '7c']))
        self.assertIsNone(st['pot_type'])

    def test_villain_line_none_explicito(self):
        # villain_line precisa de rastreio cross-frame (check-check por rua) que o protobuf stateless
        # não tem -> fica None de propósito (lacuna conhecida, não inventa).
        st, _ = P.build_table_state(_hu_entry(7, ['Kh', '7s', '2d'], ['7h', '7c']))
        self.assertIsNone(st['villain_line'])


class AggressorFlipEndToEnd(unittest.TestCase):
    """O bug diagnosticado: sem aggressor o PFR do PPPoker NUNCA c-betava no flop (gate anti-donk
    forçava check). Com o cabeamento, o PFR com mão forte c-beta; o caller segue checando (correto)."""

    def test_pfr_forte_oop_cbeta_em_vez_de_check_donk(self):
        # Set 77 em Kh7s2d, hero=SB (OOP p/ o advisor), HU, flop, to_call=0.
        on = P.advise_from_protobuf(_hu_entry(7, ['Kh', '7s', '2d'], ['7h', '7c']), _Fake(),
                                    mode='chip_ev', stage='mid')
        off = P.advise_from_protobuf(_hu_entry(3, ['Kh', '7s', '2d'], ['7h', '7c']), _Fake(),
                                     mode='chip_ev', stage='mid')
        self.assertEqual(on['recommended'], 'bet')            # PFR = c-bet de valor
        self.assertEqual(off['recommended'], 'check')          # caller = sem donk (defensor)
        self.assertIn('NO_DONK_CHECK_AS_DEFENDER', off.get('caveats') or [])

    def test_iniciativa_propagada_ao_advise_postflop(self):
        # Prova direta de que o aggressor atravessa o advise_from_protobuf: o caveat HERO_HAS_INITIATIVE
        # só aparece quando aggressor=='hero'.
        on = P.advise_from_protobuf(_hu_entry(7, ['Kh', '7s', '2d'], ['Ks', 'Qd']), _Fake(),
                                    mode='chip_ev', stage='mid')
        off = P.advise_from_protobuf(_hu_entry(3, ['Kh', '7s', '2d'], ['Ks', 'Qd']), _Fake(),
                                     mode='chip_ev', stage='mid')
        self.assertIn('HERO_HAS_INITIATIVE', on.get('caveats') or [])
        self.assertNotIn('HERO_HAS_INITIATIVE', off.get('caveats') or [])


class SoftFieldFlipEndToEnd(unittest.TestCase):
    """CAMPO MOLE unificado: o PPPoker tratava o campo como DURO (over-foldava 2º par). Agora no início
    (early/mid/pre_itm) o bluff-catch defende mais largo; FT/bolha segue conservador."""

    def test_segundo_par_paga_no_campo_mole_e_folda_no_duro(self):
        # 2º par (9) em Ah9h3d enfrentando aposta ~0.44 pote. mid=mole -> call; ft=duro -> fold.
        def rec(stage):
            e = _hu_entry(3, ['Ah', '9h', '3d'], ['Qc', '9s'], hero_is_sb=False,
                          pot_bb=10.0, v_bet_bb=4.0, tocall_bb=4.0)
            return P.advise_from_protobuf(e, _Fake(), mode='chip_ev', stage=stage)['recommended']
        self.assertEqual(rec('mid'), 'call')
        self.assertEqual(rec('ft'), 'fold')


def _hu_frame(hero_act, board, hero, *, hero_bet_bb=0.0, v_act=2, v_bet_bb=0.0,
              room='tcf', hero_is_sb=True, pot_bb=6.0):
    """Frame HU parametrizável (pré ou pós) p/ a série CROSS-FRAME: board=[] = pré-flop. Carimba o
    `room` como table_key do rastreio de iniciativa."""
    hero_seat, v_seat = (1, 0)
    dealer = hero_seat if hero_is_sb else v_seat
    sbseat = hero_seat if hero_is_sb else v_seat
    bbseat = v_seat if hero_is_sb else hero_seat
    return dict(ts=0, room=room,
                table=dict(dealer=dealer, sbseat=sbseat, bbseat=bbseat, sb=_SB,
                           minraise=_BB, maxraise=100 * _BB, stage=(0 if not board else 2),
                           board=[E(c) for c in board], tocall=0, pot=int(pot_bb * _BB)),
                players=[
                    _pl(v_seat, act=v_act, bet=v_bet_bb),
                    _pl(hero_seat, act=hero_act, bet=hero_bet_bb, cards=[E(hero[0]), E(hero[1])]),
                ])


class InitiativeCrossFrame(unittest.TestCase):
    """BUG 1 (Eduardo 26/11): a iniciativa pré-flop do PPPoker era deduzida de UM snapshot (act==7).
    Quando o `act` do hero no pós-flop NÃO é mais 7 (vem check/None), a iniciativa SUMIA -> aggressor
    None -> PISO CHECK (checava QQ/JJ/AQ IP). O rastreio cross-frame (espelha a Suprema) preserva a
    iniciativa de quem DEU RAISE pré; cold-caller NÃO vira agressor."""

    def setUp(self):
        P.reset_initiative()
        self.addCleanup(P.reset_initiative)

    def test_hero_raise_pre_mantem_iniciativa_no_flop_mesmo_com_act_nao_7(self):
        # Frame 1 (PRÉ): hero DEU RAISE (act=7, 3bb). Frame 2 (FLOP): hero act=2 (já não é 7).
        tk = 'tk_hero_pfr'
        P.build_table_state(_hu_frame(7, [], ['As', 'Ks'], hero_bet_bb=3.0, room=tk), table_key=tk)
        st, _ = P.build_table_state(_hu_frame(2, ['Kh', '7s', '2d'], ['As', 'Ks'], room=tk),
                                    table_key=tk)
        # SEM o cross-frame o act==2 daria aggressor=None (piso CHECK). COM ele = 'hero'.
        self.assertEqual(st['aggressor'], 'hero')

    def test_hero_raise_pre_cbeta_board_seco_nao_cai_no_piso_check(self):
        # Decisão ponta-a-ponta: hero PFR com SET (77 em K72). COM a iniciativa cross-frame o hero
        # c-beta de valor; SEM ela (hero act=2 e sem seed do pré) a iniciativa some -> aggressor None
        # -> cai na linha passiva (defensor checa). Prova que o cross-frame tira do piso CHECK.
        tk = 'tk_cbet'
        # SEED do pré (hero raise) só precisa alimentar o rastreio -> build_table_state (sem advisor).
        P.build_table_state(_hu_frame(7, [], ['7h', '7c'], hero_bet_bb=3.0, room=tk), table_key=tk)
        on = P.advise_from_protobuf(_hu_frame(2, ['Kh', '7s', '2d'], ['7h', '7c'], room=tk),
                                    _Fake(), mode='chip_ev', stage='mid', table_key=tk)
        self.assertEqual(on['recommended'], 'bet')
        self.assertIn('HERO_HAS_INITIATIVE', on.get('caveats') or [])
        # Contraste SEM seed (mesma mesa nova): hero act=2, sem pré rastreado -> sem iniciativa.
        P.reset_initiative('tk_cbet_noseed')
        off = P.advise_from_protobuf(_hu_frame(2, ['Kh', '7s', '2d'], ['7h', '7c'], room='tk_cbet_noseed'),
                                     _Fake(), mode='chip_ev', stage='mid', table_key='tk_cbet_noseed')
        self.assertNotIn('HERO_HAS_INITIATIVE', off.get('caveats') or [])

    def test_cold_caller_NAO_vira_agressor(self):
        # Frame 1 (PRÉ): VILÃO raisou (act=7, 3bb); hero só PAGOU (act=3, 3bb = mesma aposta).
        # Frame 2 (FLOP): hero NÃO tem iniciativa -> linha passiva (check como defensor).
        tk = 'tk_coldcall'
        P.build_table_state(_hu_frame(3, [], ['Ks', 'Qd'], hero_bet_bb=3.0, v_act=7, v_bet_bb=3.0,
                                      room=tk), table_key=tk)
        st, _ = P.build_table_state(_hu_frame(2, ['Kh', '7s', '2d'], ['Ks', 'Qd'], room=tk),
                                    table_key=tk)
        self.assertNotEqual(st['aggressor'], 'hero')     # NUNCA força agressão num cold-call
        out = P.advise_from_protobuf(_hu_frame(2, ['Kh', '7s', '2d'], ['Ks', 'Qd'], room=tk),
                                     _Fake(), mode='chip_ev', stage='mid', table_key=tk)
        self.assertNotIn('HERO_HAS_INITIATIVE', out.get('caveats') or [])


class SoftFieldHelper(unittest.TestCase):
    def test_table_advisor_soft_field_por_stage(self):
        import table_advisor as TA
        self.assertTrue(TA._soft_field('early'))
        self.assertTrue(TA._soft_field('mid'))
        self.assertTrue(TA._soft_field('pre_itm'))
        self.assertFalse(TA._soft_field('ft'))
        self.assertFalse(TA._soft_field('bubble'))
        self.assertFalse(TA._soft_field(None))


if __name__ == '__main__':
    unittest.main()
