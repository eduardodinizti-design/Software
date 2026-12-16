"""PASSO 6 — I1: o piso de reflexão pós-flop (>=3s, LEI Eduardo) é HARD-GATE no caminho de execução.

Defeito do inventário (laudo 8c87740): o piso ≥3s pós-flop era só "desenho do human_timing"; acelerado por
multi-tela, o think caía abaixo de 3s (Fase5: flop check 1.9s, turn raise 2.8s). Agora o agente Suprema
impõe o piso no caminho de execução (`_human_delay`, usado pelo worker e pelo fallback síncrono antes de
clicar), sem encurtar o piso e sem tocar o ritmo pré-flop.
"""
import os
import sys

sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")
import pytest

import suprema_agente as AG
import suprema_act as A
import human_timing


@pytest.fixture(autouse=True)
def _restore_click_globals():
    _orig_exec, _orig_sleep, _orig_hd = AG.C.execute, AG.time.sleep, human_timing.human_delay
    os.environ["NVT_CLICK_SHOTS"] = "0"
    os.environ["NVT_ABSTAIN_SHOTS"] = "0"
    yield
    AG.C.execute, AG.time.sleep, human_timing.human_delay = _orig_exec, _orig_sleep, _orig_hd


# ───────────────────────── unidade PURA ─────────────────────────
def test_floor_pos_flop_eleva_para_3s():
    assert AG._postflop_think_floor(1.9, True) == 3.0      # flop check 1.9s -> piso
    assert AG._postflop_think_floor(2.8, True) == 3.0      # turn raise 2.8s -> piso
    assert AG._postflop_think_floor(0.0, True) == 3.0


def test_floor_nao_encurta_quando_ja_acima():
    assert AG._postflop_think_floor(4.2, True) == 4.2      # não mexe quando já >=3s
    assert AG._postflop_think_floor(3.0, True) == 3.0


def test_floor_nao_toca_pre_flop():
    assert AG._postflop_think_floor(0.1, False) == 0.1     # pré-flop curto é desenho — inalterado
    assert AG._postflop_think_floor(1.2, False) == 1.2


# ───────────────────────── _human_delay (wrapper de execução do agente) ─────────────────────────
def test_human_delay_impoe_piso_pos_flop():
    human_timing.human_delay = lambda *a, **k: 1.0         # human_timing devolveria 1s pós-flop
    assert AG._human_delay(True, A.CHECK, 0.0) == 3.0      # HARD-GATE eleva p/ 3s no caminho de execução


def test_human_delay_preserva_pre_flop():
    human_timing.human_delay = lambda *a, **k: 1.0
    assert AG._human_delay(False, A.FOLD, 0.0) == 1.0      # pré-flop passa inalterado


# ───────────────────────── caminho REAL de execução (worker) ─────────────────────────
def test_worker_respeita_piso_pos_flop_antes_de_clicar():
    """No worker, uma decisão PÓS-FLOP dorme >=3s antes do clique (hard-gate), mesmo com human_timing
    devolvendo <3s. time.sleep é mockado (grava, não dorme) p/ o teste ser rápido."""
    import queue
    import time as _t
    slept = []
    AG.C.execute = lambda *a, **k: {"action": "x", "clicked": True, "reason": "MOCK"}
    AG.time.sleep = lambda s=0.0, *a, **k: slept.append(s)
    human_timing.human_delay = lambda *a, **k: 1.0         # sub-piso
    stats = {"acoes": 0}
    q = queue.Queue()
    # item de 10 campos (sem revalidate): posflop=True (índice 5), act=CHECK -> clica após o think
    q.put((_t.time(), {"action": A.CHECK}, 1, 0, 1, True, A.CHECK, 0.0, 0.0, "[AG]"))

    class _Stop:
        def __init__(self, n):
            self.n = n

        def is_set(self):
            self.n -= 1
            return self.n < 0

    AG._click_worker(q, stats, _Stop(1))
    assert any(s >= 3.0 for s in slept), ("worker não impôs o piso pós-flop (sleeps=%s)" % slept)


def test_worker_nao_atrasa_pre_flop():
    """Pré-flop: o worker usa o think do human_timing SEM piso (ritmo curto preservado)."""
    import queue
    import time as _t
    slept = []
    AG.C.execute = lambda *a, **k: {"action": "x", "clicked": True, "reason": "MOCK"}
    AG.time.sleep = lambda s=0.0, *a, **k: slept.append(s)
    human_timing.human_delay = lambda *a, **k: 1.0
    stats = {"acoes": 0}
    q = queue.Queue()
    q.put((_t.time(), {"action": A.ALL_IN}, 1, 0, 1, False, A.ALL_IN, 2.0, 0.0, "[AG]"))  # posflop=False

    class _Stop:
        def __init__(self, n):
            self.n = n

        def is_set(self):
            self.n -= 1
            return self.n < 0

    AG._click_worker(q, stats, _Stop(1))
    assert slept and max(slept) < 3.0, ("pré-flop não deveria sofrer o piso pós-flop (sleeps=%s)" % slept)


if __name__ == "__main__":
    for name in list(globals()):
        if name.startswith("test_") and callable(globals()[name]):
            globals()[name]()
            print("OK", name)
    print("TODOS PASSARAM")
