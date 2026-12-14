"""C-BET EM POSIÇÃO (BTN×BB) — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec Henrique MTT 13/12.

DOUTRINA (§8/§9 da spec): a política é uma DISTRIBUIÇÃO de ações por (textura × classe × SPR),
nunca veredito puro. O motor AMOSTRA a distribuição e REGISTRA {distribution, action, seed}
para auditoria de frequência por TEXTURA no replay. Ação pura só onde o solve é puro.

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no cérebro vivo (`preflop_advisor`,
`operar_mesa`, `table_advisor`, `postflop_*`, `sizing`, `tag_live`, `*_exploit`). IMPACTO EM
DECISÃO = ZERO. É a fundação auditável (tabela-mãe do solve + ajustes por stack + ramos de
defesa + turn/river + overlay do field + ICM + amostrador). A integração no cérebro e o auditor
de replay (§8) são passos seguintes, sob homologação — lei do projeto: "nunca armar até green".

ESPELHA o padrão de `squeeze_policy.py` e `threebet_policy.py`. As primitivas puras
(`sample_action`, `apply_profile_overlay`, `apply_icm_discount`) são DUPLICADAS de propósito —
a refatoração para um `freq_policy.py` comum é dívida técnica declarada (ver doc de fundação).

§9 — PROVENIÊNCIA (o que marcamos / o que NÃO inventamos):
  - `source='solver'` : número veio do SOLVER (cap.2: tabela-mãe de 40bb por classe/textura;
    resposta do BB a 33% a 25bb; cap.6 defesa do BB).
  - `source='guia'`   : número da matemática/SPR (cap.1: breakeven por size, SPR por stack).
  - `source='construcao'` : faixa/ramo marcado pela construção (ex.: transform de 25bb a partir
    do solve de 40bb; papéis das classes vs check-raise/donk).
  - `source='heuristica'` : o próprio spec declara heurística (100bb; turn/river caps.12/14).
  NÃO inventamos frequência que a spec não deu; o ambíguo vira PENDENTE no doc, não número.

[[nvt-henrique-hud-tags-iniciativa-1312]] [[nvt-cobertura-referencia-autoridade]]
[[henrique-guia-posflop]] [[nvt-teoria-cbet-vs-bb-implementada]]
"""
from __future__ import annotations

import random

# ====================================================================================
# §1 MATEMÁTICA / SPR (cap.1)
# ====================================================================================

# §1 SPR do pote single-raised por stack efetivo (source='guia'). O plano de ruas nasce do SPR:
# ~4 a 25bb (flop+turn colocam o stack -> TP bom/overpair não foldam depois de apostar),
# ~6-7 a 40bb (mid 6,5), ~14 a 100bb (TP sozinho vira bluff catcher).
SPR_SINGLE_RAISED = {25: 4.0, 40: 6.5, 100: 14.0}

# §1 BREAKEVEN do blefe de c-bet por SIZE (% do pote) -> fração de FOLD que o blefe precisa p/
# ser 0-EV (source='guia'). 33% precisa de ~25% de fold; 66% precisa de ~40%. Autoriza o blefe
# de ar POR TEXTURA (textura seca/alta folda mais).
CBET_BLUFF_BREAKEVEN = {33: 0.25, 66: 0.40}

_STACK_COLS = (25, 40, 100)


def _interp(a, b, t):
    return a + (b - a) * t


def _interp_table(table, x, key=None):
    """Interpola linearmente numa tabela {x_col: valor} (ou {x_col: {key: valor}}). Clampa."""
    cols = sorted(table)
    xv = float(x)

    def val(c):
        return float(table[c][key]) if key is not None else float(table[c])

    if xv <= cols[0]:
        return val(cols[0])
    if xv >= cols[-1]:
        return val(cols[-1])
    lo = max(c for c in cols if c <= xv)
    hi = min(c for c in cols if c >= xv)
    if lo == hi:
        return val(lo)
    t = (xv - lo) / (hi - lo)
    return _interp(val(lo), val(hi), t)


def spr_single_raised(stack_bb):
    """SPR aproximado do pote single-raised por stack efetivo (§1). Interpola 25/40/100 e
    clampa nas bordas. source='guia'."""
    return _interp_table(SPR_SINGLE_RAISED, stack_bb)


def cbet_bluff_breakeven(size_pct):
    """Fração de fold que o blefe de c-bet precisa p/ ser 0-EV, dado o size como %pote (§1).
    Interpola entre 33 e 66; clampa. source='guia'."""
    return _interp_table(CBET_BLUFF_BREAKEVEN, size_pct)


# ====================================================================================
# §2 REGRA-MÃE (SOLVER 40bb) — distribuição check / 35% (small) / 55% (big).
# Valor e draws quase nunca dão check; quem dá check é o MEIO. O ar aposta MAIS que o par médio;
# blefe bom tem overcard ou backdoor. Números EXATOS do solve a 40bb (source='solver').
# TRANSVERSAL (ii) Camille 14/12: linha do solver que soma 0,99 (arredondamento) fica VERBATIM;
# o amostrador/`_normalize` normaliza no uso (não "consertamos" a linha para somar 1,00).
# ====================================================================================
_ACTIONS = ('check', 'small', 'big')          # small=33% (35% na spec), big=55% do pote a 40bb

# Por CLASSE de mão (check / small / big). Transcrição literal do solve de 40bb.
CLASS_TABLE_40 = {
    'straight_plus':   dict(check=0.00, small=0.12, big=0.88),   # Sequência+
    'set':             dict(check=0.00, small=0.32, big=0.68),   # Set/trinca
    'two_pair':        dict(check=0.00, small=0.06, big=0.94),   # Dois pares
    'overpair':        dict(check=0.05, small=0.44, big=0.52),   # Overpair
    'tp_good_kicker':  dict(check=0.02, small=0.30, big=0.68),   # TP kicker bom
    'tp_weak_kicker':  dict(check=0.10, small=0.27, big=0.63),   # TP kicker fraco
    'mid_pair_draw':   dict(check=0.03, small=0.09, big=0.88),   # Par médio+draw
    'mid_pair':        dict(check=0.36, small=0.18, big=0.45),   # Par médio
    'low_pair':        dict(check=0.31, small=0.28, big=0.41),   # Par baixo
    'combo_draw':      dict(check=0.05, small=0.12, big=0.83),   # Combo draw
    'flush_draw':      dict(check=0.17, small=0.16, big=0.67),   # Flush draw
    'gutshot':         dict(check=0.23, small=0.17, big=0.59),   # Gutshot
    'a_high':          dict(check=0.27, small=0.34, big=0.39),   # A-high
    'two_overcards':   dict(check=0.31, small=0.23, big=0.46),   # 2 overcards
    'air':             dict(check=0.18, small=0.31, big=0.51),   # Ar puro
}

# Por TEXTURA do board (check / small / big). Transcrição literal do solve de 40bb.
TEXTURE_TABLE_40 = {
    'a_high':    dict(check=0.03, small=0.26, big=0.71),   # A-alto
    'k_q':       dict(check=0.20, small=0.28, big=0.52),   # K/Q
    'j_t':       dict(check=0.24, small=0.19, big=0.56),   # J/T
    'low':       dict(check=0.27, small=0.21, big=0.52),   # baixo
    'paired':    dict(check=0.28, small=0.52, big=0.20),   # pareado (board do size pequeno)
    'monotone':  dict(check=0.19, small=0.02, big=0.79),   # monotone
}

# Classes de VALOR e de DRAW (quase nunca dão check); o resto é o MEIO (quem dá check). §2.
VALUE_CLASSES = {'straight_plus', 'set', 'two_pair', 'overpair',
                 'tp_good_kicker', 'tp_weak_kicker'}
DRAW_CLASSES = {'mid_pair_draw', 'combo_draw', 'flush_draw', 'gutshot'}
# MEIO: marginais que vão "muito mais pro check" deep (§3 100bb).
MIDDLE_CLASSES = {'mid_pair', 'low_pair', 'a_high', 'two_overcards', 'air'}

# Classes de BLEFE puro (ar / overcards sem feito) — alvo do overlay do field (§7).
BLUFF_CLASSES = {'a_high', 'two_overcards', 'air', 'gutshot'}


def _normalize(dist, actions=_ACTIONS):
    d = {k: max(0.0, float(dist.get(k, 0.0))) for k in actions}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


# ====================================================================================
# §3 AJUSTES POR STACK — a tabela-mãe é 40bb (solver). 25bb e 100bb são TRANSFORMS documentados
# dela (não há tabela-mãe publicada por classe nessas pontas):
#   25bb (source='construcao'): c-bet quase sempre 33% ("deixa all-in natural no turn") -> a
#     massa de `big` migra p/ `small`. (A spec dá o AGREGADO ~77% de c-bet, capturado só
#     direcionalmente; não forçamos 77% por classe p/ não inventar.)
#   100bb (source='heuristica'): o MEIO vai muito mais pro check; dois sizes 33% e 75% (o `big`
#     passa a representar 75%); blefe precisa de backdoor. Movemos massa do MEIO p/ check.
# ====================================================================================
BIG_TO_SMALL_25 = 0.80       # construção: fração do `big` que vira `small` a 25bb (quase 33%)
                             # (fallback — DECISÃO 2 cobre 12/15 classes com empírico da base)
# DECISÃO 3 (Camille 14/12): o size GRANDE de 75% a 100bb está RATIFICADO (SIZE_PCT_BY_STACK).
# Já MID_TO_CHECK_100 (meio->check a 100bb) é PLACEHOLDER de construção, PENDENTE-lab — mantido
# e marcado; não é número ratificado.
MID_TO_CHECK_100 = 0.30      # PLACEHOLDER construção (PENDENTE-lab): meio->check a 100bb

# Size em %pote por stack (o `big` muda de 55% a 40bb p/ 75% a 100bb — §3). source: solver/spec.
SIZE_PCT_BY_STACK = {
    25:  dict(small=33, big=55),
    40:  dict(small=33, big=55),
    100: dict(small=33, big=75),      # 75% a 100bb = RATIFICADO (Camille, decisão 3)
}

# §3 Resposta do BB a uma c-bet de 33% a 25bb (SOLVER): paga 39% / aumenta 4% / folda 57%.
BB_RESPONSE_TO_33_AT_25 = {'call': 0.39, 'raise': 0.04, 'fold': 0.57, 'source': 'solver'}


def source_for_stack(stack_bb):
    """Proveniência da distribuição por ponta de stack (§9): 40bb=solver; <=25bb=construcao
    (transform); >=~70bb=heuristica (100bb heurístico)."""
    s = float(stack_bb)
    if abs(s - 40) < 1e-9:
        return 'solver'
    if s <= 40:
        return 'construcao'       # ponta curta = transform do solve de 40
    return 'heuristica'           # ponta deep = heurística declarada


def _transform_25(cls, base):
    """25bb: migra `big` -> `small` ("quase sempre 33%"). O VALOR/DRAW não folda depois de
    apostar (§3) — isso é regra de continuação (§4/turn), aqui só move o SIZE da aposta."""
    d = dict(base)
    mv = d['big'] * BIG_TO_SMALL_25
    d['big'] -= mv
    d['small'] += mv
    return d


def _transform_100(cls, base, is_class=True):
    """100bb: o MEIO vai muito mais pro check (§3). Para classes do MEIO move uma fração da
    aposta (small+big) p/ check; valor/draw ficam. Para TEXTURA aplica o mesmo empurrão suave
    (board deep favorece check do range marginal)."""
    d = dict(base)
    if (is_class and cls in MIDDLE_CLASSES) or (not is_class):
        bet = d['small'] + d['big']
        mv = bet * MID_TO_CHECK_100
        # tira proporcionalmente de small/big, joga no check
        if bet > 0:
            d['small'] -= mv * (d['small'] / bet)
            d['big'] -= mv * (d['big'] / bet)
        d['check'] += mv
    return d


def _build_stack_table(base_table, is_class):
    out = {25: {}, 40: {}, 100: {}}
    for cls, base in base_table.items():
        out[40][cls] = dict(base)
        out[25][cls] = _transform_25(cls, base)
        out[100][cls] = _transform_100(cls, base, is_class=is_class)
    return out

# Tabelas por stack derivadas (25/40/100) — base 40 = solver; 25/100 = transforms documentados.
CLASS_TABLE = _build_stack_table(CLASS_TABLE_40, is_class=True)
TEXTURE_TABLE = _build_stack_table(TEXTURE_TABLE_40, is_class=False)


def _interp_dist(table_by_stack, key, stack_bb):
    """Interpola a distribuição check/small/big de `key` entre as colunas 25/40/100. Clampa."""
    s = float(stack_bb)
    if s <= _STACK_COLS[0]:
        return dict(table_by_stack[_STACK_COLS[0]][key])
    if s >= _STACK_COLS[-1]:
        return dict(table_by_stack[_STACK_COLS[-1]][key])
    lo = max(c for c in _STACK_COLS if c <= s)
    hi = min(c for c in _STACK_COLS if c >= s)
    if lo == hi:
        return dict(table_by_stack[lo][key])
    t = (s - lo) / (hi - lo)
    return {k: _interp(table_by_stack[lo][key][k], table_by_stack[hi][key][k], t)
            for k in _ACTIONS}


def class_distribution(hand_class, stack_bb):
    """Distribuição check/small/big da CLASSE de mão (§2) p/ o stack (§3). Interpola 25/40/100.
    Levanta KeyError se a classe não existir. source via `source_for_stack`."""
    if hand_class not in CLASS_TABLE_40:
        raise KeyError('classe sem solve na tabela-mãe: %r' % (hand_class,))
    return _normalize(_interp_dist(CLASS_TABLE, hand_class, stack_bb))


def texture_distribution(texture, stack_bb):
    """Distribuição check/small/big da TEXTURA do board (§2) p/ o stack (§3). Interpola.
    Levanta KeyError se a textura não existir."""
    if texture not in TEXTURE_TABLE_40:
        raise KeyError('textura sem solve na tabela-mãe: %r' % (texture,))
    return _normalize(_interp_dist(TEXTURE_TABLE, texture, stack_bb))


def size_pct(stack_bb, which):
    """%pote do size `which` ('small'|'big') por stack (§3). Interpola 33/55/75. source='solver'."""
    tbl = {s: SIZE_PCT_BY_STACK[s][which] for s in SIZE_PCT_BY_STACK}
    return _interp_table(tbl, stack_bb)


def total_cbet(dist):
    """Fatia TOTAL de c-bet (small + big) = 1 - check."""
    return float(dist.get('small', 0.0)) + float(dist.get('big', 0.0))


def class_role(hand_class):
    """PAPEL da classe (§2): 'value' | 'draw' | 'middle'. 'middle' é quem dá check. Levanta se
    a classe for desconhecida."""
    if hand_class in VALUE_CLASSES:
        return 'value'
    if hand_class in DRAW_CLASSES:
        return 'draw'
    if hand_class in MIDDLE_CLASSES:
        return 'middle'
    raise KeyError('classe desconhecida: %r' % (hand_class,))


def class_is_bluff(hand_class):
    """A classe é de BLEFE de c-bet (ar/overcards/gutshot) — alvo do overlay do field (§7)."""
    return hand_class in BLUFF_CLASSES


# ====================================================================================
# §8.2 AMOSTRADOR (duplicado de propósito): distribuição -> ação sorteada + registro.
# Determinístico por semente (auditável). Normaliza antes de sortear.
# ====================================================================================
def sample_action(dist, *, seed, actions=_ACTIONS):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Devolve (acao, registro)
    com registro = {distribution, action, seed}. `actions` permite reusar nos ramos §4/§5."""
    norm = _normalize(dist, actions)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    chosen = actions[0]
    for k in actions:
        acc += norm.get(k, 0.0)
        if x < acc:
            chosen = k
            break
    return chosen, dict(distribution=norm, action=chosen, seed=seed)


def decide_cbet(hand_class, stack_bb, *, texture=None, seed=0, profile='reg',
                icm_discount=0.0, texture_dry_high=False):
    """Decisão de c-bet IP (SOMBRA) p/ classe/stack. Fluxo (§8 contrato):
      1) distribuição da CLASSE (§2) ajustada por stack (§3);
      2) se `texture` dado, mistura 50/50 com a distribuição da textura (ponderação de construção
         — a spec dá os dois eixos mas não a regra de combinação; ver doc/PENDENTE);
      3) overlay de perfil do field (§7) -> desconto de ICM (§8);
      4) sorteia (semente) e registra.
    Devolve dict {distribution, action, seed, source, role, hand_class, texture, stack_bb,
    is_bluff, size_pct, profile, icm_discount}."""
    role = class_role(hand_class)
    is_bluff = class_is_bluff(hand_class)
    # DECISÃO 1: célula classe×textura empírica da base (ou fallback 50/50 ratificado).
    dist, cell_source, cell_n = combined_distribution(hand_class, texture, stack_bb)
    overlay_log = {}
    dist = apply_profile_overlay(dist, profile, class_is_bluff=is_bluff, class_role=role,
                                 texture_dry_high=texture_dry_high, log=overlay_log)
    icm_log = {}
    dist = apply_icm_discount(dist, icm_discount, class_is_bluff=is_bluff, log=icm_log)
    action, rec = sample_action(dist, seed=seed)
    rec.update(source=(cell_source if texture is not None else source_for_stack(stack_bb)),
               cell_source=cell_source, cell_n=cell_n, role=role,
               hand_class=hand_class, texture=texture, stack_bb=stack_bb,
               is_bluff=is_bluff, profile=profile, icm_discount=float(icm_discount),
               overlay_log=overlay_log, icm_log=icm_log,
               size_pct=(size_pct(stack_bb, action) if action in ('small', 'big') else 0.0))
    return rec


# ====================================================================================
# §4 ENFRENTANDO CHECK-RAISE (cap.6 ESPELHADO). O BB dá check-raise 13-22% das continuações
# (por textura); raise = 4× a nossa c-bet de 35%, 3,3× a de 55% (source='solver'). Contra o
# NOSSO range, a CONTINUAÇÃO (fold/call/jam) por CLASSE × textura × SPR (source='construcao',
# exceto as frequências/sizes do BB que são 'solver'):
#   - Valor (2P+/set/overpair/combo draw): continua (jam ou call pelo SPR). A 25bb o check-raise
#     dele é all-in e o valor CALL-off (não jama por cima; já está comprometido pelo §3).
#   - TP kicker bom: paga UMA vez (board com draws) / paga e reavalia o turn (board seco).
#   - TP kicker fraco: FOLDA (em board SECO o check-raise do field é quase só valor = leak).
#   - Draw com equity (flush draw): paga; draw fraco (gutshot) folda.
#   - Par médio/baixo e blefe/ar: foldam quase tudo.
# ====================================================================================
_XR_ACTIONS = ('fold', 'call', 'jam')

# Frequência de check-raise do BB (das continuações), por textura — faixa publicada (cap.6).
BB_CHECKRAISE_FREQ = {'low': 0.13, 'high': 0.22, 'mid': 0.175, 'source': 'solver'}
# Size do check-raise do BB como MÚLTIPLO da nossa c-bet, por %pote da c-bet (cap.6, 'solver').
BB_XR_SIZE_MULT = {35: 4.0, 55: 3.3}

# Composição da CONTINUAÇÃO do nosso VALOR vs check-raise: jam vs call pelo SPR/stack.
# A 25bb o check-raise é all-in -> só call-off (jam=0). Deep abre o jam. source='construcao'.
VALUE_XR_CONTINUE = {
    25:  dict(jam=0.00, call=1.00),
    40:  dict(jam=0.35, call=0.65),
    100: dict(jam=0.50, call=0.50),
}

# Classes que CONTINUAM como valor vs check-raise (jam/call) — §4.
_XR_VALUE = {'straight_plus', 'set', 'two_pair', 'overpair', 'combo_draw'}
# Classes que só PAGAM uma vez (TP bom / draw com equity) — §4.
_XR_CALL_ONCE = {'tp_good_kicker', 'flush_draw', 'mid_pair_draw'}
# TP fraco: FOLDA em board seco; em board molhado paga uma vez (tem alguma equity/odds). §4.
_XR_FOLD = {'tp_weak_kicker', 'gutshot', 'mid_pair', 'low_pair',
            'a_high', 'two_overcards', 'air'}


def _value_xr_mix(stack_bb):
    """jam/call do valor vs check-raise por stack (§4), interpola 25/40/100. source='construcao'."""
    tbl_jam = {s: VALUE_XR_CONTINUE[s]['jam'] for s in VALUE_XR_CONTINUE}
    tbl_call = {s: VALUE_XR_CONTINUE[s]['call'] for s in VALUE_XR_CONTINUE}
    return dict(jam=_interp_table(tbl_jam, stack_bb), call=_interp_table(tbl_call, stack_bb))


def role_vs_checkraise(hand_class, *, board='wet', profile='reg'):
    """PAPEL da classe vs check-raise (§4) com overlay de perfil (§7): 'value' (continua
    jam/call), 'call_once' (paga uma vez), 'fold'. `board`='wet'|'dry'. Regras:
      base: TP fraco folda em board seco / paga uma vez em molhado (regra da spec);
      STATION (§7): o check-raise dele é VALOR PURO -> aperta pro FOLD (call_once vira fold);
      MANIAC (§7): ele check-raisa light -> AMPLIA call (fold marginal vira call_once).
    source='construcao'."""
    if hand_class in _XR_VALUE:
        return 'value'
    base = 'call_once' if hand_class in _XR_CALL_ONCE else None
    if base is None:
        if hand_class == 'tp_weak_kicker':
            base = 'fold' if board == 'dry' else 'call_once'
        elif hand_class in _XR_FOLD:
            base = 'fold'
        else:
            raise KeyError('classe desconhecida: %r' % (hand_class,))
    # §7 overlay: station aperta (call_once -> fold); maniac amplia call (fold marginal -> call)
    if profile == PROFILE_STATION and base == 'call_once':
        return 'fold'
    if profile == PROFILE_MANIAC and base == 'fold' and \
            hand_class in ('tp_weak_kicker', 'flush_draw', 'gutshot'):
        return 'call_once'
    return base


def facing_checkraise(hand_class, stack_bb, *, board='wet', profile='reg', seed=0):
    """Distribuição da nossa CONTINUAÇÃO vs check-raise do BB (§4) + overlay de perfil (§7) +
    sorteio. Devolve dict {distribution, action, seed, role, hand_class, stack_bb, board,
    profile, source}. Ações: fold/call/jam. A 25bb o valor só CALL-off (jam=0)."""
    role = role_vs_checkraise(hand_class, board=board, profile=profile)
    d = {k: 0.0 for k in _XR_ACTIONS}
    if role == 'value':
        mix = _value_xr_mix(stack_bb)
        d['jam'] = mix['jam']
        d['call'] = mix['call']
    elif role == 'call_once':
        d['call'] = 1.0
    else:
        d['fold'] = 1.0
    action, rec = sample_action(d, seed=seed, actions=_XR_ACTIONS)
    rec.update(role=role, hand_class=hand_class, stack_bb=stack_bb, board=board,
               profile=profile, source='construcao')
    return rec


# ====================================================================================
# §5 ENFRENTANDO DONK (BB aposta na nossa frente). Raro e polarizado: board baixo/conectado =
# 2P/set/draw forte (vantagem de nuts do BB); board alto = fraco e raro. Resposta (donk ≠ c-bet
# que faltou, não se ataca igual): RAISE só topo + combo draws; CALL com TP bom e draws; AR FOLDA.
# As fatias de mistura são construção (a spec dá o PAPEL, não a frequência). source='construcao'.
# ====================================================================================
_DONK_ACTIONS = ('fold', 'call', 'raise')

_DONK_RAISE = {'set', 'straight_plus', 'two_pair', 'combo_draw'}          # topo + combo draw
_DONK_CALL = {'overpair', 'tp_good_kicker', 'flush_draw', 'mid_pair_draw'}  # TP bom + draws
# resto (ar/overcards/gutshot/TP fraco/par médio-baixo) -> fold


def role_vs_donk(hand_class):
    """PAPEL da classe vs donk (§5): 'raise' (topo/combo draw), 'call' (TP bom/draws), 'fold'
    (ar e marginais). source='construcao'."""
    if hand_class in _DONK_RAISE:
        return 'raise'
    if hand_class in _DONK_CALL:
        return 'call'
    return 'fold'


def facing_donk(hand_class, stack_bb, *, seed=0):
    """Distribuição da nossa resposta ao donk do BB (§5) + sorteio. Ações: fold/call/raise.
    Devolve dict {distribution, action, seed, role, hand_class, stack_bb, source}. As misturas
    (85/15) são construção (a spec dá o papel, não a frequência). source='construcao'."""
    role = role_vs_donk(hand_class)
    if role == 'raise':
        d = {'fold': 0.0, 'call': 0.15, 'raise': 0.85}
    elif role == 'call':
        d = {'fold': 0.15, 'call': 0.85, 'raise': 0.0}
    else:
        d = {'fold': 1.0, 'call': 0.0, 'raise': 0.0}
    action, rec = sample_action(d, seed=seed, actions=_DONK_ACTIONS)
    rec.update(role=role, hand_class=hand_class, stack_bb=stack_bb, source='construcao')
    return rec


# ====================================================================================
# §7 OVERLAY DO FIELD (lei do Eduardo) — redistribui a DISTRIBUIÇÃO de c-bet (check/small/big),
# não vira veredito. Perfis alinhados a `hud_exploit.classify_villain` + rótulos da spec:
#   STATION (WTSD alto, fold-to-cbet baixo): blefe de AR CORTADO (aposta -> check). O "valor
#     mais grosso e mais fino" é a nível de RANGE (quais combos), PENDENTE — aqui freq no-op.
#     O check-raise dele é valor puro -> §4 aperta pro fold (ver role_vs_checkraise).
#   BOT 🟡: perto do solve -> distribuição-base (no-op). Desvios de LINHA = ajuste fino quando
#     o playbook MEDIR pelo banco, não por palpite (PENDENTE).
#   NIT ⬜ (fold-to-cbet alto): c-bet de BLEFE EXPANDE em textura SECA/ALTA (folda 54% em
#     A-alto) -> move check -> aposta (33%); valor afina (nível de range, PENDENTE).
#   MANIAC 🟠 (check-raise/donk sobem): o MEIO aposta MENOS (aposta -> check = mais check-call);
#     blefe de c-bet CAI; valor continua mais largo vs os raises dele (ver §4 amplia call).
#   FRIEND 🔴 (amigo/NVT): SEM c-bet de exploit -> distribuição-base (nenhum delta de exploit);
#     anticolisão da Suprema (give-up/pot-control total) fica PENDENTE de fiação — ver doc.
#   UNKNOWN: base (a c-bet-base já é definida; conservador = não expandir blefe sem dado).
# ====================================================================================
PROFILE_REG = 'reg'
PROFILE_BOT = 'bot'
PROFILE_STATION = 'station'
PROFILE_NIT = 'nit'
PROFILE_MANIAC = 'maniac'
PROFILE_FRIEND = 'friend'
PROFILE_UNKNOWN = 'unknown'

# TRANSVERSAL (i) Camille 14/12: as magnitudes CONTÍNUAS de overlay NÃO ganham número ainda ->
# PLACEHOLDER NEUTRO (efeito ZERO), PENDENTE-S0, mas o efeito PRETENDIDO é LOGADO. As regras
# DETERMINÍSTICAS seguem valendo (station corta blefe de ar; unknown corta blefe; friend base).
# (iii) UNKNOWN (Lei do Field do Cash portada): eixo do BLEFE = station (c-bet de blefe OFF vs
# desconhecido), eixo do VALOR = base. Por isso unknown SAI de _BASE_PROFILES.
NIT_BLUFF_EXPAND = 0.0        # PLACEHOLDER NEUTRO (PENDENTE-S0): expandir blefe vs nit seco/alto
MANIAC_MID_TO_CHECK = 0.0     # PLACEHOLDER NEUTRO (PENDENTE-S0): meio aposta menos vs maníaco

_BASE_PROFILES = (PROFILE_REG, PROFILE_BOT, PROFILE_FRIEND, None)


def _cut_bet_to_check(d):
    """Zera a aposta (small+big) e joga a massa no check (blefe cortado)."""
    d['check'] += d['small'] + d['big']
    d['small'] = 0.0
    d['big'] = 0.0


def apply_profile_overlay(dist, profile, *, class_is_bluff, class_role,
                          texture_dry_high=False, log=None):
    """Overlay do field (§7) sobre a distribuição de c-bet. Devolve normalizada. `log` (dict
    opcional) recebe o efeito. REGRAS DETERMINÍSTICAS aplicam (station/unknown cortam o blefe de
    ar; friend/base = sem delta). MAGNITUDES contínuas (nit expande; maníaco corta/encolhe) são
    NEUTRAS por ora (TRANSVERSAL i): efeito ZERO + LOG do pretendido, PENDENTE-S0."""
    d = {k: float(dist.get(k, 0.0)) for k in _ACTIONS}
    if log is None:
        log = {}
    if profile in _BASE_PROFILES:
        log.update(overlay='base', profile=profile)
        return _normalize(d)              # reg/bot/friend: distribuição-base
    if profile == PROFILE_STATION:
        if class_is_bluff:
            _cut_bet_to_check(d)          # blefe de ar cortado (regra DETERMINÍSTICA)
            log.update(overlay='station_cut_bluff', rule='deterministic')
        return _normalize(d)
    if profile == PROFILE_UNKNOWN:
        # (iii) eixo do BLEFE = station (OFF); eixo do VALOR = base
        if class_is_bluff:
            _cut_bet_to_check(d)          # c-bet de blefe OFF vs desconhecido (DETERMINÍSTICA)
            log.update(overlay='unknown_cut_bluff', rule='deterministic')
        else:
            log.update(overlay='unknown_value_base')
        return _normalize(d)
    if profile == PROFILE_NIT:
        # MAGNITUDE neutra: efeito ZERO, mas loga o pretendido (expandir blefe em seco/alto)
        if class_is_bluff and texture_dry_high:
            intended = d['check'] * 1.0   # o que expandiria se tivesse número ratificado
            mv = d['check'] * NIT_BLUFF_EXPAND   # 0.0 -> neutro
            d['check'] -= mv
            d['small'] += mv
            log.update(overlay='nit_expand_bluff', applied=mv, intended=intended,
                       pending='S0')
        return _normalize(d)
    if profile == PROFILE_MANIAC:
        # MAGNITUDE neutra: efeito ZERO + LOG do pretendido (cortar blefe / meio aposta menos)
        if class_is_bluff:
            log.update(overlay='maniac_cut_bluff', applied=0.0,
                       intended=d['small'] + d['big'], pending='S0')
        elif class_role == 'middle':
            bet = d['small'] + d['big']
            mv = bet * MANIAC_MID_TO_CHECK   # 0.0 -> neutro
            if bet > 0:
                d['small'] -= mv * (d['small'] / bet)
                d['big'] -= mv * (d['big'] / bet)
            d['check'] += mv
            log.update(overlay='maniac_mid_to_check', applied=mv, intended=bet, pending='S0')
        return _normalize(d)
    return _normalize(d)


# ====================================================================================
# §8 ICM (S3): as tabelas são chipEV. Perto da bolha/FT o c-bet de BLEFE e o 2º barril fino
# ENCOLHEM PRIMEIRO; o valor cai depois. TRANSVERSAL (i) Camille 14/12: a RAMPA de ICM é uma
# MAGNITUDE contínua -> PLACEHOLDER NEUTRO (efeito ZERO), PENDENTE-S0, mas o corte PRETENDIDO
# (rampa dupla: blefe min(1,2*disc); valor max(0,2*disc-1)) é LOGADO para o auditor/S0 calibrar.
# ====================================================================================
ICM_RAMP_ACTIVE = False      # PENDENTE-S0: a rampa de ICM fica NEUTRA (só loga) até calibrar


def apply_icm_discount(dist, discount, *, class_is_bluff, log=None):
    """ICM (§8). MAGNITUDE neutra (TRANSVERSAL i): efeito ZERO por ora; devolve a distribuição
    inalterada e LOGA o corte PRETENDIDO pela rampa dupla (blefe primeiro), PENDENTE-S0.
    `discount` em [0,1]. `log` (dict opcional) recebe o registro."""
    d = {k: float(dist.get(k, 0.0)) for k in _ACTIONS}
    if log is None:
        log = {}
    f = min(1.0, max(0.0, float(discount)))
    if f <= 0:
        log.update(icm='noop', discount=0.0)
        return _normalize(d)
    frac = min(1.0, 2.0 * f) if class_is_bluff else max(0.0, 2.0 * f - 1.0)
    intended_cut = (d['small'] + d['big']) * frac
    if ICM_RAMP_ACTIVE:
        cut_s = d['small'] * frac
        cut_b = d['big'] * frac
        d['small'] -= cut_s
        d['big'] -= cut_b
        d['check'] += cut_s + cut_b
        log.update(icm='ramp', discount=f, frac=frac, cut=cut_s + cut_b)
    else:
        log.update(icm='neutral_pending', discount=f, frac=frac,
                   intended_cut=intended_cut, pending='S0')
    return _normalize(d)


# ====================================================================================
# COMPLEMENTO (homologação Camille 14/12) — NÃO recomeça a v1; incorpora as decisões.
# ------------------------------------------------------------------------------------
# DECISÃO 1 — CLASSE × TEXTURA minerada da BASE. Os exemplos do cap.2 do guia (board + classe +
# jogada + frequência) foram minerados offline de
#   C:\NVT_NEXT\wt-guia-base\guia_base\exemplos_posflop.jsonl  (120 exemplos, SOLVER).
# Para cada célula (classe × textura) COM cobertura usamos a FREQUÊNCIA EMPÍRICA média dos
# exemplos (source='guia_empirico', `n` = nº de exemplos). Célula SEM cobertura usa a mistura
# 50/50 das marginais (classe §2 × textura §2) como fallback RATIFICADO pela Camille.
# A tabela é POOLED nos stacks do cap.2 (25/40/100) — a combinação classe×textura é o eixo; a
# sensibilidade por stack curto entra na DECISÃO 2 (25bb por classe). Mapeamento classe-verbosa
# -> canônica e textura (monotone>pareado>carta-alta) documentado no script de mineração.
# ====================================================================================
CBET_CELL_EMPIRICAL = {
    ('a_high', 'j_t'): dict(check=1.000, small=0.000, big=0.000, n=1),
    ('a_high', 'k_q'): dict(check=0.333, small=0.574, big=0.093, n=3),
    ('a_high', 'low'): dict(check=0.550, small=0.377, big=0.073, n=3),
    ('a_high', 'paired'): dict(check=0.316, small=0.684, big=0.000, n=7),
    ('air', 'a_high'): dict(check=0.000, small=0.344, big=0.656, n=5),
    ('air', 'k_q'): dict(check=0.000, small=0.931, big=0.069, n=2),
    ('air', 'paired'): dict(check=0.000, small=0.885, big=0.115, n=2),
    ('combo_draw', 'a_high'): dict(check=0.000, small=0.000, big=1.000, n=1),
    ('combo_draw', 'j_t'): dict(check=0.260, small=0.740, big=0.000, n=1),
    ('combo_draw', 'k_q'): dict(check=0.000, small=0.000, big=1.000, n=1),
    ('combo_draw', 'low'): dict(check=1.000, small=0.000, big=0.000, n=1),
    ('combo_draw', 'monotone'): dict(check=0.500, small=0.500, big=0.000, n=2),
    ('combo_draw', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=1),
    ('flush_draw', 'monotone'): dict(check=0.333, small=0.000, big=0.667, n=3),
    ('flush_draw', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=1),
    ('gutshot', 'a_high'): dict(check=0.500, small=0.000, big=0.500, n=2),
    ('gutshot', 'j_t'): dict(check=1.000, small=0.000, big=0.000, n=2),
    ('gutshot', 'k_q'): dict(check=0.000, small=0.320, big=0.680, n=1),
    ('gutshot', 'low'): dict(check=0.431, small=0.257, big=0.312, n=4),
    ('gutshot', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=1),
    ('low_pair', 'a_high'): dict(check=0.250, small=0.151, big=0.599, n=4),
    ('low_pair', 'j_t'): dict(check=0.000, small=0.260, big=0.740, n=1),
    ('mid_pair', 'a_high'): dict(check=0.000, small=0.261, big=0.739, n=2),
    ('mid_pair', 'j_t'): dict(check=0.500, small=0.378, big=0.122, n=2),
    ('mid_pair', 'k_q'): dict(check=0.750, small=0.072, big=0.178, n=4),
    ('mid_pair', 'monotone'): dict(check=1.000, small=0.000, big=0.000, n=1),
    ('mid_pair', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=3),
    ('mid_pair_draw', 'a_high'): dict(check=0.500, small=0.000, big=0.500, n=2),
    ('mid_pair_draw', 'k_q'): dict(check=0.000, small=0.500, big=0.500, n=2),
    ('mid_pair_draw', 'low'): dict(check=1.000, small=0.000, big=0.000, n=1),
    ('mid_pair_draw', 'monotone'): dict(check=0.000, small=1.000, big=0.000, n=2),
    ('overpair', 'j_t'): dict(check=0.000, small=0.320, big=0.680, n=1),
    ('overpair', 'k_q'): dict(check=0.000, small=1.000, big=0.000, n=1),
    ('overpair', 'low'): dict(check=0.000, small=0.000, big=1.000, n=2),
    ('overpair', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=2),
    ('set', 'a_high'): dict(check=0.000, small=1.000, big=0.000, n=1),
    ('set', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=4),
    ('straight_plus', 'paired'): dict(check=1.000, small=0.000, big=0.000, n=1),
    ('tp_good_kicker', 'a_high'): dict(check=0.000, small=0.689, big=0.311, n=5),
    ('tp_good_kicker', 'j_t'): dict(check=0.000, small=0.175, big=0.825, n=4),
    ('tp_good_kicker', 'k_q'): dict(check=0.000, small=0.460, big=0.540, n=5),
    ('tp_good_kicker', 'low'): dict(check=0.333, small=0.263, big=0.403, n=3),
    ('tp_good_kicker', 'monotone'): dict(check=0.000, small=0.000, big=1.000, n=2),
    ('tp_good_kicker', 'paired'): dict(check=0.000, small=1.000, big=0.000, n=2),
    ('tp_weak_kicker', 'a_high'): dict(check=0.000, small=0.175, big=0.825, n=2),
    ('tp_weak_kicker', 'k_q'): dict(check=0.330, small=0.670, big=0.000, n=1),
    ('tp_weak_kicker', 'monotone'): dict(check=0.000, small=0.000, big=1.000, n=1),
    ('tp_weak_kicker', 'paired'): dict(check=1.000, small=0.000, big=0.000, n=1),
    ('two_overcards', 'j_t'): dict(check=0.283, small=0.717, big=0.000, n=1),
    ('two_overcards', 'k_q'): dict(check=0.000, small=0.000, big=1.000, n=1),
    ('two_overcards', 'low'): dict(check=0.500, small=0.000, big=0.500, n=4),
    ('two_overcards', 'monotone'): dict(check=0.202, small=0.798, big=0.000, n=1),
    ('two_overcards', 'paired'): dict(check=0.500, small=0.500, big=0.000, n=4),
    ('two_pair', 'a_high'): dict(check=0.000, small=1.000, big=0.000, n=1),
    ('two_pair', 'j_t'): dict(check=0.000, small=0.000, big=1.000, n=1),
    ('two_pair', 'k_q'): dict(check=0.000, small=0.000, big=1.000, n=1),
}


def cell_covered(hand_class, texture):
    """True se a célula classe×textura tem cobertura empírica na base minerada (DECISÃO 1)."""
    return (hand_class, texture) in CBET_CELL_EMPIRICAL


def combined_distribution(hand_class, texture, stack_bb):
    """Distribuição check/small/big combinando CLASSE × TEXTURA (DECISÃO 1). Devolve
    (dist, cell_source, n): empírico da base onde a célula tem cobertura ('guia_empirico'),
    senão mistura 50/50 das marginais ('fallback_5050'). Sem textura -> só a classe."""
    if texture is None:
        return class_distribution(hand_class, stack_bb), source_for_stack(stack_bb), None
    cell = CBET_CELL_EMPIRICAL.get((hand_class, texture))
    if cell is not None:
        d = _normalize({k: cell[k] for k in _ACTIONS})
        return d, 'guia_empirico', cell['n']
    cl = class_distribution(hand_class, stack_bb)
    tx = texture_distribution(texture, stack_bb)
    d = _normalize({k: 0.5 * cl[k] + 0.5 * tx[k] for k in _ACTIONS})
    return d, 'fallback_5050', 0


# ------------------------------------------------------------------------------------
# DECISÃO 2 — 25bb POR CLASSE empírico da base. Mesmo princípio: onde a classe tem cobertura
# nos exemplos de 25bb do cap.2, a coluna de 25bb da tabela-mãe passa a usar a FREQUÊNCIA
# EMPÍRICA (source='guia_empirico', `n`); classe SEM cobertura mantém o transform big->small
# (fallback construção). A interpolação 25->40 segue usando a coluna substituída. Classes
# cobertas: 12 de 15 (faltam two_pair, flush_draw, mid_pair_draw -> ficam no transform).
# ------------------------------------------------------------------------------------
CBET_25_EMPIRICAL = {
    'a_high': dict(check=0.052, small=0.823, big=0.125, n=4),
    'air': dict(check=0.000, small=0.808, big=0.192, n=4),
    'combo_draw': dict(check=0.420, small=0.247, big=0.333, n=3),
    'gutshot': dict(check=0.345, small=0.269, big=0.386, n=5),
    'low_pair': dict(check=0.000, small=0.201, big=0.799, n=3),
    'mid_pair': dict(check=0.000, small=0.569, big=0.431, n=4),
    'overpair': dict(check=0.000, small=0.773, big=0.227, n=3),
    'set': dict(check=0.000, small=1.000, big=0.000, n=1),
    'straight_plus': dict(check=1.000, small=0.000, big=0.000, n=1),   # n=1 (slowplay) — baixa confiança
    'tp_good_kicker': dict(check=0.000, small=0.422, big=0.578, n=6),
    'tp_weak_kicker': dict(check=0.443, small=0.340, big=0.216, n=3),
    'two_overcards': dict(check=0.162, small=0.505, big=0.333, n=3),
}

# Proveniência da coluna 25bb por classe (empírico vs transform de fallback).
STACK25_SOURCE = {}


def _apply_25_empirical():
    """Substitui CLASS_TABLE[25][cls] pelo empírico da base onde há cobertura (DECISÃO 2)."""
    for cls in CLASS_TABLE_40:
        emp = CBET_25_EMPIRICAL.get(cls)
        if emp is not None:
            CLASS_TABLE[25][cls] = {k: float(emp[k]) for k in _ACTIONS}
            STACK25_SOURCE[cls] = ('guia_empirico', emp['n'])
        else:
            STACK25_SOURCE[cls] = ('construcao_transform', 0)


_apply_25_empirical()


def stack25_source(hand_class):
    """Proveniência da coluna de 25bb da classe: ('guia_empirico', n) ou ('construcao_transform', 0)."""
    return STACK25_SOURCE.get(hand_class, ('construcao_transform', 0))
