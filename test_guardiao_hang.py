"""TRAVA da detecção de TRAVAMENTO (AppHang) do guardião: processo VIVO mas janela não responde.
Motivada pelo episódio 26/11 — o PPPoker ficou vivo-porém-travado ~1h e o guardião (que só via
processo sumir) NÃO pegou. update_hang confirma com debounce, avisa UMA vez por episódio e rearma."""
import unittest

from guardiao import ClientMonitor, HangEvent, CrashEvent


def _alive_once(mon):
    mon.update({"PPPoker": True})            # marca como visto/vivo


class HangMonitor(unittest.TestCase):
    def test_confirma_so_apos_debounce(self):
        mon = ClientMonitor(hang_confirm_ticks=3)
        _alive_once(mon)
        self.assertEqual(mon.update_hang({"PPPoker": True}), [])   # 1 tick travado
        self.assertEqual(mon.update_hang({"PPPoker": True}), [])   # 2
        ev = mon.update_hang({"PPPoker": True})                    # 3 -> confirma
        self.assertEqual(len(ev), 1)
        self.assertIsInstance(ev[0], HangEvent)
        self.assertEqual(ev[0].client, "PPPoker")

    def test_avisa_uma_vez_por_episodio(self):
        mon = ClientMonitor(hang_confirm_ticks=2)
        _alive_once(mon)
        mon.update_hang({"PPPoker": True}); ev = mon.update_hang({"PPPoker": True})
        self.assertEqual(len(ev), 1)
        # segue travado por mais ticks -> NÃO repete o alarme
        self.assertEqual(mon.update_hang({"PPPoker": True}), [])
        self.assertEqual(mon.update_hang({"PPPoker": True}), [])

    def test_rearma_apos_recuperar(self):
        mon = ClientMonitor(hang_confirm_ticks=2)
        _alive_once(mon)
        mon.update_hang({"PPPoker": True}); self.assertEqual(len(mon.update_hang({"PPPoker": True})), 1)
        mon.update_hang({"PPPoker": False})                        # voltou a responder -> rearma
        mon.update_hang({"PPPoker": True})
        self.assertEqual(len(mon.update_hang({"PPPoker": True})), 1)  # novo episódio -> avisa de novo

    def test_nao_dispara_para_cliente_nunca_visto(self):
        mon = ClientMonitor(hang_confirm_ticks=1)
        self.assertEqual(mon.update_hang({"PPPoker": True}), [])    # nunca esteve vivo -> ignora

    def test_responder_zera_streak(self):
        mon = ClientMonitor(hang_confirm_ticks=3)
        _alive_once(mon)
        mon.update_hang({"PPPoker": True}); mon.update_hang({"PPPoker": True})   # 2 travados
        mon.update_hang({"PPPoker": False})                        # respondeu -> zera
        mon.update_hang({"PPPoker": True}); ev = mon.update_hang({"PPPoker": True})
        self.assertEqual(ev, [])                                   # só 2 seguidos de novo -> ainda não

    def test_crash_e_hang_coexistem(self):
        # cliente trava (hang) e depois SOME (crash) -> os dois caminhos funcionam
        mon = ClientMonitor(confirm_ticks=2, hang_confirm_ticks=2)
        _alive_once(mon)
        mon.update_hang({"PPPoker": True})
        self.assertEqual(len(mon.update_hang({"PPPoker": True})), 1)   # travou
        mon.update({"PPPoker": False})
        crash = mon.update({"PPPoker": False})                        # depois sumiu
        self.assertEqual(len(crash), 1)
        self.assertIsInstance(crash[0], CrashEvent)


if __name__ == "__main__":
    unittest.main()
