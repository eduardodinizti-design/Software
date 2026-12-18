"""F34 — FIAÇÃO no caminho real do agente: as duas guardas em `suprema_agente.auto_emit`.

Prova OFFLINE (sem Frida/cursor/tela) que, no CAMINHO REAL (make_auto_emit), com C.execute e
time.sleep mockados:
  (5) account_guard() False (2ª instância do MESMO login) -> NÃO clica, grava PLAN;
  (4) exec_claim já cravado p/ o mesmo (room,hand,street,to_call_tier) -> NÃO clica, grava PLAN;
  (ok) sem conflito -> clica (EXECUTED).

IMPORTANTE: importa `suprema_agente` DO WORKTREE (insere o dir deste arquivo em 1º no sys.path),
p/ exercitar o código EDITADO aqui — não o do repo vivo. Rodar: python test_f34_wiring.py
"""
from __future__ import annotations

import os
import sys
import tempfile

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)                      # worktree primeiro: testa o código editado

import exec_claim
import suprema_agente as AG
import suprema_act as A
import shadow_mode as sm


def _mock_exec():
    calls = []
    AG.C.execute = lambda *a, **k: (calls.append((a, k)) or {"action": "x", "clicked": True, "reason": "MOCK"})
    AG.time.sleep = lambda *a, **k: None
    return calls


def _mon():
    path = os.path.join(tempfile.mkdtemp(), "decisoes.jsonl")
    return sm.ShadowMonitor(path), path


def _state(hand_id=7, street="pre", board=(), tocall=2.0):
    return dict(hand_id=hand_id, street=street, board=list(board), positions={"hero": "BTN"},
                to_call={"to_call_bb": tocall}, pot={"pot_bb": 5.0},
                seats={"hero": {"stack_bb": 40.0}})


def _fresh_claimdir():
    d = tempfile.mkdtemp()
    exec_claim._CLAIMDIR = os.path.join(d, "claims")   # isola o claim real num temp
    return d


def _run(**emit_kw):
    """Roda UMA decisão no caminho SÍNCRONO (sem click_q) e devolve (calls, rows)."""
    os.environ["NVT_CLICK_SHOTS"] = "0"
    os.environ["NVT_ABSTAIN_SHOTS"] = "0"
    _orig = (AG.C.execute, AG.time.sleep)
    calls = _mock_exec()
    mon, path = _mon()
    try:
        emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats={"acoes": 0},
                                 room="T1", shadow=mon, **emit_kw)
        emit(_state(), {"recommended": "all_in"}, {"action": A.ALL_IN}, ["Js", "Jc"])
        return calls, sm.load_recent(path, 10)
    finally:
        AG.C.execute, AG.time.sleep = _orig


def test_sem_conflito_clica_EXECUTED():
    _fresh_claimdir()
    calls, rows = _run()
    assert len(calls) == 1, "sem conflito deveria clicar (calls=%r)" % calls
    assert rows and rows[-1]["result_state"] == "EXECUTED", rows
    return "sem conflito: clica -> EXECUTED (caminho normal intacto)"


def test_account_guard_false_read_only_PLAN():
    _fresh_claimdir()
    calls, rows = _run(account_guard=lambda: False)     # 2ª instância do mesmo login
    assert calls == [], "2ª instância do login NÃO pode clicar (calls=%r)" % calls
    assert rows and rows[-1]["result_state"] == "PLAN", rows
    return "account_guard False: read-only -> PLAN, não clica (decisão 5)"


def test_exec_claim_colidido_abstem_PLAN():
    _fresh_claimdir()
    # Outro ator já cravou o MESMO (room,hand,street,to_call_tier) e está vivo (este pid):
    # como holder==este pid, o claim de auto_emit devolve False (idempotente) -> ABSTÉM.
    assert exec_claim.claim("T1", 7, "pre", to_call=2.0) is True
    calls, rows = _run()
    assert calls == [], "spot já cravado -> NÃO pode clicar de novo (calls=%r)" % calls
    assert rows and rows[-1]["result_state"] == "PLAN", rows
    return "exec_claim colidido: abstém -> PLAN, não re-clica (decisão 4, cinto)"


def main():
    tests = [
        test_sem_conflito_clica_EXECUTED,
        test_account_guard_false_read_only_PLAN,
        test_exec_claim_colidido_abstem_PLAN,
    ]
    fails = 0
    for t in tests:
        try:
            print("  [PASS] %-40s %s" % (t.__name__, t()))
        except AssertionError as e:
            fails += 1
            print("  [FAIL] %-40s %s" % (t.__name__, e))
        except Exception as e:  # noqa: BLE001
            fails += 1
            print("  [ERRO] %-40s %r" % (t.__name__, e))
    print("\n%s — %d/%d testes verdes" % ("OK" if fails == 0 else "FALHOU", len(tests) - fails, len(tests)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
