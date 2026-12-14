"""SISTEMA DE 3BET — DEFESA EM FREQUÊNCIA (fundação v1) — spec Henrique MTT 13/12.

Cobre §4 (ENFRENTANDO 3BET: nós abrimos, o vilão 3beta) e §5 (ENFRENTANDO 4BET: nós
3betamos, o vilão 4beta), com o overlay de perfil §7 (maniac ALARGA a defesa; station/nit
= topo puro; friend/NVT não 3beta). SOMBRA e STANDALONE — IMPACTO EM DECISÃO = ZERO.

Reusa as primitivas puras de `threebet_policy` (mesmo módulo, mesma branch): amostrador,
normalização, parse de combo, lei do comprometimento e os rótulos de perfil FIELD_*.

§9 — PROVENIÊNCIA: os TIERS (quais mãos são 4bet-valor / call / fold) são PUBLICADOS pela
spec §4-§5 -> classificamos o PAPEL (source='construcao'). As poucas FREQUÊNCIAS publicadas
(AA 4bet ~60-70%/call ~30-40%; QQ/AK jam ~50-60%/call vs 4bet sized) são honradas e marcadas.
Onde a spec NÃO deu número (preço exato do call de valor-médio; split da exceção de blefe),
o ponto fica PENDENTE/condicional a um input — não inventamos.

[[nvt-teoria-vs3bet-multiway-codificada]] [[nvt-cobertura-referencia-autoridade]]
"""
from __future__ import annotations

from threebet_policy import (
    _ACTIONS, _normalize, sample_action, parse_combo, _rank_i,
    fourbet_size, commitment_is_jam,
    FIELD_REG, FIELD_BOT_OVERFOLDER, FIELD_STATION, FIELD_FISH, FIELD_NIT,
    FIELD_MANIAC, FIELD_FRIEND, FIELD_UNKNOWN,
)

# Perfis que 3betam APERTADO (quando 3betam é valor) -> defesa = TOPO PURO (§4/§7).
_TIGHT_3BETTOR = (FIELD_STATION, FIELD_FISH, FIELD_NIT)

# Frequências PUBLICADAS (source='guia'/faixa) — pontos médios das faixas da spec.
AA_FOURBET_FREQ = 0.65          # §4: AA mistura 4bet ~60-70% / call ~30-40% (35-60bb)
TOP_JAM_VS_4BET_FREQ = 0.55     # §5: QQ/AK misturam jam ~50-60% / call vs 4bet sized (40bb+)
BLUFF_VS_4BET_CALL_FREQ = 0.125  # §5: exceção Axs preço absurdo mistura call <=10-15%, só IP


# ------------------------------------------------------------------------------------
# Predicados de tier (classes publicadas §4-§5).
# ------------------------------------------------------------------------------------
def _is_pair(combo):
    hi, lo, suited, is_pair = parse_combo(combo)
    return is_pair


def _pair_rank(combo):
    hi, lo, suited, is_pair = parse_combo(combo)
    return _rank_i(hi) if is_pair else -1


def is_top_value(combo):
    """Topo de valor (§4/§5): QQ+ (QQ/KK/AA) ou AK (AKs/AKo)."""
    hi, lo, suited, is_pair = parse_combo(combo)
    if is_pair:
        return _rank_i(hi) >= _rank_i('Q')
    return hi == 'A' and lo == 'K'


def is_medium_value(combo):
    """Valor médio (§5): TT, JJ, AQ (AQs/AQo)."""
    hi, lo, suited, is_pair = parse_combo(combo)
    if is_pair:
        return _rank_i(hi) in (_rank_i('T'), _rank_i('J'))
    return hi == 'A' and lo == 'Q'


def _is_ace_x(combo, lo_min):
    hi, lo, suited, is_pair = parse_combo(combo)
    return (not is_pair) and hi == 'A' and _rank_i(lo) >= _rank_i(lo_min)


# ====================================================================================
# §4 ENFRENTANDO 3BET (nós abrimos, o vilão 3beta). Ações: fold / call / sized(=4bet sized)
# / all_in(=4bet jam). O split sized vs all_in do 4bet passa pela lei 1.2 (§2): curto/comprometido
# = jam; senão 4bet sized. source='construcao' (tiers publicados).
# ====================================================================================
def role_vs_3bet(stack_bb, hero_ip, combo, villain_profile=FIELD_REG):
    """PAPEL ao enfrentar uma 3bet (§4), por stack e perfil do 3bettor. Devolve
    'fourbet_value' | 'call' | 'fold'. Tiers publicados (source='construcao').

    - Topo (QQ+/AK): sempre continua como 4bet-valor (base).
    - Vs 3bettor APERTADO (station/fish/nit): TOPO PURO -> resto FOLDA (JJ/AQ foldam a 40bb+).
    - Vs MANÍACO: defesa ALARGA -> 4bet-valor desce um degrau (TT/AQs entram), call com pares
      médios sobe, não folda o miolo bom.
    - Bandas: <=25 (4bet-jam 99+/AQ+, call pares+suited de preço); 35-60 (4bet QQ+/AK, call
      99-JJ/AQs/AJs/KQs); >=60 (IP polarizada topo+blocker Axs, call largo suited/pares; OOP
      linear, call encolhe)."""
    hi, lo, suited, is_pair = parse_combo(combo)
    s = float(stack_bb)
    tight = villain_profile in _TIGHT_3BETTOR
    maniac = villain_profile == FIELD_MANIAC

    if is_top_value(combo):
        return 'fourbet_value'
    if tight:
        return 'fold'                        # topo puro vs 3bettor apertado

    if s <= 25:                              # curto: 4bet-jam 99+/AQ+; call pares + suited de preço
        if (is_pair and _pair_rank(combo) >= _rank_i('9')) or _is_ace_x(combo, 'Q'):
            return 'fourbet_value'
        if is_pair:                          # pares pequenos pagam de preço
            return 'call'
        if suited and _rank_i(lo) >= _rank_i('9') and _rank_i(hi) >= _rank_i('T'):
            return 'call'                    # suited broadway/conector de preço
        if _is_ace_x(combo, 'T') and suited:
            return 'call'                    # Axs de preço
        return 'fold'

    if s < 60:                               # médio: 4bet QQ+/AK; call 99-JJ/AQs/AJs/KQs (+armadilhas)
        if maniac and (combo in ('TT', 'AQs') or combo == 'AQo'):
            return 'fourbet_value'           # maníaco: valor desce um degrau
        if is_pair and _pair_rank(combo) >= _rank_i('9'):
            return 'call'                    # 99-JJ (QQ+ já é topo)
        if combo in ('AQs', 'AJs', 'KQs'):
            return 'call'
        if maniac and is_pair and _pair_rank(combo) >= _rank_i('6'):
            return 'call'                    # maníaco: pares médios sobem
        return 'fold'

    # deep >= 60
    if hero_ip:                              # IP polarizada: topo (já tratado) + blocker Axs 4bet
        if _is_ace_x(combo, '2') and suited and _rank_i(lo) <= _rank_i('5'):
            return 'fourbet_value'           # 4bet-blocker Axs baixo (polarização IP)
        if is_pair and _pair_rank(combo) >= _rank_i('6'):
            return 'call'                    # call largo: pares
        if suited and _rank_i(hi) >= _rank_i('T') and _rank_i(lo) >= _rank_i('9'):
            return 'call'                    # suited jogáveis
        if combo in ('AQs', 'AJs', 'KQs'):
            return 'call'
        return 'fold'
    # deep OOP: linear, call encolhe
    if is_pair and _pair_rank(combo) >= _rank_i('9'):
        return 'call'
    if combo in ('AQs', 'AJs'):
        return 'call'
    if maniac and is_pair and _pair_rank(combo) >= _rank_i('7'):
        return 'call'
    return 'fold'


def facing_3bet(opener, hero_ip, stack_bb, combo, *, villain_profile=FIELD_REG, seed=0,
                eff_stack_bb=None, threebet_to_bb=8.8):
    """Distribuição ao enfrentar uma 3bet (§4) + sorteio. Fluxo: PAPEL -> (4bet sized vs jam
    pela lei 1.2) -> normaliza -> sorteia -> registra. Devolve dict com
    {distribution, action, seed, role, spot, stack_bb, combo, villain_profile, source,
    commitment_jam}. Perfil friend não 3beta -> não há 3bet a enfrentar (role fold, flag)."""
    hero_ip = bool(hero_ip)
    role = role_vs_3bet(stack_bb, hero_ip, combo, villain_profile)
    d = {k: 0.0 for k in _ACTIONS}
    commitment_jam = False

    if role == 'fold':
        d['fold'] = 1.0
    elif role == 'call':
        d['call'] = 1.0
    elif role == 'fourbet_value':
        # §4 AA mistura 4bet ~60-70% / call ~30-40% (35-60bb) — frequência publicada.
        if combo == 'AA' and 35 <= float(stack_bb) < 60:
            fb, cl = AA_FOURBET_FREQ, 1.0 - AA_FOURBET_FREQ
        else:
            fb, cl = 1.0, 0.0
        jam = float(stack_bb) <= 25
        if not jam and eff_stack_bb is not None:
            jam = fourbet_size(threebet_to_bb, hero_ip, eff_stack_bb)['is_jam']
        commitment_jam = jam
        if jam:
            d['all_in'] = fb
        else:
            d['sized'] = fb
        d['call'] = cl

    dist = _normalize(d)
    action, rec = sample_action(dist, seed=seed)
    rec.update(role=role, spot=(opener, 'IP' if hero_ip else 'OOP'), stack_bb=stack_bb,
               combo=combo, villain_profile=villain_profile, source='construcao',
               commitment_jam=commitment_jam,
               no_3bet=(villain_profile == FIELD_FRIEND))
    return rec


# ====================================================================================
# §5 ENFRENTANDO 4BET (nós 3betamos, o vilão 4beta). Decisão PRÉ-TOMADA na 3bet (lei 1.2).
# Ações: fold / call / all_in(jam). O 5bet sized não existe. source='construcao'/'guia'.
# ====================================================================================
def role_vs_4bet(our_3bet_combo):
    """Classe do NOSSO combo (que 3betou) ao enfrentar o 4bet (§5): 'top' (QQ+/AK),
    'medium' (TT/JJ/AQ), 'bluff' (Axs/Kxs blocker), ou 'other' (fold). source='construcao'."""
    hi, lo, suited, is_pair = parse_combo(our_3bet_combo)
    if is_top_value(our_3bet_combo):
        return 'top'
    if is_medium_value(our_3bet_combo):
        return 'medium'
    c = str(our_3bet_combo).strip()
    if c in ('A2s', 'A3s', 'A4s', 'A5s'):
        return 'bluff'
    if hi == 'K' and suited and lo in ('T', 'J'):
        return 'bluff'
    return 'other'


def facing_4bet(hero_ip, stack_bb, our_3bet_combo, *, villain_profile=FIELD_REG, seed=0,
                price_ok=False, min_4bet=False):
    """Distribuição ao enfrentar um 4bet (§5) + sorteio. Ações: fold/call/all_in.
      - top (QQ+/AK): CONTINUA. AA nunca folda. A 40bb+ vs 4bet sized, QQ/AK (e AA) misturam
        jam ~50-60% / call (frequência publicada). Curto (<=25) = jam puro.
      - medium (TT/JJ/AQ): paga/jama SE equity >= preço (`price_ok=True`); senão FOLD.
        Vs maníaco (4beta largo) continua mesmo sem flag (bluff-catch). Vs apertado: FOLD.
      - bluff (Axs/blocker): FOLDA. Exceção: preço absurdo (`min_4bet`), deep e IP -> mistura
        call <=10-15% (BLUFF_VS_4BET_CALL_FREQ). source='construcao' (freqs publicadas = 'guia').
    Devolve dict {distribution, action, seed, role, combo, stack_bb, villain_profile, source}."""
    hero_ip = bool(hero_ip)
    s = float(stack_bb)
    role = role_vs_4bet(our_3bet_combo)
    tight = villain_profile in _TIGHT_3BETTOR
    maniac = villain_profile == FIELD_MANIAC
    d = {k: 0.0 for k in _ACTIONS}

    if role == 'top':
        if s <= 25:
            d['all_in'] = 1.0
        else:
            d['all_in'] = TOP_JAM_VS_4BET_FREQ
            d['call'] = 1.0 - TOP_JAM_VS_4BET_FREQ
    elif role == 'medium':
        if tight:
            d['fold'] = 1.0                   # vs 4bettor apertado o médio folda
        elif maniac or price_ok:
            # bluff-catch vs maníaco ou preço bom: continua (call; jam se curto)
            if s <= 25:
                d['all_in'] = 1.0
            else:
                d['call'] = 1.0
        else:
            d['fold'] = 1.0
    elif role == 'bluff':
        if min_4bet and hero_ip and s >= 60:
            d['call'] = BLUFF_VS_4BET_CALL_FREQ
            d['fold'] = 1.0 - BLUFF_VS_4BET_CALL_FREQ
        else:
            d['fold'] = 1.0
    else:
        d['fold'] = 1.0

    dist = _normalize(d)
    action, rec = sample_action(dist, seed=seed)
    rec.update(role=role, combo=our_3bet_combo, stack_bb=stack_bb,
               villain_profile=villain_profile, source='construcao', hero_ip=hero_ip)
    return rec
