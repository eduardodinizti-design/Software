"""Testes do overlay HUD/tags + ICM da c-bet OOP (PARTE A) e da defesa do BB (PARTE B).
Valida as DIREÇÕES publicadas pela spec (station/nit/maníaco/amigo/bot), a convergência do
sampler, que o MDF é TETO (defesa < MDF vs size grande) e o ICM (blefe/miolo primeiro).
Sombra; não toca o cérebro vivo."""
import bb_defense_policy as bp
import cbet_oop_overlay as ov
import cbet_oop_policy as cp


# ================= PARTE A — AGRESSOR OOP =================
def test_station_valor_fino_aposta_mais():
    # valor fino (TP fraco/2o par) aposta MAIS contra station (ele paga)
    base = {'check': 0.6, 'bet': 0.4}
    out = ov.apply_aggressor_overlay(base, ov.PROFILE_STATION, is_thin_value=True)
    assert out['bet'] > base['bet']


def test_station_blefe_oop_morre():
    base = {'check': 0.3, 'bet': 0.7}
    out = ov.apply_aggressor_overlay(base, ov.PROFILE_STATION, combo_is_bluff=True)
    assert out['bet'] == 0.0 and abs(out['check'] - 1.0) < 1e-9


def test_amigo_sem_exploit_parte_a():
    # contra amigo não afinamos valor nem blefamos a mais: base
    base = {'check': 0.6, 'bet': 0.4}
    out = ov.apply_aggressor_overlay(base, ov.PROFILE_FRIEND, is_thin_value=True, suprema=True)
    assert abs(out['bet'] - 0.4) < 1e-9


def test_icm_agressor_blefe_sai_primeiro():
    bluff = {'check': 0.3, 'bet': 0.7}
    val = {'check': 0.0, 'bet': 1.0}
    b = ov.apply_icm_aggressor(bluff, 0.25, combo_is_bluff=True)
    v = ov.apply_icm_aggressor(val, 0.25, combo_is_bluff=False)
    assert b['bet'] < 0.7                          # blefe cortado
    assert v['bet'] < 1.0                          # valor também cai, mas...
    # ...o blefe cai PROPORCIONALMENTE mais (mult 2x)
    assert (0.7 - b['bet']) / 0.7 > (1.0 - v['bet']) / 1.0


# ================= PARTE B — DEFENSOR BB =================
def _base_low():
    return bp.defense_35(bp.TEX_LOW)   # {'call':0.44,'raise':0.21,'fold':0.35}


def test_station_defesa_alarga_no_call():
    base = _base_low()
    out = ov.apply_defender_overlay(base, ov.PROFILE_STATION)
    assert out['call'] > base['call']              # defesa alarga no call
    assert out['raise'] < base['raise']            # x/raise de blefe cai


def test_nit_defesa_encolhe_e_xraise_largo():
    base = _base_low()
    out = ov.apply_defender_overlay(base, ov.PROFILE_NIT)
    # defesa encolhe: fold sobe, defesa total (call+raise) cai
    assert out['fold'] > base['fold']
    assert (out['call'] + out['raise']) < (base['call'] + base['raise'])
    # x/raise de valor fica mais largo que o call encolhido -> share de raise sobe
    assert out['raise'] / (out['call'] + out['raise']) > \
        base['raise'] / (base['call'] + base['raise'])


def test_maniac_catcher_largo():
    base = _base_low()
    out = ov.apply_defender_overlay(base, ov.PROFILE_MANIAC)
    assert out['call'] > base['call']              # catcher largo
    assert out['fold'] < base['fold']
    assert out['raise'] < base['raise']            # valor desce um degrau / blefe some
    # e alarga MAIS que a station
    st = ov.apply_defender_overlay(base, ov.PROFILE_STATION)
    assert out['call'] > st['call']


def test_amigo_sem_xraise_exploit():
    base = _base_low()
    out = ov.apply_defender_overlay(base, ov.PROFILE_FRIEND, suprema=True)
    assert out['raise'] == 0.0                      # sem x/raise de exploit
    assert out['call'] > base['call']


def test_bot_e_reg_base():
    base = _base_low()
    for p in (ov.PROFILE_BOT, ov.PROFILE_REG, ov.PROFILE_UNKNOWN):
        out = ov.apply_defender_overlay(base, p)
        assert abs(out['call'] - base['call']) < 1e-9
        assert abs(out['raise'] - base['raise']) < 1e-9


def test_icm_defensor_folda_catcher_primeiro():
    base = _base_low()
    # discount baixo: corta o CALL (catcher), o raise (valor) intacto
    out = ov.apply_icm_defender(base, 0.25)
    assert out['call'] < base['call']
    assert out['fold'] > base['fold']
    assert abs(out['raise'] - base['raise']) < 1e-9     # valor ainda não caiu
    # discount alto: o valor também cai
    hi = ov.apply_icm_defender(base, 0.9)
    assert hi['raise'] < base['raise']


# ================= integração nos contratos =================
def test_decide_cbet_oop_station_blefe_vira_check():
    # ar com backdoor (blefe OOP) vs station: a decisão colapsa em check
    r = cp.decide_cbet_oop(cp.TEX_AKQ_DRY, cp.C_AIR_BACKDOOR, 50,
                           caller_profile=ov.PROFILE_STATION, seed=1)
    assert r['distribution']['bet'] == 0.0
    assert r['action'] == 'check'


def test_decide_bb_defense_overlay_station():
    base = bp.decide_bb_defense(bp.TEX_LOW, 35, seed=0)
    st = bp.decide_bb_defense(bp.TEX_LOW, 35, aggressor_profile=ov.PROFILE_STATION, seed=0)
    assert st['distribution']['call'] > base['distribution']['call']


# ================= MDF é TETO (defesa < MDF vs size grande) =================
def test_mdf_e_teto_vs_size_grande():
    # vs c-bet grande (55%), a defesa total do BB fica abaixo do MDF do size
    cap = bp._mdf_cap(55)
    for t in (bp.TEX_A_HIGH, bp.TEX_KQ_HIGH, bp.TEX_JT_HIGH):
        d = bp.defense_55(t)
        assert (d['call'] + d['raise']) < cap
    # e na PARTE A o effective_defense vs field passivo também fica < MDF
    assert cp.effective_defense(66, field_bluffs_little=True) < cp.mdf(66)


# ================= convergência do sampler ~30k ±0,02 =================
def test_sampler_convergencia_apos_overlay():
    base = _base_low()
    out = ov.apply_defender_overlay(base, ov.PROFILE_MANIAC)
    n = 30000
    hits = sum(1 for i in range(n) if bp.sample_action(out, seed=i)[0] == 'call')
    assert abs(hits / n - out['call']) < 0.02
