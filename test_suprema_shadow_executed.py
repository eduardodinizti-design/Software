"""PASSO 5 — A1 (o log): o shadow (decisoes.jsonl) tem de distinguir PLAN de EXECUTED no CAMINHO REAL.

Defeito do inventário (laudo 8c87740): `result_state` saía SEMPRE "PLAN" (suprema_agente.py), mesmo
armado e clicando -> a prova da Fase 5 teve de vir do stdout, não do decisoes.jsonl.

Contrato do conserto:
  - decisão só PLANEJADA (DRY/PAUSADO) ou ABORTADA antes do clique (inclui aborto NOMEADO do worker:
    rua stale/mão mudou/coluna) -> result_state == 'PLAN';
  - decisão cujo clique foi de FATO executado -> result_state == 'EXECUTED', com o resultado do clique.

Exercita o caminho real: make_auto_emit (decide/gate) [+ _click_worker no caminho enfileirado], com
C.execute e time.sleep mockados (sem cursor/tela reais) e um ShadowMonitor REAL gravando o jsonl.
"""
import os
import sys
import tempfile

sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")
import pytest

import suprema_agente as AG
import suprema_act as A
import shadow_mode as sm
from bot_control import BotControl


@pytest.fixture(autouse=True)
def _restore_click_globals():
    """Restaura o execute/sleep reais após cada teste (o mock vaza entre arquivos — ver test_suprema_agente)."""
    _orig_exec, _orig_sleep = AG.C.execute, AG.time.sleep
    os.environ["NVT_CLICK_SHOTS"] = "0"        # sem gravador de screenshot no worker
    os.environ["NVT_ABSTAIN_SHOTS"] = "0"
    yield
    AG.C.execute, AG.time.sleep = _orig_exec, _orig_sleep


def _mock_exec():
    calls = []
    AG.C.execute = lambda *a, **k: (calls.append((a, k)) or {"action": "x", "clicked": True, "reason": "MOCK"})
    AG.time.sleep = lambda *a, **k: None
    return calls


def _mon():
    path = os.path.join(tempfile.mkdtemp(), "decisoes.jsonl")
    return sm.ShadowMonitor(path), path


def _state(hand_id, street, board, tocall=2.0):
    return dict(hand_id=hand_id, street=street, board=board, positions={"hero": "BTN"},
                to_call={"to_call_bb": tocall}, pot={"pot_bb": 5.0},
                seats={"hero": {"stack_bb": 40.0}})


class _StopAfter:
    """Deixa o worker processar EXATAMENTE 1 item e sair (padrão de test_suprema_agente)."""
    def __init__(self, n):
        self.n = n

    def is_set(self):
        self.n -= 1
        return self.n < 0


# ───────────────────────── caminho SÍNCRONO (sem click_q) ─────────────────────────
def test_armado_clica_registra_EXECUTED_com_resultado():
    """Armado + clique de fato executado -> o jsonl grava EXECUTED com o resultado do clique."""
    calls = _mock_exec()
    mon, path = _mon()
    stats = {"acoes": 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, shadow=mon)
    emit(_state(7, "PREFLOP", []), {"recommended": "all_in"}, {"action": A.ALL_IN}, ["As", "5h"])
    assert len(calls) == 1 and stats["acoes"] == 1            # clicou de verdade
    rows = sm.load_recent(path, 10)
    assert len(rows) == 1
    assert rows[0]["result_state"] == "EXECUTED"             # A1: não é mais sempre PLAN
    assert rows[0]["click_result"] and rows[0]["click_result"].get("clicked") is True
    assert rows[0]["bot_action"] == A.ALL_IN


def test_dry_nao_clica_registra_PLAN():
    """DRY (não armado, sem control RUNNING) -> NÃO clica e grava PLAN."""
    calls = _mock_exec()
    mon, path = _mon()
    stats = {"acoes": 0}
    emit = AG.make_auto_emit(hwnd=1, armed=False, delay=0.0, stats=stats, shadow=mon)
    emit(_state(8, "FLOP", ["8d", "3d", "9c"]), {"recommended": "raise"},
         {"action": A.RAISE, "chips": 100}, ["As", "Ks"])
    assert calls == [] and stats["acoes"] == 0               # DRY: não clica
    rows = sm.load_recent(path, 10)
    assert len(rows) == 1
    assert rows[0]["result_state"] == "PLAN"
    assert rows[0]["click_result"] is None


def test_pausado_vence_armed_registra_PLAN():
    """control PAUSED vence armed=True -> não clica -> PLAN (não EXECUTED)."""
    _mock_exec()
    mon, path = _mon()
    stats = {"acoes": 0}
    control = BotControl()                                   # default PAUSED
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, shadow=mon, control=control)
    emit(_state(9, "PREFLOP", []), {"recommended": "all_in"}, {"action": A.ALL_IN}, ["As", "Ks"])
    assert stats["acoes"] == 0
    rows = sm.load_recent(path, 10)
    assert len(rows) == 1 and rows[0]["result_state"] == "PLAN"


# ───────────────────────── caminho ENFILEIRADO (click_q + worker) ─────────────────────────
def test_enfileirado_worker_clica_registra_EXECUTED():
    """Caminho real desacoplado: auto_emit ENFILEIRA (nada grava ainda); o _click_worker clica e só
    ENTÃO grava EXECUTED (o shadow sai do hot path do callback do Frida)."""
    import queue
    calls = _mock_exec()
    mon, path = _mon()
    stats = {"acoes": 0}
    q = queue.Queue()
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, shadow=mon, click_q=q,
                             room_index_fn=lambda: 0, n_rooms_fn=lambda: 1)
    emit(_state(11, "PREFLOP", []), {"recommended": "all_in"}, {"action": A.ALL_IN}, ["As", "Ks"])
    assert calls == [] and stats["acoes"] == 0               # o callback NÃO clica (só enfileira)
    assert sm.load_recent(path, 10) == []                    # e NÃO grava nada ainda (não é mais eager)
    AG._click_worker(q, stats, _StopAfter(1))
    assert len(calls) == 1 and stats["acoes"] == 1           # o worker clicou
    rows = sm.load_recent(path, 10)
    assert len(rows) == 1 and rows[0]["result_state"] == "EXECUTED"
    assert rows[0]["click_result"] and rows[0]["click_result"].get("clicked") is True


def test_enfileirado_aborto_rua_stale_registra_PLAN():
    """Aborto NOMEADO do worker (V3, rua avançou entre decidir e clicar) NÃO vira EXECUTED: grava PLAN
    e não clica. revalidate_fn devolve board VIVO=5 (river) contra o board DECIDIDO=4 (turn)."""
    import queue
    calls = _mock_exec()
    mon, path = _mon()
    stats = {"acoes": 0}
    q = queue.Queue()
    HAND = 222
    # revalidate: mesma mão, nada a pagar, mas board cresceu (4->5) -> o worker aborta por rua stale.
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, shadow=mon, click_q=q,
                             room_index_fn=lambda: 0, n_rooms_fn=lambda: 1,
                             revalidate_fn=lambda: (HAND, 0.0, 5))
    emit(_state(HAND, "TURN", ["8d", "3d", "9c", "2h"], tocall=0.0),
         {"recommended": "check"}, {"action": A.CHECK}, ["As", "Ks"])
    AG._click_worker(q, stats, _StopAfter(1))
    assert calls == [] and stats["acoes"] == 0               # ABORTOU -> não clicou
    rows = sm.load_recent(path, 10)
    assert len(rows) == 1 and rows[0]["result_state"] == "PLAN"   # aborto nomeado -> PLAN, não EXECUTED


if __name__ == "__main__":
    for name in list(globals()):
        if name.startswith("test_") and callable(globals()[name]):
            globals()[name]()
            print("OK", name)
    print("TODOS PASSARAM")
