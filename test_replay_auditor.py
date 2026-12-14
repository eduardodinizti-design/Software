"""Prova do AUDITOR DE REPLAY genérico + adapter do squeeze. Offline/puro.
Critérios Camille: (1) fidelidade com tolerância declarada e célula nomeada; (2) convergência
com N + IC declarados; (3) ledger PENDENTE-S0 reconstruível."""
import replay_auditor as ra
import replay_adapter_squeeze as adp


def test_fidelidade_de_fonte_bate_com_a_base_do_guia():
    f = ra.audit_fidelity(adp.fidelity_cells())
    if f['checked'] == 0:
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    assert f['checked'] == 100                    # 5 spots × 4 stacks × 5 campos
    assert f['tol'] == ra.FIDELITY_TOL            # tolerância DECLARADA (critério 1)
    assert f['mismatches'] == []                  # spec == extração independente do PDF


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


def test_parse_spot_label_e_num():
    assert adp.parse_spot_label('CO abre, BTN paga -> BB') == ('CO', 'BTN', 'BB')
    assert adp.parse_spot_label('UTG abre, HJ paga -> BTN') == ('UTG', 'HJ', 'BTN')
    assert abs(adp._num('3,0%') - 3.0) < 1e-9     # _num NÃO divide; load_guia_cap15 divide /100
    assert adp._num('�') == 0.0              # '—' extraído como replacement char -> 0
