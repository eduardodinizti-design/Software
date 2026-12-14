"""Testes do overlay HUD/tags + ICM da c-bet OOP (PARTE A) e da defesa do BB (PARTE B).

HOMOLOG. Camille (transversal i): as magnitudes CONTÍNUAS são NEUTRAS (efeito zero) + LOG
(PENDENTE-S0); as regras DETERMINÍSTICAS seguem (amigo sem x/raise de exploit; blefe de c-bet
OOP OFF vs station/fish/unknown). Valida: neutralidade + log por perfil, regras duras, MDF é
TETO, convergência do sampler. Sombra; não toca o cérebro vivo."""
import bb_defense_policy as bp
import cbet_oop_overlay as ov
import cbet_oop_policy as cp


def _logged_effects(log):
    return {(e['effect'], e['mode']) for e in log}


# ================= PARTE A — AGRESSOR OOP =================
def test_station_valor_fino_neutro_mas_logado():
    # CONTÍNUO: a dist NÃO muda (neutro); o efeito é LOGADO como pendente-S0
    base = {'check': 0.6, 'bet': 0.4}
    log = []
    out = ov.apply_aggressor_overlay(base, ov.PROFILE_STATION, is_thin_value=True, log=log)
    assert abs(out['bet'] - 0.4) < 1e-9 and abs(out['check'] - 0.6) < 1e-9
    assert ('thin_value_up', 'continuo') in _logged_effects(log)
    assert all(e['magnitude'] == ov.PENDING_S0 for e in log if e['mode'] == 'continuo')


def test_station_blefe_oop_morre_deterministico():
    base = {'check': 0.3, 'bet': 0.7}
    log = []
    out = ov.apply_aggressor_overlay(base, ov.PROFILE_STATION, combo_is_bluff=True, log=log)
    assert out['bet'] == 0.0 and abs(out['check'] - 1.0) < 1e-9
    assert ('cbet_bluff_off', 'deterministico') in _logged_effects(log)


def test_amigo_base_parte_a():
    base = {'check': 0.6, 'bet': 0.4}
    out = ov.apply_aggressor_overlay(base, ov.PROFILE_FRIEND, is_thin_value=True, suprema=True)
    assert abs(out['bet'] - 0.4) < 1e-9


def test_icm_agressor_neutro_mas_logado():
    base = {'check': 0.3, 'bet': 0.7}
    log = []
    out = ov.apply_icm_aggressor(base, 0.25, combo_is_bluff=True, log=log)
    assert abs(out['bet'] - 0.7) < 1e-9                       # NEUTRO
    assert any(e['effect'] == 'icm_shrink_aggression_bluff_first' for e in log)
    assert log[0]['magnitude'] == ov.PENDING_S0


# ================= PARTE B — DEFENSOR BB =================
def _base_low():
    return bp.defense_35(bp.TEX_LOW)   # {'call':0.44,'raise':0.21,'fold':0.35}


def test_station_defensor_neutro_mas_logado():
    base = _base_low()
    log = []
    out = ov.apply_defender_overlay(base, ov.PROFILE_STATION, log=log)
    assert out == ov._normalize(base)                         # NEUTRO (dist inalterada)
    eff = _logged_effects(log)
    assert ('widen_call', 'continuo') in eff
    assert ('bluff_xraise_down', 'continuo') in eff


def test_nit_defensor_neutro_mas_logado():
    base = _base_low()
    log = []
    out = ov.apply_defender_overlay(base, ov.PROFILE_NIT, log=log)
    assert out == ov._normalize(base)
    eff = _logged_effects(log)
    assert ('shrink_defense', 'continuo') in eff
    assert ('value_xraise_wider', 'continuo') in eff


def test_maniac_defensor_neutro_mas_logado():
    base = _base_low()
    log = []
    out = ov.apply_defender_overlay(base, ov.PROFILE_MANIAC, log=log)
    assert out == ov._normalize(base)
    assert ('wide_catcher', 'continuo') in _logged_effects(log)


def test_amigo_sem_xraise_exploit_deterministico():
    base = _base_low()
    log = []
    out = ov.apply_defender_overlay(base, ov.PROFILE_FRIEND, suprema=True, log=log)
    assert out['raise'] == 0.0                                # DETERMINÍSTICO: sem x/raise
    assert out['call'] > base['call']                        # massa vai p/ call (ainda defende)
    assert ('exploit_xraise_off', 'deterministico') in _logged_effects(log)


def test_bot_reg_base():
    base = _base_low()
    for p in (ov.PROFILE_BOT, ov.PROFILE_REG):
        out = ov.apply_defender_overlay(base, p)
        assert out == ov._normalize(base)


def test_unknown_defensor_eixo_blefe_station_valor_base():
    # transversal (iii): unknown = eixo do blefe station (x-raise de blefe OFF, logado),
    # eixo do valor base (SEM widen_call). Dist neutra.
    base = _base_low()
    log = []
    out = ov.apply_defender_overlay(base, ov.PROFILE_UNKNOWN, log=log)
    assert out == ov._normalize(base)
    eff = _logged_effects(log)
    assert ('bluff_xraise_down', 'continuo') in eff           # eixo do blefe = station
    assert ('widen_call', 'continuo') not in eff              # eixo do valor = base


def test_unknown_agressor_blefe_off_valor_base():
    # PARTE A: unknown caller -> blefe de c-bet OOP OFF (determinístico); valor fino base
    log = []
    out = ov.apply_aggressor_overlay({'check': 0.3, 'bet': 0.7}, ov.PROFILE_UNKNOWN,
                                     combo_is_bluff=True, log=log)
    assert out['bet'] == 0.0
    assert ('cbet_bluff_off', 'deterministico') in _logged_effects(log)
    # valor fino vs unknown NÃO ganha thin_value_up (eixo do valor base)
    log2 = []
    ov.apply_aggressor_overlay({'check': 0.6, 'bet': 0.4}, ov.PROFILE_UNKNOWN,
                               is_thin_value=True, log=log2)
    assert ('thin_value_up', 'continuo') not in _logged_effects(log2)


def test_icm_defensor_neutro_mas_logado():
    base = _base_low()
    log = []
    out = ov.apply_icm_defender(base, 0.25, log=log)
    assert out == ov._normalize(base)                         # NEUTRO
    assert any(e['effect'] == 'icm_fold_catcher_middle_first' for e in log)
    assert log[0]['magnitude'] == ov.PENDING_S0


# ================= integração nos contratos =================
def test_decide_cbet_oop_station_blefe_vira_check():
    # determinístico: ar com backdoor (blefe OOP) vs station -> colapsa em check
    r = cp.decide_cbet_oop(cp.TEX_AKQ_DRY, cp.C_AIR_BACKDOOR, 50,
                           caller_profile=ov.PROFILE_STATION, seed=1)
    assert r['distribution']['bet'] == 0.0
    assert r['action'] == 'check'
    assert any(e['effect'] == 'cbet_bluff_off' for e in r['overlay_log'])


def test_decide_bb_defense_overlay_station_neutro_com_log():
    base = bp.decide_bb_defense(bp.TEX_LOW, 35, seed=0)
    st = bp.decide_bb_defense(bp.TEX_LOW, 35, aggressor_profile=ov.PROFILE_STATION, seed=0)
    # a dist é a mesma (neutro), mas o overlay_log carrega a direção pendente
    assert st['distribution'] == base['distribution']
    assert any(e['effect'] == 'widen_call' for e in st['overlay_log'])


def test_decide_bb_defense_amigo_sem_xraise():
    r = bp.decide_bb_defense(bp.TEX_LOW, 35, aggressor_profile=ov.PROFILE_FRIEND, seed=0)
    assert r['distribution']['raise'] == 0.0


# ================= MDF é TETO (defesa < MDF vs size grande) =================
def test_mdf_e_teto_vs_size_grande():
    cap = bp._mdf_cap(55)
    for t in (bp.TEX_A_HIGH, bp.TEX_KQ_HIGH, bp.TEX_JT_HIGH):
        d = bp.defense_55(t)
        assert (d['call'] + d['raise']) < cap
    assert cp.effective_defense(66, field_bluffs_little=True) < cp.mdf(66)


# ================= convergência do sampler ~30k ±0,02 =================
def test_sampler_convergencia():
    base = _base_low()
    out = ov.apply_defender_overlay(base, ov.PROFILE_MANIAC)   # neutro
    n = 30000
    hits = sum(1 for i in range(n) if bp.sample_action(out, seed=i)[0] == 'call')
    assert abs(hits / n - out['call']) < 0.02
