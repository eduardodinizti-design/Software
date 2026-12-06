"""TRAVA do planejador de ação da Suprema (Fase 2, offline): decisão do cérebro + prompt
real -> plano concreto, GATED pelas ações legais, com os fallbacks de segurança do PPPoker."""
import unittest

from suprema_state import SupremaTable
import suprema_act as A


def _table_with_prompt(gamer_prompt, bb_chips=500):
    t = SupremaTable(bb_chips=bb_chips)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": gamer_prompt}})
    return t


ADV = lambda rec, **kw: dict(status='ADVICE', recommended=rec, **kw)

# prompt tipico facing-bet: pode foldar/pagar(500)/aumentar(range)/all-in
FACING = {"fold": True, "check": None, "call": 500,
          "raise": "range,1000,10000,2X,1000,3X,1500,4X,2000", "all_in": True}
# prompt tipico pote nao-aberto: pode checar/apostar/all-in
OPEN = {"fold": True, "check": True, "call": None,
        "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": True}
IDLE = {"fold": None, "check": None, "call": None, "raise": None, "all_in": None}
# prompt POS-FLOP sem aposta anterior: fold/check/APOSTAR('bet', presets de POTE)/all-in.
# A acao legal e 'bet' (NAO 'raise'); mesmo botao Apostar/Aumentar, range com presets de pote.
POSFLOP_BET = {"fold": True, "check": True, "call": None, "raise": None, "all_in": True,
               "bet": "range,600,282360,1/2 POT,3300,2/3 POT,4400,1 POT,6600"}


class PlanAction(unittest.TestCase):

    def test_nao_e_a_vez(self):
        p = A.plan_action(ADV('raise', sizing={'size_bb': 3}), _table_with_prompt(IDLE))
        self.assertEqual(p['action'], A.WAIT)

    def test_raise_size_bb_vira_chips_e_preset(self):
        p = A.plan_action(ADV('raise', sizing={'size_bb': 3}), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.RAISE)
        self.assertEqual(p['chips'], 1500.0)          # 3 * 500
        self.assertEqual(p['preset'], '3X')           # preset mais proximo (1500)

    def test_raise_clamp_min(self):
        p = A.plan_action(ADV('raise', sizing={'size_bb': 1}), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.RAISE)
        self.assertEqual(p['chips'], 1000.0)          # 500 -> clamp p/ min 1000

    def test_raise_no_teto_vira_all_in(self):
        p = A.plan_action(ADV('raise', sizing={'size_bb': 30}), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.ALL_IN)       # 15000 >= max 10000 + all_in legal

    def test_all_in_direto(self):
        p = A.plan_action(ADV('all_in'), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.ALL_IN)

    def test_fold_de_graca_vira_check(self):
        p = A.plan_action(ADV('fold'), _table_with_prompt(OPEN))   # check disponivel
        self.assertEqual(p['action'], A.CHECK)
        self.assertIn('GRATIS', p['reason'])

    def test_fold_real_quando_sem_check(self):
        p = A.plan_action(ADV('fold'), _table_with_prompt(FACING))  # sem check
        self.assertEqual(p['action'], A.FOLD)

    def test_fold_facing_bet_com_check_velho_NAO_paga(self):
        # BUG Ah5d #26 (25/11): estado VELHO/flicker traz 'check' E 'call' juntos (vilao apostou
        # DEPOIS do hero checar). Cerebro=fold -> convertia p/ CHECK -> clicava o botao check/CALL
        # = PAGAVA o fold (call de 3189 com as-alto). Agora: FOLDA, nunca paga.
        stale = {"fold": True, "check": True, "call": 3189,
                 "raise": "range,6000,60000,2X,6000", "all_in": True}
        p = A.plan_action(ADV('fold'), _table_with_prompt(stale))
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'fold')

    def test_fold_facing_bet_com_call_BOOLEANO_e_check_velho_NAO_paga(self):
        # Ao vivo a Suprema manda call=True (booleano) -> call_amount fica None. Gatear so em
        # call_amount deixaria o buraco: aqui o sinal e 'call' estar nas acoes legais.
        stale = {"fold": True, "check": True, "call": True,
                 "raise": "range,6000,60000,2X,6000", "all_in": True}
        t = _table_with_prompt(stale)
        self.assertIn('call', t.legal_actions())     # call booleano entra como acao legal
        self.assertIsNone(t.prompt.get('call_amount'))
        p = A.plan_action(ADV('fold'), t)
        self.assertEqual(p['action'], A.FOLD)

    def test_check_facing_bet_velho_NAO_vira_call_pago(self):
        # Mesma blindagem na familia CHECK: cerebro=check com aposta pendente nao pode virar
        # call pago -> ABSTAIN (nao age; a trava 1-tentativa re-dispara no proximo frame limpo).
        stale = {"fold": True, "check": True, "call": 3189,
                 "raise": "range,6000,60000,2X,6000", "all_in": True}
        p = A.plan_action(ADV('check'), _table_with_prompt(stale))
        self.assertNotIn(p['action'], (A.CALL,))      # JAMAIS paga
        self.assertEqual(p['action'], A.ABSTAIN)

    def test_call_usa_valor_do_prompt(self):
        p = A.plan_action(ADV('call'), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.CALL)
        self.assertEqual(p['chips'], 500)

    def test_raise_sem_botao_cai_pra_call(self):
        # prompt sem raise (só fold/call) -> cérebro quer raise -> cai p/ call
        p = A.plan_action(ADV('raise', sizing={'size_bb': 3}),
                          _table_with_prompt({"fold": True, "call": 500, "raise": None,
                                              "check": None, "all_in": None}))
        self.assertEqual(p['action'], A.CALL)
        self.assertIn('CALL', p['reason'])

    def test_check_quando_disponivel(self):
        p = A.plan_action(ADV('check'), _table_with_prompt(OPEN))
        self.assertEqual(p['action'], A.CHECK)

    def test_abstain_sem_advice(self):
        p = A.plan_action(dict(status='ABSTAIN'), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.ABSTAIN)

    def test_raise_sem_size_usa_min(self):
        p = A.plan_action(ADV('raise'), _table_with_prompt(FACING))   # sem sizing
        self.assertEqual(p['action'], A.RAISE)
        self.assertEqual(p['chips'], 1000.0)          # min-raise

    def test_bet_posflop_alimenta_range_e_acoes(self):
        # a chave 'bet' (pos-flop) entra como acao legal E alimenta o raise_range (presets de pote).
        t = _table_with_prompt(POSFLOP_BET, bb_chips=600)
        self.assertIn('bet', t.legal_actions())
        rr = t.prompt.get('raise_range')
        self.assertIsNotNone(rr)
        self.assertIn('2/3 POT', rr.get('presets') or {})

    def test_bet_posflop_vira_raise_executavel(self):
        # BUG pre-fix: cerebro='bet' mas so 'bet' legal (sem 'raise') -> caia p/ CHECK.
        # Agora: vira RAISE (mesmo botao Apostar) com o preset de pote mais proximo.
        t = _table_with_prompt(POSFLOP_BET, bb_chips=600)
        p = A.plan_action(ADV('bet', sizing={'size_bb': 7}), t)   # 7*600=4200 ~ 2/3 POT(4400)
        self.assertEqual(p['action'], A.RAISE)
        self.assertEqual(p['preset'], '2/3 POT')
        self.assertEqual(p['chips'], 4200.0)

    def test_cbet_posflop_sem_size_usa_min(self):
        # 'cbet' (variante de aposta) sem sizing -> RAISE no minimo, nunca check.
        t = _table_with_prompt(POSFLOP_BET, bb_chips=600)
        p = A.plan_action(ADV('cbet'), t)             # 'cbet' -> rede substring -> RAISE
        self.assertEqual(p['action'], A.RAISE)
        self.assertEqual(p['chips'], 600.0)           # min do range do bet

    def test_bet_legal_sem_raise_range_NAO_vira_check(self):
        # BUG 2 (Eduardo 26/11 — act=None/sem_no): 'bet' É legal mas o raise_range NÃO foi parseado
        # (veio booleano, ou string fora do formato 'range,...'). ANTES o cérebro=bet caía em
        # 'RAISE_SEM_BOTAO->CHECK' -> a aposta recomendada SUMIA (vira check, ou nem sai = act=None).
        # Agora EMITE a aposta: com size do cérebro resolve os chips; sem size, emite p/ o painel
        # resolver. JAMAIS rebaixa um bet LEGAL a check.
        GP_BOOL = {"fold": True, "check": True, "call": None, "raise": None,
                   "all_in": True, "bet": True}            # 'bet' booleano -> raise_range None
        t = _table_with_prompt(GP_BOOL, bb_chips=600)
        self.assertIn('bet', t.legal_actions())
        self.assertIsNone(t.prompt.get('raise_range'))
        # com size do cérebro (7bb * 600 = 4200): emite RAISE com os chips (nunca check)
        p = A.plan_action(ADV('bet', sizing={'size_bb': 7}), t)
        self.assertEqual(p['action'], A.RAISE)
        self.assertEqual(p['chips'], 4200.0)
        # sem size: ainda assim EMITE a aposta (chips resolvidos ao vivo), nunca vira check/abstain
        p2 = A.plan_action(ADV('bet'), t)
        self.assertEqual(p2['action'], A.RAISE)
        self.assertNotIn(p2['action'], (A.CHECK, A.ABSTAIN))

    def test_raise_sem_botao_de_aumento_ainda_cai_pra_check(self):
        # RESTRIÇÃO: quando o hero REALMENTE não pode apostar/aumentar (sem 'bet'/'raise' legal),
        # continua caindo no fallback seguro (check de graça) — não inventa um botão que não existe.
        GP = {"fold": True, "check": True, "call": None, "raise": None, "all_in": None}
        p = A.plan_action(ADV('bet', sizing={'size_bb': 7}), _table_with_prompt(GP, bb_chips=600))
        self.assertEqual(p['action'], A.CHECK)


class DecideAndPlanIntegrado(unittest.TestCase):
    """Fim-a-fim offline: SupremaTable vivo -> cérebro -> plano (via assistir_suprema)."""

    def test_aa_btn_prompt_ativo(self):
        import os
        pack = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
        if not os.path.exists(pack):
            self.skipTest('pack ausente')
        import assistir_suprema
        from suprema_state import SupremaTable
        adv = assistir_suprema.load_advisor()
        t = SupremaTable(bb_chips=500)
        t.feed_json({"event": "gameinfo", "data": {"game_info": {
            "dealer_seat": 2, "shared_cards": [], "pot": 750, "state": 3}}})
        t.feed_json({"event": "moveturn", "data": {"game_seat": {
            "1": {"seat": 2, "coins": 10000, "cards": [59, 56], "chips": 0, "sitout": False},
            "2": {"seat": 3, "coins": 9000, "cards": None, "chips": 250, "sitout": False},
            "3": {"seat": 6, "coins": 12000, "cards": [0, 0], "chips": 500, "sitout": False}}}})
        t.feed_json({"event": "prompt", "data": {"gamer_prompt": {
            "fold": True, "check": None, "call": 500,
            "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": True}}})
        state, advice, plan = assistir_suprema.decide_and_plan(t, adv)
        self.assertIsNotNone(state)
        self.assertEqual(advice.get('status'), 'ADVICE')
        self.assertIn(plan['action'], (A.RAISE, A.ALL_IN, A.CALL))   # AA agride, nunca folda

    # §4.4 TOP-UP (Spec 1 v4) — cenário G17 (teste novo G23): integração fim-a-fim.
    def test_G23_spec_G17_arvore_fim_a_fim_decide_and_plan_FOLD(self):
        # §4.4 G17: um conselho de ÁRVORE sintético, fim-a-fim pelo caminho VIVO
        # (assistir_suprema.decide_and_plan -> advise_from_suprema -> plan_action), termina em
        # Plano FOLD. O conselho é injetado no limite advise_from_suprema (sem packs, sem Frida):
        # prova que o gate R1 atua no fluxo INTEGRADO, não só em plan_action isolado.
        import assistir_suprema
        import suprema_state
        from suprema_state import SupremaTable
        t = SupremaTable(bb_chips=500)
        t.feed_json({"event": "gameinfo", "data": {"game_info": {
            "dealer_seat": 2, "shared_cards": [], "pot": 750, "state": 3}}})
        t.feed_json({"event": "moveturn", "data": {"game_seat": {
            "1": {"seat": 2, "coins": 10000, "cards": [59, 56], "chips": 0, "sitout": False},
            "2": {"seat": 3, "coins": 9000, "cards": None, "chips": 250, "sitout": False},
            "3": {"seat": 6, "coins": 12000, "cards": [0, 0], "chips": 500, "sitout": False}}}})
        t.feed_json({"event": "prompt", "data": {"gamer_prompt": {
            "fold": True, "check": None, "call": 500,
            "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": True}}})
        # conselho de árvore NÃO-premium (A3s via hero_cards), recommended agressivo
        tree_adv = dict(status='ADVICE', recommended='all_in',
                        origin='CONTEXTUAL_TREE_REFERENCE', node_id='CO_vs_SB_3bet_50bb',
                        hero_cards=['5h', '5c'], validated=False, execution_allowed=False)
        orig = suprema_state.advise_from_suprema
        suprema_state.advise_from_suprema = lambda *a, **k: tree_adv   # injeta no limite do cérebro
        try:
            state, advice, plan = assistir_suprema.decide_and_plan(t, None)
        finally:
            suprema_state.advise_from_suprema = orig
        self.assertIsNotNone(state)
        self.assertEqual(advice.get('origin'), 'CONTEXTUAL_TREE_REFERENCE')
        self.assertEqual(plan['action'], A.FOLD)
        self.assertEqual(plan['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')


# --- SPEC 1 v4 §4.3: GATE DE AGRESSÃO POR ORIGEM (R1) ---------------------------------
# Só a árvore seta origin='CONTEXTUAL_TREE_REFERENCE'. Um raise/all_in de árvore NÃO-premium
# NUNCA executa pela árvore (qualquer call_amount): cai p/ CHECK de graça, senão FOLD, senão
# ABSTAIN. Premium (TT+/AK/AQ) passa intacto. Sem origin (pack/fallback/first-in/pós-flop/
# squeeze) NÃO é afetado.
TREE = 'CONTEXTUAL_TREE_REFERENCE'
FACING_BOOL = {"fold": True, "check": None, "call": True,
               "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": True}
FACING_NO_ALLIN = {"fold": True, "check": None, "call": 500,
                   "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": None}
NO_OUT = {"fold": None, "check": None, "call": 500,
          "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": True}
NO_BUTTON = {"fold": True, "call": 500, "raise": None, "check": None, "all_in": None}


def TADV(rec, cards=None, **kw):
    """Conselho de ÁRVORE (origin setado), opcionalmente com hero_cards."""
    d = dict(status='ADVICE', recommended=rec, origin=TREE, **kw)
    if cards is not None:
        d['hero_cards'] = list(cards)
    return d


class GateAgressaoPorOrigem(unittest.TestCase):

    # G1-G7: ARVORE NAO-premium -> nunca agride
    def test_G1_tree_allin_facing_call_numerico_FOLD(self):
        p = A.plan_action(TADV('all_in', ['5h', '5c']), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')

    def test_G2_tree_allin_call_booleano_call_amount_None_FOLD(self):
        t = _table_with_prompt(FACING_BOOL)
        self.assertIsNone(t.prompt.get('call_amount'))   # call booleano
        p = A.plan_action(TADV('all_in', ['5h', '5c']), t)
        self.assertEqual(p['action'], A.FOLD)            # call_amount None NAO salva a arvore

    def test_G3_tree_allin_sem_botao_allin_nunca_jamma_FOLD(self):
        p = A.plan_action(TADV('all_in', ['5h', '5c']), _table_with_prompt(FACING_NO_ALLIN))
        self.assertEqual(p['action'], A.FOLD)            # nunca cai no slider/jam

    def test_G4_tree_four_bet_facing_FOLD(self):
        p = A.plan_action(TADV('four_bet', ['7h', '6h'], sizing={'size_bb': 3}),
                          _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)

    def test_G5_tree_five_bet_check_de_graca_CHECK(self):
        p = A.plan_action(TADV('five_bet', ['7h', '6h']), _table_with_prompt(OPEN))
        self.assertEqual(p['action'], A.CHECK)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->CHECK')

    def test_G6_tree_three_bet_sem_fold_sem_check_ABSTAIN(self):
        p = A.plan_action(TADV('three_bet', ['7h', '6h']), _table_with_prompt(NO_OUT))
        self.assertEqual(p['action'], A.ABSTAIN)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE_SEM_SAIDA')

    def test_G7_tree_jam_familia_allin_FOLD(self):
        p = A.plan_action(TADV('jam', ['5h', '5c']), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)

    # G8-G12: PREMIUM (TT+/AK/AQ) vindo de arvore PASSA INTACTO
    def test_G8_premium_AA_allin_facing_ALLIN(self):
        p = A.plan_action(TADV('all_in', ['Ah', 'Ad']), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.ALL_IN)

    def test_G9_premium_KK_four_bet_facing_RAISE(self):
        p = A.plan_action(TADV('four_bet', ['Kh', 'Kd'], sizing={'size_bb': 3}),
                          _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.RAISE)

    def test_G10_premium_QQ_allin_open_nao_rebaixa_ALLIN(self):
        p = A.plan_action(TADV('all_in', ['Qh', 'Qd']), _table_with_prompt(OPEN))
        self.assertEqual(p['action'], A.ALL_IN)          # premium agride, nao vira check

    def test_G11_premium_AK_four_bet_RAISE(self):
        for cards in (['Ah', 'Kh'], ['Ah', 'Kd']):       # AKs e AKo
            p = A.plan_action(TADV('four_bet', cards, sizing={'size_bb': 3}),
                              _table_with_prompt(FACING))
            self.assertEqual(p['action'], A.RAISE, cards)

    def test_G12_premium_TT_fronteira_four_bet_RAISE(self):
        p = A.plan_action(TADV('four_bet', ['Th', 'Tc'], sizing={'size_bb': 3}),
                          _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.RAISE)

    # G13-G16: SEM origin -> gate NAO afeta (pack/fallback/first-in/pos-flop/squeeze)
    def test_G13_sem_origin_raise_validado_RAISE(self):
        p = A.plan_action(ADV('four_bet', sizing={'size_bb': 3}), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.RAISE)

    def test_G14_sem_origin_allin_firstin_ALLIN(self):
        p = A.plan_action(ADV('all_in'), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.ALL_IN)

    def test_G15_sem_origin_bet_posflop_RAISE(self):
        t = _table_with_prompt(POSFLOP_BET, bb_chips=600)
        p = A.plan_action(ADV('bet', sizing={'size_bb': 7}), t)
        self.assertEqual(p['action'], A.RAISE)

    def test_G16_sem_origin_squeeze_multiway_approx_RAISE(self):
        p = A.plan_action(ADV('three_bet', sizing={'size_bb': 3}, multiway_approx=True),
                          _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.RAISE)           # gate chaveia SO por origin

    # G17: o gate de arvore precede o fallback raise->call: arvore sem botao FOLDA (nao paga);
    # sem origin, o comportamento legado (raise sem botao -> CALL) e preservado.
    def test_G17_tree_raise_sem_botao_FOLDA_sem_origin_vira_CALL(self):
        tree = A.plan_action(TADV('raise', ['7h', '6h'], sizing={'size_bb': 3}),
                             _table_with_prompt(NO_BUTTON))
        self.assertEqual(tree['action'], A.FOLD)         # arvore nao paga raise sem autoridade
        legacy = A.plan_action(ADV('raise', sizing={'size_bb': 3}),
                               _table_with_prompt(NO_BUTTON))
        self.assertEqual(legacy['action'], A.CALL)       # sem origin: fallback legado intacto
        self.assertIn('CALL', legacy['reason'])


# --- SPEC 1 v4 §4.4: TOP-UP de testes do Passo 1 (aditivo; NÃO renumera G1–G17) -----------
# IDs novos G18–G30 nos arquivos; cada um AFIRMA um cenário §4.4 (G1–G17). Mapeamento (da ordem
# de execução): G18->G3 · G19->G6 · G20->G9 · G21->G10 · G22->G11 · (G23->G17, em
# DecideAndPlanIntegrado) · G24->G1(2ª estampa) · G25->G7 · G26->G8 · G27->G12 · G28->G13 ·
# G29->G15 · G30->G16. Isolamento §4.4: nas árvores varia-se o CARIMBO (duas estampas) p/ provar
# independência do fix do contrato; nos não-árvore varia-se call_amount (0/None/>0) p/ provar
# independência do sinal de aposta.

# estampas do contrato: tip (antes do fix) x pós-fix — o gate R1 ignora ambas (lê só origin+cartas)
STAMP_TIP = dict(commit_authorized=True, authority='REFERENCE')
STAMP_POSFIX = dict(commit_authorized=False, authority='NONE')
# BB em pote limpado (S1c): call_amount=0 (0 é numérico, não-bool -> 'call' legal, call_amount=0.0)
CALL0 = {"fold": True, "check": None, "call": 0,
         "raise": "range,1000,10000,2X,1000,3X,1500", "all_in": True}
A3s = ['Ah', '3h']   # NÃO-premium (A3 não está em {AK,AQ})


class GateAgressaoPorOrigemTopUp(unittest.TestCase):
    """§4.4 top-up: cenários G1/G3/G6–G13/G15/G16 enumerados como testes DISTINTOS."""

    def test_G18_spec_G3_tree_allin_call_amount_zero_FOLD(self):
        # §4.4 G3: árvore all_in NÃO-premium, call_amount=0 (BB pote limpado). O gate não lê
        # call_amount: 'call' legal torna o check NÃO-grátis -> FOLD (nunca se confunde com 0).
        t = _table_with_prompt(CALL0)
        self.assertEqual(t.prompt.get('call_amount'), 0.0)   # 0 numérico, não None
        p = A.plan_action(TADV('all_in', A3s), t)
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')

    def test_G19_spec_G6_tree_raise_no_teto_FOLD_nunca_allin(self):
        # §4.4 G6: árvore raise com size que BATERIA o teto (sem origin -> RAISE_NO_TETO->ALL_IN,
        # ver test_raise_no_teto_vira_all_in). Com origin de árvore NÃO-premium: o gate PRECEDE a
        # conversão de teto -> FOLD (nunca RAISE_NO_TETO->ALL_IN).
        p = A.plan_action(TADV('raise', A3s, sizing={'size_bb': 30}), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')
        self.assertNotEqual(p['reason'], 'RAISE_NO_TETO->ALL_IN')

    def test_G20_spec_G9_tree_allin_sem_hero_cards_failsafe_FOLD(self):
        # §4.4 G9: árvore NÃO-premium all_in SEM hero_cards (fail-safe). Ausência de informação
        # nunca libera agressão de árvore: _is_premium_cards([]) -> False -> FOLD.
        adv = dict(status='ADVICE', recommended='all_in', origin=TREE)   # sem hero_cards
        p = A.plan_action(adv, _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')

    def test_G21_spec_G10_ponte_widen_defense_vs_sitout_FOLD(self):
        # §4.4 G10 (ponte S17b): um conselho de ÁRVORE fold é promovido por
        # sitout_steal.widen_defense_vs_sitout a 'three_bet' (GTO 3beta misto >=0.10). A promoção
        # usa dict(advice,...) -> PRESERVA origin. plan_action vê a origin do conselho BASE -> FOLD.
        import sitout_steal
        base = dict(status='ADVICE', recommended='fold', origin=TREE, hero_cards=P76s_LOCAL,
                    mix=[dict(action='three_bet', frequency=0.15),
                         dict(action='fold', frequency=0.85)])
        state = dict(board=[], to_call=dict(to_call_bb=3.0), sitout_positions=['BB'])
        promoted = sitout_steal.widen_defense_vs_sitout(base, state)
        self.assertEqual(promoted['recommended'], 'three_bet')     # promoveu fold->3bet
        self.assertEqual(promoted.get('origin'), TREE)             # origem PROPAGADA
        p = A.plan_action(promoted, _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')

    def test_G22_spec_G11_residual_sb_complete_limped_FOLD_DOC(self):
        # §4.4 G11 (DOCUMENTAÇÃO, §3.4.6): conselho de ÁRVORE fold (cenário 'limped',
        # research_only=False sintético) promovido por sb_complete.never_fold_sb_complete a 'raise'
        # (origem propagada). O gate BLOQUEIA -> FOLD. Registra a EXPECTATIVA ATUAL (gate bloqueia) e
        # o conflito futuro com a LEI do SB-complete; a condição de reavaliação (gatilho
        # research_only=False nessas árvores) é do Eduardo. Inalcançável ao vivo hoje.
        import sb_complete
        base = dict(status='ADVICE', recommended='fold', origin=TREE,
                    node_id='two_limps_BTN_50bb', scenario='limped', research_only=False,
                    hero_cards=P76s_LOCAL,
                    mix=[dict(action='raise', frequency=0.20), dict(action='fold', frequency=0.80)])
        state = dict(board=[], positions=dict(hero='SB'), to_call=dict(to_call_bb=0.5))
        promoted = sb_complete.never_fold_sb_complete(base, state)
        self.assertEqual(promoted['recommended'], 'raise')         # promoveu fold->raise
        self.assertEqual(promoted.get('origin'), TREE)             # origem PROPAGADA
        p = A.plan_action(promoted, _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)                      # gate bloqueia a promoção
        self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD')

    def test_G24_spec_G1_tree_allin_A3s_nas_duas_estampas_FOLD(self):
        # §4.4 G1 (2ª estampa): árvore all_in NÃO-premium (A3s), call_amount=500 numérico,
        # all-in legal — nas DUAS estampas. FOLD nas duas (gate não depende do fix do contrato).
        for stamp in (STAMP_TIP, STAMP_POSFIX):
            p = A.plan_action(TADV('all_in', A3s, **stamp), _table_with_prompt(FACING))
            self.assertEqual(p['action'], A.FOLD, stamp)
            self.assertEqual(p['reason'], 'AGRESSAO_ARVORE_SEM_AUTORIDADE->FOLD', stamp)

    def test_G25_spec_G7_premium_AA_call_e_allin_completo(self):
        # §4.4 G7 (completo): árvore PREMIUM (AA) — call e all_in, call_amount=None E >0.
        # CALL / ALL_IN inalterados (carve-out por cartas; o gate lê as CARTAS, não o carimbo).
        AA = ['Ah', 'Ad']
        # all_in: premium passa o gate de agressão independente da estampa e do call_amount
        for stamp in (STAMP_TIP, STAMP_POSFIX):
            for prompt in (FACING, FACING_BOOL):
                p = A.plan_action(TADV('all_in', AA, **stamp), _table_with_prompt(prompt))
                self.assertEqual(p['action'], A.ALL_IN, (stamp, prompt))
        # call: premium paga (carve-out, commit_authorized=True) com call_amount >0 e None
        for prompt in (FACING, FACING_BOOL):
            p = A.plan_action(TADV('call', AA, commit_authorized=True, authority='REFERENCE'),
                              _table_with_prompt(prompt))
            self.assertEqual(p['action'], A.CALL, prompt)

    def test_G26_spec_G8_premium_four_bet_completo(self):
        # §4.4 G8 (completo): árvore PREMIUM four_bet (QQ, AKs, AQ, TT), call_amount=None E >0.
        # RAISE com chips/preset PRESERVADOS (3bb*500=1500 -> '3X'), nas duas estampas.
        for cards in (['Qh', 'Qd'], ['Ah', 'Kh'], ['Ah', 'Qd'], ['Th', 'Tc']):
            for stamp in (STAMP_TIP, STAMP_POSFIX):
                for prompt in (FACING, FACING_BOOL):
                    p = A.plan_action(TADV('four_bet', cards, sizing={'size_bb': 3}, **stamp),
                                      _table_with_prompt(prompt))
                    self.assertEqual(p['action'], A.RAISE, (cards, stamp, prompt))
                    self.assertEqual(p['chips'], 1500.0, (cards, stamp, prompt))
                    self.assertEqual(p['preset'], '3X', (cards, stamp, prompt))

    def test_G27_spec_G12_validado_e_borrow_four_bet_RAISE(self):
        # §4.4 G12: nó VALIDADO (authority='VALIDATED') e pack BORROW (authority='REFERENCE'),
        # ambos commit_authorized=True e SEM origin de árvore — call_amount numérico E None.
        # RAISE preservado: o borrow NÃO é fechado por este gate (o discriminador é a ORIGEM, não
        # a autoridade). Documenta que authority='REFERENCE' sozinho não dispara o R1.
        for stamp in (dict(authority='VALIDATED', commit_authorized=True),
                      dict(authority='REFERENCE', commit_authorized=True)):   # borrow
            for prompt in (FACING, FACING_BOOL):
                p = A.plan_action(ADV('four_bet', sizing={'size_bb': 3}, **stamp),
                                  _table_with_prompt(prompt))
                self.assertEqual(p['action'], A.RAISE, (stamp, prompt))
                self.assertEqual(p['chips'], 1500.0, (stamp, prompt))
                self.assertEqual(p['preset'], '3X', (stamp, prompt))

    def test_G28_spec_G13_firstin_raise_todos_call_amount_RAISE(self):
        # §4.4 G13: fallback first-in raise (commit_authorized=True, authority='NONE', origin
        # AUSENTE) — call_amount=0, None (com e sem CALL legal) e >0. RAISE inalterado em TODOS:
        # a proteção do first-in é a AUSÊNCIA de origin, não o sinal de aposta.
        for prompt in (FACING,       # call_amount >0
                       FACING_BOOL,  # call_amount None, CALL legal (booleano)
                       OPEN,         # call_amount None, SEM CALL legal
                       CALL0):       # call_amount 0
            p = A.plan_action(ADV('raise', sizing={'size_bb': 3}, commit_authorized=True,
                                  authority='NONE'), _table_with_prompt(prompt))
            self.assertEqual(p['action'], A.RAISE, prompt)
            self.assertEqual(p['chips'], 1500.0, prompt)

    def test_G29_spec_G15_squeeze_multiway_INALTERADO(self):
        # §4.4 G15: squeeze multiway misto (origin AUSENTE, authority='NONE',
        # commit_authorized=False, validated=False + multiway_approx=True) -> three_bet E all_in;
        # squeeze de VALOR puro (validado) -> RAISE. INALTERADO: executa como hoje (o S20 NÃO é
        # fechado por esta spec). Varia call_amount (FACING >0 / FACING_BOOL None).
        for prompt in (FACING, FACING_BOOL):
            p3 = A.plan_action(ADV('three_bet', sizing={'size_bb': 3}, multiway_approx=True,
                                   authority='NONE', commit_authorized=False, validated=False),
                               _table_with_prompt(prompt))
            self.assertEqual(p3['action'], A.RAISE, prompt)
            pa = A.plan_action(ADV('all_in', multiway_approx=True, authority='NONE',
                                   commit_authorized=False, validated=False),
                               _table_with_prompt(prompt))
            self.assertEqual(pa['action'], A.ALL_IN, prompt)
        pv = A.plan_action(ADV('three_bet', sizing={'size_bb': 3}, validated=True,
                               commit_authorized=True, authority='VALIDATED'),
                           _table_with_prompt(FACING))
        self.assertEqual(pv['action'], A.RAISE)               # squeeze de valor puro

    def test_G30_spec_G16_sem_regressao_call_e_sem_botao(self):
        # §4.4 G16: o gate R1 (agressão por ORIGEM) NÃO regride os caminhos existentes.
        # (a) 'call' sem autoridade (sem origin) segue pelo GATE DE CALL existente: commit_authorized
        #     False + call_amount>0 rebaixa pro piso seguro (FOLD aqui) — inalterado pelo R1.
        p = A.plan_action(ADV('call', commit_authorized=False), _table_with_prompt(FACING))
        self.assertEqual(p['action'], A.FOLD)
        self.assertEqual(p['reason'], 'CALL_SEM_AUTORIDADE->FOLD')
        # (b) ramo SEM BOTÃO de aumento, SEM origin e SEM carimbo: cai p/ CALL (legado preservado,
        #     == test_raise_sem_botao_cai_pra_call; gate :208).
        legacy = A.plan_action(ADV('raise', sizing={'size_bb': 3}), _table_with_prompt(NO_BUTTON))
        self.assertEqual(legacy['action'], A.CALL)
        self.assertIn('CALL', legacy['reason'])


# conector suited NÃO-premium reutilizado nas pontes G21/G22
P76s_LOCAL = ['7h', '6h']


if __name__ == '__main__':
    unittest.main()
