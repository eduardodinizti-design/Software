"""Prova do AUDITOR DE REPLAY genérico (núcleo canônico, byte-idêntico ao do squeeze) + adapter
da c-bet OOP / defesa do BB. Offline/puro. Critérios Camille: (1) fidelidade com tolerância
declarada e célula NOMEADA; (2) convergência com N + IC 99% declarados + orçamento de FP;
(3) ledger PENDENTE-S0 reconstruível. + derivação (A') ×0,8, fora da fidelidade."""
import bb_defense_policy as bp
import replay_adapter_cbetoop as adp
import replay_auditor as ra


# ---------------- (1) FIDELIDADE DE FONTE — PARTE B ----------------
def test_fidelidade_de_fonte_bate_com_a_base_do_guia():
    f = ra.audit_fidelity(adp.fidelity_cells())
    if f['checked'] == 0:
        import pytest
        pytest.skip("base do guia (S0) não encontrada neste checkout")
    assert f['checked'] == 18                      # 6 texturas × 3 ações (call/raise/fold)
    assert f['skipped'] == 7                        # 7 freq da PARTE A (derivação, base=None)
    assert f['tol'] == ra.FIDELITY_TOL             # tolerância DECLARADA (critério 1)
    assert f['mismatches'] == []                   # VERBATIM == extração independente do PDF


def test_linha_0_99_e_fiel_nao_e_discrepancia():
    # K/Q-alto soma 0,99 (arredondamento do solver) e é FIEL -> não aparece como discrepância
    f = ra.audit_fidelity(adp.fidelity_cells())
    if f['checked'] == 0:
        import pytest
        pytest.skip("base do guia não encontrada")
    kq = bp.DEFENSE_35[bp.TEX_KQ_HIGH]
    assert abs(sum(kq.values()) - 0.99) < 1e-9
    assert not any(bp.TEX_KQ_HIGH in m['id'] for m in f['mismatches'])


def test_fidelidade_detecta_discrepancia_injetada():
    cells = [dict(id='x', ours=0.50, base=0.50),   # bate
             dict(id='y', ours=0.50, base=0.40),   # fora da tolerância -> NOMEADA
             dict(id='z', ours=0.10, base=None)]   # sem contraparte -> pulada
    f = ra.audit_fidelity(cells)
    assert f['checked'] == 2 and f['skipped'] == 1
    assert len(f['mismatches']) == 1 and f['mismatches'][0]['id'] == 'y'


# ---------------- (2) CONVERGÊNCIA — N + IC declarados ----------------
def test_convergencia_com_N_e_IC_declarados():
    c = ra.audit_convergence(list(adp.convergence_nodes()), adp.sampler, adp.ACTIONS,
                             n=8000, conf=0.99)
    assert c['n'] == 8000 and c['conf'] == 0.99    # N e IC fazem parte do laudo (critério 2)
    assert c['cells'] == 585                        # 117 nós × 5 ações da união
    assert c['ok'] is True                          # outliers dentro do orçamento de FP


# ---------------- (3) LEDGER PENDENTE-S0 ----------------
def test_ledger_pendente_s0_reconstruivel():
    lg = ra.audit_ledger(adp.ledger_entries())      # critério 3
    assert lg['count'] > 0
    assert lg['entries']                            # entradas brutas presentes p/ reconstrução
    assert all('kind' in e for e in lg['entries'])
    # só efeitos CONTÍNUOS (neutros) entram — magnitude neutra PENDENTE-S0
    assert all(e['mode'] == 'continuo' for e in lg['entries'])
    assert all(e['magnitude'] == 'PENDENTE-S0' for e in lg['entries'])


# ---------------- (A') DERIVAÇÃO ×0,8 (fora da fidelidade) ----------------
def test_derivacao_fator_08_fora_da_fidelidade():
    d = adp.check_derivation()
    if not d['available']:
        import pytest
        pytest.skip("base do guia não encontrada")
    assert d['factor'] == 0.80 and d['kind'] == 'derivacao'
    assert d['checked'] == 7 and d['mismatches'] == []


# ---------------- run completo + _num ----------------
def test_run_completo_estrutura():
    rep = ra.run(adp)
    assert rep['motor'] == 'cbet_oop'
    assert set(rep) == {'motor', 'fidelity', 'convergence', 'ledger'}


def test_num_nao_divide():
    assert abs(adp._num('33%') - 33.0) < 1e-9       # _num NÃO divide; o loader divide /100
    assert adp._num('�') == 0.0
    assert adp._num('') == 0.0
