"""Testes da DEFESA de 3bet (§4 enfrentar 3bet, §5 enfrentar 4bet) + overlay §7.
Inclui também as checagens de overlay de construção (§7) que vivem em threebet_policy
(bot_overfolder expande, station zera blefe, friend sem 3bet) p/ fechar o checklist do item."""
import threebet_defense as td
import threebet_policy as tp


# ---------------- §4 ENFRENTANDO 3BET: tiers ----------------
def test_vs3bet_topo_sempre_4bet_valor():
    for c in ('AA', 'KK', 'QQ', 'AKs', 'AKo'):
        assert td.role_vs_3bet(100, True, c, td.FIELD_REG) == 'fourbet_value'


def test_vs3bet_station_topo_puro():
    # vs 3bettor apertado (station/fish/nit): JJ e AQ foldam a 40bb+
    assert td.role_vs_3bet(40, True, 'JJ', td.FIELD_STATION) == 'fold'
    assert td.role_vs_3bet(40, True, 'AQs', td.FIELD_NIT) == 'fold'
    assert td.role_vs_3bet(40, True, 'QQ', td.FIELD_STATION) == 'fourbet_value'


def test_vs3bet_maniaco_alarga():
    # vs maníaco a defesa alarga: valor desce um degrau (TT/AQs entram 4bet) e call sobe
    assert td.role_vs_3bet(40, True, 'TT', td.FIELD_MANIAC) == 'fourbet_value'
    assert td.role_vs_3bet(40, True, 'AQs', td.FIELD_MANIAC) == 'fourbet_value'
    # pares médios passam a pagar vs maníaco (vs reg foldariam a 40bb)
    assert td.role_vs_3bet(40, True, '77', td.FIELD_MANIAC) == 'call'
    assert td.role_vs_3bet(40, True, '77', td.FIELD_REG) == 'fold'


def test_vs3bet_medio_call_base():
    assert td.role_vs_3bet(40, True, 'JJ', td.FIELD_REG) == 'call'
    assert td.role_vs_3bet(40, True, 'AJs', td.FIELD_REG) == 'call'
    assert td.role_vs_3bet(40, True, 'KQs', td.FIELD_REG) == 'call'


def test_vs3bet_curto_4bet_jam_99_aq():
    assert td.role_vs_3bet(20, True, '99', td.FIELD_REG) == 'fourbet_value'
    assert td.role_vs_3bet(20, True, 'AQo', td.FIELD_REG) == 'fourbet_value'
    assert td.role_vs_3bet(20, True, '44', td.FIELD_REG) == 'call'


def test_vs3bet_aa_mistura_4bet_call():
    # AA a 40bb: mistura 4bet ~60-70% / call ~30-40% (frequência publicada)
    r = td.facing_3bet('CO', True, 40, 'AA', villain_profile=td.FIELD_REG, seed=0,
                       eff_stack_bb=40)
    d = r['distribution']
    assert abs((d['sized'] + d['all_in']) - td.AA_FOURBET_FREQ) < 1e-9
    assert abs(d['call'] - (1 - td.AA_FOURBET_FREQ)) < 1e-9


def test_vs3bet_lei_12_curto_vira_jam():
    # 4bet a 20bb = jam (lei 1.2); nunca sized
    r = td.facing_3bet('CO', True, 20, 'KK', villain_profile=td.FIELD_REG, seed=0,
                       eff_stack_bb=20)
    assert r['commitment_jam'] is True
    assert r['distribution']['sized'] == 0.0
    assert r['distribution']['all_in'] == 1.0


def test_vs3bet_lei_12_deep_sized_vs_jam():
    # 4bet sized a 100bb não compromete; a 40bb o 4bet (2,35*8,8=20,7 > 16) compromete -> jam
    deep = td.facing_3bet('CO', True, 100, 'QQ', seed=0, eff_stack_bb=100,
                          threebet_to_bb=8.8)
    assert deep['distribution']['sized'] == 1.0 and deep['commitment_jam'] is False
    short = td.facing_3bet('CO', True, 40, 'QQ', seed=0, eff_stack_bb=40,
                           threebet_to_bb=8.8)
    assert short['commitment_jam'] is True and short['distribution']['all_in'] == 1.0


# ---------------- §5 ENFRENTANDO 4BET ----------------
def test_vs4bet_topo_continua_mix():
    r = td.facing_4bet(True, 100, 'AKs', seed=0)
    d = r['distribution']
    assert abs(d['all_in'] - td.TOP_JAM_VS_4BET_FREQ) < 1e-9
    assert abs(d['call'] - (1 - td.TOP_JAM_VS_4BET_FREQ)) < 1e-9
    assert d['fold'] == 0.0            # topo nunca folda


def test_vs4bet_aa_nunca_folda():
    for s in (20, 40, 100):
        r = td.facing_4bet(True, s, 'AA', seed=0)
        assert r['distribution']['fold'] == 0.0


def test_vs4bet_topo_curto_jam_puro():
    r = td.facing_4bet(True, 20, 'KK', seed=0)
    assert r['distribution']['all_in'] == 1.0


def test_vs4bet_medio_preco():
    # sem preço -> fold; com preço -> call; vs maníaco -> continua sem flag
    assert td.facing_4bet(True, 100, 'JJ', price_ok=False)['distribution']['fold'] == 1.0
    assert td.facing_4bet(True, 100, 'JJ', price_ok=True)['distribution']['call'] == 1.0
    assert td.facing_4bet(True, 100, 'AQs', villain_profile=td.FIELD_MANIAC)[
        'distribution']['call'] == 1.0
    # vs apertado o médio folda
    assert td.facing_4bet(True, 100, 'JJ', villain_profile=td.FIELD_STATION,
                          price_ok=True)['distribution']['fold'] == 1.0


def test_vs4bet_blefe_folda_com_excecao():
    # blefe folda; exceção: preço mínimo, deep, IP -> mistura call <=10-15%
    base = td.facing_4bet(True, 100, 'A4s', seed=0)
    assert base['distribution']['fold'] == 1.0
    exc = td.facing_4bet(True, 100, 'A4s', min_4bet=True, seed=0)
    assert abs(exc['distribution']['call'] - td.BLUFF_VS_4BET_CALL_FREQ) < 1e-9
    # OOP não tem a exceção
    oop = td.facing_4bet(False, 100, 'A4s', min_4bet=True, seed=0)
    assert oop['distribution']['fold'] == 1.0


# ---------------- §7 OVERLAY de construção (vive em threebet_policy) ----------------
def test_overlay_bot_overfolder_neutro_vs_reg():
    # TRANSVERSAL (i): magnitude de expansão NEUTRA -> overfolder == reg (regra dura segue)
    base = {'fold': 0.85, 'call': 0.0, 'sized': 0.05, 'all_in': 0.10}
    reg = tp.apply_field_overlay(base, tp.FIELD_REG, combo_is_bluff=True)
    over = tp.apply_field_overlay(base, tp.FIELD_BOT_OVERFOLDER, combo_is_bluff=True)
    assert abs((over['sized'] + over['all_in']) - (reg['sized'] + reg['all_in'])) < 1e-9


def test_overlay_station_blefe_zero():
    base = {'fold': 0.85, 'call': 0.0, 'sized': 0.05, 'all_in': 0.10}
    out = tp.apply_field_overlay(base, tp.FIELD_STATION, combo_is_bluff=True)
    assert out['sized'] + out['all_in'] == 0.0


def test_friend_sem_3bet():
    # na construção: friend -> sem 3bet; na defesa: facing_3bet marca no_3bet
    r = tp.decide_3bet('CO', False, 100, 'AA', field=tp.FIELD_FRIEND, seed=0,
                       eff_stack_bb=100)
    assert r['distribution']['fold'] == 1.0
    d = td.facing_3bet('CO', True, 100, 'QQ', villain_profile=td.FIELD_FRIEND, seed=0,
                       eff_stack_bb=100)
    assert d['no_3bet'] is True


# ---------------- convergência do sampler (~30k, ±0,02) ----------------
def test_sampler_convergencia_defesa():
    # AA a 40bb: 4bet ~0,65 / call ~0,35; conferir em 30k amostras
    n = 30000
    hits = 0
    for i in range(n):
        r = td.facing_4bet(True, 40, 'AA', seed=i)
        if r['action'] == 'all_in':
            hits += 1
    assert abs(hits / n - td.TOP_JAM_VS_4BET_FREQ) < 0.02
