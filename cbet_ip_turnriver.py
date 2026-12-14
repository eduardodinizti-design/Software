"""C-BET EM POSIÇÃO — TURN e RIVER em pote single-raised (§6, HEURÍSTICA) — Henrique MTT 13/12.

Módulo MENOR e HEURÍSTICO: a spec §6 é explicitamente heurística (caps.12/14 nos ramos; a
ÁRVORE do solve não tem raise no turn — limite declarado). SOMBRA e STANDALONE — IMPACTO EM
DECISÃO = ZERO. Governa o 2º/3º barril por CLASSE × (o turn/river mudou o board?) × preço.

Reusa o amostrador e o SPR de `cbet_ip_policy` (mesmo branch; não é import de outra branch).
As frequências aqui são GROSSAS por desenho (source='heuristica'): onde a spec diz "continua
com valor" usamos a ação dominante; mixes só onde a spec sugere (barril seletivo / blefe de
river só com bloqueador). As categorias de mão e a textura do turn são INPUTS (o feltro/OCR
as fornece no vivo); este módulo só mapeia categoria -> distribuição heurística.

§9: nada aqui é solve. O check-raise no turn NÃO tem solve (spec) -> por construção FORTE:
TP vira bluff catcher e decide pelo PREÇO (cap.14); 2P+ continua.

[[henrique-guia-posflop]] [[nvt-teoria-cbet-vs-bb-implementada]] [[nvt-river-posicao]]
"""
from __future__ import annotations

from cbet_ip_policy import sample_action as _sample, spr_single_raised  # noqa: F401

# ====================================================================================
# §6 TURN — 2º barril. Ações (check/bet). Size do barril de valor 55-66% do pote (mid 60).
# ====================================================================================
_TR_ACTIONS = ('check', 'bet')

TURN_BARREL_SIZE = {'low': 55, 'high': 66, 'mid': 60, 'source': 'heuristica'}

# Classes que SEGUEM barrilando valor no turn que não muda nada (2P+, set, straight, overpair).
_TURN_VALUE = {'straight_plus', 'set', 'two_pair', 'overpair'}
# Draws que pegaram equity -> semibarril (flush draw, combo draw). §6.
_TURN_DRAW = {'flush_draw', 'combo_draw'}
# Blefe que só barrila na carta que MUDA o board (overcard / completa a NOSSA draw): ar/overcards.
_TURN_BLUFF_IF_CHANGE = {'a_high', 'two_overcards', 'air'}
# O MEIO dá check (bet-check-bet): par médio/baixo, gutshot, TP fraco.
_TURN_GIVEUP = {'mid_pair', 'low_pair', 'gutshot', 'tp_weak_kicker', 'mid_pair_draw'}


def role_turn(hand_class, *, turn_changes_board=False):
    """PAPEL no turn (§6): 'barrel' (valor/draw segue), 'barrel_if_change' (blefe só se o turn
    mudou o board), 'barrel_if_blank' (TP bom barrila em turn branco), 'check'. source='heuristica'."""
    if hand_class in _TURN_VALUE or hand_class in _TURN_DRAW:
        return 'barrel'
    if hand_class == 'tp_good_kicker':
        return 'barrel_if_blank'
    if hand_class in _TURN_BLUFF_IF_CHANGE:
        return 'barrel_if_change'
    return 'check'


def turn_second_barrel(hand_class, *, turn_changes_board=False, seed=0):
    """Distribuição do 2º barril (§6) + sorteio. Ações: check/bet. O barril de valor sai ~60%
    do pote (TURN_BARREL_SIZE). Blefe só barrila na carta que muda o board; TP bom barrila em
    turn BRANCO (não muda nada) e checa em turn de scare. source='heuristica'."""
    role = role_turn(hand_class, turn_changes_board=turn_changes_board)
    if role == 'barrel':
        d = {'check': 0.0, 'bet': 1.0}
    elif role == 'barrel_if_blank':
        d = {'check': 1.0, 'bet': 0.0} if turn_changes_board else {'check': 0.0, 'bet': 1.0}
    elif role == 'barrel_if_change':
        d = {'check': 0.0, 'bet': 1.0} if turn_changes_board else {'check': 1.0, 'bet': 0.0}
    else:
        d = {'check': 1.0, 'bet': 0.0}
    action, rec = _sample(d, seed=seed, actions=_TR_ACTIONS)
    rec.update(role=role, hand_class=hand_class, turn_changes_board=bool(turn_changes_board),
               size_pct=(TURN_BARREL_SIZE['mid'] if action == 'bet' else 0.0),
               source='heuristica')
    return rec


# ====================================================================================
# §6 RIVER (cap.13). Quem pagou flop e turn branco: range = par/draw. River = valor com 2P+ e
# TP bom SELETIVO; blefe de river SÓ com bloqueador do draw que FALHOU. O meio dá check.
# ====================================================================================
_RIVER_VALUE = {'straight_plus', 'set', 'two_pair', 'overpair'}        # valor grosso
_RIVER_THIN_VALUE = {'tp_good_kicker'}                                 # valor fino SELETIVO


def role_river(hand_class, *, draw_failed_blocker=False):
    """PAPEL no river (§6/cap.13): 'value' (2P+), 'thin_value' (TP bom seletivo),
    'bluff_if_blocker' (só com bloqueador do draw que falhou), 'check'. source='heuristica'."""
    if hand_class in _RIVER_VALUE:
        return 'value'
    if hand_class in _RIVER_THIN_VALUE:
        return 'thin_value'
    if draw_failed_blocker and hand_class in ('a_high', 'two_overcards', 'air',
                                              'gutshot', 'flush_draw'):
        return 'bluff_if_blocker'
    return 'check'


def river_bet(hand_class, *, draw_failed_blocker=False, seed=0):
    """Distribuição do 3º barril / river (§6) + sorteio. Ações: check/bet. Valor 2P+ aposta;
    TP bom é valor fino SELETIVO (mistura 60/40 bet/check — construção dentro da heurística);
    blefe só com bloqueador do draw que falhou. source='heuristica'."""
    role = role_river(hand_class, draw_failed_blocker=draw_failed_blocker)
    if role == 'value':
        d = {'check': 0.0, 'bet': 1.0}
    elif role == 'thin_value':
        d = {'check': 0.40, 'bet': 0.60}          # seletivo (heurística)
    elif role == 'bluff_if_blocker':
        d = {'check': 0.0, 'bet': 1.0}
    else:
        d = {'check': 1.0, 'bet': 0.0}
    action, rec = _sample(d, seed=seed, actions=_TR_ACTIONS)
    rec.update(role=role, hand_class=hand_class, draw_failed_blocker=bool(draw_failed_blocker),
               source='heuristica')
    return rec


# ====================================================================================
# §6 CHECK-RAISE NO TURN — SEM SOLVE (a árvore não tem raise no turn, limite declarado). Por
# construção FORTE (cap.14): 2P+ continua; TP vira BLUFF CATCHER e decide pelo PREÇO. O preço é
# a equity necessária p/ pagar (to_call/(pote+to_call)); TP paga se a equity estimada >= preço.
# ====================================================================================
_XRT_ACTIONS = ('fold', 'call', 'raise')

# Equity estimada grossa do TP como bluff catcher no river/turn vs o check-raise (cap.14).
TP_BLUFFCATCH_EQUITY = 0.30         # heurística: TP ~30% vs o range de check-raise do turn
_XRT_CONTINUE = {'straight_plus', 'set', 'two_pair', 'overpair'}


def price_to_continue(to_call_bb, pot_before_call_bb):
    """Preço (equity mínima) p/ pagar: to_call/(pote+to_call). Igual às outras políticas."""
    tc = float(to_call_bb)
    pot = float(pot_before_call_bb)
    return tc / (pot + tc) if (pot + tc) > 0 else 1.0


def turn_checkraise_response(hand_class, *, price=None, to_call_bb=None,
                             pot_before_call_bb=None, tp_equity=TP_BLUFFCATCH_EQUITY, seed=0):
    """Resposta ao check-raise do BB no TURN (§6, sem solve -> construção forte). Ações:
    fold/call/raise. 2P+ continua (call-lean, com algum raise); TP = bluff catcher: paga se a
    equity estimada (`tp_equity`) >= preço, senão folda. Dá `price` direto OU
    (to_call_bb, pot_before_call_bb). Demais classes foldam. source='heuristica'."""
    if price is None and to_call_bb is not None and pot_before_call_bb is not None:
        price = price_to_continue(to_call_bb, pot_before_call_bb)
    if hand_class in _XRT_CONTINUE:
        role = 'continue'
        d = {'fold': 0.0, 'call': 0.70, 'raise': 0.30}
    elif hand_class in ('tp_good_kicker', 'tp_weak_kicker'):
        role = 'bluffcatch'
        if price is not None and float(tp_equity) >= float(price):
            d = {'fold': 0.0, 'call': 1.0, 'raise': 0.0}
        else:
            d = {'fold': 1.0, 'call': 0.0, 'raise': 0.0}
    else:
        role = 'fold'
        d = {'fold': 1.0, 'call': 0.0, 'raise': 0.0}
    action, rec = _sample(d, seed=seed, actions=_XRT_ACTIONS)
    rec.update(role=role, hand_class=hand_class, price=price, tp_equity=float(tp_equity),
               source='heuristica')
    return rec
