"""Fase 0 (Eduardo 30/11): portão de AUTORIDADE DE COMMIT — fecha o crime Q6o/Q4o (PAGAR ficha
significativa SEM autoridade), sem violar 'nunca abstém' nem as LEIS (premium/complete/postflop)."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)

import commit_authority as CA
from suprema_state import SupremaTable
import suprema_act as A

TRASH = ['6h', 'Qc']       # Q6o
PREMIUM = ['Ah', 'As']     # AA
ADV = lambda rec, **kw: dict(status='ADVICE', recommended=rec, **kw)


# ---------- commit_authority.commit_authorized ----------
def test_calloff_sem_margem_lixo_NAO_autorizado():
    # o crime: call-off cujo equity NÃO cobre o req -> sem autoridade -> rebaixa (False)
    adv = ADV('call', spot='call_off_vs_open_shove', equity=0.35, required_equity_icm=0.50)
    assert CA.commit_authorized(adv, to_call_bb=15.7, hero_cards=TRASH) is False


def test_calloff_com_margem_autorizado():
    adv = ADV('call', spot='call_off_vs_open_shove', equity=0.60, required_equity_icm=0.45)
    assert CA.commit_authorized(adv, to_call_bb=15.7, hero_cards=TRASH) is True


def test_no_validado_sem_no_NAO_autorizado():
    # fallback 'nunca abstém' (sem node_id, validated=False) pagando grande -> sem autoridade
    adv = ADV('call', validated=False, exploratory=True, spot='vs_open')
    assert CA.commit_authorized(adv, to_call_bb=12.0, hero_cards=TRASH) is False


def test_no_validado_autorizado():
    adv = ADV('call', validated=True, node_id='n1', spot='vs_open')
    assert CA.commit_authorized(adv, to_call_bb=12.0, hero_cards=TRASH) is True


def test_premium_sempre_autorizado():
    # LEI: premium sempre commita (cobre trap_premium flat). Mesmo sem nó/validação.
    adv = ADV('call', validated=False, spot='vs_open')
    assert CA.commit_authorized(adv, to_call_bb=30.0, hero_cards=PREMIUM) is True


def test_complete_pequeno_nao_e_crime():
    adv = ADV('call', validated=False, spot='vs_open')
    assert CA.commit_authorized(adv, to_call_bb=0.75, hero_cards=TRASH) is True


def test_postflop_isento():
    adv = ADV('call', validated=False, phase='postflop')
    assert CA.commit_authorized(adv, to_call_bb=20.0, hero_cards=TRASH) is True


# ---------- commit_authority.commit_authority_label (rótulo p/ shadow, 02/12) ----------
def test_label_calloff_com_margem_e_CALL_OFF():
    adv = ADV('call', spot='call_off_vs_open_shove', equity=0.60, required_equity_icm=0.45)
    assert CA.commit_authority_label(adv, to_call_bb=15.7, hero_cards=TRASH) == 'CALL_OFF'


def test_label_validado_e_VALIDATED():
    adv = ADV('call', validated=True, node_id='n1', spot='vs_open')
    assert CA.commit_authority_label(adv, to_call_bb=12.0, hero_cards=TRASH) == 'VALIDATED'


def test_label_premium_e_SAFETY_PREMIUM():
    adv = ADV('call', validated=False, spot='vs_open')
    assert CA.commit_authority_label(adv, to_call_bb=30.0, hero_cards=PREMIUM) == 'SAFETY_PREMIUM'


def test_label_postflop_e_POSTFLOP_FRACTION():
    adv = ADV('call', validated=False, phase='postflop')
    assert CA.commit_authority_label(adv, to_call_bb=20.0, hero_cards=TRASH) == 'POSTFLOP_FRACTION'


def test_label_nao_advice_e_None():
    assert CA.commit_authority_label(dict(status='ABSTAIN'), to_call_bb=20.0) is None


def test_label_concorda_com_o_gate_booleano_fora_dos_carveouts():
    # Invariante: no caminho de commit real (sem carve-out premium/postflop), label autoritativo
    # <=> commit_authorized True. Protege o shadow de divergir da trava.
    for adv, tc in [(ADV('call', spot='call_off_vs_open_shove', equity=0.60, required_equity_icm=0.45), 15.7),
                    (ADV('call', validated=True, node_id='n1'), 12.0),
                    (ADV('call', spot='call_off_vs_open_shove', equity=0.30, required_equity_icm=0.55), 15.7),
                    (ADV('call', validated=False, exploratory=True), 12.0)]:
        lbl = CA.commit_authority_label(adv, to_call_bb=tc, hero_cards=TRASH)
        b = CA.commit_authorized(adv, to_call_bb=tc, hero_cards=TRASH)
        assert (lbl in CA._AUTHORITATIVE) == b, (adv, lbl, b)


def test_shadow_nao_marca_calloff_autorizado_fora_dos_trilhos():
    # Ponta-a-ponta do bug: call-off AUTORIZADO que diverge do fold recomendado NÃO é alarme.
    import shadow_mode as sm
    v = sm.classify_decision(dict(validated=False, authority='CALL_OFF',
                                  gto_recommended='fold', bot_action='call'))
    assert v != 'fora_dos_trilhos'


# ---------- plan_action honra a flag ----------
def _table(prompt, bb_chips=500):
    t = SupremaTable(bb_chips=bb_chips)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": prompt}})
    return t


ONLY_CALL = {"fold": True, "check": None, "call": 5000, "raise": None, "all_in": None}
FACING_CHECK_FREE = {"fold": True, "check": True, "call": None, "raise": None, "all_in": None}


def test_plan_jam_sem_autoridade_folda_nao_paga():
    # intenção all_in, só CALL disponível, SEM autoridade -> PISO SEGURO (fold), nunca call-off cego
    p = A.plan_action(ADV('all_in', commit_authorized=False), _table(ONLY_CALL))
    assert p['action'] == A.FOLD
    assert 'AUTORIDADE' in p['reason']


def test_plan_jam_com_autoridade_paga_normal():
    # com autoridade (premium/validado) segue pagando quando é a única forma de pôr ficha
    p = A.plan_action(ADV('all_in', commit_authorized=True), _table(ONLY_CALL))
    assert p['action'] == A.CALL


def test_plan_jam_sem_flag_mantem_comportamento_antigo():
    # sem a flag (None) -> comportamento legado preservado (paga; regra 'jamais folda premium')
    p = A.plan_action(ADV('all_in'), _table(ONLY_CALL))
    assert p['action'] == A.CALL


def test_plan_call_sem_autoridade_folda():
    p = A.plan_action(ADV('call', commit_authorized=False), _table(ONLY_CALL))
    assert p['action'] == A.FOLD


def test_plan_call_sem_autoridade_mas_check_gratis_checa():
    p = A.plan_action(ADV('call', commit_authorized=False), _table(FACING_CHECK_FREE))
    assert p['action'] == A.CHECK
