"""ITEM 3 — A TRAVA (Camille 11/12): o call-off FINO não comita mais.

Leak original (A6o, ao vivo): `commit_authority` re-derivava autoridade CALL_OFF com margem ZERO,
enquanto o `action_executor` exige 0.04. O A6o (folga de equity 2,13% = eq 47,31% vs req_icm 45,18%)
passava na Suprema e seria barrado no executor. Conserto escolhido (Camille): ALINHAR a margem a 0.04
(MESMA régua do executor) — não honrar o flag `execution_allowed=False` (que está em TODA decisão por
design e bloquearia tudo). VALIDATED/REFERENCE/premium seguem intactos. "range depois".

Arquivo LIMPO (sem sys.path.insert pro clone stale `_repo_software`) -> importa o Next atual."""
import commit_authority as CA
import decision_contract as DC
import suprema_act as A
from suprema_state import SupremaTable

# A6o = Ás-6 offsuit (NÃO é premium: 'A6' ∉ {'AK','AQ'}). Call-off sintetizado como o advise_call_off
# o emite: execution_allowed=False/exploratory=True, com a folga FINA que vazou.
HERO_A6O = ['Ad', '6c']
A6O_CALLOFF = dict(status='ADVICE', spot='call_off_vs_3bet_shove', recommended='call',
                   equity=0.4731, required_equity=0.4518, required_equity_icm=0.4518,
                   execution_allowed=False, exploratory=True, validated=False,
                   caveats=['EXPLORATORY_NOT_FOR_EXECUTION'])
BIG_CALL_BB = 15.0   # > SMALL_COMMIT_BB (não é complete/blind)


# ---------- replay do A6o: agora FOLDA ----------
def test_a6o_calloff_fino_NAO_comita():
    # eq-req = 0.0213 < 0.04 -> CALLOFF_NA_FRONTEIRA -> sem autoridade -> piso seguro
    assert CA.commit_authorized(A6O_CALLOFF, to_call_bb=BIG_CALL_BB, hero_cards=HERO_A6O) is False


def test_margem_0_deixava_passar_004_barra():
    # prova direta da causa-raiz no contrato: a régua ANTIGA (0.0) autorizava; a NOVA (0.04) barra.
    v_antigo = DC.evaluate(A6O_CALLOFF, action='CALL', hero_cards=HERO_A6O, call_margin=0.0)
    assert v_antigo['execution_allowed'] is True            # o leak
    v_novo = DC.evaluate(A6O_CALLOFF, action='CALL', hero_cards=HERO_A6O, call_margin=0.04)
    assert v_novo['execution_allowed'] is False
    assert 'CALLOFF_NA_FRONTEIRA' in v_novo['blockers']


def test_commit_authority_usa_a_regua_do_executor():
    # a constante do gate casa com o default do ActionExecutor (anti-divergência futura)
    import action_executor as AE
    assert CA.CALL_OFF_MARGIN == 0.04
    import inspect
    assert inspect.signature(AE.ActionExecutor.__init__).parameters['call_margin'].default == 0.04


# ---------- o que NÃO pode quebrar ----------
def test_calloff_com_folga_real_AINDA_comita():
    # folga 0.15 >= 0.04 -> CALL_OFF segue autoritativo (feature preservada; re-derivação mantida)
    adv = dict(status='ADVICE', spot='call_off_vs_3bet_shove', recommended='call',
               equity=0.60, required_equity_icm=0.45, execution_allowed=False, exploratory=True)
    assert CA.commit_authorized(adv, to_call_bb=BIG_CALL_BB, hero_cards=['2h', '7d']) is True


def test_premium_calloff_fino_AINDA_paga():
    # LEI 'nunca folda premium': carve-out ANTES do _evaluate -> AA paga mesmo com folga fina
    adv = dict(A6O_CALLOFF)
    assert CA.commit_authorized(adv, to_call_bb=BIG_CALL_BB, hero_cards=['Ah', 'Ad']) is True


def test_validado_e_referencia_intactos():
    val = dict(status='ADVICE', recommended='call', validated=True, node_id='n1', spot='vs_open')
    assert CA.commit_authorized(val, to_call_bb=12.0, hero_cards=['6h', 'Qc']) is True
    ref = dict(status='ADVICE', recommended='call', validated=False, node_id='n1', spot='vs_open')
    assert CA.commit_authorized(ref, to_call_bb=12.0, hero_cards=['6h', 'Qc']) is True


# ---------- rótulo de shadow acompanha a trava ----------
def test_label_a6o_fino_e_NONE():
    assert CA.commit_authority_label(A6O_CALLOFF, to_call_bb=BIG_CALL_BB, hero_cards=HERO_A6O) == 'NONE'


def test_label_calloff_folga_real_e_CALL_OFF():
    adv = dict(status='ADVICE', spot='call_off_vs_3bet_shove', equity=0.60, required_equity_icm=0.45)
    assert CA.commit_authority_label(adv, to_call_bb=BIG_CALL_BB, hero_cards=['2h', '7d']) == 'CALL_OFF'


# ---------- ponta-a-ponta: A6o folda no plano da Suprema ----------
def _table(prompt, bb_chips=500):
    t = SupremaTable(bb_chips=bb_chips)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": prompt}})
    return t


FACING_BET = {"fold": True, "check": None, "call": 5000, "raise": None, "all_in": None}


def test_end_to_end_a6o_folda_no_plan_action():
    # o gate False -> plan_action rebaixa pro piso seguro (fold enfrentando aposta), nunca paga cego
    assert CA.commit_authorized(A6O_CALLOFF, to_call_bb=BIG_CALL_BB, hero_cards=HERO_A6O) is False
    adv = dict(A6O_CALLOFF, commit_authorized=False)
    p = A.plan_action(adv, _table(FACING_BET))
    assert p['action'] == A.FOLD
    assert 'AUTORIDADE' in p['reason']
