"""Prova do AUDITOR DE REPLAY genérico (núcleo canônico, idêntico entre os 7) + adapter do
multiway. Offline/puro, impacto em decisão = ZERO.

Critérios Camille: (1) fidelidade com tolerância declarada e célula nomeada — MAS o multiway
NÃO tem solver, então a fidelidade de fonte é VAZIA e o SUBSTITUTO são os INVARIANTES
ESTRUTURAIS (monotonicidade 18+126 pares, faixas do opener, lei do blefe 245 pontos);
(2) convergência com N + IC declarados; (3) ledger PENDENTE-S0 reconstruível."""
import replay_auditor as ra
import replay_adapter_multiway as adp


# ---------------- núcleo é o canônico (byte-idêntico ao do squeeze) ----------------
def test_nucleo_generico_expoe_contrato():
    # o adapter expõe o contrato que o núcleo genérico consome
    for attr in ('NAME', 'ACTIONS', 'sampler', 'fidelity_cells', 'convergence_nodes',
                 'ledger_entries'):
        assert hasattr(adp, attr)
    assert adp.NAME == 'multiway'


# ---------------- (1) FIDELIDADE: SEM SOLVER -> vazia (substituto = invariantes) ----------------
def test_fidelidade_sem_solver_vazia():
    f = ra.audit_fidelity(adp.fidelity_cells())
    assert f['checked'] == 0                        # sem solver 3-way -> nada a comparar
    assert f['mismatches'] == []
    assert adp.SOLVER_FIDELITY_APPLICABLE is False
    assert 'SEM solver' in adp.PROVENANCE_NOTE


# ---------------- SUBSTITUTO: INVARIANTES ESTRUTURAIS ----------------
def test_invariantes_substituem_fidelidade():
    si = adp.structural_invariants()
    assert si['solver_fidelity_applicable'] is False
    assert si['ok'] is True


def test_monotonicidade_todas_combinacoes():
    m = adp.audit_monotonicity()
    assert m['combos'] == 18                        # 6 classes × 3 posições
    assert m['pairs_checked'] == 126
    assert m['violations'] == []
    assert m['ok'] is True


def test_faixas_opener_dentro_do_intervalo():
    r = adp.audit_opener_ranges()
    assert r['checked'] == 3 and r['violations'] == [] and r['ok'] is True


def test_lei_do_blefe():
    b = adp.audit_bluff_law()
    assert b['checked'] == 245
    assert b['station_kills_pure_bluff'] is True
    assert b['violations'] == [] and b['ok'] is True


# ---------------- (2) CONVERGÊNCIA com N + IC declarados (núcleo genérico) ----------------
def test_convergencia_com_N_e_IC_declarados():
    c = ra.audit_convergence(list(adp.convergence_nodes()), adp.sampler, adp.ACTIONS,
                             n=8000, conf=0.99)
    assert c['n'] == 8000 and c['conf'] == 0.99     # N e IC fazem parte do laudo (critério 2)
    assert c['cells'] == 130                         # 26 nós únicos × 5 ações
    assert c['ok'] is True                           # outliers dentro do orçamento de FP
    assert len(c['outliers']) <= c['budget']


def test_convergencia_nodes_dedup_e_soma1():
    nodes = list(adp.convergence_nodes())
    assert len(nodes) == 26
    for nd in nodes:
        assert abs(sum(nd['dist'].values()) - 1.0) < 1e-9


# ---------------- (3) LEDGER PENDENTE-S0 reconstruível ----------------
def test_ledger_pendente_s0_reconstruivel():
    lg = ra.audit_ledger(adp.ledger_entries())      # critério 3
    assert lg['count'] == 3
    assert lg['entries']
    assert all('kind' in e for e in lg['entries'])
    assert all(e['applied'] == 0.0 for e in lg['entries'])   # magnitudes NEUTRAS
    assert set(lg['kinds']) == {'maniac_value_defends_wider', 'nit_sandwich_boost', 'icm_ramp'}


# ---------------- laudo completo não levanta ----------------
def test_run_e_format_report():
    rep = ra.run(adp)
    assert rep['motor'] == 'multiway'
    txt = ra.format_report(rep)
    assert '(1) FIDELIDADE' in txt and '(2) CONVERG' in txt and '(3) LEDGER' in txt
