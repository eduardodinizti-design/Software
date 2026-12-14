"""Prova do AUDITOR DE REPLAY genérico (NÚCLEO canônico) + adapter de turn/river. Offline/puro.
Critérios Camille: (1) fidelidade com tolerância DECLARADA e célula NOMEADA; (2) convergência com
N + IC declarados + orçamento de falso-positivo; (3) ledger PENDENTE-S0 reconstruível.
O núcleo (`replay_auditor.py`) é byte-idêntico ao do squeeze — só o adapter muda."""
import replay_auditor as ra
import replay_adapter_turnriver as adp


def test_nucleo_canonico_parametros_declarados():
    # os critérios de aceite são fixados ANTES do resultado (não ajustáveis depois)
    assert ra.FIDELITY_TOL == 5e-4
    assert ra.CONVERGENCE_N == 50000
    assert ra.CONVERGENCE_CONF == 0.99


def test_fidelidade_de_fonte_bate_com_a_base_do_guia():
    f = ra.audit_fidelity(adp.fidelity_cells())
    if f['checked'] == 0:
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    # 9 sizes × 2 (equity+mdf) + 3 bandas de SPR = 21 escalares com contraparte
    assert f['checked'] == 21
    assert f['skipped'] == len(adp.CONSTRUCAO_SEM_CONTRAPARTE)   # construção = sem contraparte
    assert f['tol'] == ra.FIDELITY_TOL                           # tolerância DECLARADA (critério 1)
    assert f['mismatches'] == []            # batem na precisão do guia (arredondamento %inteiro)


def test_fidelidade_detecta_discrepancia_injetada():
    cells = [dict(id='x', ours=0.50, base=0.50),  # bate
             dict(id='y', ours=0.50, base=0.40),  # fora da tolerância -> NOMEADA
             dict(id='z', ours=0.10, base=None)]  # sem contraparte -> pulada
    f = ra.audit_fidelity(cells)
    assert f['checked'] == 2 and f['skipped'] == 1
    assert len(f['mismatches']) == 1 and f['mismatches'][0]['id'] == 'y'


def test_fidelidade_ancoras_do_enunciado():
    g = adp.load_guia_cap1()
    if g is None:
        import pytest
        pytest.skip("base do guia (S0) não encontrada")
    # âncoras exatas: equity 33/66/75 -> 0,20/0,28/0,30 ; MDF vs75% -> 0,57
    assert abs(g['size_math'][33.0]['equity'] - 0.20) < 1e-9
    assert abs(g['size_math'][66.0]['equity'] - 0.28) < 1e-9
    assert abs(g['size_math'][75.0]['equity'] - 0.30) < 1e-9
    assert abs(g['size_math'][75.0]['mdf'] - 0.57) < 1e-9


def test_convergencia_com_N_e_IC_declarados():
    import math
    c = ra.audit_convergence(list(adp.convergence_nodes()), adp.sampler, adp.ACTIONS,
                             n=8000, conf=0.99)
    assert c['n'] == 8000 and c['conf'] == 0.99   # N e IC fazem parte do laudo (critério 2)
    assert c['budget'] == math.ceil(0.01 * c['cells'])   # orçamento de FP declarado
    assert c['ok'] is True                         # outliers dentro do orçamento


def test_convergencia_cobre_todas_as_linhas():
    nodes = list(adp.convergence_nodes())
    assert len(nodes) >= 20                         # §1–§8
    for nd in nodes:
        assert abs(sum(nd['dist'].values()) - 1.0) < 1e-9


def test_ledger_pendente_s0_reconstruivel():
    lg = ra.audit_ledger(adp.ledger_entries())     # critério 3
    assert lg['count'] > 0
    assert set(lg['kinds']) <= {'line', 'catch', 'icm'}
    assert lg['entries']                            # entradas brutas presentes p/ reconstrução
    # são as magnitudes NEUTRAS/PENDENTE-S0 (não-determinísticas)
    for e in lg['entries']:
        assert e['deterministic'] is False
        assert e['magnitude'] == adp.trl.CONTINUOUS_MAGNITUDE


def test_run_completo_tres_eixos():
    rep = ra.run(adp)
    assert rep['motor'] == 'turn_river'
    assert set(rep) == {'motor', 'fidelity', 'convergence', 'ledger'}


def test_num_e_nums():
    assert adp._num('20%') == 20.0
    assert adp._num('~6,5bb') == 6.5
    assert adp._num('') is None
    assert adp._nums('~3,5-4') == [3.5, 4.0]
    assert adp._nums('~14') == [14.0]
