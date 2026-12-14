"""C-BET FORA DE POSIÇÃO (PARTE A) — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec Henrique
MTT 13/12.

CENÁRIO: o herói ABRIU e tomou CALL de quem tem POSIÇÃO. O herói joga OOP contra um caller
IP de range condensado/forte (22–JJ, broadways suited, Axs, conectores), que acerta
médio/baixo melhor que o seu. REGRA-MÃE: OOP aposta MENOS e MELHOR; protege o check com força.

DOUTRINA (§0, espelha squeeze v3 / 3bet v1): a política é uma DISTRIBUIÇÃO de ações, nunca
veredito puro. O motor AMOSTRA a distribuição e REGISTRA (distribuição, ação sorteada,
semente, textura, classe) para auditoria de frequência no replay por (textura × classe ×
stack × perfil).

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no cérebro vivo (`preflop_advisor`,
`operar_mesa`, `table_advisor`, `postflop_*`, `sizing`, `tag_live`, `*_exploit`). IMPACTO EM
DECISÃO = ZERO. É a fundação auditável; a integração no cérebro e o auditor de replay são
passos seguintes, sob homologação (lei do projeto: "nunca armar até green").

Espelha o padrão de `squeeze_policy.py` e `threebet_policy.py`. As primitivas puras
(`sample_action`) são DUPLICADAS de propósito (não importamos de outras branches); o overlay
de perfil/ICM vive em `cbet_oop_overlay.py` (compartilhado com `bb_defense_policy.py` DENTRO
desta branch).

§9 — PROVENIÊNCIA (o que NÃO inventamos):
  - `source='guia'`    : número exato da spec (MDF/equity do §1, cap.1).
  - `source='solver'`  : ponto resolvido do solver (cap.6) — raro na PARTE A (ver PARTE B).
  - `source='construcao'` : papel do combo pela construção (classes que apostam/checam, §A)
    E a freq agregada de c-bet = freq IP do solver (cap.2) x 0,8 (homolog. Camille 13/12,
    decisão 1 — substitui a quantização palavra->número da v1).
  Onde a spec NÃO deu número, o ponto fica PENDENTE. O turn/river da PARTE A (ramo A3) NÃO é
  modelado aqui: pertence à família turn/river (homolog. Camille, decisão 3) — ver o stub.

[[nvt-henrique-hud-tags-iniciativa-1312]] [[nvt-cobertura-referencia-autoridade]]
[[nvt-regra-sem-donk-bet]] [[nvt-posflop-cobertura-sem-gap]]
"""
from __future__ import annotations

import random

# ====================================================================================
# §1 MATEMÁTICA / MDF / SPR (cap.1, cap.14) — source='guia'
# ====================================================================================

# §1 MDF (teto) + equity mínima para continuar, por size da aposta (%pote). Números EXATOS
# da spec: vs 33% -> 20% equity e defesa teórica 75%; vs 55-66% -> 28% e 60%; vs 75% -> 30%
# e 57%. `mdf` é o TETO de defesa (cap.14), NÃO a meta.
MDF_TABLE = {
    33: dict(mdf=0.75, equity=0.20),
    55: dict(mdf=0.60, equity=0.28),
    66: dict(mdf=0.60, equity=0.28),
    75: dict(mdf=0.57, equity=0.30),
}


def _interp(a, b, t):
    return a + (b - a) * t


def _interp_table(table, x, key):
    cols = sorted(table)
    xv = float(x)
    if xv <= cols[0]:
        return float(table[cols[0]][key])
    if xv >= cols[-1]:
        return float(table[cols[-1]][key])
    lo = max(c for c in cols if c <= xv)
    hi = min(c for c in cols if c >= xv)
    if lo == hi:
        return float(table[lo][key])
    t = (xv - lo) / (hi - lo)
    return _interp(table[lo][key], table[hi][key], t)


def mdf(bet_pct):
    """Defesa teórica MÁXIMA (teto, cap.14) para uma aposta de `bet_pct` do pote (§1).
    source='guia'. Interpola entre os pontos; clampa nas bordas."""
    return _interp_table(MDF_TABLE, bet_pct, 'mdf')


def equity_to_continue(bet_pct):
    """Equity mínima para continuar vs uma aposta de `bet_pct` do pote (§1). source='guia'."""
    return _interp_table(MDF_TABLE, bet_pct, 'equity')


def effective_defense(bet_pct, *, field_bluffs_little=False):
    """Defesa EFETIVA (cap.14): o MDF é TETO, não meta. Contra um field que blefa pouco em
    size grande (`field_bluffs_little=True`) defende-se MENOS que o MDF. Devolve uma fração
    <= mdf(bet_pct). O fator de encolhimento é CONSTRUÇÃO (PENDENTE calibrar) — a lei
    publicada é só a DIREÇÃO (defende menos). source='construcao'."""
    cap = mdf(bet_pct)
    if not field_bluffs_little:
        return cap
    # encolhimento cresce com o size (blefe raro + size grande = mais under-defense)
    shrink = 0.10 + 0.20 * max(0.0, (float(bet_pct) - 33.0) / (75.0 - 33.0))
    return max(0.0, cap * (1.0 - shrink))


# §1 SPR decide o destino do TOP PAIR (cap.1): SPR baixo (~4) o TP bom vai ao fim; SPR alto
# (~14) o TP é bluff-catcher. Fronteira de construção no meio.
SPR_STACKOFF_MAX = 6.0      # <= ~6: TP bom comita / vai ao showdown
SPR_CATCHER_MIN = 10.0      # >= ~10: TP vira catcher


def spr_role(spr, *, is_top_pair=True):
    """Destino do TOP PAIR pelo SPR (§1). Devolve 'value_to_showdown' (SPR baixo),
    'catcher' (SPR alto) ou 'mixed' (zona intermediária). Só é lei para top pair; para
    outras classes devolve None. source='guia' (as âncoras 4/14) + construcao (fronteiras)."""
    if not is_top_pair:
        return None
    s = float(spr)
    if s <= SPR_STACKOFF_MAX:
        return 'value_to_showdown'
    if s >= SPR_CATCHER_MIN:
        return 'catcher'
    return 'mixed'


# ====================================================================================
# §A TABELA POR TEXTURA (cap.3 HEURÍSTICA ancorada) — OOP aposta MENOS e MELHOR.
# Cada textura: freq. agregada de c-bet (quantizada das palavras da spec = 'heuristica') +
# size da aposta (%pote, dado pela spec) + composição (classes que apostam/checam, §A =
# 'construcao'/publicada). O size é o da spec; a FREQ numérica é construção (PENDENTE).
# ====================================================================================
# rótulos de textura da PARTE A (agressor OOP)
TEX_AKQ_DRY = 'akq_dry'            # A/K/Q seco
TEX_HIGH_DRAWS = 'high_draws'      # alto com draws
TEX_JT_HIGH = 'jt_high'            # J/T-alto
TEX_LOW = 'low'                    # baixo (<=9)
TEX_PAIRED_HIGH = 'paired_high'    # pareado alto
TEX_PAIRED_LOW = 'paired_low'      # pareado baixo
TEX_MONOTONE = 'monotone'          # monótono

# freq AGREGADA de c-bet OOP = freq IP do SOLVER (cap.2) x 0,8 ["OOP aposta menos", cap.3].
# HOMOLOGAÇÃO Camille 13/12 (decisão 1): a quantização palavra->número foi SUBSTITUÍDA por
# isto. A freq IP vem de `wt-guia-base/guia_base/tabelas_solver.json` ::
# cap2_cbet_em_posicao/40bb_cbet_BTN_por_textura (c-bet% IP = 1 - check% do solve). size em
# %pote (da spec PARTE A). source='construcao' (solver IP x 0,8).
_CAP2_IP_CBET = {    # c-bet% do solver IP (BTN 40bb) = 1 - check% (cap.2)
    'A-alto': 0.97, 'K/Q-alto': 0.80, 'J/T-alto': 0.76,
    'Baixo': 0.73, 'Pareado': 0.72, 'Monotone': 0.81,
}
OOP_CBET_FACTOR = 0.80   # "OOP aposta menos" (cap.3): freq OOP = freq IP (cap.2) x 0,8

# mapa textura da PARTE A -> textura(s) do cap.2 p/ a freq IP de base. Onde a PARTE A separa
# uma textura que o cap.2 agrega (A/K/Q seco; pareado alto/baixo) usamos a textura cap.2
# correspondente (A/K/Q seco = média A-alto + K/Q-alto; alto c/ draws = K/Q-alto). CONSTRUÇÃO.
_TEX_TO_CAP2 = {
    TEX_AKQ_DRY:     ('A-alto', 'K/Q-alto'),
    TEX_HIGH_DRAWS:  ('K/Q-alto',),
    TEX_JT_HIGH:     ('J/T-alto',),
    TEX_LOW:         ('Baixo',),
    TEX_PAIRED_HIGH: ('Pareado',),
    TEX_PAIRED_LOW:  ('Pareado',),
    TEX_MONOTONE:    ('Monotone',),
}
_TEX_SIZE = {       # size da aposta (%pote) por textura — da spec PARTE A (inalterado)
    TEX_AKQ_DRY: 33, TEX_HIGH_DRAWS: 70, TEX_JT_HIGH: 66, TEX_LOW: 70,
    TEX_PAIRED_HIGH: 33, TEX_PAIRED_LOW: 50, TEX_MONOTONE: 33,
}


def _oop_cbet_freq(texture):
    """freq OOP = média da freq IP (cap.2) das texturas-fonte x OOP_CBET_FACTOR."""
    srcs = _TEX_TO_CAP2[texture]
    ip = sum(_CAP2_IP_CBET[s] for s in srcs) / len(srcs)
    return ip, ip * OOP_CBET_FACTOR


TEXTURE_CBET = {}
for _t in _TEX_TO_CAP2:
    _ip, _oop = _oop_cbet_freq(_t)
    TEXTURE_CBET[_t] = dict(bet_freq=round(_oop, 4), size_pct=_TEX_SIZE[_t],
                            ip_freq_cap2=round(_ip, 4), cap2_src=_TEX_TO_CAP2[_t],
                            source='construcao')
del _t, _ip, _oop


def texture_cbet(texture):
    """Freq agregada de c-bet OOP (solver IP cap.2 x 0,8) + size (%pote) da textura (§A).
    Levanta KeyError se a textura não existe. source='construcao'."""
    t = TEXTURE_CBET.get(texture)
    if t is None:
        raise KeyError('textura sem tabela de c-bet OOP: %r' % (texture,))
    return dict(t)


# ------------------------------------------------------------------------------------
# §A CLASSES DE MÃO (o que aposta / o que checa, por textura). Isto É publicado pela spec
# (a FREQUÊNCIA agregada vem da tabela acima; a CLASSE do combo vem daqui). Papel do check:
# 'check_call' (x/call), 'check_fold' (x/fold), 'check_raise' (x/raise). source='construcao'.
# ------------------------------------------------------------------------------------
# Classes de mão (vocabulário da spec)
C_OVERPAIR_HIGH = 'overpair_high'      # QQ+ (overpair grande)
C_OVERPAIR_MID = 'overpair_mid'        # overpair médio (99-JJ)
C_TOP_PAIR_GOOD = 'top_pair_good'      # top pair bom kicker
C_TOP_PAIR_WEAK = 'top_pair_weak'      # top pair fraco
C_SECOND_PAIR = 'second_pair'          # 2o par / par abaixo do top
C_SET = 'set'                          # trinca / set
C_TWO_PAIR = 'two_pair'                # dois pares
C_TRIPS = 'trips'                      # trinca em board pareado
C_COMBO_DRAW = 'combo_draw'            # combo draw (par+draw / FD+SD)
C_FLUSH_DRAW_NUT = 'flush_draw_nut'    # nut flush draw
C_DRAW = 'draw'                        # draw sem showdown (FD/OESD seco)
C_MADE_FLUSH = 'made_flush'            # flush feito (monótono)
C_ACE_OF_SUIT = 'ace_of_suit'          # A do naipe (monótono)
C_AIR_BACKDOOR = 'air_backdoor'        # ar com backdoor
C_AIR = 'air'                          # ar sem equity

# BET='bet'; CHECK_CALL/CHECK_FOLD/CHECK_RAISE = subtipos do check. None = fora da cobertura
# da textura (trata-se como check_fold pela lei "nunca foldar de graça" fora desta sombra).
_BET = 'bet'
_XC = 'check_call'
_XF = 'check_fold'
_XR = 'check_raise'

TEXTURE_ROLES = {
    TEX_AKQ_DRY: {
        C_OVERPAIR_HIGH: _BET, C_OVERPAIR_MID: _BET, C_TOP_PAIR_GOOD: _BET,
        C_TWO_PAIR: _BET, C_SET: _BET, C_COMBO_DRAW: _BET, C_DRAW: _BET,
        C_FLUSH_DRAW_NUT: _BET, C_AIR_BACKDOOR: _BET,
        C_SECOND_PAIR: _XC, C_TOP_PAIR_WEAK: _XC, C_AIR: _XF,
    },
    TEX_HIGH_DRAWS: {
        C_OVERPAIR_HIGH: _BET, C_OVERPAIR_MID: _BET, C_TOP_PAIR_GOOD: _BET,
        C_TWO_PAIR: _BET, C_SET: _BET, C_COMBO_DRAW: _BET,
        C_SECOND_PAIR: _XC, C_FLUSH_DRAW_NUT: _XC, C_TOP_PAIR_WEAK: _XC,
        C_DRAW: _XF, C_AIR: _XF, C_AIR_BACKDOOR: _XF,
    },
    TEX_JT_HIGH: {
        C_OVERPAIR_HIGH: _BET, C_OVERPAIR_MID: _BET, C_TOP_PAIR_GOOD: _BET,
        C_TWO_PAIR: _BET, C_SET: _BET, C_COMBO_DRAW: _BET, C_DRAW: _BET,
        C_SECOND_PAIR: _XC, C_FLUSH_DRAW_NUT: _XC, C_TOP_PAIR_WEAK: _XC,
        C_AIR: _XF, C_AIR_BACKDOOR: _XF,
    },
    TEX_LOW: {
        C_OVERPAIR_HIGH: _BET,                       # QQ+ grande
        C_SET: _XR, C_COMBO_DRAW: _XR, C_TWO_PAIR: _XR,
        C_OVERPAIR_MID: _XC, C_TOP_PAIR_GOOD: _XC,
        C_FLUSH_DRAW_NUT: _XC, C_AIR_BACKDOOR: _XF, C_AIR: _XF,
    },
    TEX_PAIRED_HIGH: {
        C_OVERPAIR_HIGH: _BET, C_OVERPAIR_MID: _BET, C_TOP_PAIR_GOOD: _BET,
        C_TOP_PAIR_WEAK: _BET, C_SECOND_PAIR: _BET, C_TRIPS: _BET,
        C_AIR_BACKDOOR: _BET, C_COMBO_DRAW: _BET, C_DRAW: _BET,
        C_AIR: _XF,
    },
    TEX_PAIRED_LOW: {
        C_OVERPAIR_HIGH: _BET, C_OVERPAIR_MID: _BET,     # overpair aposta (50% freq agregada)
        C_TRIPS: _XR,
        C_TOP_PAIR_GOOD: _XC, C_FLUSH_DRAW_NUT: _XC,     # AK/AQ overcards -> x/call
        C_AIR_BACKDOOR: _XF, C_AIR: _XF, C_DRAW: _XF,
    },
    TEX_MONOTONE: {
        C_MADE_FLUSH: _BET, C_ACE_OF_SUIT: _BET,         # A do naipe 33% (freq agregada baixa)
        C_OVERPAIR_HIGH: _XC, C_TOP_PAIR_GOOD: _XC, C_SET: _XC, C_TWO_PAIR: _XC,
        C_SECOND_PAIR: _XF, C_AIR: _XF, C_AIR_BACKDOOR: _XF, C_DRAW: _XF,
    },
}


def class_role(texture, hand_class):
    """Papel publicado da CLASSE na textura (§A): 'bet' | 'check_call' | 'check_fold' |
    'check_raise' | None (fora da cobertura). source='construcao'."""
    roles = TEXTURE_ROLES.get(texture)
    if roles is None:
        raise KeyError('textura sem roles: %r' % (texture,))
    return roles.get(hand_class)


# ------------------------------------------------------------------------------------
# §A AJUSTES POR STACK (25bb vs 100bb) — source='construcao' (a spec dá a DIREÇÃO).
#  25bb: TP fraco já é valor (aposta, não folda); combo draw aposta e paga all-in; x/raise
#        vira all-in.
#  100bb: mais check; TP fraco e overpair médio viram x/call; blefe OOP só com equity real
#        (o ar que apostaria como blefe passa a checar).
# ------------------------------------------------------------------------------------
_PURE_BLUFF_BET_CLASSES = {C_AIR_BACKDOOR, C_DRAW}   # "blefe OOP" na aposta (sem SD real)


def adjust_role_for_stack(role, hand_class, stack_bb):
    """Aplica os ajustes de stack (§A) sobre o papel-base. Devolve o papel ajustado. Para
    25bb o x/raise colapsa em all-in (via `check_raise`->`all_in`), TP fraco vira aposta e
    combo draw aposta (e paga all-in — tratado no ramo A1). Para 100bb TP fraco/overpair
    médio viram x/call e o blefe puro de aposta passa a checar. source='construcao'."""
    s = float(stack_bb)
    if role is None:
        return role
    if s <= 30:   # faixa curta (25bb)
        if hand_class == C_TOP_PAIR_WEAK and role in (_XC, _XF):
            return _BET                         # TP fraco já é valor
        if hand_class == C_COMBO_DRAW and role in (_XC, _XR):
            return _BET                         # combo draw aposta (paga all-in no A1)
        if role == _XR:
            return 'all_in'                     # x/raise vira all-in
        return role
    if s >= 80:   # faixa deep (100bb)
        if hand_class in (C_TOP_PAIR_WEAK, C_OVERPAIR_MID) and role == _BET:
            return _XC                          # viram x/call
        if hand_class in _PURE_BLUFF_BET_CLASSES and role == _BET:
            return _XF                          # blefe OOP só com equity real -> checa
        return role
    return role


# ====================================================================================
# §A NÓ DE C-BET: distribuição {check, bet} para (textura × classe × stack). O papel da
# CLASSE decide se a massa agregada de c-bet (freq) cabe à mão; o resto vai a check.
# ====================================================================================
_CBET_ACTIONS = ('check', 'bet')


def cbet_distribution(texture, hand_class, stack_bb, *, bet_freq_override=None):
    """Distribuição {check, bet} do nó de c-bet OOP. Combina a freq AGREGADA da textura (§A)
    com o PAPEL da classe:
      - classe que APOSTA ('bet' ou 'all_in' pós-ajuste): aposta à freq agregada da textura
        (resto = check); classes de valor puro (overpair/set/2P) apostam a freq=1,0 do seu
        papel (o agregado é diluído por blefes — o valor não divide).
      - classe que CHECA (x/call, x/fold, x/raise): bet=0.
    Devolve (dist, meta) com meta = {role, role_adj, size_pct, source}. Marca
    `check_subtype` quando a mão checa (para o ramo A2). A freq agregada vem do solver IP
    (cap.2) x 0,8 (homolog. Camille). source='construcao'."""
    base = texture_cbet(texture)
    role = class_role(texture, hand_class)
    role_adj = adjust_role_for_stack(role, hand_class, stack_bb)
    freq = base['bet_freq'] if bet_freq_override is None else float(bet_freq_override)
    # classes de VALOR puro não dividem com check (apostam sempre que o papel é bet)
    value_pure = {C_OVERPAIR_HIGH, C_OVERPAIR_MID, C_SET, C_TWO_PAIR, C_TRIPS,
                  C_TOP_PAIR_GOOD, C_MADE_FLUSH}
    if role_adj in (_BET, 'all_in'):
        p_bet = 1.0 if hand_class in value_pure else freq
        dist = {'check': 1.0 - p_bet, 'bet': p_bet}
        subtype = None
    else:
        dist = {'check': 1.0, 'bet': 0.0}
        subtype = role_adj   # check_call/check_fold/check_raise
    meta = dict(role=role, role_adj=role_adj, size_pct=base['size_pct'],
                check_subtype=subtype, source=base['source'])
    return dist, meta


# ====================================================================================
# RAMO A1 — ENFRENTANDO RAISE da nossa c-bet OOP [construção]. O raise IP é forte e raro:
# continua o topo (2P+, combo draw com preço), TP bom paga SÓ em board com draws e reavalia;
# o resto (TP fraco + todo blefe) folda. AA/sets nunca foldam. source='construcao'.
# ====================================================================================
_A1_ACTIONS = ('fold', 'call', 'all_in')


def face_raise_after_cbet(hand_class, *, board_has_draws=False, stack_bb=100):
    """Distribuição da nossa resposta ao RAISE da c-bet (A1). `board_has_draws`: TP bom só
    continua se houver draws no board. A 25bb o combo draw paga all-in; 2P+/set jamam mais.
    source='construcao'."""
    s = float(stack_bb)
    short = s <= 30
    if hand_class in (C_SET, C_TWO_PAIR):
        return {'fold': 0.0, 'call': 0.30, 'all_in': 0.70} if short \
            else {'fold': 0.0, 'call': 0.55, 'all_in': 0.45}
    if hand_class == C_COMBO_DRAW:
        # paga com preço; curto = paga all-in
        return {'fold': 0.0, 'call': 0.40, 'all_in': 0.60} if short \
            else {'fold': 0.30, 'call': 0.70, 'all_in': 0.0}
    if hand_class == C_TOP_PAIR_GOOD:
        if board_has_draws:
            return {'fold': 0.40, 'call': 0.60, 'all_in': 0.0}   # paga e reavalia
        return {'fold': 1.0, 'call': 0.0, 'all_in': 0.0}
    # TP fraco + todo o resto (blefe) folda
    return {'fold': 1.0, 'call': 0.0, 'all_in': 0.0}


# ====================================================================================
# RAMO A2 — ENFRENTANDO FLOAT (ele paga o flop e aposta quando checamos o turn). Leak-
# espelho: nosso CHECK de turn inclui TP bom e overpair como x/call PLANEJADO; o ar que
# checou folda. source='construcao'.
# ====================================================================================
_A2_ACTIONS = ('check_fold', 'check_call')


def turn_check_vs_float(hand_class):
    """Plano do nosso check de turn quando o vilão FLOTA (A2). Devolve o papel do check:
    'check_call' (TP bom/overpair: paga o float) ou 'check_fold' (ar que checou). As classes
    de valor que teriam apostado não entram aqui (elas barrelam — ver A3). source='construcao'."""
    if hand_class in (C_TOP_PAIR_GOOD, C_OVERPAIR_HIGH, C_OVERPAIR_MID):
        return 'check_call'
    return 'check_fold'


# ====================================================================================
# RAMO A3 — TURN/RIVER depois da c-bet PAGA = FAMÍLIA turn/river, NÃO modelado aqui.
# HOMOLOGAÇÃO Camille 13/12 (decisão 3): o turn/river da PARTE A pertence ao módulo
# `turn_river` (outra frente) — NÃO duplicar. Este é um STUB que DELEGA: se o módulo
# `turn_river` existir na árvore integrada, chama-o; senão devolve um marcador de delegação.
# ====================================================================================
def turn_after_cbet_called(*args, **kwargs):
    """[DELEGADO — família turn/river] O turn/river depois da c-bet OOP paga NÃO é modelado
    nesta fundação (homolog. Camille 13/12, decisão 3: não duplicar a família turn/river).
    Este stub DELEGA ao módulo `turn_river` quando ele existir na árvore integrada (import
    tardio, sem acoplar a outra branch); enquanto não existe, devolve um marcador de
    delegação. source='delegado'."""
    try:
        import turn_river  # módulo da família turn/river (outra frente)
    except Exception:
        return {'delegate_to': 'turn_river', 'modeled_here': False,
                'street': 'turn/river', 'source': 'delegado'}
    return turn_river.after_cbet_called(*args, **kwargs)


# ====================================================================================
# PRIMITIVAS (duplicadas de propósito; §9 dívida técnica declarada). Amostrador genérico
# sobre as CHAVES da distribuição (ordem estável), determinístico por semente.
# ====================================================================================
def _normalize(dist):
    d = {k: max(0.0, float(v)) for k, v in dist.items()}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_action(dist, *, seed):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Genérico sobre as chaves
    do dict (ordem sorteada estável). Devolve (acao, registro) com
    registro = {distribution, action, seed}."""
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
# CONTRATO decide_cbet_oop: distribuição -> overlay de perfil -> ICM -> sorteio -> log.
# O overlay/ICM vivem em `cbet_oop_overlay` (compartilhado nesta branch).
# ====================================================================================
def decide_cbet_oop(texture, hand_class, stack_bb, *, caller_profile=None, suprema=False,
                    seed=0, icm_discount=0.0, field_bluffs_little=False):
    """Decisão de c-bet OOP (SOMBRA) para (textura × classe × stack). Fluxo:
      1) distribuição {check, bet} do nó (§A) + meta (papel/size/freq).
      2) overlay do perfil do CALLER (`cbet_oop_overlay.apply_aggressor_overlay`) — valor
         fino / blefe morre vs station; sem exploit vs amigo; etc.
      3) desconto de ICM sobre a agressão (`cbet_oop_overlay.apply_icm_aggressor`).
      4) sorteia (semente) e registra.
    Devolve dict: {distribution, action, seed, source, texture, hand_class, stack_bb,
    role, role_adj, size_pct, check_subtype, caller_profile, mdf_cap, is_bluff, overlay_log}.
    `overlay_log` carrega os efeitos pretendidos (contínuos = NEUTRO + PENDENTE-S0; ver
    homolog. Camille). Import tardio do overlay para manter o módulo utilizável isolado."""
    dist, meta = cbet_distribution(texture, hand_class, stack_bb)
    is_bluff = meta['role_adj'] in (_BET, 'all_in') and hand_class in _PURE_BLUFF_BET_CLASSES
    is_thin_value = hand_class in (C_TOP_PAIR_WEAK, C_SECOND_PAIR)
    overlay_log = []
    if caller_profile is not None:
        from cbet_oop_overlay import apply_aggressor_overlay
        dist = apply_aggressor_overlay(dist, caller_profile, combo_is_bluff=is_bluff,
                                       is_thin_value=is_thin_value, suprema=suprema,
                                       log=overlay_log)
    if icm_discount:
        from cbet_oop_overlay import apply_icm_aggressor
        dist = apply_icm_aggressor(dist, icm_discount, combo_is_bluff=is_bluff,
                                   log=overlay_log)
    action, rec = sample_action(dist, seed=seed)
    base = texture_cbet(texture)
    rec.update(source=meta['source'], texture=texture, hand_class=hand_class,
               stack_bb=stack_bb, role=meta['role'], role_adj=meta['role_adj'],
               size_pct=base['size_pct'], check_subtype=meta['check_subtype'],
               caller_profile=caller_profile,
               mdf_cap=mdf(base['size_pct']), is_bluff=is_bluff, overlay_log=overlay_log)
    return rec
