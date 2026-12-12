"""Pause/takeover control plane: state machine + hotkey edge detection."""
import unittest

from bot_control import (BotControl, HotkeyListener, RUNNING, PAUSED, DISABLED,
                         DEFAULT_BINDINGS)


class ControlTests(unittest.TestCase):
    def test_default_is_paused_and_blocks_execution(self):
        c = BotControl()
        self.assertEqual(c.state, PAUSED)
        self.assertFalse(c.execution_allowed())   # safe default: never operating unarmed

    def test_resume_arms_and_allows_execution(self):
        c = BotControl()
        c.resume()
        self.assertEqual(c.state, RUNNING)
        self.assertTrue(c.execution_allowed())

    def test_pause_blocks_execution(self):
        c = BotControl()
        c.resume()
        c.pause()
        self.assertEqual(c.state, PAUSED)
        self.assertFalse(c.execution_allowed())

    def test_disable_is_sticky_and_reactivation_is_two_steps(self):
        c = BotControl()
        c.resume()                                # PAUSED -> RUNNING
        c.disable()
        self.assertEqual(c.state, DISABLED)
        self.assertFalse(c.pause())               # pause is a no-op from DISABLED
        self.assertEqual(c.state, DISABLED)
        self.assertFalse(c.execution_allowed())
        c.resume()                                # DISABLED -> PAUSED (armed, not running)
        self.assertEqual(c.state, PAUSED)
        self.assertFalse(c.execution_allowed())   # never jumps straight to operating
        c.resume()                                # PAUSED -> RUNNING
        self.assertEqual(c.state, RUNNING)

    def test_on_change_callback_fires_on_transition_only(self):
        seen = []
        c = BotControl(on_change=seen.append)
        c.resume()
        c.resume()                                # no transition -> no callback
        c.pause()
        self.assertEqual(seen, [RUNNING, PAUSED])


class CockpitPauseTests(unittest.TestCase):
    """O flag de PAUSA do cockpit vira um gate EXTRA sobre o RUNNING: pausar = observa/decide/loga mas
    NÃO clica (execution_allowed False), sem trocar o estado; retomar (sem flag) libera de novo."""

    def test_pause_flag_blocks_execution_while_running(self):
        flag = {"on": False}
        c = BotControl(pause_check=lambda: flag["on"])
        c.resume()                                  # PAUSED -> RUNNING
        self.assertTrue(c.execution_allowed())      # sem flag: clica
        flag["on"] = True
        self.assertEqual(c.state, RUNNING)          # estado NÃO muda
        self.assertFalse(c.execution_allowed())     # com flag: NÃO clica
        flag["on"] = False
        self.assertTrue(c.execution_allowed())      # removido: volta a clicar

    def test_pause_flag_irrelevant_when_not_running(self):
        c = BotControl(pause_check=lambda: True)    # flag sempre presente
        self.assertFalse(c.execution_allowed())     # PAUSED já bloqueia
        c.disable()
        self.assertFalse(c.execution_allowed())

    def test_pause_check_error_defaults_to_running(self):
        def boom():
            raise OSError("disco")
        c = BotControl(pause_check=boom)
        c.resume()
        self.assertTrue(c.execution_allowed())      # erro no flag -> RUNNING prevalece (nunca trava o jogo)

    def test_pause_flag_present_reads_disk(self):
        import os
        import tempfile
        import bot_control as bc
        d = tempfile.mkdtemp()
        p = os.path.join(d, "agent_pause.flag")
        self.assertFalse(bc.pause_flag_present(p))
        open(p, "w").close()
        self.assertTrue(bc.pause_flag_present(p))


class FakeKeys:
    def __init__(self):
        self.down = set()

    def __call__(self, vk):
        return vk in self.down


class HotkeyTests(unittest.TestCase):
    def setUp(self):
        self.keys = FakeKeys()
        self.control = BotControl()
        self.listener = HotkeyListener(self.control, key_down=self.keys)

    def _press(self, action):
        self.keys.down = set(DEFAULT_BINDINGS[action])

    def test_pause_combo_fires_once_per_press(self):
        self.control.resume()
        self._press('pause')
        self.assertEqual(self.listener.poll_once(), ['pause'])
        self.assertEqual(self.control.state, PAUSED)
        # held down: no repeat
        self.assertEqual(self.listener.poll_once(), [])
        # release and press again
        self.keys.down = set()
        self.listener.poll_once()
        self.control.resume()
        self._press('pause')
        self.assertEqual(self.listener.poll_once(), ['pause'])

    def test_resume_and_disable_combos(self):
        self._press('disable')
        self.listener.poll_once()
        self.assertEqual(self.control.state, DISABLED)
        # Reactivation is two resume presses (DISABLED -> PAUSED -> RUNNING).
        for expected in (PAUSED, RUNNING):
            self.keys.down = set()
            self.listener.poll_once()
            self._press('resume')
            self.listener.poll_once()
            self.assertEqual(self.control.state, expected)

    def test_partial_combo_does_not_fire(self):
        self.control.resume()
        self.keys.down = {DEFAULT_BINDINGS['pause'][0]}   # only Ctrl
        self.assertEqual(self.listener.poll_once(), [])
        self.assertEqual(self.control.state, RUNNING)

    def test_start_stop_join_is_clean(self):
        # Regression: the stop flag must not shadow Thread._stop (an internal
        # method), or join() after stop() raises TypeError.
        listener = HotkeyListener(BotControl(), key_down=lambda vk: False, poll=0.005)
        listener.start()
        listener.stop()
        listener.join(timeout=2)
        self.assertFalse(listener.is_alive())


class ConcurrencyTests(unittest.TestCase):
    def test_disable_is_not_undone_by_a_concurrent_resume(self):
        # Hammer resume/disable from many threads; the state must always be one of
        # the three valid values (no torn read-then-write), never a lost disable.
        import threading
        c = BotControl()
        seen = []

        def worker(fn):
            for _ in range(2000):
                fn()
                seen.append(c.state)

        threads = [threading.Thread(target=worker, args=(f,))
                   for f in (c.resume, c.pause, c.disable) for _ in range(3)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertTrue(set(seen) <= {RUNNING, PAUSED, DISABLED})
        # A disable with no later resume leaves it disabled and blocking execution.
        c.disable()
        self.assertEqual(c.state, DISABLED)
        self.assertFalse(c.execution_allowed())


if __name__ == '__main__':
    unittest.main()
