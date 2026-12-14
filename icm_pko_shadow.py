"""Sidecar de AJUSTE ICM+PKO EM SOMBRA (caça a bounty) — IMPACTO ZERO na decisão viva.
Eduardo 14/12, spec Camille "ICM + PKO (caça a bounty) — COMPLETA".

O cérebro segue decidindo EXATAMENTE como hoje. Este módulo só OBSERVA: em todo spot de
modo ICM/PKO (`icm`/`pko`/`pko_icm`) com política amostrável (`result['mix']`), computa EM
PARALELO a distribuição AJUSTADA por ICM/PKO e a REGISTRA — SEM tocar em
`recommended`/`mix`/`sizing`. Nada é armado.

CONTRATO DO MOTOR (spec §6, à risca): a spec chipEV produz a distribuição → o ajuste ICM/PKO
entra como MULTIPLICADOR DOCUMENTADO sobre essa distribuição (cada fator registra
{name, origin: 'icm'|'bounty', value, reason, action}) → lei do comprometimento → sorteio
(ação amostrada da AJUSTADA sob semente reproduzível) → log com o ajuste EXPLÍCITO → o auditor
separa a frequência com/sem bounty e com/sem pressão ICM. NENHUM ajuste invisível.

SEMÂNTICA (spec §§1-3), expressa como multiplicadores (NÃO inventa ranges — só reescala a
distribuição que já existe):
  • ICM é RESTRIÇÃO: perto de bolha/FT, comprometer ficha custa caro -> multiplicador < 1
    nos pesos de COMMIT (call/raise/all_in); o CALL-OFF (pagar all-in) é a ação mais punida
    -> penalidade extra em 'call' quando o spot é call-off. Fonte do RP: `icm_rp.risk_premium`.
  • BOUNTY só existe PARA QUEM COBRE o all-in do vilão -> sem cobertura, fator = 1.0 (neutro),
    volta ao chipEV/ICM puro. Com cobertura, o call-off/coleta ALARGA -> multiplicador > 1 em
    'call'/'all_in', crescendo com (bounty ÷ pote). Fonte: `icm_rp.bounty_power`.
  • PRECEDÊNCIA ratificada: gate -> ICM como RESTRIÇÃO -> exploit. A base já vem gated/exploit
    do motor (é o `mix`); aqui se aplica a camada ICM/PKO POR CIMA, documentada.

GAP DE DADOS DECLARADO (spec §5): bounty atual por jogador / cobertura / estrutura / payouts
NÃO são dado estruturado do motor hoje (percepção a construir). "Sem esses dados, esta spec é
papel." Quando faltam, a sombra registra o baseline (fatores de bounty neutros = 1.0) e marca
`data_gap=['bounty', ...]`. O sidecar FUNCIONA em sombra mesmo com o gap: loga o que dá, nomeia
o que falta. ARMAR depende de fechar a Fase 0 (banco de mãos/HUD) + percepção de bounty.

Kill-switch: LIGADO por padrão. DESLIGA com NVT_ICM_PKO_SHADOW ∈ {0,off,false,no,nao,disable}.

PURO: não captura tela nem clica; consome `icm_rp` (não duplica a matemática). Nunca levanta.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

import icm_rp

DEFAULT_LOG = os.path.join('logs', 'shadow', 'icm_pko.jsonl')

_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

# Modos em que o ajuste ICM/PKO morde. chip_ev puro NÃO entra (não há o que reescalar).
_ICM_PKO_MODES = ('icm', 'pko', 'pko_icm')
_ICM_MODES = ('icm', 'pko_icm')
_PKO_MODES = ('pko', 'pko_icm')

# Famílias de ação (espelha a doutrina do motor).
_COMMIT = ('call', 'raise', 'bet', 'all_in', 'three_bet', 'four_bet', 'squeeze', 'shove', 'jam')
_CALL_LIKE = ('call',)
_COLLECT = ('call', 'all_in', 'shove', 'jam')     # ações que PAGAM/colhem o bounty do coberto

# --- Constantes do modelo de multiplicador (documentadas, bounded) -----------------------
# ICM: quanto o RP encolhe o peso de COMMIT. mult = clamp(1 - W*rp, floor). rp ∈ [0, RP_CAP=0.30].
ICM_COMMIT_WEIGHT = 2.0       # rp=0.30 -> 1 - 0.6 = 0.40
ICM_COMMIT_FLOOR = 0.30       # nunca zera o commit (sombra conservadora)
ICM_CALLOFF_EXTRA = 0.75      # penalidade EXTRA em 'call' no call-off (ação mais punida)
# BOUNTY: quanto o pote-fração do bounty ALARGA a coleta. mult = 1 + W*pot_fraction (bounded).
BOUNTY_WIDEN_WEIGHT = 1.0
BOUNTY_WIDEN_CAP = 2.0        # teto do alargamento por bounty


def shadow_enabled(env=None):
    """A sombra ICM/PKO deve gravar? True por padrão; False só com NVT_ICM_PKO_SHADOW de
    desligamento explícito."""
    env = env if env is not None else os.environ
    val = str(env.get('NVT_ICM_PKO_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def is_icm_pko_spot(mode):
    """O modo é ICM/PKO (há ajuste a estudar)? chip_ev puro não entra."""
    return mode in _ICM_PKO_MODES


def _norm_cards(hero_cards):
    if hero_cards is None:
        return None
    if isinstance(hero_cards, (list, tuple)):
        return ''.join(str(c) for c in hero_cards)
    return str(hero_cards)


def _normalize_mix(mix):
    """`mix` -> [{action, frequency}] normalizado (soma 1.0). Aceita 'frequency'/'freq'.
    Soma 0 -> []."""
    out, total = [], 0.0
    for it in (mix or []):
        if not isinstance(it, dict):
            continue
        act = it.get('action')
        if not act:
            continue
        f = it.get('frequency')
        if f is None:
            f = it.get('freq')
        try:
            f = float(f)
        except (TypeError, ValueError):
            continue
        if f < 0:
            continue
        out.append({'action': act, 'frequency': f})
        total += f
    if total <= 0:
        return []
    for it in out:
        it['frequency'] = it['frequency'] / total
    return out


def _spot_seed(*, hero_cards, hero_pos, stack_bb, spot, mode, stage):
    """Semente determinística e estável por identidade do spot (reproduzível no replay)."""
    stk = str(int(round(stack_bb))) if isinstance(stack_bb, (int, float)) else ''
    sp = spot if isinstance(spot, dict) else {}
    key = '|'.join(str(x) for x in (
        _norm_cards(hero_cards) or '', hero_pos or '', stk,
        sp.get('spot') or '', sp.get('opener') or '', sp.get('callers') or 0,
        mode or '', stage or ''))
    return int(hashlib.sha256(key.encode('utf-8')).hexdigest()[:8], 16)


def sample_action(mix, seed):
    """Sorteia UMA ação da distribuição (normalizada) com random.Random(seed). None se vazia."""
    norm = _normalize_mix(mix)
    if not norm:
        return None
    r = random.Random(seed).random()
    acc = 0.0
    for it in norm:
        acc += it['frequency']
        if r < acc:
            return it['action']
    return norm[-1]['action']


def _is_commit(action):
    a = (action or '').lower().replace('-', '_')
    if a in _COMMIT:
        return True
    return any(k in a for k in ('raise', 'bet', 'call', 'all_in', 'shove', 'jam', 'squeeze'))


def _is_collect(action):
    a = (action or '').lower().replace('-', '_')
    if a in _COLLECT:
        return True
    return any(k in a for k in ('call', 'all_in', 'shove', 'jam'))


def compute_factors(base_policy, *, mode, stage, spot=None, hero_stack=None,
                    villain_stack=None, to_call_bb=None, pot_bb=None, bounty_bb=None,
                    field_fraction=None, table_stacks=None):
    """Multiplicadores ICM/PKO por ação sobre a `base_policy` (chipEV/gated). Devolve
    (mult_por_acao, lista_de_fatores, contexto). CONSOME `icm_rp` (não duplica matemática).

    contexto: {rp, bounty_covers, bounty_pot_fraction, is_calloff, icm_pressure, has_bounty,
               data_gap}. Fatores documentados: {name, origin, value, reason, action}."""
    mult = {it['action']: 1.0 for it in base_policy}
    factors = []
    data_gap = []

    is_calloff = bool(isinstance(spot, dict) and (
        spot.get('spot') == 'vs_open_shove' or spot.get('allin')
        or (isinstance(to_call_bb, (int, float)) and isinstance(hero_stack, (int, float))
            and hero_stack > 0 and to_call_bb >= 0.6 * hero_stack)))

    # --- ICM (restrição) -----------------------------------------------------------------
    rp = 0.0
    icm_pressure = False
    if mode in _ICM_MODES:
        rp = icm_rp.risk_premium(mode, stage, hero_stack=hero_stack, villain_stack=villain_stack,
                                 to_call_bb=to_call_bb, field_fraction=field_fraction,
                                 table_stacks=table_stacks)
        icm_pressure = (stage in ('ft', 'bubble')
                        or (isinstance(field_fraction, (int, float)) and field_fraction <= 0.25))
        if rp > 0:
            commit_mult = max(ICM_COMMIT_FLOOR, 1.0 - ICM_COMMIT_WEIGHT * rp)
            for a in list(mult):
                if _is_commit(a):
                    m = commit_mult
                    reason = 'ICM_RESTRICAO_COMMIT rp=%.4f' % rp
                    if is_calloff and a.lower() == 'call':
                        m *= ICM_CALLOFF_EXTRA       # call-off = ação mais punida
                        reason = 'ICM_RESTRICAO_CALLOFF rp=%.4f x%.2f' % (rp, ICM_CALLOFF_EXTRA)
                    mult[a] *= m
                    factors.append(dict(name='icm_commit', origin='icm', value=round(m, 4),
                                        reason=reason, action=a))

    # --- BOUNTY (só p/ quem COBRE) -------------------------------------------------------
    bounty_covers, bounty_pf = False, 0.0
    if mode in _PKO_MODES:
        if not (isinstance(bounty_bb, (int, float)) and bounty_bb > 0):
            data_gap.append('bounty')                # §5: percepção a construir
        else:
            bp = icm_rp.bounty_power(bounty_bb, hero_stack=hero_stack,
                                     villain_stack=villain_stack, pot_bb=pot_bb,
                                     to_call_bb=to_call_bb)
            bounty_covers = bool(bp.get('covers'))
            bounty_pf = float(bp.get('pot_fraction') or 0.0)
            if not bounty_covers:
                # Sem cobertura -> bounty neutro (spec §1). Registra o motivo, sem alterar peso.
                factors.append(dict(name='bounty_neutral', origin='bounty', value=1.0,
                                    reason=bp.get('note') or 'SEM_COBERTURA', action=None))
            elif bounty_pf > 0:
                widen = min(BOUNTY_WIDEN_CAP, 1.0 + BOUNTY_WIDEN_WEIGHT * bounty_pf)
                for a in list(mult):
                    if _is_collect(a):               # call-off/coleta alarga com o bounty
                        mult[a] *= widen
                        factors.append(dict(name='bounty_widen', origin='bounty',
                                            value=round(widen, 4),
                                            reason='BOUNTY_ALARGA_COLETA pf=%.4f' % bounty_pf,
                                            action=a))
    if isinstance(villain_stack, (int, float)) is False and mode in _ICM_PKO_MODES:
        data_gap.append('villain_stack')             # cobertura/RP par-a-par incompletos sem ele

    ctx = dict(rp=round(rp, 4), bounty_covers=bounty_covers,
               bounty_pot_fraction=round(bounty_pf, 4), is_calloff=is_calloff,
               icm_pressure=icm_pressure,
               has_bounty=bool(bounty_covers and bounty_pf > 0),
               data_gap=sorted(set(data_gap)))
    return mult, factors, ctx


def apply_factors(base_policy, mult):
    """Aplica os multiplicadores por ação à distribuição base e RENORMALIZA. Se tudo zerar
    (impossível com floor>0), devolve a base. Pura."""
    weighted = []
    total = 0.0
    for it in base_policy:
        w = it['frequency'] * float(mult.get(it['action'], 1.0))
        weighted.append({'action': it['action'], 'frequency': w})
        total += w
    if total <= 0:
        return [dict(it) for it in base_policy]
    for it in weighted:
        it['frequency'] = round(it['frequency'] / total, 6)
    return weighted


def build_record(result, *, mode, stage=None, spot=None, table_state=None, hero_cards=None,
                 bounty_bb=None, field_fraction=None, seed=None, ts=None):
    """DecisionRecord de sombra ICM/PKO (sem gravar). None se não é modo ICM/PKO ou sem
    política amostrável (status != ADVICE / mix vazio). PURO."""
    if not isinstance(result, dict) or not is_icm_pko_spot(mode):
        return None
    if result.get('status') != 'ADVICE':
        return None
    base = _normalize_mix(result.get('mix'))
    if not base:
        return None

    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    seats = table_state.get('seats') or {}
    hero_seat = seats.get('hero') or {}
    hero_stack = hero_seat.get('stack_bb')
    to_call_bb = (table_state.get('to_call') or {}).get('to_call_bb')
    pot_bb = (table_state.get('pot') or {}).get('pot_bb')
    # Stack do vilão (opener), se o spot o nomeia e o assento é mapeável.
    villain_stack = None
    if isinstance(spot, dict) and spot.get('opener'):
        vseat = next((s for s, p in positions.items() if p == spot['opener']), None)
        if vseat:
            villain_stack = (seats.get(vseat) or {}).get('stack_bb')
    table_stacks = [s.get('stack_bb') for s in seats.values()
                    if isinstance(s, dict) and isinstance(s.get('stack_bb'), (int, float))]
    # bounty_bb: explícito > table_state. (Hoje normalmente ausente -> data_gap, spec §5.)
    if bounty_bb is None:
        bounty_bb = table_state.get('bounty_bb')
    if field_fraction is None:
        field_fraction = table_state.get('field_fraction')

    mult, factors, ctx = compute_factors(
        base, mode=mode, stage=stage, spot=spot, hero_stack=hero_stack,
        villain_stack=villain_stack, to_call_bb=to_call_bb, pot_bb=pot_bb,
        bounty_bb=bounty_bb, field_fraction=field_fraction, table_stacks=table_stacks)
    adjusted = apply_factors(base, mult)

    if seed is None:
        env_seed = os.environ.get('NVT_ICM_PKO_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero_cards=hero_cards, hero_pos=hero_pos, stack_bb=hero_stack,
                          spot=spot, mode=mode, stage=stage)

    sampled_base = sample_action(base, seed)
    sampled_adj = sample_action(adjusted, seed)
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'icm_pko_shadow',
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': hero_pos,
        'stack_bb': hero_stack,
        'villain_stack_bb': villain_stack,
        'to_call_bb': to_call_bb,
        'pot_bb': pot_bb,
        'bounty_bb': bounty_bb,
        'spot': spot.get('spot') if isinstance(spot, dict) else None,
        'opener': spot.get('opener') if isinstance(spot, dict) else None,
        'recommended': result.get('recommended'),
        'validated': result.get('validated'),
        'policy_base': base,              # distribuição chipEV/gated (a POLÍTICA base)
        'policy_adjusted': adjusted,      # distribuição após o ajuste ICM/PKO
        'factors': factors,              # cada multiplicador DOCUMENTADO (nenhum invisível)
        'context': ctx,                  # rp, cobertura/bounty, pressão ICM, data_gap
        'sampled_base': sampled_base,    # ação sorteada da base (contraste)
        'sampled_action': sampled_adj,   # ação sorteada da AJUSTADA sob a semente
        'seed': seed,
    }


def _abstention_reason(result):
    """Por que o motor NÃO produziu política amostrável neste spot ICM/PKO? Devolve a string
    do MOTIVO, ou None se há política (não é abstenção)."""
    if not isinstance(result, dict):
        return None
    status = result.get('status')
    if status != 'ADVICE':
        return 'status=%s' % status
    if result.get('recommended') is None:
        return 'recommended=None'
    if not _normalize_mix(result.get('mix')):
        return 'sem_mix_amostravel'
    return None


def build_abstention(result, *, mode, stage=None, spot=None, table_state=None, hero_cards=None,
                     ts=None):
    """Registro de ABSTENÇÃO do motor (kind='abstention') p/ o MAPA DE COBERTURA: o modo É
    ICM/PKO mas o motor não tem opinião acionável. Separado do audit de política. None se o
    modo não é ICM/PKO ou se há política."""
    if not isinstance(result, dict) or not is_icm_pko_spot(mode):
        return None
    reason = _abstention_reason(result)
    if reason is None:
        return None
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    hero_seat = (table_state.get('seats') or {}).get('hero') or {}
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'abstention',
        'motor': 'icm_pko',
        'reason': reason,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': hero_pos,
        'stack_bb': hero_seat.get('stack_bb'),
        'spot': spot.get('spot') if isinstance(spot, dict) else None,
        'opener': spot.get('opener') if isinstance(spot, dict) else None,
        'status': result.get('status'),
        'recommended': result.get('recommended'),
    }


def log_decision(result, *, mode, stage=None, spot=None, table_state=None, hero_cards=None,
                 bounty_bb=None, field_fraction=None, path=DEFAULT_LOG, seed=None, ts=None,
                 env=None):
    """Grava UM registro de sombra ICM/PKO. Em modo ICM/PKO: a POLÍTICA ajustada
    (kind='icm_pko_shadow') quando há mix; senão a ABSTENÇÃO (kind='abstention', com motivo)
    p/ o mapa de cobertura. Fora de ICM/PKO: nada. Devolve o registro, ou None. NUNCA levanta
    e NUNCA altera `result` (sombra pura)."""
    try:
        if not shadow_enabled(env):
            return None
        rec = build_record(result, mode=mode, stage=stage, spot=spot, table_state=table_state,
                           hero_cards=hero_cards, bounty_bb=bounty_bb,
                           field_fraction=field_fraction, seed=seed, ts=ts)
        if rec is None:
            rec = build_abstention(result, mode=mode, stage=stage, spot=spot,
                                   table_state=table_state, hero_cards=hero_cards, ts=ts)
        if rec is None:
            return None
        if path:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        return rec
    except Exception:   # noqa: BLE001 — sombra nunca quebra a decisão viva
        return None


def load_records(path=DEFAULT_LOG):
    """Todos os registros de sombra ICM/PKO do JSONL (mais recente por último)."""
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows
