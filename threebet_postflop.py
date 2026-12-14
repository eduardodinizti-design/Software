"""SISTEMA DE 3BET — PÓS-FLOP EM POTE DE 3BET (§6, heurística) — spec Henrique MTT 13/12.

Módulo MENOR e HEURÍSTICO (a spec §6 é explicitamente heurística, não solve). SOMBRA e
STANDALONE — IMPACTO EM DECISÃO = ZERO. Governa c-bet por SPR × textura × posição e o papel
(agressor = quem 3betou / caller = quem pagou a 3bet).

Reusa o amostrador de `threebet_policy`. As frequências aqui são GROSSAS por desenho
(source='heuristica'): onde a spec diz "nunca foldam"/"c-bet quase tudo" usamos 1.0 na ação
dominante; mixes só onde a spec sugere (draws fortes semiblefam). SPR vem de `spr_3bet`.

§9: nada aqui é solve. As categorias de mão e textura são INPUTS (o OCR/feltro os fornece no
vivo); este módulo só mapeia categoria -> distribuição heurística.

[[nvt-posflop-cobertura-sem-gap]] [[nvt-regra-sem-donk-bet]]
"""
from __future__ import annotations

from threebet_policy import sample_action as _sample_raw, spr_3bet

# Espaço de ações pós-flop (distinto do pré). Amostrador próprio sobre estas chaves.
_PF_ACTIONS = ('check', 'bet', 'jam', 'call', 'fold')

# Categorias de força de mão aceitas (INPUT do feltro).
HAND_CATS = ('set', 'overpair', 'top_pair', 'mid_pair', 'strong_draw',
             'backdoor', 'air')

CBET_SIZE = dict(low=25, mid=33)   # §6: SPR 1-1,5 -> 25%; SPR ~3 -> 33%


def spr_bucket(stack_bb):
    """Classe de SPR do pote de 3bet (§1.3/§6): 'low' (SPR 1-1,5 ~ 35-60bb) ou 'mid'
    (SPR ~3 ~ 100bb). Usa spr_3bet. 'jam' (<=25bb) cai em 'low' (já comprometido)."""
    info = spr_3bet(stack_bb)
    return 'low' if info['spr'] <= 2.0 else 'mid'


def _norm(d):
    d = {k: max(0.0, float(d.get(k, 0.0))) for k in _PF_ACTIONS}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_postflop(dist, *, seed):
    """Sorteia ação pós-flop (determinístico por semente) sobre _PF_ACTIONS. Devolve
    (acao, registro {distribution, action, seed})."""
    import random
    norm = _norm(dist)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    chosen = 'check'
    for k in _PF_ACTIONS:
        acc += norm.get(k, 0.0)
        if x < acc:
            chosen = k
            break
    return chosen, dict(distribution=norm, action=chosen, seed=seed)


def aggressor_flop(stack_bb, hero_ip, board, hand):
    """Heurística de FLOP p/ o AGRESSOR (quem 3betou), §6. `board` = dict(high, paired,
    connected, dry); `hand` em HAND_CATS. Devolve dict(distribution, size_pct, spr, source, note).

    - SPR low (35-60): board alto -> c-bet 25% QUASE TUDO; top_pair/overpair/set nunca foldam;
      mid_pair aposta; board baixo/conectado sem par (air) -> CHECK (só segue com backdoor/gutshot).
    - SPR mid (~3): board alto -> c-bet 33%; meio dá CHECK; draws fortes semiblefam grande.
    - OOP: check sobe (protege com overpair/set em board baixo; topo em board alto seco 33%;
      sem equity e sem board -> check (-fold)). IP: textura governa, ar aposta menos."""
    sb = spr_bucket(stack_bb)
    size = CBET_SIZE[sb]
    high = bool(board.get('high'))
    dry = bool(board.get('dry'))
    d = {k: 0.0 for k in _PF_ACTIONS}
    note = ''

    strong = hand in ('set', 'overpair', 'top_pair')
    if sb == 'low':
        if strong:
            d['bet'] = 1.0
            note = 'valor/proteção — nunca folda (SPR baixo)'
        elif hand == 'mid_pair':
            d['bet'] = 1.0
            note = 'par médio aposta e paga (SPR baixo)'
        elif hand == 'strong_draw':
            d['bet'] = 1.0
            note = 'draw forte semiblefa'
        elif high:
            # board alto, ar: c-bet 25% quase tudo (range bet). OOP afina (check sobe).
            if hero_ip:
                d['bet'] = 1.0
                note = 'range bet 25% em board alto (IP)'
            else:
                d['bet'], d['check'] = 0.5, 0.5
                note = 'board alto OOP: metade aposta, check sobe'
        else:
            d['check'] = 1.0
            note = 'board baixo/conectado sem par -> check'
    else:  # mid SPR (~3)
        if hand in ('set', 'overpair', 'top_pair'):
            d['bet'] = 1.0
            note = 'valor monta all-in em duas ruas (33%)'
        elif hand == 'strong_draw':
            d['bet'] = 1.0
            note = 'draw forte semiblefa grande'
        elif hand == 'mid_pair':
            d['check'] = 1.0
            note = 'meio dá check (SPR ~3)'
        elif high and dry and not hero_ip:
            d['bet'] = 1.0
            note = 'topo em board alto seco 33% (OOP)'
        elif high and hero_ip:
            d['bet'], d['check'] = 0.5, 0.5
            note = 'board alto IP: aposta menos (range do caller capado)'
        else:
            d['check'] = 1.0
            note = 'sem equity/sem board -> check(-fold)'
    return dict(distribution=_norm(d), size_pct=size, spr=sb, source='heuristica',
                note=note)


def caller_flop(stack_bb, hero_ip, board, hand, *, facing_small_cbet=True):
    """Heurística de FLOP p/ o CALLER (quem pagou a 3bet), §6. Devolve
    dict(distribution, spr, source, note).
    - top_pair+ (set/overpair/top_pair): all-in flop/turn (SPR baixo comprometido).
    - vs c-bet 25%: qualquer par e draw PAGA.
    - caller IP: flutuar quase não existe -> continuar só com par bom+, draw 8+ outs, ou
      backdoor duplo em board alto seco vs size pequeno."""
    sb = spr_bucket(stack_bb)
    d = {k: 0.0 for k in _PF_ACTIONS}
    note = ''
    if hand in ('set', 'overpair', 'top_pair'):
        if sb == 'low':
            d['jam'] = 1.0
            note = 'top pair+ -> all-in flop/turn (comprometido)'
        else:
            d['call'] = 1.0
            note = 'top pair+ paga/aumenta (SPR ~3)'
    elif hand in ('mid_pair', 'strong_draw') and facing_small_cbet:
        d['call'] = 1.0
        note = 'vs c-bet 25% qualquer par/draw paga'
    elif hand == 'backdoor' and hero_ip and board.get('high') and board.get('dry') \
            and facing_small_cbet:
        d['call'] = 1.0
        note = 'backdoor duplo em board alto seco vs size pequeno (IP)'
    else:
        d['fold'] = 1.0
        note = 'flutuar quase não existe -> fold'
    return dict(distribution=_norm(d), spr=sb, source='heuristica', note=note)
