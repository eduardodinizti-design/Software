"""Controle AO VIVO do cockpit: Pausar escreve a flag (agentes param de clicar JÁ), Retomar/Iniciar
limpam, Parar limpa a pausa e toca o stop-file canônico do DUO. (Fase 4, Eduardo 03/12.)"""
import os
import tempfile
import unittest

import painel_cockpit as P


class ControlSideEffects(unittest.TestCase):
    def setUp(self):
        self.d = tempfile.mkdtemp()
        self._save = (P._PAUSE_FLAG, P._DUO_STOP, P._CMD)
        P._PAUSE_FLAG = os.path.join(self.d, "agent_pause.flag")
        P._DUO_STOP = os.path.join(self.d, "suprema_duo_stop.flag")
        P._CMD = os.path.join(self.d, "agent_cmd.json")

    def tearDown(self):
        P._PAUSE_FLAG, P._DUO_STOP, P._CMD = self._save

    def test_pause_escreve_flag(self):
        P._control("pause")
        self.assertTrue(os.path.exists(P._PAUSE_FLAG))     # execution_allowed() -> agentes NÃO clicam

    def test_resume_limpa_flag(self):
        P._control("pause")
        P._control("resume")
        self.assertFalse(os.path.exists(P._PAUSE_FLAG))

    def test_stop_limpa_pausa_e_toca_duo_stop(self):
        P._control("pause")
        P._control("stop")
        self.assertFalse(os.path.exists(P._PAUSE_FLAG))
        self.assertTrue(os.path.exists(P._DUO_STOP))        # DUO observa e encerra limpo

    def test_contrato_resposta(self):
        self.assertEqual(P._control("pause"), {"ok": True})  # contrato estável p/ o front
        self.assertTrue(os.path.exists(P._CMD))              # também enfileira (legado iniciar_henrique)


if __name__ == "__main__":
    unittest.main(verbosity=2)
