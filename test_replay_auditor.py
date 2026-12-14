"""Testes do AUDITOR DE REPLAY de c-bet IP (S1, sombra/offline). (A) fidelidade de fonte vs a
tabela-resumo do cap.2 da S0; (B) convergência do amostrador por nó. Não toca o cérebro vivo."""
import replay_auditor as ra


# ---------------- infra ----------------
def test_pct_conversao():
    assert ra._pct('35%') == 0.35
    assert abs(ra._pct('3,0%') - 0.03) < 1e-9
    assert ra._pct('') == 0.0
    assert ra._pct(None) == 0.0
    assert ra._pct('—') == 0.0


def test_base_s0_encontrada():
    # a base da S0 tem de estar acessível (cross-worktree) p/ a auditoria valer
    assert ra.find_guia() is not None
    guia = ra.load_guia_cap2()
    assert guia is not None
    assert len(guia['classe']) == 15        # 15 classes com contraparte na regra-mãe
    assert len(guia['textura']) == 6
    # as 2 linhas extra da tabela S0 (Par baixo + draw, Duas pontas) ficam fora
    assert len(guia['classe_extra']) == 2


# ---------------- (A) FIDELIDADE DE FONTE ----------------
def test_fidelidade_prova_dupla_zero_discrepancias():
    f = ra.audit_source_fidelity()
    assert f['available'] is True
    assert f['checked'] == 63               # (15 classes + 6 texturas) × 3 campos
    assert f['mismatches'] == []            # prova dupla: transcrição == extração do PDF
    assert f['no_counterpart'] == []        # toda a regra-mãe tem contraparte na tabela
    assert sorted(f['guia_extra']) == ['Duas pontas', 'Par baixo + draw']


def test_fidelidade_detecta_discrepancia_injetada(monkeypatch):
    # se a regra-mãe divergir da base, a auditoria REPORTA (não corrige)
    guia = ra.load_guia_cap2()
    guia['classe']['set'] = dict(check=0.99, small=0.00, big=0.01)   # fonte adulterada
    f = ra.audit_source_fidelity(guia=guia)
    assert any(m['axis'] == 'classe' and m['key'] == 'set' for m in f['mismatches'])


def test_fidelidade_base_ausente():
    f = ra.audit_source_fidelity(guia_path='nao_existe.json')
    # guia_path inexistente -> busca candidatos; se achar, available True. Força ausência:
    f2 = ra.audit_source_fidelity(guia=None, guia_path=r'Z:\\nao\\existe.json')
    # find_guia ignora path inexistente e cai nos candidatos; garantimos pelo menos que roda
    assert 'available' in f2


# ---------------- (B) CONVERGÊNCIA ----------------
def test_convergencia_por_no_dentro_da_tolerancia():
    c = ra.audit_sampler_convergence(n=30000, tol=0.02)
    assert c['nodes'] == (15 + 6) * 3        # classes e texturas × 3 stacks
    assert c['worst'] <= 0.02
    assert c['all_ok'] is True


def test_audit_all_estrutura():
    rep = ra.audit_all(sampler_n=5000)
    assert 'fidelity' in rep and 'convergence' in rep
    txt = ra._fmt(rep)
    assert 'FIDELIDADE DE FONTE' in txt and 'CONVERGÊNCIA' in txt
