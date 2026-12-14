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


def verbatim_solver_line(dist):
    """Transversal (ii): uma linha de SOLVER que soma 0,99 (ou != 1 por arredondamento publicado)
    fica VERBATIM — NÃO a pré-normalizamos. Devolve uma cópia tal-e-qual; o amostrador
    (`sample_action`) normaliza no sorteio. Preserva a proveniência do número publicado."""
    return dict(dist)


def sample_action(dist, *, seed, actions=LINE_ACTIONS):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Devolve
    (acao, registro) com registro = {distribution, action, seed} p/ o log de auditoria.
    Itera na ordem canônica FIXA `actions` -> reprodutível. NORMALIZA a dist no sorteio, então
    uma linha de solver VERBATIM (soma 0,99) é tratada corretamente sem pré-normalizar (ii)."""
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
# removida.
#
# HOMOLOGAÇÃO Camille (decisão 1): o fator 0,5 NÃO tem âncora no material — é CONSTRUÇÃO
# (NÃO 'guia'). Mantém-se o fator; a calibração virá da S0/lab contra as FREQUÊNCIAS REAIS de
# raise no turn (stacks 60/100bb têm raise no turn; o solve de 40bb não). PENDENTE-S0.
# ====================================================================================
TREE_LIMIT_DISCOUNT = 0.5    # construcao/PENDENTE-S0: metade da inflação do solve 40bb (sem âncora)
TREE_LIMIT_DISCOUNT_SOURCE = 'construcao'   # homolog. Camille: NÃO é 'guia'
TREE_LIMIT_DISCOUNT_PENDING = 'S0'          # calibrar vs freq. real de raise no turn


def apply_tree_limit_discount(dist, factor=TREE_LIMIT_DISCOUNT, *, bet_keys=_BET_KEYS):
    """Desconta a inflação do solve 40bb (sem raise no turn): remove `factor` da massa de
    aposta (bet_small+bet_big) e devolve ao `check`. Normaliza. Não mexe em fold/call/raise.
    source=TREE_LIMIT_DISCOUNT_SOURCE ('construcao', homolog. Camille — NÃO 'guia'); PENDENTE-S0."""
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
    # ITEM2
    'bet_check_bet_turn': 'construcao',
    'bet_check_bet_river': 'construcao',
    'three_barrel_value': 'guia',          # os SPR (4 / 6–7 / 13+) são da spec
    'three_barrel_bluff': 'construcao',
    'three_barrel_vs_raise': 'construcao',
    'river_value': 'guia',                 # sizes 66–100% da spec
    'river_bluff': 'construcao',
    'bluff_catch': 'construcao',           # ordenação construída; o MDF/preço são guia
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


# ====================================================================================
# §5 BET-CHECK-BET (cap.11) — a linha da mão MÉDIA. Aposta flop, CHECK turn (controle), valor
# fino no river; extrai 2 ruas de TP kicker fraco sem inchar o pote. Ramo: ele aposta o turn
# após nosso check -> pagamos com a mão média (era o plano), river check-call/fold pelo size;
# ele checa atrás -> river de valor fino a 33–50%.
# ====================================================================================
def bet_check_bet_turn(hero_hand_class='thin_value'):
    """§5: no TURN, a mão média CONTROLA -> CHECK (apostou o flop, checa o turn). Valor claro/
    strong pode seguir apostando (não é a linha B-C-B). Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('thin_value', 'marginal'):
        d['check'], d['bet_small'] = 0.85, 0.15       # controle (plano B-C-B)
    elif hero_hand_class in ('value', 'strong'):
        d['bet_small'], d['check'] = 0.60, 0.40       # segue apostando (não é B-C-B)
    else:
        d['check'] = 1.0
    return _normalize(d)


def bet_check_bet_river(villain_turn_action, hero_hand_class):
    """§5 ramo no RIVER. `villain_turn_action`='check' (checou atrás no turn) -> valor fino a
    33–50% (bet_small) com a mão média; ='bet' (apostou o turn, pagamos com a média — era o
    plano) -> river CHECK, e a decisão call/fold pelo size delega ao `bluff_catch`. Devolve
    dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if villain_turn_action == 'check':
        if hero_hand_class in ('thin_value', 'value', 'strong'):
            d['bet_small'], d['check'] = 0.70, 0.30    # valor fino
        else:
            d['check'] = 1.0
    elif villain_turn_action == 'bet':
        d['check'] = 1.0        # check-call/fold pelo size -> ver bluff_catch
    else:
        d['check'] = 1.0
    return _normalize(d)


# ====================================================================================
# §6 TRÊS BARRIS (cap.12) — valor pelo SPR. SPR 4 = 2 ruas + all-in; 6–7 = TP aguenta 2
# grandes; 13+ = TP vira CATCHER (não barril de valor). Blefe só com bloqueador/equity real e
# NUNCA contra pagador [S0: WTSD>35% = zero blefe grande]. Ramo: ele aumenta qualquer rua ->
# valor decide pelo SPR/preço; blefe folda.
# ====================================================================================
def tp_barrel_role(spr):
    """Papel do TOP PAIR no 3º barril conforme SPR (§6). source='guia' (os SPR da spec):
    <=4 -> 'value_jam' (2 ruas + all-in); <=7 -> 'value_two_big' (aguenta 2 grandes);
    >=13 -> 'catcher' (TP não é barril de valor); 7<SPR<13 -> 'marginal' (zona de julgamento)."""
    s = float(spr)
    if s <= 4:
        return 'value_jam'
    if s <= 7:
        return 'value_two_big'
    if s >= 13:
        return 'catcher'
    return 'marginal'


def three_barrel_value(spr, hero_hand_class):
    """§6: decisão do 3º barril de VALOR conforme SPR. strong (2P+/set) sempre barrilha grande;
    TP (value) segue o papel do SPR (`tp_barrel_role`): jam/2 grandes = barril, catcher =
    CHECK; thin_value quase não dispara 3º barril. Devolve dist. source='guia' (SPR da spec)."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    role = tp_barrel_role(spr)
    if hero_hand_class == 'strong':
        if float(spr) <= 4:
            d['all_in'], d['bet_big'] = 0.55, 0.45
        else:
            d['bet_big'], d['check'] = 0.85, 0.15
    elif hero_hand_class == 'value':          # TOP PAIR
        if role == 'value_jam':
            d['all_in'], d['bet_big'] = 0.45, 0.55
        elif role == 'value_two_big':
            d['bet_big'], d['check'] = 0.70, 0.30
        elif role == 'marginal':
            d['bet_small'], d['check'] = 0.45, 0.55
        else:  # catcher: TP vira catcher, NÃO barril de valor
            d['check'] = 1.0
    elif hero_hand_class == 'thin_value':
        d['check'], d['bet_small'] = 0.80, 0.20
    else:
        d['check'] = 1.0
    return _normalize(d)


def three_barrel_bluff(*, has_blocker=False, has_real_equity=False, villain_is_caller=False):
    """§6: 3º barril de BLEFE. NUNCA contra pagador (villain_is_caller -> check) [S0: WTSD>35%
    = zero blefe grande — o gate `villain_is_caller` é ligado pelo overlay §9/ITEM3]. Fora
    disso, precisa de BLOQUEADOR ou EQUITY real. Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if villain_is_caller:
        d['check'] = 1.0                       # NUNCA blefa vs pagador
    elif has_blocker or has_real_equity:
        d['bet_big'], d['check'] = 0.65, 0.35
    else:
        d['check'] = 1.0                       # sem bloqueador/equity -> não blefa
    return _normalize(d)


def three_barrel_vs_raise(hero_hand_class, spr):
    """§6 ramo: ele AUMENTA qualquer rua. Valor decide pelo SPR/preço (strong continua; TP
    pelo papel do SPR); BLEFE (air) folda. Devolve dist {call, fold, all_in}.
    source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class == 'strong':
        d['call'], d['all_in'] = 0.55, 0.45
    elif hero_hand_class == 'value':
        role = tp_barrel_role(spr)
        if role in ('value_jam', 'value_two_big'):
            d['call'], d['fold'] = 0.55, 0.45
        else:                                   # catcher/marginal vs raise -> pende a foldar
            d['call'], d['fold'] = 0.25, 0.75
    elif hero_hand_class == 'draw':
        d['call'], d['fold'] = 0.35, 0.65       # combo draw pelo preço
    else:
        d['fold'] = 1.0                         # blefe folda
    return _normalize(d)


# ====================================================================================
# §7 RIVER / WWSF (cap.13) — valor fino ONDE o check dele mostrou teto; blefe com mão SEM
# showdown e bloqueador do draw que falhou. Sizes: valor 66–100% quando mostrou força média;
# blefe no size que a história pede = MESMA escada do valor (blefe em size que o valor não usa
# é legível).
# ====================================================================================
def river_value(hero_hand_class, *, villain_showed_cap=False):
    """§7: valor no river. value/strong apostam grande (66–100% = bet_big). thin_value = valor
    FINO: aposta mais quando o check dele mostrou TETO (`villain_showed_cap`), senão check.
    Devolve dist. source='guia' (os sizes 66–100% são da spec)."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if hero_hand_class in ('value', 'strong'):
        d['bet_big'], d['check'] = 0.80, 0.20
    elif hero_hand_class == 'thin_value':
        if villain_showed_cap:
            d['bet_small'], d['check'] = 0.60, 0.40
        else:
            d['check'], d['bet_small'] = 0.70, 0.30
    else:
        d['check'] = 1.0
    return _normalize(d)


def river_bluff(*, no_showdown=False, has_failed_draw_blocker=False):
    """§7: blefe de river. SÓ com mão SEM showdown E bloqueador do draw que falhou. Size =
    MESMA escada do valor (bet_big 66–100%; blefe em size que o valor não usa é legível).
    Devolve dist. source='construcao'."""
    d = {k: 0.0 for k in LINE_ACTIONS}
    if no_showdown and has_failed_draw_blocker:
        d['bet_big'], d['check'] = 0.65, 0.35      # escada do valor
    else:
        d['check'] = 1.0
    return _normalize(d)


# ====================================================================================
# §8 BLUFF CATCHER (cap.14 — 5 regras).
#  1) deixe mãos fortes nas linhas PASSIVAS (protege o range de catch);
#  2) ORDENE os catchers (pague os melhores primeiro: TP antes de 2º par; kicker que bloqueia
#     valor paga antes);
#  3) BLOQUEADORES mandam;
#  4) MDF é TETO, não meta — vs field que blefa pouco (size grande/raise) folde MAIS;
#  5) bluff catcher NÃO aumenta.
# Ramo do RAISE de river dele = linha MENOS blefada do field -> catcher encolhe pro TOPO da
# ordenação (regra 2) + bloqueadores perfeitos (regra 3); o resto folda.
# ====================================================================================
# Prioridade-base do catcher (regra 2): maior = paga primeiro. source='construcao'.
_CATCHER_BASE = {'strong': 5, 'value': 4, 'thin_value': 3, 'marginal': 2, 'draw': 1, 'air': 0}
# Frequência de call por prioridade (field NORMAL). source='construcao' (PENDENTE calibrar S0).
_CATCH_CALL = {5: 1.00, 4: 0.90, 3: 0.70, 2: 0.45, 1: 0.15, 0: 0.0}


def catcher_priority(hand_class, *, blocks_value=False):
    """Prioridade de bluff-catch do combo (regra 2 + regra 3): base pela classe + bônus se o
    combo BLOQUEIA o valor do vilão. Maior = pago primeiro. source='construcao'."""
    base = _CATCHER_BASE.get(hand_class, 0)
    if blocks_value:
        base += 1                               # regra 3: bloqueadores mandam
    return base


def strong_hand_goes_passive(hand_class):
    """Regra 1: mãos FORTES (strong/value de topo) moram nas linhas PASSIVAS (trap), não no
    range de raise — protege o range que paga. Devolve True p/ mãos que não devem liderar
    agressão de catch. source='construcao'."""
    return hand_class in ('strong',)


def bluff_catch(bet_pct, *, hand_class, blocks_value=False, is_river_raise=False):
    """§8: decisão de bluff-catch POR TIER (ordenação ratificada, regras 2/3). Devolve dist
    {call, fold, raise} com RAISE SEMPRE 0 (regra 5). O call por tier é CONSTRUÇÃO; a governança
    de SIZE/MDF (regra 4) NÃO é por combo aqui — é o TETO sobre a defesa SOMADA do range
    (`clamp_defense_to_mdf`, decisão 3). `bet_pct` fica no contrato só p/ log/clamp a jusante.
    `is_river_raise`=True (ramo DETERMINÍSTICO, lei do field): a linha é a MENOS blefada -> só o
    TOPO da ordenação (prioridade>=4, já inclui o bônus de bloqueador perfeito da regra 3)
    defende; o resto FOLDA. Sem magnitude contínua inventada (homolog. Camille / transversal i)."""
    pr = catcher_priority(hand_class, blocks_value=blocks_value)
    call = _CATCH_CALL.get(min(pr, 5), 0.0)
    if is_river_raise and pr < 4:
        call = 0.0                              # topo + bloqueador perfeito só; resto folda
    call = max(0.0, min(1.0, call))
    return _normalize({'call': call, 'fold': 1.0 - call, 'raise': 0.0})


# ------------------------------------------------------------------------------------
# TETO MDF SOBRE A DEFESA SOMADA (homolog. Camille, decisão 3). A ordenação de tiers (regra 2)
# está RATIFICADA; os cortes por tier ficam CONSTRUÇÃO, mas GOVERNADOS PELO TETO: a defesa
# SOMADA do range contra uma aposta de `bet_pct` NÃO pode exceder o MDF daquele size (MDF é
# teto, regra 4) — e fica ABAIXO dele onde o field sub-blefa. Clamp VERIFICÁVEL: se a defesa
# somada passa do teto, escala TODOS os call por mdf/defesa (a ordenação relativa se mantém).
# `catchers` = lista de dicts {weight, call} (weight = peso/combos do tier; call = freq do tier).
# ------------------------------------------------------------------------------------
def summed_defense(catchers):
    """Defesa SOMADA (frequência) do range de catchers: média dos `call` ponderada por `weight`.
    0 se não há peso. source='construcao' (os call por tier) governado pelo teto MDF (guia)."""
    tot_w = sum(float(c.get('weight', 0.0)) for c in catchers)
    if tot_w <= 0:
        return 0.0
    return sum(float(c.get('weight', 0.0)) * float(c.get('call', 0.0)) for c in catchers) / tot_w


def clamp_defense_to_mdf(catchers, bet_pct):
    """Aplica o TETO MDF (decisão 3) à defesa SOMADA. Devolve (catchers_escalados, info) onde
    info = {defense_before, mdf_cap, scale, defense_after, clamped}. Se a defesa somada <= teto,
    no-op (fica abaixo do teto onde o field sub-blefa). Se passa, escala todos os call por
    mdf/defesa -> defesa somada == teto (VERIFICÁVEL: defense_after <= mdf_cap + eps). RAISE
    nunca entra na defesa (regra 5)."""
    cap = mdf(bet_pct)
    before = summed_defense(catchers)
    if before <= cap + 1e-12:
        out = [dict(c) for c in catchers]
        return out, dict(defense_before=before, mdf_cap=cap, scale=1.0,
                         defense_after=before, clamped=False)
    scale = cap / before if before > 0 else 0.0
    out = [dict(c, call=max(0.0, min(1.0, float(c.get('call', 0.0)) * scale))) for c in catchers]
    after = summed_defense(out)
    return out, dict(defense_before=before, mdf_cap=cap, scale=scale,
                     defense_after=after, clamped=True)


# ====================================================================================
# §9 OVERLAY HUD/TAGS — muda a DISTRIBUIÇÃO por perfil (não vira veredito). Perfis alinhados às
# tags do projeto. DOUTRINA das tags (autoridade, aplica já):
#   Station  -> §6 manda: sem blefe de barril/river; valor fino em TODAS as ruas; catcher LARGO.
#   ⬜ Nit    -> barrelha pouco e de valor -> catcher ENCOLHE; folda pras nossas linhas -> §§1–3
#               EXPANDEM.
#   🟠 Maníaco-> catcher LARGO e por ruas; nossas linhas de valor ACELERAM.
#   🔴 Amigo/NVT (friend) -> SEM linha de exploit (Suprema = anticolisão). Sobrepõe tudo.
# HIPÓTESES [S0] (NÃO são fato — só armam com a POPULAÇÃO do Eduardo confirmando):
#   🟡 Bot    -> linhas MEDIDAS pelo banco; "nada por palpite" -> SEM flag = NO-OP. Bot que
#               aposta river grande só de valor -> catcher encolhe ao extremo (regra 4), só com
#               population_confirmed. Bot que desiste no turn -> float/probe expandem (idem).
# Stats por linha (≥100 mãos): fold to float/probe, barrel%, river bet%, W$SD.
# ====================================================================================
FIELD_REG = 'reg'
FIELD_STATION = 'station'
FIELD_NIT = 'nit'
FIELD_MANIAC = 'maniac'
FIELD_BOT = 'bot'            # 🟡 MEDIDO — no-op até population_confirmed (nada por palpite)
FIELD_FRIEND = 'friend'      # 🔴 amigo/NVT — sem exploit
FIELD_UNKNOWN = 'unknown'    # Lei do Field (Cash portada): eixo BLEFE=station; eixo VALOR=base

# line_kind: 'value' (nossa linha de valor), 'bluff' (nossa linha de blefe), 'catch' (defesa).
_BET_CALLERS = (FIELD_STATION, FIELD_MANIAC)   # pagam -> nosso blefe não passa
# Perfis contra os quais o nosso BLEFE grande não passa (DETERMINÍSTICO). FIELD_UNKNOWN entra
# pela Lei do Field (transversal iii — eixo do BLEFE = station vs desconhecido: blefe de
# barril/river OFF; mas o eixo do VALOR fica BASE, logo unknown NÃO entra em _BET_CALLERS).
_BLUFF_OFF_PROFILES = (FIELD_STATION, FIELD_MANIAC, FIELD_UNKNOWN)


def profile_is_caller(profile, *, population_confirmed=False):
    """True se o perfil é PAGADOR (nosso blefe grande não passa; §6/§9). station/maniac pela
    tag; bot só com população confirmada E medição (PENDENTE a medição -> conservador False)."""
    if profile in _BET_CALLERS:
        return True
    return False


# ------------------------------------------------------------------------------------
# HOMOLOGAÇÃO Camille / TRANSVERSAL (i): as magnitudes CONTÍNUAS de overlay/ICM NÃO ganham
# número. Viram placeholder NEUTRO (efeito ZERO), PENDENTE-S0, e o efeito INTENCIONAL é só
# LOGADO (p/ a S0/lab calibrar). As REGRAS DETERMINÍSTICAS seguem valendo (blefe=0 vs pagador;
# friend sem exploit; bot no-op até confirmar; regra 5 catcher não aumenta). `_log_effect`
# empilha o descritor do efeito pretendido num `effect_log` (lista) quando fornecido.
# ------------------------------------------------------------------------------------
CONTINUOUS_MAGNITUDE = 0.0      # PENDENTE-S0: efeito contínuo = ZERO até calibração de população


def _log_effect(effect_log, *, kind, direction, deterministic, magnitude, pending=None, note=''):
    if effect_log is not None:
        effect_log.append(dict(kind=kind, direction=direction, deterministic=bool(deterministic),
                               magnitude=magnitude, pending=pending, note=note))


def apply_line_overlay(dist, *, profile, line_kind, population_confirmed=False, effect_log=None):
    """Overlay de perfil (§9) numa linha de APOSTA ('value'/'bluff'). REGRAS DETERMINÍSTICAS
    aplicam (blefe=0 vs pagador — station/maniac/unknown; friend/bot = no-op). As magnitudes
    CONTÍNUAS (nit expande §§1–3; valor acelera vs pagador) viram NEUTRO (efeito zero) + LOG
    (transversal i). Devolve a dist normalizada. source='construcao'."""
    d = {k: float(dist.get(k, 0.0)) for k in LINE_ACTIONS}
    if profile == FIELD_FRIEND:
        _log_effect(effect_log, kind='line', direction='no_exploit', deterministic=True,
                    magnitude=1.0, note='🔴 friend: sem linha de exploit')
        return _normalize(d)
    if profile == FIELD_BOT and not population_confirmed:
        _log_effect(effect_log, kind='line', direction='measured_pending', deterministic=True,
                    magnitude=0.0, pending='bot_population', note='🟡 nada por palpite -> no-op')
        return _normalize(d)
    bet_mass = d['bet_small'] + d['bet_big']
    if line_kind == 'bluff':
        if profile in _BLUFF_OFF_PROFILES:
            # DETERMINÍSTICO: pagam/sem leitura -> blefe NÃO passa (mata barril/river bluff).
            d['bet_small'] = 0.0
            d['bet_big'] = 0.0
            d['check'] += bet_mass
            _log_effect(effect_log, kind='line', direction='bluff_kill', deterministic=True,
                        magnitude=1.0, note='blefe=0 vs pagador/unknown (§6/§9/Lei do Field)')
        elif profile == FIELD_NIT:
            # CONTÍNUO -> NEUTRO + log: nit folda pras nossas linhas -> §§1–3 EXPANDEM.
            _log_effect(effect_log, kind='line', direction='expand', deterministic=False,
                        magnitude=CONTINUOUS_MAGNITUDE, pending='S0',
                        note='nit: float/probe/bet-vs-missed expandem (magnitude S0)')
    elif line_kind == 'value':
        if profile in _BET_CALLERS:
            # CONTÍNUO -> NEUTRO + log: valor fino em TODAS as ruas / valor ACELERA.
            _log_effect(effect_log, kind='line', direction='accelerate', deterministic=False,
                        magnitude=CONTINUOUS_MAGNITUDE, pending='S0',
                        note='station/maniac: valor acelera (magnitude S0)')
        # unknown no valor = base (transversal iii); nit = no-op
    return _normalize(d)


def apply_catch_overlay(dist, *, profile, villain_action='bet', population_confirmed=False,
                        effect_log=None):
    """Overlay de perfil (§9) na defesa (bluff-catch), com o SPLIT bet×raise (decisão 2 Camille).
    ÚNICO efeito DETERMINÍSTICO aqui = RAISE 0 (regra 5). As direções de perfil são CONTÍNUAS ->
    NEUTRO (efeito zero) + LOG (transversal i); a magnitude virá da S0. `villain_action`:
      - 'bet'   -> contra a APOSTA do station/maniac: catcher LARGO (range de aposta largo/fraco:
                   valor fino e draws) -> direção 'widen'.
      - 'raise' -> contra o RAISE do passivo (station/nit): raise de passivo = VALOR (lei do
                   field) -> catcher ENCOLHE pro TOPO -> direção 'shrink_to_top'. O ENCOLHIMENTO
                   real pro topo é DETERMINÍSTICO e vive em `bluff_catch(is_river_raise=True)`;
                   aqui só se LOGA a direção (magnitude extra = S0).
    friend e bot = no-op (bot: no-op até medir; magnitude extremo só logada). A defesa real vem
    da ordenação (`bluff_catch`) + teto MDF (`clamp_defense_to_mdf`). Devolve dist."""
    d = {k: float(dist.get(k, 0.0)) for k in LINE_ACTIONS}
    d['raise'] = 0.0                                    # regra 5 (determinístico)
    is_raise = (villain_action == 'raise')
    if profile == FIELD_FRIEND:
        _log_effect(effect_log, kind='catch', direction='no_exploit', deterministic=True,
                    magnitude=1.0, note='🔴 friend: sem exploit')
        return _normalize(d)
    if profile == FIELD_BOT:
        _log_effect(effect_log, kind='catch', direction='shrink_extreme', deterministic=False,
                    magnitude=CONTINUOUS_MAGNITUDE,
                    pending='bot_population' if not population_confirmed else 'S0',
                    note='🟡 bot: catcher encolhe extremo SE river grande só valor (no-op até medir)')
        return _normalize(d)
    if profile in _BET_CALLERS:
        if is_raise:
            # vs RAISE do passivo = valor -> encolhe pro topo (o shrink real = bluff_catch)
            _log_effect(effect_log, kind='catch', direction='shrink_to_top', deterministic=False,
                        magnitude=CONTINUOUS_MAGNITUDE, pending='S0',
                        note='raise de passivo = valor (lei do field) -> topo da ordenação')
        else:
            # vs APOSTA do station/maniac = range largo/fraco -> catcher LARGO
            _log_effect(effect_log, kind='catch', direction='widen', deterministic=False,
                        magnitude=CONTINUOUS_MAGNITUDE, pending='S0',
                        note='station/maniac aposta: catcher LARGO (magnitude S0)')
    elif profile == FIELD_NIT:
        direction = 'shrink_to_top' if is_raise else 'shrink'
        _log_effect(effect_log, kind='catch', direction=direction, deterministic=False,
                    magnitude=CONTINUOUS_MAGNITUDE, pending='S0',
                    note='nit: catcher ENCOLHE (raise de passivo = valor)' if is_raise
                    else 'nit: catcher ENCOLHE (magnitude S0)')
    elif profile == FIELD_UNKNOWN:
        # Transversal (iii): vs DESCONHECIDO o catcher NÃO encolhe por raise sem leitura ->
        # segue a regra GERAL (base). Só o eixo do BLEFE é station (tratado em apply_line_overlay).
        _log_effect(effect_log, kind='catch', direction='no_read', deterministic=True,
                    magnitude=1.0, note='unknown: sem leitura -> defesa segue a regra geral (base)')
    return _normalize(d)


# ====================================================================================
# §10 ICM: as linhas são chipEV. Perto da bolha/FT o CATCHER encolhe (call -> fold) e o BLEFE
# de river SAI (bet -> check); o VALOR se mantém. `discount` em [0,1]. O blefe sai PRIMEIRO
# (rampa 2*discount), espelhando a 3bet. source='construcao' (a rampa é modelo).
# ====================================================================================
def apply_icm_turn_river(dist, discount, *, line_kind, effect_log=None):
    """ICM (§10). HOMOLOGAÇÃO Camille / transversal (i): a magnitude do ICM é CONTÍNUA -> NÃO
    ganha número. Placeholder NEUTRO (efeito ZERO) + LOG da DIREÇÃO pretendida (blefe de river
    SAI; catcher ENCOLHE; valor se mantém), PENDENTE-S0. NÃO altera a distribuição; a rampa
    (quanto) virá da S0/lab. Devolve a dist normalizada inalterada."""
    d = {k: float(dist.get(k, 0.0)) for k in LINE_ACTIONS}
    f = min(1.0, max(0.0, float(discount)))
    if f <= 0:
        return _normalize(d)
    direction = {'bluff': 'bluff_exits', 'catch': 'catch_shrinks',
                 'value': 'value_holds'}.get(line_kind, 'none')
    _log_effect(effect_log, kind='icm', direction=direction, deterministic=False,
                magnitude=CONTINUOUS_MAGNITUDE, pending='S0',
                note='ICM %s: direção logada, magnitude neutra (discount=%.3f)' % (direction, f))
    return _normalize(d)                                # NEUTRO: efeito zero até S0


# ====================================================================================
# HIPÓTESES [S0] — leaks GENÉRICOS do field (não-fato). Cada uma só ARMA com a população do
# Eduardo confirmando (flag). Default OFF/sombra: enquanto não confirmada, a adaptação que
# depende dela é NO-OP. Nunca modelar como fato (doutrina §9).
# ====================================================================================
S0_HYPOTHESES = {
    'float_imprime_cbet_alto_turn_baixo': False,   # §1
    'fold_to_bet_apos_missed_cbet': False,         # §2
    'checkraise_agressor_raro': False,             # §2
    'fold_to_turn_probe': False,                   # §3
    'wtsd_gt35_zero_blefe_grande': False,          # §6
    'river_bet_apos_bet_bet_valor': False,         # §8 regra 4
    'wsd_de_quem_aposta_river': False,             # §8 regra 4
    'bot_river_grande_so_valor': False,            # §9 (catcher encolhe extremo)
    'bot_desiste_turn_float_probe_expande': False, # §9 (float/probe expandem)
}


def s0_armed(flag, confirmed=None):
    """True se a hipótese [S0] `flag` foi CONFIRMADA pela população (está em `confirmed`).
    `confirmed` = iterável de flags confirmadas (default None/vazio -> tudo OFF). Doutrina:
    enquanto não confirmada, a adaptação que depende dela NÃO arma (no-op)."""
    if flag not in S0_HYPOTHESES:
        raise KeyError('hipótese [S0] desconhecida: %r' % (flag,))
    return bool(confirmed) and flag in set(confirmed)


# ====================================================================================
# CONTRATO: distribuição da linha -> overlay(§9) -> ICM(§10) -> sorteio -> log de auditoria.
# ====================================================================================
def decide_line(line, dist, *, line_kind, profile=FIELD_REG, population_confirmed=False,
                icm_discount=0.0, seed=0, villain_action='bet'):
    """Fecha uma decisão de linha (SOMBRA). `dist` = distribuição-base da linha (§§1–8);
    `line_kind` in {'value','bluff','catch'}. Fluxo: overlay de perfil -> ICM -> sorteio.
    Devolve rec {distribution, action, seed, source, line, line_kind, profile,
    population_confirmed, icm_discount, effect_log}. `effect_log` = efeitos de perfil/ICM
    pretendidos (direção + magnitude; contínuos = NEUTROS/PENDENTE-S0). source vem de
    LINE_SOURCE (fallback 'construcao')."""
    effect_log = []
    if line_kind == 'catch':
        d = apply_catch_overlay(dist, profile=profile, villain_action=villain_action,
                                population_confirmed=population_confirmed, effect_log=effect_log)
    else:
        d = apply_line_overlay(dist, profile=profile, line_kind=line_kind,
                               population_confirmed=population_confirmed, effect_log=effect_log)
    d = apply_icm_turn_river(d, icm_discount, line_kind=line_kind, effect_log=effect_log)
    action, rec = sample_action(d, seed=seed)
    rec.update(source=LINE_SOURCE.get(line, 'construcao'), line=line, line_kind=line_kind,
               profile=profile, population_confirmed=population_confirmed,
               icm_discount=icm_discount, effect_log=effect_log)
    return rec
