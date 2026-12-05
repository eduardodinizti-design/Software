"""Barril de TURN em posição contra o BB (second barrel) — curso Reg-Life (aula c-bet vs
BB, 19/11). Codifica a HEURÍSTICA POLARIZADA de second barrel e os tipos de carta de turn.

As DUAS PERGUNTAS-GUIA (define a gaveta da mão):
  VALOR  -> a mão é forte p/ apostar turn E na MAIORIA dos rivers (out limpo), tomando call
            de mãos piores? Se sim, aposta (polo forte: bet-bet).
  BLEFE  -> a mão faz uma mão MELHOR foldar (nega/cuida equidade RELEVANTE — 60-70%, não
            20-30%) e desbloqueia o fold do vilão? Se sim, aposta (polo fraco).
  MEIO   -> boa equidade, mas NÃO é value de river e NÃO faz melhor foldar -> CHECK
            (controle de pote + pagar o probe/bluff do river). "Betar turn pra dar check
            river não existe": ou vale turn+river, ou é blefe que nega, ou é check.

TIPOS DE CARTA DE TURN (5, estratégias/sizes diferentes): dobra top/meio/baixo, completa
flush, completa sequência, overcard (> maior do flop) e blank. Range-bet no flop -> barril
~50%; flop NÃO range-bet (board já filtrado, range mais forte) -> barril MAIS alto. Cartas
altas que formam draws (T/J/Q) barrelam mais; baixa/meio (3/9) menos.

Exploratório/advisory: classifica gaveta + tipo de carta + lean de frequência/size; NÃO
reescreve a decisão do advisor (made/draws/textura/equity já decidem). Serve p/ alinhar a
polarização, auditar e, depois, dirigir a execução. PURO: sem captura, sem clique."""
from postflop_eval import _cards

VALUE, BLUFF, MIDDLE = 'value', 'bluff', 'middle'

# Mãos fortes o bastante p/ valor turn+river (mesmo _STRONG do advisor, sem top_pair: o top
# pair é borderline — o advisor já separa valor fino de check).
_VALUE_MADE = ('set', 'trips', 'two_pair', 'overpair', 'straight', 'flush',
               'full_house', 'quads', 'straight_flush')
# Showdown value sem valor de river (gaveta do meio): pares médios/fracos e top pair fraco.
_MIDDLE_MADE = ('top_pair', 'second_pair', 'third_pair', 'low_pair', 'underpair')


def barrel_tier(made, draws):
    """Gaveta do barril de turn p/ a mão feita + draws: 'value' | 'bluff' | 'middle'."""
    draws = draws or {}
    strong_draw = bool(draws.get('combo') or draws.get('flush_draw') or draws.get('oesd'))
    if made in _VALUE_MADE:
        return VALUE
    # Ar/overcards: polo fraco -> blefe que nega/cuida (melhor ainda com equidade de draw).
    if made in (None, 'air', 'overcards'):
        return BLUFF
    # Par mediano/top pair fraco: MEIO (check), salvo com draw forte (semi-blefe sobe a valor).
    if made in _MIDDLE_MADE:
        return BLUFF if strong_draw else MIDDLE
    return MIDDLE


def classify_turn(board):
    """Tipo da carta de turn a partir do board de 4 cartas (flop + turn). Devolve um de:
    'pairs_top'/'pairs_mid'/'pairs_low', 'completes_flush', 'completes_straight',
    'overcard', 'blank'. (board de 3 cartas ou menos -> None.)"""
    cards = _cards(board)
    if len(cards) < 4:
        return None
    flop, turn = cards[:3], cards[3]
    tr, ts = turn
    flop_ranks = sorted((r for r, _ in flop), reverse=True)
    flop_suits = [s for _, s in flop]
    # 1) completa flush: turn traz o 3º naipe (flop tinha 2 do naipe do turn).
    if flop_suits.count(ts) == 2:
        return 'completes_flush'
    # 2) dobra uma carta do flop.
    if tr in flop_ranks:
        if tr == flop_ranks[0]:
            return 'pairs_top'
        if tr == flop_ranks[-1]:
            return 'pairs_low'
        return 'pairs_mid'
    # 3) completa sequência: 4-ranks dentro de uma janela de 5 (coordenado).
    rset = {r for r, _ in cards} | ({1} if any(r == 14 for r, _ in cards) else set())
    window = 0
    for top in range(14, 4, -1):
        window = max(window, sum(1 for r in range(top, top - 5, -1) if r in rset))
    flop_rset = {r for r, _ in flop} | ({1} if any(r == 14 for r, _ in flop) else set())
    flop_window = 0
    for top in range(14, 4, -1):
        flop_window = max(flop_window, sum(1 for r in range(top, top - 5, -1) if r in flop_rset))
    if window >= 4 and window > flop_window:
        return 'completes_straight'
    # 4) overcard: maior que a maior do flop.
    if tr > flop_ranks[0]:
        return 'overcard'
    return 'blank'


# Cartas de turn que, SENDO overcard/broadway (T/J/Q/K), mais formam draws e favorecem o IP.
_HIGH_DRAWY = ('overcard',)
# PIORES turns (aula c-bet vs BB): a carta PAREIA uma carta média/baixa do flop (ex.: 3 e 9
# em A93) — o BB tem muito mais essas -> check ~100% mesmo com semi-blefe (give-up).
_GIVE_UP_TURN = ('pairs_mid', 'pairs_low')
# Scare cards (completa flush/sequência): favorecem o BB -> POLARIZA (valor/nuts barrela,
# blefe fraco checa), mas NÃO é give-up puro.
_SCARE_TURN = ('completes_flush', 'completes_straight')
# Frequência APROXIMADA de barril por lean (lean qualitativo -> número p/ o advisory;
# ancorado no ranking da teoria: give-up ~check, overcard ~alto).
_FREQ_BY_LEAN = {'check': 0.05, 'less': 0.35, 'neutral': 0.5, 'more': 0.65}


def bb_should_donk(board):
    """True se a carta de turn FAVORECE o range largo do BB (quem defendeu o flop), de modo
    que, EM TEORIA, o BB deveria LIDERAR (donk): completa flush/sequência, dobra carta baixa
    ou do meio, OU é um blank ABAIXO do topo do flop (carta baixa/meio desloca equidade pro
    range largo do BB). overcard / dobra-topo / carta alta -> favorece o agressor, False.
    (board < 4 cartas -> False.) Usado no exploit: vs vilão PASSIVO que NÃO lidera, o check
    dele nessas cartas fica DESCAPADO (mantém as fortes) -> barril de blefe é ineficaz."""
    t = classify_turn(board)
    if t in ('completes_flush', 'completes_straight', 'pairs_low', 'pairs_mid'):
        return True
    cards = _cards(board)
    if len(cards) < 4:
        return False
    flop_high = max(r for r, _ in cards[:3])
    turn_rank = cards[3][0]
    return t == 'blank' and turn_rank < flop_high


# (i) P4 — ALARGAR O VALOR FINO do barril de turn (top pair BOM KICKER / 2º par FORTE) p/ a linha NÃO
# ficar face-up em campo mole (onde os blefes de turn ficam desligados). "Bom kicker"/"forte" = kicker
# >= Q. Usado SÓ sob gate soft_field+iniciativa+HU no advisor; aqui é PURO (sem soft_field/posição).
_RANK_ORDER_TB = '23456789TJQKA'
_GOOD_KICKER_TB = _RANK_ORDER_TB.index('Q')     # kicker >= Q = top pair bom kicker / 2º par forte


def thin_value_turn_ok(made, hero, board, bclass):
    """(i) P4: a mão é VALOR FINO alargável no barril de turn? True p/ top pair BOM KICKER (>= Q) ou
    2º par FORTE (kicker >= Q) num board SECO. Board MOLHADO (flush possível ou 4-seq / straightish>=3)
    -> False (conservador: não alarga valor em board molhado). NÃO é blefe; é VALOR FINO (a mão tem
    showdown e bate o par pior/A-high do station). PURO: sem soft_field/posição (gated no advisor)."""
    if made not in ('top_pair', 'second_pair'):
        return False
    if bclass.get('flush_possible') or (bclass.get('straightish') or 0) >= 3:
        return False
    branks = sorted({c[0] for c in board if c and c[0] in _RANK_ORDER_TB},
                    key=_RANK_ORDER_TB.index, reverse=True)
    if not branks:
        return False
    # Rank que o hero pareou: a MAIOR do board (top pair) ou a 2ª maior distinta (2º par).
    pair_char = branks[0] if made == 'top_pair' else (branks[1] if len(branks) > 1 else None)
    if pair_char is None:
        return False
    hr = [c[0] for c in hero if c and c[0] in _RANK_ORDER_TB]
    others = [r for r in hr if r != pair_char]
    kicker = max(others, key=_RANK_ORDER_TB.index) if others else pair_char
    return _RANK_ORDER_TB.index(kicker) >= _GOOD_KICKER_TB


def barrel_lean(turn_type, *, range_bet_flop=True):
    """Lean de FREQUÊNCIA do second barrel pelo tipo de carta + se o flop foi range-bet.
    Devolve dict(freq_lean='check'/'less'/'neutral'/'more', give_up=bool, freq≈, note).
    Advisory (não reescreve a decisão; made/draws/equity seguem decidindo)."""
    give_up = False
    if turn_type in _GIVE_UP_TURN:
        lean, give_up = 'check', True
        note = 'PIOR turn (pareia carta média/baixa, ex. 3/9 em A93): BB tem mais -> check ~100% salvo valor'
    elif turn_type in _SCARE_TURN:
        lean = 'less'
        note = 'scare (completa flush/seq) favorece o BB -> polariza: valor barrela, blefe fraco checa'
    elif turn_type in _HIGH_DRAWY:
        lean = 'more'
        note = 'overcard (T/J/Q/K) favorece o agressor IP e forma draws -> barril mais'
    else:
        lean = 'neutral'
        note = 'carta neutra (blank/dobra o topo) -> polarização padrão'
    # Flop NÃO range-bet (board já filtrado no flop) -> range mais forte -> barril mais alto.
    # (não sobe os give-up/scare: a carta ainda favorece o BB.)
    if not range_bet_flop and lean not in ('less', 'check'):
        lean = 'more'
        note = note + '; flop não range-bet (range já filtrado) -> frequência maior'
    return dict(freq_lean=lean, give_up=give_up, freq=_FREQ_BY_LEAN[lean], note=note)
