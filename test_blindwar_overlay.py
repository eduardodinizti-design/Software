"""Testes do OVERLAY de perfil (§7) + ICM-bolha (§8) do blind war (sombra). Cobre: bot SB
desliga o iso wide (só QQ+/AK pune), station SB alarga iso, nit SB encolhe, maníaco BB arma o
SB, friend sem exploit, convergência do sampler, lei do comprometimento (iso/limp-shove curto),
e o ICM que corta o blefe/limp-shove primeiro. Não toca o cérebro vivo."""
import blindwar_policy as bw
import blindwar_overlay as ov


def _base_bb_vs_limp(stack=100):
    return bw.interpolate_distribution('bb_vs_limp', stack)


def _base_sb_vs_iso(stack=100):
    return bw.interpolate_distribution('sb_vs_iso', stack)


# ---------------- §7 BOT no SB (regra nº1) ----------------
def test_bot_desliga_iso_wide_nao_premium():
    base = _base_bb_vs_limp(100)
    out = ov.apply_bb_iso_overlay(base, ov.PROFILE_BOT, '72o')
    assert out['iso'] == 0.0 and out['all_in'] == 0.0
    assert abs(out['check'] - 1.0) < 1e-9        # resto vai de check atrás (limp behind)


def test_bot_mantem_iso_premium():
    base = _base_bb_vs_limp(100)
    for c in ('QQ', 'KK', 'AA', 'AKs', 'AKo'):
        out = ov.apply_bb_iso_overlay(base, ov.PROFILE_BOT, c)
        assert out['iso'] > 0.0               # QQ+/AK continuam punindo


def test_bot_vs_reg_diferenca():
    base = _base_bb_vs_limp(100)
    reg = ov.apply_bb_iso_overlay(base, ov.PROFILE_REG, '72o')
    bot = ov.apply_bb_iso_overlay(base, ov.PROFILE_BOT, '72o')
    assert reg['iso'] > bot['iso']            # reg mantém o iso de blefe; bot zera


# ---------------- §7 STATION / NIT no SB ----------------
def test_station_alarga_iso():
    base = _base_bb_vs_limp(100)
    out = ov.apply_bb_iso_overlay(base, ov.PROFILE_STATION, '72o')
    assert out['iso'] > base['iso']           # §3 vira piso, não teto


def test_nit_encolhe_iso():
    base = _base_bb_vs_limp(100)
    out = ov.apply_bb_iso_overlay(base, ov.PROFILE_NIT, '72o')
    assert out['iso'] < base['iso']           # um degrau
    # mas encolhe MENOS que o bot (que zera)
    bot = ov.apply_bb_iso_overlay(base, ov.PROFILE_BOT, '72o')
    assert out['iso'] > bot['iso']


# ---------------- §7 MANÍACO no BB (SB arma trap) ----------------
def test_maniaco_sb_arma_e_defende_largo():
    base = _base_sb_vs_iso(100)
    out = ov.apply_sb_response_overlay(base, ov.PROFILE_MANIAC)
    assert out['limp_fold'] < base['limp_fold']    # defende mais largo
    assert out['limp_call'] > 0
    # arma: a agressão (raise a 100bb) sobe
    assert out['limp_raise'] > base['limp_raise']


def test_maniaco_trap_shove_curto():
    base = _base_sb_vs_iso(25)                 # a 25bb não há limp_raise -> trap vira shove
    out = ov.apply_sb_response_overlay(base, ov.PROFILE_MANIAC)
    assert out['limp_shove'] > base['limp_shove']


# ---------------- §7 FRIEND/NVT (sem exploit) ----------------
def test_friend_sem_exploit_bb():
    base = _base_bb_vs_limp(100)
    out = ov.apply_bb_iso_overlay(base, ov.PROFILE_FRIEND, 'AA', suprema=True)
    assert out['iso'] == 0.0 and out['all_in'] == 0.0
    assert abs(out['check'] - 1.0) < 1e-9      # check e honestidade, sobrepõe até premium


def test_friend_sem_trap_sb():
    base = _base_sb_vs_iso(100)
    out = ov.apply_sb_response_overlay(base, ov.PROFILE_FRIEND)
    # base honesta (no-op): sem armadilha
    assert abs(out['limp_call'] - base['limp_call']) < 1e-9


# ---------------- §8 ICM (blefe/limp-shove sai primeiro) ----------------
def test_icm_corta_limp_shove_primeiro():
    base = _base_sb_vs_iso(25)                 # limp_shove 0,12
    out = ov.apply_bubble_icm(base, 'sb_vs_iso', 0.25)
    assert out['limp_shove'] < base['limp_shove']
    assert out['limp_fold'] > base['limp_fold']


def test_icm_blefe_iso_sai_antes_do_valor():
    base = _base_bb_vs_limp(100)
    bluff = ov.apply_bubble_icm(base, 'bb_vs_limp', 0.25, combo='72o')
    value = ov.apply_bubble_icm(base, 'bb_vs_limp', 0.25, combo='AA')
    # blefe (não-premium) já encolheu; valor (premium) intacto a discount baixo
    assert bluff['iso'] < base['iso']
    assert abs(value['iso'] - base['iso']) < 1e-9


# ---------------- CONTRATO decide_blindwar ----------------
def test_decide_bot_bb_premium_vs_lixo():
    lixo = ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_BOT, combo='72o', seed=0)
    prem = ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_BOT, combo='AA', seed=0)
    assert lixo['distribution']['iso'] == 0.0
    assert prem['distribution']['iso'] > 0.0


def test_decide_sampler_convergencia():
    # distribuição com overlay station: iso deve sair na frequência redistribuída (±0,02)
    r0 = ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_STATION, combo='72o', seed=0)
    target = r0['distribution']['iso']
    n = 30000
    hits = sum(1 for i in range(n)
               if ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_STATION,
                                     combo='72o', seed=i)['action'] == 'iso')
    assert abs(hits / n - target) < 0.02


def test_decide_lei_comprometimento_curto():
    curto = ov.decide_blindwar('sb_vs_iso', 25, seed=0, eff_stack_bb=25)
    deep = ov.decide_blindwar('sb_vs_iso', 100, seed=0, eff_stack_bb=100)
    assert curto['commitment']['limp_shove_live'] is True    # limp-shove vivo a 25bb
    assert curto['commitment']['whole_stack'] is True
    assert deep['commitment']['limp_shove_live'] is False     # some a 100bb


def test_decide_icm_reduz_shove():
    sem = ov.decide_blindwar('sb_vs_iso', 25, seed=0, icm_discount=0.0)
    com = ov.decide_blindwar('sb_vs_iso', 25, seed=0, icm_discount=0.5)
    assert com['distribution']['limp_shove'] < sem['distribution']['limp_shove']
