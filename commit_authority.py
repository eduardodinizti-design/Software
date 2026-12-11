"""PORTÃO DE AUTORIDADE DE COMMIT da Suprema (Eduardo 30/11, Fase 0 — fechar conflitos de decisão).

PROBLEMA: o executor vivo da Suprema (suprema_act.plan_action / suprema_agente.auto_emit) NUNCA lia
os flags de qualidade do cérebro (execution_allowed/exploratory/validated). O `decision_contract`
— que re-deriva AUTORIDADE de verdade e é usado pelo PPPoker — não entrava no caminho da Suprema.
Resultado: call-off de LIXO (Q6o/Q4o/37o pagando shove) era clicado como se fosse nó validado.

ESTE GATE fecha a CLASSE do crime SEM violar a LEI "nunca abstém": ele só olha o CRIME específico —
PAGAR (commitar ficha) um valor SIGNIFICATIVO SEM autoridade — e, quando falta autoridade, o chamador
rebaixa pro PISO SEGURO (fold enfrentando aposta / check de graça). NUNCA abstém; NUNCA mexe em
fold/check, em agressão first-in (open/steal/iso), em complete pequeno, em mão PREMIUM, nem no pós-flop
(carve-outs das LEIS do Eduardo: sitout_steal / sb_complete / bounty_open / trap_premium / posflop_exec).

PURO/TESTÁVEL: sem captura, sem clique. Decide em bb (espaço de estratégia), não em pixels.
"""
from __future__ import annotations

from decision_contract import evaluate as _evaluate, _is_premium_cards

# Pagar <= isto (blinds, complete do SB, limp) NUNCA é o crime — não arrisca ficha de verdade.
SMALL_COMMIT_BB = 2.0
# Autoridades que LIBERAM commitar ficha (mesma régua do decision_contract/PPPoker).
_AUTHORITATIVE = frozenset({'VALIDATED', 'REFERENCE', 'CALL_OFF', 'SAFETY_PREMIUM'})
# ITEM 3 — A TRAVA (Camille 11/12): o call-off FINO vazava porque este gate re-derivava a
# autoridade CALL_OFF com margem ZERO, enquanto o action_executor exige 0.04. O A6o (folga de
# equity 2,13% = eq 47,31% vs req_icm 45,18%) passava AQUI e seria barrado LÁ. Alinhado à MESMA
# régua do executor (call_margin=0.04): call-off sem folga real FOLDA pro piso seguro. Estreitar
# a range do shove = passo seguinte ("range depois"). VALIDATED/REFERENCE/premium seguem intactos.
CALL_OFF_MARGIN = 0.04   # == ActionExecutor(call_margin=...) default; manter em sincronia


def commit_authorized(advice, *, to_call_bb, hero_cards=None):
    """True se é SEGURO commitar ficha (PAGAR) com este advice; False = rebaixar pro piso seguro.

    Carve-outs que SEMPRE liberam (não são o crime / são LEI):
      - advice não-executável (status != ADVICE): deixa o plan_action tratar;
      - pós-flop (posflop_exec / phase postflop): trilha própria, não gated aqui;
      - pagamento pequeno (to_call < SMALL_COMMIT_BB): complete/blinds;
      - mão genuinamente PREMIUM (TT+/AK/AQ): LEI "premium sempre commita" (cobre trap_premium).
    Senão exige AUTORIDADE de commit (nó validado/referência/call-off com margem). call_margin=
    CALL_OFF_MARGIN (0.04, MESMA régua do action_executor): o call-off precisa de folga real de
    equity sobre o req_icm; sem ela FOLDA pro piso seguro (fecha o leak A6o). "range depois".
    """
    if not isinstance(advice, dict) or advice.get('status') != 'ADVICE':
        return True
    if advice.get('posflop_exec') or advice.get('phase') == 'postflop':
        return True
    if not isinstance(to_call_bb, (int, float)) or to_call_bb < SMALL_COMMIT_BB:
        return True
    if _is_premium_cards(hero_cards or []):
        return True
    verdict = _evaluate(advice, action='CALL', hero_cards=(hero_cards or []),
                        action_available=True, call_margin=CALL_OFF_MARGIN)
    return verdict.get('authority') in _AUTHORITATIVE


def commit_authority_label(advice, *, to_call_bb, hero_cards=None):
    """RÓTULO de autoridade (string) deste advice, p/ AUDITORIA/shadow — o que `commit_authorized`
    calcula internamente mas descarta (devolvia só o booleano). Mesma fonte de verdade (decision_contract.
    evaluate) e mesmos carve-outs do gate. Fecha o `authority=None` que o caminho Suprema logava no shadow
    (bug 02/12: call-off autorizado virava `fora_dos_trilhos` falso). NÃO afeta a trava — só descreve.
    Devolve VALIDATED/REFERENCE/CALL_OFF/SAFETY_*/NONE (ou None se o advice não é executável)."""
    if not isinstance(advice, dict) or advice.get('status') != 'ADVICE':
        return None
    if advice.get('posflop_exec') or advice.get('phase') == 'postflop':
        return 'POSTFLOP_FRACTION'
    if _is_premium_cards(hero_cards or []):
        return 'SAFETY_PREMIUM'
    verdict = _evaluate(advice, action='CALL', hero_cards=(hero_cards or []),
                        action_available=True, call_margin=CALL_OFF_MARGIN)
    return verdict.get('authority')
