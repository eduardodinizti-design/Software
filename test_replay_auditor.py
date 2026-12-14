"""Prova do AUDITOR DE REPLAY genérico (núcleo byte-idêntico ao do squeeze) + adapter do blind
war. Offline/puro. Critérios Camille: (1) fidelidade com tolerância DECLARADA e célula NOMEADA;
(2) convergência com N + IC declarados + orçamento de falso-positivo; (3) ledger PENDENTE-S0
reconstruível. Preserva as 2 divergências já reportadas (NOTES)."""
import replay_auditor as ra
import replay_adapter_blindwar as adp


# ---------------- núcleo é o canônico (genérico) ----------------
def test_nucleo_tem_parametros_declarados():
    # os parâmetros de aceite existem e são os do núcleo canônico (declarados ANTES do resultado)
    assert ra.FIDELITY_TOL == 5e-4
    assert ra.CONVERGENCE_CONF == 0.99
    assert ra.CONVERGENCE_N == 50000


# ---------------- (1) FIDELIDADE DE FONTE ----------------
def test_fidelidade_de_fonte_bate_com_a_base_do_guia():
    f = ra.audit_fidelity(adp.fidelity_cells())
    if f['checked'] == 0:
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    assert f['checked'] == 33                 # 3 tabelas × 3 stacks × (4+3+4) ações
    assert f['tol'] == ra.FIDELITY_TOL        # tolerância DECLARADA (critério 1)
    assert f['mismatches'] == []              # spec == extração independente do PDF (prova dupla)


def test_fidelidade_detecta_discrepancia_injetada():
    cells = [dict(id='x', ours=0.50, base=0.50),   # bate
             dict(id='y', ours=0.50, base=0.40),   # fora da tolerância -> NOMEADA
             dict(id='z', ours=0.10, base=None)]   # sem contraparte -> pulada
    f = ra.audit_fidelity(cells)
    assert f['checked'] == 2 and f['skipped'] == 1
    assert len(f['mismatches']) == 1 and f['mismatches'][0]['id'] == 'y'


def test_fidelidade_valores_ancora():
    g = adp.load_guia_cap16()
    if g is None:
        import pytest
        pytest.skip("base do guia (S0) não encontrada")
    assert g['sb_open'][100]['limp'] == 0.77
    assert g['bb_vs_limp'][25]['iso'] == 0.33
    assert g['sb_vs_iso'][100]['limp_raise'] == 0.10
    assert g['sb_vs_iso'][25]['limp_shove'] == 0.12
    assert g['sb_open'][100]['all_in'] == 0.0      # '—' verbatim; o amostrador normaliza


# ---------------- (2) CONVERGÊNCIA (N + IC declarados) ----------------
def test_convergencia_com_N_e_IC_declarados():
    nodes = list(adp.convergence_nodes())
    assert len(nodes) == 9                    # 3 spots × 3 stacks
    c = ra.audit_convergence(nodes, adp.sampler, adp.ACTIONS, n=8000, conf=0.99)
    assert c['n'] == 8000 and c['conf'] == 0.99    # N e IC fazem parte do laudo (critério 2)
    assert c['ok'] is True                         # outliers dentro do orçamento de falso-positivo


def test_actions_unificado_cobre_os_3_spots():
    import blindwar_policy as bw
    for spot in ('sb_open', 'bb_vs_limp', 'sb_vs_iso'):
        _table, acts = bw.SPOTS[spot]
        for a in acts:
            assert a in adp.ACTIONS            # espaço unificado contém cada ação de cada spot


# ---------------- (3) LEDGER PENDENTE-S0 ----------------
def test_ledger_pendente_s0_reconstruivel():
    lg = ra.audit_ledger(adp.ledger_entries())     # critério 3
    assert lg['count'] > 0
    assert lg['entries']                           # entradas brutas presentes p/ reconstrução
    assert all('kind' in e for e in lg['entries'])
    # exercita os 4 caminhos neutros (station/nit/maníaco/ICM-valor)
    assert set(lg['kinds']) == {'iso_widen', 'iso_shrink', 'trap', 'icm_value_crossover'}
    # magnitudes hoje NEUTRAS (efeito zero), mas o intent fica logado
    for e in lg['entries']:
        assert 'intent' in e


# ---------------- parsing / unidade / divergências preservadas ----------------
def test_num_converte_pct():
    assert adp._num('60%') == 0.60
    assert adp._num('1%') == 0.01
    assert adp._num('�') == 0.0          # '—' extraído como replacement char -> 0


def test_divergencias_reportadas_preservadas():
    # as 2 divergências spec↔PDF já reportadas seguem registradas (NOTES), não "corrigidas"
    assert len(adp.NOTES) == 2
    blob = ' '.join(adp.NOTES)
    assert 'BB contra o raise do SB' in blob       # 4º grupo não transcrito
    assert 'iso size' in blob                       # banda 3-3,5× vs guia até 4×


def test_run_e_format_report():
    rep = ra.run(adp)
    assert rep['motor'] == 'blindwar'
    assert rep['fidelity']['checked'] == 33
    assert isinstance(ra.format_report(rep), str)
