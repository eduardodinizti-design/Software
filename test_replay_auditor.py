"""Prova do AUDITOR DE REPLAY genérico + adapter do 3bet. Offline/puro.
Critérios Camille: (1) fidelidade com tolerância declarada e célula nomeada; (2) convergência
com N + IC declarados; (3) ledger PENDENTE-S0 reconstruível. Núcleo idêntico ao do squeeze."""
import replay_auditor as ra
import replay_adapter_3bet as adp


def test_fidelidade_de_fonte_bate_com_a_base_do_guia():
    f = ra.audit_fidelity(adp.fidelity_cells())
    if f['checked'] == 0:
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    assert f['checked'] == 10                     # 5 sizes × fold/equity (cap.1)
    assert f['tol'] == ra.FIDELITY_TOL            # tolerância DECLARADA (critério 1)
    assert f['mismatches'] == []                  # spec == extração independente do PDF
    assert f['skipped'] >= 10                      # itens "sem contraparte" preservados


def test_fidelidade_detecta_discrepancia_injetada():
    cells = [dict(id='x', ours=0.50, base=0.50),  # bate
             dict(id='y', ours=0.50, base=0.40),  # fora da tolerância -> NOMEADA
             dict(id='z', ours=0.10, base=None)]  # sem contraparte -> pulada
    f = ra.audit_fidelity(cells)
    assert f['checked'] == 2 and f['skipped'] == 1
    assert len(f['mismatches']) == 1 and f['mismatches'][0]['id'] == 'y'


def test_convergencia_com_N_e_IC_declarados():
    c = ra.audit_convergence(list(adp.convergence_nodes()), adp.sampler, adp.ACTIONS,
                             n=8000, conf=0.99)
    assert c['n'] == 8000 and c['conf'] == 0.99   # N e IC fazem parte do laudo (critério 2)
    assert c['ok'] is True                         # outliers dentro do orçamento de falso-positivo


def test_ledger_pendente_s0_reconstruivel():
    lg = ra.audit_ledger(adp.ledger_entries())    # critério 3
    assert lg['count'] > 0
    assert lg['entries']                           # entradas brutas presentes p/ reconstrução
    assert all('kind' in e for e in lg['entries'])
    # as entradas do ledger são MAGNITUDES PENDENTE-S0 (não regras determinísticas)
    assert all(e.get('status') == 'PENDENTE-S0' for e in lg['entries'])
    assert 'bluff_expand_suppressed' in lg['kinds'] and 'icm_cut_suppressed' in lg['kinds']


def test_sem_contraparte_preservado_e_num():
    cells = list(adp.fidelity_cells())
    ids = ' '.join(c['id'] for c in cells if c['base'] is None)
    # SPR do pote de 3bet e sizes §2 têm de estar listados como sem contraparte
    assert 'spr_3bet' in ids
    assert 'FOURBET_MULT' in ids or 'THREEBET_BASE_MULT' in ids
    assert adp._num('3,0%') == 3.0               # _num NÃO divide; load_guia_breakeven divide /100
    assert adp._num('—') is None
    assert adp._num('') is None
