"""OVERLAY HUD/TAGS + ICM da C-BET OOP (PARTE A) e da DEFESA DO BB (PARTE B) — fundação v1,
spec Henrique MTT 13/12 (HOMOLOGADO Camille 13/12).

Compartilhado pelas duas pontas (`cbet_oop_policy` e `bb_defense_policy`) DENTRO desta branch
(não importamos de outras branches). EM SOMBRA, impacto em decisão = ZERO.

HOMOLOGAÇÃO Camille 13/12 — transversal (i): as MAGNITUDES CONTÍNUAS do overlay/ICM (station
alarga defesa / afina valor; nit encolhe; maníaco catcher largo; rampa de ICM) NÃO ganham
número nesta fundação: entram como placeholder NEUTRO (EFEITO ZERO na distribuição) +
PENDENTE-S0, com LOG do efeito pretendido (direção/eixo) para o auditor e a calibração S0. As
REGRAS DETERMINÍSTICAS (on/off) seguem aplicando:
  - 🔴 amigo/NVT: SEM x/raise de exploit (raise -> call). Suprema = anticolisão.
  - 🟣 station/fish (e 🔳 unknown na PARTE A, transversal iii): BLEFE de c-bet OOP OFF.
"MDF é TETO, não meta" continua valendo (no `cbet_oop_policy`/`bb_defense_policy`).

CAMADA HUD/TAGS (lei do Eduardo — a tag MANUAL é autoridade). Direções publicadas por perfil:
  station 🟣  — PARTE A (caller): valor mais FINO OOP [contínuo] + BLEFE OOP morre [determin.].
                PARTE B (agressor loose-passivo): defesa ALARGA no call [contínuo], x/raise de
                blefe cai [contínuo].
  bot 🟡      — perto do solve (defesa-base §B). float/check-call em board baixo vale mais [medir].
  nit ⬜       — PARTE B: defesa ENCOLHE [contínuo]; x/raise de valor mais largo [contínuo].
  maníaco 🟠  — PARTE B: CATCHER LARGO [contínuo]; x/raise de valor um degrau abaixo [contínuo].
  amigo/NVT 🔴 — defesa HONESTA, SEM x/raise de exploit [DETERMINÍSTICO]; Suprema = anticolisão.

ICM (chipEV): perto da bolha/FT a defesa encolhe PELO MIOLO de catcher primeiro; na agressão o
blefe sai primeiro — AMBOS contínuos -> NEUTRO + log (PENDENTE-S0).

[[nvt-cash-lei-cores-tag-adaptacao-1112]] [[nvt-exploit-anti-bot-pppoker]]
[[nvt-cash-field-exploit-2811]] [[nvt-diretriz-detectar-icm]]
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
PROFILE_UNKNOWN = 'unknown'      # 🔳 sem dado — eixo do BLEFE = station; eixo do VALOR = base

# Placeholder de magnitude contínua (homolog. Camille: sem número na v1).
PENDING_S0 = 'PENDENTE-S0'


def _normalize(dist):
    d = {k: max(0.0, float(v)) for k, v in dist.items()}
    s = sum(d.values())
    return {k: (v / s if s > 0 else 0.0) for k, v in d.items()}


def _log(log, **kw):
    """Registra o efeito pretendido (direção/eixo) sem mexer na distribuição."""
    if log is not None:
        log.append(dict(**kw))


# ====================================================================================
# PARTE A — AGRESSOR OOP. Distribuição {check, bet}. Ajusta pela tag do CALLER.
# ====================================================================================
def apply_aggressor_overlay(dist, caller_profile, *, combo_is_bluff=False,
                            is_thin_value=False, suprema=False, log=None):
    """Overlay do perfil do CALLER sobre a distribuição {check, bet} da c-bet OOP.
    DETERMINÍSTICO: blefe de c-bet OOP OFF vs station/fish (e unknown — transversal iii, no
    conjunto `BLUFF_OFF_PROFILES`). CONTÍNUO -> NEUTRO + log: afinar valor vs station (ele
    paga). amigo e demais perfis: base. Normaliza no fim."""
    d = {k: float(dist.get(k, 0.0)) for k in ('check', 'bet')}
    # DETERMINÍSTICO: blefe OOP morre vs perfis do eixo-blefe-OFF
    if combo_is_bluff and caller_profile in BLUFF_OFF_PROFILES:
        d['check'] += d['bet']
        d['bet'] = 0.0
        _log(log, axis='bluff', effect='cbet_bluff_off', mode='deterministico',
             profile=caller_profile)
    # CONTÍNUO -> NEUTRO + log: valor fino aposta mais vs station (ele paga)
    if is_thin_value and caller_profile in (PROFILE_STATION, PROFILE_FISH):
        _log(log, axis='value', effect='thin_value_up', mode='continuo',
             magnitude=PENDING_S0, profile=caller_profile)
    # amigo/bot/nit/maniac/reg: base nesta ponta (v1)
    return _normalize(d)


# transversal (iii) — Lei do Field do Cash portada: UNKNOWN (sem dado) tem o EIXO DO BLEFE =
# station (blefe de c-bet OOP OFF / x-raise de blefe OFF) e o EIXO DO VALOR = base (não some
# valor, não afina). NÃO é unknown=station inteiro. Por isso unknown entra no bluff-off
# determinístico da PARTE A, mas NÃO ganha o widen_call (eixo do valor) na PARTE B.
BLUFF_OFF_PROFILES = (PROFILE_STATION, PROFILE_FISH, PROFILE_UNKNOWN)


def apply_icm_aggressor(dist, discount, *, combo_is_bluff=False, log=None):
    """ICM na agressão (PARTE A): direção = encolhe a aposta, blefe sai PRIMEIRO. Magnitude
    (rampa) CONTÍNUA -> NEUTRO + log (PENDENTE-S0). Não altera a distribuição na v1."""
    d = {k: float(dist.get(k, 0.0)) for k in ('check', 'bet')}
    if float(discount) > 0:
        _log(log, axis='bluff' if combo_is_bluff else 'value',
             effect='icm_shrink_aggression_bluff_first', mode='continuo',
             magnitude=PENDING_S0, discount=float(discount))
    return _normalize(d)


# ====================================================================================
# PARTE B — DEFENSOR BB. Distribuição {fold, call, raise}. Ajusta pela tag do AGRESSOR.
# ====================================================================================
def apply_defender_overlay(dist, aggressor_profile, *, suprema=False, log=None):
    """Overlay do perfil do AGRESSOR sobre {fold, call, raise} da defesa do BB.
    DETERMINÍSTICO: amigo/NVT -> SEM x/raise de exploit (raise -> call); Suprema = anticolisão.
    CONTÍNUO -> NEUTRO + log (direção por perfil, magnitude PENDENTE-S0):
      station/fish: defesa alarga no call + x/raise de blefe cai.
      nit: defesa encolhe + x/raise de valor mais largo.
      maníaco: catcher largo + x/raise de valor um degrau abaixo (blefe some).
      bot/reg/unknown: base. Normaliza no fim."""
    d = {k: float(dist.get(k, 0.0)) for k in ('fold', 'call', 'raise')}
    p = aggressor_profile
    if p == PROFILE_FRIEND:
        # DETERMINÍSTICO: sem x/raise de exploit (anticolisão)
        cut = d['raise']
        d['raise'] = 0.0
        d['call'] += cut
        _log(log, axis='raise', effect='exploit_xraise_off', mode='deterministico',
             profile=p, suprema=suprema)
    elif p in (PROFILE_STATION, PROFILE_FISH):
        _log(log, axis='defense', effect='widen_call', mode='continuo',
             magnitude=PENDING_S0, profile=p)
        _log(log, axis='raise', effect='bluff_xraise_down', mode='continuo',
             magnitude=PENDING_S0, profile=p)
    elif p == PROFILE_NIT:
        _log(log, axis='defense', effect='shrink_defense', mode='continuo',
             magnitude=PENDING_S0, profile=p)
        _log(log, axis='raise', effect='value_xraise_wider', mode='continuo',
             magnitude=PENDING_S0, profile=p)
    elif p == PROFILE_MANIAC:
        _log(log, axis='defense', effect='wide_catcher', mode='continuo',
             magnitude=PENDING_S0, profile=p)
        _log(log, axis='raise', effect='value_xraise_down_bluff_off', mode='continuo',
             magnitude=PENDING_S0, profile=p)
    elif p == PROFILE_UNKNOWN:
        # transversal (iii): só o EIXO DO BLEFE = station (x-raise de blefe OFF); o eixo do
        # VALOR (widen_call) fica base. Contínuo -> NEUTRO + log.
        _log(log, axis='raise', effect='bluff_xraise_down', mode='continuo',
             magnitude=PENDING_S0, profile=p)
    # bot/reg: base (perto do solve)
    return _normalize(d)


def apply_icm_defender(dist, discount, *, log=None):
    """ICM na defesa (PARTE B): direção = encolhe a defesa PELO MIOLO de catcher primeiro
    (corta o call antes do valor/raise). Magnitude (rampa) CONTÍNUA -> NEUTRO + log
    (PENDENTE-S0). Não altera a distribuição na v1."""
    d = {k: float(dist.get(k, 0.0)) for k in ('fold', 'call', 'raise')}
    if float(discount) > 0:
        _log(log, axis='defense', effect='icm_fold_catcher_middle_first', mode='continuo',
             magnitude=PENDING_S0, discount=float(discount))
    return _normalize(d)
