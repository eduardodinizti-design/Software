"""AUTO-DETECÇÃO de ESTÁGIO ICM / BOLHA para a Suprema (puro, testável, sem I/O).

PROBLEMA QUE RESOLVE (Eduardo, 28/11): o caminho de decisão da Suprema
(`assistir_suprema.make_on_state` -> `decide_and_plan` -> `advise_from_suprema`)
sempre passava `mode='chip_ev', stage='mid'` RETO (defaults do `suprema_agente.py`).
A auto-detecção de bolha (`tournament_context`) só existia no caminho do PPPoker/crop
(`table_advisor.advise_table`), NUNCA na Suprema. Logo o Henrique seguia jogando
chip-EV perto da bolha de ITM — "sem medo de cair" — com o mesmo range de call/3bet.

Os DADOS da bolha JÁ chegam no estado (`SupremaTable.mtt`, de `suprema_state._gameinfo`):
  players_left  <- game_info.playerCount
  places_paid   <- game_info.mttprizecount
  avg_stack     <- game_info.avgStack       (em FICHAS)
  players_total <- game_info.totalPlayerCount
Distância da bolha = players_left - places_paid (ex. captura real 28/25 = 3 da bolha).

ESTE módulo é a função PURA que recebe esse contexto + o stack do herói (em BB) e devolve
`(mode, stage, pressure)`. A FIAÇÃO fica em `assistir_suprema` (auto-sobrescreve o mode/
stage antes de chamar `advise_from_suprema`, respeitando override manual).

--------------------------------------------------------------------------------------
REGRA ESTRATÉGICA (Eduardo) — perto da bolha de ITM:
  - Stack VULNERÁVEL (curto/médio, abaixo da média, que pode cair): jogar SÓLIDO, GARANTIR
    ITM — apertar call/3bet, evitar stack-off marginal. "Medo de cair" é correto.
  - CHIP LEADER / stack grande: ATACAR os médios (eles pagam o risk premium; o CL explora).
  - Longe da bolha: chip-EV normal.

COMO A REGRA É EXECUTADA (quem faz o quê):
  O `mode`/`stage` que este módulo devolve são o GRANDE interruptor: com `mode='icm'`,
  `stage='bubble'`, o `PreflopAdvisor` troca para os NÓS ICM (HRC chip+ICM, buckets 10-100bb,
  stages pre_itm/bubble/ft) que são MAIS APERTADOS que os chip-EV; e dentro desse caminho o
  próprio advisor já classifica o SPREAD de stacks da mesa (`infer_spread`) e o `icm_rp`
  aplica o coverage_factor + ft_rank_factor — ou seja, o CHIP LEADER recebe RP BAIXO (cobre
  todos, extrapola) e o stack coberto/médio recebe RP CHEIO (aperta). A ASSIMETRIA
  vulnerável-vs-CL EMERGE do engine; este módulo só a liga e ROTULA (campo `pressure`).
  Em torneio PKO, `advise_from_suprema` ainda converte icm->pko_icm / chip_ev->pko pela
  própria leitura de bounty; passar `stage='bubble'/'ft'` é o que faz virar pko_ICM (ICM entra).

LIMIARES (documentados; stacks em BB, distância em nº de jogadores):
  bubble_window = max(BUBBLE_ABS_MIN=3, ceil(BUBBLE_FIELD_FRAC=0.10 * places_paid))
    -> "bolha" quando 1 <= dist <= bubble_window (ex. 25 pagos -> janela 3; 28/25=3 = bolha).
  near_window   = max(2*bubble_window, ceil(NEAR_FIELD_FRAC=0.30 * places_paid))
    -> "pré-ITM / near money" quando bubble_window < dist <= near_window.
  FT: alive <= ft_size (default 9)  -> stage='ft' (2º pico de pressão ICM).
  ITM pós-bolha (dist <= 0) e ainda multi-mesa: stage='mid' com mode='icm' LEVE
    (bolha estourou -> RP despenca, mas pay jumps continuam; icm/mid tem RP base ~3,5% = leve).
  Longe (dist > near_window): chip-EV, salvo field_fraction <= ICM_FROM_FIELD_FRAC (0.50),
    quando liga icm/mid leve (estudo da skill: ICM a partir de ~50% do field = melhor ROI).
  heads-up (alive==2) / vencedor (alive==1): chip-EV puro (skill).

VULNERABILIDADE (rótulo em `pressure`, stacks em BB):
  ratio = hero_stack_bb / avg_stack_bb
  'chip_leader'  ratio >= CL_RATIO (1.8)
  'vulnerable'   ratio <= VULN_RATIO (1.0)  (abaixo/na média = "pode cair")
  'medium'       entre os dois
  Sem dados de stack -> 'unknown'. Fora da zona de pressão ICM -> 'none'.
"""
from __future__ import annotations

import math
import os

# --- limiares de DISTÂNCIA da bolha (nº de jogadores) ---------------------------------
BUBBLE_ABS_MIN = 3            # piso absoluto da janela de bolha (casa com 28/25=3 real)
BUBBLE_FIELD_FRAC = 0.10      # ou ~10% dos lugares pagos
NEAR_FIELD_FRAC = 0.30        # near money / pré-ITM
DEFAULT_FT_SIZE = 9
ICM_FROM_FIELD_FRAC = 0.50    # liga ICM leve a partir de 50% do field restante (skill)

# --- limiares de VULNERABILIDADE (stack do herói em BB vs média) -----------------------
CL_RATIO = 1.8               # >= 1.8x a média = chip leader (ataca)
VULN_RATIO = 1.0             # <= 1.0x a média = vulnerável (aperta, garante ITM)

# rótulos de pressure
P_CHIP_LEADER = 'chip_leader'
P_VULNERABLE = 'vulnerable'
P_MEDIUM = 'medium'
P_UNKNOWN = 'unknown'
P_NONE = 'none'

ENV_DISABLE = 'NVT_SUPREMA_AUTO_STAGE'   # =0/off/false desliga a auto-detecção na fiação


def _num(x):
    return x if isinstance(x, (int, float)) and not isinstance(x, bool) else None


def bubble_window(places_paid):
    """Janela (em nº de jogadores) que conta como BOLHA, dado o nº de lugares pagos."""
    pp = _num(places_paid)
    if pp is None or pp <= 0:
        return BUBBLE_ABS_MIN
    return max(BUBBLE_ABS_MIN, math.ceil(BUBBLE_FIELD_FRAC * pp))


def near_window(places_paid):
    """Janela que conta como NEAR MONEY / pré-ITM (acima da bolha)."""
    bw = bubble_window(places_paid)
    pp = _num(places_paid)
    frac = math.ceil(NEAR_FIELD_FRAC * pp) if (pp and pp > 0) else 0
    return max(2 * bw, frac)


def classify_pressure(hero_stack_bb, avg_stack_bb):
    """Rótulo de vulnerabilidade do stack do herói + o ratio. 'unknown' sem dados."""
    h = _num(hero_stack_bb)
    a = _num(avg_stack_bb)
    if h is None or a is None or a <= 0:
        return P_UNKNOWN, None
    ratio = round(h / a, 3)
    if ratio >= CL_RATIO:
        return P_CHIP_LEADER, ratio
    if ratio <= VULN_RATIO:
        return P_VULNERABLE, ratio
    return P_MEDIUM, ratio


def classify_stage(players_left, places_paid, *, hero_stack_bb=None, avg_stack_bb=None,
                   players_total=None, ft_size=DEFAULT_FT_SIZE):
    """Núcleo PURO. Recebe o contexto de MTT + stack do herói (BB) e devolve um dict:

        mode:    'chip_ev' | 'icm' | None   (None = dados insuficientes, mantenha o default)
        stage:   'mid' | 'pre_itm' | 'bubble' | 'ft' | None
        pressure: {class, stack_ratio, hero_stack_bb, avg_stack_bb}
        bubble_distance, field_fraction, reason

    Nunca levanta exceção; dados faltando -> mode/stage None (sinal 'não sei, não mexe')."""
    pl = _num(players_left)
    pp = _num(places_paid)
    ft = int(ft_size or DEFAULT_FT_SIZE)
    pr_class, pr_ratio = classify_pressure(hero_stack_bb, avg_stack_bb)
    pressure = dict(cls=pr_class, stack_ratio=pr_ratio,
                    hero_stack_bb=_num(hero_stack_bb), avg_stack_bb=_num(avg_stack_bb))
    tot = _num(players_total)
    field_fraction = (round(pl / tot, 4) if (pl and tot and tot > 0) else None)

    out = dict(mode=None, stage=None, pressure=pressure,
               bubble_distance=None, field_fraction=field_fraction, reason=None)

    if pl is None or pl <= 0:
        out['reason'] = 'SEM_PLAYERS_LEFT'
        return out

    # Mesa final / curtíssimo primeiro (independe de places_paid).
    if pl == 1:
        out.update(mode='chip_ev', stage='mid', reason='VENCEDOR')
        pressure['cls'] = P_NONE
        return out
    if pl == 2:
        out.update(mode='chip_ev', stage='mid', reason='HEADS_UP_CHIP_EV')
        pressure['cls'] = P_NONE
        return out
    if pl <= ft:
        out.update(mode='icm', stage='ft', reason='MESA_FINAL')
        return out

    if pp is None or pp <= 0:
        # multi-mesa sem saber os pagos -> não dá p/ medir a bolha. Mantém default.
        out['reason'] = 'SEM_PLACES_PAID'
        return out

    dist = int(pl - pp)
    out['bubble_distance'] = dist
    bw = bubble_window(pp)
    nw = near_window(pp)

    if dist <= 0:
        # Já no dinheiro (bolha estourou), ainda multi-mesa -> ICM LEVE (icm/mid), pay jumps.
        out.update(mode='icm', stage='mid', reason='ITM_POS_BOLHA_ICM_LEVE')
        return out
    if dist <= bw:
        out.update(mode='icm', stage='bubble', reason='BOLHA_dist%d<=janela%d' % (dist, bw))
        return out
    if dist <= nw:
        out.update(mode='icm', stage='pre_itm', reason='NEAR_MONEY_dist%d<=janela%d' % (dist, nw))
        return out

    # Longe da bolha: chip-EV, salvo field pequeno o bastante p/ ICM leve.
    if field_fraction is not None and field_fraction <= ICM_FROM_FIELD_FRAC:
        out.update(mode='icm', stage='mid',
                   reason='LONGE_MAS_FIELD<=%.0f%%_ICM_LEVE' % (ICM_FROM_FIELD_FRAC * 100))
        return out
    out.update(mode='chip_ev', stage='mid', reason='LONGE_CHIP_EV')
    return out


def auto_enabled():
    """Auto-detecção LIGADA por default; desliga via env NVT_SUPREMA_AUTO_STAGE in {0,off,false,no}."""
    v = str(os.environ.get(ENV_DISABLE, '')).strip().lower()
    return v not in ('0', 'off', 'false', 'no', 'nao', 'não')


def decide_for_table(table, *, mode, stage):
    """ADAPTADOR p/ a fiação: dado um `SupremaTable` vivo e o (mode, stage) que o caller
    pediu, devolve (eff_mode, eff_stage, info). Regras:

      - Se a auto-detecção está DESLIGADA (env) -> devolve o pedido intacto.
      - Se o caller FORÇOU um mode/stage != default ('chip_ev'/'mid') -> RESPEITA (override
        manual; não auto-sobrescreve). O default do suprema_agente é ('chip_ev','mid'), então
        esse par é o SINAL de "auto".
      - Caso ('chip_ev','mid') e auto ligado: classifica pela table.mtt viva + stack do herói
        e, se der p/ classificar (mode != None), sobrescreve. Senão mantém o pedido.

    `info` carrega o resultado de classify_stage (p/ log/telemetria), ou None se não aplicou.
    NUNCA levanta exceção."""
    req = dict(mode=mode, stage=stage)
    try:
        if not auto_enabled():
            return mode, stage, dict(applied=False, reason='AUTO_OFF', requested=req)
        # Override manual: qualquer coisa diferente do default é respeitada.
        if not (mode == 'chip_ev' and stage == 'mid'):
            return mode, stage, dict(applied=False, reason='OVERRIDE_MANUAL', requested=req)
        mtt = getattr(table, 'mtt', None) or {}
        bb = None
        try:
            bb = table.bb()
        except Exception:
            bb = None
        hero_stack_bb = None
        try:
            hs = table.players.get(table.hero_seat, {}).get('coins') if table.hero_seat is not None else None
            if _num(hs) is not None and _num(bb) and bb > 0:
                hero_stack_bb = hs / bb
        except Exception:
            hero_stack_bb = None
        avg_stack_bb = None
        avg = _num(mtt.get('avg_stack'))
        if avg is not None and _num(bb) and bb > 0:
            avg_stack_bb = avg / bb
        info = classify_stage(mtt.get('players_left'), mtt.get('places_paid'),
                              hero_stack_bb=hero_stack_bb, avg_stack_bb=avg_stack_bb,
                              players_total=mtt.get('players_total'))
        info['requested'] = req
        if info.get('mode') is None:
            info['applied'] = False
            return mode, stage, info
        info['applied'] = True
        return info['mode'], info['stage'], info
    except Exception as e:                       # noqa: BLE001 — a fiação nunca derruba o vivo
        return mode, stage, dict(applied=False, reason='ERRO:%s' % e, requested=req)
