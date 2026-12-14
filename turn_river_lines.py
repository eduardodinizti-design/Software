"""LINHAS DE TURN E RIVER — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec Henrique MTT 13/12.

DOUTRINA (§9 da spec): a política é uma DISTRIBUIÇÃO de ações por LINHA (spot × textura ×
classe de mão × perfil), nunca veredito puro. O motor AMOSTRA a distribuição e registra
(distribuição, ação sorteada, semente, linha, source) para auditoria de frequência no replay.

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no `preflop_advisor`/`operar_mesa`/decisão
viva. IMPACTO EM DECISÃO = ZERO. É a fundação auditável das linhas pós-flop (float, bet vs
missed c-bet, probe, delayed c-bet — ITEM1; bet-check-bet, três barris, river/WWSF, bluff
catcher — ITEM2; overlay de perfil + ICM + hipóteses [S0] — ITEM3). A integração no cérebro e
o auditor de replay são passos seguintes, sob homologação (lei do projeto: "nunca armar até
green").

Espelha o padrão de `squeeze_policy.py` e `threebet_policy.py` (frequência + overlay + icm +
amostrador). As primitivas puras (`sample_action`, `_normalize`, `_interp`) são DUPLICADAS de
propósito aqui — a refatoração para um `freq_policy.py` comum é dívida técnica declarada.

§9 — PROVENIÊNCIA (o que NÃO inventamos):
  - source='guia'       : número veio da spec/Guia NVT caps.7–14 (preço, MDF, saúde WWSF/WTSD).
  - source='construcao' : a spec dá a ESTRUTURA da linha (quando apostar/pagar/foldar), não a
    frequência exata; devolvemos o PAPEL da classe de mão e fatias construídas, marcadas.
  - source='heuristica' : julgamento direcional onde nem a estrutura é fechada (ramos sem
    solve, ex.: resposta ao check-raise de turn). Marcado, nunca como fato.
  Onde a spec NÃO dá nem estrutura fechada, o ponto fica PENDENTE e documentado — não inventamos.

LIMITE HERDADO DA ÁRVORE (declarado): solves de 40bb NÃO têm raise no turn → a frequência de
barril / probe / delayed c-bet sai INFLADA (o solve empurra pra ~100%). Aplicamos o DESCONTO
do limite da árvore onde a spec manda (§4 delayed; §3 probe; §6 barril) — ver
`apply_tree_limit_discount`.

Os exploits marcados [S0] na spec são HIPÓTESES (leaks genéricos do field), NÃO fatos: só
armam com a população do Eduardo confirmando (flag de população, default OFF/sombra — ITEM3).

[[nvt-henrique-hud-tags-iniciativa-1312]] [[nvt-cobertura-referencia-autoridade]]
[[nvt-posflop-cobertura-sem-gap]] [[nvt-regra-sem-donk-bet]] [[nvt-lei-think-obrigatorio-river5s]]
"""
from __future__ import annotations

import random

# ====================================================================================
# VOCABULÁRIO DE AÇÕES DAS LINHAS. bet_small = 33–50% do pote; bet_big = 66–100% do pote
# (a escada de sizes do §7). `raise` = check-raise / aumento como resposta; `all_in` = jam.
# Ordem canônica FIXA -> amostrador determinístico (como _COLS no squeeze).
# ====================================================================================
LINE_ACTIONS = ('fold', 'check', 'call', 'bet_small', 'bet_big', 'raise', 'all_in')

_BET_KEYS = ('bet_small', 'bet_big')

# Classes de mão pós-flop usadas em todas as linhas (consistente entre §§).
#   air         -> sem showdown, sem equity nova
#   draw        -> projeto (FD/OESD/combo)
#   marginal    -> bluff-catcher fraco (2º par, par baixo)
#   thin_value  -> valor fino (TP kicker fraco, top pair médio)
#   value       -> valor claro (TP bom+, overpair)
#   strong      -> 2 pares+ / set+ (nut-ish)
HAND_CLASSES = ('air', 'draw', 'marginal', 'thin_value', 'value', 'strong')


# ====================================================================================
# PRIMITIVAS PRÓPRIAS (duplicadas de propósito — ver docstring).
# ====================================================================================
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


def _normalize(dist, actions=LINE_ACTIONS):
    d = {k: max(0.0, float(dist.get(k, 0.0))) for k in actions}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def sample_action(dist, *, seed, actions=LINE_ACTIONS):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Devolve
    (acao, registro) com registro = {distribution, action, seed} p/ o log de auditoria.
    Itera na ordem canônica FIXA `actions` -> reprodutível."""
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


# ====================================================================================
# §0 MATEMÁTICA / REFERÊNCIAS (Guia caps.1 + 13 + 14). source='guia'.
# ====================================================================================

# Saúde do reg vencedor (cap.1 + cap.13) — faixas de referência, não metas.
HEALTH_RANGES = dict(
    wwsf=(0.46, 0.50),    # Won When Saw Flop
    wtsd=(0.27, 0.31),    # Went To ShowDown
    wsd=(0.50, 0.55),     # Won $ at ShowDown (W$SD)
    source='guia',
)

# §0 PREÇO: equity mínima p/ pagar uma aposta como fração do pote (cap.13). Âncoras EXATAS da
# spec: vs 33% -> 20%; vs 66% -> 28%; vs 75% -> 30%. A fórmula b/(1+2b) reproduz as âncoras.
PRICE_ANCHORS = {33: 0.20, 66: 0.28, 75: 0.30}   # guia (conferência das âncoras)


def equity_to_call(bet_pct_of_pot):
    """Equity mínima p/ pagar uma aposta de `bet_pct_of_pot`% do pote: b/(1+2b) (cap.13).
    Reproduz as âncoras da spec (33->0,20; 66->0,28; 75->0,30). source='guia'."""
    b = float(bet_pct_of_pot) / 100.0
    tot = 1.0 + 2.0 * b
    return (b / tot) if tot > 0 else 1.0


def mdf(bet_pct_of_pot):
    """MDF (Minimum Defense Frequency) vs aposta de `bet_pct_of_pot`% do pote: 1/(1+b)
    (cap.14). vs 75% -> 0,571 (a "defesa teórica 57%" do §8 regra 4). É TETO, NÃO META —
    contra field que blefa pouco, defende-se MENOS que o MDF. source='guia'."""
    b = float(bet_pct_of_pot) / 100.0
    return 1.0 / (1.0 + b)


# §0 WWSF: sobe com estas linhas; NÃO sobe com 3º barril vs pagador nem c-bet de ar em board
# ruim (cap.13). Classificador direcional p/ auditoria. source='guia' (lista da spec).
WWSF_UP_LINES = ('float', 'probe', 'delayed_cbet', 'thin_value', 'river_bluff_blocker')
WWSF_DOWN_LINES = ('third_barrel_vs_caller', 'cbet_air_bad_board')


def wwsf_pressure(line):
    """+1 se a linha tende a SUBIR o WWSF (saúde boa), -1 se tende a derrubá-lo (leak),
    0 caso neutro/desconhecido (cap.13). source='guia'."""
    if line in WWSF_UP_LINES:
        return 1
    if line in WWSF_DOWN_LINES:
        return -1
    return 0


# ====================================================================================
# LIMITE DA ÁRVORE — DESCONTO (declarado na doutrina). Solve de 40bb não tem raise no turn ->
# barril/probe/delayed inflam pra ~100%. O desconto REMOVE parte da massa de aposta e devolve
# ao check (é linha do range MÉDIO, não de tudo — §4). `factor` = fração da massa de aposta
# removida. source='construcao' (o ponto médio do desconto é julgamento, PENDENTE calibrar S0).
# ====================================================================================
TREE_LIMIT_DISCOUNT = 0.5    # construcao/PENDENTE: metade da inflação do solve 40bb


def apply_tree_limit_discount(dist, factor=TREE_LIMIT_DISCOUNT, *, bet_keys=_BET_KEYS):
    """Desconta a inflação do solve 40bb (sem raise no turn): remove `factor` da massa de
    aposta (bet_small+bet_big) e devolve ao `check`. Normaliza. Não mexe em fold/call/raise."""
    d = {k: float(dist.get(k, 0.0)) for k in LINE_ACTIONS}
    f = min(1.0, max(0.0, float(factor)))
    moved = 0.0
    for k in bet_keys:
        cut = d[k] * f
        d[k] -= cut
        moved += cut
    d['check'] += moved
    return _normalize(d)


# ====================================================================================
# PROVENIÊNCIA POR LINHA (source de cada §). Lido pelo contrato `decide_line`.
# ====================================================================================
LINE_SOURCE = {
    'float_flop': 'construcao',
    'float_turn_check': 'construcao',
    'float_turn_barrel': 'construcao',
    'float_turn_check_raise': 'heuristica',   # "forte (sem solve)" na própria spec
    'bet_vs_missed_cbet': 'construcao',
    'bet_vs_missed_response': 'construcao',
    'probe_turn': 'construcao',
    'probe_response': 'construcao',
    'delayed_cbet_turn': 'construcao',
    'delayed_cbet_response': 'construcao',
}


# ====================================================================================
# §1 FLOAT (cap.7). BTN vs CO/HJ IP é o melhor lugar. IP: board alto/seco + backdoor +
# overcard = float padrão. OOP: só com backdoors/overcards vs quem desiste no turn.
# ====================================================================================
def float_flop(hero_ip, *, board_high=False, board_dry=False, has_backdoor=False,
               has_overcard=False, villain_gives_up_turn=False):
    """§1: decide floatar o c-bet do flop (call=float). IP com board alto/seco + (backdoor ou
    overcard) = float padrão (BTN vs CO/HJ). OOP só com backdoors/overcards vs quem desiste no
    turn; senão fold. Devolve dist {call(=float), fold} normalizada. source='construcao'
    (o Guia dá a ESTRUTURA do spot, não a % — por isso construção, não guia)."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    ideal = board_high and board_dry and (has_backdoor or has_overcard)
    if hero_ip:
        if ideal:
            d['call'], d['fold'] = 0.75, 0.25      # melhor lugar: float padrão
        elif has_backdoor or has_overcard:
            d['call'], d['fold'] = 0.45, 0.55      # float parcial
        else:
            d['call'], d['fold'] = 0.15, 0.85      # sem razão -> quase sempre fold
    else:
        if (has_backdoor or has_overcard) and villain_gives_up_turn:
            d['call'], d['fold'] = 0.40, 0.60      # OOP só vs quem desiste
        else:
            d['call'], d['fold'] = 0.10, 0.90
    return _normalize(d)


def float_turn_check(hero_hand_class):
    """§1 ramo: ele CHECA o turn -> apostamos 33–50% com o float que pegou equity E parte do
    que não pegou (a linha dele quebrou). Mão com equity/draw/forte aposta quase sempre; ar
    aposta parte (semiblefe do float). Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('draw', 'thin_value', 'value', 'strong'):
        d['bet_small'], d['check'] = 0.80, 0.20
    elif hero_hand_class == 'marginal':
        d['bet_small'], d['check'] = 0.50, 0.50
    else:  # air: parte do que não pegou também aposta (linha dele quebrou)
        d['bet_small'], d['check'] = 0.55, 0.45
    return _normalize(d)


def float_turn_barrel(hero_hand_class):
    """§1 ramo: ele BARRELHA o turn -> float sem equity nova (air) FOLDA; com par/draw
    CONTINUA pelo preço. Devolve dist {call, fold}. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('draw', 'thin_value', 'value', 'strong'):
        d['call'], d['fold'] = 0.75, 0.25
    elif hero_hand_class == 'marginal':
        d['call'], d['fold'] = 0.45, 0.55
    else:  # air
        d['fold'] = 1.0
    return _normalize(d)


def float_turn_check_raise(hero_hand_class):
    """§1 ramo: ele CHECK-RAISE o turn -> FORTE (a spec diz "sem solve"): float vira catcher
    pelo preço, PADRÃO FOLD; só o topo continua. Devolve dist {call, fold}.
    source='heuristica' (ramo sem solve, direcional)."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class == 'strong':
        d['call'], d['fold'] = 0.60, 0.40
    elif hero_hand_class in ('value', 'draw'):
        d['call'], d['fold'] = 0.30, 0.70
    else:
        d['call'], d['fold'] = 0.10, 0.90      # padrão fold
    return _normalize(d)


# ====================================================================================
# §2 BET VS MISSED C-BET (cap.8). Agressor OOP que checa quase nunca tem mão forte -> apostar
# vs o check com range LARGO 33–50%. Ramo: paga -> turn valor fino ou desiste; aumenta ->
# check-raise raro e forte: continua 2P+/combo draw, resto folda.
# ====================================================================================
def bet_vs_missed_cbet(hero_hand_class='air'):
    """§2: o agressor checou o flop (missed c-bet). Apostamos vs o check com range LARGO
    33–50% — independe muito da mão (exploramos a fraqueza da linha dele). Valor claro aposta
    sempre; o resto aposta quase sempre. Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('value', 'strong', 'thin_value'):
        d['bet_small'], d['check'] = 0.90, 0.10
    else:
        d['bet_small'], d['check'] = 0.80, 0.20    # range largo
    return _normalize(d)


def bet_vs_missed_response(villain_action, hero_hand_class):
    """§2 ramo após nossa aposta vs missed c-bet. `villain_action`='call' -> turn: valor fino
    (continua apostando) ou desiste (check); 'raise' -> check-raise RARO e FORTE: continua
    2P+/combo draw (call), resto folda. Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if villain_action == 'call':
        if hero_hand_class in ('thin_value', 'value', 'strong'):
            d['bet_small'], d['check'] = 0.65, 0.35    # valor fino no turn
        else:
            d['check'] = 1.0                            # desiste (sem valor/sem showdown)
    elif villain_action == 'raise':
        if hero_hand_class in ('strong',):
            d['call'], d['fold'] = 0.80, 0.20
        elif hero_hand_class in ('value', 'draw'):      # 2P+/combo draw continua
            d['call'], d['fold'] = 0.55, 0.45
        else:
            d['fold'] = 1.0                             # resto folda (linha forte e rara)
    else:
        d['check'] = 1.0
    return _normalize(d)


# ====================================================================================
# §3 PROBE (cap.9). Quem checou ATRÁS no flop folda demais pra probe [S0] -> probe com valor
# fino, draws e blefes em TURNS BONS (overcard / carta que completa a NOSSA draw). Ramo:
# aumenta -> forte (continua topo do probe de valor e combo draws com preço); paga -> river
# decide. DESCONTO do limite da árvore aplicável (solve 40bb infla o probe).
# ====================================================================================
def probe_turn(hero_hand_class, *, good_turn=False, apply_discount=True):
    """§3: probe no turn (OOP, ele checou atrás no flop). Aposta valor fino / draws / blefes em
    turns BONS (overcard ou carta que completa a nossa draw -> `good_turn`). Fora de turn bom,
    probe mais seletivo. Aplica o DESCONTO do limite da árvore (solve 40bb sem raise no turn
    infla o probe). Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('thin_value', 'value', 'strong'):
        d['bet_small'], d['check'] = 0.75, 0.25
    elif hero_hand_class == 'draw':
        d['bet_small'], d['check'] = (0.70, 0.30) if good_turn else (0.45, 0.55)
    else:  # air -> blefe só em turn bom
        d['bet_small'], d['check'] = (0.45, 0.55) if good_turn else (0.20, 0.80)
    d = _normalize(d)
    if apply_discount:
        d = apply_tree_limit_discount(d)
    return d


def probe_response(villain_action, hero_hand_class):
    """§3 ramo. `villain_action`='raise' -> FORTE: continua o topo do probe de valor e combo
    draws COM PREÇO (call), resto folda; 'call' -> river decide (valor fino de novo ou check).
    Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if villain_action == 'raise':
        if hero_hand_class in ('value', 'strong'):
            d['call'], d['fold'] = 0.70, 0.30
        elif hero_hand_class == 'draw':
            d['call'], d['fold'] = 0.45, 0.55        # combo draw com preço
        else:
            d['fold'] = 1.0
    elif villain_action == 'call':
        if hero_hand_class in ('thin_value', 'value', 'strong'):
            d['bet_big'], d['check'] = 0.60, 0.40    # river: valor (escada maior)
        else:
            d['check'] = 1.0
    else:
        d['check'] = 1.0
    return _normalize(d)


# ====================================================================================
# §4 DELAYED C-BET (cap.10). Check no flop com o MEIO, aposta no turn; protege o range de
# check e realiza equity. DESCONTO do limite da árvore (o solve infla pra ~100%): é linha do
# range MÉDIO, não de tudo. Ramo: paga -> river valor fino ou check-back; aumenta -> catcher.
# ====================================================================================
def delayed_cbet_turn(hero_hand_class='thin_value', *, apply_discount=True):
    """§4: delayed c-bet no turn (checamos o flop com o meio). Linha do range MÉDIO -> aposta
    o turn. Aplica o DESCONTO do limite da árvore (solve infla pra ~100%; é meio, não tudo).
    Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('thin_value', 'value', 'strong', 'draw'):
        d['bet_small'], d['check'] = 0.85, 0.15
    elif hero_hand_class == 'marginal':
        d['bet_small'], d['check'] = 0.55, 0.45
    else:  # air
        d['bet_small'], d['check'] = 0.30, 0.70
    d = _normalize(d)
    if apply_discount:
        d = apply_tree_limit_discount(d)
    return d


def delayed_cbet_response(villain_action, hero_hand_class):
    """§4 ramo. `villain_action`='call' -> river: valor fino (aposta) ou check-back; 'raise' ->
    catcher PELO PREÇO (call/fold conforme força). Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if villain_action == 'call':
        if hero_hand_class in ('value', 'strong'):
            d['bet_big'], d['check'] = 0.65, 0.35
        elif hero_hand_class == 'thin_value':
            d['bet_small'], d['check'] = 0.45, 0.55
        else:
            d['check'] = 1.0                           # check-back
    elif villain_action == 'raise':
        if hero_hand_class in ('value', 'strong'):
            d['call'], d['fold'] = 0.65, 0.35
        elif hero_hand_class in ('thin_value', 'marginal'):
            d['call'], d['fold'] = 0.35, 0.65          # catcher pelo preço
        else:
            d['fold'] = 1.0
    else:
        d['check'] = 1.0
    return _normalize(d)
