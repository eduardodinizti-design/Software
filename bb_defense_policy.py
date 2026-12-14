"""DEFESA DO BB vs C-BET (PARTE B) — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec Henrique
MTT 13/12.

CENÁRIO: o herói é o BB e tomou a C-BET (pote single-raised, 40bb). SOLVER (cap.6, 40bb):
vs c-bet 35% o herói Call/Raise/Fold por textura; vs c-bet 55% a defesa encolhe e o raise
sobe de size. O raise é composto por valor (set/2P/sequência) + draws fortes nas texturas
baixas/monótonas; no pareado o raise é fino de valor.

DOUTRINA (§0, espelha squeeze v3 / 3bet v1): política = DISTRIBUIÇÃO de ações, nunca veredito
puro. O motor AMOSTRA a distribuição e REGISTRA (distribuição, ação sorteada, semente,
textura, perfil) para auditoria de frequência no replay.

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no cérebro vivo. IMPACTO EM DECISÃO = ZERO.

§9 — PROVENIÊNCIA:
  - `source='solver'`  : a tabela de defesa vs 35% (cap.6, 40bb) é publicada por textura.
  - `source='guia'`    : raise=4× (vs 35%) / 3,3× (vs 55%); sequência+ sobe 91-100%.
  - `source='construcao'` : a defesa vs 55% por textura (a spec só dá o size e o share de
    sequência+); a composição combo-a-combo do raise; os ramos B1/B2. Marcado PENDENTE.

[[nvt-henrique-hud-tags-iniciativa-1312]] [[nvt-teoria-cbet-vs-bb-implementada]]
[[nvt-cobertura-referencia-autoridade]] [[nvt-solver-sb40-shadow]]
"""
from __future__ import annotations

import random

# ====================================================================================
# §B TABELA DE DEFESA vs C-BET 35% (SOLVER 40bb, nosso raise=4×). Por textura do board:
# Call / Raise / Fold. Números EXATOS da spec -> source='solver'. Somam 1.
# ====================================================================================
_ACTIONS = ('fold', 'call', 'raise')

# rótulos de textura da PARTE B (defesa do BB) — categoria de carta alta do board
TEX_A_HIGH = 'a_high'        # A-alto
TEX_KQ_HIGH = 'kq_high'      # K/Q-alto
TEX_JT_HIGH = 'jt_high'      # J/T-alto
TEX_LOW = 'low'              # baixo (<=9)
TEX_PAIRED = 'paired'        # pareado
TEX_MONOTONE = 'monotone'    # monótono

DEFENSE_35 = {
    TEX_A_HIGH:   {'call': 0.33, 'raise': 0.13, 'fold': 0.54},
    TEX_KQ_HIGH:  {'call': 0.38, 'raise': 0.17, 'fold': 0.44},
    TEX_JT_HIGH:  {'call': 0.42, 'raise': 0.19, 'fold': 0.39},
    TEX_LOW:      {'call': 0.44, 'raise': 0.21, 'fold': 0.35},
    TEX_PAIRED:   {'call': 0.16, 'raise': 0.22, 'fold': 0.62},
    TEX_MONOTONE: {'call': 0.47, 'raise': 0.22, 'fold': 0.31},
}

# §B SIZES do raise (source='guia'): vs 35% o raise = 4×; vs 55% = 3,3×. Múltiplo do c-bet.
RAISE_MULT = {35: 4.0, 55: 3.3}

# §B vs 55% a sequência+ (straight ou melhor) aumenta para 91-100% de raise (mid 0,955).
# source='guia' (faixa publicada). É o ÚNICO número de freq publicado para o size 55%.
STRAIGHT_PLUS_RAISE_55 = 0.955


def defense_35(texture):
    """Distribuição de defesa vs c-bet 35% (solver 40bb) para a textura. source='solver'.
    Levanta KeyError se a textura não existe."""
    d = DEFENSE_35.get(texture)
    if d is None:
        raise KeyError('textura sem solve de defesa: %r' % (texture,))
    return dict(d)


def raise_mult(cbet_pct):
    """Múltiplo do raise por size do c-bet (§B). 4× a ~35%, 3,3× a ~55% (interpola/clampa).
    source='guia'."""
    cols = sorted(RAISE_MULT)
    x = float(cbet_pct)
    if x <= cols[0]:
        return RAISE_MULT[cols[0]]
    if x >= cols[-1]:
        return RAISE_MULT[cols[-1]]
    lo, hi = cols[0], cols[1]
    t = (x - lo) / (hi - lo)
    return RAISE_MULT[lo] + (RAISE_MULT[hi] - RAISE_MULT[lo]) * t


# ------------------------------------------------------------------------------------
# §B DEFESA vs 55% [construção]. A spec dá: defesa ENCOLHE (size maior = mais fold) e o
# raise sobe de size (3,3×), com sequência+ raiseando 91-100%. NÃO publica a dist por
# textura. Modelamos encolhendo a defesa do 35% para o teto de MDF do 55% (mantendo a
# PROPORÇÃO call:raise do solve), com um piso de raise de valor. PENDENTE (ver doc).
# ------------------------------------------------------------------------------------
# MDF (teto) por size, para dimensionar o encolhimento vs 55% (números da spec PARTE A §1).
_MDF = {33: 0.75, 35: 0.73, 55: 0.60, 66: 0.60, 75: 0.57}


def _mdf_cap(bet_pct):
    cols = sorted(_MDF)
    x = float(bet_pct)
    if x <= cols[0]:
        return _MDF[cols[0]]
    if x >= cols[-1]:
        return _MDF[cols[-1]]
    lo = max(c for c in cols if c <= x)
    hi = min(c for c in cols if c >= x)
    if lo == hi:
        return _MDF[lo]
    t = (x - lo) / (hi - lo)
    return _MDF[lo] + (_MDF[hi] - _MDF[lo]) * t


def defense_55(texture):
    """Distribuição de defesa vs c-bet 55% [CONSTRUÇÃO]. Encolhe a defesa do solve-35 na
    razão dos tetos de MDF (55 vs 35), mantendo a proporção call:raise do solve. Devolve
    dict(call, raise, fold) somando 1. source='construcao' (PENDENTE: a spec só dá size +
    sequência 91-100%)."""
    base = defense_35(texture)
    defend35 = base['call'] + base['raise']
    if defend35 <= 0:
        return dict(base)
    shrink = _mdf_cap(55) / _mdf_cap(35)        # <1: defende menos vs o size maior
    defend55 = defend35 * shrink
    ratio_raise = base['raise'] / defend35
    out = {
        'raise': defend55 * ratio_raise,
        'call': defend55 * (1.0 - ratio_raise),
    }
    out['fold'] = 1.0 - out['raise'] - out['call']
    return out


def defense_distribution(texture, cbet_pct):
    """Despacha para `defense_35` (c-bet ~<=45%) ou `defense_55` (c-bet maior). Devolve
    (dist, meta) com meta={raise_mult, source}. A fronteira 45% é construção."""
    if float(cbet_pct) <= 45:
        return defense_35(texture), dict(raise_mult=raise_mult(cbet_pct), source='solver')
    return defense_55(texture), dict(raise_mult=raise_mult(cbet_pct), source='construcao')


# ------------------------------------------------------------------------------------
# §B COMPOSIÇÃO DO RAISE (quais classes raiseiam). source='construcao' (a spec dá as classes,
# não a freq combo-a-combo). Valor = set/2P/sequência; draws fortes = combo draw / FD+par nas
# texturas baixas e monótonas; no pareado o raise é FINO de valor (sem draws).
# ------------------------------------------------------------------------------------
C_SET = 'set'
C_TWO_PAIR = 'two_pair'
C_STRAIGHT = 'straight'            # sequência (ou melhor)
C_COMBO_DRAW = 'combo_draw'
C_FD_PAIR = 'fd_pair'             # flush draw + par
C_TOP_PAIR = 'top_pair'
C_SECOND_PAIR = 'second_pair'
C_TOP_PAIR_WEAK = 'top_pair_weak'
C_DRAW = 'draw'
C_AIR = 'air'
C_THIN_VALUE = 'thin_value'       # valor fino (par decente em board pareado)

_RAISE_VALUE = {C_SET, C_TWO_PAIR, C_STRAIGHT}
_RAISE_DRAWS = {C_COMBO_DRAW, C_FD_PAIR}
_DRAWY_TEXTURES = {TEX_LOW, TEX_MONOTONE, TEX_JT_HIGH}


def raise_composition(texture, hand_class):
    """O combo entra no RAISE da defesa? Devolve 'value' | 'draw' | 'thin_value' | None.
    Valor sempre; draws fortes só em texturas baixas/monótonas (drawy); pareado = raise fino
    de valor (sem draws). source='construcao'."""
    if hand_class in _RAISE_VALUE:
        return 'value'
    if texture == TEX_PAIRED:
        return 'thin_value' if hand_class == C_THIN_VALUE else None
    if hand_class in _RAISE_DRAWS and texture in _DRAWY_TEXTURES:
        return 'draw'
    return None


# ====================================================================================
# RAMO B1 — DEPOIS DO CALL (turn). x/call de novo com TP e draws; x/raise de turn é FORTE por
# construção (valor e combo draws que pegaram equity). Vs 2º barril GRANDE, TP fraco vira
# catcher e decide pelo PREÇO (cap.14). source='construcao'.
# ====================================================================================
_B1_ACTIONS = ('fold', 'call', 'raise')


def turn_after_call(hand_class, *, second_barrel_big=False, price_ok=True):
    """Plano do turn depois do call do flop (B1). x/raise forte = valor + combo draws com
    equity; TP e draws dão x/call; vs 2º barril grande o TP fraco é catcher e decide pelo
    preço (`price_ok`). source='construcao'."""
    if hand_class in (C_SET, C_TWO_PAIR, C_STRAIGHT):
        return {'fold': 0.0, 'call': 0.35, 'raise': 0.65}
    if hand_class == C_COMBO_DRAW:
        return {'fold': 0.0, 'call': 0.40, 'raise': 0.60}
    if hand_class in (C_TOP_PAIR, C_DRAW):
        return {'fold': 0.0, 'call': 1.0, 'raise': 0.0}
    if hand_class == C_TOP_PAIR_WEAK:
        if second_barrel_big:
            return {'fold': 0.0, 'call': 1.0, 'raise': 0.0} if price_ok \
                else {'fold': 1.0, 'call': 0.0, 'raise': 0.0}
        return {'fold': 0.0, 'call': 1.0, 'raise': 0.0}
    return {'fold': 1.0, 'call': 0.0, 'raise': 0.0}


# ====================================================================================
# RAMO B2 — DEPOIS DO NOSSO CHECK-RAISE PAGO. Barrela valor nas ruas seguintes com sizes que
# CONSTROEM o jam pelo SPR; o blefe de x/raise só continua se o turn trouxer equity real.
# source='construcao'.
# ====================================================================================
_B2_ACTIONS = ('check', 'bet')


def after_checkraise_called(hand_class, *, turn_brought_equity=False):
    """Plano depois do nosso check-raise pago (B2). Valor barrela (bet) construindo o jam
    pelo SPR; o blefe (draw/air) só continua a apostar se o turn trouxe equity real, senão
    dá check/desiste. Devolve 'bet' | 'check'. source='construcao'."""
    if hand_class in (C_SET, C_TWO_PAIR, C_STRAIGHT, C_TOP_PAIR):
        return 'bet'                       # valor constrói o jam
    if hand_class in (C_COMBO_DRAW, C_FD_PAIR, C_DRAW):
        return 'bet' if turn_brought_equity else 'check'
    return 'check'


def jam_build_size_pct(spr):
    """Size (%pote) que CONSTRÓI o jam pelo SPR (B2): quanto menor o SPR, mais perto do pote
    a aposta para fechar o jam na rua seguinte. Heurística geométrica — direcional, não é
    número da spec. source='construcao'."""
    s = float(spr)
    if s <= 1.5:
        return 100            # já pode jamar
    if s <= 3.0:
        return 75
    return 66


# ====================================================================================
# PRIMITIVAS (duplicadas de propósito; §9 dívida técnica). Amostrador genérico sobre as
# chaves da distribuição, determinístico por semente.
# ====================================================================================
def _normalize(dist):
    d = {k: max(0.0, float(v)) for k, v in dist.items()}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_action(dist, *, seed):
    """Sorteia uma ação (determinístico por `seed`), genérico sobre as chaves do dict
    (ordem sorteada estável). Devolve (acao, {distribution, action, seed})."""
    norm = _normalize(dist)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    keys = sorted(norm)
    chosen = keys[-1] if keys else None
    for k in keys:
        acc += norm[k]
        if x < acc:
            chosen = k
            break
    return chosen, dict(distribution=norm, action=chosen, seed=seed)


# ====================================================================================
# CONTRATO decide_bb_defense: distribuição -> overlay do agressor -> ICM -> sorteio -> log.
# O overlay/ICM vivem em `cbet_oop_overlay` (compartilhado nesta branch).
# ====================================================================================
def decide_bb_defense(texture, cbet_pct, *, aggressor_profile=None, suprema=False,
                      seed=0, icm_discount=0.0):
    """Decisão de defesa do BB (SOMBRA) para (textura × size do c-bet). Fluxo:
      1) distribuição de defesa (solver 35% ou construção 55%).
      2) overlay do perfil do AGRESSOR (`cbet_oop_overlay.apply_defender_overlay`): DETERMIN.
         amigo = SEM x/raise de exploit (raise->call); CONTÍNUOS (station/nit/maníaco) = NEUTRO
         + log (magnitude PENDENTE-S0, homolog. Camille transversal i).
      3) desconto de ICM (`apply_icm_defender`): direção = folda o MIOLO de catcher primeiro;
         magnitude CONTÍNUA = NEUTRO + log.
      4) sorteia (semente) e registra.
    Devolve dict: {distribution, action, seed, source, texture, cbet_pct, raise_mult,
    aggressor_profile, overlay_log}. Import tardio do overlay para manter o módulo isolado."""
    dist, meta = defense_distribution(texture, cbet_pct)
    overlay_log = []
    if aggressor_profile is not None:
        from cbet_oop_overlay import apply_defender_overlay
        dist = apply_defender_overlay(dist, aggressor_profile, suprema=suprema,
                                      log=overlay_log)
    if icm_discount:
        from cbet_oop_overlay import apply_icm_defender
        dist = apply_icm_defender(dist, icm_discount, log=overlay_log)
    action, rec = sample_action(dist, seed=seed)
    rec.update(source=meta['source'], texture=texture, cbet_pct=cbet_pct,
               raise_mult=meta['raise_mult'], aggressor_profile=aggressor_profile,
               overlay_log=overlay_log)
    return rec
