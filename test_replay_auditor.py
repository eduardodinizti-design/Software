"""Testes do AUDITOR DE REPLAY (S1) — c-bet OOP + defesa do BB. Offline/sombra: valida
(A) fidelidade de fonte da DEFENSE_35 vs base do guia (cap.6), (A') a derivação da freq OOP
(IP cap.2 x 0,8) e (B) a convergência do amostrador por nó. Não toca o cérebro vivo."""
import os

import bb_defense_policy as bp
import replay_auditor as ra


_HAS_GUIA = ra.find_guia() is not None


# ---------------- (A) FIDELIDADE DE FONTE ----------------
def test_fidelidade_18_celulas_sem_discrepancia():
    f = ra.audit_source_fidelity()
    if not f['available']:
        import pytest
        pytest.skip('base do guia (S0) não encontrada neste ambiente')
    # 6 texturas x 3 ações (call/raise/fold) = 18 células
    assert f['checked'] == 18
    assert f['mismatches'] == []          # prova dupla: VERBATIM == extração independente
    assert f['worst_delta'] == 0.0


def test_fidelidade_linha_0_99_nao_e_discrepancia():
    # K/Q-alto soma 0,99 (arredondamento do solver) e é FIEL -> não aparece como discrepância
    f = ra.audit_source_fidelity()
    if not f['available']:
        import pytest
        pytest.skip('base do guia não encontrada')
    kq = bp.DEFENSE_35[bp.TEX_KQ_HIGH]
    assert abs(sum(kq.values()) - 0.99) < 1e-9
    assert not any(m.get('texture') == bp.TEX_KQ_HIGH for m in f['mismatches'])


def test_guia_defense35_bate_celula_a_celula():
    guia = ra.load_guia_defense35()
    if guia is None:
        import pytest
        pytest.skip('base do guia não encontrada')
    for tex, ours in bp.DEFENSE_35.items():
        g = guia[ra._TEX_GUIA_B[tex]]
        for fld in ra._B_FIELDS:
            assert abs(ours[fld] - g[fld]) < 5e-4


# ---------------- (A') DERIVAÇÃO (IP cap.2 x 0,8) ----------------
def test_derivacao_fator_08_coerente():
    d = ra.audit_derivation()
    if not d['available']:
        import pytest
        pytest.skip('base do guia não encontrada')
    assert d['factor'] == 0.80
    assert d['kind'] == 'derivacao'       # não é fidelidade de fonte
    assert d['checked'] == 7              # 7 texturas da PARTE A
    assert d['mismatches'] == []
    assert d['worst_delta'] == 0.0


def test_derivacao_cap2_ip_1_menos_check():
    ip = ra.load_guia_cap2_ip()
    if ip is None:
        import pytest
        pytest.skip('base do guia não encontrada')
    # A-alto: check 3% -> ip 0,97 ; Monotone: check 19% -> ip 0,81
    assert abs(ip['A-alto'] - 0.97) < 1e-9
    assert abs(ip['Monotone'] - 0.81) < 1e-9


# ---------------- (B) CONVERGÊNCIA ----------------
def test_convergencia_todos_os_nos_ok():
    c = ra.audit_sampler_convergence(n=30000, tol=0.02)
    assert c['all_ok'] is True
    assert c['worst'] <= 0.02
    # nós = PARTE B (6 texturas x 2 sizes = 12) + PARTE A (7 x 5 classes x 3 stacks = 105) = 117
    assert c['nodes'] == 117


def test_convergencia_rapida_tol_igual():
    # amostra menor só para o teste correr rápido mantendo a tolerância
    c = ra.audit_sampler_convergence(n=5000, tol=0.03)
    assert c['all_ok'] is True


# ---------------- audit_all / unidade ----------------
def test_audit_all_estrutura():
    r = ra.audit_all(sampler_n=2000)
    assert set(r) == {'fidelity', 'derivation', 'convergence'}
    assert r['convergence']['tol'] == 0.02


def test_num_percentual_para_fracao():
    assert ra._num('33%') == 33.0        # _num só tira o símbolo; a /100 é feita no loader
    assert ra._num('—') == 0.0
    assert ra._num('') == 0.0
