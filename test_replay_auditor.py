"""Testes do AUDITOR DE REPLAY do blind war (S1). (A) fidelidade de fonte (tabelas-mãe × base
do guia S0, cap.16) e (B) convergência do amostrador. Offline/sombra; não toca o cérebro vivo."""
import replay_auditor as ra
import blindwar_policy as bw


# ---------------- unidade / parsing ----------------
def test_num_converte_pct_e_vazio():
    assert ra._num('60%') == 0.60
    assert ra._num('1%') == 0.01
    assert ra._num('10%') == 0.10
    assert ra._num('�') == 0.0      # '—' do PDF (replacement char)
    assert ra._num('') == 0.0


# ---------------- (A) FIDELIDADE DE FONTE ----------------
def test_guia_carrega():
    g = ra.load_guia_cap16()
    assert g is not None, 'base do guia S0 não encontrada (cross-worktree)'
    assert 'sb_open' in g['tables']
    assert 'bb_vs_limp' in g['tables']
    assert 'sb_vs_iso' in g['tables']


def test_fidelidade_bate_celula_a_celula():
    f = ra.audit_source_fidelity()
    assert f['available'] is True
    # as 3 tabelas × 3 stacks × (4+3+4) ações = 33 células
    assert f['checked'] == 33
    assert f['mismatches'] == [], 'DISCREPÂNCIA de fonte: %r' % (f['mismatches'],)


def test_fidelidade_valores_ancora():
    g = ra.load_guia_cap16()['tables']
    # confere algumas âncoras explicitamente (spec == extração independente)
    assert g['sb_open'][100]['limp'] == 0.77
    assert g['bb_vs_limp'][25]['iso'] == 0.33
    assert g['sb_vs_iso'][100]['limp_raise'] == 0.10
    assert g['sb_vs_iso'][25]['limp_shove'] == 0.12
    # o all-in do SB a 100bb é '—' -> 0.0 (verbatim; o amostrador normaliza)
    assert g['sb_open'][100]['all_in'] == 0.0


def test_grupo_nao_transcrito_registrado():
    f = ra.audit_source_fidelity()
    nt = f['not_transcribed']
    assert nt['group'] == 'BB contra o raise do SB'
    assert len(nt['actions']) == 4       # Fold/Call/3bet/All-in — roteado à defesa BB×open (§5)


# ---------------- (B) CONVERGÊNCIA ----------------
def test_convergencia_amostrador():
    # amostrador determinístico por semente (seeds 0..n-1) -> n fixo = resultado fixo.
    c = ra.audit_sampler_convergence(n=8000, tol=0.02)
    assert c['all_ok'] is True, 'nós fora da tolerância: %r' % (
        [r for r in c['rows'] if not r['ok']],)
    assert c['worst'] <= 0.02
    # 3 spots × 3 stacks = 9 nós
    assert len(c['rows']) == 9


def test_audit_all_estrutura():
    rep = ra.audit_all(sampler_n=2000)
    assert set(rep.keys()) == {'fidelity', 'convergence'}
    assert rep['fidelity']['checked'] == 33
    assert isinstance(ra._fmt(rep), str)
