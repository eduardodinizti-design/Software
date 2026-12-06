"""Testes de 2.5 — hipóteses e teste de contra-estratégias (SOMBRA). Cobre: dados
insuficientes, IC amplo + recência baixa, oportunidades x mãos, evidências conflitantes,
hipótese sem critério verificável, e o F-7 (divergência OBSERVADA): taxa 0 -> REJECTED,
taxa > 0 -> CONFIRMED, gate como pré-condição, cena fora de contexto não entra no denominador,
inmensurável (fold) -> UNVERIFIABLE_IN_SHADOW, parcial -> CONFIRMED_PARTIAL, expiração e
isolamento (sem advisor/commit no caminho)."""
import sys
import types
import unittest
from datetime import datetime, timezone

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


def observed(*items):
    """Agregado de sombra por-vilão: `observations` (cada uma com `line` e `position`), como
    o ShowdownAggregator produz. Item = linha (str) ou (linha, posição)."""
    obs = []
    for i, it in enumerate(items):
        line, pos = it if isinstance(it, tuple) else (it, None)
        obs.append({"hand_id": f"h{i}", "line": line, "position": pos, "cards": ["Ah", "Kh"]})
    return {"observations": obs}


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


class TestShadowF7(unittest.TestCase):
    """F-7: divergência COMPORTAMENTAL sobre cenas observadas (não rótulo-texto)."""

    def setUp(self):
        self.eng = CH.CounterHypotheses(now=NOW)
        # EXCESSIVE_CBET READY (IC inferior 0.73 >= 0.65; n 180; fresco) — mensurável.
        self.ready = self.eng.formulate(intel_out(
            [vuln("EXCESSIVE_CBET", "cbet", 0.80, 180, [0.73, 0.86])]))[0]

    # gatilho EXCESSIVE_CBET: applies_when=(preflop:raises, flop:), trigger=(flop:bets)
    APLICA_SEM_GATILHO = "preflop:raises->60 | flop:checks"
    APLICA_COM_GATILHO = "preflop:raises->60 | flop:bets 100 | turn:checks"
    NAO_APLICA = "flop:calls 50 | river:calls 80"   # sem preflop:raises

    def test_t_f7_1_taxa_zero_rejeita(self):
        # cenas aplicáveis mas gatilho AUSENTE em todas -> taxa 0 -> REJECTED
        cmp = self.eng.shadow_compare(self.ready, observed(
            self.APLICA_SEM_GATILHO, self.APLICA_SEM_GATILHO))
        self.assertEqual(cmp["applicable"], 2)
        self.assertEqual(cmp["triggered"], 0)
        self.assertEqual(cmp["rate"], 0.0)
        self.eng.measure(self.ready, cmp)
        self.assertEqual(self.ready["status"], "REJECTED")
        self.assertIn("divergência nula", " ".join(self.ready["status_reasons"]).lower())

    def test_t_f7_2_taxa_positiva_confirma(self):
        cmp = self.eng.shadow_compare(self.ready, observed(
            self.APLICA_COM_GATILHO, self.APLICA_SEM_GATILHO))
        self.assertEqual(cmp["applicable"], 2)
        self.assertEqual(cmp["triggered"], 1)
        self.assertGreater(cmp["rate"], 0)
        self.eng.measure(self.ready, cmp)
        self.assertEqual(self.ready["status"], "CONFIRMED")

    def test_t_f7_3_gate_como_precondicao(self):
        # CANDIDATE (IC amplo + antigo) nunca confirma, mesmo com taxa > 0; preserva histórico
        cand = self.eng.formulate(intel_out(
            [vuln("EXCESSIVE_CBET", "cbet", 0.70, 60, [0.50, 0.86])], last=OLD))[0]
        self.assertEqual(cand["status"], "CANDIDATE")
        cmp = self.eng.shadow_compare(cand, observed(self.APLICA_COM_GATILHO))
        self.assertGreater(cmp["rate"], 0)
        self.eng.measure(cand, cmp)
        self.assertEqual(cand["status"], "REJECTED")
        self.assertIn("gate não liberou", " ".join(cand["status_reasons"]).lower())
        statuses = [e["status"] for e in cand["history"]]
        self.assertIn("CANDIDATE", statuses)
        self.assertIn("REJECTED", statuses)

    def test_t_f7_4_fora_de_contexto_nao_entra_no_denominador(self):
        cmp = self.eng.shadow_compare(self.ready, observed(
            self.APLICA_COM_GATILHO, self.NAO_APLICA, self.NAO_APLICA))
        self.assertEqual(cmp["applicable"], 1)      # só a cena que casa applies_when
        self.assertEqual(cmp["triggered"], 1)
        self.assertEqual(cmp["rate"], 1.0)

    def test_t_f7_5_isolamento_ao_exercer_sombra(self):
        cmp = self.eng.shadow_compare(self.ready, observed(self.APLICA_COM_GATILHO))
        self.eng.measure(self.ready, cmp)
        for m in ("preflop_advisor", "postflop_advisor", "commit_authority", "decision_contract"):
            self.assertNotIn(m, sys.modules, f"shadow_compare/measure puxou {m}")

    def test_t_f7_6_inmensuravel_fold_unverifiable(self):
        # OVERFOLD_VS_CBET READY (fold vs c-bet não vai a showdown) -> UNVERIFIABLE_IN_SHADOW
        hyp = self.eng.formulate(intel_out(
            [vuln("OVERFOLD_VS_CBET", "foldcbet", 0.70, 90, [0.60, 0.80])]))[0]
        self.assertEqual(hyp["status"], "READY_FOR_SHADOW_TEST")
        cmp = self.eng.shadow_compare(hyp, observed(self.APLICA_COM_GATILHO))  # irrelevante
        self.assertEqual(cmp["kind"], "UNVERIFIABLE")
        self.assertIsNone(cmp["rate"])              # taxa INDEFINIDA, != 0
        self.eng.measure(hyp, cmp)
        self.assertEqual(hyp["status"], "UNVERIFIABLE_IN_SHADOW")
        self.assertNotEqual(hyp["status"], "CONFIRMED")

    def test_t_f7_7_parcial_rotulado(self):
        # WIDE_STEAL READY -> PARCIAL (só steals em showdown); taxa > 0 -> CONFIRMED_PARTIAL
        hyp = self.eng.formulate(intel_out(
            [vuln("WIDE_STEAL", "steal", 0.60, 90, [0.50, 0.70])]))[0]
        self.assertEqual(hyp["status"], "READY_FOR_SHADOW_TEST")
        cmp = self.eng.shadow_compare(hyp, observed(
            ("preflop:raises->3 | flop:bets 50", "BTN"),     # steal em showdown
            ("preflop:calls 1 | flop:checks", "CO")))        # limp, não é steal
        self.assertEqual(cmp["kind"], "PARTIAL")
        self.assertTrue(cmp["partial"])
        self.assertEqual(cmp["applicable"], 2)               # ambos em posição de steal
        self.assertEqual(cmp["triggered"], 1)                # só o que abriu
        self.eng.measure(hyp, cmp)
        self.assertEqual(hyp["status"], "CONFIRMED_PARTIAL")
        self.assertIn("parcial", " ".join(hyp["status_reasons"]).lower())

    def test_t_f7_7b_posicao_fora_do_steal_nao_aplica(self):
        hyp = self.eng.formulate(intel_out(
            [vuln("WIDE_STEAL", "steal", 0.60, 90, [0.50, 0.70])]))[0]
        cmp = self.eng.shadow_compare(hyp, observed(
            ("preflop:raises->3 | flop:bets 50", "UTG")))    # UTG não é CO/BTN/SB
        self.assertEqual(cmp["applicable"], 0)

    def test_sem_cena_aplicavel_nao_refuta(self):
        # pré-condição OK mas 0 cenas observadas -> UNCONFIRMED_NO_SHADOW_SCENES (não refuta)
        cmp = self.eng.shadow_compare(self.ready, observed())
        self.assertIsNone(cmp["rate"])
        self.eng.measure(self.ready, cmp)
        self.assertEqual(self.ready["status"], "UNCONFIRMED_NO_SHADOW_SCENES")


class TestLifecycle(unittest.TestCase):
    def setUp(self):
        self.eng = CH.CounterHypotheses(now=NOW)
        self.ready = self.eng.formulate(intel_out(
            [vuln("EXCESSIVE_CBET", "cbet", 0.80, 180, [0.73, 0.86])]))[0]

    def test_expiracao_por_recencia(self):
        book = CH.HypothesisBook(now=NOW)
        book.add(self.ready)
        self.ready["recency"]["last_observation"] = OLD    # envelhece
        book.expire()
        self.assertEqual(self.ready["status"], "EXPIRED")
        self.assertIn(self.ready, book.rejected_or_expired())
        self.assertTrue(any(e["status"] == "EXPIRED" for e in self.ready["history"]))

    def test_unverifiable_nunca_expira(self):
        hyp = self.eng.formulate(intel_out(
            [vuln("OVERFOLD_VS_CBET", "foldcbet", 0.70, 90, [0.60, 0.80])]))[0]
        self.eng.measure(hyp, self.eng.shadow_compare(hyp, observed()))
        self.assertEqual(hyp["status"], "UNVERIFIABLE_IN_SHADOW")
        book = CH.HypothesisBook(now=NOW)
        book.add(hyp)
        hyp["recency"]["last_observation"] = OLD    # envelhece
        book.expire()
        self.assertEqual(hyp["status"], "UNVERIFIABLE_IN_SHADOW")   # NÃO expira
        self.assertIn(hyp, book.by_status("UNVERIFIABLE_IN_SHADOW"))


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
        for m in ("preflop_advisor", "postflop_advisor", "commit_authority", "decision_contract"):
            self.assertNotIn(m, sys.modules, f"2.5 puxou {m} (viola a sombra)")


if __name__ == "__main__":
    unittest.main()
