"""Testes do OVERLAY de perfil (§7) + ICM-bolha (§8) do blind war (sombra), pós-homologação
Camille 13/12: regras DETERMINÍSTICAS valem (bot SB zera iso wide e pune só QQ+/AK; friend sem
exploit; unknown desliga o iso de BLEFE — Lei do Field); magnitudes CONTÍNUAS (station/nit/
maníaco/rampa de ICM) são NEUTRAS (efeito zero) + intent logado (PENDENTE-S0). Não toca o
cérebro vivo."""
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


# ---------------- §7 STATION / NIT no SB (magnitude NEUTRA, intent logado) ----------------
def test_station_neutro_mas_intent_logado():
    base = _base_bb_vs_limp(100)
    out = ov.apply_bb_iso_overlay(base, ov.PROFILE_STATION, '72o')
    # magnitude neutra -> iso inalterado
    assert abs(out['iso'] - base['iso']) < 1e-9
    assert ov.ISO_WIDEN_STATION == 0.0
    # mas a direção fica logada no contrato
    rec = ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_STATION, combo='72o', seed=0)
    assert rec['overlay_intent'] is not None and 'ALARGA' in rec['overlay_intent'].upper()


def test_nit_neutro():
    base = _base_bb_vs_limp(100)
    out = ov.apply_bb_iso_overlay(base, ov.PROFILE_NIT, '72o')
    assert abs(out['iso'] - base['iso']) < 1e-9     # neutro
    assert ov.ISO_SHRINK_NIT == 0.0


# ---------------- §7 MANÍACO no BB (magnitude NEUTRA, intent logado) ----------------
def test_maniaco_neutro_mas_intent_logado():
    base = _base_sb_vs_iso(100)
    out = ov.apply_sb_response_overlay(base, ov.PROFILE_MANIAC)
    assert abs(out['limp_fold'] - base['limp_fold']) < 1e-9   # neutro
    assert abs(out['limp_raise'] - base['limp_raise']) < 1e-9
    assert ov.TRAP_FROM_FOLD_MANIAC == 0.0 and ov.TRAP_TO_AGGRO_MANIAC == 0.0
    rec = ov.decide_blindwar('sb_vs_iso', 100, bb_profile=ov.PROFILE_MANIAC, seed=0)
    assert rec['overlay_intent'] is not None


# ---------------- §7 UNKNOWN (Lei do Field: blefe OFF, valor base) ----------------
def test_unknown_desliga_iso_de_blefe():
    base = _base_bb_vs_limp(100)
    # combo de blefe (não-valor): iso OFF vs desconhecido
    bluff = ov.apply_bb_iso_overlay(base, ov.PROFILE_UNKNOWN, '72o')
    assert bluff['iso'] == 0.0 and bluff['all_in'] == 0.0


def test_unknown_mantem_iso_de_valor():
    base = _base_bb_vs_limp(100)
    # combo de valor (premium ou value_mid): base (iso mantido)
    for c in ('AA', 'JJ', 'KQs'):
        out = ov.apply_bb_iso_overlay(base, ov.PROFILE_UNKNOWN, c)
        assert abs(out['iso'] - base['iso']) < 1e-9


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
    # sampler converge à frequência amostrada (±0,02). Usa reg (base solve) p/ um alvo estável.
    r0 = ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_REG, combo='72o', seed=0)
    target = r0['distribution']['iso']
    n = 30000
    hits = sum(1 for i in range(n)
               if ov.decide_blindwar('bb_vs_limp', 100, sb_profile=ov.PROFILE_REG,
                                     combo='72o', seed=i)['action'] == 'iso')
    assert abs(hits / n - target) < 0.02


def test_decide_lei_comprometimento_curto():
    curto = ov.decide_blindwar('sb_vs_iso', 25, seed=0, eff_stack_bb=25)
    deep = ov.decide_blindwar('sb_vs_iso', 100, seed=0, eff_stack_bb=100)
    assert curto['commitment']['regime_25bb'] is True        # <=28bb governa (Camille)
    assert curto['commitment']['limp_shove_live'] is True    # limp-shove vivo a 25bb
    assert curto['commitment']['whole_stack'] is True
    assert deep['commitment']['regime_25bb'] is False
    assert deep['commitment']['limp_shove_live'] is False     # some a 100bb


def test_decide_icm_reduz_shove():
    sem = ov.decide_blindwar('sb_vs_iso', 25, seed=0, icm_discount=0.0)
    com = ov.decide_blindwar('sb_vs_iso', 25, seed=0, icm_discount=0.5)
    assert com['distribution']['limp_shove'] < sem['distribution']['limp_shove']
