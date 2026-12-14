"""SQUEEZE v3 — POLÍTICA EM FREQUÊNCIA (fundação) — spec Camille 13/12 (homolog. Eduardo).

DOUTRINA (§0 da spec): política = DISTRIBUIÇÃO de ações por (spot × stack × combo), nunca
veredito puro. O motor AMOSTRA a distribuição e registra (distribuição, ação sorteada,
semente). Ação pura só onde o solve é puro. Os sizes da ÁRVORE do solve ≠ sizes do jogo
real (§3: jogo real vem de `sizing.recommend_size`, que já infla +1 open por caller).

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no `preflop_advisor`/decisão viva. É a
fundação auditável (tabela-mãe + interpolação + overlay do field + amostrador). A integração
no cérebro e o auditor de replay (§8.3) são passos seguintes, sob homologação.

§9 — O QUE NÃO FAZEMOS: não inventamos frequência de combo que o solve não publicou. A
tabela-mãe (§1) é AGREGADA (% do range). Para um COMBO específico só devolvemos distribuição
exata quando ela é um ponto resolvido publicado (§4 / base futura); fora disso devolvemos o
PAPEL do combo pela construção (§2), marcado `source='construcao'`, nunca como solve.

[[nvt-henrique-hud-tags-iniciativa-1312]] [[nvt-cobertura-referencia-autoridade]]
"""
from __future__ import annotations

import random

# ------------------------------------------------------------------------------------
# §1 TABELA-MÃE (SOLVER chipEV 9-max): % do range do herói em cada ação, por spot e stack.
# spot = (opener, caller, hero). Cada stack: fold/call/sized/all_in + o size da ÁRVORE do
# sized (bb) — esse size NÃO é o de jogo (ver §3). total_squeeze = sized + all_in.
# call=0.0 onde o herói fecha a ação das blinds sem flat (coluna "—" da spec).
# ------------------------------------------------------------------------------------
_COLS = ('fold', 'call', 'sized', 'all_in')

MOTHER_TABLE = {
    # CO abre, BTN paga -> herói BB (OOP)
    ('CO', 'BTN', 'BB'): {
        20:  dict(fold=0.23, call=0.64, sized=0.030, all_in=0.100, tree=6.8),
        30:  dict(fold=0.23, call=0.64, sized=0.046, all_in=0.084, tree=6.8),
        40:  dict(fold=0.23, call=0.65, sized=0.054, all_in=0.069, tree=6.8),
        100: dict(fold=0.53, call=0.36, sized=0.107, all_in=0.000, tree=12.5),
    },
    # CO abre, BTN paga -> herói SB (OOP, sem flat)
    ('CO', 'BTN', 'SB'): {
        20:  dict(fold=0.85, call=0.0, sized=0.013, all_in=0.140, tree=5.8),
        30:  dict(fold=0.85, call=0.0, sized=0.024, all_in=0.129, tree=5.8),
        40:  dict(fold=0.85, call=0.0, sized=0.048, all_in=0.100, tree=5.8),
        100: dict(fold=0.88, call=0.0, sized=0.122, all_in=0.000, tree=12.5),
    },
    # UTG abre, BTN paga -> herói BB (OOP) — range do opener forte: squeeze ~metade do vs CO
    ('UTG', 'BTN', 'BB'): {
        20:  dict(fold=0.35, call=0.57, sized=0.021, all_in=0.061, tree=6.8),
        30:  dict(fold=0.39, call=0.54, sized=0.042, all_in=0.036, tree=6.8),
        40:  dict(fold=0.38, call=0.55, sized=0.054, all_in=0.017, tree=6.8),
        100: dict(fold=0.69, call=0.25, sized=0.060, all_in=0.000, tree=12.5),
    },
    # HJ abre, CO paga -> herói BTN (IP)
    ('HJ', 'CO', 'BTN'): {
        20:  dict(fold=0.89, call=0.0, sized=0.016, all_in=0.093, tree=5.0),
        30:  dict(fold=0.89, call=0.0, sized=0.029, all_in=0.084, tree=5.0),
        40:  dict(fold=0.89, call=0.0, sized=0.062, all_in=0.051, tree=5.0),
        100: dict(fold=0.88, call=0.0, sized=0.117, all_in=0.000, tree=10.0),
    },
    # UTG abre, HJ paga -> herói BTN (IP)
    ('UTG', 'HJ', 'BTN'): {
        20:  dict(fold=0.93, call=0.0, sized=0.014, all_in=0.060, tree=5.0),
        30:  dict(fold=0.92, call=0.0, sized=0.032, all_in=0.044, tree=5.0),
        40:  dict(fold=0.93, call=0.0, sized=0.055, all_in=0.018, tree=5.0),
        100: dict(fold=0.93, call=0.0, sized=0.072, all_in=0.000, tree=10.0),
    },
}

# Posição do herói IP (age por último pós-flop vs opener+caller). Define base de size (§3).
_HERO_IP = {'BTN'}

_STACK_COLS = (20, 30, 40, 100)


def total_squeeze(dist):
    """Fatia TOTAL de squeeze (sized + all_in)."""
    return float(dist.get('sized', 0.0)) + float(dist.get('all_in', 0.0))


def _interp(a, b, t):
    return a + (b - a) * t


def interpolate_distribution(spot, stack_bb):
    """Distribuição AGREGADA do solve p/ (spot, stack), interpolando LINEARMENTE entre as
    colunas 20/30/40/100 (§8.1). Abaixo de 20 usa 20; acima de 100 usa 100 (clamp). Devolve
    dict {fold, call, sized, all_in, tree} — o `tree` é o size da árvore (não o de jogo)."""
    cols = MOTHER_TABLE.get(tuple(spot))
    if cols is None:
        raise KeyError('spot sem solve na tabela-mãe: %r' % (spot,))
    s = float(stack_bb)
    if s <= _STACK_COLS[0]:
        return dict(cols[_STACK_COLS[0]])
    if s >= _STACK_COLS[-1]:
        return dict(cols[_STACK_COLS[-1]])
    lo = max(c for c in _STACK_COLS if c <= s)
    hi = min(c for c in _STACK_COLS if c >= s)
    if lo == hi:
        return dict(cols[lo])
    t = (s - lo) / (hi - lo)
    out = {k: _interp(cols[lo][k], cols[hi][k], t) for k in _COLS}
    out['tree'] = _interp(cols[lo]['tree'], cols[hi]['tree'], t)
    return out


# ------------------------------------------------------------------------------------
# §5 OVERLAY DO FIELD (lei do Eduardo) — redistribui a DISTRIBUIÇÃO, não vira veredito.
# Vs station/desconhecido: a fatia de BLEFE (combos de blefe, Axs baixo) vai a ZERO; a massa
# migra p/ fold/call conforme a classe. Vs perfil medido que folda / tag de folder: solve
# integral. O núcleo de valor nunca muda. (Para um combo de VALOR o overlay é no-op.)
# ------------------------------------------------------------------------------------
FIELD_SOLVE = 'solve'          # perfil medido que folda / tag de folder -> solve integral
FIELD_STATION = 'station'      # call station -> zera o blefe
FIELD_UNKNOWN = 'unknown'      # desconhecido -> trata como station (sem dado = sem blefe)

_BLUFF_FIELDS = (FIELD_STATION, FIELD_UNKNOWN)


def apply_field_overlay(dist, field, *, combo_is_bluff, call_available=True):
    """Aplica o overlay do field numa distribuição de COMBO. Só mexe quando o combo é de
    BLEFE e o field não folda (station/desconhecido): a massa de squeeze (sized+all_in) do
    blefe migra p/ call (se disponível) senão fold. Valor e field-folder: no-op. Normaliza."""
    d = {k: float(dist.get(k, 0.0)) for k in _COLS}
    if combo_is_bluff and field in _BLUFF_FIELDS:
        migrate = d['sized'] + d['all_in']
        d['sized'] = 0.0
        d['all_in'] = 0.0
        if call_available:
            d['call'] += migrate
        else:
            d['fold'] += migrate
    s = sum(d.values())
    if s > 0:
        d = {k: v / s for k, v in d.items()}
    return d


# ------------------------------------------------------------------------------------
# §8.4 ICM: as tabelas são chipEV. Perto de bolha/mesa final a fatia de squeeze TOTAL
# ENCOLHE (desconto); NUNCA cresce. `discount` em [0,1] = fração da fatia de squeeze cortada
# e devolvida a fold/call.
# ------------------------------------------------------------------------------------
def apply_icm_discount(dist, discount, *, call_available=True):
    """Encolhe a fatia de squeeze (sized+all_in) por `discount` (0=sem ICM; 1=zera squeeze);
    a massa cortada vai p/ call (se houver) senão fold. Clampa discount em [0,1]. §8.4."""
    d = {k: float(dist.get(k, 0.0)) for k in _COLS}
    f = min(1.0, max(0.0, float(discount)))
    if f > 0:
        cut_s = d['sized'] * f
        cut_a = d['all_in'] * f
        d['sized'] -= cut_s
        d['all_in'] -= cut_a
        moved = cut_s + cut_a
        if call_available and d['call'] > 0:
            d['call'] += moved
        else:
            d['fold'] += moved
    s = sum(d.values())
    if s > 0:
        d = {k: v / s for k, v in d.items()}
    return d


# ------------------------------------------------------------------------------------
# §8.2 AMOSTRADOR: distribuição -> ação sorteada + registro (distribuição, ação, semente).
# Determinístico por semente (auditável). Normaliza a distribuição antes de sortear.
# ------------------------------------------------------------------------------------
def sample_action(dist, *, seed):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Devolve
    (acao, registro) com registro = {distribution, action, seed} p/ o log de auditoria."""
    norm = _normalize(dist)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    chosen = 'fold'
    for k in _COLS:
        acc += norm.get(k, 0.0)
        if x < acc:
            chosen = k
            break
    record = dict(distribution=norm, action=chosen, seed=seed)
    return chosen, record


def _normalize(dist):
    d = {k: max(0.0, float(dist.get(k, 0.0))) for k in _COLS}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


# ------------------------------------------------------------------------------------
# §4 EXEMPLOS RESOLVIDOS (pontos de COMBO publicados) — âncoras exatas. Chave:
# (opener, caller, hero, stack, combo). Distribuição parcial do solve (o resto = fold).
# ------------------------------------------------------------------------------------
RESOLVED_EXAMPLES = {
    ('UTG', 'LJ', 'BB', 20, 'ATs'): dict(all_in=0.67, call=0.30),
    ('CO', 'BTN', 'BB', 20, 'A4s'): dict(all_in=0.69, call=0.31),
    ('UTG', 'LJ', 'BB', 30, 'KJo'): dict(call=0.78, sized=0.22),
    ('UTG', 'HJ', 'BB', 30, 'AQo'): dict(sized=0.65, call=0.26),
    ('UTG', 'SB', 'BB', 40, 'QJo'): dict(call=1.00),
}


def resolved_example(opener, caller, hero, stack_bb, combo):
    """Distribuição de COMBO publicada (§4) p/ o spot/stack EXATO, ou None. Completa com
    fold o que faltar p/ somar 1 (o solve publica as fatias não-triviais)."""
    key = (opener, caller, hero, int(stack_bb), combo)
    raw = RESOLVED_EXAMPLES.get(key)
    if raw is None:
        return None
    d = {k: float(raw.get(k, 0.0)) for k in _COLS}
    rest = 1.0 - sum(d.values())
    if rest > 1e-9:
        d['fold'] += rest
    return d


# ------------------------------------------------------------------------------------
# §2 CONSTRUÇÃO (quem mora em cada ação por stack). Isto classifica o PAPEL do combo
# (value/bluff), que É publicado pela spec; a FREQUÊNCIA continua vindo da tabela-mãe ou
# dos exemplos — nunca inventada aqui (§9). Combos de blefe = Axs baixo (A2s..A5s).
# ------------------------------------------------------------------------------------
_RANKS = '23456789TJQKA'
_BLUFF_AXS = {'A2s', 'A3s', 'A4s', 'A5s'}

CONSTRUCTION_NOTE = {
    20: 'quase tudo all-in (55-JJ, AJo+, ATs+, KQs; blinds vs CO/BTN mais largo); sized residual AA',
    30: 'all-in domina; sized = AA/KK + alguns Axs',
    40: 'divide: sized QQ+/AKs + parte dos Axs; all-in 99-JJ/AKo/AQ/broadways suited',
    100: 'só sized, linear: TT+, AQ+, AJs, KQs, broadways suited, 77-99 IP; poucos blefes Axs',
}


def _rank_i(r):
    return _RANKS.index(r)


def parse_combo(combo):
    """'AA'/'AKs'/'AKo'/'A4s'/'QTo' -> (hi, lo, suited, is_pair). Levanta em formato inválido."""
    c = str(combo).strip()
    if len(c) == 2 and c[0] == c[1]:
        return c[0], c[1], False, True
    if len(c) == 3 and c[2] in 'so':
        hi, lo = c[0], c[1]
        if _rank_i(hi) < _rank_i(lo):
            hi, lo = lo, hi
        return hi, lo, c[2] == 's', False
    raise ValueError('combo inválido: %r' % combo)


def combo_is_bluff(combo):
    """Combo de BLEFE de squeeze (field-gated): Axs baixo (A2s..A5s)."""
    return str(combo).strip() in _BLUFF_AXS


def combo_role(stack_bb, combo):
    """PAPEL do combo pela construção §2 (value/bluff), por faixa de stack. 'value' = núcleo
    que squeeza por valor; 'bluff' = Axs baixo; None = fora do range de squeeze por construção.
    NÃO é frequência — é a classe publicada. Faixas: 20/30 (curto), 40 (médio), >=60 (deep)."""
    hi, lo, suited, is_pair = parse_combo(combo)
    if combo_is_bluff(combo):
        return 'bluff'
    s = float(stack_bb)
    # núcleo de valor por faixa
    if is_pair:
        p = _rank_i(hi)
        if s <= 35:                      # curto: 55-JJ jam, QQ+/AA value
            return 'value' if p >= _rank_i('5') else None
        if s <= 50:                      # médio: QQ+ sized, 99-JJ allin
            return 'value' if p >= _rank_i('9') else None
        return 'value' if p >= _rank_i('7') else None   # deep: 77+
    # não-par
    if hi == 'A':
        if suited:                       # AKs..ATs no núcleo; AJs+ deep
            return 'value' if _rank_i(lo) >= _rank_i('T') else None
        # Axo: AJo+ curto; AQ+ deep
        if s <= 35:
            return 'value' if _rank_i(lo) >= _rank_i('J') else None
        return 'value' if _rank_i(lo) >= _rank_i('Q') else None
    if hi == 'K':
        return 'value' if (suited and _rank_i(lo) >= _rank_i('Q')) else None  # KQs
    if hi in ('Q', 'J', 'T') and suited and _rank_i(lo) >= _rank_i('T'):
        return 'value'                   # broadways suited (QTs+/JTs)
    return None


def decide(opener, caller, hero, stack_bb, combo, *, field=FIELD_SOLVE, seed=0,
           icm_discount=0.0):
    """Decisão de squeeze v3 p/ um spot/stack/combo. Fluxo (§8.2):
      1) distribuição do COMBO: exemplo resolvido (source='solve') se houver; senão a
         AGREGADA do spot + o PAPEL do combo pela construção (source='construcao').
      2) overlay do field (§5) -> desconto de ICM (§8.4).
      3) sorteia (semente) e registra.
    Devolve dict: {distribution, action, seed, source, role, spot, stack_bb, combo}.
    `spot` = (opener, caller, hero). Levanta KeyError se o spot não tiver solve agregado."""
    spot = (opener, caller, hero)
    ex = resolved_example(opener, caller, hero, stack_bb, combo)
    if ex is not None:
        dist, source = ex, 'solve'
    else:
        dist = interpolate_distribution(spot, stack_bb)   # KeyError se spot sem solve
        source = 'construcao'
    role = combo_role(stack_bb, combo)
    call_av = MOTHER_TABLE.get(spot, {}).get(_nearest_col(stack_bb), {}).get('call', 0.0) > 0 \
        if spot in MOTHER_TABLE else (dist.get('call', 0.0) > 0)
    dist = apply_field_overlay(dist, field, combo_is_bluff=combo_is_bluff(combo),
                               call_available=call_av)
    dist = apply_icm_discount(dist, icm_discount, call_available=call_av)
    action, rec = sample_action(dist, seed=seed)
    rec.update(source=source, role=role, spot=spot, stack_bb=stack_bb, combo=combo)
    return rec


def _nearest_col(stack_bb):
    s = float(stack_bb)
    return min(_STACK_COLS, key=lambda c: abs(c - s))


def ip_base_mult(hero):
    """Base do size de JOGO (§3): IP (BTN) 3x o open; OOP (SB/BB) 4x. (+1 open por caller é
    aplicado pelo `sizing.recommend_size`.) Aqui só o base, p/ referência/documentação."""
    return 3 if hero in _HERO_IP else 4
