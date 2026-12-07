"""TRAVA do cartão de PRONTIDÃO honesto do cockpit (painel_cockpit._readiness) — OP / P-4.

Mesma filosofia do O-4: verde SÓ com prova; sinal sem fonte = "unknown" ("--"), NUNCA "ok";
o veredito agrega honestamente (qualquer `bad` -> NÃO PRONTO; senão qualquer `unknown` ->
NÃO CONFIRMADO; senão qualquer `warn` -> PRONTO COM RESSALVAS; tudo `ok` -> PRONTO) e `unknown`
jamais vira `ok`. Cada sinal (S1..S6) mapeia uma fonte REAL que o cockpit já expõe, ou é
declarado pendência de dado. Cobrem a SPEC_P4_CARTAO_PRONTIDAO_2026-12-06.md §3–§5.

Os testes das funções-sinal são puros (argumentos diretos). `_readiness()` é exercitado com as
fontes (grade_store/grade_payload/read_day_presets) monkeypatcheadas para AUSENTES/ERRO, provando
a degradação para "unknown" (nunca "ok") e a tolerância a exceção. `build_data()` é checado só
quanto à presença e forma da chave `readiness` (sem tocar disco de produção).
"""
import unittest

import painel_cockpit as pc


OK, WARN, BAD, UNK = pc._READY_OK, pc._READY_WARN, pc._READY_BAD, pc._READY_UNKNOWN


class _SigShape(unittest.TestCase):
    def test_sig_tem_as_cinco_chaves(self):
        s = pc._sig("k", "L", OK, "d", "src")
        self.assertEqual(set(s), {"key", "label", "state", "detail", "source"})
        self.assertEqual(s["key"], "k")
        self.assertEqual(s["state"], OK)

    def test_constantes_sao_os_quatro_estados(self):
        self.assertEqual((OK, WARN, BAD, UNK), ("ok", "warn", "bad", "unknown"))


class _Grade(unittest.TestCase):
    def test_store_ausente_ou_grade_nao_dict_eh_unknown(self):
        for grade, present in ((None, False), ({}, False), (None, True), ("x", True)):
            s = pc._readiness_grade(grade, present)
            self.assertEqual(s["state"], UNK)
            self.assertNotEqual(s["state"], OK)

    def test_com_torneios_eh_ok(self):
        s = pc._readiness_grade({"tournaments": [{"name": "A"}, {"name": "B"}]}, True)
        self.assertEqual(s["state"], OK)
        self.assertIn("2", s["detail"])

    def test_so_janela_eh_warn(self):
        s = pc._readiness_grade({"tournaments": [], "window": {"start": "18:00"}}, True)
        self.assertEqual(s["state"], WARN)

    def test_vazia_sem_janela_eh_bad(self):
        s = pc._readiness_grade({"tournaments": [], "window": {}}, True)
        self.assertEqual(s["state"], BAD)


class _Agents(unittest.TestCase):
    def test_pausado_eh_warn_nao_falha(self):
        s = pc._readiness_agents({"paused": True, "platform": "PPPoker"})
        self.assertEqual(s["state"], WARN)  # pausa tem prioridade e é intencional, não falha

    def test_platform_fresco_eh_ok(self):
        s = pc._readiness_agents({"platform": "PPPoker + Suprema"})
        self.assertEqual(s["state"], OK)
        self.assertIn("PPPoker", s["detail"])

    def test_conexao_false_eh_bad(self):
        s = pc._readiness_agents({"platform": None, "conexao": False})
        self.assertEqual(s["state"], BAD)

    def test_sem_estado_eh_unknown(self):
        s = pc._readiness_agents({})
        self.assertEqual(s["state"], UNK)
        self.assertNotEqual(s["state"], OK)


class _Perception(unittest.TestCase):
    def _h(self, *oks):
        return [{"label": "C%d" % i, "ok": v} for i, v in enumerate(oks)]

    def test_sem_telemetria_eh_unknown(self):
        self.assertEqual(pc._readiness_perception({})["state"], UNK)
        self.assertEqual(pc._readiness_perception({"health": []})["state"], UNK)

    def test_todos_true_eh_ok(self):
        self.assertEqual(pc._readiness_perception({"health": self._h(True, True, True)})["state"], OK)

    def test_algum_false_eh_bad(self):
        s = pc._readiness_perception({"health": self._h(True, False, None)})
        self.assertEqual(s["state"], BAD)
        self.assertIn("C1", s["detail"])  # lista o que falha

    def test_parcial_true_resto_none_eh_warn(self):
        self.assertEqual(pc._readiness_perception({"health": self._h(True, None, None)})["state"], WARN)

    def test_todos_none_eh_unknown_nunca_ok(self):
        s = pc._readiness_perception({"health": self._h(None, None, None)})
        self.assertEqual(s["state"], UNK)
        self.assertNotEqual(s["state"], OK)


class _GrindGate(unittest.TestCase):
    def test_sempre_unknown_sem_fonte(self):
        s = pc._readiness_grind_gate()
        self.assertEqual(s["state"], UNK)
        self.assertNotEqual(s["state"], OK)
        self.assertEqual(s["key"], "grind_gate")


class _StopLoss(unittest.TestCase):
    def test_nao_configurado_eh_warn_nunca_ok(self):
        s = pc._readiness_stop_loss({})
        self.assertEqual(s["state"], WARN)
        self.assertNotEqual(s["state"], OK)

    def test_configurado_ainda_warn_pois_inerte(self):
        s = pc._readiness_stop_loss({"stop_loss_bb": 50})
        self.assertEqual(s["state"], WARN)  # feed de PnL inexistente -> INERTE, nunca OK
        self.assertNotEqual(s["state"], OK)

    def test_presets_nao_dict_eh_warn(self):
        self.assertEqual(pc._readiness_stop_loss(None)["state"], WARN)


class _Presets(unittest.TestCase):
    def test_indisponivel_eh_unknown(self):
        s = pc._readiness_presets(None)
        self.assertEqual(s["state"], UNK)
        self.assertNotEqual(s["state"], OK)

    def test_em_branco_eh_bad_bloqueado(self):
        s = pc._readiness_presets({"platforms": [], "daily_budget": None})
        self.assertEqual(s["state"], BAD)
        self.assertIn("plataformas", s["detail"])
        self.assertIn("orcamento do dia", s["detail"])

    def test_falta_so_orcamento_eh_bad(self):
        s = pc._readiness_presets({"platforms": ["PPPoker"], "daily_budget": None})
        self.assertEqual(s["state"], BAD)
        self.assertIn("orcamento do dia", s["detail"])
        self.assertNotIn("plataformas", s["detail"])

    def test_completo_eh_ok(self):
        s = pc._readiness_presets({"platforms": ["PPPoker", "Suprema"], "daily_budget": 200})
        self.assertEqual(s["state"], OK)


class _Verdict(unittest.TestCase):
    def test_qualquer_bad_eh_nao_pronto(self):
        v = pc._readiness_verdict([OK, WARN, UNK, BAD])
        self.assertEqual(v["state"], BAD)
        self.assertEqual(v["label"], "NAO PRONTO")

    def test_unknown_sem_bad_eh_nao_confirmado(self):
        v = pc._readiness_verdict([OK, WARN, UNK])
        self.assertEqual(v["state"], UNK)
        self.assertEqual(v["label"], "NAO CONFIRMADO")

    def test_warn_sem_unknown_nem_bad_eh_pronto_com_ressalvas(self):
        v = pc._readiness_verdict([OK, WARN, OK])
        self.assertEqual(v["state"], WARN)
        self.assertEqual(v["label"], "PRONTO COM RESSALVAS")

    def test_tudo_ok_eh_pronto(self):
        v = pc._readiness_verdict([OK, OK, OK])
        self.assertEqual(v["state"], OK)
        self.assertEqual(v["label"], "PRONTO")

    def test_invariante_unknown_jamais_vira_ok(self):
        # regra dura: se há qualquer unknown (e nenhum bad), NUNCA é PRONTO verde.
        self.assertNotEqual(pc._readiness_verdict([OK, OK, UNK])["state"], OK)


class _Readiness(unittest.TestCase):
    """_readiness(agent, today) com fontes AUSENTES/ERRO: degrada p/ unknown, nunca ok, nunca quebra."""

    def setUp(self):
        self._orig = {k: getattr(pc, k) for k in ("_grade_store", "_grade_payload", "_read_day_presets")}

    def tearDown(self):
        for k, v in self._orig.items():
            setattr(pc, k, v)

    def _by(self, card):
        return {s["key"]: s for s in card["signals"]}

    def test_fontes_ausentes_degradam_para_unknown_ou_estado_honesto(self):
        pc._grade_store = lambda: None
        pc._read_day_presets = lambda: {"platforms": [], "daily_budget": None}
        card = pc._readiness(agent={}, today="2026-12-06")
        by = self._by(card)
        # com agent={} e grade/presets vazios: grade/presets=bad, agents/perception/grind_gate=unknown,
        # stop_loss=warn -> NENHUM sinal é "ok" (sem prova, nada verde).
        self.assertEqual(by["agents"]["state"], UNK)
        self.assertEqual(by["perception"]["state"], UNK)
        self.assertEqual(by["grind_gate"]["state"], UNK)
        self.assertEqual(by["stop_loss"]["state"], WARN)
        self.assertEqual(by["grade"]["state"], UNK)   # store None -> unknown
        self.assertEqual(by["presets"]["state"], BAD)
        self.assertFalse(any(s["state"] == OK for s in card["signals"]))
        # veredito honesto: há bad (presets) -> NÃO PRONTO (nunca verde).
        self.assertEqual(card["verdict"]["state"], BAD)
        self.assertEqual(card["verdict"]["label"], "NAO PRONTO")

    def test_erro_de_fonte_nao_quebra_e_vira_unknown(self):
        def _boom(*a, **k):
            raise RuntimeError("fonte caiu")

        pc._grade_store = _boom
        pc._read_day_presets = _boom
        card = pc._readiness(agent={}, today="2026-12-06")
        by = self._by(card)
        self.assertEqual(by["grade"]["state"], UNK)     # exceção -> unknown
        self.assertEqual(by["presets"]["state"], UNK)   # presets=None -> unknown
        self.assertFalse(any(s["state"] == OK for s in card["signals"]))

    def test_sempre_seis_sinais_e_veredito(self):
        pc._grade_store = lambda: None
        pc._read_day_presets = lambda: {}
        card = pc._readiness(agent={}, today="2026-12-06")
        self.assertEqual({s["key"] for s in card["signals"]},
                         {"grade", "agents", "perception", "grind_gate", "stop_loss", "presets"})
        self.assertIn("state", card["verdict"])
        self.assertIn("label", card["verdict"])


class _BuildData(unittest.TestCase):
    def test_readiness_presente_em_build_data(self):
        data = pc.build_data(rows=[])
        self.assertIn("readiness", data)
        r = data["readiness"]
        self.assertIn("signals", r)
        self.assertIn("verdict", r)
        self.assertEqual(len(r["signals"]), 6)
        # agent continua presente ao lado de readiness (não substituído).
        self.assertIn("agent", data)
        # invariante: nenhum sinal "ok" sem prova num ambiente de teste limpo não deve virar PRONTO verde falso.
        self.assertIn("state", r["verdict"])


if __name__ == "__main__":
    unittest.main()
