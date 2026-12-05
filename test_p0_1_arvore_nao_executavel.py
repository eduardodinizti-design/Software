"""P0-1 (E-P0-1 + R-P0-2) + R1(a): a ÁRVORE DE REFERÊNCIA é CONSULTIVA, nunca executável.

Cobre a SPEC 1 (§3.2 / §5):
  • As 5 árvores executáveis (CO_vs_SB_3bet_50/80, SB_vs_CO_4bet_50/80/200) e vs_4bet_or_more:
    o conselho de árvore (origin=CONTEXTUAL_TREE_REFERENCE) NUNCA recebe autoridade executável
    no decision_contract (nem CALL, nem RAISE, nem ALL_IN) — blocker explícito.
  • Carve-out premium (P4) intacto: SAFETY_PREMIUM (flag+cartas) comita CALL independentemente da
    árvore; e um nó NÃO-árvore continua REFERENCE (mudança restrita à origem de árvore).
  • Teto de distância em TreeBook.lookup (ln3): dentro -> casa; fora -> None (fluxo normal).
  • R1(a) (defesa em profundidade no executor suprema_act.plan_action): agressão (raise/all-in) de
    origem de árvore é recusada, EXCETO o carve-out premium TT+/AK/AQ (cards).

Pack-free onde possível (contrato e teto com dicts/records sintéticos). Determinístico.
"""
import math
import unittest

import app_paths  # noqa: F401  (configura caminhos, como nas demais suítes da Suprema)
import decision_contract as DC
import suprema_act as A
from preflop_tree_book import TreeBook, MAX_CONTEXT_DISTANCE, hand_key
from suprema_state import SupremaTable

# as 5 árvores EXECUTÁVEIS (research_only=False) + o spot vs_4bet_or_more (JJ/TT flatados)
_EXEC_TREES = [
    ("CO_vs_SB_3bet_50", "vs_3bet"),
    ("CO_vs_SB_3bet_80", "vs_3bet"),
    ("SB_vs_CO_4bet_50", "vs_4bet_or_more"),
    ("SB_vs_CO_4bet_80", "vs_4bet_or_more"),
    ("SB_vs_CO_4bet_200", "vs_4bet_or_more"),
]


def _tree_advice(node_id, spot, cards, rec="call"):
    """Resposta de ÁRVORE como o advisor a emite (origin=CONTEXTUAL_TREE_REFERENCE,
    validated/execution_allowed=False, COM node_id)."""
    return dict(status="ADVICE", phase="preflop", origin="CONTEXTUAL_TREE_REFERENCE",
                node_id=node_id, spot=spot, recommended=rec, hero_cards=list(cards),
                validated=False, execution_allowed=False, exploratory=True)


class ContratoArvoreNaoExecutavel(unittest.TestCase):
    def test_5_arvores_e_vs4bet_nunca_recebem_autoridade(self):
        for node_id, spot in _EXEC_TREES:
            adv = _tree_advice(node_id, spot, ["7h", "2d"])   # mão claramente NÃO-premium
            for action in ("CALL", "RAISE", "ALL_IN"):
                res = DC.evaluate(adv, action=action, hero_cards=["7h", "2d"], action_available=True)
                self.assertNotEqual(res["authority"], "REFERENCE", "%s/%s" % (node_id, action))
                self.assertEqual(res["authority"], "NONE", "%s/%s" % (node_id, action))
                self.assertFalse(res["execution_allowed"], "%s/%s" % (node_id, action))
                self.assertIn("REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL", res["blockers"],
                              "%s/%s" % (node_id, action))

    def test_vs4bet_JJ_TT_tambem_bloqueadas(self):
        # JJ/TT são exatamente as mãos que as SB_vs_CO_4bet flatam; via árvore seguem não-executáveis
        for cards in (["Jh", "Js"], ["Th", "Ts"]):
            adv = _tree_advice("SB_vs_CO_4bet_50", "vs_4bet_or_more", cards)
            res = DC.evaluate(adv, action="CALL", hero_cards=cards, action_available=True)
            self.assertEqual(res["authority"], "NONE")
            self.assertIn("REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL", res["blockers"])


class CarveOutPremiumIntacto(unittest.TestCase):
    def test_premium_flag_comita_call_independe_da_arvore(self):
        # P4: SAFETY_PREMIUM (flag + cartas premium) comita CALL mesmo que a origem fosse árvore.
        adv = dict(status="ADVICE", phase="preflop", safety_premium=True, recommended="call",
                   hero_cards=["Ah", "Ad"], origin="CONTEXTUAL_TREE_REFERENCE")
        res = DC.evaluate(adv, action="CALL", hero_cards=["Ah", "Ad"], action_available=True)
        self.assertEqual(res["authority"], "SAFETY_PREMIUM")

    def test_no_nao_arvore_continua_REFERENCE(self):
        # mudança restrita à origem de árvore: um nó normal (sem origin) segue REFERENCE
        adv = dict(status="ADVICE", phase="preflop", node_id="X", recommended="call",
                   hero_cards=["Qh", "Qs"])
        res = DC.evaluate(adv, action="CALL", hero_cards=["Qh", "Qs"], action_available=True)
        self.assertEqual(res["authority"], "REFERENCE")


class TetoDeDistancia(unittest.TestCase):
    def _record(self, node_id="CO_vs_SB_3bet_500", eff=500.0, to_beat=7.5):
        key = hand_key(["As", "Ks"])
        return {"id": node_id, "sha256": "x", "source": {"model": "test"},
                "context": {"scenario": "vs_3bet", "hero_position": "CO", "aggressor": "SB",
                            "limpers": [], "callers": [], "effective_stack_bb": eff, "to_beat": to_beat},
                "hands": {key: {"call": 1.0}}}

    def _ctx(self, eff, to_beat=7.5):
        return {"scenario": "vs_3bet", "hero_position": "CO", "aggressor": "SB",
                "limpers": [], "callers": [], "effective_stack_bb": eff, "to_beat": to_beat,
                "mode": "chip_ev", "stage": "mid"}

    def test_constante_e_ln3(self):
        self.assertAlmostEqual(MAX_CONTEXT_DISTANCE, math.log(3.0))

    def test_dentro_do_teto_casa(self):
        book = TreeBook([self._record(eff=500.0)])
        # 500 -> 200 = ln(2.5) ≈ 0.92 < ln3 -> casa
        self.assertIsNotNone(book.lookup(["As", "Ks"], self._ctx(200.0)))

    def test_fora_do_teto_devolve_none(self):
        book = TreeBook([self._record(eff=500.0)])
        # 500 -> 50 = ln(10) ≈ 2.30 > ln3 -> None (fluxo normal, sem inventar referência)
        self.assertIsNone(book.lookup(["As", "Ks"], self._ctx(50.0)))


# ---- R1(a): executor recusa agressão de origem de árvore (exceto premium TT+/AK/AQ) ----
_FACING = {"fold": True, "check": None, "call": 500,
           "raise": "range,1000,10000,2X,1000,3X,1500,4X,2000", "all_in": True}


def _tbl():
    t = SupremaTable(bb_chips=500)
    t.feed_json({"event": "prompt", "data": {"gamer_prompt": _FACING}})
    return t


class R1aExecutorGate(unittest.TestCase):
    def test_raise_de_arvore_nao_premium_abstem(self):
        adv = _tree_advice("CO_vs_SB_3bet_50", "vs_3bet", ["7h", "2d"], rec="raise")
        adv["sizing"] = {"size_bb": 3}
        p = A.plan_action(adv, _tbl())
        self.assertEqual(p["action"], A.ABSTAIN)
        self.assertEqual(p["reason"], "ARVORE_REFERENCIA_NAO_EXECUTAVEL")

    def test_allin_de_arvore_nao_premium_abstem(self):
        adv = _tree_advice("SB_vs_CO_4bet_200", "vs_4bet_or_more", ["Jh", "Ts"], rec="all_in")
        p = A.plan_action(adv, _tbl())
        self.assertEqual(p["action"], A.ABSTAIN)
        self.assertEqual(p["reason"], "ARVORE_REFERENCIA_NAO_EXECUTAVEL")

    def test_premium_TTmais_AK_AQ_de_arvore_NAO_bloqueado(self):
        for cards in (["Ah", "Ad"], ["Th", "Ts"], ["Ah", "Kd"], ["Ah", "Qd"]):
            adv = _tree_advice("CO_vs_SB_3bet_80", "vs_3bet", cards, rec="raise")
            adv["sizing"] = {"size_bb": 3}
            p = A.plan_action(adv, _tbl())
            self.assertNotEqual(p.get("reason"), "ARVORE_REFERENCIA_NAO_EXECUTAVEL", str(cards))
            self.assertIn(p["action"], (A.RAISE, A.ALL_IN), str(cards))

    def test_fold_check_call_de_arvore_nao_sao_tocados_por_R1a(self):
        adv = _tree_advice("CO_vs_SB_3bet_50", "vs_3bet", ["7h", "2d"], rec="call")
        p = A.plan_action(adv, _tbl())
        self.assertNotEqual(p.get("reason"), "ARVORE_REFERENCIA_NAO_EXECUTAVEL")

    def test_agressao_sem_origem_de_arvore_inalterada(self):
        adv = dict(status="ADVICE", recommended="raise", sizing={"size_bb": 3},
                   hero_cards=["7h", "2d"])                 # sem origin de árvore
        p = A.plan_action(adv, _tbl())
        self.assertEqual(p["action"], A.RAISE)             # regressão: fluxo normal intacto


if __name__ == "__main__":
    unittest.main()
