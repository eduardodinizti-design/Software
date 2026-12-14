"""OVERLAY HUD/TAGS + ICM da C-BET OOP (PARTE A) e da DEFESA DO BB (PARTE B) — fundação v1,
spec Henrique MTT 13/12.

Compartilhado pelas duas pontas (`cbet_oop_policy` e `bb_defense_policy`) DENTRO desta branch
(não importamos de outras branches). EM SOMBRA, impacto em decisão = ZERO.

CAMADA HUD/TAGS (lei do Eduardo — a tag MANUAL é autoridade). Para cada perfil do VILÃO a spec
dá a DIREÇÃO do ajuste nas duas pontas; as MAGNITUDES finas são de calibração (S0/S3) e estão
marcadas construção/PENDENTE no doc. Perfis alinhados a `hud_exploit.classify_villain`
(fish/nit/lag/reg) + rótulos da spec:

  station 🟣  — PARTE A (caller): valor mais FINO OOP (ele paga), BLEFE OOP morre.
                PARTE B (agressor loose-passivo): defesa ALARGA no call, x/raise de blefe cai.
  bot 🟡      — perto do solve (defesa-base §B). Na PARTE B a c-bet dele em board baixo é rara
                (segue o cap.3 dele) → nosso float/check-call em board baixo vale mais [medir].
  nit ⬜       — PARTE B: c-bet rara e FORTE → defesa ENCOLHE (fold sobe em todas); x/raise de
                valor pode ser MAIS LARGO.
  maníaco 🟠  — PARTE B: c-bet/barrel demais → defesa vira CATCHER LARGO (TP paga 2–3 ruas),
                x/raise de valor DESCE UM DEGRAU, blefe nosso some.
  amigo/NVT 🔴 — defesa HONESTA, SEM x/raise de exploit; na Suprema = anticolisão.

ICM (as tabelas são chipEV): perto da bolha/FT a defesa ENCOLHE PELO TOPO — folda o MIOLO de
catcher primeiro (o call), antes do valor (S3). Na agressão (PARTE A) o blefe sai primeiro.

[[nvt-cash-lei-cores-tag-adaptacao-1112]] [[nvt-exploit-anti-bot-pppoker]]
[[nvt-diretriz-detectar-icm]] [[nvt-suprema-nao-matar-multitable]]
"""
from __future__ import annotations

# Perfis (rótulos da spec / tags do HUD)
PROFILE_REG = 'reg'              # 🔵 base
PROFILE_BOT = 'bot'              # 🟡 perto do solve
PROFILE_STATION = 'station'      # 🟣 call station / loose-passivo
PROFILE_FISH = 'fish'            # como station
PROFILE_NIT = 'nit'              # ⬜ c-bet rara e forte
PROFILE_MANIAC = 'maniac'        # 🟠 c-bet/barrel demais
PROFILE_FRIEND = 'friend'        # 🔴 amigo/NVT (anticolisão)
PROFILE_UNKNOWN = 'unknown'      # sem dado -> base (defesa já é conservadora)

# -------- MAGNITUDES (CONSTRUÇÃO / S0-S3, PENDENTE calibrar). A DIREÇÃO é lei; o número não. --
STATION_RAISE_CUT = 0.50         # PARTE B: x/raise de blefe cai (fração do raise -> call)
STATION_FOLD_TO_CALL = 0.12      # PARTE B: defesa alarga (fold -> call)
STATION_THIN_UP = 0.15           # PARTE A: valor fino aposta mais (check -> bet)
NIT_CALL_TO_FOLD = 0.14          # PARTE B: defesa encolhe (call -> fold)
NIT_RAISE_UP = 0.05              # PARTE B: x/raise de valor mais largo (call -> raise)
MANIAC_FOLD_TO_CALL = 0.22       # PARTE B: catcher largo (fold -> call)
MANIAC_RAISE_CUT = 0.35          # PARTE B: x/raise de valor desce um degrau (raise -> call)
FRIEND_RAISE_CUT = 1.0           # amigo: sem x/raise de exploit (raise -> call)
ICM_BLUFF_FIRST_MULT = 2.0       # agressão: o blefe sai ~2x mais rápido


def _normalize(dist):
    d = {k: max(0.0, float(v)) for k, v in dist.items()}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


# ====================================================================================
# PARTE A — AGRESSOR OOP. Distribuição {check, bet}. Ajusta pela tag do CALLER.
# ====================================================================================
def apply_aggressor_overlay(dist, caller_profile, *, combo_is_bluff=False,
                            is_thin_value=False, suprema=False):
    """Overlay do perfil do CALLER sobre a distribuição {check, bet} da c-bet OOP.
      - station/fish: BLEFE OOP morre (bet -> check); VALOR FINO aposta mais (check -> bet).
      - amigo/NVT: sem exploit -> base (não blefamos a mais nem afinamos valor contra amigo).
      - nit/maniac na PARTE A: não publicado -> base (PENDENTE, ver doc).
      - bot/reg/unknown: base.
    Normaliza no fim. source='construcao' (direção publicada; magnitude S0)."""
    d = {k: float(dist.get(k, 0.0)) for k in ('check', 'bet')}
    if caller_profile in (PROFILE_STATION, PROFILE_FISH):
        if combo_is_bluff:
            d['check'] += d['bet']            # blefe OOP morre
            d['bet'] = 0.0
        elif is_thin_value:
            bump = min(d['check'], STATION_THIN_UP)   # valor fino aposta mais
            d['check'] -= bump
            d['bet'] += bump
    # amigo/bot/nit/maniac/reg: base nesta ponta (v1)
    return _normalize(d)


def apply_icm_aggressor(dist, discount, *, combo_is_bluff=False):
    """ICM na agressão (PARTE A): encolhe a aposta (bet -> check); o BLEFE sai PRIMEIRO
    (fração cortada ~2x mais rápido). `discount` em [0,1]. source='construcao'."""
    d = {k: float(dist.get(k, 0.0)) for k in ('check', 'bet')}
    f = min(1.0, max(0.0, float(discount)))
    if combo_is_bluff:
        f = min(1.0, f * ICM_BLUFF_FIRST_MULT)
    if f > 0:
        cut = d['bet'] * f
        d['bet'] -= cut
        d['check'] += cut
    return _normalize(d)


# ====================================================================================
# PARTE B — DEFENSOR BB. Distribuição {fold, call, raise}. Ajusta pela tag do AGRESSOR.
# ====================================================================================
def apply_defender_overlay(dist, aggressor_profile, *, suprema=False):
    """Overlay do perfil do AGRESSOR sobre a distribuição {fold, call, raise} da defesa do BB.
      - station/fish: defesa ALARGA (fold -> call) e o x/raise de BLEFE cai (raise -> call).
      - nit: defesa ENCOLHE (call -> fold) mas o x/raise de VALOR fica mais largo (call -> raise).
      - maníaco: CATCHER LARGO (fold -> call forte) e x/raise de valor um degrau abaixo
        (raise -> call); o blefe some (incluído no corte do raise).
      - amigo/NVT: defesa HONESTA, SEM x/raise de exploit (raise -> call). Suprema = anticolisão
        (mesma regra honesta aqui; o não-colidir é do executor).
      - bot/reg/unknown: base (perto do solve).
    Normaliza no fim. source='construcao' (direção publicada; magnitude S0)."""
    d = {k: float(dist.get(k, 0.0)) for k in ('fold', 'call', 'raise')}
    p = aggressor_profile
    if p in (PROFILE_STATION, PROFILE_FISH):
        mv = d['fold'] * STATION_FOLD_TO_CALL
        d['fold'] -= mv
        d['call'] += mv
        cut = d['raise'] * STATION_RAISE_CUT
        d['raise'] -= cut
        d['call'] += cut
    elif p == PROFILE_NIT:
        mv = d['call'] * NIT_CALL_TO_FOLD
        d['call'] -= mv
        d['fold'] += mv
        up = d['call'] * NIT_RAISE_UP
        d['call'] -= up
        d['raise'] += up
    elif p == PROFILE_MANIAC:
        mv = d['fold'] * MANIAC_FOLD_TO_CALL
        d['fold'] -= mv
        d['call'] += mv
        cut = d['raise'] * MANIAC_RAISE_CUT
        d['raise'] -= cut
        d['call'] += cut
    elif p == PROFILE_FRIEND:
        cut = d['raise'] * FRIEND_RAISE_CUT
        d['raise'] -= cut
        d['call'] += cut
    # bot/reg/unknown: base
    return _normalize(d)


def apply_icm_defender(dist, discount):
    """ICM na defesa (PARTE B): encolhe a defesa PELO MIOLO de catcher PRIMEIRO — corta o CALL
    (catcher) e manda para fold, antes de tocar no valor (raise). `discount` em [0,1]. Só
    quando o call esgota é que o raise começa a cair. source='construcao' (S3 PENDENTE)."""
    d = {k: float(dist.get(k, 0.0)) for k in ('fold', 'call', 'raise')}
    f = min(1.0, max(0.0, float(discount)))
    if f <= 0:
        return _normalize(d)
    cut_call = d['call'] * f
    d['call'] -= cut_call
    d['fold'] += cut_call
    # só acima de discount 0,5 o valor (raise) começa a cair (rampa; S3)
    extra = max(0.0, 2.0 * f - 1.0)
    if extra > 0:
        cut_raise = d['raise'] * extra
        d['raise'] -= cut_raise
        d['fold'] += cut_raise
    return _normalize(d)
