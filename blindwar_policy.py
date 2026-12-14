"""BLIND WAR (SB×BB) — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec Henrique MTT 13/12.

DOUTRINA (§8 da spec): a política é uma DISTRIBUIÇÃO de ações, nunca veredito puro. O motor
AMOSTRA a distribuição e registra (distribuição, ação sorteada, semente, stat/tag) para a
auditoria de frequência no replay por (spot × stack × perfil). Proveniência: cap.16 SOLVER
chipEV (25/40/100bb) + situação E do multiway + ramos [construção].

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no `preflop_advisor`/decisão viva. IMPACTO
EM DECISÃO = ZERO. É a fundação auditável das três tabelas-mãe do blind war (SB abre §2 / BB
vs limp §3 / SB vs iso §4), da matemática do comprometimento e do iso size (§1), dos ramos de
continuação que faltavam (§5) e das primitivas próprias (amostrador/overlay/icm). A integração
no cérebro e o auditor de replay (§8) são passos seguintes, sob homologação (lei do projeto:
"nunca armar até green").

Espelha o padrão de `squeeze_policy.py` (branch squeeze) e `threebet_policy.py` (branch 3bet).
As primitivas puras (`sample_action`, overlay, icm) são DUPLICADAS de propósito aqui — NÃO as
importamos daquelas branches (são outras árvores). A refatoração para um `freq_policy.py`
comum é dívida técnica declarada (ver §TODO no doc de fundação BLINDWAR_V1).

§9 — PROVENIÊNCIA (o que NÃO inventamos):
  - source='solver'     : as três tabelas agregadas §2/§3/§4 (cap.16 chipEV 25/40/100bb).
  - source='guia'        : iso size 3-3,5× o limp (§1), lei dos 40% (comprometimento).
  - source='construcao'  : os ramos de continuação §5 (BB vs limp-raise/limp-shove, SB
    limp-call capado, roteamento SB-raise→defesa). A spec dá o COMPORTAMENTO (o topo paga, o
    blefe folda, AA nunca folda) mas NÃO publica as fatias combo-a-combo — os pontos usados
    aqui são construção e estão marcados PENDENTE no doc para a Camille.
  Onde a spec não enumerou combos (ex.: "pares médios+ e broadways fortes") NÃO fabricamos
  número: classificamos o PAPEL por uma fronteira de construção explícita e marcada PENDENTE.

[[nvt-stack-efetivo-blindwar]] [[nvt-cobertura-referencia-autoridade]]
"""
from __future__ import annotations

import random

# ====================================================================================
# §2/§3/§4 TABELAS-MÃE (SOLVER chipEV, SB×BB heads-up, folded to the blinds). % do range.
# Três espaços de ação distintos. Colunas de stack: 25 / 40 / 100 bb. source='solver'.
# ====================================================================================

# §2 SB ABRE A AÇÃO (SB é o primeiro a falar, OOP): Fold / Limp / Raise / All-in.
# Mais deep = mais limp-cêntrico; raise minoria; all-in só curto (lei do comprometimento §1).
# OBS: a 100bb a spec publica 10/77/12/— (soma 0,99; o "—" = sem all-in). Transcrevemos como
# está; o amostrador normaliza (§8.2). Não redistribuímos o 0,01 — seria invenção (§9).
SB_OPEN_ACTIONS = ('fold', 'limp', 'raise', 'all_in')
SB_OPEN_TABLE = {
    # 'raise' é palavra reservada em Python -> chave como string literal (dict() não aceita).
    25:  {'fold': 0.12, 'limp': 0.60, 'raise': 0.18, 'all_in': 0.10},
    40:  {'fold': 0.11, 'limp': 0.65, 'raise': 0.23, 'all_in': 0.01},
    100: {'fold': 0.10, 'limp': 0.77, 'raise': 0.12, 'all_in': 0.00},
}

# §3 BB CONTRA O LIMP (SB limpou; BB responde): Check (limp behind) / Isola / All-in.
BB_VS_LIMP_ACTIONS = ('check', 'iso', 'all_in')
BB_VS_LIMP_TABLE = {
    25:  dict(check=0.65, iso=0.33, all_in=0.02),
    40:  dict(check=0.59, iso=0.41, all_in=0.00),
    100: dict(check=0.58, iso=0.42, all_in=0.00),
}

# §4 SB CONTRA O ISO (BB isolou; SB responde): Limp-fold / Limp-call / Limp-raise / Limp-shove.
# A 25/40bb não há limp-raise sized (vira limp-shove, 12% = decisão de stack inteiro §1); a
# 100bb aparece o limp-raise (10%) e o limp-shove some.
SB_VS_ISO_ACTIONS = ('limp_fold', 'limp_call', 'limp_raise', 'limp_shove')
SB_VS_ISO_TABLE = {
    25:  dict(limp_fold=0.34, limp_call=0.54, limp_raise=0.00, limp_shove=0.12),
    40:  dict(limp_fold=0.32, limp_call=0.56, limp_raise=0.00, limp_shove=0.12),
    100: dict(limp_fold=0.48, limp_call=0.42, limp_raise=0.10, limp_shove=0.00),
}

_STACK_COLS = (25, 40, 100)

# Índice (tabela, espaço de ações) por nome de spot, p/ a API genérica.
SPOTS = {
    'sb_open':    (SB_OPEN_TABLE, SB_OPEN_ACTIONS),
    'bb_vs_limp': (BB_VS_LIMP_TABLE, BB_VS_LIMP_ACTIONS),
    'sb_vs_iso':  (SB_VS_ISO_TABLE, SB_VS_ISO_ACTIONS),
}


def _interp(a, b, t):
    return a + (b - a) * t


def interpolate_distribution(spot, stack_bb):
    """Distribuição AGREGADA do solve p/ (spot, stack), interpolando LINEARMENTE entre as
    colunas 25/40/100 (§8.1). Abaixo de 25 usa 25; acima de 100 usa 100 (clamp). `spot` em
    SPOTS. Devolve dict sobre o espaço de ações do spot. source='solver'."""
    if spot not in SPOTS:
        raise KeyError('spot de blind war desconhecido: %r' % (spot,))
    table, actions = SPOTS[spot]
    s = float(stack_bb)
    if s <= _STACK_COLS[0]:
        return dict(table[_STACK_COLS[0]])
    if s >= _STACK_COLS[-1]:
        return dict(table[_STACK_COLS[-1]])
    lo = max(c for c in _STACK_COLS if c <= s)
    hi = min(c for c in _STACK_COLS if c >= s)
    if lo == hi:
        return dict(table[lo])
    t = (s - lo) / (hi - lo)
    return {k: _interp(table[lo][k], table[hi][k], t) for k in actions}


def sb_fold_frequency(stack_bb):
    """§1: o SB folda SÓ 10-12% (solve). Conveniência p/ auditoria/sanidade."""
    return interpolate_distribution('sb_open', stack_bb)['fold']


# ====================================================================================
# §1 MATEMÁTICA DO BLIND WAR
# ====================================================================================

# §1 ISO SIZE (source='guia'): o iso do BB = 3-3,5× o LIMP. Grande p/ cobrar o range largo do
# SB; pequeno o bastante p/ foldar pro limp-raise sem queimar o stack. Usamos o ponto médio
# 3,25× como referência; o jogo real sai do slider/`sizing.recommend_size`.
ISO_MULT_LO = 3.0
ISO_MULT_HI = 3.5
ISO_MULT_MID = (ISO_MULT_LO + ISO_MULT_HI) / 2.0   # 3,25×

# §1 LEI DO COMPROMETIMENTO (lei dos 40%, source='guia'): o size se escolhe contra o STACK
# EFETIVO. Se o size que vamos investir passa de ~40% do stack efetivo, o ramo "sized com
# opção de foldar" NÃO EXISTE — é jam-ou-fold/call decidido ANTES. A 25bb o limp-shove (12%)
# e o all-in direto (10%) do SB são decisões de stack inteiro; o iso do BB nasce sabendo isso.
COMMIT_FRAC = 0.40


def iso_size(limp_bb=1.0, mult=ISO_MULT_MID):
    """Size de REFERÊNCIA do iso do BB (§1): `mult`× o limp (limp = 1bb num SB×BB, o BB já
    está postado). Devolve dict(size_bb, mult, mult_lo, mult_hi, source). O jam é arbitrado
    pela lei dos 40% (ver `commitment_is_jam`)."""
    return dict(size_bb=float(mult) * float(limp_bb), mult=float(mult),
                mult_lo=ISO_MULT_LO, mult_hi=ISO_MULT_HI, source='guia')


def commitment_is_jam(size_bb, eff_stack_bb, *, cap=COMMIT_FRAC):
    """Lei dos 40% (§1): True se o valor a investir (`size_bb`) >= `cap` do stack efetivo ->
    a decisão é de stack inteiro (jam-ou-fold/call) ANTES, não existe ramo sized-com-opção.
    `eff_stack_bb` None/<=0 -> False. source='guia'."""
    if eff_stack_bb is None or float(eff_stack_bb) <= 0:
        return False
    return float(size_bb) >= float(cap) * float(eff_stack_bb)


def is_whole_stack_decision(eff_stack_bb, *, cap=COMMIT_FRAC):
    """§1: a QUE profundidade o blind war vira decisão de stack inteiro. Um iso de referência
    (3,25×) que, somado à continuação natural, passa de `cap` do efetivo. Aproximação da spec:
    a 25bb o limp-shove e o all-in direto do SB já comprometem (a tabela §4 encoda limp_shove
    12% a 25/40 e 0 a 100). Devolve True quando `commitment_is_jam` dispara p/ o iso de ref.
    source='guia'. (A fronteira fina é PENDENTE — ver doc.)"""
    ref = iso_size()['size_bb']
    return commitment_is_jam(ref, eff_stack_bb, cap=cap)


def iso_bluff_breakeven(size_bb, hero_in_bb, dead_bb):
    """Fold do SB que o iso-blefe do BB precisa, PURO (sem equity de reserva): risco/(risco+
    morto). `hero_in_bb` = o que o BB já tem no pote (>=1, o BB postado); `dead_bb` = limp do
    SB + blinds mortos. source='guia' (mesma lei de breakeven dos outros motores)."""
    risk = float(size_bb) - float(hero_in_bb)
    tot = risk + float(dead_bb)
    return risk / tot if tot > 0 else 1.0


# ====================================================================================
# §5 RAMOS QUE FALTAVAM (continuação) — source='construcao'. A spec dá o COMPORTAMENTO; as
# fatias combo-a-combo NÃO são publicadas: os pontos abaixo são construção e PENDENTE (doc).
# ====================================================================================
_RANKS = '23456789TJQKA'
_CONT_ACTIONS = ('fold', 'call', 'all_in')

# Núcleo explícito da spec (§7, regra nº1 do bot): QQ+/AK é o TOPO que pune/continua.
_PREMIUM = {'QQ', 'KK', 'AA', 'AKs', 'AKo'}
# value_mid = "pares médios+ e broadways fortes" (§5). A spec NÃO enumera -> construção
# PENDENTE: aproximamos 88-JJ + AQ(s/o)/AJs/KQs. NÃO é solve (ver doc, pergunta p/ Camille).
_VALUE_MID = {'88', '99', 'TT', 'JJ', 'AQs', 'AQo', 'AJs', 'KQs'}


def _rank_i(r):
    return _RANKS.index(r)


def parse_combo(combo):
    """'AA'/'AKs'/'AKo'/'QTo' -> (hi, lo, suited, is_pair). Levanta em formato inválido."""
    c = str(combo).strip()
    if len(c) == 2 and c[0] == c[1]:
        return c[0], c[1], False, True
    if len(c) == 3 and c[2] in 'so':
        hi, lo = c[0], c[1]
        if _rank_i(hi) < _rank_i(lo):
            hi, lo = lo, hi
        return hi, lo, c[2] == 's', False
    raise ValueError('combo inválido: %r' % combo)


def continuation_class(combo):
    """PAPEL do combo do BB para os ramos de continuação §5: 'premium' (QQ+/AK, explícito na
    spec §7), 'value_mid' (pares médios+/broadways fortes — CONSTRUÇÃO/PENDENTE) ou 'bluff'
    (o resto do iso largo = iso de blefe). NÃO é frequência — é a classe. source='construcao'
    (exceto 'premium', que é a enumeração da spec)."""
    c = str(combo).strip()
    if c in _PREMIUM:
        return 'premium'
    if c in _VALUE_MID:
        return 'value_mid'
    return 'bluff'


def bb_vs_limp_raise(combo, stack_bb=100):
    """§5: BB enfrenta o LIMP-RAISE do SB (100bb, ~10% do range = valor forte DISFARÇADO).
    BB continua SÓ com o topo do iso: premium paga/aumenta; pares médios+/broadways fortes
    pagam; iso de blefe FOLDA. AA nunca folda (regra dura). Devolve dict sobre _CONT_ACTIONS.
    source='construcao' (fatias PENDENTE). `stack_bb` guardado p/ log/futuro refino."""
    cls = continuation_class(combo)
    if combo == 'AA':
        return dict(call=0.55, all_in=0.45)          # nunca folda
    if cls == 'premium':
        return dict(call=0.60, all_in=0.40)          # topo: paga, mistura aumento
    if cls == 'value_mid':
        return dict(call=0.60, fold=0.40)            # "pagam" (call-heavy) — PENDENTE
    return dict(fold=1.0)                            # iso de blefe folda


def bb_vs_limp_shove(combo, stack_bb=25):
    """§5: a 25bb o análogo do limp-raise é o LIMP-SHOVE (12%). O iso do BB nasce sabendo o
    PREÇO (lei do comprometimento no iso): priced-in, o BB paga MAIS largo que vs limp-raise.
    premium call-off; value_mid paga a maioria; iso de blefe folda. source='construcao'
    (fatias PENDENTE)."""
    cls = continuation_class(combo)
    if cls == 'premium':
        return dict(call=1.0)                        # call-off
    if cls == 'value_mid':
        return dict(call=0.70, fold=0.30)            # priced-in -> paga mais — PENDENTE
    return dict(fold=1.0)                            # iso de blefe folda


def sb_limp_call_capped():
    """§5: SB dá limp-call -> entra no pós-flop OOP com range CAPADO (sem o topo, que teria
    aumentado). Flag de roteamento p/ o pós-flop (blindwar_postflop), não é distribuição.
    source='construcao'."""
    return dict(capped=True, oop=True, route='limped_pot_sb_oop',
                note='SB limp-call: OOP capado, disciplina de quem não tem o topo', source='construcao')


def sb_raise_defense():
    """§5: SB abre de RAISE (12-23%) -> BB defende como BB×open (spec de defesa própria),
    com o DESCONTO de que o raise do SB é o TOPO do range dele. Flag de roteamento (delega à
    defesa BB×open, que vive em outro módulo); aqui só registramos o desconto. source='construcao'."""
    return dict(route='bb_vs_open_defense', opener_range_is_top=True,
                note='raise do SB = topo; defender como BB×open com range do vilão descontado',
                source='construcao')


def bb_check_behind():
    """§5/§3: BB dá CHECK atrás (58-65% dos spots) -> POTE LIMPADO -> pós-flop §6
    (blindwar_postflop, pote limpado). Flag de roteamento. source='construcao'."""
    return dict(route='limped_pot', note='check behind -> pote limpado (§6)', source='construcao')


# ====================================================================================
# §8.2 PRIMITIVAS PRÓPRIAS (amostrador / normalização / migração / icm genérico).
# Duplicadas de propósito (NÃO importadas de squeeze/3bet). Genéricas sobre `actions`.
# ====================================================================================
def _normalize(dist, actions):
    d = {k: max(0.0, float(dist.get(k, 0.0))) for k in actions}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_action(dist, actions, *, seed):
    """Sorteia uma ação da distribuição sobre `actions` (determinístico por `seed`). Normaliza
    antes. Devolve (acao, registro) com registro = {distribution, action, seed} p/ auditoria."""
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


def migrate_mass(dist, actions, from_keys, to_key):
    """Zera `from_keys` e soma a massa em `to_key`. Devolve novo dict normalizado. Base dos
    overlays (§7) e do ICM (§8). Não normaliza se a soma já for 1 — _normalize cuida."""
    d = {k: float(dist.get(k, 0.0)) for k in actions}
    moved = 0.0
    for k in from_keys:
        moved += d.get(k, 0.0)
        d[k] = 0.0
    d[to_key] = d.get(to_key, 0.0) + moved
    return _normalize(d, actions)


def apply_icm_discount(dist, discount, actions, *, shrink_keys, to_key):
    """ICM genérico (§8): as tabelas são chipEV; perto da bolha a massa das ações de risco
    (`shrink_keys`) ENCOLHE por `discount` em [0,1] e migra p/ `to_key`. NUNCA cresce. A
    semântica 'o blefe/limp-shove encolhe PRIMEIRO' (§8) é aplicada pela camada de perfil
    (blindwar_overlay), que escolhe `shrink_keys`. source='construcao'."""
    d = {k: float(dist.get(k, 0.0)) for k in actions}
    f = min(1.0, max(0.0, float(discount)))
    if f > 0:
        moved = 0.0
        for k in shrink_keys:
            cut = d.get(k, 0.0) * f
            d[k] = d.get(k, 0.0) - cut
            moved += cut
        d[to_key] = d.get(to_key, 0.0) + moved
    return _normalize(d, actions)


# ====================================================================================
# §8 CONTRATO base (SOMBRA): distribuição-solve do spot -> sorteio -> log. O overlay de
# perfil (§7) e o ICM-bolha (§8) são aplicados por blindwar_overlay.decide_blindwar, que
# chama este contrato e injeta a camada de perfil. Aqui fica a versão SEM perfil (solve puro).
# ====================================================================================
def decide_solve(spot, stack_bb, *, seed=0):
    """Decisão SOLVE-puro (sem overlay) p/ um spot do blind war. Devolve dict:
    {distribution, action, seed, source, spot, stack_bb}. `spot` em SPOTS. source='solver'."""
    _, actions = SPOTS[spot]
    dist = interpolate_distribution(spot, stack_bb)
    action, rec = sample_action(dist, actions, seed=seed)
    rec.update(source='solver', spot=spot, stack_bb=stack_bb)
    return rec
