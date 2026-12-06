"""Testes de 2.5 — hipóteses e teste de contra-estratégias (SOMBRA). Cobre: dados
insuficientes, IC amplo + recência baixa, oportunidades x mãos, contextos incompatíveis,
evidências conflitantes, hipótese sem critério verificável, comparação linha-base x candidata,
rejeição + preservação histórica, expiração e isolamento (sem advisor/commit no caminho)."""
import sys
import types
import unittest
from datetime import datetime, timezone

import _fase2_isolation as ISO          # F-3 (ticket único de isolamento): aferição robusta à ordem
import counter_hypotheses as CH
import villain_intel as INT
import villain_stats_engine as ENG

NOW = datetime(2026, 12, 5, tzinfo=timezone.utc)
FRESH = "2026-12-02T10:00:00+00:00"
OLD = "2026-06-01T10:00:00+00:00"


def intel_out(vulns, validity="FRESH", last=FRESH, contradictions=None):
    return {"identity": {"player": "V1", "platform": "PPPoker"},
            "consolidated_profile": {"validity": validity, "last_update": last},
            "candidate_vulnerabilities": vulns, "contradictions": contradictions or []}


def vuln(vid, stat, shrunk, n, ci):
    return {"id": vid, "evidence": [{"stat": stat, "shrunk": shrunk, "n": n, "ci95": ci}]}


class TestFormulateGate(unittest.TestCase):
    def setUp(self):
        self.eng = CH.CounterHypotheses(now=NOW)

    def test_dados_insuficientes(self):
        # oportunidades 20 < mínimo 50 -> INSUFFICIENT_DATA
        h = self.eng.formulate(intel_out([vuln("EXCESSIVE_CBET", "cbet", 0.78, 20, [0.6, 0.95])]))[0]
        self.assertEqual(h["status"], "INSUFFICIENT_DATA")
        self.assertIn("oportunidades", " ".join(h["status_reasons"]).lower())

    def test_oportunidades_nao_maos(self):
        # o gate usa o denominador do stat (oportunidades), não o nº de mãos observadas
        h = self.eng.formulate(intel_out([vuln("OVERFOLD_VS_3BET", "fold3bet", 0.75, 40, [0.70, 0.82])]))[0]
        self.assertEqual(h["opportunities"], 40)                 # = n do stat
        self.assertNotIn("hands", h)                              # mãos não entram como oportunidade
        self.assertEqual(h["status"], "READY_FOR_SHADOW_TEST")    # 40 >= mínimo(40) p/ fold3bet

    def test_ic_amplo_e_recencia_baixa(self):
        h = self.eng.formulate(intel_out(
            [vuln("EXCESSIVE_CBET", "cbet", 0.70, 60, [0.50, 0.86])], last=OLD))[0]
        self.assertEqual(h["status"], "CANDIDATE")
        joined = " ".join(h["status_reasons"]).lower()
        self.assertIn("ic amplo", joined)
        self.assertIn("recência", joined)

    def test_robustez_ic_pessimista(self):
        # ponto 0.66>0.65 mas IC inferior 0.58<0.65 -> não libera (edge não robusto)
        h = self.eng.formulate(intel_out([vuln("EXCESSIVE_CBET", "cbet", 0.66, 80, [0.58, 0.74])]))[0]
        self.assertEqual(h["status"], "CANDIDATE")
        self.assertIn("robustez", " ".join(h["status_reasons"]).lower())
        # IC inferior 0.72>=0.65 -> libera
        h2 = self.eng.formulate(intel_out([vuln("EXCESSIVE_CBET", "cbet", 0.80, 180, [0.73, 0.86])]))[0]
        self.assertEqual(h2["status"], "READY_FOR_SHADOW_TEST")

    def test_hipotese_sem_criterio_verificavel_e_ignorada(self):
        # vuln sem spec (sem critério objetivo) não vira hipótese; as que viram têm critério
        hs = self.eng.formulate(intel_out([
            vuln("BOT_SUSPECT", "limp_reraise", 0.2, 60, [0.1, 0.3]),
            vuln("WIDE_STEAL", "steal", 0.55, 90, [0.46, 0.63])]))
        ids = {h["vulnerability"] for h in hs}
        self.assertNotIn("BOT_SUSPECT", ids)
        self.assertIn("WIDE_STEAL", ids)
        for h in hs:
            self.assertTrue(h["verification_criterion"])
            self.assertIn("CONFIRMA", h["verification_criterion"])

    def test_evidencias_conflitantes(self):
        contr = [{"source": "exploit_db<>stats", "issue": "exploit_db diz 'station' mas foldcbet alto"}]
        h = self.eng.formulate(intel_out(
            [vuln("OVERFOLD_VS_CBET", "foldcbet", 0.60, 90, [0.55, 0.66])], contradictions=contr))[0]
        self.assertTrue(h["contrary_evidence"])


class TestShadowAndLifecycle(unittest.TestCase):
    def setUp(self):
        self.eng = CH.CounterHypotheses(now=NOW)
        self.ready = self.eng.formulate(intel_out(
            [vuln("EXCESSIVE_CBET", "cbet", 0.80, 180, [0.73, 0.86])]))[0]

    def test_baseline_vs_candidata(self):
        sc = [{"id": "s1", "context": "flop_vs_cbet"}, {"id": "s2", "context": "flop_vs_cbet"}]
        cmp = self.eng.shadow_compare(self.ready, sc)
        self.assertEqual(cmp["applicable"], 2)
        self.assertTrue(cmp["differ"] >= 1)
        row = cmp["scenarios"][0]
        self.assertNotEqual(row["baseline_would"], row["candidate_would"])
        self.assertEqual(cmp["separation"]["estimate"], "ausente (sem modelo de EV)")

    def test_contextos_incompativeis_nao_misturam(self):
        sc = [{"id": "x", "context": "turn_vs_cbet"}, {"id": "y", "context": "blind_war"}]
        cmp = self.eng.shadow_compare(self.ready, sc)
        self.assertEqual(cmp["applicable"], 0)
        self.assertTrue(all(not r["applicable"] for r in cmp["scenarios"]))
        self.eng.measure(self.ready, cmp)
        self.assertEqual(self.ready["status"], "REJECTED")
        self.assertIn("compatível", " ".join(self.ready["status_reasons"]))

    def test_confirma_quando_robusto_e_aplicavel(self):
        cmp = self.eng.shadow_compare(self.ready, [{"id": "s1", "context": "flop_vs_cbet"}])
        self.eng.measure(self.ready, cmp)
        self.assertEqual(self.ready["status"], "CONFIRMED")
        self.assertIn("sem afirmação de EV", " ".join(self.ready["notes"]))

    def test_rejeicao_preserva_historico(self):
        cand = self.eng.formulate(intel_out(
            [vuln("EXCESSIVE_CBET", "cbet", 0.70, 60, [0.50, 0.86])], last=OLD))[0]
        self.assertEqual(cand["status"], "CANDIDATE")
        cmp = self.eng.shadow_compare(cand, [{"id": "s1", "context": "flop_vs_cbet"}])
        self.eng.measure(cand, cmp)
        self.assertEqual(cand["status"], "REJECTED")
        statuses = [e["status"] for e in cand["history"]]
        self.assertIn("CANDIDATE", statuses)     # histórico preservado
        self.assertIn("REJECTED", statuses)

    def test_expiracao_por_recencia(self):
        book = CH.HypothesisBook(now=NOW)
        book.add(self.ready)
        self.ready["recency"]["last_observation"] = OLD    # envelhece
        book.expire()
        self.assertEqual(self.ready["status"], "EXPIRED")
        self.assertIn(self.ready, book.rejected_or_expired())
        self.assertTrue(any(e["status"] == "EXPIRED" for e in self.ready["history"]))


class TestIntegracaoEIsolamento(unittest.TestCase):
    def test_consome_saida_real_do_intel(self):
        SL = ("hands", "vpip", "pfr", "faced_raise", "threebet", "post_aggr", "post_call",
              "post_check", "steal_opp", "steal_att", "fold3bet_opp", "fold3bet_made",
              "cbet_opp", "cbet_made", "foldcbet_opp", "foldcbet_made",
              "limp_made", "limp_reraise_opp", "limp_reraise_made")

        def P(**k):
            b = {s: 0 for s in SL}
            b.update(k)
            return types.SimpleNamespace(**b)
        field = types.SimpleNamespace(players={
            "AG": P(hands=420, vpip=150, pfr=120, faced_raise=160, threebet=20, fold3bet_opp=90,
                    fold3bet_made=70, cbet_opp=200, cbet_made=160, foldcbet_opp=130, foldcbet_made=80,
                    steal_opp=110, steal_att=62, post_aggr=220, post_call=55),
            "n": P(hands=350, vpip=70, pfr=45, faced_raise=140, threebet=9, fold3bet_opp=90,
                   fold3bet_made=45, cbet_opp=200, cbet_made=100, foldcbet_opp=130, foldcbet_made=58,
                   steal_opp=110, steal_att=25, post_aggr=80, post_call=80)})
        intel = INT.VillainIntel(ENG.VillainStatsEngine(field=field, showdown_store={"players": {}},
                                                        exploit_db={}, now=NOW))
        hs = CH.CounterHypotheses(now=NOW).formulate(intel.interpret("AG", "PPPoker"))
        self.assertTrue(hs)
        self.assertTrue(all(h["status"] in CH.STATUS for h in hs))
        self.assertTrue(all(h["verification_criterion"] and h["gate"] for h in hs))

    def test_isolamento_sem_caminho_de_decisao(self):
        # F-3: robusto à ordem (ver _fase2_isolation). Re-importa a cadeia 2.5 do zero e a EXERCITA
        # com o caminho de decisão purgado (p/ provocar qualquer import dele, se existisse); só
        # então assevera. Restaura o ambiente no fim.
        with ISO.purged_decision_path("counter_hypotheses"):
            ch = sys.modules["counter_hypotheses"]
            eng = ch.CounterHypotheses(now=NOW)
            h = eng.formulate(intel_out(
                [vuln("EXCESSIVE_CBET", "cbet", 0.80, 180, [0.73, 0.86])]))[0]
            eng.measure(h, eng.shadow_compare(h, [{"id": "s", "context": "flop_vs_cbet"}]))
            for m in ISO.DECISION_PATH:
                self.assertNotIn(m, sys.modules, f"2.5 puxou {m} (viola a sombra)")


if __name__ == "__main__":
    unittest.main()
