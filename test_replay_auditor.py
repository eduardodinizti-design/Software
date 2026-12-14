"""Prova do AUDITOR DE REPLAY (multiway). Offline/puro, impacto em decisão = ZERO.
O multiway NÃO tem solver (guia heurístico) -> a fidelidade de SOLVER não se aplica; auditamos
os INVARIANTES ESTRUTURAIS (monotonicidade, faixas do opener, lei do blefe) + a convergência."""
import replay_auditor as ra


# ---------------- (A) proveniência: solver NÃO SE APLICA ----------------
def test_solver_fidelity_nao_se_aplica():
    assert ra.SOLVER_FIDELITY_APPLICABLE is False
    assert 'SEM solver' in ra.PROVENANCE_NOTE
    s = ra.audit_structural_invariants()
    assert s['solver_fidelity_applicable'] is False


# ---------------- (A1) MONOTONICIDADE exaustiva ----------------
def test_monotonicidade_todas_combinacoes():
    m = ra.audit_monotonicity()
    # 6 classes × 3 posições = 18 combinações classe×posição cobertas
    assert m['combos'] == 18
    assert m['pairs_checked'] > 0
    assert m['violations'] == []
    assert m['ok'] is True


# ---------------- (A2) FAIXAS do opener ----------------
def test_faixas_opener_dentro_do_intervalo():
    r = ra.audit_opener_ranges()
    assert r['checked'] == 3
    assert r['violations'] == []
    assert r['ok'] is True


# ---------------- (A3) LEI DO BLEFE ----------------
def test_lei_do_blefe():
    b = ra.audit_bluff_law()
    assert b['checked'] > 0
    assert b['station_kills_pure_bluff'] is True
    assert b['violations'] == []
    assert b['ok'] is True


def test_invariantes_estruturais_ok():
    s = ra.audit_structural_invariants()
    assert s['ok'] is True


# ---------------- (B) CONVERGÊNCIA por nó ----------------
def test_convergencia_por_no():
    # n menor p/ teste rápido; tolerância coerente com o volume.
    c = ra.audit_sampler_convergence(n=8000, tol=0.03)
    assert c['nodes'] > 0
    assert c['all_ok'] is True
    assert c['worst'] <= 0.03


def test_audit_nodes_dedup():
    nodes = ra.audit_nodes()
    # dedup por distribuição: cada nó único soma 1 e tem ao menos um rótulo
    assert len(nodes) > 0
    for n in nodes:
        assert n['labels']
        assert abs(sum(n['dist'].values()) - 1.0) < 1e-9


def test_audit_all_estrutura():
    rep = ra.audit_all(sampler_n=3000, tol=0.05)
    assert rep['structural']['ok'] is True
    assert rep['convergence']['all_ok'] is True
    # o laudo formatado não levanta
    assert '(A)' in ra._fmt(rep) and '(B)' in ra._fmt(rep)
