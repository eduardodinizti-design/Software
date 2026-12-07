"""Testes da agregação de showdowns por vilão (2.1.1): agregação, persistência,
consistência, amostras pequenas, agrupamento por plataforma e pureza de sombra."""
import json
import os
import sys
import tempfile
import unittest

import showdown_aggregator as AGG


def _sample(hid, cards, line, room="PPPoker", pos="CO", street="preflop",
            action="raises", amount=60, bb=20):
    return {"hand_id": hid, "cards": cards, "line": line, "board": [],
            "mucked": False, "hero_in_hand": False, "room": room, "position": pos,
            "actions": [{"street": street, "action": action, "amount": amount}], "bb": bb}


def _store():
    # V1 em PPPoker: 10 showdowns na linha L1 (8x AKs, 2x KQs) -> EVIDENCIA + padrão
    s1 = [_sample(f"a{i}", ["As", "Ks"], "L1") for i in range(8)]
    s1 += [_sample(f"a{i}", ["Ks", "Qs"], "L1") for i in range(8, 10)]
    # V1 em PPPoker: 4 showdowns na linha L2, posição BTN (HIPOTESE)
    s2 = [_sample(f"b{i}", ["Qh", "Qd"], "L2", pos="BTN", amount=200) for i in range(4)]
    # V1 em XPoker: 3 showdowns (plataforma SEPARADA)
    sx = [_sample(f"x{i}", ["7c", "7d"], "LX", room="XPoker") for i in range(3)]
    # V2: amostra fina (2) -> INSUFICIENTE
    v2 = [_sample(f"c{i}", ["Jh", "Td"], "L1") for i in range(2)]
    return {"players": {
        "V1": {"showdowns": 17, "samples": s1 + s2 + sx},
        "V2": {"showdowns": 2, "samples": v2},
    }}


class TestAggregacao(unittest.TestCase):
    def setUp(self):
        self.ag = AGG.ShowdownAggregator(_store())
        self.ag.aggregate()

    def test_agrupa_por_jogador_e_plataforma(self):
        keys = self.ag.players()
        self.assertIn(("V1", "PPPoker"), keys)
        self.assertIn(("V1", "XPoker"), keys)   # mesma uid, plataforma separada
        self.assertIn(("V2", "PPPoker"), keys)
        # V1/PPPoker tem 10+4=14; V1/XPoker tem 3
        self.assertEqual(self.ag._get("V1", "PPPoker")["n"], 14)
        self.assertEqual(self.ag._get("V1", "XPoker")["n"], 3)

    def test_hands_after_line(self):
        r = self.ag.hands_after_line("V1", "PPPoker", "L1")
        self.assertEqual(r["n"], 10)
        self.assertEqual(r["dominant"], "AKs")
        self.assertEqual(r["distribution"]["AKs"]["count"], 8)
        self.assertEqual(r["distribution"]["KQs"]["count"], 2)

    def test_holdings_por_sizing(self):
        bs = self.ag.holdings_by_sizing("V1", "PPPoker")
        # amount 60 / bb 20 = 3.0 -> 'small'; 200/20=10 -> 'big'
        self.assertIn("preflop:raises:small", bs)
        self.assertIn("preflop:raises:big", bs)
        self.assertEqual(bs["preflop:raises:big"]["dominant"], "QQ")

    def test_comportamento_por_posicao(self):
        bp = self.ag.behavior_by_position("V1", "PPPoker")
        self.assertEqual(bp["CO"]["n"], 10)
        self.assertEqual(bp["BTN"]["n"], 4)
        self.assertEqual(bp["BTN"]["dominant"], "QQ")

    def test_evidencia_hipotese_insuficiente(self):
        self.assertEqual(self.ag.hands_after_line("V1", "PPPoker", "L1")["evidence"], "EVIDENCIA")
        self.assertEqual(self.ag.hands_after_line("V1", "PPPoker", "L2")["evidence"], "HIPOTESE")
        self.assertEqual(self.ag.hands_after_line("V2", "PPPoker", "L1")["evidence"], "INSUFICIENTE")

    def test_padrao_comprovado_vs_inconclusivo(self):
        pats = self.ag.patterns("V1", "PPPoker")
        proven_ctx = {(p["dimension"], p["context"]) for p in pats["proven"]}
        # L1 (10x, 80% AKs) é padrão COMPROVADO
        self.assertIn(("line", "L1"), proven_ctx)
        # L2 (4x) NÃO é comprovado (hipótese) -> inconclusivo
        inconc_ctx = {(p["dimension"], p["context"]) for p in pats["inconclusive"]}
        self.assertIn(("line", "L2"), inconc_ctx)

    def test_observacao_fato_vs_tendencia(self):
        # V2 tem amostra fina: os FATOS existem (2 showdowns), mas NÃO há padrão comprovado
        obs = self.ag.observations("V2", "PPPoker")
        self.assertEqual(len(obs), 2)
        self.assertEqual(obs[0]["label"], "JTo")   # Jh Td = offsuit
        self.assertEqual(self.ag.patterns("V2", "PPPoker")["proven"], [])

    def test_small_sample_nao_generaliza(self):
        r = self.ag.hands_after_line("V2", "PPPoker", "L1")
        self.assertFalse(r["proven"])
        self.assertLess(r["confidence"], 1.0)


class TestPersistenciaConsistencia(unittest.TestCase):
    def test_persistencia_from_file(self):
        tmp = tempfile.mkdtemp()
        path = os.path.join(tmp, "k.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(_store(), fh)
        ag = AGG.ShowdownAggregator.from_file(path)
        self.assertEqual(ag.hands_after_line("V1", "PPPoker", "L1")["dominant"], "AKs")

    def test_consistencia_deterministica(self):
        ag = AGG.ShowdownAggregator(_store())
        a1 = ag.aggregate()
        a2 = ag.aggregate()
        self.assertEqual(a1, a2)
        # soma das visões por LINHA e por POSIÇÃO = total de observações (1 linha/posição por mão)
        a = ag._get("V1", "PPPoker")
        self.assertEqual(sum(v["n"] for v in a["by_line"].values()), a["n"])
        self.assertEqual(sum(v["n"] for v in a["by_position"].values()), a["n"])

    def test_sem_import_advisor_commit(self):
        for m in ("preflop_advisor", "postflop_advisor", "commit_authority", "decision_contract"):
            self.assertNotIn(m, sys.modules, f"aggregator puxou {m} (viola a sombra)")


class TestF9FromFileRobustez(unittest.TestCase):
    """F-9: from_file tolera arquivo ausente, JSON corrompido e JSON de tipo errado (não-dict),
    devolvendo um agregador de store VAZIO em vez de levantar."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def _path(self, name, text=None):
        p = os.path.join(self.tmp, name)
        if text is not None:
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(text)
        return p

    def test_arquivo_ausente(self):
        ag = AGG.ShowdownAggregator.from_file(self._path("nao_existe.json"))
        self.assertEqual(ag.players(), [])

    def test_json_corrompido(self):
        ag = AGG.ShowdownAggregator.from_file(self._path("bad.json", "{ nao valido "))
        self.assertEqual(ag.players(), [])

    def test_json_tipo_errado_nao_dict(self):
        ag = AGG.ShowdownAggregator.from_file(self._path("lista.json", "[1, 2, 3]"))
        self.assertEqual(ag.players(), [])   # antes: store=list -> aggregate() quebraria

    def test_arquivo_valido_identico(self):
        # Regressão: entrada VÁLIDA (dict bem-formado) -> store e agregação IDÊNTICOS ao de hoje.
        path = self._path("ok.json")
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(_store(), fh)
        ag = AGG.ShowdownAggregator.from_file(path)
        self.assertEqual(ag.players(), AGG.ShowdownAggregator(_store()).players())
        self.assertEqual(ag.hands_after_line("V1", "PPPoker", "L1")["dominant"], "AKs")


class TestEndToEndObserver(unittest.TestCase):
    """2.1 -> 2.1.1: observer gera o store (mão SEM o herói) e o agregador responde."""

    def test_pipeline_observer_para_agregador(self):
        import observer_showdowns as OBS
        from hand_accumulator import HandAccumulator
        tmp = tempfile.mkdtemp()
        store = os.path.join(tmp, "sd.json")
        ob = OBS.ShowdownObserver(store_path=store)
        acc = HandAccumulator(room="PPPoker", tournament_id="9", max_seats=9,
                              on_hand=lambda text, hand: ob.observe(hand))
        acc.on_dealer(button_seat=1, seats=[{"seat": 1, "stack": 1000},
                                            {"seat": 2, "stack": 1000}, {"seat": 3, "stack": 1000}])
        acc.on_round_start(1, cur_blind=10, button_seat=1)
        acc.on_action(2, 8, 10); acc.on_action(3, 9, 20)
        acc.on_action(1, 4, 60); acc.on_action(2, 3, 50); acc.on_action(3, 1, 0)
        acc.on_round_start(2, board=["2h", "9s", "Jd"]); acc.on_action(1, 4, 80); acc.on_action(2, 3, 80)
        acc.on_round_start(3, board=["2h", "9s", "Jd", "3c"]); acc.on_action(1, 2, 0)
        acc.on_action(2, 4, 150); acc.on_action(1, 3, 150)
        acc.on_round_start(4, board=["2h", "9s", "Jd", "3c", "Qh"]); acc.on_action(1, 2, 0); acc.on_action(2, 2, 0)
        acc.on_showdown([{"seat": 1, "cards": ["Ah", "Kd"]}, {"seat": 2, "cards": ["7c", "7d"]}])
        acc.on_winner(collected=[(1, 600)], total_pot=600,
                      seat_uids=[{"seat": 1, "uid": 111}, {"seat": 2, "uid": 222}, {"seat": 3, "uid": 333}])
        acc.on_hand_over()

        ag = AGG.ShowdownAggregator.from_file(store)
        ag.aggregate()
        # 111 é o botão (BTN) e mostrou AhKd = AKo
        obs = ag.observations("111", "PPPoker")
        self.assertEqual(len(obs), 1)
        self.assertEqual(obs[0]["label"], "AKo")
        self.assertEqual(obs[0]["position"], "BTN")
        self.assertEqual(ag.behavior_by_position("222", "PPPoker")["SB"]["dominant"], "77")


if __name__ == "__main__":
    unittest.main()
