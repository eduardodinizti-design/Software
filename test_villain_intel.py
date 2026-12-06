"""Testes da camada de interpretação/classificação (2.4): ordenação por confiança,
conflitos entre fontes, amostras pequenas, tags multidimensionais, segmentação
contextual, recência/validade, evidência x hipótese e não-geração de recomendação
sem sustentação estatística. SOMBRA."""
import sys
import types
import unittest
from datetime import datetime, timezone

import villain_intel as INT
import villain_stats_engine as ENG

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
FRESH = "2026-12-02T10:00:00+00:00"
STALE = "2026-06-01T10:00:00+00:00"

_SLOTS = ("hands", "vpip", "pfr", "faced_raise", "threebet", "post_aggr", "post_call",
          "post_check", "steal_opp", "steal_att", "fold3bet_opp", "fold3bet_made",
          "cbet_opp", "cbet_made", "foldcbet_opp", "foldcbet_made",
          "limp_made", "limp_reraise_opp", "limp_reraise_made")


def mk_p(**kw):
    b = {s: 0 for s in _SLOTS}
    b.update(kw)
    return types.SimpleNamespace(**b)


def _strong():
    # amostra robusta: cbet alto, overfold vs cbet e vs 3bet, steal alto, AF agressivo
    return dict(hands=400, vpip=140, pfr=110, faced_raise=150, threebet=18,
                fold3bet_opp=80, fold3bet_made=60, cbet_opp=180, cbet_made=140,
                foldcbet_opp=120, foldcbet_made=72, steal_opp=100, steal_att=55,
                post_aggr=200, post_call=50, limp_made=6, limp_reraise_opp=3, limp_reraise_made=1)


def _field():
    return types.SimpleNamespace(players={
        "AGGRO": mk_p(**_strong()),
        "OLD": mk_p(**_strong()),
        "NORM": mk_p(hands=300, vpip=60, pfr=40, faced_raise=120, threebet=8,
                     fold3bet_opp=80, fold3bet_made=40, cbet_opp=120, cbet_made=60,
                     foldcbet_opp=120, foldcbet_made=45, steal_opp=100, steal_att=20,
                     post_aggr=60, post_call=60),
        "SMALL": mk_p(hands=10, vpip=4, pfr=3, faced_raise=4, threebet=1, cbet_opp=5, cbet_made=4),
    })


def _sd(hid, cards, ts=FRESH, pos="CO"):
    return {"hand_id": hid, "cards": cards, "line": "PFR_3BET", "board": [], "room": "PPPoker",
            "position": pos, "ts": ts, "bb": 20,
            "actions": [{"street": "preflop", "action": "raises", "amount": 240}]}


def _store():
    return {"players": {
        "AGGRO": {"samples": [_sd(f"a{i}", ["As", "Ah"]) for i in range(8)]},
        "OLD": {"samples": [_sd(f"o{i}", ["As", "Ah"], ts=STALE) for i in range(8)]},
        "SMALL": {"samples": [_sd(f"s{i}", ["Jh", "Td"]) for i in range(2)]},
    }}


def _intel():
    e = ENG.VillainStatsEngine(field=_field(), showdown_store=_store(),
                               exploit_db={"AGGRO": {"category": "nit", "tags": ["station"]}}, now=NOW)
    return INT.VillainIntel(e)


class TestIntel(unittest.TestCase):
    def setUp(self):
        self.i = _intel()
        self.ag = self.i.interpret("AGGRO", "PPPoker")

    def test_ordenacao_por_confianca(self):
        scores = [s["reliability"]["score"] for s in self.ag["top_signals"]]
        self.assertEqual(scores, sorted(scores, reverse=True))   # não-crescente
        self.assertTrue(self.ag["all_signals"])

    def test_sem_score_global(self):
        # não existe um único número de "força do jogador"; confiança é por sinal
        self.assertNotIn("global_score", self.ag)
        self.assertTrue(all("reliability" in s for s in self.ag["all_signals"]))

    def test_conflito_entre_fontes(self):
        issues = " ".join(c["issue"] for c in self.ag["contradictions"])
        self.assertIn("station", issues)            # exploit_db 'station' vs fold-to-cbet alto
        self.assertIn("nit", issues)                # categoria 'nit' vs VPIP alto

    def test_tags_multidimensionais_com_justificativa(self):
        dims = {t["dimension"] for t in self.ag["classification"]}
        self.assertTrue({"range_width", "aggression", "player_type", "exploit"}.issubset(dims))
        for t in self.ag["classification"]:
            for k in ("evidence", "stats_used", "opportunities", "confidence",
                      "context", "last_observation", "validity"):
                self.assertIn(k, t)

    def test_segmentacao_contextual(self):
        self.assertTrue(self.ag["situational_tendencies"])
        self.assertTrue(all("context" in s for s in self.ag["situational_tendencies"]))

    def test_vulnerabilidades_com_evidencia(self):
        ids = {v["id"] for v in self.ag["candidate_vulnerabilities"]}
        self.assertIn("EXCESSIVE_CBET", ids)
        self.assertIn("OVERFOLD_VS_3BET", ids)
        self.assertIn("WIDE_STEAL", ids)
        for v in self.ag["candidate_vulnerabilities"]:
            self.assertTrue(v.get("evidence"))

    def test_contraestrategia_sempre_gated(self):
        for c in self.ag["candidate_counter_strategies"]:
            self.assertTrue(c["requires_statistical_gate"])
            self.assertFalse(c["authorized_by_tags_alone"])
        self.assertIn("portas estatisticas", self.ag["governance"].lower())

    def test_recencia_validade(self):
        old = self.i.interpret("OLD", "PPPoker")
        self.assertEqual(old["consolidated_profile"]["validity"], "STALE")
        # sinais do STALE têm fator de recência menor que os do FRESH
        rec_old = old["all_signals"][0]["reliability"]["recency_factor"]
        rec_fresh = self.ag["all_signals"][0]["reliability"]["recency_factor"]
        self.assertLess(rec_old, rec_fresh)

    def test_amostra_pequena_sem_classificacao_nem_recomendacao(self):
        sm = self.i.interpret("SMALL", "PPPoker")
        self.assertEqual(sm["classification"], [])               # nenhuma tag sem evidência
        self.assertEqual(sm["candidate_vulnerabilities"], [])
        self.assertEqual(sm["candidate_counter_strategies"], [])  # sem sustentação -> nada
        self.assertTrue(sm["classification_hypotheses"])         # vira hipótese

    def test_evidencia_vs_hipotese(self):
        self.assertTrue(self.ag["candidate_vulnerabilities"])    # com evidência
        self.assertTrue(self.ag["unconfirmed_hypotheses"])       # separado
        self.assertIn("showdown != range completo", self.ag["notes"])


class TestPureza(unittest.TestCase):
    def test_sem_advisor_commit(self):
        for m in ("preflop_advisor", "postflop_advisor", "commit_authority", "decision_contract"):
            self.assertNotIn(m, sys.modules, f"villain_intel puxou {m} (viola a sombra)")


# --------- modelos sintéticos p/ F-6 (gate player_type) e F-5 (limiar c-bet) ---------
def _st_ev(shrunk, den=120, conf=0.8):
    """Estatística ENCOLHIDA com nível EVIDENCIA (classify só ASSIGNED com EVIDENCIA)."""
    return {"evidence": "EVIDENCIA", "shrunk": shrunk, "freq": shrunk, "den": den,
            "confidence": conf, "ci95": [max(0.0, shrunk - 0.05), min(1.0, shrunk + 0.05)]}


def _af(value, post_actions):
    # o gate incide sobre a SOMA post_call + post_aggr
    return {"value": value, "post_call": 0, "post_aggr": post_actions}


def _model(vpip_shrunk, afv, post_actions, extra=None):
    obs = {"vpip": _st_ev(vpip_shrunk), "af": _af(afv, post_actions)}
    if extra:
        obs.update(extra)
    return {"identity": {"player": "T", "platform": "PPPoker"}, "observed_stats": obs,
            "tags": [], "last_update": FRESH, "validity": "FRESH", "sample_size": {}}


class TestF6PlayerTypeGate(unittest.TestCase):
    """F-6: player_type reusa o piso _MIN_POSTFLOP_ACTIONS da dimensão aggression.
    Abaixo do piso o AF não é evidência -> player_type vira HIPOTESE (sem EVIDENCIA);
    acima do piso, comportamento idêntico ao atual. SOMBRA."""
    GATE = INT._MIN_POSTFLOP_ACTIONS

    @staticmethod
    def _cls(afv, post, vpip_shrunk=0.35):
        return INT.VillainIntel(None).classify(_model(vpip_shrunk, afv, post))

    @staticmethod
    def _pt(cls, bucket):
        return [t for t in cls[bucket] if t.get("dimension") == "player_type"]

    def test_piso_e_20_numero_existente(self):
        # número EXISTENTE (dá nome ao 20 já usado por aggression); não é limiar novo
        self.assertEqual(INT._MIN_POSTFLOP_ACTIONS, 20)

    def test_abaixo_do_gate_vira_hipotese_sem_evidencia(self):
        cls = self._cls(afv=0.8, post=self.GATE - 1)      # loose+passivo, mas poucas ações
        self.assertEqual(self._pt(cls, "assigned"), [])    # nenhuma tag player_type ASSIGNED
        hyp = self._pt(cls, "hypotheses")
        self.assertEqual(len(hyp), 1)
        self.assertEqual(hyp[0]["status"], "HIPOTESE")
        self.assertEqual(hyp[0]["reason"], "poucas acoes pos-flop p/ AF")
        # garantia dura: _mk_tag NÃO carimbou EVIDENCIA em player_type abaixo do piso
        self.assertFalse(any(t.get("evidence") == "EVIDENCIA"
                             for t in cls["assigned"] if t.get("dimension") == "player_type"))

    def test_acima_do_gate_recreational_identico(self):
        cls = self._cls(afv=0.8, post=self.GATE, vpip_shrunk=0.35)  # loose (>=0.30) + passivo (<1.0)
        pt = self._pt(cls, "assigned")
        self.assertEqual(len(pt), 1)
        t = pt[0]
        self.assertEqual(t["tag"], "RECREATIONAL")
        self.assertEqual(t["status"], "ASSIGNED")
        self.assertEqual(t["evidence"], "EVIDENCIA")
        self.assertEqual(t["stats_used"], ["vpip", "af"])
        self.assertEqual(self._pt(cls, "hypotheses"), [])

    def test_acima_do_gate_regular(self):
        cls = self._cls(afv=3.0, post=self.GATE, vpip_shrunk=0.20)  # não loose_passive -> REGULAR
        pt = self._pt(cls, "assigned")
        self.assertEqual(len(pt), 1)
        self.assertEqual(pt[0]["tag"], "REGULAR")
        self.assertEqual(pt[0]["evidence"], "EVIDENCIA")

    def test_fronteira_do_piso(self):
        below = self._cls(afv=0.8, post=self.GATE - 1)
        exact = self._cls(afv=0.8, post=self.GATE)
        self.assertEqual(self._pt(below, "assigned"), [])           # 19 -> HIPOTESE
        self.assertTrue(self._pt(below, "hypotheses"))
        self.assertTrue(self._pt(exact, "assigned"))                # 20 -> EVIDENCIA (piso é >=)
        self.assertEqual(self._pt(exact, "hypotheses"), [])

    def test_paridade_com_aggression(self):
        # o MESMO _post_actions governa aggression e player_type
        for post, assigned_expected in ((self.GATE - 1, False), (self.GATE, True)):
            cls = self._cls(afv=0.8, post=post)
            dims_assigned = {t["dimension"] for t in cls["assigned"]}
            dims_hyp = {t["dimension"] for t in cls["hypotheses"]}
            for dim in ("aggression", "player_type"):
                if assigned_expected:
                    self.assertIn(dim, dims_assigned)
                    self.assertNotIn(dim, dims_hyp)
                else:
                    self.assertIn(dim, dims_hyp)
                    self.assertNotIn(dim, dims_assigned)


class TestF5CbetThreshold(unittest.TestCase):
    """F-5 (lado 2.4): _CBET_EXCESSIVE=0.70 é o limiar de DETECÇÃO (ponto). O comentário
    é doc; nenhum número muda. Distinto do alvo de robustez 0.65 da 2.5. SOMBRA."""

    def test_cbet_excessive_inalterado(self):
        self.assertEqual(INT._CBET_EXCESSIVE, 0.70)

    @staticmethod
    def _vuln_ids(cbet_shrunk):
        model = {"identity": {"player": "T", "platform": "PPPoker"},
                 "observed_stats": {"cbet": _st_ev(cbet_shrunk)}, "tags": [],
                 "last_update": FRESH, "validity": "FRESH", "sample_size": {}}
        opp = INT.VillainIntel(None).opportunities(model)
        return {v["id"] for v in opp["candidate_vulnerabilities"]}

    def test_deteccao_dispara_no_ponto(self):
        self.assertIn("EXCESSIVE_CBET", self._vuln_ids(0.70))       # >= 0.70 LEVANTA a vuln
        self.assertNotIn("EXCESSIVE_CBET", self._vuln_ids(0.69))    # abaixo, não


if __name__ == "__main__":
    unittest.main()
