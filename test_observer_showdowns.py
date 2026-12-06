"""Prova (2.1): o Henrique OBSERVA mãos sem o Hero e APRENDE com os showdowns dos vilões.
SOMBRA: o observador não importa nem chama o caminho real de decisão."""
import os
import sys
import tempfile
import unittest

import observer_showdowns as OBS


def _hand_sem_hero():
    """Mão REAL de mesa onde o Henrique NÃO participa (hero=None): 3 vilões, 2 vão ao
    showdown e revelam cartas."""
    return {
        "room": "PPPoker", "hand_id": "T0001", "hero": None, "hero_cards": [],
        "button_seat": 1,
        "seats": [{"seat": 1, "player": "111"}, {"seat": 2, "player": "222"},
                  {"seat": 3, "player": "333"}],
        "board": {"flop": ["2h", "9s", "Jd"], "turn": ["3c"], "river": ["Qh"]},
        "streets": {
            "preflop": [{"player": "111", "action": "raises", "to": 60},
                        {"player": "222", "action": "calls", "amount": 60},
                        {"player": "333", "action": "folds"}],
            "flop": [{"player": "111", "action": "bets", "amount": 100},
                     {"player": "222", "action": "calls", "amount": 100}],
            "turn": [{"player": "111", "action": "checks"},
                     {"player": "222", "action": "bets", "amount": 150},
                     {"player": "111", "action": "calls", "amount": 150}],
            "river": [{"player": "111", "action": "checks"},
                      {"player": "222", "action": "checks"}],
        },
        "shown": [{"player": "111", "cards": ["Ah", "Kd"], "mucked": False},
                  {"player": "222", "cards": ["7c", "7d"], "mucked": False}],
    }


def _hand_com_hero():
    """Mão onde o Henrique (hero '999') participa e vai ao showdown com um vilão."""
    return {
        "room": "PPPoker", "hand_id": "T0002", "hero": "999", "hero_cards": ["As", "Ac"],
        "seats": [{"seat": 1, "player": "999"}, {"seat": 2, "player": "111"}],
        "board": {"flop": ["5h", "6s", "Td"]},
        "streets": {
            "preflop": [{"player": "999", "action": "raises", "to": 60},
                        {"player": "111", "action": "calls", "amount": 60}],
            "flop": [{"player": "999", "action": "bets", "amount": 90},
                     {"player": "111", "action": "calls", "amount": 90}],
        },
        "shown": [{"player": "999", "cards": ["As", "Ac"], "mucked": False},
                  {"player": "111", "cards": ["5c", "5d"], "mucked": False}],
    }


class TestObservaSemHero(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = os.path.join(self.tmp, "sd.json")
        self.ob = OBS.ShowdownObserver(store_path=self.store)

    def test_observa_mao_sem_hero_e_aprende_showdown(self):
        rec = self.ob.observe(_hand_sem_hero())
        # observou 2 vilões no showdown, numa mão SEM o herói
        self.assertEqual(len(rec), 2)
        self.assertEqual(self.ob.hands_observed, 1)
        self.assertEqual(self.ob.hands_observed_without_hero, 1)
        # aprendeu as cartas REVELADAS, associadas à LINHA de ação do vilão
        k111 = self.ob.knowledge("111")
        self.assertEqual(k111["showdowns"], 1)
        s = k111["samples"][0]
        self.assertEqual(s["cards"], ["Ah", "Kd"])
        self.assertIn("preflop:raises->60", s["line"])
        self.assertIn("flop:bets 100", s["line"])
        self.assertFalse(s["hero_in_hand"])      # prova: mão observada sem o herói
        # o outro vilão também
        self.assertEqual(self.ob.knowledge("222")["samples"][0]["cards"], ["7c", "7d"])

    def test_persistencia_e_reload(self):
        self.ob.observe(_hand_sem_hero())
        ob2 = OBS.ShowdownObserver(store_path=self.store)   # recarrega do disco
        self.assertEqual(ob2.knowledge("111")["samples"][0]["cards"], ["Ah", "Kd"])
        self.assertEqual(ob2.hands_observed_without_hero, 1)

    def test_idempotente_mesma_mao(self):
        self.ob.observe(_hand_sem_hero())
        self.ob.observe(_hand_sem_hero())          # de novo
        self.assertEqual(self.ob.knowledge("111")["showdowns"], 1)  # não duplica

    def test_hero_excluido_quando_participa(self):
        rec = self.ob.observe(_hand_com_hero())
        players = {o["player"] for o in rec}
        self.assertIn("111", players)
        self.assertNotIn("999", players)           # herói nunca vira "observação de vilão"
        self.assertTrue(rec[0]["hero_in_hand"])

    def test_sombra_pura_sem_caminho_de_decisao(self):
        # o módulo é sombra: não traz o advisor/commit_authority para o processo
        self.assertTrue(self.ob.shadow)
        for m in ("preflop_advisor", "postflop_advisor", "commit_authority"):
            self.assertNotIn(m, sys.modules,
                             f"observer_showdowns puxou {m} (viola a sombra)")


class TestF9LoadRobustez(unittest.TestCase):
    """F-9: load() tolera JSON de TIPO ERRADO (válido mas não-dict), corrompido e 'players'
    não-dict, sem levantar (antes: json.load passava e data.get quebrava com AttributeError)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "sd.json")

    def _write(self, text):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_json_lista_nao_quebra(self):
        self._write("[1, 2, 3]")                 # JSON válido, mas não-dict
        ob = OBS.ShowdownObserver(store_path=self.path, autosave=False)
        self.assertEqual(ob.players, {})

    def test_json_string_nao_quebra(self):
        self._write('"apenas uma string"')
        ob = OBS.ShowdownObserver(store_path=self.path, autosave=False)
        self.assertEqual(ob.players, {})

    def test_json_corrompido_nao_quebra(self):
        self._write("{ nao json valido ")
        ob = OBS.ShowdownObserver(store_path=self.path, autosave=False)
        self.assertEqual(ob.players, {})

    def test_players_nao_dict_e_contadores_invalidos(self):
        self._write('{"players": [1, 2], "hands_observed": "x"}')
        ob = OBS.ShowdownObserver(store_path=self.path, autosave=False)
        self.assertEqual(ob.players, {})         # players não-dict -> vazio
        self.assertEqual(ob.hands_observed, 0)   # contador inválido -> 0 (não quebra)

    def test_store_valido_carrega_identico(self):
        # Regressão: entrada VÁLIDA (dict bem-formado) -> carga IDÊNTICA ao comportamento atual.
        self._write('{"players": {"111": {"showdowns": 2, "samples": []}}, '
                    '"hands_observed": 5, "hands_observed_without_hero": 3}')
        ob = OBS.ShowdownObserver(store_path=self.path, autosave=False)
        self.assertEqual(ob.players, {"111": {"showdowns": 2, "samples": []}})
        self.assertEqual(ob.hands_observed, 5)
        self.assertEqual(ob.hands_observed_without_hero, 3)


class TestEndToEndComAcumuladorReal(unittest.TestCase):
    """Prova ponta-a-ponta com o HandAccumulator REAL: mão SEM o herói (nunca
    chamamos mark_hero/hero_seat), 2 vilões no showdown. O observador registra via
    o callback on_hand(text, hand) exatamente como o driver vivo o chamaria."""

    def test_mao_sem_hero_pelo_acumulador_real(self):
        from hand_accumulator import HandAccumulator   # import local: preserva a prova de sombra

        tmp = tempfile.mkdtemp()
        ob = OBS.ShowdownObserver(store_path=os.path.join(tmp, "e2e.json"))
        acc = HandAccumulator(room="PPPoker", tournament_id="9", max_seats=9,
                              on_hand=lambda text, hand: ob.observe(hand))
        # NUNCA marcamos o herói -> hero fica desconhecido (mão que o Henrique não joga)
        acc.on_dealer(button_seat=1, seats=[{"seat": 1, "stack": 1000},
                                            {"seat": 2, "stack": 1000},
                                            {"seat": 3, "stack": 1000}])
        acc.on_round_start(1, cur_blind=10, button_seat=1)   # preflop, sb=10 bb=20
        acc.on_action(2, 8, 10)     # SB
        acc.on_action(3, 9, 20)     # BB
        acc.on_action(1, 4, 60)     # seat1 raise -> 60
        acc.on_action(2, 3, 50)     # seat2 (SB) call (10 postado + 50 = 60)
        acc.on_action(3, 1, 0)      # seat3 (BB) fold
        acc.on_round_start(2, board=["2h", "9s", "Jd"])      # flop
        acc.on_action(1, 4, 80)     # bet 80
        acc.on_action(2, 3, 80)     # call 80
        acc.on_round_start(3, board=["2h", "9s", "Jd", "3c"])   # turn
        acc.on_action(1, 2, 0)      # check
        acc.on_action(2, 4, 150)    # bet 150
        acc.on_action(1, 3, 150)    # call 150
        acc.on_round_start(4, board=["2h", "9s", "Jd", "3c", "Qh"])  # river
        acc.on_action(1, 2, 0)      # check
        acc.on_action(2, 2, 0)      # check
        acc.on_showdown([{"seat": 1, "cards": ["Ah", "Kd"]},
                         {"seat": 2, "cards": ["7c", "7d"]}])
        acc.on_winner(collected=[(1, 600)], total_pot=600,
                      seat_uids=[{"seat": 1, "uid": 111}, {"seat": 2, "uid": 222},
                                 {"seat": 3, "uid": 333}])
        acc.on_hand_over()          # fecha a mão -> dispara on_hand -> observer

        # o observador aprendeu os showdowns dos vilões, numa mão SEM o herói
        self.assertEqual(ob.hands_observed_without_hero, 1)
        k111 = ob.knowledge("111")
        self.assertEqual(k111["showdowns"], 1)
        self.assertEqual(k111["samples"][0]["cards"], ["Ah", "Kd"])
        self.assertIn("preflop:raises->60", k111["samples"][0]["line"])
        self.assertFalse(k111["samples"][0]["hero_in_hand"])
        self.assertEqual(ob.knowledge("222")["samples"][0]["cards"], ["7c", "7d"])


if __name__ == "__main__":
    unittest.main()
