"""F65 / F25 — Sidecar de SOMBRA ICM/PKO PÓS-FLOP (greenfield).

O motor pós-flop (`postflop_advisor`) carimba o caveat **ICM_PKO_NOT_APPLIED_POSTFLOP**
(~:473) quando `mode != 'chip_ev'`: hoje o pós-flop NÃO computa ICM/PKO. Este módulo é um
OVERLAY de SOMBRA, PURO e read-only (`execution_allowed=False`), que mede o AJUSTE ICM/PKO
sobre decisões de CALL-OFF pós-flop (hero enfrentando aposta/all-in), pela RÉGUA HOMOLOGADA:

  (1) SOLVER NOS MARGINAIS — o ajuste só morde mãos de FRONTEIRA (top_pair + pares fracos).
      Mão FORTE commita (ICM não folda o nut); AR/draw já folda em chip_ev (sem divergência).
  (2) AGRESSÃO EXTRA SÓ COM PORTÃO DE VILÃO — NÃO transforma call em raise/blefe sem leitura
      de vilão fold-happy. Sem a leitura, o overlay só pode APERTAR (foldar), nunca atacar.
  (3) FREIO vs STATION/DESCONHECIDO — NUNCA afrouxa vs station ou perfil desconhecido.

PKO: o DESCONTO de bounty (afrouxa o call quando o hero COBRE a cabeça) só entra se
`BOUNTY_CHIP_SCALE` estiver CALIBRADO. Hoje é None e NÃO-CALIBRÁVEL do corpus (ver
`docs/frentes_1812/F65_ICM_PKO_POSFLOP_PACOTE_S7.md` §Calibração). Sem calibração: SEM termo
PKO, nota `SEM_CALIBRACAO_PKO`, e o overlay JAMAIS afrouxa por bounty (fail-closed).

NÃO importa nem toca `postflop_advisor` (motor compartilhado). Usa só `icm_rp` (modelo RP de
referência) e, opcionalmente, `suprema_bounty` para o gate de calibração.
"""
from __future__ import annotations

import icm_rp

# Tiers de mão (espelham postflop_advisor._STRONG/_MARGINAL; duplicados de propósito p/ não
# importar o motor). FORTE = commita. FRONTEIRA = sensível a ICM. AR/draw = fold em chip_ev.
STRONG = frozenset({'set', 'trips', 'two_pair', 'overpair', 'straight', 'flush',
                    'full_house', 'quads', 'straight_flush'})
FRONTIER = frozenset({'top_pair', 'second_pair', 'third_pair', 'low_pair', 'underpair'})
AIR = frozenset({'air', 'high_card'})

# Perfis de vilão que PERMITEM agressão extra (portão de vilão). Qualquer outro = sem ataque.
FOLD_HAPPY = frozenset({'nit', 'tight', 'fold_happy', 'passive'})
# Perfis que ACIONAM o freio (nunca afrouxa).
STATION = frozenset({'station', 'calling_station', 'loose_passive'})

EPS = 1e-4


def derive_stage(mtt):
    """Deriva (mode_hint, stage, field_fraction) dos campos MTT vivos (players_left,
    players_total, places_paid). Puro. Devolve stage='mid'/'pre_itm'/'bubble'/'ft' e
    field_fraction em [0,1] (None se faltar dado). NÃO decide o modo final (chip_ev/icm/pko)
    — isso é do chamador — só sugere o estágio de ICM."""
    mtt = mtt or {}
    left = mtt.get('players_left')
    total = mtt.get('players_total')
    paid = mtt.get('places_paid')
    field_fraction = None
    if isinstance(left, (int, float)) and isinstance(total, (int, float)) and total > 0:
        field_fraction = round(max(0.0, min(1.0, left / total)), 4)
    stage = 'mid'
    if isinstance(left, (int, float)):
        if isinstance(paid, (int, float)) and paid > 0:
            if paid < left <= paid * 1.5:
                stage = 'bubble'            # logo acima da bolha = pico de RP
            elif left <= paid * 2:
                stage = 'pre_itm'
        if left <= 9:
            stage = 'ft'                     # mesa final domina
    return dict(stage=stage, field_fraction=field_fraction,
                has_icm_context=bool(field_fraction is not None or
                                     isinstance(paid, (int, float))))


def _table_stacks(seats):
    out = []
    for v in (seats or {}).values():
        if isinstance(v, dict) and isinstance(v.get('stack_bb'), (int, float)) and v['stack_bb'] > 0:
            out.append(float(v['stack_bb']))
    return out


def overlay(*, mode, stage, field_fraction, made,
            hero_stack=None, villain_stack=None, table_stacks=None,
            pot_bb=None, to_call_bb=None, baseline_action=None,
            villain_profile=None, bounty_bb=None, scale_calibrated=False):
    """Overlay ICM/PKO de SOMBRA sobre um spot de CALL-OFF pós-flop.

    Devolve dict com:
      applies            — o overlay teve efeito mensurável (ICM ativo + call-off + dado)
      rp                 — risk premium ICM (frações); 0 em chip_ev
      bounty_pot_fraction— desconto PKO (0 se não-calibrado; nota em notes)
      req_equity_chip    — pot odds puras (limiar chip_ev)
      req_equity_icm     — limiar com ICM(+PKO)
      delta_req          — req_icm − req_chip (positivo = ICM APERTA; negativo = PKO afrouxa)
      ruler_tag          — SOLVER_MARGINAL | COMMIT_STRONG | FOLD_ALREADY_AIR | BRAKE_STATION |
                           NO_READ_NO_EXTRA_AGGRO | INERT_CHIP_EV | INERT_NO_ICM_CTX
      shift              — HOLD | TIGHTEN_CALLOFF_TO_FOLD | LOOSEN_CALLOFF_PKO | ABSTAIN
      notes              — lista (SEM_CALIBRACAO_PKO, etc.)
      execution_allowed  — sempre False (sombra)
    """
    notes = []
    out = dict(applies=False, rp=0.0, bounty_pot_fraction=0.0,
               req_equity_chip=None, req_equity_icm=None, delta_req=0.0,
               ruler_tag=None, shift='HOLD', notes=notes, execution_allowed=False,
               exploratory=True)

    # pot odds (limiar chip_ev)
    pot_odds = None
    if isinstance(to_call_bb, (int, float)) and to_call_bb > 0 \
            and isinstance(pot_bb, (int, float)) and (pot_bb + to_call_bb) > 0:
        pot_odds = round(to_call_bb / (pot_bb + to_call_bb), 4)
    out['req_equity_chip'] = pot_odds

    # Fora de ICM/PKO -> inerte (idêntico ao motor de hoje).
    if mode not in ('icm', 'pko_icm'):
        out['ruler_tag'] = 'INERT_CHIP_EV'
        return out
    if field_fraction is None and stage not in ('bubble', 'ft', 'pre_itm'):
        out['ruler_tag'] = 'INERT_NO_ICM_CTX'
        return out

    rp = icm_rp.risk_premium(mode, stage, hero_stack=hero_stack, villain_stack=villain_stack,
                             to_call_bb=to_call_bb, field_fraction=field_fraction,
                             table_stacks=table_stacks)
    out['rp'] = rp

    # PKO: desconto SÓ com calibração. Fail-closed.
    bpf = 0.0
    if mode == 'pko_icm':
        if scale_calibrated and isinstance(bounty_bb, (int, float)) and bounty_bb > 0:
            bp = icm_rp.bounty_power(bounty_bb, hero_stack=hero_stack, villain_stack=villain_stack,
                                     pot_bb=pot_bb, to_call_bb=to_call_bb)
            bpf = bp['pot_fraction']
            if bp['note']:
                notes.append(bp['note'])
        else:
            notes.append('SEM_CALIBRACAO_PKO')     # nunca afrouxa por bounty não-calibrado
    out['bounty_pot_fraction'] = bpf

    if pot_odds is not None:
        req_icm = icm_rp.required_equity_icm(pot_odds, rp, bounty_pot_fraction=bpf)
        out['req_equity_icm'] = req_icm
        out['delta_req'] = round((req_icm or 0.0) - pot_odds, 4)

    # Régua homologada ------------------------------------------------------------------
    prof = (villain_profile or '').lower()
    callers = {'call', 'check_call', 'call_off', 'check'}
    is_calloff = (baseline_action in callers) or (baseline_action is None and pot_odds is not None)

    if made in STRONG:
        out['ruler_tag'] = 'COMMIT_STRONG'          # ICM não folda o nut
        out['shift'] = 'HOLD'
        return out
    if made in AIR:
        out['ruler_tag'] = 'FOLD_ALREADY_AIR'       # já folda em chip_ev; ICM só reforça
        out['shift'] = 'HOLD'
        return out

    # made é FRONTEIRA (ou None pós-flop sem eval) -> onde o ICM morde.
    out['applies'] = True
    if out['delta_req'] < -EPS:
        # só negativo quando houve desconto PKO real (=> calibrado). Afrouxa SÓ se cobre + não station.
        if prof in STATION or prof == '' or prof == 'unknown':
            out['ruler_tag'] = 'BRAKE_STATION'
            out['shift'] = 'HOLD'                    # freio: não afrouxa vs station/desconhecido
        else:
            out['ruler_tag'] = 'SOLVER_MARGINAL'
            out['shift'] = 'LOOSEN_CALLOFF_PKO'
        return out
    if out['delta_req'] > EPS and is_calloff and made in FRONTIER:
        out['ruler_tag'] = 'SOLVER_MARGINAL'
        out['shift'] = 'TIGHTEN_CALLOFF_TO_FOLD'    # ICM aperta o call-off marginal
        return out
    out['ruler_tag'] = 'SOLVER_MARGINAL'
    out['shift'] = 'HOLD'
    return out


def overlay_from_state(state, advice, *, mode=None, scale_calibrated=False, bounty_bb=None):
    """Conveniência: extrai os campos do `state` (to_table_state) + `advice` (recommended/made)
    e chama overlay(). `mode` default deriva do estágio (ft/bubble -> pko_icm se PKO, senão icm).
    PURO. Não decide armar nada."""
    seats = state.get('seats') or {}
    hero = seats.get('hero') or {}
    hero_stack = hero.get('stack_bb')
    mtt = state.get('mtt') or {}
    dv = derive_stage(mtt)
    stage, field_fraction = dv['stage'], dv['field_fraction']
    pot_bb = (state.get('pot') or {}).get('pot_bb')
    to_call_bb = (state.get('to_call') or {}).get('to_call_bb')
    # vilão agressor: maior stack vilão como proxy de quem aposta (conservador p/ cobertura)
    vstacks = [v.get('stack_bb') for k, v in seats.items()
               if k != 'hero' and isinstance(v, dict) and isinstance(v.get('stack_bb'), (int, float))]
    villain_stack = max(vstacks) if vstacks else None
    if mode is None:
        is_pko = any(isinstance(v.get('bounty_raw'), (int, float)) for v in seats.values()
                     if isinstance(v, dict)) or isinstance(mtt.get('bounty_base'), (int, float))
        if is_pko:
            mode = 'pko_icm' if stage in ('ft', 'bubble') else 'pko'
        else:
            mode = 'icm' if stage in ('ft', 'bubble', 'pre_itm') else 'chip_ev'
        # pko puro (sem aperto ICM) não usa risk_premium; trata como chip_ev p/ o RP, mas marca pko
        if mode == 'pko':
            mode = 'chip_ev'
    return overlay(mode=mode, stage=stage, field_fraction=field_fraction,
                   made=(advice or {}).get('made'),
                   hero_stack=hero_stack, villain_stack=villain_stack,
                   table_stacks=_table_stacks(seats), pot_bb=pot_bb, to_call_bb=to_call_bb,
                   baseline_action=(advice or {}).get('recommended'),
                   villain_profile=(advice or {}).get('villain_profile'),
                   bounty_bb=bounty_bb, scale_calibrated=scale_calibrated)
