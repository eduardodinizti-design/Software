"""SISTEMA DE 3BET — POLÍTICA EM FREQUÊNCIA (fundação v1) — spec Henrique MTT 13/12.

DOUTRINA (§8 da spec): a política é uma DISTRIBUIÇÃO de ações, nunca veredito puro.
O motor AMOSTRA a distribuição e registra (distribuição, ação sorteada, semente, stat/tag)
para auditoria de frequência no replay por (spot × stack × perfil).

ESTE MÓDULO É SOMBRA e STANDALONE: NÃO está fiado no `preflop_advisor`/decisão viva.
IMPACTO EM DECISÃO = ZERO. É a fundação auditável (construção da 3bet + sizing +
matemática do comprometimento + amostrador + overlay de perfil + ICM). A integração no
cérebro e o auditor de replay (§8) são passos seguintes, sob homologação (lei do projeto:
"nunca armar até green").

Espelha o padrão de `squeeze_policy.py` (branch de squeeze). As primitivas puras
(`sample_action`, overlay, icm) são DUPLICADAS de propósito aqui — a refatoração para um
`freq_policy.py` comum é dívida técnica declarada (ver §TODO no doc de fundação).

§9 — PROVENIÊNCIA (o que NÃO inventamos):
  - `source='guia'`  : número veio da spec (tabela de breakeven §1.1, sizes §2).
  - `source='construcao'` : faixa-alvo não publicada combo-a-combo; devolvemos o PAPEL
    (value/bluff/call) e as fatias pela construção §3, marcadas como construção.
  Onde a spec deu uma FAIXA (ex.: jam 70-85%, blefe 10-20%), usamos o ponto médio e
  marcamos construção. Onde a spec NÃO deu número (ex.: freq exata de indução de AA/KK,
  recorte do ~1/3 de valor por opener), o ponto fica PENDENTE e documentado — não inventamos.

[[nvt-trilho-a-base-decisao-matriz-pd3-1211]] [[nvt-cobertura-referencia-autoridade]]
"""
from __future__ import annotations

import random

# ====================================================================================
# §1 MATEMÁTICA
# ====================================================================================

# §1.1 BREAKEVEN do blefe (source='guia'): aposta como %pote -> (fold necessário p/ o blefe
# ser 0-EV, equity necessária p/ pagar). Números exatos da spec.
BREAKEVEN_BLUFF = {
    33:  dict(fold_needed=0.25, equity_to_call=0.20),
    50:  dict(fold_needed=0.33, equity_to_call=0.25),
    66:  dict(fold_needed=0.40, equity_to_call=0.28),
    75:  dict(fold_needed=0.43, equity_to_call=0.30),
    100: dict(fold_needed=0.50, equity_to_call=0.33),
}

# §1.1 (cont.) Breakeven ESPECÍFICO da 3bet (source='guia'): BB 3beta p/ 8,8 vs open 2,2
# (arrisca 7,8 p/ ganhar 3,7) -> breakeven puro ~65-70% fold; com equity quando pago
# (Axs ~30%) cai p/ ~55%. É este número que LIGA/DESLIGA o blefe por perfil (§7).
THREEBET_BLUFF_BREAKEVEN = dict(
    fold_needed_pure=0.675,     # ~65-70% (ponto médio da faixa da spec)
    fold_needed_with_equity=0.55,
    bluff_equity_when_called=0.30,   # Axs ~30%
    source='guia',
)


def fold_needed(bet_pct):
    """Fold necessário p/ o blefe ser 0-EV, dado o size como %pote (§1.1). Interpola entre
    os pontos da tabela; clampa nas bordas. source='guia'."""
    return _interp_table(BREAKEVEN_BLUFF, bet_pct, 'fold_needed')


def equity_to_call(bet_pct):
    """Equity necessária p/ pagar uma aposta de `bet_pct` do pote (§1.1). source='guia'."""
    return _interp_table(BREAKEVEN_BLUFF, bet_pct, 'equity_to_call')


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


# §1.2 LEI DO COMPROMETIMENTO (source='guia'): o size da 3bet se escolhe CONTRA o STACK
# EFETIVO. Se o size sized passa de ~40% do stack efetivo, o ramo "sized com opção de foldar
# pro jam" NÃO EXISTE: é jam-ou-fold/call decidido ANTES. Toda decisão de size passa por aqui.
COMMITMENT_CAP = 0.40


def commitment_is_jam(size_bb, eff_stack_bb, *, cap=COMMITMENT_CAP):
    """True se o size proposto compromete (>= `cap` do stack efetivo) -> vira jam-ou-fold
    ANTES (lei 1.2). `size_bb` = tamanho TOTAL a que levamos a aposta; `eff_stack_bb` = stack
    efetivo. Espelhado: sized pequeno que nos compromete ao jam = proibido como 'sized'."""
    if eff_stack_bb is None or eff_stack_bb <= 0:
        return False
    return float(size_bb) >= float(cap) * float(eff_stack_bb)


# §1.3 SPR do pote de 3bet (source='guia'): pote pago ~19-21bb no flop; SPR ~1-1,5 a 40bb;
# ~3 a 100bb; a 25bb já é jam.
_POT_3BET_BB = 20.0             # ~19-21bb (ponto médio)
_SPR_ANCHORS = {25: 0.0, 40: 1.25, 100: 3.0}   # 25=jam; 40 -> 1-1,5 (mid 1,25); 100 -> ~3


def spr_3bet(stack_bb):
    """SPR aproximado do pote de 3bet por stack efetivo (§1.3). Devolve
    dict(pot_bb, spr, is_jam). `is_jam`=True a <=25bb (a 3bet já é jam). source='guia'."""
    cols = sorted(_SPR_ANCHORS)
    s = float(stack_bb)
    if s <= cols[0]:
        spr = _SPR_ANCHORS[cols[0]]
    elif s >= cols[-1]:
        spr = _SPR_ANCHORS[cols[-1]]
    else:
        lo = max(c for c in cols if c <= s)
        hi = min(c for c in cols if c >= s)
        spr = _SPR_ANCHORS[lo] if lo == hi else _interp(
            _SPR_ANCHORS[lo], _SPR_ANCHORS[hi], (s - lo) / (hi - lo))
    return dict(pot_bb=_POT_3BET_BB, spr=spr, is_jam=(s <= 25.0), source='guia')


# ====================================================================================
# §2 SIZING (source='guia' p/ as referências; a lei 1.2 arbitra o jam)
# 3bet = 3x open IP / 4x open OOP. 4bet = 2,2-2,5x a 3bet IP / 2,5-3x OOP.
# ≥40% do stack efetivo = all-in (lei 1.2). Todo size passa pela lei 1.2.
# ====================================================================================
THREEBET_BASE_MULT = dict(ip=3.0, oop=4.0)          # §2
FOURBET_MULT = dict(ip=(2.2, 2.5), oop=(2.5, 3.0))  # §2 (faixa)


def threebet_size(open_to_bb, hero_ip, eff_stack_bb, *, cap=COMMITMENT_CAP):
    """Size de referência da 3bet (§2): 3x o open IP / 4x OOP. Passa pela lei 1.2: se o size
    >= `cap` do stack efetivo, devolve jam. Devolve dict(size_bb, base_mult, is_jam, source).
    OBS: no jogo real o size vem do slider/`sizing.recommend_size`; aqui é a REFERÊNCIA."""
    mult = THREEBET_BASE_MULT['ip'] if hero_ip else THREEBET_BASE_MULT['oop']
    size = mult * float(open_to_bb)
    is_jam = commitment_is_jam(size, eff_stack_bb, cap=cap)
    if is_jam:
        size = float(eff_stack_bb)
    return dict(size_bb=size, base_mult=mult, is_jam=is_jam, source='guia')


def fourbet_size(threebet_to_bb, hero_ip, eff_stack_bb, *, cap=COMMITMENT_CAP):
    """Size de referência do 4bet (§2): 2,2-2,5x a 3bet IP / 2,5-3x OOP (usa o ponto médio).
    Passa pela lei 1.2: >= `cap` do stack efetivo -> all-in. Devolve
    dict(size_bb, mult_lo, mult_hi, mult, is_jam, source)."""
    lo, hi = FOURBET_MULT['ip'] if hero_ip else FOURBET_MULT['oop']
    mult = (lo + hi) / 2.0
    size = mult * float(threebet_to_bb)
    is_jam = commitment_is_jam(size, eff_stack_bb, cap=cap)
    if is_jam:
        size = float(eff_stack_bb)
    return dict(size_bb=size, mult_lo=lo, mult_hi=hi, mult=mult, is_jam=is_jam,
                source='guia')


# ====================================================================================
# §3 CONSTRUÇÃO DA 3BET (source='construcao'): distribuição por stack × opener × posição,
# com papéis value/bluff/call. A FREQUÊNCIA de combo-a-combo não é publicada; devolvemos o
# PAPEL (classe) e as fatias agregadas que a spec deu (jam vs sized; massa de blefe).
# ====================================================================================
_ACTIONS = ('fold', 'call', 'sized', 'all_in')
_RANKS = '23456789TJQKA'

# §3 COMPOSIÇÃO DA 3BET (jam vs sized DENTRO do range que 3beta), por posição e stack.
# Âncoras da spec:
#   - ≤20bb: 3bet = all-in (jam=1).
#   - 20-35bb: jam domina ~70-85% das 3bets (mid 0,775) -> resto sized.
#   - ≥60bb OOP: LINEAR sized (jam=0).  ≥60bb IP: POLARIZADA sized (jam=0).
#   - 35-60bb: TRANSIÇÃO. OOP 99-JJ/AKo/AQ preferem jam, QQ+/AKs sized -> ~meio a meio.
#     IP prefere sized ("sized IP conforme stack"). Os splits de 40bb abaixo são CONSTRUÇÃO
#     (ponto médio de julgamento) e estão marcados PENDENTE p/ a Camille (ver doc).
_JAM_SIZED = {
    True: {   # hero IP
        20:  dict(all_in=1.00, sized=0.00),
        30:  dict(all_in=0.775, sized=0.225),   # jam 70-85% (mid) — faixa publicada
        40:  dict(all_in=0.30, sized=0.70),      # CONSTRUÇÃO/PENDENTE (IP prefere sized)
        100: dict(all_in=0.00, sized=1.00),      # ≥60 IP polarizada = sized
    },
    False: {  # hero OOP (blinds)
        20:  dict(all_in=1.00, sized=0.00),
        30:  dict(all_in=0.775, sized=0.225),   # jam 70-85% (mid) — faixa publicada
        40:  dict(all_in=0.60, sized=0.40),      # HOMOLOG Camille 13/12: jam>sized (jam ~56 combos
                                                 # 99-JJ/AKo/AQ/bdwy-s vs sized ~32 QQ+/AKs/Axs parcial)
        100: dict(all_in=0.00, sized=1.00),      # ≥60 OOP linear = sized
    },
}
_STACK_COLS = (20, 30, 40, 100)

# §3 MASSA DE BLEFE (fração do range que 3beta como blefe) — a spec publica 10-20% p/ deep
# OOP (mid 0,15). HOMOLOG Camille 13/12 (decisão 2): 0,15 é PLACEHOLDER (PENDENTE-S0) SÓ onde
# nem a matemática do §1 nem o overlay de perfil (§7) pinam o valor; o OVERLAY é o controle
# real. Mantido como placeholder marcado — a S0 calibra com a base combo-a-combo do guia.
BLUFF_BASE_FREQ = 0.15   # PENDENTE-S0 (placeholder; ver decisão 2 da homologação)

# §3 AJUSTE POR OPENER: vs UTG o share encolhe ~1/3 e o BLEFE SOME; vs CO/BTN cresce ~1/3;
# âncora: vs UTG ~= metade do vs CO. Modelamos o GATE de blefe por opener (0 vs UTG, cheio
# vs CO/BTN, meio nas intermediárias). O recorte de ~1/3 do VALOR por opener fica PENDENTE
# (não recortamos combos de valor sem a spec dizer QUAIS) — ver doc.
OPENER_BLUFF_GATE = {
    'UTG': 0.0, 'UTG1': 0.0, 'UTG2': 0.0,
    'LJ': 0.5, 'HJ': 0.5, 'MP': 0.5,
    'CO': 1.0, 'BTN': 1.0, 'SB': 1.0,
}

_BLUFF_AXS = {'A2s', 'A3s', 'A4s', 'A5s'}

# §3 (HOMOLOG Camille 13/12, decisão 3) openers EP para o CORTE DE VALOR vs UTG.
_UTG_OPENERS = ('UTG', 'UTG1', 'UTG2')

CONSTRUCTION_NOTE = {
    20: '3bet = all-in; range premium (55+/AJo+/ATs+/KQs/AQ), multiway fora',
    30: 'jam domina ~70-85%; sized residual AA/KK (induzir) + parte dos Axs',
    40: 'sized QQ+/AKs + Axs blefe; 99-JJ/AKo/AQ preferem jam OOP, sized IP',
    100: 'OOP linear (TT+/AQ+/AJs/KQs; Axs blefe 10-20% so vs folder); '
         'IP polarizada (topo QQ+/AK + blockers Axs/Kxs; miolo = CALL)',
}


def _rank_i(r):
    return _RANKS.index(r)


def _interp(a, b, t):
    return a + (b - a) * t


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


def interpolate_composition(hero_ip, stack_bb):
    """Composição jam/sized (dentro do range que 3beta) p/ posição e stack (§3), interpolando
    linearmente entre 20/30/40/100. Clampa nas bordas. Devolve dict(all_in, sized) que soma 1.
    source='construcao'."""
    cols = _JAM_SIZED[bool(hero_ip)]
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
    return {k: _interp(cols[lo][k], cols[hi][k], t) for k in ('all_in', 'sized')}


def combo_is_bluff(combo, hero_ip=False, stack_bb=100):
    """Combo é BLEFE de 3bet por construção (§3): Axs baixo (A2s..A5s) em qualquer faixa;
    + Kxs suited de bloqueador (KTs/KJs) só IP e deep (≥60bb). source='construcao'."""
    c = str(combo).strip()
    if c in _BLUFF_AXS:
        return True
    if bool(hero_ip) and float(stack_bb) >= 60:
        hi, lo, suited, is_pair = parse_combo(c)
        if hi == 'K' and suited and lo in ('T', 'J'):
            return True
    return False


def combo_role_3bet(stack_bb, opener, hero_ip, combo):
    """PAPEL do combo na construção da 3bet (§3) por faixa de stack e posição. Devolve
    'value' | 'bluff' | 'call' | None (fold). NÃO é frequência — é a classe construída.
    Faixas: <35 (curto), 35-60 (médio), >=60 (deep IP polarizada / OOP linear). source='construcao'.

    OBS (§9 PENDENTE): o range EXATO de ≤20bb não é enumerado pela spec; usamos um núcleo
    premium (55+/AJo+/ATs+/KQs/AQ) como construção — ver doc.

    HOMOLOG Camille 13/12 (decisão 3) — CORTE DE VALOR vs UTG: TT e AJs saem do valor linear
    deep (viram call por preço); AQ sai da classe jam a 40bb (vira call); blefe=0 (gate);
    QQ+/AK intocados."""
    hi, lo, suited, is_pair = parse_combo(combo)
    s = float(stack_bb)
    utg = opener in _UTG_OPENERS
    if combo_is_bluff(combo, hero_ip=hero_ip, stack_bb=s):
        return 'bluff'
    if s < 35:                                   # curto: núcleo premium, quase tudo jam
        if is_pair:
            return 'value' if _rank_i(hi) >= _rank_i('5') else None   # 55+
        if hi == 'A':
            if suited:
                return 'value' if _rank_i(lo) >= _rank_i('T') else None   # ATs+
            return 'value' if _rank_i(lo) >= _rank_i('J') else None       # AJo+
        if hi == 'K':
            return 'value' if (suited and _rank_i(lo) >= _rank_i('Q')) else None  # KQs
        return None
    if s < 60:                                   # médio: value 99+/AK/AQ; sized QQ+/AKs, jam resto
        if is_pair:
            return 'value' if _rank_i(hi) >= _rank_i('9') else None   # 99+
        if hi == 'A':
            if _rank_i(lo) >= _rank_i('K'):
                return 'value'                   # AK (s ou o) intocado
            if _rank_i(lo) == _rank_i('Q'):      # AQ: vs UTG sai da classe jam -> call (dec. 3)
                return 'call' if utg else 'value'
            return None
        return None
    # deep >= 60
    if hero_ip:                                  # POLARIZADA: topo value, miolo call, resto fold
        if is_pair:
            if _rank_i(hi) >= _rank_i('Q'):
                return 'value'                   # QQ+
            return 'call'                        # pares médios/baixos flat IP
        if hi == 'A':
            if suited and _rank_i(lo) >= _rank_i('Q'):
                return 'value'                   # AQs/AKs
            if (not suited) and _rank_i(lo) >= _rank_i('K'):
                return 'value'                   # AKo
            if suited and _rank_i(lo) >= _rank_i('T'):
                return 'call'                    # ATs/AJs suited jogáveis flat
            return None
        if suited and _rank_i(hi) >= _rank_i('T') and _rank_i(lo) >= _rank_i('9'):
            return 'call'                        # suited jogáveis (T9s+/JTs/QJs...) flat
        return None
    # deep OOP: LINEAR -> value TT+/AQ+/AJs/KQs. Dec. 3: vs UTG, TT e AJs viram call.
    if is_pair:
        if _rank_i(hi) >= _rank_i('J'):
            return 'value'                       # JJ+ intocado
        if _rank_i(hi) == _rank_i('T'):          # TT: vs UTG sai do valor linear -> call
            return 'call' if utg else 'value'
        return None
    if hi == 'A':
        if suited:
            if _rank_i(lo) >= _rank_i('Q'):
                return 'value'                   # AQs+ intocado
            if _rank_i(lo) == _rank_i('J'):      # AJs: vs UTG sai do valor linear -> call
                return 'call' if utg else 'value'
            return None
        return 'value' if _rank_i(lo) >= _rank_i('Q') else None       # AQo+
    if hi == 'K':
        return 'value' if (suited and _rank_i(lo) >= _rank_i('Q')) else None  # KQs
    return None


# ====================================================================================
# §7 OVERLAY DE PERFIL (muda a DISTRIBUIÇÃO com número; não vira veredito). Perfis alinhados
# a `hud_exploit.classify_villain` (fish/nit/lag/reg) + rótulos da spec.
# ====================================================================================
FIELD_REG = 'reg'                      # 🔵 distribuição-base, sem desvio
FIELD_BOT_OVERFOLDER = 'bot_overfolder'  # 🟡 overfolder -> EXPANDE blefe ao máximo (exploit nº1)
FIELD_STATION = 'station'              # fold to 3bet <35% -> blefe = ZERO
FIELD_FISH = 'fish'                    # 🟣 como station (valor mais grosso)
FIELD_NIT = 'nit'                      # ⬜ blefe funciona, valor afina
FIELD_MANIAC = 'maniac'                # 🟠 (afeta sobretudo a DEFESA §4)
FIELD_FRIEND = 'friend'                # 🔴 amigo/NVT -> NÃO EXISTE 3bet (sobrepõe tudo)
FIELD_UNKNOWN = 'unknown'              # Lei do Field (TRANSVERSAL iii): eixo BLEFE = station
                                       # (blefe OFF vs desconhecido); eixo VALOR = base.

_NO_3BET_FIELDS = (FIELD_FRIEND,)
# Regras DETERMINÍSTICAS de tag (seguem valendo — TRANSVERSAL i). unknown entra aqui pela Lei
# do Field portada do Cash (TRANSVERSAL iii): no eixo do BLEFE, desconhecido = station. No
# eixo do VALOR unknown é base (combo de valor não é tocado -> fica fora desta tupla).
_ZERO_BLUFF_FIELDS = (FIELD_STATION, FIELD_FISH, FIELD_UNKNOWN)
# Perfis cujo efeito é uma MAGNITUDE CONTÍNUA (quanto expande) -> neutralizado p/ a S0
# calibrar (TRANSVERSAL i). Efeito comportamental ZERO; o would-be é LOGADO.
_MAGNITUDE_BLUFF_FIELDS = (FIELD_BOT_OVERFOLDER,)


def _log_effect(effect_log, kind, **info):
    """Registra o efeito que uma MAGNITUDE suprimida (PENDENTE-S0) teria tido, p/ a S0
    calibrar depois. `effect_log` = lista mutável (ou None = não loga)."""
    if effect_log is not None:
        effect_log.append(dict(kind=kind, **info))


def apply_field_overlay(dist, field, *, combo_is_bluff, combo_is_value=False,
                        call_available=True, effect_log=None):
    """Aplica o overlay de perfil (§7) numa distribuição de COMBO sobre `_ACTIONS`.

    REGRAS DETERMINÍSTICAS de tag (valem — TRANSVERSAL i):
      - friend/NVT: sem 3bet -> toda a massa vai p/ fold (anticolisão). Sobrepõe qualquer stat.
      - combo de BLEFE vs station/fish/unknown: blefe -> 0 (massa p/ fold). (unknown no eixo
        do blefe = station, Lei do Field portada — TRANSVERSAL iii; no eixo do valor = base.)

    MAGNITUDES CONTÍNUAS (TRANSVERSAL i) -> NEUTRO (efeito comportamental ZERO), PENDENTE-S0:
      - bot_overfolder EXPANDE o blefe: NÃO aplicamos número; a distribuição fica intacta e o
        efeito que TERIA (massa de fold que viraria 3bet) é LOGADO em `effect_log`.

    Combo de VALOR: no-op (o afinar de valor do nit/overfolder/maniac é magnitude -> S0)."""
    d = {k: float(dist.get(k, 0.0)) for k in _ACTIONS}
    if field in _NO_3BET_FIELDS:
        _log_effect(effect_log, 'no_3bet', field=field, rule='deterministica')
        return {'fold': 1.0, 'call': 0.0, 'sized': 0.0, 'all_in': 0.0}
    if combo_is_bluff:
        tb = d['sized'] + d['all_in']
        if field in _ZERO_BLUFF_FIELDS:
            d['sized'] = 0.0
            d['all_in'] = 0.0
            d['fold'] += tb
            _log_effect(effect_log, 'bluff_off', field=field, rule='deterministica',
                        removed_3bet=tb)
        elif field in _MAGNITUDE_BLUFF_FIELDS:
            # TRANSVERSAL (i): magnitude contínua -> NEUTRO. Loga o would-be (não aplica).
            _log_effect(effect_log, 'bluff_expand_suppressed', field=field,
                        would_add_to_3bet=d['fold'], status='PENDENTE-S0')
    return _normalize(d)


# ====================================================================================
# §8 ICM: as tabelas são chipEV. Perto de bolha/FT o share de 3bet ENCOLHE e o BLEFE SAI
# PRIMEIRO. A DIREÇÃO (blefe primeiro) é a regra; a MAGNITUDE da rampa é contínua ->
# NEUTRA nesta fundação (TRANSVERSAL i), PENDENTE-S0. Efeito comportamental ZERO; o que a
# rampa TERIA cortado é LOGADO p/ a S0 calibrar.
# ====================================================================================
def apply_icm_discount(dist, discount, *, combo_is_bluff, call_available=True,
                       effect_log=None):
    """NEUTRO por desenho (TRANSVERSAL i): não altera a distribuição. Apenas LOGA o would-be
    corte de ICM (blefe sai primeiro: rampa de referência blefe=min(1,2*disc),
    valor=max(0,2*disc-1)). Clampa discount em [0,1]. status='PENDENTE-S0'."""
    d = {k: float(dist.get(k, 0.0)) for k in _ACTIONS}
    f = min(1.0, max(0.0, float(discount)))
    if f > 0:
        would_frac = min(1.0, 2.0 * f) if combo_is_bluff else max(0.0, 2.0 * f - 1.0)
        would_cut = (d['sized'] + d['all_in']) * would_frac
        _log_effect(effect_log, 'icm_cut_suppressed', discount=f,
                    would_cut=would_cut, bluff_first=bool(combo_is_bluff),
                    status='PENDENTE-S0')
    return _normalize(d)


# ====================================================================================
# §8.2 AMOSTRADOR: distribuição -> ação sorteada + registro (determinístico por semente).
# ====================================================================================
def sample_action(dist, *, seed):
    """Sorteia uma ação da distribuição (determinístico por `seed`). Devolve
    (acao, registro) com registro = {distribution, action, seed}.

    TRANSVERSAL (ii): uma linha de solver que soma 0,99 (ou 1,01) fica VERBATIM na origem;
    é AQUI, no sorteio, que `_normalize` reescala — nunca se "corrige" a linha de dados."""
    norm = _normalize(dist)
    rng = random.Random(seed)
    x = rng.random()
    acc = 0.0
    chosen = 'fold'
    for k in _ACTIONS:
        acc += norm.get(k, 0.0)
        if x < acc:
            chosen = k
            break
    return chosen, dict(distribution=norm, action=chosen, seed=seed)


def _normalize(dist):
    d = {k: max(0.0, float(dist.get(k, 0.0))) for k in _ACTIONS}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


# ====================================================================================
# §8 CONTRATO: distribuição -> overlay(§7) -> checagem lei 1.2 -> sorteio -> log.
# ====================================================================================
def decide_3bet(opener, hero_ip, stack_bb, combo, *, field=FIELD_REG, seed=0,
                icm_discount=0.0, open_to_bb=2.2, eff_stack_bb=None):
    """Decisão de 3bet (SOMBRA) p/ um spot/stack/combo. Fluxo (§8):
      1) PAPEL do combo pela construção (§3) -> distribuição base sobre _ACTIONS.
         value -> split sized/all_in pela composição (§3); call -> call; bluff -> 3beta a
         BLUFF_BASE_FREQ*gate(opener) (resto fold); None -> fold.
      2) overlay de perfil (§7) -> desconto de ICM (§8).
      3) checagem lei 1.2 (comprometimento): se o size de referência da 3bet SIZED compromete,
         a massa 'sized' colapsa em 'all_in' (não existe sized-com-opção-de-foldar).
      4) sorteia (semente) e registra.
    Devolve dict: {distribution, action, seed, source, role, spot, stack_bb, combo,
    is_bluff, commitment_jam}. `spot`=(opener, 'IP'/'OOP')."""
    hero_ip = bool(hero_ip)
    pos = 'IP' if hero_ip else 'OOP'
    spot = (opener, pos)
    role = combo_role_3bet(stack_bb, opener, hero_ip, combo)
    is_bluff = combo_is_bluff(combo, hero_ip=hero_ip, stack_bb=stack_bb)
    comp = interpolate_composition(hero_ip, stack_bb)   # all_in/sized sum 1

    d = {'fold': 0.0, 'call': 0.0, 'sized': 0.0, 'all_in': 0.0}
    if role is None:
        d['fold'] = 1.0
    elif role == 'call':
        d['call'] = 1.0
    elif role == 'value':
        d['sized'] = comp['sized']
        d['all_in'] = comp['all_in']
    elif role == 'bluff':
        gate = OPENER_BLUFF_GATE.get(opener, 1.0)
        freq = BLUFF_BASE_FREQ * gate
        d['sized'] = comp['sized'] * freq
        d['all_in'] = comp['all_in'] * freq
        d['fold'] = 1.0 - freq

    # §3 deep IP miolo flata -> call disponível; curto/médio/OOP fecham sem flat (só blinds flat)
    call_av = (role == 'call') or (hero_ip and float(stack_bb) >= 60)

    effects = []
    d = apply_field_overlay(d, field, combo_is_bluff=is_bluff,
                            combo_is_value=(role == 'value'), call_available=call_av,
                            effect_log=effects)
    d = apply_icm_discount(d, icm_discount, combo_is_bluff=is_bluff,
                           call_available=call_av, effect_log=effects)

    # §1.2 comprometimento: se o SIZED de referência compromete, colapsa sized -> all_in.
    commitment_jam = False
    if eff_stack_bb is not None and (d['sized'] > 0):
        ref = threebet_size(open_to_bb, hero_ip, eff_stack_bb)
        if ref['is_jam']:
            commitment_jam = True
            d['all_in'] += d['sized']
            d['sized'] = 0.0

    action, rec = sample_action(d, seed=seed)
    rec.update(source='construcao', role=role, spot=spot, stack_bb=stack_bb,
               combo=combo, is_bluff=is_bluff, commitment_jam=commitment_jam,
               field=field, overlay_effects=effects)
    return rec


def ip_base_mult(hero_ip):
    """Base do size de referência (§2): IP 3x o open; OOP 4x. Doc/referência."""
    return THREEBET_BASE_MULT['ip'] if hero_ip else THREEBET_BASE_MULT['oop']
