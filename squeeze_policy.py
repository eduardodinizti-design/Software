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
def apply_icm_discount(dist, discount, *, call_available=True, combo_is_bluff=False):
    """Encolhe a fatia de squeeze (sized+all_in) por `discount` (0=sem ICM; 1=zera squeeze);
    a massa cortada vai p/ call (se houver) senão fold. Clampa discount em [0,1]. §8.4.
    COMPLEMENTO bloco C: o desconto de ICM incide PRIMEIRO sobre a fatia de BLEFE — p/ um
    combo de blefe o corte é acelerado (ICM_BLUFF_MULT), de modo que o blefe sai antes do
    valor conforme a bolha/FT aperta."""
    d = {k: float(dist.get(k, 0.0)) for k in _COLS}
    f = min(1.0, max(0.0, float(discount)))
    if combo_is_bluff:
        # NEUTRO: ICM_BLUFF_MULT=1.0 (sem viés blefe-primeiro). Loga o que a hipótese faria.
        _log_overlay_effect('icm_bluff_first', discount=f,
                            f_neutral=min(1.0, f * ICM_BLUFF_MULT),
                            f_pending=min(1.0, f * ICM_BLUFF_MULT_PENDING),
                            mult_pending=ICM_BLUFF_MULT_PENDING)
        f = min(1.0, f * ICM_BLUFF_MULT)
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


def decide(opener, caller, hero, stack_bb, combo, *, field=FIELD_SOLVE,
           opener_profile=None, caller_profile=None, suprema=False, seed=0,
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
    bluff = combo_is_bluff(combo)
    call_av = MOTHER_TABLE.get(spot, {}).get(_nearest_col(stack_bb), {}).get('call', 0.0) > 0 \
        if spot in MOTHER_TABLE else (dist.get('call', 0.0) > 0)
    if opener_profile is not None or caller_profile is not None:
        # COMPLEMENTO bloco C: overlay HUD/tag de 2 LADOS (opener × caller) — substitui o §5
        # simples quando há perfil medido/tag.
        dist = apply_squeeze_overlay(dist, opener_profile=opener_profile or PROFILE_REG,
                                     caller_profile=caller_profile or PROFILE_REG,
                                     combo=combo, suprema=suprema, call_available=call_av)
        prof_rec = dict(opener_profile=opener_profile or PROFILE_REG,
                        caller_profile=caller_profile or PROFILE_REG, suprema=suprema)
    else:
        dist = apply_field_overlay(dist, field, combo_is_bluff=bluff, call_available=call_av)
        prof_rec = dict(field=field)
    dist = apply_icm_discount(dist, icm_discount, call_available=call_av, combo_is_bluff=bluff)
    action, rec = sample_action(dist, seed=seed)
    rec.update(source=source, role=role, spot=spot, stack_bb=stack_bb, combo=combo, **prof_rec)
    return rec


def _nearest_col(stack_bb):
    s = float(stack_bb)
    return min(_STACK_COLS, key=lambda c: abs(c - s))


def ip_base_mult(hero):
    """Base do size de JOGO (§3): IP (BTN) 3x o open; OOP (SB/BB) 4x. (+1 open por caller é
    aplicado pelo `sizing.recommend_size`.) Aqui só o base, p/ referência/documentação."""
    return 3 if hero in _HERO_IP else 4


# ====================================================================================
# COMPLEMENTO v3 (Eduardo 13/12) — NÃO recomeça a v3; incorpora 3 blocos como seções novas.
# ====================================================================================

# ------------------------------------------------------------------------------------
# BLOCO A — MATEMÁTICA DO SQUEEZE
# A.1 O blefe passa por DOIS folds (opener E caller). Breakeven é sobre o fold CONJUNTO.
# A.2 Lei do comprometimento versão squeeze: contra os DOIS que podem aumentar (4bet do
#     opener / jam do caller), pelo stack efetivo MAIS CURTO; size > ~40% desse stack => o
#     ramo sized não existe (jam ou call/fold). Os DOIS preços são calculados antes do sized.
# ------------------------------------------------------------------------------------
SQUEEZE_COMMIT_FRAC = 0.40          # size acima disso (do stack efetivo curto) => sem ramo sized


def dead_money_bb(open_bb, call_bb, blinds_bb=1.5):
    """Dinheiro morto que o squeeze-blefe ganha se os dois foldam: open + call + blinds."""
    return float(open_bb) + float(call_bb) + float(blinds_bb)


def squeeze_bluff_breakeven(size_bb, hero_in_bb, dead_bb):
    """Fold CONJUNTO (opener×caller) que o blefe de squeeze precisa, PURO (sem equity de
    reserva): risco/(risco+morto). Ex. da spec: size 11, hero já tem 1 (BB), morto 5,9 ->
    ~0,63 (≈63%)."""
    risk = float(size_bb) - float(hero_in_bb)
    tot = risk + float(dead_bb)
    return risk / tot if tot > 0 else 1.0


def joint_fold(opener_fold, caller_fold):
    """Probabilidade dos DOIS foldarem (independência aproximada). Ex. spec: 0,60×0,70≈0,42."""
    return float(opener_fold) * float(caller_fold)


def squeeze_commitment_is_jam(size_bb, raiser_stacks_bb):
    """Lei do comprometimento (A.2): True se o size sized passa de ~40% do stack efetivo MAIS
    CURTO entre os que podem aumentar (opener/caller) -> o ramo sized não existe (é jam ou
    call/fold). `raiser_stacks_bb`: stacks de quem ainda pode 4betar/jamar."""
    stks = [float(s) for s in raiser_stacks_bb if s is not None]
    if not stks:
        return False
    return float(size_bb) >= SQUEEZE_COMMIT_FRAC * min(stks)


def price_to_continue(to_call_bb, pot_before_call_bb):
    """Preço (equity mínima) p/ pagar um aumento: to_call/(pote+to_call). Usado p/ calcular os
    DOIS preços (vs 4bet do opener, vs jam do caller) antes de 3betar sized (A.2 / Bloco B)."""
    tc = float(to_call_bb)
    pot = float(pot_before_call_bb)
    return tc / (pot + tc) if (pot + tc) > 0 else 1.0


# ------------------------------------------------------------------------------------
# BLOCO B — ENFRENTAR 4BET/JAM DEPOIS DO SQUEEZE (ramo novo). Distribuições CONSTRUÇÃO
# (faixas-alvo a calibrar na S0): valor topo continua; valor médio pelo preço (mais largo
# vs jam do caller, range capado, que vs 4bet do opener); blefe sempre folda; AA nunca folda.
# ------------------------------------------------------------------------------------
RAISER_OPENER_4BET = 'opener_4bet'
RAISER_CALLER_JAM = 'caller_jam'


def squeeze_continuation_class(stack_bb, combo):
    """Classe da NOSSA mão de squeeze p/ o Bloco B: 'value_core' (QQ+/AK; deep TT+/AQ+),
    'value_mid' (99-JJ/AQs/AJs/KQs), 'bluff' (Axs baixo) ou None."""
    hi, lo, suited, is_pair = parse_combo(combo)
    if combo_is_bluff(combo):
        return 'bluff'
    s = float(stack_bb)
    if is_pair:
        p = _rank_i(hi)
        if p >= _rank_i('Q'):
            return 'value_core'                       # QQ+
        if s >= 60 and p >= _rank_i('T'):
            return 'value_core'                       # deep: TT/JJ no núcleo
        if p >= _rank_i('9'):
            return 'value_mid'                        # 99-JJ (curto/médio)
        return None
    if combo in ('AKs', 'AKo'):
        return 'value_core'
    if combo in ('AQs', 'AQo'):
        return 'value_core' if s >= 60 else 'value_mid'
    if combo in ('AJs', 'KQs'):
        return 'value_mid'
    return None


def squeeze_continuation(combo, stack_bb, *, raiser):
    """Distribuição da NOSSA continuação vs 4bet/jam DEPOIS do squeeze (Bloco B). `raiser` =
    RAISER_OPENER_4BET ou RAISER_CALLER_JAM. CONSTRUÇÃO. Regras duras da spec: AA nunca folda;
    blefe (Axs) sempre folda; valor médio continua MAIS LARGO vs jam do caller (range capado)
    que vs 4bet do opener (onde, OOP com o caller fora, o padrão é fold salvo o topo)."""
    cls = squeeze_continuation_class(stack_bb, combo)
    if cls == 'bluff':
        return dict(fold=1.0)                         # o lucro era o fold duplo; não continua
    if combo == 'AA':
        return dict(all_in=0.70, call=0.30)           # nunca folda
    if cls == 'value_core':
        return dict(all_in=0.55, call=0.45)           # QQ+/AK misturam jam/call
    if cls == 'value_mid':
        if raiser == RAISER_CALLER_JAM:
            return dict(all_in=0.25, call=0.30, fold=0.45)   # range capado -> mais largo
        return dict(call=0.25, fold=0.75)             # vs 4bet do opener: só o topo da classe
    return dict(fold=1.0)


# ------------------------------------------------------------------------------------
# BLOCO C — OVERLAY HUD/TAGS de 2 LADOS (substitui o §5 simples onde conflita). Perfis do
# OPENER e do CALLER separados. REGRAS DURAS (determinísticas, valem já): amigo/NVT na Suprema =
# sem squeeze; station/fish/nit e UNKNOWN no eixo do blefe => blefe zero (Lei do Field portada).
# MAGNITUDES CONTÍNUAS (quanto o bot EXPANDE, quanto o maníaco CORTA, a rampa de ICM) = Camille
# 14/12: aplicadas em NEUTRO + só logadas (OVERLAY_EFFECT_LOG), PENDENTE-S0 — a direção está
# documentada, o número vem da calibração. QTo (ratificado Camille 14/12): NÃO é combo de squeeze
# (combo_is_bluff só pega A2s–A5s); roteia por call/fold via distribuição AGREGADA, sem % inventada.
# ------------------------------------------------------------------------------------
PROFILE_REG = 'reg'
PROFILE_BOT = 'bot'                 # bot opener overfolder (fold>=55%): expande o blefe
PROFILE_STATION = 'station'
PROFILE_FISH = 'fish'
PROFILE_NIT = 'nit'
PROFILE_MANIAC = 'maniac'
PROFILE_FRIEND = 'friend'           # amigo/NVT (anticolisão)

PROFILE_UNKNOWN = 'unknown'          # sem leitura: eixo BLEFE = station (blefe OFF), eixo VALOR = base

# MAGNITUDES CONTÍNUAS de overlay/ICM — Camille 14/12: NÃO ganham número até a S0. São aplicadas
# em NEUTRO (efeito comportamental zero); o valor-hipótese (_PENDING) é apenas LOGADO
# (OVERLAY_EFFECT_LOG), nunca aplicado, até a S0 calibrar contra a população. As regras
# DETERMINÍSTICAS de tag (friend off; station/fish/nit e unknown no eixo do blefe => blefe zero)
# seguem valendo integralmente — elas não são magnitude, são chave liga/desliga.
BLUFF_EXPAND_BOT = 0.0               # NEUTRO (aplicado)
BLUFF_EXPAND_BOT_PENDING = 0.15      # PENDENTE-S0: massa de fold que migraria p/ jam vs bot overfolder
ICM_BLUFF_MULT = 1.0                 # NEUTRO (aplicado): blefe corta na mesma taxa do valor
ICM_BLUFF_MULT_PENDING = 2.0         # PENDENTE-S0: ICM cortaria o blefe ~2x mais rápido
MANIAC_BLUFF_CUT = 0.0               # NEUTRO (aplicado): maníaco ainda não corta o blefe
MANIAC_BLUFF_CUT_PENDING = 0.5       # PENDENTE-S0: maníaco cortaria metade do blefe

# Ledger do efeito das magnitudes PENDENTES (p/ a S0 medir o que fariam, sem aplicá-las).
OVERLAY_EFFECT_LOG = []


def _log_overlay_effect(kind, **data):
    """Registra o efeito que a magnitude PENDENTE teria (NÃO aplicado). Auditável pela S0."""
    OVERLAY_EFFECT_LOG.append(dict(kind=kind, **data))


def _migrate_squeeze(d, call_available):
    """Zera a fatia de squeeze (sized+all_in) e migra a massa p/ call (se houver) senão fold."""
    mv = d['sized'] + d['all_in']
    d['sized'] = 0.0
    d['all_in'] = 0.0
    if call_available:
        d['call'] += mv
    else:
        d['fold'] += mv


def apply_squeeze_overlay(dist, *, opener_profile=PROFILE_REG, caller_profile=PROFILE_REG,
                          combo, suprema=False, call_available=True):
    """Overlay de 2 lados (Bloco C). Devolve a distribuição redistribuída e normalizada.
    Para combo de VALOR, sem perfil extremo, é no-op (o núcleo não muda); as magnitudes de
    'valor desce um degrau / size up' vivem na construção/§2, não aqui."""
    d = {k: float(dist.get(k, 0.0)) for k in _COLS}
    is_bluff = combo_is_bluff(combo)
    profs = (opener_profile, caller_profile)
    # 🔴 amigo/NVT: na Suprema NÃO existe squeeze (nem opener nem caller amigo); a tag vermelha
    # sobrepõe qualquer stat. Fora da Suprema: só o topo -> o blefe zera.
    if PROFILE_FRIEND in profs:
        if suprema:
            _migrate_squeeze(d, call_available)
            return _normalize(d)
        if is_bluff:
            _migrate_squeeze(d, call_available)
            return _normalize(d)
        return _normalize(d)
    # DETERMINÍSTICO — blefe zera: caller station/fish (paga dominado), opener nit/station/fish
    # (não folda o bastante p/ o fold CONJUNTO fechar — A.1), ou QUALQUER assento UNKNOWN no eixo
    # do BLEFE (Lei do Field do Cash portada: blefe puro OFF vs desconhecido). Regra dura, não
    # magnitude. No eixo do VALOR, unknown NÃO zera nada (cai no base lá embaixo).
    if is_bluff and (caller_profile in (PROFILE_STATION, PROFILE_FISH, PROFILE_UNKNOWN)
                     or opener_profile in (PROFILE_NIT, PROFILE_STATION, PROFILE_FISH,
                                           PROFILE_UNKNOWN)):
        _migrate_squeeze(d, call_available)
        return _normalize(d)
    # 🟡 bot opener overfolder: o blefe EXPANDIRIA (fold -> jam). MAGNITUDE PENDENTE-S0 -> aplicamos
    # NEUTRO (BLUFF_EXPAND_BOT=0.0) e só LOGAMOS o efeito que a hipótese teria.
    if is_bluff and opener_profile == PROFILE_BOT:
        boost = min(d['fold'], BLUFF_EXPAND_BOT)                      # neutro (0.0)
        _log_overlay_effect('bot_overfolder_expand', combo=combo, boost_neutral=boost,
                            boost_pending=min(d['fold'], BLUFF_EXPAND_BOT_PENDING))
        d['fold'] -= boost
        d['all_in'] += boost
        return _normalize(d)
    # 🟠 maníaco opener: o blefe CAIRIA (valor continua pelo Bloco B). MAGNITUDE PENDENTE-S0 ->
    # NEUTRO (MANIAC_BLUFF_CUT=0.0) + log.
    if is_bluff and opener_profile == PROFILE_MANIAC:
        cut = MANIAC_BLUFF_CUT                                        # neutro (0.0)
        _log_overlay_effect('maniac_bluff_cut', combo=combo, cut_neutral=cut,
                            cut_pending=MANIAC_BLUFF_CUT_PENDING)
        moved = d['sized'] * cut + d['all_in'] * cut
        d['sized'] *= (1 - cut)
        d['all_in'] *= (1 - cut)
        d['fold'] += moved
        return _normalize(d)
    # 🔵 reg / unknown no eixo do VALOR / valor: base
    return _normalize(d)
