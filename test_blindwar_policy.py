"""Testes da fundação da POLÍTICA DE BLIND WAR (sombra). Cobre as tabelas-mãe §2/§3/§4 e a
interpolação, §1 (iso size, lei dos 40%, breakeven), §5 (continuação), e as primitivas
próprias (sampler, migração, icm genérico). Não toca o cérebro vivo."""
import blindwar_policy as bw


# ---------------- §2/§3/§4 TABELAS-MÃE ----------------
def test_tabelas_ancoras_solve():
    # §2 SB abre
    assert bw.SB_OPEN_TABLE[25]['limp'] == 0.60
    assert bw.SB_OPEN_TABLE[100]['limp'] == 0.77
    assert bw.SB_OPEN_TABLE[25]['all_in'] == 0.10
    # §3 BB vs limp
    assert bw.BB_VS_LIMP_TABLE[25]['iso'] == 0.33
    assert bw.BB_VS_LIMP_TABLE[100]['iso'] == 0.42
    # §4 SB vs iso
    assert bw.SB_VS_ISO_TABLE[25]['limp_shove'] == 0.12
    assert bw.SB_VS_ISO_TABLE[100]['limp_raise'] == 0.10
    assert bw.SB_VS_ISO_TABLE[100]['limp_shove'] == 0.00


def test_sb_fold_10_a_12():
    # §1: o SB folda só 10-12%
    assert 0.10 <= bw.sb_fold_frequency(100) <= 0.12
    assert 0.10 <= bw.sb_fold_frequency(25) <= 0.12
    assert 0.10 <= bw.sb_fold_frequency(60) <= 0.12


def test_interpola_e_clampa():
    # clamp abaixo de 25 e acima de 100
    assert bw.interpolate_distribution('bb_vs_limp', 10) == bw.BB_VS_LIMP_TABLE[25]
    assert bw.interpolate_distribution('bb_vs_limp', 200) == bw.BB_VS_LIMP_TABLE[100]
    # ponto exato
    assert bw.interpolate_distribution('sb_open', 40)['raise'] == 0.23
    # interpolação entre 40 e 100: iso do BB fica entre 0,41 e 0,42
    v = bw.interpolate_distribution('bb_vs_limp', 70)['iso']
    assert 0.41 <= v <= 0.42


def test_interpola_spot_invalido():
    try:
        bw.interpolate_distribution('nope', 50)
    except KeyError:
        return
    assert False, 'esperava KeyError'


# ---------------- §1 ISO SIZE + COMPROMETIMENTO ----------------
def test_iso_size_3_a_3_5():
    r = bw.iso_size(limp_bb=1.0)
    assert r['mult_lo'] == 3.0 and r['mult_hi'] == 3.5
    assert abs(r['size_bb'] - 3.25) < 1e-9
    assert bw.iso_size(1.0, mult=3.0)['size_bb'] == 3.0
    assert r['source'] == 'guia'


def test_commitment_lei_40():
    # 10bb investidos em efetivo 20bb = 50% -> compromete
    assert bw.commitment_is_jam(10.0, 20.0) is True
    # 3,25bb em 100bb = 3% -> não
    assert bw.commitment_is_jam(3.25, 100.0) is False
    # borda exata 40%
    assert bw.commitment_is_jam(8.0, 20.0) is True
    assert bw.commitment_is_jam(5.0, None) is False


def test_is_whole_stack_decision_curto():
    # o iso de ref (3,25bb) compromete num stack muito curto (<=8bb) mas não a 25bb+
    assert bw.is_whole_stack_decision(8.0) is True
    assert bw.is_whole_stack_decision(100.0) is False


def test_iso_bluff_breakeven():
    # BB já tem 1bb postado, iso p/ 3,25, morto = limp 1 + nada = ~1bb
    be = bw.iso_bluff_breakeven(3.25, 1.0, 1.0)
    assert 0.0 < be < 1.0
    # mais dinheiro morto -> precisa de menos fold
    assert bw.iso_bluff_breakeven(3.25, 1.0, 3.0) < be


# ---------------- §5 CONTINUAÇÃO ----------------
def test_continuation_class_e_reraise_core():
    # QQ+/AK = premium (= RERAISE_CORE, topo de re-raise)
    assert bw.continuation_class('AA') == 'premium'
    assert bw.continuation_class('AKo') == 'premium'
    assert bw.is_reraise_core('QQ') is True
    assert bw.is_reraise_core('AKs') is True
    # value_mid RATIFICADO: 88-JJ + AQ/AJs/KQs (88 entra; AKo NÃO é value_mid comum, é premium)
    assert bw.continuation_class('JJ') == 'value_mid'
    assert bw.continuation_class('88') == 'value_mid'
    assert bw.continuation_class('KQs') == 'value_mid'
    assert bw.continuation_class('AJs') == 'value_mid'
    assert bw.is_reraise_core('JJ') is False
    assert bw.continuation_class('72o') == 'bluff'
    # value_mid inclui o reraise_core como topo
    assert bw.RERAISE_CORE <= bw._VALUE_MID


def test_continuation_base_derivada_do_solver():
    # a base herda SB_VS_ISO vizinho: a 100bb fold=limp_fold(0,48), call=limp_call(0,42),
    # all_in=limp_raise+limp_shove(0,10)
    b = bw.continuation_base_from_solver(100)
    assert abs(b['fold'] - 0.48) < 1e-9
    assert abs(b['call'] - 0.42) < 1e-9
    assert abs(b['all_in'] - 0.10) < 1e-9
    # a 25bb a base continua mais (limp_call 0,54 + shove 0,12)
    b25 = bw.continuation_base_from_solver(25)
    assert abs(b25['call'] - 0.54) < 1e-9
    assert abs(b25['all_in'] - 0.12) < 1e-9


def test_bb_vs_limp_raise_topo_paga_blefe_folda():
    # AA nunca folda (premium)
    assert bw.bb_vs_limp_raise('AA').get('fold', 0.0) == 0.0
    # premium re-raisa (aumenta): tem all_in e não folda
    qq = bw.bb_vs_limp_raise('QQ')
    assert qq.get('fold', 0.0) == 0.0 and qq['all_in'] > 0
    # value_mid paga a maioria mas folda parte (base derivada tem fold)
    vm = bw.bb_vs_limp_raise('TT')
    assert vm['call'] > 0 and vm['fold'] > 0
    # iso de blefe folda
    assert bw.bb_vs_limp_raise('72o') == dict(fold=1.0)


def test_bb_vs_limp_shove_priced_in_mais_largo():
    # premium call-off: nunca folda
    kk = bw.bb_vs_limp_shove('KK')
    assert kk.get('fold', 0.0) == 0.0 and kk['call'] > kk.get('all_in', 0.0)
    # value_mid paga MAIS largo que vs limp-raise (priced-in, derivado do solver vizinho)
    assert bw.bb_vs_limp_shove('TT')['call'] > bw.bb_vs_limp_raise('TT')['call']
    # blefe folda
    assert bw.bb_vs_limp_shove('72o') == dict(fold=1.0)


def test_commitment_regime_28bb():
    # fronteira fixada ~28bb: <=28 governa as fatias all-in do solve de 25bb
    assert bw.commitment_regime(25) is True
    assert bw.commitment_regime(28) is True
    assert bw.commitment_regime(40) is False
    assert bw.commitment_regime(100) is False


def test_roteamentos_construcao():
    assert bw.sb_limp_call_capped()['capped'] is True
    assert bw.sb_raise_defense()['route'] == 'bb_vs_open_defense'
    assert bw.sb_raise_defense()['opener_range_is_top'] is True
    assert bw.bb_check_behind()['route'] == 'limped_pot'


# ---------------- PRIMITIVAS ----------------
def test_sampler_deterministico_e_registro():
    dist = {'check': 0.5, 'iso': 0.5, 'all_in': 0.0}
    a1, r1 = bw.sample_action(dist, bw.BB_VS_LIMP_ACTIONS, seed=7)
    a2, _ = bw.sample_action(dist, bw.BB_VS_LIMP_ACTIONS, seed=7)
    assert a1 == a2
    assert r1['seed'] == 7 and r1['action'] == a1
    assert abs(sum(r1['distribution'].values()) - 1.0) < 1e-9


def test_sampler_convergencia():
    dist = {'check': 0.5, 'iso': 0.5, 'all_in': 0.0}
    n = 30000
    hits = sum(1 for i in range(n)
               if bw.sample_action(dist, bw.BB_VS_LIMP_ACTIONS, seed=i)[0] == 'iso')
    assert abs(hits / n - 0.5) < 0.02


def test_migrate_mass():
    dist = {'check': 0.58, 'iso': 0.42, 'all_in': 0.0}
    out = bw.migrate_mass(dist, bw.BB_VS_LIMP_ACTIONS, ['iso', 'all_in'], 'check')
    assert out['iso'] == 0.0 and out['all_in'] == 0.0
    assert abs(out['check'] - 1.0) < 1e-9


def test_icm_generico_encolhe_e_migra():
    dist = {'limp_fold': 0.34, 'limp_call': 0.54, 'limp_raise': 0.0, 'limp_shove': 0.12}
    out = bw.apply_icm_discount(dist, 0.5, bw.SB_VS_ISO_ACTIONS,
                                shrink_keys=['limp_shove'], to_key='limp_fold')
    assert out['limp_shove'] < 0.12
    assert out['limp_fold'] > 0.34
    # discount 0 = no-op
    same = bw.apply_icm_discount(dist, 0.0, bw.SB_VS_ISO_ACTIONS,
                                 shrink_keys=['limp_shove'], to_key='limp_fold')
    assert abs(same['limp_shove'] - 0.12) < 1e-9


# ---------------- CONTRATO SOLVE ----------------
def test_decide_solve():
    r = bw.decide_solve('bb_vs_limp', 40, seed=3)
    assert r['source'] == 'solver'
    assert r['spot'] == 'bb_vs_limp'
    assert r['action'] in bw.BB_VS_LIMP_ACTIONS
    assert abs(sum(r['distribution'].values()) - 1.0) < 1e-9
