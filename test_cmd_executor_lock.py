"""TRAVA do EXECUTOR ÚNICO de comandos (cmd_executor_lock): só UM dono por vez, para o
start/pause/resume/stop do cockpit não ser executado EM DOBRO quando Dashboard + launcher
técnico estão abertos ao mesmo tempo. Ver cmd_executor_lock.CommandExecutor."""
import os
import threading
import unittest

import cmd_executor_lock as CE


class ExecutorLockTests(unittest.TestCase):
    def test_sem_suporte_sempre_concede(self):
        """Modo legado (não-Windows/ctofalha): acquire() SEMPRE True — igual ao mundo de 1 processo."""
        ex = CE.CommandExecutor("Local\\NVT_TEST_NA")
        ex._na = True
        self.assertTrue(ex.acquire())
        self.assertTrue(ex.owns())

    def test_mesmo_dono_reentrante(self):
        name = "Local\\NVT_TEST_REENTRANTE_%d" % os.getpid()
        ex = CE.CommandExecutor(name)
        self.assertTrue(ex.acquire())      # assume
        self.assertTrue(ex.acquire())      # re-chamar NÃO perde a posse
        self.assertTrue(ex.owns())
        ex.close()

    @unittest.skipUnless(os.name == "nt", "mutex nomeado é do Windows")
    def test_exclusao_entre_threads(self):
        """A posse é por THREAD (Win32): enquanto a thread A é dona, a thread principal é EXCLUÍDA
        (acquire()==False). Emula os dois bridges (dashboard numa thread, Tkinter noutra)."""
        name = "Local\\NVT_TEST_EXCL_%d" % os.getpid()
        got_a = threading.Event()
        release_a = threading.Event()
        res = {}

        def worker():
            a = CE.CommandExecutor(name)
            res["a"] = a.acquire()         # A vira dona
            got_a.set()
            release_a.wait(3.0)            # segura a posse durante a asserção
            a.close()

        t = threading.Thread(target=worker, daemon=True)
        t.start()
        self.assertTrue(got_a.wait(3.0), "worker não adquiriu")
        b = CE.CommandExecutor(name)
        res["b"] = b.acquire()             # thread principal: deve ser EXCLUÍDA
        release_a.set()
        t.join(3.0)
        b.close()
        self.assertTrue(res["a"], "A deveria ser a dona")
        self.assertFalse(res["b"], "B não podia executar enquanto A é dona (evita start em dobro)")

    @unittest.skipUnless(os.name == "nt", "mutex nomeado é do Windows")
    def test_promocao_apos_dono_liberar(self):
        """Dono anterior saiu -> um novo processo/thread consegue assumir (mutex livre/abandonado)."""
        name = "Local\\NVT_TEST_PROMO_%d" % os.getpid()
        a = CE.CommandExecutor(name)
        self.assertTrue(a.acquire())
        a.close()                          # libera + fecha handle
        b = CE.CommandExecutor(name)
        self.assertTrue(b.acquire(), "deveria assumir após o dono liberar")
        b.close()


if __name__ == "__main__":
    unittest.main()
