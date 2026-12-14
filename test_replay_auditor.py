"""Testes do AUDITOR DE REPLAY do 3bet (S1). Offline/sombra. Usa a base do guia cross-worktree
quando disponível; os testes de convergência usam N menor p/ rodar rápido."""
import replay_auditor as ra
import threebet_policy as tp


# ---------------- (A) FIDELIDADE ----------------
def test_guia_breakeven_carrega():
    g = ra.load_guia_breakeven()
    # a base pode não estar presente no ambiente; se estiver, tem os sizes-chave
    if g is not None:
        for size in (33, 50, 66, 75, 100):
            assert size in g
            assert 0.0 <= g[size]['fold_needed'] <= 1.0
            assert 0.0 <= g[size]['equity'] <= 1.0


def test_fidelidade_breakeven_bate():
    rep = ra.audit_source_fidelity()
    if not rep['available']:
        # sem base: a auditoria se declara indisponível, não inventa comparação
        assert rep['checked'] == 0
        return
    # com base: nossos 5 sizes x 2 campos = 10 células conferidas, TODAS batem
    assert rep['checked'] >= 10
    assert rep['mismatches'] == [], 'DISCREPANCIA de fonte: %r' % rep['mismatches']


def test_sem_contraparte_listado_nao_comparado():
    rep = ra.audit_source_fidelity()
    itens = ' '.join(nc['item'] for nc in rep['no_counterpart'])
    # SPR do pote de 3bet e sizes §2 têm de estar marcados "sem contraparte"
    assert 'spr_3bet' in itens
    assert 'FOURBET_MULT' in itens or 'BASE_MULT' in itens


def test_num_unidades():
    assert ra._num('25%') == 25.0
    assert ra._num('3,0%') == 3.0
    assert ra._num('—') is None
    assert ra._num('') is None


# ---------------- (B) CONVERGÊNCIA ----------------
def test_convergencia_amostrador():
    # N menor p/ velocidade; a tolerância do laudo é 0,02, aqui afrouxa levemente p/ ruído de N
    rep = ra.audit_sampler_convergence(n=8000, tol=0.03)
    assert rep['nodes'] > 0
    assert rep['all_ok'], 'pior=%s em %r' % (rep['worst'], rep['worst_at'])


def test_convergencia_no_conhecido():
    # nó sintético 50/50 converge dentro de 0,02 em 30k
    dist = {'fold': 0.0, 'call': 0.0, 'sized': 0.5, 'all_in': 0.5}
    n = 30000
    tally = {k: 0 for k in tp._ACTIONS}
    for seed in range(n):
        a, _ = tp.sample_action(dist, seed=seed)
        tally[a] += 1
    assert abs(tally['all_in'] / n - 0.5) < 0.02


def test_audit_all_estrutura():
    rep = ra.audit_all(sampler_n=2000)
    assert 'fidelity' in rep and 'convergence' in rep
    assert isinstance(rep['fidelity']['no_counterpart'], list)
    assert rep['convergence']['tol'] == 0.02
