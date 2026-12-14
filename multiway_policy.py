"""POTES MULTIWAY do Henrique — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec MTT 13/12.

DOUTRINA (§doutrina da spec): o Guia Multiway NVT é HEURÍSTICO. NÃO existe solver 3-way;
as frequências são FAIXAS construídas dos solves HU + ranges HRC + cap.18. Por isso NADA
aqui é `source='solver'`: cada número é `source='heuristica'` (veio do guia/cap.18) ou
`source='construcao'` (papel/faixa derivada por nós dentro das faixas do guia). Onde a spec
NÃO dá número, o ponto fica PENDENTE e documentado — não inventamos fora das faixas do guia.

ESTE MÓDULO É SOMBRA e STANDALONE: IMPACTO EM DECISÃO = ZERO. Nada aqui está fiado no
cérebro vivo (`preflop_advisor`, `operar_mesa`, `table_advisor`, `*_exploit`, `postflop_*`,
`sizing`, `tag_live`). É a fundação auditável (matemática do fold conjunto + SPR + as 5
regras como guardas + perfis de range por papel + distribuições por papel/rua + ramos +
sizes + situações A-E + torneio + overlay do field + ICM + erros proibidos + amostrador).
A integração no cérebro e o auditor de replay (§9) são passos seguintes, sob homologação
(lei do projeto: "nunca armar até green").

Espelha o padrão de `squeeze_policy.py` e `threebet_policy.py`: dicts-âncora, overlays,
`apply_icm_discount`, `sample_action(dist, seed)` com log, perfis. As primitivas puras
(`sample_action`, `_normalize`, overlay, icm) são DUPLICADAS de propósito — a refatoração
para um `freq_policy.py` comum é dívida técnica declarada (ver doc de fundação).

FIELD STATION (lei do Eduardo): no field do Eduardo usamos a BORDA CONSERVADORA do guia —
menos blefe, valor mais grosso. O overlay §8 implementa isso; a doutrina §0 (fold conjunto)
já explica por quê (com station o produto dos folds desaba → blefe puro morre).

[[nvt-henrique-hud-tags-iniciativa-1312]] [[henrique-guia-multiway]]
[[nvt-cobertura-referencia-autoridade]] [[nvt-posflop-cobertura-sem-gap]]
"""
from __future__ import annotations

import random

# ====================================================================================
# PRIMITIVAS (próprias — duplicadas de propósito, ver cabeçalho)
# ====================================================================================
ACTIONS = ('fold', 'check', 'call', 'bet', 'raise')
_RANKS = '23456789TJQKA'


def _rank_i(r):
    return _RANKS.index(r)


def _interp(a, b, t):
    return a + (b - a) * t


def _mid(lo, hi):
    """Ponto médio de uma FAIXA do guia (a frequência publicada é um intervalo)."""
    return (float(lo) + float(hi)) / 2.0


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


def _normalize(dist):
    d = {k: max(0.0, float(dist.get(k, 0.0))) for k in ACTIONS}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_action(dist, *, seed):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Devolve
    (acao, registro) com registro = {distribution, action, seed} p/ o log de auditoria.
    Espelha squeeze/3bet. Normaliza antes de sortear."""
    norm = _normalize(dist)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    chosen = 'fold'
    for k in ACTIONS:
        acc += norm.get(k, 0.0)
        if x < acc:
            chosen = k
            break
    return chosen, dict(distribution=norm, action=chosen, seed=seed)


# ====================================================================================
# §0 MATEMÁTICA — O FOLD CONJUNTO GOVERNA. source='heuristica' (cap.1 + cap.18).
# O blefe passa por TODOS os oponentes. Se cada um folda 50%, os DOIS foldam 25% (produto).
# Blefe PURO só existe se o PRODUTO dos folds estimados >= breakeven do size. Com 2+ vilões
# quase nunca fecha. Semiblefe (com equity) é OUTRA conta. SPR: pote ~50% maior no flop em
# multiway -> SPR cai (a 25bb, 2-3): TP boa e overpair viram "aposta e vai" mais cedo.
# ====================================================================================

def joint_fold(folds):
    """Probabilidade de TODOS os oponentes foldarem (independência aproximada, §0). Ex. da
    spec: dois a 50% -> 0,25; 0,60 e 0,70 -> 0,42. `folds` = iterável de folds individuais."""
    p = 1.0
    for f in folds:
        p *= float(f)
    return p


def bluff_breakeven(size_pct_pot):
    """Fold CONJUNTO mínimo p/ um blefe PURO ser 0-EV, dado o size como fração do pote (§0 /
    cap.1): risco/(risco+recompensa) = s/(s+1) p/ aposta de s*pote. source='heuristica'.
    Ex.: 0,5 pote -> 1/3; pote cheio -> 1/2; 0,75 pote -> ~0,43."""
    s = float(size_pct_pot)
    return s / (s + 1.0) if (s + 1.0) > 0 else 1.0


def pure_bluff_viable(folds, size_pct_pot):
    """§0: o blefe PURO (sem equity) só passa se o PRODUTO dos folds estimados >= breakeven do
    size. Devolve (viavel: bool, joint_fold, breakeven). Com 2+ vilões quase nunca fecha."""
    jf = joint_fold(folds)
    be = bluff_breakeven(size_pct_pot)
    return (jf >= be, jf, be)


# §0 SPR: pote de multiway é ~50% maior no flop que o HU (mais um caller) -> SPR cai. Âncora
# da spec: a 25bb o SPR fica ~2-3; aí TP boa/overpair já é "aposta e vai". Modelamos o fator
# de inflação do pote e o SPR resultante. source='heuristica'.
MULTIWAY_POT_INFLATION = 1.5        # pote ~50% maior no flop (um caller a mais)
_SPR_SHORT_BB = 25.0                # <=25bb: SPR 2-3 -> commit cedo
_SPR_SHORT_RANGE = (2.0, 3.0)       # faixa publicada a ~25bb


def multiway_spr(stack_bb, pot_flop_bb):
    """SPR no flop de um pote multiway: stack efetivo / pote (já inflado). Devolve
    dict(spr, pot_flop_bb, commit_early). `commit_early`=True quando o SPR cai p/ <=3 (TP
    boa/overpair 'aposta e vai' — §0/§7). source='heuristica'."""
    pot = float(pot_flop_bb)
    spr = float(stack_bb) / pot if pot > 0 else float('inf')
    return dict(spr=spr, pot_flop_bb=pot, commit_early=(spr <= 3.0), source='heuristica')


def inflated_flop_pot(hu_flop_pot_bb):
    """Pote de flop multiway = pote HU * fator de inflação (~1,5 por um caller a mais, §0)."""
    return float(hu_flop_pot_bb) * MULTIWAY_POT_INFLATION


# ====================================================================================
# §1 AS 5 REGRAS DE BOLSO — como PREDICADOS/GUARDAS. source='heuristica'.
#  1) aposte menos vezes e COM MOTIVO (valor claro / proteção de mão boa vulnerável / draw forte)
#  2) não blefe SEM equity — semiblefe sim (FD, 2 pontas, combo)
#  3) quem está NO MEIO joga mais apertado que todos
#  4) top pair NÃO é nuts (pote médio, não grande)
#  5) vs aposta+call na frente (SANDUÍCHE): só mãos fortes ou draws muito bons
# ====================================================================================

# Classes de mão multiway (para as guardas e as distribuições §3).
HAND_VALUE_STRONG = 'value_strong'   # 2P+, set, overpair alta
HAND_VALUE_TP = 'value_tp'           # top pair
HAND_VALUE_MED = 'value_medium'      # 2º par, par fraco, kicker fraco
HAND_DRAW_STRONG = 'draw_strong'     # FD, 2 pontas (OESD), combo draw (8+ outs)
HAND_DRAW_WEAK = 'draw_weak'         # gutshot, overs soltos
HAND_AIR = 'air'                     # sem par sem draw

_STRONG_VALUE = (HAND_VALUE_STRONG,)
_HAS_EQUITY_FOR_SEMIBLUFF = (HAND_DRAW_STRONG,)


def bet_has_reason(hand_class, *, draw_strong=False):
    """REGRA 1: só aposta COM MOTIVO — valor claro (2P+/overpair), proteção de mão boa
    vulnerável (TP), ou draw forte. TP só como proteção (ver regra 4). Ar/par fraco sem draw
    = sem motivo. Devolve bool."""
    if hand_class in (HAND_VALUE_STRONG, HAND_VALUE_TP):
        return True
    if hand_class == HAND_DRAW_STRONG or draw_strong:
        return True
    return False


def bluff_allowed(hand_class):
    """REGRA 2: blefe PURO proibido (não blefe sem equity); SEMIBLEFE permitido só com draw
    forte (FD / 2 pontas / combo). Devolve True só p/ draw forte (semiblefe)."""
    return hand_class == HAND_DRAW_STRONG


def middle_tightens(role):
    """REGRA 3: quem está no MEIO joga mais apertado que todos. Devolve True se o papel é o
    caller do meio (sanduíche natural)."""
    return role == ROLE_CALLER_MIDDLE


def top_pair_is_not_nuts(hand_class):
    """REGRA 4: TOP PAIR não é nuts — pote médio, não grande. Devolve True quando a mão é TP
    (sinaliza: não inflar pote grande, não pagar 3 ruas por valor)."""
    return hand_class == HAND_VALUE_TP


def sandwich_continue(hand_class, *, hero_ip_closing=False):
    """REGRA 5: vs aposta+call na frente (SANDUÍCHE) só continua com mão forte ou draw muito
    bom (2P+/set/combo draw de nuts). TP boa SÓ se IP fechando a ação; no MEIO nem TP boa sem
    draw. Devolve bool. (Detalhe do ramo em §4 `sandwich_class`.)"""
    if hand_class in (HAND_VALUE_STRONG, HAND_DRAW_STRONG):
        return True
    if hand_class == HAND_VALUE_TP and hero_ip_closing:
        return True
    return False


# ====================================================================================
# §2 QUEM CHEGA COM O QUÊ (HRC) — perfis de range por PAPEL. source='construcao' (classifica
# a presença/força de um combo no range típico de cada papel; HRC não publica combo-a-combo).
#  - Opener EP/MP: o mais FORTE/alto; fraco em baixo conectado.
#  - Cold caller: CAPADO (quase nunca AA/KK/AK): 22-JJ, broadways suited, conectores; sets/2P
#    em board médio; raramente nuts em board de ás.
#  - BB: o MAIS LARGO (tudo em baixo/pareado baixo), age primeiro, joga muito de check.
#  (15-25bb cold call é raro — multiway de verdade é 30bb+ ou BB completando atrás de call.)
# ====================================================================================
ROLE_OPENER = 'opener'               # abriu EP/MP
ROLE_CALLER_IP = 'caller_ip'         # cold caller em posição (BTN/CO)
ROLE_CALLER_MIDDLE = 'caller_middle'  # cold caller no meio (sanduíche)
ROLE_BB = 'bb'                       # big blind completou / defendeu

ROLES = (ROLE_OPENER, ROLE_CALLER_IP, ROLE_CALLER_MIDDLE, ROLE_BB)

_PREMIUM_PAIRS = {'QQ', 'KK', 'AA'}
_CAP_EXCLUDE = {'AA', 'KK', 'AKs', 'AKo'}   # o que o cold caller QUASE NUNCA tem (capado)


def in_role_range(role, combo):
    """§2: True se o combo pertence ao range TÍPICO do papel (HRC). CONSTRUÇÃO — aproxima a
    composição publicada, não enumera combo-a-combo. Usado p/ auditar a presença, não p/
    decidir. Regras:
      - opener EP/MP: pares médios+/broadways/Ax forte; NÃO conectores baixos soltos.
      - cold caller (IP ou meio): CAPADO -> 22-JJ, broadways suited, conectores; sem AA/KK/AK.
      - BB: quase tudo (o mais largo)."""
    hi, lo, suited, is_pair = parse_combo(combo)
    c = str(combo).strip()
    if role == ROLE_BB:
        return True                                 # o mais largo
    if role in (ROLE_CALLER_IP, ROLE_CALLER_MIDDLE):
        if c in _CAP_EXCLUDE:
            return False                            # capado: sem AA/KK/AK
        if is_pair:
            return _rank_i(hi) <= _rank_i('J')      # 22-JJ
        if suited and _rank_i(lo) >= _rank_i('9'):
            return True                             # broadways/suited conectados
        if (not is_pair) and abs(_rank_i(hi) - _rank_i(lo)) == 1:
            return True                             # conectores
        if suited and hi in ('A', 'K') and _rank_i(lo) <= _rank_i('5'):
            return True                             # suited gappers baixos (Axs/Kxs)
        return False
    # opener EP/MP: o mais forte/alto
    if is_pair:
        return _rank_i(hi) >= _rank_i('5')          # 55+
    if hi == 'A':
        return True if suited else _rank_i(lo) >= _rank_i('T')   # Axs; ATo+
    if hi == 'K':
        return _rank_i(lo) >= _rank_i('T')          # KTo+/KTs+
    if suited and _rank_i(hi) >= _rank_i('T') and _rank_i(lo) >= _rank_i('9'):
        return True                                 # broadways suited
    return False


def caller_has_nuts_potential(combo, board_texture):
    """§2: o cold caller é CAPADO. Tem sets/2P em board MÉDIO; raramente nuts em board de ÁS.
    Devolve True quando a mão do caller PODE ser nuts/quase-nuts nessa textura (p/ não ignorar
    os sets dele em board médio — erro proibido §9). CONSTRUÇÃO."""
    hi, lo, suited, is_pair = parse_combo(combo)
    if board_texture == TEX_ACE_HIGH:
        return str(combo).strip() in _CAP_EXCLUDE or is_pair and _rank_i(hi) >= _rank_i('Q')
    if board_texture in (TEX_MEDIUM, TEX_LOW_CONNECTED):
        if is_pair and _rank_i(hi) <= _rank_i('J'):
            return True                             # sets de 22-JJ são reais no meio
        if (not is_pair) and suited and abs(_rank_i(hi) - _rank_i(lo)) <= 2:
            return True                             # 2P/combo em board conectado
    return False


# ====================================================================================
# §3 DISTRIBUIÇÕES POR PAPEL — flop/turn/river (FAIXAS -> ponto médio). source='heuristica'.
# As faixas vêm do guia; usamos o ponto médio e marcamos heurística. A frequência é da AÇÃO
# de agressão (bet/raise) do papel; o resto é defesa (check/call/fold) pela força.
# ====================================================================================
TEX_HIGH_DRY = 'high_dry'            # A-alto/K-alto seco (bom p/ o opener)
TEX_ACE_HIGH = 'ace_high'            # board de ÁS (caller raramente tem nuts aqui — §2)
TEX_MEDIUM = 'medium'                # médio (favorece o range do caller: sets)
TEX_LOW_CONNECTED = 'low_connected'  # baixo conectado (favorece o BB)
TEX_WET = 'wet'                      # molhado (muitos draws)

STREET_FLOP = 'flop'
STREET_TURN = 'turn'
STREET_RIVER = 'river'

# §3 OPENER — c-bet 25-33% size em alto/seco; FREQ ~40-55% (vs ~80% HU); check muito em
# médio/baixo. Turn 2ª barrela só TP boa+/overpair/2P+/draws 8+. River valor com 2P+; blefe
# raro só c/ bloqueador do draw falhado.
# HOMOLOG. Camille 13/12 (bloco 1): as faixas de board MÉDIO (15-30%) e BAIXO (10-25%) estão
# CONFIRMADAS como construção DENTRO da faixa do guia ("check muito") — permanecem marcadas
# source='construcao' (não viram número do guia; o guia não publica o ponto, só a direção).
OPENER_CBET_FREQ = {
    TEX_HIGH_DRY: _mid(0.40, 0.55),      # faixa publicada (vs ~80% HU) — heuristica
    TEX_MEDIUM: _mid(0.15, 0.30),        # CONFIRMADO Camille 13/12 — construção (dentro do "muito")
    TEX_LOW_CONNECTED: _mid(0.10, 0.25),  # CONFIRMADO Camille 13/12 — construção (favorece BB)
    TEX_WET: _mid(0.20, 0.35),           # construção
}
# Proveniência por textura (bloco 1): alto/seco = heuristica (faixa publicada); demais = construcao.
OPENER_CBET_FREQ_SOURCE = {
    TEX_HIGH_DRY: 'heuristica',
    TEX_MEDIUM: 'construcao',
    TEX_LOW_CONNECTED: 'construcao',
    TEX_WET: 'construcao',
}

# §3 CALLER IP — ataca quando TODOS checam (33-50%); vs aposta paga par bom/draw, raise=set/2P;
# turn aposta em pote checado c/ valor e draws; river valor fino pequeno quando checado.
CALLER_IP_STAB_FREQ = _mid(0.33, 0.50)   # aposta quando checam p/ ele

# §3 BB — check 85-95%; donk 33% só em baixo conectado c/ 2P/set/draw forte.
BB_CHECK_FREQ = _mid(0.85, 0.95)
BB_DONK_FREQ = 0.33                      # faixa publicada pontual (board baixo conectado, mão forte)

# §3 LIMPADO (§6-E) — ninguém forte; TP é valor; 33-50% com par bom e draws.
LIMPED_BET_FREQ = _mid(0.33, 0.50)


# ------------------------------------------------------------------------------------
# MONOTONICIDADE DOS SPLITS DE DEFESA (homolog. Camille 13/12, bloco 2). Os splits de defesa
# ficam CONSTRUÇÃO, mas SOB INVARIANTE: classe mais forte e posição melhor continuam (não
# foldam) >= classe mais fraca / posição pior. Implementamos a freq de continuação como um
# PRODUTO de dois fatores ORDENADOS -> monotônico por construção em cada eixo. source='construcao'.
# ------------------------------------------------------------------------------------
POS_IP = 'ip'          # em posição (melhor): continua mais
POS_OOP = 'oop'        # fora de posição (opener/BB)
POS_MIDDLE = 'middle'  # o meio: o mais apertado (reg.3)

# Ordem de FORÇA (fraca -> forte) e de POSIÇÃO (pior -> melhor) — usadas pelo teste do invariante.
HAND_STRENGTH_ORDER = (HAND_AIR, HAND_DRAW_WEAK, HAND_VALUE_MED, HAND_DRAW_STRONG,
                       HAND_VALUE_TP, HAND_VALUE_STRONG)
POSITION_ORDER = (POS_MIDDLE, POS_OOP, POS_IP)

# Teto de continuação (fração que NÃO folda) por classe — ESTRITAMENTE crescente na ordem acima.
_CONT_CEIL = {
    HAND_AIR: 0.12,
    HAND_DRAW_WEAK: 0.35,
    HAND_VALUE_MED: 0.55,
    HAND_DRAW_STRONG: 0.80,
    HAND_VALUE_TP: 0.85,
    HAND_VALUE_STRONG: 1.00,
}
# Fator de posição — ESTRITAMENTE crescente de meio -> oop -> ip.
_POS_CONT = {POS_MIDDLE: 0.70, POS_OOP: 0.90, POS_IP: 1.00}


def continuation_freq(hand_class, position):
    """Freq de CONTINUAÇÃO (não-fold) ao ENFRENTAR aposta, por classe×posição. INVARIANTE de
    MONOTONICIDADE (homolog. Camille 13/12): é o produto de dois fatores ordenados, logo
    classe mais forte e posição melhor continuam >= classe mais fraca / posição pior. source=
    'construcao'. Levanta KeyError em classe/posição desconhecida."""
    return min(1.0, _CONT_CEIL[hand_class] * _POS_CONT[position])


def _defense_split(bet_freq, hand_class, *, can_raise=True, facing_bet=False,
                   position=POS_OOP):
    """Reparte a massa de NÃO-aposta (1-bet_freq) pela força da mão (construção, regras §1).
      - COM INICIATIVA (`facing_bet=False`): a massa de não-aposta é CHECK (mantém a mão de
        graça — não folda de graça, LEI nunca foldar com check).
      - ENFRENTANDO APOSTA (`facing_bet=True`): a massa continua (call/raise) por
        `continuation_freq(classe, posição)` e o resto FOLDA -> respeita a MONOTONICIDADE
        (bloco 2). Valor forte mistura raise; demais pagam."""
    bet_freq = float(bet_freq)
    rest = max(0.0, 1.0 - bet_freq)
    d = {k: 0.0 for k in ACTIONS}
    d['bet'] = bet_freq
    if not facing_bet:
        d['check'] += rest                            # iniciativa: não folda de graça
        return _normalize(d)
    cont = continuation_freq(hand_class, position)    # fração do rest que continua (monotônico)
    cont_mass = rest * cont
    d['fold'] += rest - cont_mass
    if hand_class == HAND_VALUE_STRONG and can_raise:
        d['raise'] += cont_mass * 0.5
        d['call'] += cont_mass * 0.5
    else:
        d['call'] += cont_mass
    return _normalize(d)


def opener_distribution(street, texture, hand_class):
    """§3 OPENER por rua/textura/classe. FLOP: c-bet pela freq de textura, só com motivo (reg.1);
    TURN: 2ª barrela só TP boa+/overpair/2P+/draw forte; RIVER: valor com 2P+, blefe raro
    (só draw forte falhado = semiblefe -> aqui já sem equity -> não blefa). source='heuristica'
    (freqs) + 'construcao' (split de defesa)."""
    if street == STREET_FLOP:
        base = OPENER_CBET_FREQ.get(texture, 0.3)
        freq = base if bet_has_reason(hand_class) else base * 0.25  # sem motivo: quase não aposta
        if hand_class == HAND_AIR:
            freq = 0.0                                 # não blefa sem equity (reg.2)
        return _defense_split(freq, hand_class, can_raise=False)
    if street == STREET_TURN:
        # 2ª barrela só valor forte, overpair, TP boa, ou draw forte (semiblefe)
        if hand_class in (HAND_VALUE_STRONG, HAND_VALUE_TP, HAND_DRAW_STRONG):
            return _defense_split(0.5, hand_class, can_raise=False)
        return _defense_split(0.0, hand_class, can_raise=False)   # desiste do barril
    # RIVER: valor com 2P+ ; sem draw p/ semiblefe -> não blefa
    if hand_class == HAND_VALUE_STRONG:
        return _defense_split(0.75, hand_class, can_raise=False)
    if hand_class == HAND_VALUE_TP:
        return _defense_split(0.15, hand_class, can_raise=False)  # TP não é nuts (reg.4): aposta magra/rara
    return _defense_split(0.0, hand_class, can_raise=False)


def caller_ip_distribution(street, hand_class, *, everyone_checked=False):
    """§3 CALLER IP. Se TODOS checaram p/ ele: ataca 33-50% (com motivo/semiblefe). Vs aposta:
    paga par bom/draw, raise com set/2P. River: valor fino pequeno quando checado. source=
    'heuristica' (freq) + 'construcao' (split)."""
    if everyone_checked:
        freq = CALLER_IP_STAB_FREQ if (bet_has_reason(hand_class) or bluff_allowed(hand_class)) else 0.0
        if street == STREET_RIVER and hand_class == HAND_VALUE_TP:
            freq = 0.30                                # valor fino pequeno quando checado
        return _defense_split(freq, hand_class, can_raise=False)
    # enfrentando aposta: raise=set/2P; call par bom/draw; resto fold (monotônico, IP)
    return _defense_split(0.0, hand_class, can_raise=True, facing_bet=True, position=POS_IP)


def caller_middle_distribution(street, hand_class, *, has_player_behind=True):
    """§3 CALLER NO MEIO — o MAIS APERTADO (reg.3). Vs aposta com alguém atrás só forte e draws
    de nuts; turn sem flutuar; river folda muito vs aposta grande. source='construcao' (a spec
    dá a direção 'o mais apertado', não números)."""
    d = {k: 0.0 for k in ACTIONS}
    if hand_class == HAND_VALUE_STRONG:
        d['raise'] = 0.4
        d['call'] = 0.6
    elif hand_class == HAND_DRAW_STRONG:
        d['call'] = 0.7 if not has_player_behind else 0.5   # draw de nuts continua; com gente atrás, mais cauto
        d['fold'] = 1.0 - d['call']
    else:
        d['fold'] = 1.0                                # nem TP boa sem draw no meio
    return _normalize(d)


def bb_distribution(street, texture, hand_class):
    """§3 BB — check 85-95%; donk 33% só em baixo conectado c/ 2P/set/draw forte. Turn x/call
    draw e TP, x/raise só forte. River x/call ou fold pela força; x/raise blefe quase nunca.
    source='heuristica' (freqs) + 'construcao' (split). Modela a AÇÃO espontânea do BB (donk);
    a resposta a aposta (x/call, x/raise) é o split defensivo."""
    if street == STREET_FLOP:
        donk = 0.0
        if texture == TEX_LOW_CONNECTED and hand_class in (HAND_VALUE_STRONG, HAND_DRAW_STRONG):
            donk = BB_DONK_FREQ                        # donk 33% só aqui, mão forte
        return _defense_split(donk, hand_class, can_raise=False)
    # turn/river: BB joga de check -> x/raise só forte, x/call draw/TP, senão fold
    d = {k: 0.0 for k in ACTIONS}
    if hand_class == HAND_VALUE_STRONG:
        d['raise'] = 0.5                               # x/raise forte
        d['call'] = 0.5
    elif hand_class in (HAND_VALUE_TP, HAND_DRAW_STRONG):
        d['call'] = 0.8                                # x/call
        d['check'] = 0.2
    else:
        d['check'] = 0.5
        d['fold'] = 0.5
    return _normalize(d)


def role_distribution(role, street, hand_class, *, texture=TEX_MEDIUM,
                      everyone_checked=False, has_player_behind=True):
    """Despacha a distribuição §3 pelo PAPEL. Fachada única p/ o contrato/auditor."""
    if role == ROLE_OPENER:
        return opener_distribution(street, texture, hand_class)
    if role == ROLE_CALLER_IP:
        return caller_ip_distribution(street, hand_class, everyone_checked=everyone_checked)
    if role == ROLE_CALLER_MIDDLE:
        return caller_middle_distribution(street, hand_class, has_player_behind=has_player_behind)
    if role == ROLE_BB:
        return bb_distribution(street, texture, hand_class)
    raise KeyError('papel multiway desconhecido: %r' % (role,))


# ====================================================================================
# §4 OS RAMOS. source='heuristica' (regras do guia) + 'construcao' (splits). Respostas a
# linhas específicas de multiway: donk do BB, sanduíche, check-raise MW, call de dois, overcall.
# ====================================================================================

def vs_bb_donk(hand_class, texture):
    """DONK do BB (em opener/caller): o BB só donka board baixo conectado por VANTAGEM DE NUTS
    (2P+/draw forte). Portanto NÃO se ataca o donk como missed c-bet (erro §9). Resposta:
    raise SÓ o topo (2P+/set); call TP bom e draw forte (pelo preço); ar folda. Devolve dist.
    source='heuristica' (não blefa o donk) + 'construcao' (split)."""
    d = {k: 0.0 for k in ACTIONS}
    if hand_class == HAND_VALUE_STRONG:
        d['raise'] = 0.6                              # raise só topo
        d['call'] = 0.4
    elif hand_class in (HAND_VALUE_TP, HAND_DRAW_STRONG):
        d['call'] = 1.0                               # call TP bom / draw forte pelo preço
    else:
        d['fold'] = 1.0                               # ar folda; NÃO bluff-raise o donk
    return _normalize(d)


SANDWICH_CONTINUE = 'continue'
SANDWICH_CONTINUE_THIN = 'continue_thin'   # TP boa só IP fechando a ação
SANDWICH_FOLD = 'fold'


def sandwich_class(hand_class, *, hero_ip_closing=False, in_middle=False):
    """SANDUÍCHE (aposta+call na frente) — regra 5. Continuar = 2P+, set, draw de nuts/combo.
    TP boa SÓ se IP fechando a ação (continue_thin). No MEIO nem TP boa sem draw -> fold.
    Devolve SANDWICH_CONTINUE / SANDWICH_CONTINUE_THIN / SANDWICH_FOLD. source='heuristica'."""
    if hand_class in (HAND_VALUE_STRONG, HAND_DRAW_STRONG):
        return SANDWICH_CONTINUE
    if hand_class == HAND_VALUE_TP and hero_ip_closing and not in_middle:
        return SANDWICH_CONTINUE_THIN
    return SANDWICH_FOLD


def vs_checkraise_mw(hand_class, *, price_ok=False):
    """CHECK-RAISE em multiway = FORTE (dois ranges respeitados). TP folda; continuam 2P+ e
    combo draws COM PREÇO (`price_ok`); blefe NUNCA (não existe blefar de volta aqui). Devolve
    dist. source='heuristica'."""
    d = {k: 0.0 for k in ACTIONS}
    if hand_class == HAND_VALUE_STRONG:
        d['call'] = 0.7
        d['raise'] = 0.3                              # 2P+ continua (parte re-raise)
    elif hand_class == HAND_DRAW_STRONG and price_ok:
        d['call'] = 1.0                               # combo draw com preço
    else:
        d['fold'] = 1.0                               # TP folda; sem preço o draw folda
    return _normalize(d)


def turn_after_two_calls(hand_class, *, in_middle=False):
    """Você APOSTA e tomou CALL de DOIS -> no turn o range encolhe pro VALOR FORTE e draws
    combinados; o MEIO dá check e desiste do pote grande (regra 4: TP não é nuts). Devolve
    dist da 2ª barrela. source='heuristica' (encolhe) + 'construcao' (split)."""
    if in_middle:
        return _normalize({'check': 1.0})             # o meio desiste do pote grande
    d = {k: 0.0 for k in ACTIONS}
    if hand_class == HAND_VALUE_STRONG:
        d['bet'] = 0.8                                # valor forte barrela
        d['check'] = 0.2
    elif hand_class == HAND_DRAW_STRONG:
        d['bet'] = 0.5                                # draw combinado (semiblefe)
        d['check'] = 0.5
    else:
        d['check'] = 1.0                              # TP/par médio: desiste do barril (reg.4)
    return _normalize(d)


def overcall_vs_allin(hand_class, *, is_pko=False, third_can_enter_bigger=False):
    """ALL-IN de um terceiro (OVERCALL): o preço MELHORA, mas os dois ranges são fortes ->
    overcall pelos RANGES (não por impulso de bounty). Em PKO o bounty DIVIDE com outro
    cobridor: se um TERCEIRO pode entrar com MAIS fichas, NÃO pague só pelo bounty. Devolve
    dict(action, reason, bounty_discipline). source='heuristica'."""
    overcall = hand_class in (HAND_VALUE_STRONG,)     # só valor forte faz overcall de verdade
    if hand_class == HAND_DRAW_STRONG:
        overcall = True                               # combo draw de nuts pelo preço melhorado
    bounty_discipline = True
    if is_pko and third_can_enter_bigger:
        # não inflar o overcall pelo bounty quando há cobridor maior atrás
        bounty_discipline = True
        reason = 'pko: bounty divide com cobridor maior -> overcall só pelos ranges'
    else:
        reason = 'overcall pelos ranges do app (base PKO/overcall), nunca por impulso de bounty'
    return dict(action=('call' if overcall else 'fold'), reason=reason,
                bounty_discipline=bounty_discipline, source='heuristica')


# ====================================================================================
# §5 SIZES — FAIXAS do guia (ponto médio), amarradas ao propósito. source='heuristica'.
# O jogo real usa o slider (1/3, 1/2, 2/3, all-in) — aqui devolvemos a FAIXA-alvo em %pote
# p/ auditar qual botão do slider cai dentro dela. (LEI: só sizes do slider; ver memória.)
# ====================================================================================
SIZE_PROTECTION_THIN = 'protection_thin'   # proteção/valor fino em SECO: 25-33%
SIZE_VALUE_DRAWS = 'value_draws'           # valor com DRAWS na mesa: 50-75%
SIZE_SEMIBLUFF = 'semibluff'               # semiblefe (menos frequente que HU): 50-66%
SIZE_RIVER_VALUE = 'river_value'           # river de valor (2P+ vs força média): 66-100%

SIZE_FAIXAS = {
    SIZE_PROTECTION_THIN: (0.25, 0.33),
    SIZE_VALUE_DRAWS: (0.50, 0.75),
    SIZE_SEMIBLUFF: (0.50, 0.66),
    SIZE_RIVER_VALUE: (0.66, 1.00),
}

# Botões do slider (fração do pote) — LEI "sizes pós-flop = slider".
_SLIDER = {'1/3': 1 / 3, '1/2': 0.5, '2/3': 2 / 3, 'pot': 1.0, 'all_in': None}


def recommend_size(purpose):
    """Faixa-alvo de size (em fração do pote) pelo PROPÓSITO (§5) + ponto médio + o botão do
    slider mais próximo dentro da faixa. Devolve dict(faixa, mid, slider, source). Levanta se
    o propósito for desconhecido."""
    faixa = SIZE_FAIXAS.get(purpose)
    if faixa is None:
        raise KeyError('propósito de size desconhecido: %r' % (purpose,))
    lo, hi = faixa
    mid = _mid(lo, hi)
    # botão do slider dentro da faixa mais perto do mid
    cands = {k: v for k, v in _SLIDER.items() if v is not None and lo <= v <= hi}
    if not cands:
        slider = min((k for k in _SLIDER if _SLIDER[k] is not None),
                     key=lambda k: abs(_SLIDER[k] - mid))
    else:
        slider = min(cands, key=lambda k: abs(cands[k] - mid))
    return dict(faixa=faixa, mid=mid, slider=slider, source='heuristica')


# ====================================================================================
# §6 SITUAÇÕES-TIPO A-E. source='heuristica' (caracterização e números do guia) +
# 'construcao' onde o guia dá só a direção.
# ====================================================================================
SITUACOES = {
    'A': dict(
        seats=('EP', 'BTN', 'BB'),
        nota='EP fica no MEIO quando o BB aposta; BTN beneficiado (IP, fecha a ação).',
        hero_middle='EP', beneficiado='BTN', source='heuristica'),
    'B': dict(
        seats=('EP', 'MP', 'BB'),
        nota='Dois ranges FORTES: EP aposta ainda MENOS; MP tem os sets; BB check-fold padrão.',
        opener_cbet_hint='menos', bb='check_fold', source='heuristica'),
    'C': dict(
        seats=('EP', 'MP', 'BTN', 'BB?'),
        nota='Mão média vencedora = 2P+; MP (sanduíche) mais folda; turn/river quase sem blefe.',
        value_threshold=HAND_VALUE_STRONG, source='heuristica'),
    'D': dict(
        seats=('CO', 'BTN', 'BB'),
        nota='Ranges LARGOS: c-bet pequena do CO ainda funciona em alto/seco; BB ganha '
             'check-raise em board baixo.',
        co_cbet_high_dry=_mid(0.45, 0.55), bb_checkraise_low=True, source='heuristica'),
    'E': dict(
        seats=('limpado',),
        nota='Pote LIMPADO: ninguém forte; TP é VALOR; 33-50% com par bom e draws.',
        bet_freq=_mid(0.33, 0.50), tp_is_value=True, source='heuristica'),
}


def situation_profile(label):
    """Caracterização da situação-tipo (§6) por rótulo 'A'..'E'. Levanta KeyError se inválido."""
    key = str(label).strip().upper()
    prof = SITUACOES.get(key)
    if prof is None:
        raise KeyError('situação-tipo desconhecida: %r' % (label,))
    return dict(prof)


# ====================================================================================
# §7 TORNEIO — SPR curto / ICM / PKO. source='heuristica'.
# ====================================================================================
def tournament_short_commit(stack_bb, hand_class):
    """15-25bb, SPR 2-3 (§7): TP boa/overpair APOSTA E VAI (comita no flop); draw fraco que te
    deixa sem fichas DECIDE no flop (não floateia p/ busted). Devolve dict(commit, decide_flop,
    spr_band, source). `commit`=True p/ TP+/overpair; `decide_flop`=True p/ draw fraco curto."""
    s = float(stack_bb)
    short = 15.0 <= s <= 25.0 or s < 15.0
    commit = short and hand_class in (HAND_VALUE_TP, HAND_VALUE_STRONG)
    decide_flop = short and hand_class == HAND_DRAW_WEAK
    return dict(commit=commit, decide_flop=decide_flop,
                spr_band=_SPR_SHORT_RANGE if short else None, source='heuristica')


def icm_prefers_check_call(hand_class, *, in_middle=False):
    """ICM (§7): tudo mais apertado; PREFIRA check-call a apostar e tomar raise; quem está no
    MEIO sofre a pressão do chip leader. Devolve True quando a recomendação é check-call em vez
    de aposta (valor marginal/TP, ainda mais no meio). source='heuristica'."""
    if hand_class == HAND_VALUE_STRONG:
        return False                                  # valor forte ainda aposta
    if in_middle:
        return True                                   # o meio sofre -> passivo
    return hand_class in (HAND_VALUE_TP, HAND_VALUE_MED)


def pko_overcall_guard(*, third_can_enter_bigger):
    """PKO (§7): o bounty DIVIDE com outro cobridor -> NÃO pague só pelo bounty com um terceiro
    podendo entrar com MAIS fichas. Devolve dict(pay_for_bounty_only, reason). source='heuristica'."""
    pay_for_bounty_only = False                       # nunca pagar SÓ pelo bounty
    reason = ('cobridor maior atrás -> bounty dividido; decide pelos ranges'
              if third_can_enter_bigger else 'decide pelos ranges, bounty é bônus')
    return dict(pay_for_bounty_only=pay_for_bounty_only, reason=reason, source='heuristica')


# ====================================================================================
# §8 OVERLAY HUD/TAGS (lei do Eduardo). Perfis dos VILÕES no pote. Redistribui a DISTRIBUIÇÃO
# (não vira veredito). source='heuristica' (regras/cores) + 'construcao' (magnitudes bounded).
#  Station no pote (qq assento): fold conjunto desaba -> blefe/semiblefe-de-blefe MORREM;
#    valor engrossa. DOIS stations: até o semiblefe vira valor puro.
#  🟡 bot caller: range capado + linhas medidas (os sets no board médio são reais).
#  ⬜ nit no meio: sanduíche perfeito -> aposta ganha fold extra; se CONTINUA = monstro -> aperta.
#  🟠 maníaco: aumenta em multiway -> valor mais largo vs os raises dele; blefe segue morto.
#  🔴 amigo no pote (Suprema): anticolisão -> sem blefe/iso que o atinja.
#  ❔ UNKNOWN de DOIS EIXOS (bloco 3, casa CANÔNICA — Lei do Field do Cash portada; as outras
#     famílias adotam a MESMA regra): no eixo do BLEFE, desconhecido = station (blefe puro OFF
#     vs desconhecido); no eixo do VALOR, desconhecido = base (joga normal). NÃO é
#     unknown=station inteiro. Determinístico (zera agressão de blefe), sem magnitude.
# ====================================================================================
PROFILE_REG = 'reg'
PROFILE_BOT = 'bot'                 # 🟡 bot caller: range capado, linhas medidas
PROFILE_STATION = 'station'
PROFILE_NIT = 'nit'                 # ⬜
PROFILE_MANIAC = 'maniac'           # 🟠
PROFILE_FRIEND = 'friend'           # 🔴 amigo/NVT
PROFILE_UNKNOWN = 'unknown'

# MAGNITUDES CONTÍNUAS do overlay — PLACEHOLDER NEUTRO (homolog. Camille 13/12, bloco i). As
# magnitudes contínuas (boost do nit, fração fold->call do maníaco, rampa de ICM) NÃO ganham
# número ainda: o efeito APLICADO é ZERO e cada uma fica PENDENTE-S0, com o número PRETENDIDO
# guardado só para o LOG (meta['pending_s0']). As REGRAS DETERMINÍSTICAS seguem valendo
# (station zera agressão de blefe; 2 stations -> semiblefe vira valor; friend sem exploit;
# monstro no meio aperta; unknown eixo-blefe OFF). Só as magnitudes contínuas são neutralizadas.
NIT_BOOST_WOULD = 0.15              # PENDENTE-S0: quanto o nit no meio moveria check->bet
MANIAC_DEFEND_FRAC_WOULD = 0.5     # PENDENTE-S0: fração do fold que o maníaco moveria p/ call


def _log_pending_s0(meta, knob, **fields):
    """Registra em meta['pending_s0'] uma magnitude contínua NEUTRALIZADA (efeito aplicado=0),
    com o número PRETENDIDO para auditoria/homologação na S0. Não altera a distribuição."""
    meta.setdefault('pending_s0', [])
    rec = dict(knob=knob, applied=0.0, status='PENDENTE-S0')
    rec.update(fields)
    meta['pending_s0'].append(rec)


def _kill_aggression(d):
    """Zera a agressão (bet+raise) e migra a massa p/ check (temos iniciativa -> passar e
    realizar). Se não houver massa de check (enfrentando aposta), vai p/ fold."""
    mv = d['bet'] + d['raise']
    d['bet'] = 0.0
    d['raise'] = 0.0
    # com iniciativa a passividade é CHECK; enfrentando aposta vira fold (não paga de blefe)
    if 'check' in d:
        d['check'] += mv
    else:
        d['fold'] += mv


def apply_field_overlay(dist, villain_profiles, *, combo_is_bluff=False, is_semibluff=False,
                        hero_is_value=False, suprema=False, nit_in_middle=False,
                        nit_continues=False):
    """Overlay §8. `villain_profiles`: lista dos perfis dos vilões NO POTE. Devolve
    (dist_redistribuida, meta) com meta sinalizando value_thicken / semibluff_becomes_value /
    value_defends_wider (as peças qualitativas de 'engrossa valor' que são de RANGE/size, não
    de ação). Regras duras:
      - 🔴 amigo no pote + Suprema: anticolisão -> blefe/semiblefe-de-blefe não existem.
      - station(s): blefe puro morre; 1 station mata o semiblefe-de-blefe (realiza no check);
        2+ stations o semiblefe vira valor puro (mantém a aposta, flag value); valor engrossa.
      - 🟠 maníaco: blefe segue morto; valor defende mais largo vs os raises (fold->call).
      - ⬜ nit no meio: sanduíche -> se NÃO continua, a aposta de valor/fino ganha fold extra
        (check->bet boost); se CONTINUA no meio = monstro -> aperta (mata agressão não-forte).
      - ❔ unknown de DOIS EIXOS (bloco 3): no eixo do BLEFE = station (blefe puro OFF); no eixo
        do VALOR = base (joga normal). Casa canônica da regra (as outras famílias adotam igual).
    """
    d = {k: float(dist.get(k, 0.0)) for k in ACTIONS}
    profs = list(villain_profiles or [])
    meta = dict(value_thicken=False, semibluff_becomes_value=False,
                value_defends_wider=False, unknown_bluff_axis_off=False,
                pending_s0=[], source='heuristica')
    n_station = profs.count(PROFILE_STATION)
    has_friend = PROFILE_FRIEND in profs
    has_maniac = PROFILE_MANIAC in profs
    has_unknown = PROFILE_UNKNOWN in profs

    # 🔴 amigo/NVT na Suprema: anticolisão — sobrepõe tudo. Não atacamos o amigo com blefe.
    if has_friend and suprema:
        if combo_is_bluff or (is_semibluff and not hero_is_value):
            _kill_aggression(d)
        return _normalize(d), meta

    # ❔ UNKNOWN de DOIS EIXOS (bloco 3 — casa canônica, Lei do Field do Cash portada).
    # Eixo do BLEFE: desconhecido = station -> blefe puro OFF (determinístico, zera agressão).
    # Eixo do VALOR: desconhecido = base -> NO-OP (joga normal, sem value_thicken/size up).
    if has_unknown and combo_is_bluff:
        _kill_aggression(d)
        meta['unknown_bluff_axis_off'] = True

    # station(s) no pote: o fold conjunto desaba (§0).
    if n_station >= 1:
        if combo_is_bluff:
            _kill_aggression(d)                       # blefe puro morre no pote inteiro
        if is_semibluff:
            if n_station >= 2:
                meta['semibluff_becomes_value'] = True  # vira valor puro: mantém a aposta
            else:
                _kill_aggression(d)                   # 1 station: semiblefe-de-blefe morre (realiza)
        if hero_is_value:
            meta['value_thicken'] = True              # valor engrossa (size up — §5)

    # 🟠 maníaco: ele é um RAISE a mais, não o fold que falta.
    if has_maniac:
        if combo_is_bluff:
            _kill_aggression(d)                       # DETERMINÍSTICO: blefe segue morto
        if hero_is_value and d['fold'] > 0:
            # MAGNITUDE CONTÍNUA (fold->call) = NEUTRA (PENDENTE-S0): não aplica, só loga.
            meta['value_defends_wider'] = True        # sinal direcional (sem efeito aplicado)
            _log_pending_s0(meta, 'maniac_value_defends_wider',
                            would_move_fold_to_call=d['fold'] * MANIAC_DEFEND_FRAC_WOULD)

    # ⬜ nit no meio: sanduíche perfeito.
    if nit_in_middle:
        if nit_continues:
            # DETERMINÍSTICO: continua no meio = MONSTRO -> aperta: mata agressão se não for forte
            if not hero_is_value:
                _kill_aggression(d)
        else:
            # MAGNITUDE CONTÍNUA (boost check->bet) = NEUTRA (PENDENTE-S0): não aplica, só loga.
            if (hero_is_value or combo_is_bluff is False) and d['check'] > 0:
                _log_pending_s0(meta, 'nit_sandwich_boost',
                                would_move_check_to_bet=min(d['check'], NIT_BOOST_WOULD))

    return _normalize(d), meta


# ====================================================================================
# ICM (§7/§8): perto de bolha/FT o share de agressão ENCOLHE e o BLEFE SAI PRIMEIRO. A RAMPA
# (blefe some em discount<=0,5; valor só acima) é uma MAGNITUDE CONTÍNUA -> PLACEHOLDER NEUTRO
# (homolog. Camille 13/12, bloco i): efeito APLICADO = ZERO, PENDENTE-S0, com o corte PRETENDIDO
# só no LOG. A direção qualitativa de ICM (§7 'prefira check-call', 'tudo mais apertado') segue
# viva nas regras discretas (icm_prefers_check_call); a RAMPA numérica é que fica neutra.
# ====================================================================================
def apply_icm_discount(dist, discount, *, combo_is_bluff, log=None):
    """NEUTRO (PENDENTE-S0): NÃO encolhe a agressão (a rampa não tem número homologado). Devolve
    a distribuição INALTERADA. Se `log` (lista) for dado, registra o corte PRETENDIDO pela rampa
    dupla (blefe: frac=min(1,2*discount); valor: frac=max(0,2*discount-1)) para auditoria da S0."""
    d = {k: float(dist.get(k, 0.0)) for k in ACTIONS}
    f = min(1.0, max(0.0, float(discount)))
    if f > 0 and log is not None:
        frac = min(1.0, 2.0 * f) if combo_is_bluff else max(0.0, 2.0 * f - 1.0)
        log.append(dict(knob='icm_ramp', discount=f, combo_is_bluff=bool(combo_is_bluff),
                        would_cut_aggression=(d['bet'] + d['raise']) * frac,
                        applied=0.0, status='PENDENTE-S0'))
    return _normalize(d)                               # inalterado


# ====================================================================================
# §9 ERROS PROIBIDOS — como GUARDAS (True = a linha é um erro proibido). source='heuristica'.
# c-bet automática de HU · TP kicker fraco por 3 ruas · pagar no sanduíche com 2º par/gutshot ·
# blefar o river contra dois · ignorar os sets do cold caller em board médio · donk "pra ver".
# ====================================================================================
def err_auto_cbet_hu(*, is_multiway, bet_at_hu_freq):
    """ERRO: c-bet AUTOMÁTICA de HU num pote multiway (apostar na freq de HU, ~80%)."""
    return bool(is_multiway) and bool(bet_at_hu_freq)


def err_tp_weak_kicker_three_streets(hand_class, streets_bet):
    """ERRO: TP de kicker fraco apostando/pagando por 3 ruas (TP não é nuts, reg.4)."""
    return hand_class == HAND_VALUE_TP and int(streets_bet) >= 3


def err_call_sandwich_weak(hand_class, *, in_sandwich):
    """ERRO: pagar no SANDUÍCHE com 2º par/gutshot (par médio/draw fraco)."""
    return bool(in_sandwich) and hand_class in (HAND_VALUE_MED, HAND_DRAW_WEAK)


def err_bluff_river_vs_two(*, n_opponents, is_bluff, street):
    """ERRO: blefar o RIVER contra DOIS (ou mais) — o fold conjunto não fecha (§0)."""
    return street == STREET_RIVER and bool(is_bluff) and int(n_opponents) >= 2


def err_ignore_caller_sets_medium(combo, texture, *, barreling_big):
    """ERRO: ignorar os sets do cold caller em board MÉDIO (barrelar grande sem respeitar o
    range capado que tem sets)."""
    return bool(barreling_big) and caller_has_nuts_potential(combo, texture)


def err_donk_to_see(*, is_donk, hand_class):
    """ERRO: donk 'pra ver onde está' (donk sem ser 2P+/draw forte; o donk é por nuts)."""
    return bool(is_donk) and hand_class not in (HAND_VALUE_STRONG, HAND_DRAW_STRONG)


def forbidden_errors(context):
    """Varre os erros proibidos (§9) dado um `context` (dict). Devolve a lista de códigos
    disparados. Chaves usadas (todas opcionais): is_multiway, bet_at_hu_freq, hand_class,
    streets_bet, in_sandwich, n_opponents, is_bluff, street, combo, texture, barreling_big,
    is_donk. É a AUDITORIA do §9 — não decide, só sinaliza."""
    c = context
    out = []
    if err_auto_cbet_hu(is_multiway=c.get('is_multiway', False),
                        bet_at_hu_freq=c.get('bet_at_hu_freq', False)):
        out.append('auto_cbet_hu')
    if 'hand_class' in c and err_tp_weak_kicker_three_streets(c['hand_class'],
                                                              c.get('streets_bet', 0)):
        out.append('tp_weak_kicker_3streets')
    if 'hand_class' in c and err_call_sandwich_weak(c['hand_class'],
                                                    in_sandwich=c.get('in_sandwich', False)):
        out.append('call_sandwich_weak')
    if err_bluff_river_vs_two(n_opponents=c.get('n_opponents', 0),
                              is_bluff=c.get('is_bluff', False),
                              street=c.get('street')):
        out.append('bluff_river_vs_two')
    if 'combo' in c and 'texture' in c and err_ignore_caller_sets_medium(
            c['combo'], c['texture'], barreling_big=c.get('barreling_big', False)):
        out.append('ignore_caller_sets_medium')
    if 'hand_class' in c and err_donk_to_see(is_donk=c.get('is_donk', False),
                                             hand_class=c['hand_class']):
        out.append('donk_to_see')
    return out


# ====================================================================================
# §9 CONTRATO/MOTOR: distribuição(§3/§4) -> overlay(§8) -> ICM -> auditoria de erros(§9) ->
# sorteio(semente) -> log. SOMBRA. Devolve o registro p/ o auditor por papel/textura.
# ====================================================================================
def decide_multiway(role, street, hand_class, *, texture=TEX_MEDIUM, combo=None,
                    villain_profiles=None, everyone_checked=False, has_player_behind=True,
                    combo_is_bluff=False, is_semibluff=False, hero_is_value=False,
                    suprema=False, nit_in_middle=False, nit_continues=False,
                    icm_discount=0.0, seed=0, audit_context=None):
    """Decisão multiway (SOMBRA) p/ papel/rua/classe. Fluxo (§9):
      1) distribuição-base pela construção §3 (role_distribution).
      2) overlay §8 (perfis dos vilões) -> ICM.
      3) auditoria §9 (erros proibidos, se `audit_context`).
      4) sorteia (semente) e registra.
    Devolve dict: {distribution, action, seed, role, street, hand_class, texture, meta,
    errors, source}. source='heuristica'/'construcao' (nunca solver)."""
    base = role_distribution(role, street, hand_class, texture=texture,
                             everyone_checked=everyone_checked,
                             has_player_behind=has_player_behind)
    d, meta = apply_field_overlay(base, villain_profiles or [],
                                  combo_is_bluff=combo_is_bluff, is_semibluff=is_semibluff,
                                  hero_is_value=hero_is_value, suprema=suprema,
                                  nit_in_middle=nit_in_middle, nit_continues=nit_continues)
    # ICM NEUTRO (PENDENTE-S0): não altera a dist; o corte pretendido vai p/ meta['pending_s0'].
    d = apply_icm_discount(d, icm_discount, combo_is_bluff=combo_is_bluff,
                           log=meta.setdefault('pending_s0', []))
    errors = forbidden_errors(audit_context) if audit_context else []
    action, rec = sample_action(d, seed=seed)
    rec.update(role=role, street=street, hand_class=hand_class, texture=texture,
               combo=combo, meta=meta, errors=errors, source='heuristica')
    return rec
