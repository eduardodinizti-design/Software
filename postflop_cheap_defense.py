"""Anti-over-fold por PREÇO BARATO (pós-flop) — SHADOW.

Causa (log vivo 03/12): 88 abriu UTG+1, no flop J-4-3 enfrentou um lead de 1bb
num pote de 12,5bb (pot_odds = 1/(12,5+1) = 7,4%, preço ~13,5:1) e FOLDOU.
Os guards de underpair/marginal em `postflop_advisor` (linha ~675 e o default
`MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE`) decidem SEM olhar o PREÇO — então
foldam par fraco até quando o preço é barato demais. O leak de -50k que justifica
foldar underpair (QQ em K-alto pagou ALL-IN, H2N #61) era ALL-IN = pot_odds ALTO;
um piso em `pot_odds <= CHEAP_POT_ODDS` (0,15) NUNCA toca um all-in, então o leak
fica intacto por construção.

Regra: enfrentando aposta a preço MUITO barato (pot_odds <= threshold) com PELO
MENOS UM PAR feito, a equity bruta de qualquer par supera a equity requerida ->
DEFENDE (call). Matemática de pot-odds pura: a ~15% de equity requerida, qualquer
par real está à frente dessa fração contra qualquer range que aposta.

SOMBRA: `attach_cheap_defense_shadow` só pendura `advice['cheap_call_shadow']` +
o caveat 'CHEAP_CALL_SHADOW'. NUNCA altera `recommended`, `sizing` ou `plan`.
Vira comportamento só quando ARMADO (homologado) — ver [[nvt-metodologia-preventiva]].
"""
from __future__ import annotations

# "tem pelo menos um par feito" — espelha postflop_advisor._STRONG + 'top_pair' + _MARGINAL.
_PAIR_MADE = frozenset((
    # _STRONG
    'set', 'trips', 'two_pair', 'overpair', 'straight', 'flush',
    'full_house', 'quads', 'straight_flush',
    # top pair (ramo próprio no advisor)
    'top_pair',
    # _MARGINAL
    'second_pair', 'third_pair', 'low_pair', 'underpair',
))

# Equity requerida <= 15% (preço >= ~5,7:1). Conservador de propósito: a este
# preço TODO par supera a equity requerida, e nenhum all-in/overbet chega aqui.
CHEAP_POT_ODDS = 0.15


def would_defend_cheap(made, pot_odds, recommended, to_call_bb,
                       *, threshold=CHEAP_POT_ODDS):
    """True quando o FOLD é um over-fold a preço barato: `recommended=='fold'`,
    o hero tem pelo menos um par (`made` em _PAIR_MADE), há aposta a pagar
    (to_call > 0) e o preço é barato (0 < pot_odds <= threshold)."""
    if recommended != 'fold':
        return False
    if made not in _PAIR_MADE:
        return False
    if not isinstance(pot_odds, (int, float)):
        return False
    if not isinstance(to_call_bb, (int, float)) or to_call_bb <= 0:
        return False
    return 0.0 < pot_odds <= threshold


def attach_cheap_defense_shadow(advice, *, threshold=CHEAP_POT_ODDS):
    """Pendura `advice['cheap_call_shadow']` quando o fold é barato demais.

    SHADOW PURO: devolve o MESMO dict, mutado só com a anotação e o caveat;
    nunca escreve em `recommended`/`sizing`/`plan`. Robusto a dict faltando campos.
    """
    if not isinstance(advice, dict):
        return advice
    made = advice.get('made')
    pot_odds = advice.get('pot_odds')
    rec = advice.get('recommended')
    to_call = advice.get('to_call_bb')
    if would_defend_cheap(made, pot_odds, rec, to_call, threshold=threshold):
        advice['cheap_call_shadow'] = {
            'would': 'call',
            'made': made,
            'pot_odds': pot_odds,
            'to_call_bb': to_call,
            'threshold': threshold,
            'validated': False,
        }
        cav = list(advice.get('caveats') or [])
        if 'CHEAP_CALL_SHADOW' not in cav:
            cav.append('CHEAP_CALL_SHADOW')
        advice['caveats'] = cav
    return advice
