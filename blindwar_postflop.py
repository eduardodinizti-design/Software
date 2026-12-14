"""BLIND WAR (SB×BB) — PÓS-FLOP (§6, heurística) — spec Henrique MTT 13/12.

Módulo MENOR e HEURÍSTICO (a spec §6 é explicitamente heurística = multiway situação E +
construção, NÃO solve). SOMBRA e STANDALONE — IMPACTO EM DECISÃO = ZERO. Governa os dois tipos
de pote do blind war e os papéis por posição (SB = OOP, BB = IP):

  - POTE LIMPADO (SB limpou e BB deu check atrás, §3/§5): ninguém tem range forte; top pair já
    é VALOR; apostas pequenas 33-50% com par bom/draws; vs aposta+call, par+draw paga, par
    fraco sem kicker folda; SPR alto com pote minúsculo.
      · SB (OOP) limpado: CHECK padrão (LEI sem donk-bet); donk só 2P+/draw forte em board baixo.
      · BB (IP) limpado: ataca os checks do SB com valor fino + semiblefe (SB desiste muito).
        [S0] fold-to-flop-bet em pote limpado = PENDENTE (marcador S0 da spec).
  - POTE ISOLADO (BB isolou, SB pagou, §5): SPR ~4-6; BB agressor com range mais forte ->
    c-bet por TEXTURA (spec de c-bet IP) COM DESCONTO de que o range do SB é largo/cheio de
    pares (afina valor fino, checa mais o miolo).

Reusa o padrão de `threebet_postflop`. As frequências aqui são GROSSAS por desenho
(source='heuristica'); as categorias de mão e textura são INPUTS (o OCR/feltro os fornece no
vivo). §9: nada aqui é solve.

[[nvt-posflop-cobertura-sem-gap]] [[nvt-regra-sem-donk-bet]] [[nvt-cash-field-limp-tutorial-2811]]
"""
from __future__ import annotations

import random

# Espaço de ações pós-flop. 'bet' por OOP em pote limpado = donk (exceção §6, board baixo 2P+).
_PF_ACTIONS = ('check', 'bet', 'call', 'fold')

# Categorias de força (INPUT do feltro).
HAND_CATS = ('two_pair_plus', 'top_pair', 'good_pair', 'strong_draw', 'weak_pair', 'air')

# §6: apostas pequenas em pote limpado (33-50%). Isolado = c-bet por textura.
LIMPED_BET_PCT = 40          # ponto médio de 33-50%
ISO_CBET_PCT = dict(dry=33, wet=50)   # c-bet IP no pote isolado, por textura (heurística)


def _norm(d):
    d = {k: max(0.0, float(d.get(k, 0.0))) for k in _PF_ACTIONS}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_postflop(dist, *, seed):
    """Sorteia ação pós-flop (determinístico por semente) sobre _PF_ACTIONS. Devolve
    (acao, registro {distribution, action, seed}). Amostrador próprio da branch."""
    norm = _norm(dist)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    chosen = _PF_ACTIONS[0]
    for k in _PF_ACTIONS:
        acc += norm.get(k, 0.0)
        if x < acc:
            chosen = k
            break
    return chosen, dict(distribution=norm, action=chosen, seed=seed)


# ====================================================================================
# POTE LIMPADO
# ====================================================================================
def limped_sb_oop(board, hand):
    """SB (OOP) em pote LIMPADO (§6). CHECK padrão (LEI sem donk-bet); DONK (bet) só com 2P+
    ou draw forte EM BOARD BAIXO (exceção explícita da spec). `board` = dict(low, high,
    paired, connected, dry). Devolve dict(distribution, size_pct, source, note)."""
    low = bool(board.get('low'))
    d = {k: 0.0 for k in _PF_ACTIONS}
    if hand in ('two_pair_plus', 'strong_draw') and low:
        d['bet'] = 1.0
        note = 'donk em board baixo com 2P+/draw forte (exceção §6)'
    else:
        d['check'] = 1.0
        note = 'check padrão (sem donk-bet; pote limpado, range capado)'
    return dict(distribution=_norm(d), size_pct=LIMPED_BET_PCT, source='heuristica', note=note)


def limped_bb_ip(board, hand, *, sb_checked=True):
    """BB (IP) em pote LIMPADO (§6). Ataca os CHECKS do SB com valor fino + semiblefe (o SB
    desiste muito): top pair/good pair/strong_draw -> aposta pequena (33-50%); ar semiblefa
    parte (SB folda demais); weak_pair/ar fraco dá check atrás.

    Facing SB bet ([S0] fold-to-flop-bet em pote limpado): marcador S0 da spec -> fold como
    PLACEHOLDER (PENDENTE calibração — ver doc). `sb_checked=False` entra nesse ramo."""
    d = {k: 0.0 for k in _PF_ACTIONS}
    if not sb_checked:
        d['fold'] = 1.0           # [S0] placeholder — PENDENTE (não é número calibrado)
        return dict(distribution=_norm(d), size_pct=LIMPED_BET_PCT, source='heuristica',
                    note='[S0] fold-to-flop-bet em pote limpado (PENDENTE calibração)')
    if hand in ('two_pair_plus', 'top_pair', 'good_pair'):
        d['bet'] = 1.0
        note = 'valor fino ataca o check do SB (aposta pequena)'
    elif hand == 'strong_draw':
        d['bet'] = 1.0
        note = 'semiblefe de draw forte (SB desiste muito)'
    elif hand == 'air':
        d['bet'], d['check'] = 0.5, 0.5
        note = 'ar: semiblefe parte, check atrás parte (SB folda demais)'
    else:  # weak_pair
        d['check'] = 1.0
        note = 'par fraco sem kicker: check atrás (realiza equity barato)'
    return dict(distribution=_norm(d), size_pct=LIMPED_BET_PCT, source='heuristica', note=note)


def limped_vs_bet_and_call(hand):
    """§6 pote limpado, enfrentando APOSTA + CALL (multiway/linha mais forte): par+draw paga;
    par fraco sem kicker FOLDA. Devolve dict(distribution, source, note)."""
    d = {k: 0.0 for k in _PF_ACTIONS}
    if hand in ('two_pair_plus', 'top_pair', 'strong_draw') or hand == 'good_pair':
        d['call'] = 1.0
        note = 'par bom/par+draw paga (pote limpado vs aposta+call)'
    else:  # weak_pair / air
        d['fold'] = 1.0
        note = 'par fraco sem kicker / ar: folda'
    return dict(distribution=_norm(d), source='heuristica', note=note)


# ====================================================================================
# POTE ISOLADO (BB isolou, SB pagou) — SPR ~4-6; BB agressor.
# ====================================================================================
def iso_spr(stack_bb):
    """SPR aproximado do pote ISOLADO (§6): ~4-6 (iso 3,25× o limp, SB paga). Devolve o ponto
    médio 5,0; grosso por desenho (heurística). Guardado p/ documentação/futuro."""
    return 5.0


def isolated_bb_aggressor(board, hand):
    """BB AGRESSOR no pote ISOLADO (§6): c-bet por TEXTURA (c-bet IP) COM DESCONTO de que o
    range do SB que pagou o iso é LARGO e cheio de PARES (afina o valor fino, checa mais o
    miolo). `board` = dict(dry, wet, high, low, paired, connected). Devolve
    dict(distribution, size_pct, spr, source, note).

    - 2P+/top pair/overpair (good_pair em board que casa): valor -> c-bet (33% seco / 50% molhado).
    - strong_draw: semiblefe -> c-bet.
    - board seco alto: range bet fino OK (SB desiste); board molhado: afina (range do SB
      cheio de pares acerta) -> miolo CHECA mais.
    - weak_pair/ar em board molhado: CHECK (desconto do range pareado do SB)."""
    dry = bool(board.get('dry'))
    size = ISO_CBET_PCT['dry'] if dry else ISO_CBET_PCT['wet']
    d = {k: 0.0 for k in _PF_ACTIONS}
    if hand in ('two_pair_plus', 'top_pair', 'good_pair'):
        d['bet'] = 1.0
        note = 'valor -> c-bet por textura (desconto: SB cheio de pares)'
    elif hand == 'strong_draw':
        d['bet'] = 1.0
        note = 'semiblefe de draw forte'
    elif hand == 'air':
        if dry:
            d['bet'], d['check'] = 0.5, 0.5
            note = 'board seco: range bet fino parte (SB desiste), check parte'
        else:
            d['check'] = 1.0
            note = 'board molhado: ar checa (range do SB pareado acerta)'
    else:  # weak_pair
        d['check'] = 1.0
        note = 'par fraco: check (afina valor fino pelo desconto do range do SB)'
    return dict(distribution=_norm(d), size_pct=size, spr=iso_spr(0), source='heuristica',
                note=note)
