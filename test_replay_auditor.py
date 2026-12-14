"""Prova do AUDITOR DE REPLAY (turn/river). Offline/puro/sombra. A fidelidade de fonte só é
exigida quando a base do guia (S0) é alcançável; a convergência do amostrador roda sempre."""
import replay_auditor as ra


def test_fidelidade_escalares_batem_com_o_guia():
    f = ra.audit_source_fidelity()
    if not f['available']:
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    # 9 sizes × 2 campos (equity+mdf) + 3 bandas de SPR = 21 escalares
    assert f['checked'] == 21
    assert f['mismatches'] == []                 # tudo dentro do arredondamento do guia
    assert f['worst_delta'] <= f['tol']          # pior resíduo <= tolerância (arredondamento)


def test_fidelidade_tem_contraparte_e_construcao():
    f = ra.audit_source_fidelity()
    if not f['available']:
        import pytest
        pytest.skip("base do guia (S0) não encontrada")
    # há escalares AUDITÁVEIS (size_math + spr) e a lista de construção sem contraparte
    kinds = {r['kind'] for r in f['rows']}
    assert kinds == {'size_math', 'spr'}
    assert any('TREE_LIMIT_DISCOUNT' in c for c in f['construcao'])


def test_fidelidade_ancoras_da_spec():
    # as âncoras exatas do enunciado: 33->0,20 / 66->0,28 / 75->0,30 (equity) e vs75%->0,571 (mdf)
    g = ra.load_guia_cap1()
    if g is None:
        import pytest
        pytest.skip("base do guia (S0) não encontrada")
    assert abs(g['size_math'][75.0]['mdf'] - 0.57) < 1e-9     # guia (arredondado)
    assert abs(g['size_math'][33.0]['equity'] - 0.20) < 1e-9
    assert abs(g['size_math'][66.0]['equity'] - 0.28) < 1e-9
    assert abs(g['size_math'][75.0]['equity'] - 0.30) < 1e-9


def test_spr_bandas_ancoram_os_tres_barris():
    g = ra.load_guia_cap1()
    if g is None:
        import pytest
        pytest.skip("base do guia (S0) não encontrada")
    # SPR do guia por stack cai no papel esperado do TP (tp_barrel_role)
    import turn_river_lines as trl
    bands = {s['stack']: (s['spr_lo'], s['spr_hi']) for s in g['spr']}
    assert trl.tp_barrel_role(bands['40bb'][1]) == 'value_two_big'     # ~6-7
    assert trl.tp_barrel_role(bands['100bb'][0]) == 'catcher'          # ~14 (>=13)


def test_convergencia_do_amostrador():
    c = ra.audit_sampler_convergence(n=8000, tol=0.03)
    assert c['all_ok'] is True
    assert c['worst'] <= 0.03
    assert len(c['rows']) >= 20          # cobre §1–§8


def test_nos_de_linha_somam_1():
    for label, dist in ra.line_nodes():
        norm = ra_normalize(dist)
        assert abs(sum(norm.values()) - 1.0) < 1e-9, label


def ra_normalize(dist):
    import turn_river_lines as trl
    return trl._normalize(dist)


def test_num_e_nums():
    assert ra._num('20%') == 20.0
    assert ra._num('~6,5bb') == 6.5
    assert ra._num('') is None
    assert ra._nums('~3,5-4') == [3.5, 4.0]
    assert ra._nums('~14') == [14.0]
