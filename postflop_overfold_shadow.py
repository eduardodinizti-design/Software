# -*- coding: utf-8 -*-
"""Pacote ANTI-OVER-FOLD pos-flop — SHADOW puro (F10, OFFLINE).

Alvo: o vazamento medido nº 1 do F3 (scorecard do guia): guia=CALL -> advisor=FOLD
em 47,0% (86/183). A localizacao (docs/frentes_1612/F10_*) mostra que o over-fold se
concentra num UNICO no:

    MADE bluff-catcher (second_pair / third_pair / low_pair) enfrentando UMA aposta
    (nao um raise conhecido), HEADS-UP, a PRECO PAGAVEL (pot_odds <= _BIG_BET 0.40),
    no FLOP ou TURN, carimbado por `MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE`.

Esse ramo do advisor (postflop_advisor.py linha ~874) folda por DEFAULT quando NAO ha
range nem read de vilao, assumindo pool que sub-blefa. O guia (a LEI) ensina CALL nesse
no: notas do corpus "Qualquer par/A-high com backdoor paga a c-bet" e "Call uma vez: o
range de check-raise tem blefes suficientes" (fixtures/guia_posflop_fixtures.json). O
ramo SOFT-FIELD do proprio advisor (`MARGINAL_DEFENDE_CAMPO_MOLE_GUIA_CAP14`, linha
~851) JA defende esse no — mas so quando soft_field=True. O pacote generaliza a defesa
para o no neutro de campo, na FREQUENCIA do MDF, mantendo as travas de seguranca.

FUNDAMENTACAO (fontes):
  - Guia pos-flop do Eduardo, notas do proprio corpus (acima) — a LEI ensina CALL.         [CITADO]
  - Guia cap.14 p.83: "top pair/par defende o barril de turn 98-100%" (ja citado no
    advisor, linha ~768) — defesa do bluff-catcher ao barril.                               [CITADO]
  - MDF (Minimum Defense Frequency), fundamentos: enfrentando aposta B no pote S, o
    defensor continua MDF = S/(S+B); nos tamanhos do no (f=0.35..0.6 -> pot_odds
    0.206..0.284) MDF = 62%..74%. O par feito (2º/3º) esta no TOPO da regiao de
    bluff-catch -> cabe 100% dentro do MDF nesse subconjunto.                               [CITADO: poker-fundamentos-posflop]

CERCA DE SEGURANCA (nunca reabre leaks conhecidos):
  - underpair EXCLUIDO (protege o call-off -50k, H2N #61).
  - RIVER EXCLUIDO (la valem o fold-seguro pool-underbluff e o hero-call proprio).
  - multiway EXCLUIDO (range de valor domina).
  - raise CONHECIDA / overbet / aposta grande EXCLUIDOS (nao e no barato de bluff-catch).
  - read PASSIVO conhecido EXCLUIDO (pool que sub-blefa -> fold segue sendo o exploit).

PENDENTE (NAO inventa numero; precisa de base de solver dedicada):
  - Pote de 3BET / squeeze (SPR baixo ~1.2): no mais duro, range de valor mais forte.       [PENDENTE]
  - Draws / air (DIRTY_OUTS / rule-of-2-and-4): decisao por implied-odds per-combo.          [PENDENTE]
  - FREQUENCIA sub-MDF por COMBO (quais combos do subconjunto defender quando MDF < 100%):
    exige solver per-no; aqui o subconjunto cabe inteiro no MDF, entao defende 100% dele.    [PENDENTE p/ sizes maiores]

SHADOW: `attach_overfold_shadow` SO pendura `advice['overfold_shadow']` + caveat
'OVERFOLD_DEFENSE_SHADOW'. NUNCA altera `recommended`/`sizing`/`plan`. O modo que
RECOMENDA call (`would_defend`) e usado SO pela medicao A/B offline — nada arma.
"""
from __future__ import annotations

try:  # thresholds/linhas canonicos do proprio advisor (fonte unica)
    from postflop_advisor import _BIG_BET_POT_ODDS, _RAISE_LINES
except Exception:  # pragma: no cover - fallback defensivo p/ import isolado
    _BIG_BET_POT_ODDS = 0.40
    _RAISE_LINES = frozenset({'raise', 'cbet_raise', 'check_raise', 'passive_turned_aggressive'})

# bluff-catchers feitos cobertos pelo pacote. underpair FICA DE FORA (carve-out -50k).
_COVERED_MADE = frozenset({'second_pair', 'third_pair', 'low_pair'})

# ruas em que o pacote atua. RIVER fica de fora (fold-seguro / hero-call proprios).
_COVERED_STREETS = frozenset({'FLOP', 'TURN'})


def would_defend(*, recommended, made, pot_odds, street, n_opp,
                 facing, villain_line, pot_type, villain_passive,
                 big_bet=_BIG_BET_POT_ODDS):
    """True quando o FOLD e um OVER-FOLD do no OF-1 e o pacote recomendaria CALL.

    Travas (todas obrigatorias):
      recommended=='fold'; made em _COVERED_MADE; FLOP/TURN; HU (n_opp==1);
      enfrentando UMA aposta (facing and villain_line not in _RAISE_LINES);
      single-raised (pot_type != 'three_bet'); preco pagavel (0<pot_odds<=big_bet);
      SEM read passivo (villain_passive is not True).
    """
    if recommended != 'fold':
        return False
    if made not in _COVERED_MADE:
        return False
    if street not in _COVERED_STREETS:
        return False
    if n_opp != 1:
        return False
    if not facing:
        return False
    if villain_line in _RAISE_LINES:
        return False
    if pot_type == 'three_bet':
        return False
    if villain_passive is True:
        return False
    if not isinstance(pot_odds, (int, float)) or not (0.0 < pot_odds <= big_bet):
        return False
    return True


def mdf(pot_odds):
    """MDF aproximado a partir do pot_odds do no. pot_odds=B/(S+2B) e f=B/S ->
    f = pot_odds/(1-2*pot_odds); MDF = S/(S+B) = 1/(1+f). Devolve a fracao de
    defesa teorica (para registro/caveat; o subconjunto feito cabe inteiro nela)."""
    po = pot_odds
    if not isinstance(po, (int, float)) or po <= 0 or po >= 0.5:
        return None
    f = po / (1.0 - 2.0 * po)
    return round(1.0 / (1.0 + f), 4)


def attach_overfold_shadow(advice, *, street, n_opp, facing, villain_line,
                           pot_type='single_raised', villain_passive=None):
    """SHADOW PURO: pendura `advice['overfold_shadow']` quando o no OF-1 e um
    over-fold defensavel. NUNCA toca recommended/sizing/plan."""
    if not isinstance(advice, dict):
        return advice
    if would_defend(recommended=advice.get('recommended'), made=advice.get('made'),
                    pot_odds=advice.get('pot_odds'), street=street, n_opp=n_opp,
                    facing=facing, villain_line=villain_line, pot_type=pot_type,
                    villain_passive=villain_passive):
        advice['overfold_shadow'] = {
            'would': 'call',
            'made': advice.get('made'),
            'pot_odds': advice.get('pot_odds'),
            'mdf': mdf(advice.get('pot_odds')),
            'node': 'OF-1_made_bluffcatcher_single_bet_HU_flop_turn',
            'basis': 'guia(LEI)+MDF; underpair/river/3bet/multiway/raise/passivo excluidos',
            'validated': False,
        }
        cav = list(advice.get('caveats') or [])
        if 'OVERFOLD_DEFENSE_SHADOW' not in cav:
            cav.append('OVERFOLD_DEFENSE_SHADOW')
        advice['caveats'] = cav
    return advice
