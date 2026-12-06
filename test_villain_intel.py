"""Testes da camada de interpretação/classificação (2.4): ordenação por confiança,
conflitos entre fontes, amostras pequenas, tags multidimensionais, segmentação
contextual, recência/validade, evidência x hipótese e não-geração de recomendação
sem sustentação estatística. SOMBRA."""
import sys
import types
import unittest
from datetime import datetime, timezone

import _fase2_isolation as ISO          # F-3 (ticket único de isolamento): aferição robusta à ordem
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


class TestF6PlayerTypeGate(unittest.TestCase):
    """F-6: player_type (RECREATIONAL/REGULAR) depende do AF e deve exigir o MESMO piso de ações
    pós-flop (_MIN_POSTFLOP_ACTIONS) que a dimensão aggression. Sem o piso, o AF não é evidência:
    player_type vira HIPOTESE em vez de ser ASSIGNED com EVIDENCIA (que _mk_tag carimba sempre)."""

    def _intel_for(self, post_aggr, post_call):
        f = types.SimpleNamespace(players={"P": mk_p(
            hands=400, vpip=200, pfr=40, faced_raise=120, cbet_opp=120, cbet_made=70,
            foldcbet_opp=120, foldcbet_made=55, post_aggr=post_aggr, post_call=post_call)})
        e = ENG.VillainStatsEngine(field=f, showdown_store={"players": {}}, exploit_db={}, now=NOW)
        return INT.VillainIntel(e)

    def test_poucas_acoes_posflop_vira_hipotese(self):
        out = self._intel_for(post_aggr=5, post_call=5).interpret("P", "PPPoker")   # 10 < 20
        assigned_dims = {t["dimension"] for t in out["classification"]}
        self.assertNotIn("player_type", assigned_dims)   # F-6: não carimba EVIDENCIA sem o piso
        self.assertNotIn("aggression", assigned_dims)    # mesmo piso
        hyp_dims = {h["dimension"] for h in out["classification_hypotheses"]}
        self.assertIn("player_type", hyp_dims)
        self.assertIn("aggression", hyp_dims)

    def test_acoes_posflop_suficientes_fica_assigned(self):
        out = self._intel_for(post_aggr=15, post_call=15).interpret("P", "PPPoker")  # 30 >= 20
        assigned_dims = {t["dimension"] for t in out["classification"]}
        self.assertIn("player_type", assigned_dims)      # com o piso -> ASSIGNED
        self.assertIn("aggression", assigned_dims)


class TestPureza(unittest.TestCase):
    def test_sem_advisor_commit(self):
        # F-3: robusto à ordem (ver _fase2_isolation) — re-importa 2.4 do zero e assevera que o
        # grafo de import dele não traz o caminho de decisão, independente de testes-irmãos.
        ISO.assert_shadow_isolated(self, "villain_intel")


if __name__ == "__main__":
    unittest.main()
