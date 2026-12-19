"""Exploratory live preflop advisor over the NVT range reference.

Separate from preflop_study.py: that module is a strict, exact-match SIMULATION
validator; this one turns the live table reading into a usable recommendation by
consulting the validated range pack at the nearest stack bucket. It is labelled
EXPLORATORY and never authorises execution.

The NVT pack is a reference, optimised for short stacks. VALIDATED buckets are
5-25bb (9-max, chip EV + ICM + PKO). Buckets 30/40bb exist as UNVALIDATED REFERENCE
(advise, never auto-execute; flagged UNVALIDATED_REFERENCE_RANGE). Deep buckets
50/60/80/100bb are the DEEP ladder: 100bb is HRC-solved (chip EV + PKO early/mid,
9-max, bounty 0.53/0.71), the intermediate rungs 50/60/80 have no solve yet and
BORROW the nearest populated bucket (flagged), so a deep table advises instead of
abstaining. Stacks above the top bucket (100bb) reuse the 100bb range as a flagged
reference (STACK_ABOVE_SOLVED_DEPTH). Post-flop is out of coverage here.

No capture, no clicks. Stack bucketing and the 9-max table are explicit
approximations, reported in every answer.
"""
import hashlib
import json
from pathlib import Path

from preflop_study import hand_key, Blocked
from preflop_equity import range_from_node, equity_vs_range, required_equity, hand_to_combos
from hud_exploit import classify_villain, shove_calloff_delta, exploit_caveats
import preflop_exploit
import icm_rp
from strategy.scenarios import classify as classify_scenario, from_table_state
from preflop_tree_book import TreeBook

RAISE_FLOOR_BB = 1.5  # a bet above the BB (1.0) is a raise, not a blind post
# Detecção de open-shove (all-in de primeira aposta): separa o open/iso normal
# (2-3bb) de um jam. Prefere o stack atrás do abridor (~0 = all-in); sem leitura
# de stack, usa o tamanho da aposta como proxy.
SHOVE_MIN_BET_BB = 3.5        # abaixo disso é open/iso normal, nunca shove
SHOVE_REMAINING_BB = 0.75     # stack atrás <= isso => efetivamente all-in
SHOVE_SIZE_FALLBACK_BB = 5.0  # sem stack lido, 1ª aposta >= isso é tratada como shove
# COMMIT: uma aposta que exige PAGAR >= esta fração do stack do hero NÃO é um open normal p/
# FLATAR — comprometer metade+ do stack é call-off/fold, não cold-call de range de open. Mata o
# DONKEY de SIZE (bug 24/11: JTo no SB cold-callou 30.71bb de 40 = 77% do stack como se fosse open
# de 2bb). A range de vs_open assume open de ~2-2.5bb; aposta gigante vira facing-shove (call-off).
SHOVE_COMMIT_FRACTION = 0.5
SHOVE_COMMIT_MIN_BB = 15.0    # piso absoluto: só é "commit" uma aposta ACIMA de um 4bet normal
# GUARDA DE PREÇO HERO-SIDE (Eduardo 30/11): pagar uma FRAÇÃO ALTA do próprio stack NÃO é flat de
# open — é call-off/fold por equity. Independe de ler o stack do vilão (que falha ao vivo e fazia a
# range de DEFESA de blind disparar `call` contra all-in: Q4o/Q6o pagando shove de 16-28bb). Usa o
# to_call e o stack do HERO (lidos confiáveis). TUNÁVEL.
SHOVE_CALLOFF_TOCALL_FRACTION = 0.6
# Preflop action order (earliest to latest); the opener is the earliest-position
# player among those at the top bet level, callers having matched that bet later.
_PREFLOP_ORDER = ('UTG', 'UTG+1', 'UTG+2', 'LJ', 'HJ', 'CO', 'BTN', 'SB', 'BB')

# Camada heurística: spots cuja range muda devagar com o stack e SEM troca de regime
# (min-raise x shove) podem pegar emprestada a range validada do stack mais próximo.
# vs_3bet / vs_open_shove ficam de FORA (território de call-off por equity, que é mais
# preciso que emprestar). open_shove entra para o push/fold curto.
BORROWABLE_SPOTS = frozenset({'open_raise', 'open_shove', 'vs_open', 'vs_limp'})
SHOVE_SPOTS = frozenset({'open_shove', 'vs_open_shove'})   # tabelas puras de push/fold
# F57 (adjudicado por Eduardo, pós-F55): o desempate 0,5 raise×fold -> FOLD no open_raise
# first-in vale SÓ em EP/MP-ESTRITO = {UTG, UTG+1, UTG+2, LJ}. HJ, CO, BTN, SB ficam FORA
# (mantêm o max(mix) original — F55 manda os broadways seguirem abrindo do HJ).
F57_TIE_FOLD_POSITIONS = frozenset({'UTG', 'UTG+1', 'UTG+2', 'LJ'})
# Spots de PUSH/FOLD onde, faltando o nó exato do contexto (tipicamente spreads
# enviesados curtos_ini/curtos_fim ou PKO), cabe uma REFERÊNCIA Nash SOMBRA: reusa a
# MESMA tabela Nash de um contexto vizinho (spread 'iguais' do mesmo modo/stage, ou
# Nash chip-EV), marcada validated=False. Não inventa range; só sinaliza a aproximação.
NASH_SHADOW_SPOTS = frozenset({'open_shove', 'vs_open_shove', '3bet_shove'})
# ICM-TIGHTENING do jam Nash (Eduardo 20/11, opção A): a sombra Nash é chip-EV; sob ICM
# o jam é LARGO demais (bustar na bolha custa caro). Eleva o piso de chip-EV exigido p/
# jamar pelo risk premium da fase, dropando os jams marginais (EV perto de 0) e mantendo
# os sólidos. Piso_bb = stage_rp * stack_bb * PROXY (fração de fichas em risco ao ser
# pago). Só modos com ICM; nunca toca chip_ev/pko-puro nem nó validado.
ICM_JAM_MODES = frozenset({'icm', 'pko_icm'})
ICM_JAM_CALLED_PROXY = 0.30
PUSHFOLD_MAX_BB = 12   # <= isso, first-in tenta SHOVE antes de open-raise
# ZONA DE SHOVE: abaixo disso o hero está em regime de push/fold. NÃO se pega range
# emprestada por proximidade de stack para spots de RAISE (open_raise/vs_open/
# vs_limp) — emprestar uma range de open aqui produz MINI-RAISES SUICIDAS. Só
# tabelas puras de push/fold (open_shove/vs_open_shove) valem. Além disso, o
# first-in tenta o SHOVE antes do open-raise nessa zona.
SHOVE_ZONE_MAX_BB = 20
# FAIXA MISTA raise+shove (Eduardo 17/12, F33 decisão 3): de MIXED_RAISE_MIN_BB a
# SHOVE_ZONE_MAX_BB (15-20bb) o 15bb é estratégia MISTA — o PREMIUM (TT+/AK) PREFERE
# RAISE (mantém a linha de raise/realização e paga resteal), a marginal segue shove.
# Abaixo de 15bb é push/fold PURO (shove/fold; nenhum raise). Nessa faixa o open_raise
# PODE emprestar o nó de 25bb (o open de 25bb a 15bb = ~2.2bb, size SÃO — não é
# mini-raise). A guarda anti mini-raise segue firme ABAIXO de 15bb.
MIXED_RAISE_MIN_BB = 15
# F58 (Eduardo 18/12, bucket 17-18): no TOPO da faixa mista o open_raise first-in não pode mais
# ser precificado na LARGURA DO NÓ DE 15bb (jam-mix, legalActions inclui all_in). A partir deste
# stack o hero está mais perto do regime de RAISE PURO (nó de 20bb: só raise/fold, sem all_in) que
# do push/fold de 15bb -> o open_raise é consultado contra o bucket de 20bb. 15-16bb seguem no nó
# de 15bb (jam-mix ~HRC: A7o 15bb jama, DECLARADO). O jam (open_shove) só sobra como fallback quando
# o open_raise não cobre a mão. bucket_stack já manda 18-19bb p/ 20; isto fecha o vão de 17-17.5bb.
RAISE_NODE_MIN_BB = 17
# JAM OVER LIMP curto (F54, Eduardo lote de correções pré-flop): na Rota B (iso vs limp de
# posição != BB), ABAIXO deste stack a especulativa-JOGÁVEL (par pequeno / suited conn /
# suited ace / suited king) NÃO completa (limp-behind curto realiza mal e sem fold-equity):
# vira JAM OVER LIMP (all_in). O LIXO PURO segue FOLD. Em >= JAM_OVER_LIMP_MAX o ramo complete
# fica BYTE-IDÊNTICO (limp-behind deep intacto). TUNÁVEL (independente de SHOVE_ZONE_MAX_BB).
# Régua: 33 a 14bb atrás de limp -> JAM em SB/BTN/CO/HJ (hoje é call).
JAM_OVER_LIMP_MAX = 20
# Até este stack um 3bet enfrentado é efetivamente COMMIT (4bet-jam/call-off), mesmo sem
# nó validado (o pack só tem vs_3bet a 25bb). Cobre a fresta 20-25bb em pko/icm.
VS3BET_JAM_MAX_BB = 25
# GUARDA INTERINA F60 / H01 (defeito da F52, 2026-12-18 — mitigação, aguardando o
# 4bet-valor na ingestão do pack, Fase 5/export opv3). O pack vivo só tem o nó
# `vs_3bet|100bb` cuja árvore é ['call','all_in','fold'] SEM 4bet-por-valor. A 100bb+
# enfrentando um 3bet NORMAL (não all-in) os premiums {AA,KK,QQ,AKs,AKo} são empurrados
# a FOLD com validated=True, e esse fold é CLICADO (suprema_act:138-142 não checa
# execution_allowed no ramo FOLD). Enquanto o defeito não é consertado na raiz, premium
# NÃO larga deep de graça vs 3bet: ABSTÉM (não clica fold) para o Eduardo adjudicar à
# mão. Piso de profundidade: só deep (>= este stack); abaixo o commit-band / jam-fold
# já governam. Alcance cirúrgico (abaixo); fora dele o fluxo é byte-idêntico.
VS3BET_PREMIUM_FOLD_GUARD_MIN_BB = 50
VS3BET_PREMIUM_FOLD_GUARD = frozenset({'AA', 'KK', 'QQ', 'AKs', 'AKo'})
# Reason/caveat ÚNICO da guarda H01: usado tanto na abstenção quanto para a wrapper
# `advise_from_reading` NÃO re-preencher essa abstenção de POLÍTICA com a teoria mais
# próxima (senão o premium-protect do fallback a viraria `call` auto-executável — o que
# a guarda existe JUSTAMENTE para evitar: o Eduardo adjudica à mão, nada é clicado).
VS3BET_PREMIUM_FOLD_GUARD_H01 = 'VS3BET_PREMIUM_FOLD_GUARD_H01'
# F71 — GENERALIZAÇÃO da guarda H01 para TODA a faixa de continuação (não só os 5 premiums).
# O mesmo defeito F52 (nó `vs_3bet` servido ao vivo tem árvore ['call','all_in','fold'] SEM
# 4bet-por-valor) empurra a FOLD não só AA/KK/QQ/AK mas qualquer mão que uma árvore CORRETA
# CONTINUARIA (AJo/KQo/pares etc.). A F71 usa a árvore de REFERÊNCIA (nó val=False com ação
# `four_bet`, já presente no pack a 100bb — BORROW) como ORÁCULO: se a referência CONTINUA a
# mão e o route clicaria FOLD, o fold é ARTEFATO -> ABSTÉM (reason=H01 p/ compat; caveat F71
# distingue continuação). NÃO executa a ação da referência (seria commit não-validado).
VS3BET_F52_CONTINUATION_GUARD = 'VS3BET_F52_CONTINUATION_GUARD_F71'
# GUARDA ANTI-DEGENERADO (F46 + F46.1, 2026-12-18 — ATIVA na linha viva, adjudicada pelo Eduardo).
# Prova (F44): 49 nós `3bet_shove`/`open_shove` do pack vivo têm `all_in=1.0` em TODAS as 169
# classes (fold=0 em tudo) = jam ANY-TWO, incl. lixo absoluto (72o/32o). Um deles foi SELECIONADO
# ao vivo e um 3bet-jam de 74o CLICOU (PKO, 15bb BB vs SB). Nenhum gate barra a mix crua.
# F46.1: a guarda vale em QUALQUER caminho de serviço do nó (direto validado, sombra Nash
# validated=False, borrow de stack, cru não-validado) — ver a condição no corpo de `advise`
# (removida a exigência `validated`): o jam-ATC é spew independente de quem serviu o nó.
# CRITÉRIO: nó degenerado = ação `all_in` com freq >= DEGENERATE_JAM_FREQ em TODAS as 169 classes.
#   Separação limpa e empírica (scan do pack vivo): EXATAMENTE 49 nós batem `all_in>=0.99 em 169/169`;
#   o nó não-degenerado mais largo fica em 168/169 (um nó de 12bb) -> `== 169 classes` isola os 49
#   sem margem para falso-positivo.
DEGENERATE_JAM_FREQ = 0.99
# GATE DE STACK (armadilha a evitar): um push/fold curto LEGÍTIMO do Nash também jama quase any-two
# em stacks baixos (ex.: SB open-jam 8-12bb ≈ Nash, F44 §4). Por isso o critério de freq NÃO basta:
# a guarda só dispara ACIMA da zona de push/fold puro (bucket > PUSHFOLD_MAX_BB = 12bb). Dos 49: pega
# os 46 a 15/20/25bb (blind-war + os largos, onde jam-ATC é PROVADAMENTE spew) e PRESERVA os 3 a
# 8/10/12bb (SB open_shove ≈ Nash). Reusa o PUSHFOLD_MAX_BB já existente como fronteira canônica.
DEGENERATE_JAM_MIN_BB = PUSHFOLD_MAX_BB

# ISO vs LIMPERS (Eduardo 26/11): o field limpa MUITO valor (callstations/bots) -> NÃO punir com a range
# LARGA de open. ISO-RAISE só mãos com BLOCKER + jogabilidade multiway; o resto que a range abriria vira
# LIMP-BEHIND (flat). _is_iso_hand define a régua TIGHT (escolha do Eduardo). TUNÁVEL.
_PF_RANKS = '23456789TJQKA'
# LIMP-BEHIND só em POSIÇÃO TARDIA (fecha/quase-fecha a ação barato, multiway). De early/middle não se
# limpa behind (gente demais pra agir atrás) -> iso ou fold (lógica existente). SB completa = limp-behind.
_LIMP_BEHIND_POS = frozenset({'BTN', 'CO', 'SB'})


def _is_iso_hand(hero_cards):
    """Mão vale um ISO-RAISE sobre limper (régua TIGHT do Eduardo)? ISO = pares 66+; ases suited
    A2s-A5s (wheel) + A9s+; suited broadways KQs/KJs/QJs/JTs; broadways offsuit AKo/AQo/AJo/ATo/KQo
    (blind-war iso 30bb, Eduardo 27/11). O resto que a range abriria vira
    LIMP-BEHIND (22-55, suited connectors, bordas offsuit). PURO; False em entrada ilegível."""
    try:
        r1, s1 = hero_cards[0][0], hero_cards[0][1]
        r2, s2 = hero_cards[1][0], hero_cards[1][1]
    except Exception:
        return False
    if r1 not in _PF_RANKS or r2 not in _PF_RANKS:
        return False
    suited = (s1 == s2)
    v1, v2 = _PF_RANKS.index(r1), _PF_RANKS.index(r2)
    hi, lo = max(v1, v2), min(v1, v2)
    hr, lr = _PF_RANKS[hi], _PF_RANKS[lo]
    if r1 == r2:                                       # par
        return hi >= _PF_RANKS.index('6')              # 66+
    if suited and hr == 'A':                           # ases suited: wheel (A2-A5s) + A9s+
        return lr in ('2', '3', '4', '5') or lo >= _PF_RANKS.index('9')
    if suited and ((hr == 'K' and lr in ('Q', 'J')) or (hr == 'Q' and lr == 'J')
                   or (hr == 'J' and lr == 'T')):      # suited broadways KQs/KJs/QJs/JTs
        return True
    if not suited and ((hr == 'A' and lr in ('T', 'J', 'Q', 'K'))  # AKo/AQo/AJo/ATo
                       or (hr == 'K' and lr == 'Q')):               # KQo
        return True
    return False


def _is_playable_speculative(hero_cards):
    """ESPECULATIVA COM JOGABILIDADE vs limp (Eduardo 17/12, F33): mão que NÃO é iso-worthy
    (_is_iso_hand = valor) mas tem equity/jogabilidade p/ COMPLETAR/limpar-behind em vez de
    foldar — pares pequenos 22-55, suited connectors / 1-2 gappers (de 54s p/ cima), suited
    aces (nut-flush) e suited kings. O RESTO (offsuit sem par, suited desconexo baixo) é LIXO
    PURO -> FOLD. PURO; False em entrada ilegível. NÃO sobrepõe _is_iso_hand (chame depois dele)."""
    try:
        r1, s1 = hero_cards[0][0], hero_cards[0][1]
        r2, s2 = hero_cards[1][0], hero_cards[1][1]
    except Exception:
        return False
    if r1 not in _PF_RANKS or r2 not in _PF_RANKS:
        return False
    suited = (s1 == s2)
    v1, v2 = _PF_RANKS.index(r1), _PF_RANKS.index(r2)
    hi, lo = max(v1, v2), min(v1, v2)
    if r1 == r2:                                       # par
        return lo < _PF_RANKS.index('6')              # 22-55 (66+ já é iso-worthy)
    if not suited:
        return False                                   # offsuit sem par -> lixo puro (fold)
    hr = _PF_RANKS[hi]
    if hr in ('A', 'K'):                               # suited ace / suited king (jogabilidade)
        return True
    gap = hi - lo - 1                                  # 0=conector, 1/2=gapper
    return gap <= 2 and lo >= _PF_RANKS.index('4')     # suited conn/gapper médio+ (54s+)

_RANKS = '23456789TJQKA'


def _hand_tier(cards):
    """Tier de força pré-flop (teoria mais próxima p/ o fallback "nunca abstém"):
    premium / strong / playable / trash. Grosso mas SEMPRE classifica (nunca None)."""
    try:
        a, b = cards[0], cards[1]
        ra, rb = _RANKS.index(a[0].upper()), _RANKS.index(b[0].upper())
        suited = a[1].lower() == b[1].lower()
    except Exception:                                # noqa: BLE001
        return 'trash'
    hi, lo = max(ra, rb), min(ra, rb)
    pair = ra == rb
    T, N, S, A_ = _RANKS.index('T'), _RANKS.index('9'), _RANKS.index('7'), _RANKS.index('A')
    if pair and hi >= T:
        return 'premium'                             # TT+
    if hi == A_ and lo == _RANKS.index('K'):
        return 'premium'                             # AK
    if pair and hi >= S:
        return 'strong'                              # 77-99
    if hi == A_ and lo >= _RANKS.index('Q'):
        return 'strong'                              # AQ+
    if suited and hi >= _RANKS.index('K') and lo >= _RANKS.index('T'):
        return 'strong'                              # KTs+/KQs/QJs-ish
    if pair:
        return 'playable'                            # 22-66
    if hi == A_:
        return 'playable'                            # qualquer Ax
    if hi >= T and lo >= T:
        return 'playable'                            # broadways offsuit
    if suited and (hi - lo) <= 1 and lo >= _RANKS.index('5'):
        return 'playable'                            # suited connectors médios+
    if suited and hi >= _RANKS.index('K'):
        return 'playable'                            # Kxs
    return 'trash'


_GAP_SEEN = set()


def _log_gap(flag):
    """APONTA o gap de cobertura (p/ cobertura real posterior com solver). Append em
    logs/gaps_cobertura.jsonl, dedup em memória por (reason,spot,heroPos,bucket,tier,facing).
    Passivo; nunca quebra o cérebro."""
    try:
        bucket = None
        stk = flag.get('stack_bb')
        if isinstance(stk, (int, float)):
            bucket = min((5, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100),
                         key=lambda s: abs(s - stk))
        key = (flag.get('reason'), flag.get('spot'), flag.get('hero_pos'), bucket,
               flag.get('tier'), flag.get('facing'))
        if key in _GAP_SEEN:
            return
        _GAP_SEEN.add(key)
        import json as _j
        import os as _os
        d = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), 'logs')
        _os.makedirs(d, exist_ok=True)
        with open(_os.path.join(d, 'gaps_cobertura.jsonl'), 'a', encoding='utf-8') as fh:
            fh.write(_j.dumps(dict(flag, bucket=bucket), ensure_ascii=False) + '\n')
    except Exception:                                # noqa: BLE001
        pass


# Catalog stack-distribution profiles by position (UTG..BB), from the engine's
# nearestSpread. "iguais" = even; "curtos_ini"/"curtos_fim" = the short stacks sit
# in the early / late positions. A real table is classified to the nearest one.
_SPREADS = {
    'iguais':     (25, 25, 25, 25, 25, 25, 25, 25, 25),
    'curtos_fim': (35, 35, 30, 30, 25, 20, 15, 15, 20),
    'curtos_ini': (15, 15, 20, 20, 25, 30, 35, 35, 30),
}


def infer_spread(position_stacks, min_seats=5):
    """Nearest catalog ICM stack spread for the table (iguais/curtos_ini/
    curtos_fim), replicating the engine's nearestSpread: compare each seat's
    stack-to-mean ratio against each profile's, pick the least-squares nearest.
    Returns None when too few stacks are known to classify (keep the default)."""
    seats = [(_PREFLOP_ORDER.index(p), st) for p, st in (position_stacks or {}).items()
             if p in _PREFLOP_ORDER and isinstance(st, (int, float)) and st > 0]
    if len(seats) < min_seats:
        return None
    mean = sum(st for _, st in seats) / len(seats)
    best, best_dist = 'iguais', float('inf')
    for name, prof in _SPREADS.items():
        m = sum(prof[i] for i, _ in seats) / len(seats)
        dist = sum((st / mean - prof[i] / m) ** 2 for i, st in seats)
        if dist < best_dist - 1e-9:
            best_dist, best = dist, name
    return best


def _bet_levels(amounts):
    """Group raise amounts into distinct levels (callers matching a raise sit on
    the same level). Returns the sorted list of level representatives, low->high.
    A single level is a raised pot (with any number of callers); two or more
    levels mean a reraise happened (3bet/4bet)."""
    levels = []
    for a in sorted(amounts):
        if not levels or a > levels[-1] + max(0.5, 0.15 * levels[-1]):
            levels.append(a)
        else:
            levels[-1] = max(levels[-1], a)
    return levels


def _opener_is_shove(table_state, opener_position, opener_bet):
    """O abridor está all-in? Usa o stack atrás dele (seats[...]['stack_bb']) se
    lido (~0 => shove); senão cai no tamanho da aposta. Opens normais (2-3bb) e
    isos (<=~4bb) não disparam."""
    if not isinstance(opener_bet, (int, float)) or opener_bet < SHOVE_MIN_BET_BB:
        return False
    positions = table_state.get('positions') or {}
    seats = table_state.get('seats') or {}
    seat = next((s for s, p in positions.items() if p == opener_position), None)
    remaining = (seats.get(seat) or {}).get('stack_bb') if seat else None
    # 1) stack ATRÁS do abridor ~0 => all-in dele.
    if isinstance(remaining, (int, float)) and remaining <= SHOVE_REMAINING_BB:
        return True
    # 1b) SINAL DO PROMPT — o MAIS robusto (Eduardo 03/12, Q7s flatou 3bet-shove de 15bb c/ hero 35bb):
    #     facing uma aposta (opener_bet>=SHOVE_MIN_BET_BB, já filtrado acima), se o hero SÓ pode CALL/FOLD
    #     (sem 'raise'/'bet' LEGAL), o vilão está ALL-IN -> facing-shove, INDEPENDENTE do stack do hero.
    #     As guardas hero-side (2/2c/2b) usam o stack PROFUNDO do hero (35bb), então um 3bet-shove CURTO
    #     (15bb) escapava por baixo de todas -> flatava o lixo. O prompt não depende de ler o stack do
    #     vilão (que falha ao vivo). NÃO quebra o flat normal: 3bet com fichas atrás SEMPRE oferece 4bet.
    _legal = set(table_state.get('legal_actions') or ())
    if 'call' in _legal and 'raise' not in _legal and 'bet' not in _legal:
        return True
    # 2) ROBUSTO (não depende de ler o stack do ABRIDOR, que falha — causou o KK vs 3bet-shove
    #    virar four_bet): se a aposta do abridor >= o stack do HERO, o hero NÃO consegue raisar
    #    (só call-off all-in ou fold) = facing-all-in. Usa o stack do hero (lido confiável).
    hero_stack = (seats.get('hero') or {}).get('stack_bb')
    if isinstance(hero_stack, (int, float)) and hero_stack > 0 and opener_bet >= hero_stack:
        return True
    # 2c) GUARDA DE PREÇO HERO-SIDE (Eduardo 30/11): se PAGAR custa fração ALTA do stack do hero,
    #     NÃO é open p/ flatar — é facing-shove/commit (call-off por equity, que folda o lixo). NÃO
    #     depende de ler o stack do ABRIDOR (que falha ao vivo -> flatava Q4o/Q6o vs all-in). Usa o
    #     to_call vs o stack do hero (lidos confiáveis). Pega qualquer aposta não-detectada como shove.
    to_call_hero = (table_state.get('to_call') or {}).get('to_call_bb')
    if (isinstance(hero_stack, (int, float)) and hero_stack > 0
            and isinstance(to_call_hero, (int, float))
            and to_call_hero >= SHOVE_CALLOFF_TOCALL_FRACTION * hero_stack):
        return True
    # 2b) COMMIT (bug 24/11, JTo SB cold-callou 30bb de 40 = 77%): aposta que exige pagar uma
    #     FRAÇÃO ALTA do stack NÃO é open normal p/ flatar — é call-off/fold. GATED a DEEP (fora
    #     da zona de jam): no curto um 3bet/open já é fração grande e é tratado pela trilha de jam
    #     -> aqui só vale quando flatar seria a opção normal (stack >= SHOVE_ZONE_MAX_BB) E a aposta
    #     é ABSURDA (>= commit da fração E muito acima de um 3bet/4bet normal em bb absoluto).
    if (isinstance(hero_stack, (int, float)) and hero_stack >= SHOVE_ZONE_MAX_BB
            and opener_bet >= SHOVE_COMMIT_FRACTION * hero_stack
            and opener_bet >= SHOVE_COMMIT_MIN_BB):
        return True
    # 3) sem stack do abridor lido: aposta gigante (>= fallback) é shove.
    if remaining is None:
        return opener_bet >= SHOVE_SIZE_FALLBACK_BB
    return False


def infer_live_spot(table_state):
    """Spot pré-flop para o roteamento ao vivo, DELEGADO ao classificador ÚNICO do
    B08 (`strategy.scenarios.classify`). Esta função é um ADAPTADOR: converte o
    cenário explícito (com limpers/callers) para o shape legado usado por
    `advise_from_reading` ({spot, opener, callers, allin, reason}). Assim há UM só
    caminho de classificação (laboratório e ao vivo) — limps deixam de virar
    first_in e os callers não somem. A detecção de SHOVE (stack atrás ~0) segue
    via `_opener_is_shove`, que o classificador de estrutura não faz."""
    c = classify_scenario(from_table_state(table_state))
    scen = c['scenario']
    opener = c.get('aggressor')
    top = max(c['raise_levels']) if c.get('raise_levels') else 0.0

    if scen in ('unopened', 'limped'):
        # Pote não aberto OU só limpado: o hero abre/isola. O roteamento first_in já
        # trata os limpers (iso) na camada seguinte; o cenário 'limped' é marcado.
        return dict(spot='first_in', opener=None, limpers=c['n_limpers'])
    if scen in ('open', 'open_with_callers', 'limp_then_iso'):
        if _opener_is_shove(table_state, opener, top):
            return dict(spot='vs_open_shove', opener=opener, callers=c['n_callers'], allin=True)
        return dict(spot='vs_open', opener=opener, callers=c['n_callers'])
    if scen == 'vs_3bet':
        # min-3bet com stack atrás NÃO é shove (allin=False) -> sem call-off por equity.
        return dict(spot='vs_3bet', opener=opener,
                    allin=_opener_is_shove(table_state, opener, top))
    if scen == 'threebet_cold':
        # hero enfrenta open + 3bet (cold). Sem nó -> advise_from_reading decide no
        # short (jam/call premium, resto fold); deep segue abstendo. allin=3bettor shovou.
        return dict(spot='threebet_cold', opener=opener,
                    allin=_opener_is_shove(table_state, opener, top),
                    reason='MULTIWAY_OR_3BET_NOT_COVERED')
    if scen == 'vs_4bet_or_more':
        return dict(spot='abstain', opener=None, reason='MULTIWAY_OR_4BET_NOT_COVERED')
    # pending: hero abriu sem reraise, ou sequência ambígua -> abstém (motivo legado).
    reason = 'HERO_OPENED_NO_RERAISE' if c.get('reason') == 'HERO_RAISED_NO_RERAISE' \
        else (c.get('reason') or 'NOT_COVERED')
    return dict(spot='abstain', opener=None, reason=reason)


def _sb_limped(table_state):
    """O SB completou o limp (~1bb, não um raise)? O nó `vs_limp` do pack modela a
    batalha de blinds (BB vs limp do SB), então a rota só vale nesse caso."""
    positions = table_state.get('positions') or {}
    sb_seat = next((s for s, p in positions.items() if p == 'SB'), None)
    if sb_seat is None:
        return False
    sb_bet = next((b.get('bet_bb') for b in (table_state.get('bets') or [])
                   if b.get('seat') == sb_seat), None)
    return isinstance(sb_bet, (int, float)) and 0.9 <= sb_bet <= 1.1


# Risk premium (ICM) de referência por fase, com stacks iguais (paráfrase da skill
# poker-icm-mtt): ~2,2% a 75% do field, 3,5% a 50%, 7,9% a 25%, ~13,5% na bolha;
# pico também na mesa final. Aproximação por FASE — não é ICM resolvido.
ICM_STAGE_RP = {'pre_itm': 0.09, 'bubble': 0.135, 'ft': 0.12}


def _icm_risk_premium(mode, stage, to_call_bb, stack_bb):
    """Equity extra (pontos) exigida além das pot odds no call-off, por ICM.

    0 em chip EV. Em ICM, parte do RP de referência da fase e escala pela FRAÇÃO
    do stack em risco (proxy de cobertura: arriscar pouco do stack = hero cobre o
    shove curto = pressão ICM menor; all-in = RP cheio). PKO desconta (bounties
    aliviam, às vezes RP negativo). Aproximação explícita, não um solver de ICM.

    F51 (ponto 3, adjudicado): `pko` PURO também aplica RP (não zera mais). Um PKO
    tem ICM igual — o bounty ALIVIA (fator 0.6, como pko_icm), mas NÃO ANULA o
    prêmio de risco. Antes, `pko` devolvia 0 e o overlay de bounty afrouxava sem
    contrapeso (viés de uma via só, que alargava o call-off)."""
    if mode not in ('icm', 'pko_icm', 'pko'):
        return 0.0
    base = ICM_STAGE_RP.get(stage, 0.05)
    if mode in ('pko', 'pko_icm'):
        base *= 0.6
    if isinstance(to_call_bb, (int, float)) and isinstance(stack_bb, (int, float)) and stack_bb > 0:
        base *= max(0.0, min(1.0, to_call_bb / stack_bb))
    return round(base, 4)


def scale_bounty_bb(base_bb, bounties, villain_position, positions):
    """Escala o `base_bb` (BB-equity do bounty INICIAL, entrada --bounty-bb) pelo bounty
    do VILÃO lido na mesa: base_bb × (bounty_vilão / bounty_base). `bounty_base` = menor
    bounty lido (o inicial; quem ainda não eliminou ninguém carrega a base). Alvo que
    ACUMULOU KOs (bounty > base) vale mais -> caça mais larga. Sem base_bb ou sem leitura
    do vilão -> base_bb sem escala (flag). Devolve (bounty_bb_efetivo, caveat|None)."""
    if not base_bb:
        return base_bb, None
    vals = {s: v for s, v in (bounties or {}).items() if isinstance(v, (int, float)) and v > 0}
    if not vals:
        return base_bb, 'BOUNTY_READ_NONE_FLAT_BASE'
    vseat = next((s for s, p in (positions or {}).items() if p == villain_position), None)
    vb = vals.get(vseat)
    base = min(vals.values())
    if not vb or base <= 0:
        return base_bb, 'BOUNTY_VILLAIN_UNREAD_FLAT_BASE'
    mult = vb / base
    return round(base_bb * mult, 2), 'BOUNTY_SCALED_x%.2f_VILLAIN_%g_BASE_%g' % (mult, vb, base)


class PreflopAdvisor:
    # Short stacks (5-25) come from the validated NVT pack; 30/40 from the deep
    # reference pack (not HRC-validated, flagged in every answer). 100 is HRC-solved
    # deep (chip EV + PKO early/mid). 50/60/80 are ladder rungs with no solve yet:
    # they borrow the nearest populated bucket (flagged). 100 is the top bucket;
    # deeper stacks reuse it as a flagged reference (see bucket_stack).
    STACK_BUCKETS = (5, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 80, 100)
    # ALINHAMENTO DE BUCKET POR MODO: cada modo tem sua GRADE NATIVA de solves
    # (chip_ev/icm cobrem 30/40; PKO topa em 25; PKO-ICM usa 25/35/100 — grades
    # DIFERENTES). Quando o stack real cai ENTRE os buckets nativos do modo (ex.:
    # 40bb PKO-ICM, cujo solve mora em 35bb), o lookup exato falha. Se o bucket
    # nativo mais próximo COM nó validado do MESMO contexto estiver a <= ALIGN_TOL
    # do stack real, é um ALINHAMENTO de grade (não um empréstimo heurístico): conta
    # como VALIDADO, exatamente como chip_ev 33bb->30bb já conta hoje. Fora da
    # tolerância cai no borrow flagged (validated=False) — honesto: 40bb PKO (nativo
    # só até 25bb = 38%) NÃO vira coberto, é range genuinamente faltando.
    ALIGN_TOL = 0.20
    # Clone 0.5: nossos cenários (strategy.scenarios) vs os nomes das árvores solved.
    _TREE_SCENARIO_ALIASES = {'vs_4bet_or_more': 'vs_4bet'}

    def __init__(self, pack, *, sources=None, strict=True, tree_book=None):
        if pack.get('format') != 'nvt-range-export' or pack.get('version') != 1:
            raise Blocked('UNSUPPORTED_RANGE_FORMAT')
        self.hands = pack['hands']
        if len(self.hands) != 169:
            raise Blocked('INVALID_HAND_INDEX')
        self.nodes = list(pack['nodes'])   # includes unvalidated reference (deep) nodes
        self.engine_commit = pack.get('engineCommit')
        self.sources = list(sources or [])  # B01: origem(ns) por sha256 (ver manifest())
        self.strict = strict
        # Clone 0.5: livro de árvores de EV solved (deep/multiway) para spots específicos.
        # Fonte de ESTUDO (validated=False/execution_allowed=False) — ver advise().
        # Carga PREGUIÇOSA (só no 1º consult opt-in) p/ não pesar construções em testes.
        self.tree_book = tree_book
        # B02 — índice de lookup SEM sombra silenciosa. Nós que compartilham a mesma
        # chave são uma COLISÃO: um nó velho JAMAIS pode esconder calado um nó
        # atualizado. Precedência explícita: um nó VALIDADO sempre vence um de
        # referência não-validado (qualquer que seja a ordem de carga) -> um update
        # validado nunca é sombreado por uma range de referência. Dois nós do MESMO
        # nível de validação com uma chave só é ambiguidade real: em strict é FATAL
        # no load (conserta-se a fonte/manifesto, B01), no laboratório e não com ficha;
        # fora do strict, mantém o primeiro e REGISTRA o descarte em self.collisions.
        self._index = {}
        self.collisions = []
        grouped = {}
        for n in self.nodes:
            grouped.setdefault(self._key_of(n), []).append(n)
        for key, group in grouped.items():
            if len(group) == 1:
                self._index[key] = group[0]
                continue
            validated = [n for n in group if n.get('validated') is True]
            pool = validated or group
            if len(pool) > 1 and strict:
                raise Blocked('AMBIGUOUS_RANGE_NODE:%s' %
                              ','.join(sorted(str(n.get('id')) for n in pool)))
            chosen = pool[0]
            self._index[key] = chosen
            self.collisions.append(dict(
                key=key, count=len(group), chosen=chosen.get('id'),
                dropped=[n.get('id') for n in group if n is not chosen],
                resolved_by=('validated_over_reference'
                             if validated and len(validated) < len(group) else 'first_kept')))
        self._shove_cache = {}
        self._equity_cache = {}          # (node_id, cartas, iters, seed) -> equity bruta

    @staticmethod
    def _source_entry(path, raw, pack):
        """Entrada do manifesto de fontes (B01): path + sha256 dos BYTES exatos do
        pack + contagem de nós/validados + proveniência do motor. É a ponte
        auditável da decisão ao vivo de volta à fonte exata."""
        nodes = pack.get('nodes') or []
        return dict(path=str(path), sha256=hashlib.sha256(raw).hexdigest(),
                    nodes=len(nodes),
                    validated=sum(1 for n in nodes if n.get('validated') is True),
                    engine_commit=pack.get('engineCommit'),
                    generated_at=pack.get('generatedAt'))

    def manifest(self):
        """Manifesto de proveniência (B01): quais pack(s), por sha256, alimentam o
        lookup; cobertura de nós; e colisões de chave resolvidas no load. Liga uma
        decisão ao vivo às fontes exatas (bytes)."""
        return dict(sources=list(self.sources), engine_commit=self.engine_commit,
                    total_nodes=len(self.nodes),
                    validated_nodes=sum(1 for n in self.nodes if n.get('validated') is True),
                    index_keys=len(self._index), collisions=list(self.collisions),
                    strict=self.strict)

    @classmethod
    def from_file(cls, path, *, strict=True):
        raw = Path(path).read_bytes()
        pack = json.loads(raw.decode('utf-8'))
        return cls(pack, sources=[cls._source_entry(path, raw, pack)], strict=strict)

    @classmethod
    def from_files(cls, *paths, strict=False):
        """Merge several packs (e.g. the validated short pack plus the deep
        reference pack). They must share format/version and the 169-hand index.
        Cada fonte entra no manifesto por sha256 (B01); colisões de chave entre os
        packs são resolvidas sem sombra silenciosa (B02, ver __init__).

        strict=False por padrão (ao contrário de __init__/from_file): um merge é,
        por natureza, onde fontes distintas se sobrepõem — ex.: o pack `deep`
        reexporta nós de bucket curto que também estão no pack validado. Em vez de
        QUEBRAR o operador no startup, o merge resolve de forma determinística pela
        ORDEM do manifesto (a 1ª fonte passada é a autoritária: passe o pack
        validado PRIMEIRO) e REGISTRA cada colisão em self.collisions / manifest()
        para auditoria. Passe strict=True para exigir fontes sem sobreposição."""
        merged = None
        sources = []
        for path in paths:
            raw = Path(path).read_bytes()
            pack = json.loads(raw.decode('utf-8'))
            sources.append(cls._source_entry(path, raw, pack))
            if merged is None:
                merged = dict(pack)
            elif pack.get('hands') != merged['hands']:
                raise Blocked('HAND_INDEX_MISMATCH_BETWEEN_PACKS')
            else:
                merged = dict(merged, nodes=merged['nodes'] + pack['nodes'])
        return cls(merged, sources=sources, strict=strict)

    @staticmethod
    def _key_of(node):
        c = node['context']
        return (c['mode'], c['format'], c['stage'], c['players'], c['stack'],
                node['spot'], node['hero'], tuple(node.get('vs') or ()),
                node.get('spread'))

    def bucket_stack(self, stack_bb):
        """Nearest covered stack bucket, or (None, reason) when out of coverage.

        The solved solutions top out at the 100bb bucket, but real tournaments
        play deeper, especially early. Preflop open/3bet ranges change slowly when
        deep, so a stack at or beyond the top bucket (100bb) uses the 100bb range as
        the best available reference (the extrapolation is flagged in the caveats),
        rather than abstaining and leaving a common deep table without advice."""
        if not isinstance(stack_bb, (int, float)) or stack_bb <= 0:
            return None, 'STACK_UNKNOWN'
        if stack_bb >= self.STACK_BUCKETS[-1]:
            return self.STACK_BUCKETS[-1], 'OK'
        return min(self.STACK_BUCKETS, key=lambda s: abs(s - stack_bb)), 'OK'

    def open_range_combos(self, position, stack_bb, *, mode='chip_ev', stage='mid',
                          players=9, spread=None, table_format=None):
        """Range de OPEN (combos ponderados) de `position` no pack validado.

        Reusa o nó spot='open_raise' (ação 'raise') via `range_from_node`. É o range
        do AGRESSOR pré-flop num pote de UM raise só — NÃO estreitado pela ação
        pós-flop (quem usa sinaliza isso nos caveats). Serve de range do vilão para a
        equity pós-flop (estimada por Monte Carlo). Devolve (combos, node) ou (None, motivo)."""
        bucket, why = self.bucket_stack(stack_bb)
        if bucket is None:
            return None, why
        if table_format is None:
            table_format = 'pko' if mode in ('pko', 'pko_icm') else 'regular'
        node = self._index.get((mode, table_format, stage, players, bucket,
                                'open_raise', position, (), spread))
        if node is None:                         # degrau vazio (ex.: 60bb) -> empresta o solved mais próximo
            node, _ = self._nearest_stack_node(
                mode, table_format, stage, players, 'open_raise', position, (), spread, bucket)
        if node is None:
            return None, 'NO_OPEN_NODE_FOR_CONTEXT'
        combos = range_from_node(node, self.hands, actions=('raise',))
        return (combos or None), node

    def call_range_combos(self, caller_position, opener_position, stack_bb, *,
                          mode='chip_ev', stage='mid', players=9, spread=None, table_format=None):
        """Range de FLAT (combos ponderados) de `caller_position` ao enfrentar o open
        de `opener_position`, no pack validado (nó spot='vs_open', ação 'call'). É o
        range do vilão num pote de um raise só quando o HERO abriu e o vilão pagou —
        complementa `open_range_combos`. Devolve (combos, node) ou (None, motivo)."""
        bucket, why = self.bucket_stack(stack_bb)
        if bucket is None:
            return None, why
        if table_format is None:
            table_format = 'pko' if mode in ('pko', 'pko_icm') else 'regular'
        node = self._index.get((mode, table_format, stage, players, bucket,
                                'vs_open', caller_position, (opener_position,), spread))
        if node is None:                         # degrau vazio -> empresta o solved mais próximo
            node, _ = self._nearest_stack_node(
                mode, table_format, stage, players, 'vs_open', caller_position,
                (opener_position,), spread, bucket)
        if node is None:
            return None, 'NO_VS_OPEN_NODE_FOR_CONTEXT'
        combos = range_from_node(node, self.hands, actions=('call',))
        return (combos or None), node

    def _nearest_stack_node(self, mode, table_format, stage, players, spot, hero, vs, spread, bucket):
        """Nó do MESMO contexto no stack coberto mais próximo (p/ a camada heurística
        de fallback). Em empate de distância, prefere o stack MAIOR — ranges mais
        fundas (raise puro) são mais seguras de emprestar para baixo do que ranges de
        jam (push/fold) para cima. Devolve (node, stack_de_origem) ou (None, None)."""
        for s in sorted((x for x in self.STACK_BUCKETS if x != bucket),
                        key=lambda x: (abs(x - bucket), -x)):
            node = self._index.get((mode, table_format, stage, players, s, spot, hero, vs, spread))
            if node is not None:
                return node, s
        return None, None

    def _nash_shadow_node(self, mode, table_format, stage, players, bucket, spot, hero, vs, spread):
        """Referência Nash SOMBRA para a zona de shove quando o nó EXATO do contexto
        não existe. NÃO inventa range: devolve a MESMA tabela Nash de um contexto
        vizinho já validado no pack, com o caveat que explicita a aproximação:
          1) mesmo modo/stage/bucket, spread 'iguais' (assume stacks parelhos) — é o
             nó ICM/PKO-ICM correto do stage, só sem o viés de spread;
          2) Nash chip-EV do mesmo (bucket, spot, hero, vs) — sem ajuste ICM/PKO.
        Só para NASH_SHADOW_SPOTS (push/fold puro). Devolve (node, caveat) ou (None,
        None). O chamador marca validated=False (nunca auto-executa)."""
        if spot not in NASH_SHADOW_SPOTS:
            return None, None
        if spread != 'iguais':                           # (1) mesmo modo/stage, spread parelho
            n = self._index.get((mode, table_format, stage, players, bucket, spot, hero, vs, 'iguais'))
            if n is not None:
                return n, 'NASH_SHADOW_SPREAD_IGUAIS_APPROX'
        if not (mode == 'chip_ev' and table_format == 'regular'  # (2) Nash chip-EV
                and stage == 'mid' and spread is None):
            n = self._index.get(('chip_ev', 'regular', 'mid', players, bucket, spot, hero, vs, None))
            if n is not None:
                return n, 'NASH_SHADOW_CHIP_EV_REF_ICM_PKO_ADJ_NOT_APPLIED'
        # (3) COBERTURA DO CONTEXTO (não da mão): nenhum nó no bucket exato -> empresta o
        # BUCKET mais próximo que TENHA a tabela de push/fold (preferindo 'iguais' do
        # mesmo modo/stage; senão o Nash chip-EV). Push/fold só ALARGA com stack menor,
        # então a range do bucket vizinho é aproximação SEGURA. Garante que TODA a zona
        # de shove tenha decisão (shove/fold) — qualquer mão, qualquer short — em vez de
        # abster (Eduardo 19/11: atacar o contexto do range, não a mão específica).
        best = None
        for b in self.STACK_BUCKETS:
            for key in ((mode, table_format, stage, players, b, spot, hero, vs, 'iguais'),
                        ('chip_ev', 'regular', 'mid', players, b, spot, hero, vs, None)):
                n = self._index.get(key)
                if n is not None:
                    d = abs(b - (bucket or 0))
                    if best is None or d < best[0]:
                        best = (d, n)
                    break
        if best is not None:
            return best[1], 'NASH_SHADOW_NEAREST_BUCKET_APPROX'
        return None, None

    def _aligned_stack_node(self, mode, table_format, stage, players, spot, hero, vs, spread, stack_bb):
        """Nó VALIDADO do MESMO contexto no bucket NATIVO do modo mais próximo, quando
        o stack real cai ENTRE os buckets nativos (grades diferentes por modo — ver
        ALIGN_TOL). DIFERE de _nearest_stack_node: aqui só vale se o bucket nativo
        mais próximo COM nó VALIDADO estiver a <= ALIGN_TOL do stack real (adjacente
        na grade do modo) -> o nó conta como VALIDADO (alinhamento de grade, não
        empréstimo de regime). Devolve (node, bucket_alinhado) ou (None, None)."""
        if not isinstance(stack_bb, (int, float)) or stack_bb <= 0:
            return None, None
        best = None
        for b in self.STACK_BUCKETS:
            node = self._index.get((mode, table_format, stage, players, b, spot, hero, vs, spread))
            if node is None or node.get('validated') is not True:
                continue
            d = abs(b - stack_bb)
            if best is None or d < best[0]:
                best = (d, b, node)
        if best is None:
            return None, None
        d, b, node = best
        if d / stack_bb <= self.ALIGN_TOL:
            return node, b
        return None, None

    def _trees(self):
        """TreeBook (Clone 0.5) carregado sob demanda. Diretório ausente -> livro
        vazio (glob não acha nada), nunca erro. Cacheado (inclusive vazio)."""
        if self.tree_book is None:
            try:
                self.tree_book = TreeBook.from_directory()
            except Exception:                        # noqa: BLE001 — árvore é opcional
                self.tree_book = TreeBook()
        return self.tree_book

    def advise(self, *, hero_cards, hero_position, stack_bb, mode='chip_ev',
               table_format=None, stage='mid', players=9, spot='open_raise', vs=(), spread=None,
               scenario=None, aggressor=None, limpers=(), callers=(), effective_stack_bb=None,
               to_beat=None, to_call=None, facing_all_in=False, tournament_profile=None,
               reference_tree_study=False, _nash_shadow_ok=False):
        """An exploratory recommendation for one preflop spot, or an abstention.

        Returns status ADVICE | ABSTAIN | OUT_OF_RANGE with the action mix, EVs,
        the recommended (most frequent) action, and the approximations made. ICM/
        PKO nodes carry a stack spread; absent one, equal stacks ('iguais') are
        assumed and flagged.

        Camada de ÁRVORE DE REFERÊNCIA (Clone 0.5): para spots específicos deep/
        multiway (vs_3bet, vs_4bet, open_with_callers, limped) existe uma árvore
        solved offline. Consulta OPT-IN: só quando o caller informa `scenario`.
        NUNCA auto-executável (validated=False/execution_allowed=False); se não
        casar, segue EXATAMENTE o fluxo normal (callers sem `scenario` não mudam)."""
        if scenario is not None:
            tree_adv = self._tree_consult(
                hero_cards=hero_cards, scenario=scenario, hero_position=hero_position,
                aggressor=aggressor, limpers=limpers, callers=callers, mode=mode, stage=stage,
                stack_bb=stack_bb,
                effective_stack_bb=effective_stack_bb if effective_stack_bb is not None else stack_bb,
                to_beat=to_beat, to_call=to_call, facing_all_in=facing_all_in,
                tournament_profile=tournament_profile, reference_tree_study=reference_tree_study)
            if tree_adv is not None:
                return tree_adv
        bucket, why = self.bucket_stack(stack_bb)
        if bucket is None:
            return self._abstain(why, stack_bb=stack_bb)
        try:
            hand = hand_key(hero_cards)
        except Blocked as exc:
            return self._abstain(str(exc))
        spread_was_default = spread is None and mode in ('icm', 'pko_icm')
        spread = spread if spread is not None else ('iguais' if mode in ('icm', 'pko_icm') else None)
        if table_format is None:
            table_format = 'pko' if mode in ('pko', 'pko_icm') else 'regular'
        node = self._index.get((mode, table_format, stage, players, bucket, spot, hero_position, tuple(vs), spread))
        # Convenção de spread: os solves PKO early/mid do tipo tournament-model
        # (pkoearly/pkomid) são gravados SEM spread (spread=None), ao contrário dos
        # ICM-staged (bubble/ft/preitm, que são 'iguais'/'curtos'). Quando o caller
        # não informou spread e o nó 'iguais' não existe, tenta o nó sem-spread do
        # MESMO contexto ANTES de emprestar range de outro stack — senão um PKO mid
        # de 100bb responderia (errado) com um range de pre-ITM 25bb emprestado.
        if node is None and spread_was_default:
            alt = self._index.get((mode, table_format, stage, players, bucket, spot,
                                   hero_position, tuple(vs), None))
            if alt is not None:
                node, spread = alt, None
        aligned_bucket = None
        # ALINHAMENTO DE GRADE POR MODO: o bucket global snapou para um degrau que o
        # MODO não solva (ex.: 40bb PKO-ICM -> solve mora em 35bb). Antes do borrow
        # heurístico, procura o bucket NATIVO validado do MESMO contexto a <=ALIGN_TOL
        # do stack real. Gated a >= SHOVE_ZONE_MAX_BB: abaixo disso o regime é
        # push/fold e NÃO se realinha spot de raise (preserva a guarda anti mini-raise).
        if node is None and isinstance(stack_bb, (int, float)) and stack_bb >= SHOVE_ZONE_MAX_BB:
            anode, ab = self._aligned_stack_node(
                mode, table_format, stage, players, spot, hero_position, tuple(vs), spread, stack_bb)
            if anode is not None:
                node, aligned_bucket, bucket = anode, ab, ab
        # FALLBACK DE SPREAD (ICM/PKO-ICM): sem nó no spread específico (curtos_ini/curtos_fim),
        # reusa o nó 'iguais' do MESMO modo/stage/bucket/spot como REFERÊNCIA. O spread descreve a
        # distribuição dos OUTROS stacks — pesa pouco num pote heads-up (ex.: vs_3bet). node_id
        # setado -> contrato dá REFERENCE executável. Fecha os gaps de spread (vs_3bet pko_icm/
        # curtos_fim @40bb etc.) sem inventar range. validated=False (é aproximação de spread).
        # NÃO p/ shove-spots (NASH_SHADOW_SPOTS): esses têm a trilha Nash sombra, que já faz
        # o spread->iguais E aplica o ICM-tightening. Aqui é só p/ os demais (vs_3bet etc.).
        spread_ref = False
        if node is None and spread not in (None, 'iguais') and spot not in NASH_SHADOW_SPOTS:
            n = self._index.get((mode, table_format, stage, players, bucket, spot,
                                 hero_position, tuple(vs), 'iguais'))
            if n is not None:
                node, spread_ref = n, True
        borrowed_from = None
        # GUARDA DA ZONA DE SHOVE (<20BB): não empresta range de RAISE por proximidade
        # de stack — isso gerava mini-raises suicidas. Só push/fold puro vale aqui.
        shove_zone = isinstance(stack_bb, (int, float)) and stack_bb < SHOVE_ZONE_MAX_BB
        blocked_borrow = shove_zone and spot in BORROWABLE_SPOTS and spot not in SHOVE_SPOTS
        # EXCEÇÃO FAIXA MISTA (F33 dec.3): na faixa 15-20bb o open_raise PODE emprestar o nó
        # de 25bb (size ~2.2bb a 15bb = SÃO, não mini-raise) -> premium abre em vez de shovar.
        # Abaixo de 15bb a guarda segue bloqueando (push/fold puro). Só open_raise; vs_open/
        # vs_limp continuam bloqueados na zona de shove inteira.
        if (blocked_borrow and spot == 'open_raise'
                and isinstance(stack_bb, (int, float)) and stack_bb >= MIXED_RAISE_MIN_BB):
            blocked_borrow = False
        if node is None and spot in BORROWABLE_SPOTS and not blocked_borrow:
            # Camada heurística: sem nó no bucket exato, PEGA EMPRESTADA a range
            # validada do stack mais próximo (flagged). Vira conselho em vez de
            # abstenção — mas NÃO é auto-executável (validated=False abaixo).
            node, borrowed_from = self._nearest_stack_node(
                mode, table_format, stage, players, spot, hero_position, tuple(vs), spread, bucket)
        # CAMADA NASH SOMBRA (ÚLTIMO RECURSO, só push/fold): sem nó no contexto exato
        # nem empréstimo de stack, reusa a tabela Nash de um contexto vizinho como
        # REFERÊNCIA (validated=False). Fecha a ABSTENÇÃO em spreads enviesados/PKO
        # curtos sem inventar range. GATED por `_nash_shadow_ok`: só o re-try explícito
        # de último recurso (fim de advise_from_reading, quando o fluxo normal já
        # abstém) a liga — assim a sombra NUNCA preempta um nó validado/melhor.
        # HOMOLOGADO (Eduardo 20/11, opção 1): a camada Nash arma nos spots de SHOVE
        # (open_shove/vs_open_shove/3bet_shove) quando NÃO há nó validado — puro gap-fill, nunca
        # preempta (só quando node is None). node_id setado -> contrato dá autoridade REFERENCE
        # -> EXECUTÁVEL. Fecha ~3000+ abstenções de shove curto. RESSALVA: ICM/PKO usa a tabela
        # chip-EV (caveat NASH_SHADOW_CHIP_EV_REF_ICM_PKO_ADJ_NOT_APPLIED) — um pouco largo em
        # bolha; ICM-tightening é refino futuro. `_nash_shadow_ok` segue valendo p/ re-try externo.
        nash_shadow = None
        if node is None and (_nash_shadow_ok or spot in NASH_SHADOW_SPOTS):
            node, nash_shadow = self._nash_shadow_node(
                mode, table_format, stage, players, bucket, spot, hero_position, tuple(vs), spread)
        if node is None:
            reason = 'SHOVE_ZONE_PUSHFOLD_ONLY_NO_BORROW' if blocked_borrow \
                else 'NO_VALIDATED_NODE_FOR_CONTEXT'
            return self._abstain(reason,
                                 context=dict(mode=mode, stage=stage, stack=bucket, spot=spot,
                                              hero=hero_position, players=players))
        i = self.hands.index(hand)
        raw_validated = bool(node.get('validated'))
        # stack emprestado OU sombra Nash OU ref de spread de outro contexto não auto-executam
        validated = raw_validated and borrowed_from is None and nash_shadow is None and not spread_ref
        caveats = self._caveats(bucket, stack_bb, players, mode, spread)
        if not raw_validated:
            caveats.append('UNVALIDATED_REFERENCE_RANGE')
        if spread_ref:
            caveats.append('SPREAD_REF_IGUAIS_APPROX_%s' % spread)
        if nash_shadow is not None:
            caveats.append(nash_shadow)
        if aligned_bucket is not None:
            caveats.append('BUCKET_ALIGNED_%gBB_TO_%dBB_NATIVE_GRID' % (stack_bb, aligned_bucket))
        if borrowed_from is not None:
            caveats.append('STACK_BORROWED_%dBB_TO_%dBB_HEURISTIC' % (borrowed_from, bucket))
        base = dict(spot=spot, hero_position=hero_position, hand=hand, node_id=node['id'],
                    source=node['source'], validated=validated, exploratory=True,
                    execution_allowed=False, stack_bb=stack_bb, stack_bucket=bucket,
                    stack_borrowed_from=borrowed_from,
                    bucketed=bucket != stack_bb, players_assumed=players, caveats=caveats)
        if i in (node.get('outOfRange') or []):
            return dict(base, status='OUT_OF_RANGE')
        mix, ev = [], {}
        for act in node['actions']:
            freq = node['freq'][act][i]
            if freq > 0:
                mix.append(dict(action=act, frequency=freq))
            values = (node.get('ev') or {}).get(act)
            ev[act] = values[i] if values is not None and len(values) == 169 else None
        recommended = max(mix, key=lambda m: m['frequency'])['action'] if mix else None
        # F57 — DESEMPATE raise×fold -> FOLD, SÓ no open_raise FIRST-IN de EP/MP-ESTRITO
        # (spot=='open_raise', sem vs, e hero_position em {UTG,UTG+1,UTG+2,LJ}).
        # O `max` do Python mantém o PRIMEIRO no empate; em node['actions'] 'raise' vem antes de 'fold',
        # então um empate 0,5 raise × 0,5 fold resolvia (silenciosamente) pra RAISE — abrindo broadways
        # offsuit marginais de EP/MP (F55). Aqui, quando 'fold' empata na frequência do TOPO com outra
        # ação, o desempate vai pra FOLD (não abrir é a escolha conservadora first-in).
        # ESCOPO ADJUDICADO (Eduardo, pós-F55): SÓ EP/MP-estrito = {UTG,UTG+1,UTG+2,LJ}. HJ, CO, BTN, SB
        # FICAM FORA — a F55 mandava MANTER os broadways abrindo do HJ e as posições late não entram no
        # recorte; nessas o desempate segue o `max(mix)` original. (Mantém a trava A4o HJ 25bb = raise.)
        # O picker :846 é GLOBAL (todo spot passa por ele); a guarda limita a vs_open/vs_3bet/shoves/
        # open_with_callers/limp NÃO tocados. Picker da árvore de referência (:940) intocado. Para
        # open_raise, nash_shadow/degenerate ficam inertes (spot fora de NASH_SHADOW_SPOTS).
        if (recommended is not None and spot == 'open_raise' and not vs
                and hero_position in F57_TIE_FOLD_POSITIONS):
            _top = max(m['frequency'] for m in mix)
            _tied = {m['action'] for m in mix if m['frequency'] == _top}
            if 'fold' in _tied and len(_tied) > 1:
                recommended = 'fold'
        # ICM push/fold do jam Nash sombra (Eduardo 20/11, opção A): o nó Nash vizinho que a
        # sombra reusa VARIA por fase (ruído do bucket) -> comparar EV do nó daria aperto
        # NÃO-monotônico. Em vez disso, p/ shove-spot sombra em modo ICM, a decisão jam/fold é
        # DERIVADA de forma monotônica: jam ⇔ chip-EV de REFERÊNCIA do jam ≥ piso escalado pelo
        # risk premium da fase (bolha>FT>normal). É o push/fold ICM padrão (Nash chip-EV + RP).
        jam_act = recommended if recommended in ('all_in', 'jam', 'shove') else None
        if (nash_shadow is not None and spot in NASH_SHADOW_SPOTS
                and (jam_act or recommended == 'fold')):
            floor = self._icm_jam_floor_bb(mode, stage, stack_bb)
            if floor is not None:
                edge = self._nash_chip_ev_jam(table_format, stage, players, bucket, spot,
                                              hero_position, tuple(vs), spread, i,
                                              jam_act or 'all_in')
                if isinstance(edge, (int, float)):
                    new_rec = (jam_act or 'all_in') if edge >= floor else 'fold'
                    if new_rec != recommended:
                        caveats.append('NASH_ICM_%s_ev%.2f_floor%.2f_%s' % (
                            'JAM' if new_rec != 'fold' else 'FOLD', edge, floor, stage))
                        recommended = new_rec
        # GUARDA ANTI-DEGENERADO (F46 + F46.1): detecção no advisor (Opção A). Marca — NÃO altera — o nó
        # cuja mix é estruturalmente inválida: ação `all_in` com freq>=DEGENERATE_JAM_FREQ em TODAS as 169
        # classes (jam any-two, incl. lixo) num spot de shove (NASH_SHADOW_SPOTS) ACIMA da zona de
        # push/fold puro (bucket > DEGENERATE_JAM_MIN_BB). F46.1 (2026-12-18): removida a exigência
        # `validated` — a guarda agora vale em QUALQUER caminho de serviço do nó (direto validado,
        # sombra Nash validated=False, borrow de stack, cru não-validado). Motivo: o jam-ATC é spew
        # independente de QUEM serviu o nó; o 74o que clicou ao vivo podia vir por qualquer rota. Reusa
        # o contrato blocked->ABSTAIN: o flag `degenerate_jam` leva o suprema_act a FALLBACK SEM CLIQUE
        # (ABSTAIN) até a adjudicação da régua. O nó segue intacto (vai pra régua); só o clique é barrado.
        # O gate bucket > DEGENERATE_JAM_MIN_BB (=12bb) PRESERVA o push/fold curto Nash (<=12bb jama
        # any-two por design) em TODOS os caminhos. recommended=='all_in' garante que um fold já derivado
        # (ex.: ICM-tightening da sombra Nash) NÃO é marcado.
        if (spot in NASH_SHADOW_SPOTS and recommended == 'all_in'
                and isinstance(bucket, (int, float)) and bucket > DEGENERATE_JAM_MIN_BB):
            _ai = (node.get('freq') or {}).get('all_in') or []
            if len(_ai) == 169 and all(isinstance(x, (int, float)) and x >= DEGENERATE_JAM_FREQ
                                       for x in _ai):
                base['degenerate_jam'] = True
                caveats.append('DEGENERATE_JAM_ANY_TWO_169_%gbb_BLOCKED_ATE_REGUA' % bucket)
        return dict(base, status='ADVICE', mix=mix, ev=ev, ev_unit=node['evUnit'], recommended=recommended)

    @staticmethod
    def _icm_jam_floor_bb(mode, stage, stack_bb):
        """Piso de chip-EV (bb) p/ um jam valer sob ICM: eleva o boundary chip-EV (~0)
        pelo risk premium da fase. Stack-aware e monotônico (bolha>FT>normal). Devolve
        None (sem aperto) p/ modo sem ICM ou dado faltando."""
        if mode not in ICM_JAM_MODES:
            return None
        if not isinstance(stack_bb, (int, float)) or stack_bb <= 0:
            return None
        rp = icm_rp.stage_base_rp(stage)
        if not rp:
            return None
        return rp * stack_bb * ICM_JAM_CALLED_PROXY

    def _nash_chip_ev_jam(self, table_format, stage, players, bucket, spot, hero, vs, spread, i, act):
        """chip-EV do jam (mão índice i, ação act) no nó Nash chip-EV do MESMO contexto —
        baseline consistente p/ o ICM-tightening ser monotônico entre fases. None se faltar."""
        node, _ = self._nash_shadow_node('chip_ev', table_format, stage, players, bucket,
                                         spot, hero, vs, spread)
        if not node:
            return None
        vals = (node.get('ev') or {}).get(act)
        return vals[i] if vals is not None and len(vals) == 169 else None

    def _tree_consult(self, *, hero_cards, scenario, hero_position, aggressor, limpers,
                      callers, mode, stage, stack_bb, effective_stack_bb, to_beat, to_call,
                      facing_all_in, tournament_profile, reference_tree_study):
        """Consulta o TreeBook (Clone 0.5) e devolve um conselho NÃO-executável, ou
        None (sem árvore -> o advise segue o fluxo normal). Cenário traduzido dos
        nossos nomes (strategy.scenarios) p/ os das árvores."""
        book = self._trees()
        if not getattr(book, 'records', None):
            return None
        tree_scenario = self._TREE_SCENARIO_ALIASES.get(scenario, scenario)
        try:
            hand = hand_key(hero_cards)
        except Blocked:
            return None            # cartas inválidas: deixa o fluxo normal abster
        ctx = dict(scenario=tree_scenario, hero_position=hero_position, aggressor=aggressor,
                   limpers=list(limpers or ()), callers=list(callers or ()),
                   mode=mode, stage=stage, effective_stack_bb=effective_stack_bb,
                   to_beat=to_beat, to_call=to_call, facing_all_in=facing_all_in,
                   tournament_profile=tournament_profile,
                   reference_tree_study=reference_tree_study)
        node = book.lookup(hero_cards, ctx)
        if node is None:
            return None
        return self._tree_answer(node, hero_cards, hand, scenario, hero_position,
                                 stack_bb, effective_stack_bb)

    def _tree_answer(self, node, hero_cards, hand, scenario, hero_position,
                     stack_bb, effective_stack_bb):
        """Monta o conselho de árvore no MESMO contrato do advise(). SEMPRE
        validated=False e execution_allowed=False: o operador trata como estudo
        (sombra) e NÃO clica. NÃO projeta all-in de árvore curta em stack fundo
        (reinterpretação fica no executor, que aqui nunca roda)."""
        options = node['options']
        active = [o for o in options if o['frequency'] > 0]
        recommended = max(options, key=lambda o: o['frequency'])['action'] if options else None
        tree_depth = node['context']['effective_stack_bb']
        caveats = ['CONTEXTUAL_TREE_REFERENCE', 'UNVALIDATED_REFERENCE_RANGE']
        if node.get('research_only'):
            caveats.append('STUDY_ONLY_TREE_NOT_CONVERGED')
        if tree_depth != effective_stack_bb:
            caveats.append('TREE_DEPTH_%gBB_OBSERVED_%gBB' % (tree_depth, effective_stack_bb))
        return dict(
            status='ADVICE', phase='preflop', origin='CONTEXTUAL_TREE_REFERENCE',
            spot=scenario, hero_position=hero_position, hand=hand, hero_cards=list(hero_cards),
            node_id=node['id'], source=node['source'], source_sha256=node['sha256'],
            validated=False, solver_validated=False, source_validated=False,
            execution_allowed=False, exploratory=True,
            stack_bb=stack_bb, stack_bucket=tree_depth, effective_stack_bb=effective_stack_bb,
            bucketed=tree_depth != effective_stack_bb,
            mix=[dict(action=o['action'], frequency=o['frequency']) for o in active],
            recommended=recommended,
            ev={o['action']: o.get('reference_ev_bb') for o in options},
            ev_unit='reference_bb_relative_to_fold',
            reference_reasons=node.get('reference_reasons'),
            tree_quality=node.get('quality'), research_only=node.get('research_only'),
            caveats=caveats)

    def explain(self, *, hero_cards, hero_position, stack_bb, mode='chip_ev',
                table_format=None, stage='mid', players=9, spot='open_raise', vs=(), spread=None):
        """B03 — consulta EXPLICÁVEL. Roda advise() e devolve uma explicação
        estruturada que LIGA a recomendação à FONTE (sha256 do(s) pack(s) + nó) e
        mostra EXATAMENTE as aproximações feitas (bucket de stack, stack emprestado,
        mesa 9-max de referência, profundidade acima do solve). Diagnóstico offline;
        não captura nem clica. Critério B04/B05: cada recomendação tem fonte, hash e
        nó; toda aproximação mostra a diferença."""
        if table_format is None:
            table_format = 'pko' if mode in ('pko', 'pko_icm') else 'regular'
        try:
            hand = hand_key(hero_cards)
        except Blocked:
            hand = None
        adv = self.advise(hero_cards=hero_cards, hero_position=hero_position, stack_bb=stack_bb,
                          mode=mode, table_format=table_format, stage=stage, players=players,
                          spot=spot, vs=tuple(vs), spread=spread)
        node = next((n for n in self.nodes if n.get('id') == adv.get('node_id')), None)
        requested = dict(mode=mode, table_format=table_format, stage=stage, players=players,
                         stack_bb=stack_bb, spot=spot, hero=hero_position, vs=list(vs),
                         spread=spread, hand=hand)
        source = dict(node_id=adv.get('node_id'), source=adv.get('source'),
                      validated=adv.get('validated'),
                      pack_sha256=[s.get('sha256') for s in self.sources] or None,
                      node_context=(node or {}).get('context'))
        # DIFERENÇAS exatas entre o contexto pedido e o nó de fonte usado.
        diffs = {}
        if adv.get('stack_bucket') is not None and adv.get('stack_bucket') != stack_bb:
            diffs['stack_bucketed'] = dict(from_bb=stack_bb, to_bucket=adv.get('stack_bucket'))
        if adv.get('stack_borrowed_from') is not None:
            diffs['stack_borrowed_from_bb'] = adv.get('stack_borrowed_from')
        if players != 9:
            diffs['players_requested_vs_9max_ref'] = players
        if isinstance(stack_bb, (int, float)) and stack_bb > self.STACK_BUCKETS[-1]:
            diffs['above_solved_depth_top_bucket'] = self.STACK_BUCKETS[-1]
        return dict(requested=requested, source=source, differences=diffs,
                    answer=dict(status=adv.get('status'), recommended=adv.get('recommended'),
                                mix=adv.get('mix'), ev=adv.get('ev'), reason=adv.get('reason'),
                                caveats=adv.get('caveats')),
                    exploratory=True, execution_allowed=adv.get('execution_allowed'))

    def advise_first_in(self, **kwargs):
        """First-in (unopened): respeita o REGIME por stack. PUSH/FOLD PURO (<15bb)
        tenta SHOVE antes do open-raise; na FAIXA MISTA (15-20bb) TODA mão tenta o
        open-raise ANTES (F58) e o jam vira fallback; mais fundo (>=20bb) open-raise
        antes do shove. No TOPO da faixa (>=RAISE_NODE_MIN_BB=17bb) o open-raise é
        precificado no nó de 20bb (raise/fold), não no jam-mix de 15bb. A guarda de
        zona de shove já impede o empréstimo de ranges de raise abaixo de 15bb —
        juntas eliminam o mini-raise suicida."""
        kwargs.pop('spot', None)
        kwargs.pop('vs', None)
        stack = kwargs.get('stack_bb')
        short = isinstance(stack, (int, float)) and stack < SHOVE_ZONE_MAX_BB
        # FAIXA MISTA 15-20bb (F33 dec.3 + F58, Eduardo 18/12): TODA mão PREFERE RAISE à shove na
        # faixa — tenta open_raise ANTES (nó nativo; sem nó, empresta o de 25bb, size ~2.2bb são). O
        # jam (open_shove) vira FALLBACK só pra quem o open_raise não abre. O push/fold PURO (<15bb)
        # segue SHOVE-first intacto (ordem legada). Só first-in SEM limper: o caminho com limper
        # (iso-vs-limp) reconverte raise->iso-shove depois (passo 1), ok.
        # F58 P1: removido o gate `_premium` — a 15-20bb o open_raise manda p/ TODA mão (A9o/KTo/QJo/
        # KJo/K9s/J9s/A2s/T9s trocam all_in@15bb->raise na faixa); antes só o PREMIUM (TT+/AK) abria e
        # o resto ia shove-first (leak: jam de mãos que deviam abrir/foldar).
        _mix_band = (isinstance(stack, (int, float))
                     and MIXED_RAISE_MIN_BB <= stack < SHOVE_ZONE_MAX_BB)
        if short and _mix_band:
            order = ('open_raise', 'open_shove')   # F58: TODA mão abre no mix 15-20bb
        elif short:
            order = ('open_shove', 'open_raise')
        else:
            order = ('open_raise', 'open_shove')
        # F58 P2 (bucket 17-18): no topo da faixa (>= RAISE_NODE_MIN_BB) o open_raise é consultado
        # contra o bucket de 20bb (raise/fold, SEM all_in), não o nó jam-mix de 15bb -> A7o 17bb vira
        # raise/fold (NUNCA jam) e as mãos-prova abrem em vez de jamar. 15-16bb seguem no nó de 15bb
        # (jam-mix ~HRC). O stack real é preservado no resultado (só a LARGURA do nó muda; o sizing
        # lê o stack real da mesa). O jam segue como fallback quando o open_raise de 20bb não cobre.
        _raise_at_20 = (_mix_band and isinstance(stack, (int, float)) and stack >= RAISE_NODE_MIN_BB)
        result = None
        for spot in order:
            if spot == 'open_raise' and _raise_at_20:
                result = self.advise(spot=spot, vs=(), **dict(kwargs, stack_bb=SHOVE_ZONE_MAX_BB))
                if isinstance(result, dict):
                    result['stack_bb'] = stack          # preserva o stack REAL (só a largura mudou)
                    result['stack_bucket'] = SHOVE_ZONE_MAX_BB
                    result['bucketed'] = True
                    result.setdefault('caveats', []).append(
                        'F58_MIXBAND_%gBB_OPEN_RAISE_NODE_20BB_NOT_15BB' % stack)
            else:
                result = self.advise(spot=spot, vs=(), **kwargs)
            if not (result['status'] == 'ABSTAIN'
                    and result.get('reason') == 'NO_VALIDATED_NODE_FOR_CONTEXT'):
                return result
        # SB/BB NÃO têm range de OPEN (não abrem). Mas com LIMPER o hero ISOLA (não é blind
        # battle) — usa a range de REFERÊNCIA do BTN (mesma régua do `_iso_worthy`) p/ ter um
        # NÓ REAL executável, em vez de cair na aproximação sem nó (bug do AQ/AA no BB vs
        # limpers: advise_from_reading dava raise não-executável -> operador abstinha).
        pos = kwargs.get('hero_position')
        if pos in ('SB', 'BB'):
            ref_kwargs = dict(kwargs, hero_position='BTN')
            for spot in order:
                r2 = self.advise(spot=spot, vs=(), **ref_kwargs)
                if not (r2['status'] == 'ABSTAIN'
                        and r2.get('reason') == 'NO_VALIDATED_NODE_FOR_CONTEXT'):
                    # no BB o fold é de graça -> CHECK (nunca foldar com check disponível).
                    if pos == 'BB' and r2.get('recommended') == 'fold':
                        r2['recommended'] = 'check'
                        r2.setdefault('caveats', []).append('BB_CHECK_GRATIS_EM_VEZ_DE_FOLD')
                    r2.setdefault('caveats', []).append('ISO_REF_BTN_PARA_%s' % pos)
                    return r2
        return result

    def _iso_worthy(self, hand, bucket, *, mode='chip_ev', stage='mid', players=9, position='UTG',
                    strict=False):
        """Mão vale um ISO sobre limper? Régua = o range de OPEN DA POSIÇÃO DO HERÓI
        (BTN/CO isola LARGO; EP isola apertado). Antes usava UTG fixo em toda posição,
        o que foldava iso ÓBVIO de posição tardia (44 no BTN, A4o no CO — bug relatado
        pelo Eduardo 18/11). Folda só o que a PRÓPRIA posição não abriria (lixo).
        O range de blind-battle do SB (~91%) não serve de régua: com limper não é blind
        battle. Sem nó p/ a posição, cai no UTG; sem nada -> não bloqueia."""
        tf = 'pko' if mode in ('pko', 'pko_icm') else 'regular'
        # SB/BB: a régua do ISO vs limpers usa a range de open do CO (sólida, mais APERTADA que o
        # BTN). O BTN deixava TRASH isolar (K6o/Q8o) — Eduardo 23/11 pediu apertar. (P/ apertar mais:
        # 'HJ'/'UTG'.) Demais posições usam a PRÓPRIA range de open.
        ref = 'CO' if position in ('SB', 'BB') else position
        # Régua = o range de ABERTURA AGRESSIVA da posição de referência. DEEP (>=~15bb)
        # é `open_raise`; no regime de PUSH/FOLD curto (<~15bb) NÃO existe open_raise, só
        # `open_shove` (ação all_in). Consultar SÓ open_raise cega o curto -> _iso_worthy
        # devolvia False p/ TODA mão curta -> o upgrade do passivo nunca disparava e KQs/
        # TT/99/AQs LIMPAVAM a 12bb (bug 24/11, 358 leaks medidos). Agora soma a freq
        # agressiva (raise+all_in+shove) de open_raise E open_shove -> a mesma régua Nash
        # vale nos dois regimes, sem inventar range (o nó de shove já separa valor×lixo:
        # AQo/KQs/TT shove_freq=1, 72o/K6o/Q8o=0).
        if hand not in self.hands:
            return not strict
        i = self.hands.index(hand)

        # SPREAD: os nós ICM/PKO-ICM são gravados com spread 'iguais' (ou curtos_*), NÃO
        # None (convenção do advise, :609). Buscar só None cegava TODO modo ICM/PKO-ICM
        # (o nó nunca casava) -> _iso_worthy=False -> KQs/AJs limpando a 20-30bb em
        # bolha/FT (bug 24/11). Tenta a grade do modo ('iguais' em ICM) e None.
        _spreads = (['iguais', None] if mode in ('icm', 'pko_icm') else [None, 'iguais'])

        # BUCKETS candidatos: o exato primeiro, depois por proximidade (prefere o maior em
        # empate) — espelha o borrow do advise. Sem isso, modos com grade esparsa (PKO topa
        # em 25bb) falham a régua no bucket emprestado (ex.: 20bb PKO -> limp, bug 24/11).
        _buckets = [bucket] + sorted((b for b in self.STACK_BUCKETS if b != bucket),
                                     key=lambda b: (abs(b - (bucket or 0)), -b))

        def _node(spot, hero_ref):
            for b in _buckets:
                for sp in _spreads:
                    n = self._index.get((mode, tf, stage, players, b, spot, hero_ref, (), sp))
                    if n is not None:
                        return n
            return None

        def _agg_freq(hero_ref):
            """(nó_visto, soma_da_freq_agressiva) p/ a posição de referência. Usa o nó de
            RAISE (deep) se existir; só cai no de SHOVE (curto) quando não há open_raise —
            nunca mistura uma range de jam curta numa decisão deep."""
            n = _node('open_raise', hero_ref) or _node('open_shove', hero_ref)
            if n is None:
                return False, 0.0
            if i in (n.get('outOfRange') or []):
                return True, 0.0
            agg = 0.0
            for act in ('raise', 'all_in', 'shove'):
                fr = n['freq'].get(act) or []
                if i < len(fr):
                    agg += fr[i]
            return True, agg

        seen, agg = _agg_freq(ref)
        if not seen:
            seen, agg = _agg_freq('UTG')
        if not seen:
            # Sem nó p/ confirmar: o DEFAULT (não-estrito) é PERMISSIVO (True) — usado pelo CAP
            # (raise->fold) p/ não foldar demais. Mas o UPGRADE passivo->iso usa strict=True: na
            # DÚVIDA NÃO sobe trash pra raise (bug 23/11: BB pegava K6o/J2o "pra punir" limper).
            return not strict
        return agg > 0

    # Famílias de árvore (Clone 0.5) que o classificador ÚNICO pode casar ao vivo.
    _TREE_LIVE_SCENARIOS = frozenset({'vs_3bet', 'vs_4bet_or_more', 'open_with_callers', 'limped'})

    def _tree_from_reading(self, table_state, hero_cards, positions, hero, kwargs):
        """Consulta a árvore de referência a partir da leitura ao vivo, pelo mesmo
        classificador (strategy.scenarios). Devolve o conselho de ESTUDO (nunca
        executável) ou None (sem árvore -> roteamento normal). Shove -> facing_all_in
        True, então a árvore NÃO-terminal não é usada num all-in."""
        if not getattr(self._trees(), 'records', None):
            return None
        try:
            c = classify_scenario(from_table_state(table_state))
        except Exception:                                # noqa: BLE001 — leitura ruim -> fluxo normal
            return None
        scen = c.get('scenario')
        if scen not in self._TREE_LIVE_SCENARIOS or c.get('hero_position') is None:
            return None
        top = max(c['raise_levels']) if c.get('raise_levels') else 0.0
        facing_all_in = bool(c.get('aggressor')) and _opener_is_shove(table_state, c['aggressor'], top)
        stack_bb = hero.get('stack_bb')
        return self._tree_consult(
            hero_cards=hero_cards, scenario=scen, hero_position=c['hero_position'],
            aggressor=c.get('aggressor'), limpers=c.get('limpers') or (),
            callers=c.get('callers') or (), mode=kwargs.get('mode', 'chip_ev'),
            stage=kwargs.get('stage', 'mid'), stack_bb=stack_bb,
            effective_stack_bb=stack_bb, to_beat=top or None,
            to_call=(table_state.get('to_call') or {}).get('to_call_bb'),
            facing_all_in=facing_all_in, tournament_profile=kwargs.get('tournament_profile'),
            reference_tree_study=kwargs.get('reference_tree_study', False))

    # Abstenções de PERCEPÇÃO (leitura falhou): o fallback não inventa ação em cima de
    # leitura ruim -> fica ABSTAIN e o operador joga o seguro (anti-freeze). As demais
    # (COBERTURA) NUNCA abstêm: viram ação pela teoria mais próxima (Eduardo 19/11).
    _PERCEPTION_ABSTAINS = frozenset({
        'HERO_POSITION_UNKNOWN', 'HERO_CARDS_UNKNOWN', 'STACK_UNKNOWN'})

    def advise_from_reading(self, table_state, hero_cards, **kwargs):
        """LEI "NUNCA ABSTÉM" (Eduardo 19/11): nunca devolve ABSTAIN por falta de
        cobertura. Roda o núcleo; se abstiver por COBERTURA, tapa com a teoria mais
        próxima (tier de mão: push/fold curto, open/call fundo) e FLAGGA o gap
        (caveats GAP_COBERTURA_APROX/APONTAR_PARA_SOLVER + `gap_flag`) p/ cobertura real
        posterior com solver. Só ABSTÉM em falha de PERCEPÇÃO (leitura)."""
        table_state = self._derive_to_call(table_state)   # deriva to_call dos bets se OCR não leu
        r = self._advise_from_reading_core(table_state, hero_cards, **kwargs)
        # A guarda interina F60/H01 é uma abstenção de POLÍTICA (premium NÃO larga deep
        # vs 3bet sem 4bet-valor): NÃO re-preencher com a teoria mais próxima (o fallback
        # premium-protect a viraria `call` auto-executável -> derrotaria a guarda). Fica
        # ABSTAIN -> plan_action não clica -> Eduardo adjudica. Alinha com os abstains de
        # PERCEPÇÃO, que também não são preenchidos.
        if (isinstance(r, dict) and r.get('status') == 'ABSTAIN'
                and r.get('reason') not in self._PERCEPTION_ABSTAINS
                and r.get('reason') != VS3BET_PREMIUM_FOLD_GUARD_H01):
            try:
                fb = self._never_abstain_fallback(table_state, hero_cards, r)
            except Exception:                       # noqa: BLE001 — fallback nunca quebra
                fb = None
            if isinstance(fb, dict):
                # F71 — ROTA DE FALLBACK (F60.1): o fallback por TIER (premium call, resto
                # fold) serve `vs_3bet` deep quando não há nó validado (chip_ev 60/80bb,
                # pko_icm 40-80bb etc.) -> FOLDA toda a faixa de continuação não-premium que
                # uma árvore correta CONTINUARIA. Mesma guarda da ROTA 1: se a referência
                # 4bet-valor (borrow) continua a mão e o fallback clicaria FOLD -> ABSTAIN
                # (artefato F52). Fold legítimo (referência também folda) é mantido.
                try:
                    _sp = infer_live_spot(table_state)
                    _hs = ((table_state.get('seats') or {}).get('hero') or {}).get('stack_bb')
                    _g = self._vs3bet_f52_guard(
                        fb, _sp, _hs, hero_cards, table_state.get('positions') or {},
                        kwargs.get('mode', 'chip_ev'))
                    if _g is not None:
                        return _g
                except Exception:                   # noqa: BLE001 — guarda nunca quebra o fallback
                    pass
                return fb
        return r

    @staticmethod
    def _derive_to_call(table_state):
        """Se o OCR NÃO leu o to_call (None) mas há bets por assento, deriva
        to_call = max(0, maior aposta do vilão - aposta do hero). Evita o `to_call=0.0`
        enganoso num spot facing-a-bet (pot-odds / call-off errados = "acha que é de graça").
        Só age quando None (não sobrescreve leitura real); marca derived=True p/ auditoria."""
        tc = (table_state.get('to_call') or {}).get('to_call_bb')
        if tc is not None:
            return table_state
        bets = table_state.get('bets') or []
        vals = [b.get('bet_bb') for b in bets if isinstance(b.get('bet_bb'), (int, float))]
        if not vals:
            return table_state
        maxbet = max(vals)
        herobet = next((b.get('bet_bb') for b in bets
                        if b.get('seat') == 'hero' and isinstance(b.get('bet_bb'), (int, float))), 0.0)
        derived = max(0.0, round(maxbet - herobet, 2))
        new = dict(table_state)
        new['to_call'] = dict(table_state.get('to_call') or {}, to_call_bb=derived, derived=True)
        return new

    @staticmethod
    def _resolve_fallback_spot(prev, table_state):
        """Resolução de spot em 3 camadas (Muse, 05/12) do abstain REAL recebido pelo fallback.
        Confirmado por captura ao vivo: o abstain NÃO carrega 'spot' top-level. O spot real vem de:
          1) prev['context']['spot'] (abstain de nó — ex. vs_3bet traz context.spot='vs_3bet');
          2) prev['context']['shove_spot']=='3bet_shove' -> 'vs_3bet' (abstain do call-off);
          3) infer_live_spot(table_state)['spot'] (rede de segurança — recomputa do estado).
        vs_4bet_or_more é identificado pelo REASON ('MULTIWAY_OR_4BET_NOT_COVERED'), não por spot.
        READ-ONLY: só rotula (usado no caveat); não decide ação."""
        ctx = prev.get('context') if isinstance(prev.get('context'), dict) else {}
        if ctx.get('spot'):
            return ctx['spot']
        if ctx.get('shove_spot') == '3bet_shove':
            return 'vs_3bet'
        try:
            return (infer_live_spot(table_state) or {}).get('spot')
        except Exception:                               # noqa: BLE001 — rótulo nunca quebra
            return None

    def _never_abstain_fallback(self, table_state, hero_cards, prev):
        """Ação pela TEORIA MAIS PRÓXIMA p/ um abstém de cobertura. Sempre devolve uma
        decisão (nunca None). Flagga o gap p/ cobertura real posterior."""
        positions = table_state.get('positions') or {}
        hero_pos = positions.get('hero')
        hero = table_state.get('seats', {}).get('hero', {})
        stack = hero.get('stack_bb')
        to_call = (table_state.get('to_call') or {}).get('to_call_bb') or 0.0
        bets = [b.get('bet_bb') for b in (table_state.get('bets') or [])
                if isinstance(b.get('bet_bb'), (int, float))]
        facing = any(b and b > 1.5 for b in bets) or (isinstance(to_call, (int, float)) and to_call > 1.0)
        tier = _hand_tier(hero_cards)
        short = isinstance(stack, (int, float)) and stack <= SHOVE_ZONE_MAX_BB
        allin = bool(prev.get('allin') or (facing and any(b and b >= (stack or 1e9) - 1e-6 for b in bets)))
        _protect_fold = False
        if facing:
            if tier == 'premium':
                # P4 (05/12, Opção A) — fallback HAND-AWARE (mesmo núcleo do P0.3). O 'call' cego de
                # premium por TIER deixava o NÃO-núcleo (TT/JJ) flatar reraise grande deep sem nó e
                # EXECUTAR via carve-out `_is_premium_cards` da Suprema (resíduo da classe do TT).
                # Núcleo {AA,KK,QQ,AKs,AKo} segue IGUAL (all_in short/allin; senão flat = valor). Premium
                # NÃO-núcleo: all_in short/allin; flata só aposta PEQUENA (to_call<=3 = min-raise/limp-
                # reraise, barato); reraise grande deep -> FOLDA (piso seguro, fecha o resíduo). NÃO toca
                # commit_authority/_is_premium_cards; só rebaixa p/ fold (NUNCA amplia execução).
                # (05/12 — item 1 SPOT-GATING REVERTIDO: a 1ª versão resolvia o spot por
                # prev['spot'] top-level, que NÃO existe no abstain real -> reexporia TT/JJ em
                # vs_open sem nó. Volta à proteção P4 completa até a reespecificação da Camille.)
                if short or allin:
                    rec = 'all_in'
                else:
                    try:
                        _nuc = hand_key(hero_cards) in {'AA', 'KK', 'QQ', 'AKs', 'AKo'}
                    except Blocked:
                        _nuc = False
                    if _nuc or (isinstance(to_call, (int, float)) and to_call <= 3.0):
                        rec = 'call'
                    else:
                        rec = 'fold'
                        _protect_fold = True
            elif tier == 'strong' and not short and isinstance(to_call, (int, float)) and to_call <= 3.0:
                rec = 'call'
            else:
                rec = 'fold'
        else:                                        # sem aposta p/ pagar (first-in-ish)
            if tier in ('premium', 'strong'):
                rec = 'all_in' if short else 'raise'
            elif tier == 'playable' and not short:
                rec = 'raise'
            elif hero_pos == 'BB':
                rec = 'check'                        # BB de graça -> check, nunca fold
            else:
                rec = 'fold'
        reason = prev.get('reason') or 'UNKNOWN'
        out = dict(status='ADVICE', recommended=rec, validated=False,
                   execution_allowed=False, exploratory=True,
                   mix=[{'action': rec, 'frequency': 1.0}],
                   spot=prev.get('spot'),
                   caveats=['GAP_COBERTURA_APROX', 'GAP_APROX_%s' % reason,
                            'NEAREST_THEORY_HAND_TIER_%s' % tier.upper(),
                            'APONTAR_PARA_SOLVER'],
                   gap_flag=dict(reason=reason, spot=prev.get('spot'),
                                 hero_pos=hero_pos, stack_bb=stack, tier=tier, facing=facing))
        if _protect_fold:
            # Híbrido Muse (05/12, ponto 2 — CAVEAT específico, APROVADO): registra o fold de
            # proteção do premium não-núcleo e o spot corrigido via resolução em 3 camadas
            # (vs_4bet pelo reason). Auditoria do resíduo da classe do TT. NÃO altera ação,
            # sizing nem autorização de execução (só anexa caveats/flags).
            _spot_lbl = ('vs_4bet_or_more' if reason == 'MULTIWAY_OR_4BET_NOT_COVERED'
                         else (self._resolve_fallback_spot(prev, table_state) or reason))
            out['caveats'].extend(['FALLBACK_PREMIUM_PROTECT_FOLD',
                                   'PROTECT_FOLD_SPOT_%s' % _spot_lbl])
            out['gap_flag']['protect_fold'] = True
            out['gap_flag']['resolved_spot'] = _spot_lbl
        if rec == 'all_in' and isinstance(stack, (int, float)):
            out['sizing'] = dict(size_bb=round(stack, 1), basis='nearest-theory shove', heuristic=True)
        _log_gap(out['gap_flag'])
        return out

    def _commit_band_vs3bet_cover(self, hero_cards, stk, hero_position):
        """Híbrido Muse (05/12, ponto 3-A) — COBERTURA do commit-band 21-25bb de `vs_3bet`
        quando o `advise_call_off` ABSTÉM (equity/range/pot-odds indisponíveis). Evita que o
        abstain vaze para o fallback genérico (onde o núcleo viraria flat passivo por caminho
        genérico e o não-núcleo poderia escapar do fold). Resolve pela MESMA regra tight
        hand-aware já existente: núcleo {AA,KK,QQ,AKs,AKo} MANTÉM a ação atual (flat do 3bet —
        a Opção 3-B de 4bet-jam em 21-25bb NÃO foi autorizada); todo o resto FOLDA (piso
        seguro). SEM range/size novo. execution_allowed=False -> NÃO amplia execução (idêntico
        ao que o fallback genérico já entregava para o núcleo nesta banda)."""
        try:
            _h = hand_key(hero_cards)
        except Blocked:
            _h = None
        rec = 'call' if _h in ('AA', 'KK', 'QQ', 'AKs', 'AKo') else 'fold'
        out = dict(status='ADVICE', recommended=rec, validated=False,
                   execution_allowed=False, exploratory=True,
                   mix=[{'action': rec, 'frequency': 1.0}],
                   spot='vs_3bet', hero_position=hero_position,
                   hero_cards=list(hero_cards), stack_bb=stk,
                   caveats=['COLD_3BET_COMMIT_BAND_21_25', 'GAP_COBERTURA_APROX',
                            'APONTAR_PARA_SOLVER'])
        if rec == 'call':
            out['safety_premium'] = True
        return out

    def _vs3bet_reference_action(self, hero_cards, hero_position, vs, mode, stack_bb):
        """(argmax, bucket) da árvore de REFERÊNCIA 4bet-valor de `vs_3bet` (nó com ação
        `four_bet`/`raise`, val=False) p/ o contexto, no bucket MAIS PRÓXIMO (a referência
        mora a 100bb -> borrow deep). Usada SÓ como oráculo (a F71 não executa a ação dela).
        READ-ONLY sobre o pack. Retornos: (None, None) sem referência; (None, bucket) com nó
        mas a mão fora do índice; (acao, bucket) caso normal."""
        table_format = 'pko' if mode in ('pko', 'pko_icm') else 'regular'
        try:
            hand = hand_key(hero_cards)
        except Blocked:
            return None, None
        vs = tuple(vs or ())
        best = None
        for n in self.nodes:
            if n.get('spot') != 'vs_3bet' or n.get('hero') != hero_position:
                continue
            c = n['context']
            if c['mode'] != mode or c['format'] != table_format \
                    or tuple(n.get('vs') or ()) != vs:
                continue
            acts = n.get('actions') or list((n.get('freq') or {}).keys())
            if 'four_bet' not in acts and 'raise' not in acts:
                continue
            # bucket mais próximo; desempate prefere spread=None (o nó vivo sem spread).
            score = (-abs(c['stack'] - (stack_bb or 0)), 1 if c.get('spread') is None else 0)
            if best is None or score > best[0]:
                best = (score, n, acts)
        if best is None:
            return None, None
        _, node, acts = best
        fr = node.get('freq') or {}
        hands = node.get('hands') or self.hands
        try:
            i = hands.index(hand)
        except ValueError:
            return None, node['context']['stack']
        dist = {a: fr[a][i] for a in acts
                if a in fr and isinstance(fr[a], list) and i < len(fr[a])}
        if not dist or sum(dist.values()) <= 0:
            return None, node['context']['stack']
        return max(dist, key=dist.get), node['context']['stack']

    def _vs3bet_f52_guard(self, result, spot, stk, hero_cards, positions, mode):
        """F71 — generaliza a guarda interina F60/H01 para TODA a faixa de continuação.

        Converte um FOLD clicável (ADVICE) de `vs_3bet` deep (3bet NÃO-all-in, stack >= piso)
        em ABSTAIN quando a árvore de REFERÊNCIA 4bet-valor (borrow) CONTINUA a mão
        (four_bet/raise/call) — i.e., o fold é ARTEFATO do nó servido sem 4bet-valor (F52).
        MANTÉM o fold quando a referência também FOLDA (fold legítimo — ex.: ATo/KQo deep, que
        a própria referência larga) ou quando não há referência. NUNCA executa a ação da
        referência (commit não-validado = buraco). reason=H01 (compat F60 / não re-preenche no
        wrapper); caveat extra distingue premium (H01) de continuação (F71). Retorna o ABSTAIN,
        ou None (sem mudança). Alcance idêntico à H01, só a MEMBERSHIP alarga (5 premiums ->
        qualquer mão que a referência continua)."""
        if not (isinstance(result, dict) and result.get('status') == 'ADVICE'
                and result.get('recommended') == 'fold'
                and isinstance(spot, dict) and spot.get('spot') == 'vs_3bet'
                and not spot.get('allin')
                and isinstance(stk, (int, float))
                and stk >= VS3BET_PREMIUM_FOLD_GUARD_MIN_BB):
            return None
        ref_act, ref_stk = self._vs3bet_reference_action(
            hero_cards, positions.get('hero'), (spot.get('opener'),), mode, stk)
        if ref_act not in ('four_bet', 'raise', 'call'):
            return None   # sem referência, ou referência também FOLDA -> fold legítimo
        try:
            _h = hand_key(hero_cards)
        except Blocked:
            _h = None
        _premium = _h in VS3BET_PREMIUM_FOLD_GUARD
        cav = ['VS3BET_PREMIUM_FOLD_GUARD_H01',
               'PREMIUM_NAO_LARGA_DEEP_VS_3BET_SEM_4BET_VALOR' if _premium
               else VS3BET_F52_CONTINUATION_GUARD,
               'REF_CONTINUA_%s' % ref_act, 'AGUARDA_ADJUDICACAO_EDUARDO_F52']
        return self._abstain(
            VS3BET_PREMIUM_FOLD_GUARD_H01, hand=_h, hero_position=positions.get('hero'),
            hero_cards=list(hero_cards), stack_bb=stk, spot='vs_3bet',
            pack_recommended='fold', reference_action=ref_act, reference_bucket=ref_stk,
            caveats=cav)

    def _cap_deep_vs_open_jam(self, result, hero_cards, effective_stack, to_call,
                              *, force_fold=False, tag=None):
        """Rebaixa uma resposta de vs_open ruim (SIZE-BLIND / short emprestado). `force_fold`=True -> FOLD
        direto (Leak A: trash/weak vs raise grande). Senão rebaixa um JAM deep marginal: premium->3bet
        (valor); defensável (strong/playable) vs open pequeno->call; resto->fold (Leak A3o). Heurístico/
        SHADOW (validated=False, execution_allowed=False): correção de REFERÊNCIA, não nó validado."""
        tier = _hand_tier(hero_cards)
        tc = to_call if isinstance(to_call, (int, float)) else 0.0
        if force_fold:
            rec = 'fold'
        elif tier == 'premium':
            rec = 'three_bet'
        elif tier in ('strong', 'playable') and tc <= 3.0:
            rec = 'call'
        else:
            rec = 'fold'
        out = dict(result)
        out['recommended'] = rec
        out['mix'] = [dict(action=rec, frequency=1.0)]
        out['validated'] = False
        out['execution_allowed'] = False
        if rec != 'all_in':
            out.pop('sizing', None)
        cavs = [c for c in (out.get('caveats') or []) if 'SHOVE' not in c.upper()]  # não é mais shove
        cavs.append(tag or ('DEEP_VS_OPEN_JAM_CAPPED_%gBB_TIER_%s'
                            % (round(effective_stack, 1), tier.upper())))
        out['caveats'] = cavs
        return out

    def _advise_from_reading_core(self, table_state, hero_cards, **kwargs):
        """Núcleo (antigo advise_from_reading). Pode devolver ABSTAIN; o wrapper
        público converte abstém de cobertura em ação."""
        positions = table_state.get('positions') or {}
        hero = table_state.get('seats', {}).get('hero', {})
        if 'hero' not in positions:
            return self._abstain('HERO_POSITION_UNKNOWN')
        # ÁRVORE DE REFERÊNCIA (Clone 0.5): consulta ANTES do roteamento normal, pelo
        # MESMO classificador único (strategy.scenarios). Fonte de ESTUDO/sombra
        # (validated=False/execution_allowed=False) p/ spots deep/multiway que o pack
        # não cobre. Se casar uma árvore, devolve o conselho dela; senão -> None e o
        # fluxo normal segue INALTERADO. Só aparece ao vivo o nó NÃO-study-only.
        tree_adv = self._tree_from_reading(table_state, hero_cards, positions, hero, kwargs)
        if tree_adv is not None:
            return tree_adv
        # `bounty_bb` (PKO) só serve ao call-off; tira do kwargs p/ não vazar nos nós
        # de range (self.advise não o aceita).
        bounty_bb = kwargs.pop('bounty_bb', None)
        spot = infer_live_spot(table_state)
        base = dict(hero_cards=hero_cards, hero_position=positions['hero'], stack_bb=hero.get('stack_bb'))
        # STACK EFETIVO (Eduardo 24/11): shove de stack grande vs um shortie só RISCA o efetivo (o
        # excedente volta) -> vs um vilão de 6bb a decisão é de 6bb. `seats` já traz só os ATIVOS
        # (não-foldados), então efetivo = min(hero, maior vilão ATIVO): num blind war vs BB curto dá
        # curto (shove); num open com fundões atrás dá = hero (raise normal). Só ENCURTA, nunca alarga.
        _seats = table_state.get('seats', {})
        _hs = hero.get('stack_bb')
        _villain_stacks = [v.get('stack_bb') for k, v in _seats.items()
                           if k != 'hero' and isinstance(v.get('stack_bb'), (int, float)) and v.get('stack_bb') > 0]
        _effective = (min(_hs, max(_villain_stacks))
                      if isinstance(_hs, (int, float)) and _villain_stacks else _hs)
        base['effective_stack_bb'] = _effective
        # PROFUNDIDADE EFETIVA ao enfrentar um SHOVE confirmado (Eduardo 03/12, leak do Q7s): quando o
        # vilão está ALL-IN (spot['allin']), a decisão tem a profundidade do TAMANHO DO SHOVE, não do
        # stack PROFUNDO do hero. O _effective acima (stack ATRÁS do vilão) dá ~0 num shove (ele já
        # empurrou tudo) -> inútil AQUI. O efetivo real do call-off = min(stack do hero, total que o
        # vilão comprometeu) = o MAIOR bet na mesa (o all-in), ou to_call + o que o hero já pôs. Isso
        # rebucketiza vs_3bet/vs_open_shove por ESSA profundidade: o nó flat DEEP deixa de casar (ABSTAIN)
        # -> cai no call-off por EQUITY (a ferramenta certa p/ all-in), em vez de FLATAR lixo (Q7s) com a
        # range de defesa deep. SÓ ENCURTA (facing-shove); fora do shove, _decision_stack == stack do hero.
        _shove_depth = None
        if spot.get('allin'):
            _bets_all = [b.get('bet_bb') for b in (table_state.get('bets') or [])
                         if isinstance(b.get('bet_bb'), (int, float))]
            _tc0 = (table_state.get('to_call') or {}).get('to_call_bb')
            _hero_in = next((b.get('bet_bb') for b in (table_state.get('bets') or [])
                             if b.get('seat') == 'hero' and isinstance(b.get('bet_bb'), (int, float))), 0.0)
            _shove_size = (max(_bets_all) if _bets_all
                           else ((_tc0 + (_hero_in or 0.0)) if isinstance(_tc0, (int, float)) else None))
            if isinstance(_shove_size, (int, float)) and _shove_size > 0 and isinstance(_hs, (int, float)):
                _shove_depth = min(_hs, _shove_size)
        _decision_stack = (_shove_depth if isinstance(_shove_depth, (int, float))
                           else hero.get('stack_bb'))
        # BLIND WAR / STEAL vs SHORTIE -> OPEN-SHOVE pelo EFETIVO (Eduardo 24/11): o hero ABRIRIA
        # (first-in), mas o EFETIVO está na zona de shove E é MENOR que o stack do hero (um vilão ATIVO
        # é o curto, ex. BB 6bb) -> a linha é OPEN ALL-IN pela range de push do bucket EFETIVO, NÃO
        # min-raise (min-raiar e depois pagar o jam do curto = pior; shove aplica fold-equity máxima e,
        # em PKO, caça o bounty). O range de open_shove por bucket já dá a largura certa (6bb ~any2;
        # 15bb mais tight). Se o hero TAMBÉM for curto (efetivo==hero), o fluxo de shove-zone por stack
        # do hero já resolve -> este bloco NÃO duplica (_effective < _hs).
        if (spot['spot'] == 'first_in' and isinstance(_effective, (int, float))
                and isinstance(_hs, (int, float)) and _effective < SHOVE_ZONE_MAX_BB
                and _effective < _hs - 0.5):
            _eff_base = dict(base, stack_bb=_effective)
            _eff_sh = self.advise(spot='open_shove', **_eff_base, **kwargs)
            if isinstance(_eff_sh, dict) and _eff_sh.get('status') == 'ADVICE':
                _eff_sh.setdefault('caveats', []).append('OPEN_SHOVE_STACK_EFETIVO_vs_SHORTIE')
                _eff_sh['effective_stack_bb'] = _effective
                return _eff_sh
        # For ICM/PKO-ICM, classify the table's stack spread from the read stacks
        # instead of always assuming equal stacks; keep the default when unset or
        # too few stacks read (infer_spread returns None).
        if kwargs.get('mode') in ('icm', 'pko_icm') and kwargs.get('spread') is None:
            seats = table_state.get('seats', {})
            spread = infer_spread({pos: seats.get(seat, {}).get('stack_bb')
                                   for seat, pos in positions.items()})
            if spread is not None:
                kwargs['spread'] = spread
        # SHOVE ZONE vs OPEN = 3BET-JAM (resteal/squeeze). Short stack enfrentando um
        # open: a linha é 3bet ALL-IN pela range validada `3bet_shove`, NÃO o 3bet/call
        # de stack fundo (que não tem nó curto -> abstinha, e com caller virava range HU
        # larga não-validada). Regra do Eduardo: short + open (+caller = squeeze) = 3bet
        # all-in. Tenta o nó de JAM ANTES; só casa com nó validado (buckets 12-25), senão
        # cai no fluxo vs_open normal (sub-12bb / fundo).
        # vs_open SEM caller: jam no shove zone (<20bb); 20bb+ usa o vs_open MISTO.
        # SQUEEZE (com caller): não há nó multiway validado, então o 3bet-JAM validado
        # vale em TODO o alcance do nó 3bet_shove (12-25bb), não só <20.
        _stk = hero.get('stack_bb')
        # EFETIVO manda a ZONA DE JAM (Eduardo 03/12, GAP #4): hero FUNDO enfrentando um opener CURTO
        # (efetivo curto) decide pela range de 3bet-JAM do EFETIVO — não flata/3beta deep (SPR mínimo +
        # sizing torto). `_effective = min(hero, max(vilões))`: em multiway com um fundão atrás, o max
        # mantém DEEP (NÃO jama contra caller fundo — proteção 24/11); só encurta quando TODOS atrás são
        # curtos. Hero curto: _effective == _stk (inalterado). (`_stk` segue hero-cêntrico nos gates abaixo.)
        _jam_stk = _effective if isinstance(_effective, (int, float)) else _stk
        _in_jam_zone = isinstance(_jam_stk, (int, float)) and (
            _jam_stk < SHOVE_ZONE_MAX_BB or (spot.get('callers') and _jam_stk <= 25))
        _short_vs_open = spot['spot'] == 'vs_open' and spot.get('opener') and _in_jam_zone
        # consulta o nó de JAM na profundidade EFETIVA (o stack profundo do hero não tem nó curto -> abstinha)
        _jam_base = (dict(base, stack_bb=_jam_stk)
                     if (_short_vs_open and isinstance(_jam_stk, (int, float))) else base)
        _jam = (self.advise(spot='3bet_shove', vs=(spot['opener'],), **_jam_base, **kwargs)
                if _short_vs_open else None)
        # Abaixo do menor bucket de 3bet_shove (12bb) não há nó. A range de JAM só
        # ALARGA com stack menor, então usar a range de 12bb num stack <12bb é
        # ESTRITAMENTE SEGURO (jama mais TIGHT que o ótimo, nunca jama demais). Dá
        # decisão validada em vez de abster. Flag honesto marca a aproximação.
        if (_short_vs_open and isinstance(_jam_stk, (int, float)) and _jam_stk < 12
                and not (isinstance(_jam, dict) and _jam.get('status') == 'ADVICE')):
            base12 = dict(base, stack_bb=12)
            _j12 = self.advise(spot='3bet_shove', vs=(spot['opener'],), **base12, **kwargs)
            if isinstance(_j12, dict) and _j12.get('status') == 'ADVICE':
                _j12.setdefault('caveats', []).append('JAM_CURTO_SUB12BB_RANGE12BB_TIGHTER_SAFE')
                _jam = _j12
        if isinstance(_jam, dict) and _jam.get('status') == 'ADVICE':
            if spot.get('callers'):
                _jam.setdefault('caveats', []).append('SQUEEZE_VIA_3BET_SHOVE_%dC' % spot['callers'])
            _jam.setdefault('caveats', []).append('AGGRESSOR_INFERRED_%s' % spot['opener'])
            result = _jam
        elif spot['spot'] in ('vs_open', 'vs_3bet', 'vs_open_shove'):
            # facing-SHOVE roteia pelo EFETIVO do shove (_decision_stack): num 3bet-shove curto vs hero
            # deep, o nó flat DEEP deixa de casar -> ABSTAIN -> call-off por equity (abaixo). Fora do
            # shove _decision_stack == stack do hero, então nada muda no fluxo deep normal.
            result = self.advise(spot=spot['spot'], vs=(spot['opener'],),
                                 **dict(base, stack_bb=_decision_stack), **kwargs)
            # SANIDADE vs_open (Eduardo 26/11): a range de vs_open é SIZE-BLIND (assume open ~2.5bb) e
            # empresta short-stack no deep -> dois leaks vistos ao vivo. Field under-blefa a FORÇA:
            if spot['spot'] == 'vs_open' and isinstance(result, dict):
                _rec = result.get('recommended')
                _tier = _hand_tier(hero_cards)
                _tc = (table_state.get('to_call') or {}).get('to_call_bb')
                _bets = [b.get('bet_bb') for b in (table_state.get('bets') or [])
                         if isinstance(b.get('bet_bb'), (int, float))]
                _opener_bet = max(_bets) if _bets else None
                # (A) RAISE GRANDE (acima de um open normal): NÃO defende size-blind. Trash/weak
                # (não-strong/premium) FOLDA — 96o BB vs raise 7x pagava (spew). Premium/strong seguem.
                # GATILHO ROBUSTO (Eduardo 30/11, Fase 0 borda E): a aposta é "grande" quando o opener_bet
                # lido > 3bb OU — quando bets[] NÃO foi lido — o to_call é claramente acima de um open
                # (>=4bb) OU uma fração ALTA do stack efetivo (>=40%, faixa logo abaixo do gatilho de
                # shove de 60% em _opener_is_shove). Fecha o flat de lixo vs aposta grande mesmo sem bets[].
                _big_bet = (
                    (isinstance(_opener_bet, (int, float)) and _opener_bet > 3.0)
                    or (isinstance(_tc, (int, float)) and _tc >= 4.0)
                    or (isinstance(_tc, (int, float)) and isinstance(_effective, (int, float))
                        and _effective > 0 and _tc >= 0.40 * _effective))
                if (_rec in ('call', 'all_in', 'jam', 'shove') and _tier not in ('premium', 'strong')
                        and _big_bet):
                    _bbtag = round(_opener_bet, 1) if isinstance(_opener_bet, (int, float)) \
                        else round(_tc if isinstance(_tc, (int, float)) else 0.0, 1)
                    result = self._cap_deep_vs_open_jam(
                        result, hero_cards, _effective, _tc, force_fold=True,
                        tag='VS_OPEN_RAISE_%gBB_FOLD_FRACO_FIELD_SUBBLEFA' % _bbtag)
                # (B) JAM DEEP marginal (efetivo >25): a 40/50bb jamar A3o é spew -> rebaixa (premium->
                # 3bet, defensável->call, resto->fold). vs BTN curto (efetivo<=25) o jam CONTINUA.
                elif (_rec in ('all_in', 'jam', 'shove')
                        and isinstance(_effective, (int, float)) and _effective > VS3BET_JAM_MAX_BB):
                    result = self._cap_deep_vs_open_jam(result, hero_cards, _effective, _tc)
            # Faltou o nó validado da decisão vs shove -> sintetiza o call-off por
            # equity vs o range Nash do vilão. vs_3bet: abri e levei re-shove num
            # stack curto (só há nó em 25bb); em 12-20bb um 3bet é efetivamente
            # shove. vs_open_shove: enfrento open-shove mais fundo que 15bb (sem nó).
            # O call-off (equity até o showdown) só vale para all-in COMPROVADO:
            # vs_open_shove já é um jam por construção; vs_3bet só se `allin`.
            # vs_3bet CURTO (<20bb): um 3bet nesse stack é efetivamente COMMIT -> a
            # continuação é 4bet-JAM, então sintetiza o call-off por equity mesmo sem
            # allin explícito (não há nó vs_3bet <20bb). Regra: short + 3bet = jam/fold.
            # Zona de COMMIT vs 3bet: até ~25bb um 3bet é efetivamente all-in -> a
            # continuação é 4bet-JAM/call-off. Inclusivo no limite (20bb EXATO caía na
            # fresta: `< 20` é falso) e cobre 20-25 (o nó validado vs_3bet só existe a
            # 25bb; em pko/icm sem esse nó o Henrique ABSTINHA = morria). Lei de cobertura.
            _vs3b_short = (spot['spot'] == 'vs_3bet'
                           and isinstance(_stk, (int, float)) and _stk <= VS3BET_JAM_MAX_BB)
            if (isinstance(result, dict) and result.get('status') == 'ABSTAIN'
                    and result.get('reason') == 'NO_VALIDATED_NODE_FOR_CONTEXT'
                    and (spot['spot'] == 'vs_open_shove'
                         or (spot['spot'] == 'vs_3bet' and (spot.get('allin') or _vs3b_short)))):
                shove_spot, villain_vs = (('3bet_shove', (positions['hero'],))
                                          if spot['spot'] == 'vs_3bet' else ('open_shove', ()))
                # PKO: escala o bounty base pelo bounty do vilão (alvo acumulado = caça
                # mais larga). bounties vêm da leitura por assento anexada em advise_table.
                bb_eff, bcav = scale_bounty_bb(bounty_bb, table_state.get('bounties'),
                                               spot['opener'], positions)
                # Exploit do HUD: stats do SHOVER (de state['hud'], via advise_table).
                hud = table_state.get('hud') or {}
                vseat = next((s for s, p in positions.items() if p == spot['opener']), None)
                _vh = hud.get(vseat) if (hud and vseat) else None
                # Só exploita com leitura CONFIÁVEL (confidence 'high').
                vstats = _vh['stats'] if (_vh and _vh.get('confidence') == 'high') else None
                co = self.advise_call_off(
                    hero_cards=hero_cards, hero_position=positions['hero'],
                    villain_position=spot['opener'], stack_bb=_decision_stack,
                    to_call_bb=(table_state.get('to_call') or {}).get('to_call_bb'),
                    pot_bb=(table_state.get('pot') or {}).get('pot_bb'),
                    mode=kwargs.get('mode', 'chip_ev'), stage=kwargs.get('stage', 'mid'),
                    shove_spot=shove_spot, villain_vs=villain_vs, bounty_bb=bb_eff,
                    villain_stats=vstats,
                    villain_stack_bb=((table_state.get('seats') or {}).get(vseat) or {}).get('stack_bb'),
                    callers=spot.get('callers') or 0,
                    table_stacks=[(s or {}).get('stack_bb')
                                  for s in (table_state.get('seats') or {}).values()
                                  if isinstance((s or {}).get('stack_bb'), (int, float))
                                  and (s or {}).get('stack_bb') > 0])
                # Híbrido Muse (05/12, ponto 3-A): o call-off ABSTEVE no commit-band 21-25bb de
                # vs_3bet -> NÃO vaza o abstain pro fallback genérico; cobre pela regra tight
                # hand-aware (núcleo mantém flat; resto folda). 3-B (jam 21-25bb) NÃO autorizada.
                if (isinstance(co, dict) and co.get('status') == 'ABSTAIN'
                        and spot['spot'] == 'vs_3bet'
                        and isinstance(_stk, (int, float))
                        and SHOVE_ZONE_MAX_BB < _stk <= VS3BET_JAM_MAX_BB):
                    return self._commit_band_vs3bet_cover(hero_cards, _stk, positions['hero'])
                if isinstance(co, dict):
                    if bcav:
                        co.setdefault('caveats', []).append(bcav)
                    co.setdefault('caveats', []).append('AGGRESSOR_INFERRED_%s' % spot['opener'])
                    # 4BET-JAM DO PREMIUM CURTO (Eduardo 24/11, "atacar os curtos primeiro"):
                    # abri, levei um 3bet que NÃO é all-in de verdade (o hero ainda pode
                    # raisar) num stack CURTO (<20bb) com mão PREMIUM, e o call-off manda
                    # CONTINUAR (call). Isso é COMMIT -> 4bet-JAMA (não cold-calla passivo
                    # OOP num SPR mínimo = o leak que o Eduardo viu). Regra já existente:
                    # short + 3bet = jam/fold. FOLD do call-off continua fold; se o vilão
                    # JÁ está all-in (spot['allin']) o `call` permanece (não dá p/ raisar).
                    # SHADOW (validated=False), como o próprio call-off.
                    if (shove_spot == '3bet_shove' and not spot.get('allin')
                            and co.get('recommended') == 'call'
                            and isinstance(_stk, (int, float)) and _stk < SHOVE_ZONE_MAX_BB
                            and _hand_tier(hero_cards) == 'premium'):
                        co['recommended'] = 'all_in'
                        co['mix'] = [dict(action='all_in', frequency=1.0)]
                        co['sizing'] = dict(size_bb=round(_stk, 1), heuristic=True,
                                            basis='4bet-jam premium curto vs 3bet (commit)')
                        co.setdefault('caveats', []).append('PREMIUM_SHORT_4BET_JAM_VS_3BET')
                    return co
            # PKO — BOUNTY ALARGA O FOLD (Eduardo 24/11, auto-caça): o nó chip-EV mandou FOLD, mas há
            # um alvo BOUNTIADO que o hero COBRE -> o DROP EQUITY do bounty pode tornar o call +EV. Roda
            # o call-off COM bounty; se virar CALL, ALARGA fold->call (SHADOW). O call-off já exige que
            # o hero cubra (table_stacks/villain_stack) e computa equity vs o range de shove -> sem
            # bounty foldaria; é o bounty que vira. Só vs_open_shove (jam comprovado).
            if (isinstance(result, dict) and result.get('recommended') == 'fold'
                    and spot['spot'] == 'vs_open_shove'
                    and kwargs.get('mode') in ('pko', 'pko_icm') and table_state.get('bounties')):
                bb_eff, bcav = scale_bounty_bb(bounty_bb, table_state.get('bounties'),
                                               spot['opener'], positions)
                if isinstance(bb_eff, (int, float)) and bb_eff > 0:
                    vseat = next((s for s, p in positions.items() if p == spot['opener']), None)
                    co = self.advise_call_off(
                        hero_cards=hero_cards, hero_position=positions['hero'],
                        villain_position=spot['opener'], stack_bb=hero.get('stack_bb'),
                        to_call_bb=(table_state.get('to_call') or {}).get('to_call_bb'),
                        pot_bb=(table_state.get('pot') or {}).get('pot_bb'),
                        mode=kwargs.get('mode', 'chip_ev'), stage=kwargs.get('stage', 'mid'),
                        shove_spot='open_shove', villain_vs=(), bounty_bb=bb_eff,
                        villain_stack_bb=((table_state.get('seats') or {}).get(vseat) or {}).get('stack_bb'),
                        callers=spot.get('callers') or 0,
                        table_stacks=[(s or {}).get('stack_bb')
                                      for s in (table_state.get('seats') or {}).values()
                                      if isinstance((s or {}).get('stack_bb'), (int, float))
                                      and (s or {}).get('stack_bb') > 0])
                    if isinstance(co, dict) and co.get('recommended') == 'call':
                        co.setdefault('caveats', []).append('BOUNTY_ALARGA_CALL_SHOVE')
                        if bcav:
                            co.setdefault('caveats', []).append(bcav)
                        co.setdefault('caveats', []).append('AGGRESSOR_INFERRED_%s' % spot['opener'])
                        return co
            if isinstance(result, dict):
                result.setdefault('caveats', []).append('AGGRESSOR_INFERRED_%s' % spot['opener'])
                if spot.get('callers'):
                    # vs_open is heads-up vs the opener; with callers the pot is
                    # multiway and the pack has NO multiway node, so a HU range aqui é
                    # LARGA demais (leak executável). A4/A5: marca como NÃO-validado +
                    # multiway_approx -> o operador NÃO auto-executa a range HU (vira
                    # estudo/seguro; premium segue protegido pela blindagem). Direção
                    # correta multiway = mais apertado. Sem inventar range multiway.
                    result.setdefault('caveats', []).append('MULTIWAY_%d_CALLERS_APPROX_VS_OPEN' % spot['callers'])
                    # F51 (ponto 1, gêmeo do #54 para shove <=15bb COM nó HU validado):
                    # um call-off vs open-shove a partir de um nó HEADS-UP, com overcaller
                    # no meio, é "sem nó multiway validado" -> cobre SÓ premium. Mão não-
                    # premium que o nó HU mandava PAGAR vira FOLD (nunca call-off largo
                    # multiway). Premium (QQ+/AK) segue. Só o call-off (call); squeeze de
                    # valor (abaixo) é outra classe e não entra aqui.
                    if (spot['spot'] == 'vs_open_shove'
                            and result.get('status') == 'ADVICE'
                            and result.get('recommended') == 'call'):
                        try:
                            _h = hand_key(hero_cards)
                        except Blocked:
                            _h = None
                        if _h not in self.MULTIWAY_COVER:
                            result['recommended'] = 'fold'
                            result['mix'] = [dict(action='fold', frequency=1.0)]
                            result['validated'] = False
                            result['execution_allowed'] = False
                            result['multiway_approx'] = True
                            result.setdefault('caveats', []).append(
                                'MULTIWAY_CALLOFF_PREMIUM_ONLY_NONPREMIUM_FOLD')
                    if result.get('status') == 'ADVICE':
                        # Squeeze multiway deep (sem nó próprio): a range HU é larga demais
                        # p/ blefar, MAS o VALOR PURO (raise com freq ~1.0) squeeze com
                        # segurança. Mantém só o valor puro como validado; mistos/blefes
                        # viram piso seguro (não auto-executa). Assim premium NUNCA larga
                        # (sem fold de AA no squeeze) e não se blefa-squeeze multiway.
                        _rec = result.get('recommended')
                        _freq = 0.0
                        for _it in (result.get('mix') or []):
                            if isinstance(_it, dict) and _it.get('action') == _rec:
                                _freq = float(_it.get('frequency') or 0.0)
                                break
                        _aggr = _rec in ('three_bet', 'raise', 'all_in', 'bet', 'four_bet')
                        if _aggr and _freq >= 0.9:
                            result.setdefault('caveats', []).append('SQUEEZE_VALOR_PURO')
                        else:
                            result['validated'] = False
                            result['multiway_approx'] = True
        elif spot['spot'] == 'first_in':
            import sizing
            # O nó vs_limp do pack é BB vs limp do SB (batalha de blinds). Só roteia
            # nesse caso HU: hero no BB, SB completou (~1bb) e NENHUM limper fora do
            # blind. Limps de outras posições não têm nó validado -> first_in (iso
            # aproximado), e não o nó SB×BB errado.
            # BB enfrentando limp. DEEP: só o SB-limp HU puro usa o nó vs_limp (como
            # antes — limp de outra posição deep segue first_in/iso). ZONA DE SHOVE
            # (<20bb): QUALQUER limp (SB ou outra posição) usa a range vs_limp (nó BB-vs-
            # limp, vs=(), independe de quem limpou) — senão caía em open_shove|BB
            # (inexistente, o BB nunca "abre") e ABSTINHA. Eduardo 19/11: cobrir o
            # CONTEXTO da zona de shove (qualquer mão/limp no BB tem decisão).
            _sb_hu_limp = _sb_limped(table_state) and sizing.count_limpers(table_state) == 0
            # EFETIVO no blind war (Eduardo 03/12, GAP #5): o REGIME (SHORT=push vs DEEP=iso/check) é
            # pela profundidade EFETIVA min(BB, limper), não só pelo stack do BB. BB fundo (35bb) vs SB-
            # limp CURTO (6bb) = decisão de 6bb (range de push), NÃO blind war deep (check/iso). Espelha
            # o lado SB (open-shove pelo efetivo vs shortie). _effective = min(hero, maior vilão ATIVO).
            _eff_bw = _effective if isinstance(_effective, (int, float)) else base.get('stack_bb')
            _short = isinstance(_eff_bw, (int, float)) and _eff_bw < SHOVE_ZONE_MAX_BB
            # Quando o LIMPER é o curto (efetivo < stack do BB), consulta a range vs_limp na profundidade
            # EFETIVA; senão usaria a range DEEP do stack do BB e pularia o override deep -> regime errado.
            _bw_stack = (_eff_bw if (_short and isinstance(_eff_bw, (int, float))
                                     and _eff_bw < (base.get('stack_bb') or 1e9)) else base.get('stack_bb'))
            _short_any_limp = _short and (_sb_limped(table_state) or sizing.count_limpers(table_state) >= 1)
            if base['hero_position'] == 'BB' and (_sb_hu_limp or _short_any_limp):
                result = self.advise(spot='vs_limp', vs=(), **dict(base, stack_bb=_bw_stack), **kwargs)
                _rr = result if isinstance(result, dict) else {}
                # vs_limp só tem nó em 25bb. A batalha BB vs limp do SB é estável o
                # suficiente p/ usar a range de 25bb em QUALQUER stack (aproximacao
                # rotulada) sempre que o stack real não deu decisao validada (abstém OU
                # borra não-validado) -> sempre uma decisao (iso/check/fold), nunca buraco.
                if _rr.get('status') != 'ADVICE' or _rr.get('validated') is not True:
                    r25 = self.advise(spot='vs_limp', vs=(), **dict(base, stack_bb=25), **kwargs)
                    if isinstance(r25, dict) and r25.get('status') in ('ADVICE', 'OUT_OF_RANGE'):
                        r25.setdefault('caveats', []).append('VS_LIMP_RANGE25BB_APROX')
                        result = r25
                    elif _rr.get('status') != 'ABSTAIN':
                        pass                              # mantém o borrow (já é uma decisao)
                    else:
                        result = self.advise_first_in(**base, **kwargs)
                elif isinstance(result, dict):
                    result.setdefault('caveats', []).append('VS_LIMP_SB_BLIND_BATTLE')
                # DEEP (>=20bb) no blind war BB vs limp: shove é SÓ <20bb. all_in aqui = REGIME
                # ERRADO (empresta a range curta de 25bb -> vira jam de 40bb com K6o). E o ATAQUE
                # usa régua SÓLIDA (CO via _iso_worthy), não a range larga do blind-battle:
                # worthy -> raise (sizing.recommend_size dá 3X/4X); senão CHECK de graça (é o BB).
                # Eduardo 23/11: apertar o blind war + matar o jam deep.
                if (not _short and isinstance(result, dict)
                        and result.get('recommended') in ('all_in', 'raise')):
                    # Régua TIGHT de iso (Eduardo 26/11, reafirmada 27/11): só blocker premium +
                    # jogabilidade multiway (_is_iso_hand) isola sobre o limp; o resto (lixo offsuit
                    # Q2o/63o/A7o) CHECA de graça no BB. Antes o gate era _iso_worthy (range de open
                    # do CO), largo o bastante p/ deixar lixo subir p/ raise/all_in sobre o limp
                    # (log real: Q2o all-in, 63o/A7o raise). _is_iso_hand mantém A5s/KQs/99/AQo
                    # isolando e derruba o lixo em check — "agressivo != spew".
                    if _is_iso_hand(hero_cards):
                        # Isolar o complete do SB = 1 limper (count_limpers exclui blinds) -> 3X
                        # pela regra do Eduardo (1 limper=3X). Vale p/ all_in->raise e raise->raise.
                        result['recommended'] = 'raise'
                        result['sizing'] = sizing.recommend_size(
                            'raise', hero_stack_bb=base.get('stack_bb'), limpers=1)
                        result.setdefault('caveats', []).append('BLIND_WAR_DEEP_ISO_SOLIDO')
                    else:
                        result['recommended'] = 'check'
                        result['sizing'] = dict(action='check', size_bb=0.0, basis='check', heuristic=False)
                        result.setdefault('caveats', []).append('BLIND_WAR_DEEP_TRASH_CHECK')
                    result['status'] = 'ADVICE'
            else:
                result = self.advise_first_in(**base, **kwargs)
        elif spot['spot'] == 'threebet_cold':
            # Enfrenta open + 3bet COLD, sem nó validado. ZONA DE SHOVE = jam/fold
            # TIGHT-SAFE (QQ+/AK): se o 3bet é all-in -> CALL-off (premium paga); senão
            # 4bet-JAM; resto FOLD. Decisão conservadora de ICM, nunca abstém no short
            # (Eduardo 19/11: cobrir o contexto). DEEP: regra tight HAND-AWARE (abaixo).
            if isinstance(_stk, (int, float)) and _stk < SHOVE_ZONE_MAX_BB:
                try:
                    hand = hand_key(hero_cards)
                except Blocked as exc:
                    return self._abstain(str(exc))
                _jam = hand in {'AA', 'KK', 'QQ', 'AKs', 'AKo'}
                if _jam and spot.get('allin'):
                    rec, flags = 'call', dict(safety_premium=True)      # call-off vs shove
                elif _jam:
                    rec, flags = 'all_in', dict(safety_premium_shove=True)  # 4bet-jam
                else:
                    rec, flags = 'fold', {}
                result = dict(status='ADVICE', recommended=rec, validated=False,
                              spot='threebet_cold', hero_position=base['hero_position'],
                              hand=hand, hero_cards=list(hero_cards), stack_bb=base.get('stack_bb'),
                              caveats=['COLD_3BET_PUSHFOLD_TIGHT_SAFE'], **flags)
            else:
                # P0.3 (05/12, desastre do TT): DEEP sem nó NÃO pode mais abster. O abstain caía
                # no _never_abstain_fallback, que RECOMENDA flat p/ premium (tier), e o carve-out
                # `_is_premium_cards` do commit_authority (suprema_state:802) EXECUTA esse flat ->
                # TT/JJ/AQ commitavam o cold-3bet OOP sem nó (os ~100bb de TT em PKO). Regra tight
                # HAND-AWARE (distingue AA de TT, o que o fallback por tier NÃO faz): só o NÚCLEO
                # premium {AA,KK,QQ,AKs,AKo} continua (call-off vs shove; senão flat do 3bet);
                # TODO o resto -- INCLUSIVE TT/JJ/AQ -- FOLDA (piso seguro, não inventa size).
                # 4bet-por-valor do núcleo deep = lacuna a validar no pack (Fase 5, exige size).
                # Mode-aware (apertar o núcleo em ICM/PKO) = Fase 4. NUNCA abstém (LEI cobertura).
                try:
                    hand = hand_key(hero_cards)
                except Blocked as exc:
                    return self._abstain(str(exc))
                if hand in {'AA', 'KK', 'QQ', 'AKs', 'AKo'}:
                    rec, flags = 'call', dict(safety_premium=True)
                    tag = ('COLD_3BET_DEEP_CALLOFF_PREMIUM' if spot.get('allin')
                           else 'COLD_3BET_DEEP_FLAT_NUCLEO_PREMIUM')
                else:
                    rec, flags = 'fold', {}
                    tag = 'COLD_3BET_DEEP_FOLD_NAO_NUT'
                result = dict(status='ADVICE', recommended=rec, validated=False,
                              spot='threebet_cold', hero_position=base['hero_position'],
                              hand=hand, hero_cards=list(hero_cards), stack_bb=base.get('stack_bb'),
                              caveats=['COLD_3BET_DEEP_TIGHT_HAND_AWARE', 'GAP_COBERTURA_APROX',
                                       'APONTAR_PARA_SOLVER', tag], **flags)
        else:
            return self._abstain(spot.get('reason', 'SPOT_NOT_COVERED'))
        # ÚLTIMO RECURSO — CAMADA NASH SOMBRA: o fluxo normal ABSTEVE num spot de ZONA
        # DE SHOVE (tipicamente spread enviesado curtos_ini/curtos_fim ou PKO curto sem
        # nó). Re-tenta o spot de PUSH/FOLD correspondente com a sombra Nash LIGADA
        # (reusa a tabela Nash de um contexto vizinho — mesmo modo/stage spread 'iguais',
        # senão chip-EV — marcada validated=False). Só substitui uma ABSTENÇÃO, então
        # NUNCA rebaixa um nó validado/decisão melhor. Conselho/sombra até homologar.
        if (isinstance(result, dict) and result.get('status') == 'ABSTAIN'
                and isinstance(_stk, (int, float)) and _stk < SHOVE_ZONE_MAX_BB):
            # ZONA DE SHOVE = regime PUSH/FOLD: NUNCA abster (Eduardo 19/11, contexto do
            # range inteiro). Enfrenta um raise -> 3bet-shove (resteal/squeeze); senão
            # (first-in OU pote só limpado) -> open-shove. A Nash-sombra cobre o CONTEXTO
            # (empresta bucket vizinho), então vale p/ QUALQUER mão naquele spot.
            _opener = spot.get('opener')
            if _opener:
                _b = dict(base, stack_bb=max(_stk, 12))   # 3bet_shove mora em 12-25bb
                _sh = self.advise(spot='3bet_shove', vs=(_opener,), **_b, **kwargs,
                                  _nash_shadow_ok=True)
                if isinstance(_sh, dict) and _sh.get('status') == 'ADVICE':
                    if spot.get('callers'):
                        _sh.setdefault('caveats', []).append('SQUEEZE_VIA_3BET_SHOVE_%dC' % spot['callers'])
                    _sh.setdefault('caveats', []).append('AGGRESSOR_INFERRED_%s' % _opener)
                    if _stk < 12:
                        _sh.setdefault('caveats', []).append('JAM_CURTO_SUB12BB_RANGE12BB_TIGHTER_SAFE')
            else:
                _sh = self.advise(spot='open_shove', vs=(), **base, **kwargs, _nash_shadow_ok=True)
                if isinstance(_sh, dict) and _sh.get('status') == 'ADVICE' and spot.get('limpers'):
                    _sh.setdefault('caveats', []).append('SHOVE_OVER_LIMPERS')
            if isinstance(_sh, dict) and _sh.get('status') == 'ADVICE':
                result = _sh
        if isinstance(result, dict) and result.get('status') in ('ADVICE', 'OUT_OF_RANGE'):
            import sizing
            # The pack is 9-max only; a shorter table uses it as a reference. Flag it
            # honestly instead of abstaining (we have no 6-max ranges, and short
            # tables are most of ITM/short-handed play). Likewise a limper makes a
            # first-in open an isolation approximation (no vs_limp range off the SB).
            occupied = sum(1 for s in (table_state.get('seats') or {}).values() if s.get('occupied'))
            if occupied and occupied != 9:
                result.setdefault('caveats', []).append('TABLE_%dHANDED_USING_9MAX_REF' % occupied)
            if spot['spot'] == 'first_in' and sizing.count_limpers(table_state) > 0:
                result.setdefault('caveats', []).append('LIMPERS_PRESENT_OPEN_AS_ISO_APPROX')
                _stk_iso = base.get('stack_bb')
                # LIMP-BEHIND/iso-tight só DEEP e em POSIÇÃO TARDIA (early/middle mantém iso/fold existente;
                # preserva ex.: AJo UTG+2 iso-raisa 1 limper). O leak de iso largo é sobretudo late (range
                # de open mais aberta lá).
                _deep_iso = (isinstance(_stk_iso, (int, float)) and _stk_iso >= SHOVE_ZONE_MAX_BB
                             and base.get('hero_position') in _LIMP_BEHIND_POS)
                # ISO/LIMP-BEHIND DEEP (Eduardo 26/11): régua TIGHT _is_iso_hand (blocker+multiway) SUBSTITUI
                # a _iso_worthy larga. iso-set -> ISO-RAISE (punir); abriria mas fora do set -> LIMP-BEHIND
                # (flat: 22-55, suited connectors, bordas); trash -> fold (intacto). SÓ deep (>=20bb); o
                # curto mantém a lógica de shove/fold abaixo (gated por `not _deep_iso`). SHADOW.
                if _deep_iso and result.get('recommended') in ('raise', 'limp', 'call', 'check', 'all_in'):
                    if _is_iso_hand(hero_cards):
                        if result.get('recommended') != 'raise':
                            _refiso = self.advise(spot='open_raise', vs=(),
                                                  **dict(base, hero_position='BTN'), **kwargs)
                            if isinstance(_refiso, dict) and _refiso.get('sizing'):
                                result['sizing'] = _refiso['sizing']   # size do nó real do BTN
                        result['recommended'] = 'raise'
                        result.setdefault('caveats', []).append('ISO_PUNIR_BLOCKER_MULTIWAY')
                    elif result.get('recommended') in ('raise', 'all_in'):
                        # 3 RAMOS (Eduardo 17/12, F33): jogável -> LIMP-BEHIND (completa);
                        # lixo PURO -> FOLD (não completa sem jogabilidade).
                        if _is_playable_speculative(hero_cards):
                            result['recommended'] = 'call'             # LIMP-BEHIND (flat o limp)
                            result.setdefault('caveats', []).append('LIMP_BEHIND_ESPECULATIVA_JOGAVEL')
                        else:
                            result['recommended'] = 'fold'             # lixo puro
                            result.setdefault('caveats', []).append('ISO_VS_LIMP_FOLD_LIXO_PURO')
                        result.pop('sizing', None)
                    result['status'] = 'ADVICE'
                    result['validated'] = False
                # CAP DO ISO curto/fallback (Eduardo 17/12, F33 — 3 RAMOS pela régua _is_iso_hand):
                # com limper, NÃO aplicar a range larga de open-shove (Nash curto ~any-two) sobre os
                # limpers. A guarda ANTIGA só pegava 'raise' -> o SHOVE de lixo (96o SB 15.8bb vs limps,
                # all_in) ESCAPAVA. Agora cobre 'raise' E 'all_in':
                #   iso-worthy (_is_iso_hand) -> MANTÉM agressão de valor (shove curto, tratado em :1773);
                #   especulativa JOGÁVEL -> COMPLETE/limp-behind;  lixo PURO -> FOLD.
                if (not _deep_iso and result.get('recommended') in ('raise', 'all_in')
                        and not _is_iso_hand(hero_cards)):
                    _stk_jol = base.get('stack_bb')
                    _short_jol = (isinstance(_stk_jol, (int, float))
                                  and _stk_jol < JAM_OVER_LIMP_MAX)
                    if _is_playable_speculative(hero_cards):
                        if _short_jol:
                            # PUSH/FOLD curto (F54): abaixo de JAM_OVER_LIMP_MAX o limp-behind
                            # realiza mal (OOP curto, sem fold-equity). A especulativa-jogável
                            # vira JAM OVER LIMP (all_in), não complete. >= limite: intacto.
                            result['recommended'] = 'all_in'
                            result['sizing'] = dict(size_bb=round(_stk_jol, 1),
                                                    basis='jam-over-limp curto', heuristic=True)
                            result.setdefault('caveats', []).append('JAM_OVER_LIMP_CURTO')
                        else:
                            result['recommended'] = 'call'             # COMPLETE / limp-behind (deep)
                            result.setdefault('caveats', []).append('ISO_VS_LIMP_COMPLETE_JOGAVEL')
                            result.pop('sizing', None)
                    else:
                        result['recommended'] = 'fold'                 # lixo puro
                        result.setdefault('caveats', []).append('ISO_VS_LIMP_FOLD_LIXO_PURO')
                        result.pop('sizing', None)
                    result['status'] = 'ADVICE'
                    result['validated'] = False
                # UPGRADE DO PASSIVO (Padrão de Jogo, Eduardo 23/11; régua afinada 17/12 F33): com
                # limper, mão de VALOR (iso-worthy) NUNCA completa/limpa passivo (bug ao vivo: AQo no
                # SB vs limpers virou limp/flat). Vira ISO-RAISE (deep) ou SHOVE (curto). A régua agora
                # é _is_iso_hand (VALOR da doutrina) — NÃO a _iso_worthy larga (range de open): a
                # especulativa-jogável (suited conn/par pequeno/suited ace) que vem passiva FICA
                # complete (limp-behind), não sobe p/ agressão. Size do iso = nó REAL do BTN.
                elif (not _deep_iso and result.get('recommended') in ('limp', 'call', 'check')
                      and _is_iso_hand(hero_cards)):   # só VALOR sobe; jogável segue complete
                    _stk = base.get('stack_bb')
                    if isinstance(_stk, (int, float)) and _stk < SHOVE_ZONE_MAX_BB:
                        result['recommended'] = 'all_in'
                        result['sizing'] = dict(size_bb=round(_stk, 1),
                                                basis='iso-vs-limpers shove', heuristic=True)
                        result.setdefault('caveats', []).append('ISO_VS_LIMPERS_SHOVE_CURTO')
                    else:
                        _ref = self.advise(spot='open_raise', vs=(),
                                           **dict(base, hero_position='BTN'), **kwargs)
                        result['recommended'] = 'raise'
                        if isinstance(_ref, dict) and _ref.get('sizing'):
                            result['sizing'] = _ref['sizing']   # size do nó real do BTN (autoridade)
                        result.setdefault('caveats', []).append('ISO_VS_LIMPERS_UPGRADE_DO_PASSIVO')
                    result['status'] = 'ADVICE'
                    result['validated'] = False
                # UNDER 20bb vs limpers (Eduardo 23/11): o raise do iso vira SHOVE (nada de mini-raise;
                # o fold já foi tratado pelo cap). O SIZE 3X/4X do iso DEEP é feito no sizing.py
                # (recommend_size: +1bb/limper, cap 4X) -> não precisa setar size aqui.
                if (result.get('recommended') == 'raise'
                        and isinstance(base.get('stack_bb'), (int, float))
                        and base['stack_bb'] < SHOVE_ZONE_MAX_BB):
                    result['recommended'] = 'all_in'
                    result['sizing'] = dict(size_bb=round(base['stack_bb'], 1),
                                            basis='iso-vs-limpers shove <20bb', heuristic=True)
                    result.setdefault('caveats', []).append('ISO_VS_LIMPERS_SHOVE_SUB20')
                    result['status'] = 'ADVICE'
            # EXPLOIT PRÉ-FLOP (delta por cima do GTO, bounded): usa o perfil do OPENER
            # (HUD/DB, só com leitura CONFIÁVEL). ANTES do sizing -> o 3bet-blefe sai com
            # size. Só vs_open por ora (o opener é o vilão inequívoco); steal (perfil dos
            # blinds) fica p/ a próxima leva.
            _hud = table_state.get('hud') or {}

            def _stats_of(_pos):
                _s = next((ss for ss, pp in positions.items() if pp == _pos), None)
                _h = _hud.get(_s) if _s else None
                return _h['stats'] if (_h and _h.get('confidence') == 'high') else None
            if result.get('status') == 'ADVICE' and spot['spot'] == 'vs_open':
                _vstats = _stats_of(spot.get('opener'))
                if _vstats:
                    result = preflop_exploit.exploit_preflop(result, _vstats, spot='vs_open')
                # GUARDA F61 (espelho da guarda de station, ponta SEM leitura): o 3bet-BLEFE de
                # lixo offsuit marcado EXIGE leitura fold-happy. Cobre TAMBÉM o caso sem leitura
                # (_vstats None — torneio cedo / vilão desconhecido), que NÃO passa pelo exploit
                # acima; aí é o ÚNICO ponto onde o 3bet-blefe cru da base GTO é rebaixado. Vs
                # station (já virou call no exploit) e vs fold-happy (leitura sustenta): no-op.
                result = preflop_exploit.guard_3bet_bluff_needs_read(
                    result, _vstats, hero_position=positions.get('hero'))
            elif (result.get('status') == 'ADVICE' and spot['spot'] in ('first_in', 'open_raise')
                  and positions.get('hero') in preflop_exploit.LATE
                  and sizing.count_limpers(table_state) == 0):
                # STEAL: só em pote NÃO-LIMPADO. Roubar SOBRE um limper é contradição (Eduardo
                # 27/11): com limper já há dinheiro no pote e alguém que não desistiu — o fluxo de
                # iso/limp-behind acima (régua tight _is_iso_hand) é quem decide, não o steal-exploit.
                # Guarda pela contagem de limpers já existente (sizing.count_limpers, exclui blinds).
                # Perfil dos BLINDS que defendem (SB/BB), só os com leitura confiável.
                _defs = [s for s in (_stats_of('SB'), _stats_of('BB')) if s]
                if _defs:
                    result = preflop_exploit.exploit_preflop(
                        result, None, spot='first_in', defenders=_defs,
                        hero_position=positions.get('hero'))
            if result.get('recommended'):
                result['sizing'] = sizing.size_from_reading(result['recommended'], table_state,
                                                            positions['hero'], spot.get('opener'),
                                                            stage=kwargs.get('stage'))
        # --- GUARDA F60/H01 GENERALIZADA PELA F71 (mitiga o defeito da F52) --------
        # FOLD deep enfrentando um 3bet NÃO-all-in é artefato do nó `vs_3bet` sem
        # 4bet-valor (árvore ['call','all_in','fold']): larga mãos por não ter como
        # 4betar por valor. A F60/H01 cobria só os 5 premiums; a F71 alarga para TODA
        # a faixa de continuação, usando a árvore de REFERÊNCIA 4bet-valor (borrow) como
        # oráculo: referência CONTINUA (four_bet/call) + route FOLD -> ABSTAIN; referência
        # também FOLDA (ex.: ATo/KQo deep) -> fold legítimo mantido. NÃO se clica o fold
        # artefato (status != ADVICE -> plan_action devolve ABSTAIN; execution_allowed=
        # False). Matéria de adjudicação do Eduardo. Alcance: vs_3bet + 3bet não-all-in +
        # stack >= piso deep (ROTA 1, nó validado). Call / fold raso/commit-band / 3bet
        # all-in são intocados. (A ROTA de fallback deep é guardada no wrapper abaixo.)
        _g71 = self._vs3bet_f52_guard(result, spot, _stk, hero_cards, positions,
                                      kwargs.get('mode', 'chip_ev'))
        if _g71 is not None:
            return _g71
        return result

    def _shove_range_node(self, spot, shover, vs_tuple, bucket):
        """Nó de range de shove do vilão (`3bet_shove` ou `open_shove`) p/ o shover,
        com o `vs` casando (vazio no open_shove). O shover costuma estar curto, então
        usa o bucket solved MAIS PRÓXIMO do pedido (o range de shove muda pouco entre
        stacks vizinhos); prefere chip_ev/regular/mid (Nash). None se não há nenhum."""
        vs_tuple = tuple(vs_tuple or ())
        ck = (spot, shover, vs_tuple, bucket)
        if ck in self._shove_cache:
            return self._shove_cache[ck]
        best = None
        for n in self.nodes:
            if n['spot'] != spot or n['hero'] != shover:
                continue
            if tuple(n.get('vs') or ()) != vs_tuple:
                continue
            c = n['context']
            # ordena: stack mais próximo primeiro, depois chip_ev/regular/mid
            score = (-abs(c['stack'] - bucket), c['mode'] == 'chip_ev',
                     c['format'] == 'regular', c['stage'] == 'mid')
            if best is None or score > best[0]:
                best = (score, n)
        node = best[1] if best else None
        self._shove_cache[ck] = node
        return node

    # F51 (ponto 1, adjudicado): range de cobertura em MULTIWAY sem nó validado.
    # Contra shove + overcall você enfrenta DOIS ranges; o dead money do overcaller
    # NÃO pode alargar o call-off. Cobre SÓ o premium; o resto abstém.
    MULTIWAY_COVER = frozenset({'AA', 'KK', 'QQ', 'AKs', 'AKo'})

    # F70 (call-off vs open-shove, A CLASSE): ordem de FORÇA pré-flop das 169 mãos
    # (equity all-in vs mão aleatória, Monte Carlo 20k/seed 12345 — determinística,
    # gerada offline, NÃO recalculada em tempo de decisão). Serve para APERTAR um range
    # de shove EMPRESTADO de um bucket raso (open_shove topa em 15bb, 3bet_shove em 25bb)
    # à profundidade REAL do shove: um shover mais fundo jama mais TIGHT, então descarta-se
    # a cauda FRACA do range emprestado antes da equity (senão o range largo-demais do nó
    # raso infla a equidade do hero e abre o call-off até o lixo — blind-war SB 25bb: K7o/
    # Q8o/J7s/K2s pagavam). Causa-raiz #2 do mapa F70 (empréstimo de bucket). Ver advise_call_off.
    _HAND_STRENGTH_ORDER = (
        'AA', 'KK', 'QQ', 'JJ', 'TT', '99', '88', 'AKs', '77', 'AQs', 'AJs', 'AKo', 'ATs', 'AQo',
        'AJo', 'KQs', 'KJs', '66', 'ATo', 'A9s', 'A8s', 'KQo', 'KTs', 'KJo', 'A7s', 'QJs', 'A9o',
        '55', 'A8o', 'A5s', 'KTo', 'A6s', 'K9s', 'QTs', 'A4s', 'A7o', 'QJo', 'A3s', 'K8s', 'Q9s',
        'A5o', 'JTs', 'A2s', 'K9o', 'A6o', 'QTo', 'K7s', 'A4o', '44', 'A3o', 'K8o', 'K6s', 'Q8s',
        'J9s', 'Q9o', 'JTo', 'K5s', 'K7o', 'A2o', 'K4s', 'Q7s', 'J8s', 'T9s', 'K3s', 'Q8o', 'K6o',
        '33', 'J9o', 'Q6s', 'K2s', 'K5o', 'Q5s', 'J7s', 'T8s', 'K4o', 'Q7o', 'Q4s', 'J8o', 'T9o',
        'K3o', 'Q3s', 'Q6o', '98s', 'J6s', 'T7s', 'Q2s', 'K2o', '22', 'J5s', 'Q5o', 'T8o', 'J7o',
        '97s', 'Q4o', 'J4s', 'T6s', 'J3s', 'Q3o', '87s', '98o', 'T7o', 'J6o', '96s', 'J2s', 'Q2o',
        'J5o', 'T5s', '97o', 'T4s', '86s', 'J4o', 'T6o', '95s', '76s', '87o', 'T3s', 'J3o', '85s',
        '96o', 'T2s', 'J2o', '94s', 'T5o', '75s', '93s', '65s', 'T4o', '86o', '84s', '95o', '76o',
        'T3o', '92s', '74s', '85o', 'T2o', '64s', '83s', '54s', '94o', '75o', '65o', '93o', '73s',
        '82s', '84o', '53s', '63s', '74o', '92o', '43s', '64o', '54o', '72s', '83o', '52s', '62s',
        '73o', '42s', '82o', '53o', '63o', '32s', '43o', '72o', '52o', '62o', '42o', '32o')
    _HAND_STRENGTH_RANK = {h: i for i, h in enumerate(_HAND_STRENGTH_ORDER)}

    def _tighten_borrowed_shove_range(self, node, keep_frac):
        """F70: aperta o range de shove de `node` ao seu NÚCLEO mais forte, mantendo a
        fração `keep_frac` dos combos (por força de mão, _HAND_STRENGTH_ORDER) e
        descartando a cauda fraca. Aproxima o range (mais tight) de um shove mais fundo
        que o bucket do nó emprestado. Devolve [(combo, peso)] como range_from_node."""
        acts = [a for a in ('all_in',) if a in node.get('actions', ())]
        if not acts:
            return []
        freq = node['freq']
        items = []                                  # (label, peso)
        for i, hand in enumerate(self.hands):
            w = 0.0
            for a in acts:
                v = freq[a][i]
                if v:
                    w += v
            if w > 0:
                items.append((hand, w))
        if keep_frac >= 1.0 or not items:
            out = []
            for hand, w in items:
                for cb in hand_to_combos(hand):
                    out.append((cb, w))
            return out
        total = sum(w * len(hand_to_combos(h)) for h, w in items)
        order = sorted(items, key=lambda x: self._HAND_STRENGTH_RANK.get(x[0], 9999))
        kept, acc = set(), 0.0
        for h, w in order:
            kept.add(h)
            acc += w * len(hand_to_combos(h))
            if acc >= keep_frac * total:
                break
        out = []
        for h, w in items:
            if h in kept:
                for cb in hand_to_combos(h):
                    out.append((cb, w))
        return out

    def advise_call_off(self, *, hero_cards, hero_position, villain_position, stack_bb,
                        to_call_bb, pot_bb, mode='chip_ev', stage='mid', shove_spot='3bet_shove',
                        villain_vs=None, bounty_bb=None, villain_stats=None,
                        villain_stack_bb=None, table_stacks=None, callers=0, iters=6000, seed=0):
        """Call-off SINTETIZADO por equity quando falta o nó validado da decisão.

        Pago se a equity da minha mão contra o range de shove (Nash) do vilão >=
        pot odds + risk premium (ICM) - overlay de bounty (PKO). `shove_spot`=
        '3bet_shove' (vilão re-shova meu open; range vs=meu assento) ou 'open_shove'
        (vilão deu open-shove; range vs=()). O RP vem de `_icm_risk_premium` (0 em chip
        EV; aproximação por fase em ICM).

        `bounty_bb` (opcional, PKO): valor do bounty em BB que o hero LEVA se ELIMINAR o
        vilão. Só é aplicado em modo pko/pko_icm E quando o hero COBRE o shove (stack >=
        a quantia a pagar, então vencer elimina). Conta como POTE EXTRA -> exige menos
        equity -> caça de bounty com range mais largo; quanto menor o shove, maior o
        peso do bounty (o "proporcional ao stack"). O valor NÃO é lido da mesa (entrada).

        Decisão call/fold (clique único). Não autoriza execução (gate externo). Abstém
        quando falta o range do vilão ou os dados de pot odds."""
        bucket, why = self.bucket_stack(stack_bb)
        if bucket is None:
            return self._abstain(why, stack_bb=stack_bb)
        try:
            hand = hand_key(hero_cards)
        except Blocked as exc:
            return self._abstain(str(exc))
        # F51 (ponto 1): MULTIWAY (shove + overcall) sem nó multiway validado. A síntese
        # por equity é heads-up contra UM range e trata o dead money do overcaller como
        # desconto de pot odds -> alargava o call-off até o lixo (bug #54: Q3o). Contra
        # DOIS ranges a exigência SOBE e o range correto encolhe pro premium. Regra
        # adjudicada: cobre SÓ {AA,KK,QQ,AKs,AKo}; qualquer outra mão ABSTÉM (nunca
        # alargar por dead money). Gate ANTES do cálculo de equity/bounty/RP, que não
        # podem rodar aqui. Pack não tem nó multiway, então callers>0 na síntese == sem
        # nó multiway validado.
        if int(callers or 0) > 0:
            _co_spot = 'call_off_vs_%s' % shove_spot
            if hand not in self.MULTIWAY_COVER:
                return self._abstain('MULTIWAY_NO_NODE_PREMIUM_ONLY', hand=hand,
                                     callers=int(callers), hero_position=hero_position,
                                     villain_position=villain_position, stack_bb=stack_bb,
                                     spot=_co_spot)
            return dict(status='ADVICE', spot=_co_spot, hero_position=hero_position,
                        hand=hand, recommended='call', mix=[dict(action='call', frequency=1.0)],
                        villain_position=villain_position, stack_bb=stack_bb,
                        stack_bucket=bucket, callers=int(callers), exploratory=True,
                        execution_allowed=False, validated=False,
                        caveats=['EXPLORATORY_NOT_FOR_EXECUTION',
                                 'CALLOFF_SYNTH_VS_%s' % shove_spot.upper(),
                                 'MULTIWAY_%d_CALLERS_PREMIUM_ONLY_COVER' % int(callers),
                                 'NO_MULTIWAY_NODE_COVER_QQ_PLUS_AK_ONLY'])
        vs_tuple = (hero_position,) if villain_vs is None else tuple(villain_vs)
        node = self._shove_range_node(shove_spot, villain_position, vs_tuple, bucket)
        if node is None:
            return self._abstain('NO_SHOVE_RANGE_FOR_CONTEXT',
                                 context=dict(shove_spot=shove_spot, shover=villain_position,
                                              vs=vs_tuple, stack=bucket))
        req = required_equity(to_call_bb, pot_bb)
        if req is None:
            return self._abstain('CANNOT_COMPUTE_POT_ODDS', to_call_bb=to_call_bb, pot_bb=pot_bb)
        # Overlay de bounty (PKO): se o hero COBRE o shove (stack >= a quantia a pagar),
        # vencer ELIMINA o vilão e leva o bounty -> conta como POTE EXTRA -> exige menos
        # equity. `req` fica a pot odds crua (relatada); `req_eff` é a exigência efetiva.
        bounty = 0.0
        req_eff = req
        if (mode in ('pko', 'pko_icm') and isinstance(bounty_bb, (int, float)) and bounty_bb > 0
                and isinstance(stack_bb, (int, float)) and isinstance(to_call_bb, (int, float))
                and stack_bb >= to_call_bb):
            bounty = float(bounty_bb)
            req_eff = required_equity(to_call_bb, pot_bb + bounty)
        # F70 (causa-raiz #2 — EMPRÉSTIMO DE BUCKET): open_shove topa em 15bb (3bet_shove
        # em 25bb). Um shove MAIS FUNDO que o bucket solved mais profundo empresta o nó raso,
        # cujo range é LARGO/fraco demais p/ a profundidade real -> infla a equidade do hero
        # e abre o call-off até o lixo (blind-war SB 25bb: K7o/Q8o/J7s/K2s pagavam). Um shover
        # mais fundo jama MAIS TIGHT: aperta o range emprestado ao núcleo mais forte (fração
        # node_stack/bucket por força de mão) ANTES da equity. Só no ramo emprestado — os nós
        # EXATOS (5-15bb) e o multiway (já premium-only, retornou acima) ficam intocados.
        _vstk = node['context']['stack']
        _borrowed = (isinstance(bucket, (int, float)) and isinstance(_vstk, (int, float))
                     and _vstk < bucket)
        _keep = max(0.25, min(1.0, _vstk / float(bucket))) if _borrowed else 1.0
        # Cache da EQUITY bruta (determinística dado o seed), por nó+cartas+iters+seed
        # (+keep quando emprestado, p/ não colidir com a equity do range CHEIO do mesmo nó).
        # O node_id carrega a fonte/versão do range (novo pack = novo advisor = cache limpo).
        # Pot odds, RP e elegibilidade são recalculados sempre — nunca se guarda conselho antigo.
        ekey = (node['id'], tuple(sorted(hero_cards)), iters, seed, round(_keep, 3))
        if ekey in self._equity_cache:
            eq = self._equity_cache[ekey]
        else:
            combos = (self._tighten_borrowed_shove_range(node, _keep) if _borrowed
                      else range_from_node(node, self.hands, actions=('all_in',)))
            eq = equity_vs_range(hero_cards, combos, iters=iters, seed=seed)
            if eq is not None:
                if len(self._equity_cache) >= 4096:
                    self._equity_cache.clear()           # cap de memória simples
                self._equity_cache[ekey] = eq
        if eq is None:
            return self._abstain('EQUITY_UNAVAILABLE')
        # RP: com o stack do VILÃO conhecido, usa o modelo de RISK ADVANTAGE (quem cobre
        # tem RP menor — icm_rp, calibrado pela skill ICM); senão, o proxy antigo por fase.
        risk_adv = None
        if villain_stack_bb is not None and mode in ('icm', 'pko_icm'):
            import icm_rp
            rp = icm_rp.risk_premium(mode, stage, hero_stack=stack_bb,
                                     villain_stack=villain_stack_bb, to_call_bb=to_call_bb,
                                     table_stacks=table_stacks)
            risk_adv = icm_rp.risk_advantage(stage, stack_bb, villain_stack_bb)
        else:
            rp = _icm_risk_premium(mode, stage, to_call_bb, stack_bb)
        # Exploit do HUD: o shover loose-agressivo shova mais largo que o Nash -> paga
        # mais largo (delta −); passivo/nit shova valor -> folda mais (+). Bounded.
        profile = classify_villain(villain_stats) if villain_stats else None
        ex_delta = shove_calloff_delta(profile) if profile else 0.0
        req_icm = min(0.99, max(0.02, req_eff + rp + ex_delta))
        action = 'call' if eq >= req_icm else 'fold'
        # F70 (causa-raiz #2, PISO determinístico): mesmo com o range emprestado já apertado,
        # um shove emprestado-fundo NUNCA paga LIXO PURO (tier 'trash': offsuit dominado /
        # suited desconexo baixo — 72o/K7o/Q8o/J7s/K2o...). Piso independente de Monte Carlo =>
        # ZERO call de lixo em qualquer célula do ramo emprestado (aceite F70). O núcleo de
        # valor (par / Ax / broadway suited) não é tier trash -> inalterado.
        _trash_floored = False
        if _borrowed and action == 'call' and _hand_tier(hero_cards) == 'trash':
            action, _trash_floored = 'fold', True
        caveats = ['EXPLORATORY_NOT_FOR_EXECUTION', 'CALLOFF_SYNTH_VS_%s' % shove_spot.upper(),
                   'VILLAIN_RANGE_NASH_%s_%sBB' % (shove_spot.upper(), node['context']['stack'])]
        # F51 (ponto 2) + F70 (conserto): o range do shover sai do nó do TAMANHO REAL do shove.
        # Os nós open_shove topam em 15bb (3bet_shove em 25bb) — um shove mais fundo EMPRESTA o
        # range raso (mais LARGO) e inflaria a equidade. F70 APERTA o range ao núcleo mais forte
        # (keep=node/bucket) e aplica o piso de tier-trash; a cura plena = nós open_shove 20/25/
        # 30bb no pack (mudança de PACK, fora desta superfície e do pack vivo intocável).
        if _borrowed:
            caveats.append('SHOVE_RANGE_BORROWED_FROM_%dBB_FOR_%dBB_TIGHTENED_KEEP%d'
                           % (_vstk, bucket, round(_keep * 100)))
            if _trash_floored:
                caveats.append('F70_BORROW_DEEP_TRASH_TIER_FLOOR_FOLD')
        if shove_spot == '3bet_shove':
            caveats.append('SHORT_STACK_3BET_TREATED_AS_SHOVE')
        if rp > 0:
            caveats.append('ICM_RP_APPROX_BY_STAGE_%s_%dPCT' % (stage, round(rp * 100)))
        if risk_adv is not None:
            caveats.append('ICM_RISK_ADV_%+dPCT_%s' % (
                round(risk_adv['advantage'] * 100),
                'HERO_COBRE_PRESSIONA' if risk_adv['advantage'] > 0 else 'HERO_COBERTO_APERTA'))
        if bounty > 0:
            caveats += ['PKO_BOUNTY_OVERLAY_%gBB' % bounty, 'BOUNTY_VALUE_IS_INPUT_NOT_READ',
                        'HERO_COVERS_SHOVE_CAN_ELIMINATE']
        if profile and profile['category'] != 'unknown':
            caveats += exploit_caveats(profile)
            if ex_delta:
                caveats.append('SHOVE_CALLOFF_DELTA_%+.2f' % ex_delta)
        return dict(status='ADVICE', spot='call_off_vs_%s' % shove_spot, hero_position=hero_position,
                    hand=hand, recommended=action, mix=[dict(action=action, frequency=1.0)],
                    equity=round(eq, 4), required_equity=round(req, 4),
                    required_equity_effective=round(req_eff, 4), bounty_bb=round(bounty, 2),
                    risk_premium=rp, risk_advantage=risk_adv, required_equity_icm=round(req_icm, 4),
                    villain_shove_node=node['id'], villain_position=villain_position,
                    stack_bb=stack_bb, stack_bucket=bucket, exploratory=True,
                    execution_allowed=False, validated=False, caveats=caveats)

    def _caveats(self, bucket, stack_bb, players, mode, spread=None):
        out = ['EXPLORATORY_NOT_FOR_EXECUTION', 'NVT_REFERENCE_SHORT_STACK_ONLY']
        if bucket != stack_bb:
            out.append('STACK_BUCKETED_%s_TO_%sBB' % (stack_bb, bucket))
        if isinstance(stack_bb, (int, float)) and stack_bb > self.STACK_BUCKETS[-1]:
            # Beyond the deepest solved stack: the top-bucket range is a reference,
            # not a solution. Report the ACTUAL top bucket so the flag never lies.
            out.append('STACK_ABOVE_SOLVED_DEPTH_%sBB_REFERENCE' % self.STACK_BUCKETS[-1])
        if players != 9:
            out.append('TABLE_IS_9MAX_REFERENCE')
        if mode != 'chip_ev':
            out.append('ICM_PKO_NEEDS_TOURNAMENT_INPUTS')
        if mode in ('icm', 'pko_icm'):
            # Report the stack spread actually used; 'iguais' may be the default
            # (equal stacks assumed) or the nearest match to the real table.
            out.append('ICM_SPREAD_%s' % (spread or 'iguais').upper())
        return out

    @staticmethod
    def _abstain(reason, **extra):
        return dict(status='ABSTAIN', reason=reason, exploratory=True, execution_allowed=False, **extra)
