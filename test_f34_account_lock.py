"""F34 — LOCK POR CONTA (decisão 5, correção de RAIZ): o 2º agente do MESMO login é recusado.

A ação duplicada de 17/12 foi DUAS instâncias no mesmo hero_uid (1754193). O lock por conta
(`client_lock.account_lock`) recusa a 2ª na origem. Mesma mecânica do ClientLock (mutex do SO
+ lockfile stale-tolerante). Rodar: python test_f34_account_lock.py
"""
from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import client_lock
from client_lock import account_lock, ClientBusy


def _uid():
    # uid único por execução p/ não colidir com locks reais / execuções paralelas
    return 990000000 + (int(time.time() * 1000) % 9000000)


def test_segunda_instancia_mesmo_login_recusada():
    uid = _uid()
    a = account_lock(uid)
    a.acquire()
    try:
        b = account_lock(uid)
        try:
            b.acquire()
            raise AssertionError("2ª instância do MESMO login deveria ser RECUSADA (ClientBusy)")
        except ClientBusy:
            pass
    finally:
        a.release()
    return "2ª instância do MESMO login RECUSADA (ClientBusy) — dobro morto na origem"


def test_logins_diferentes_coexistem():
    u1, u2 = _uid(), _uid() + 1
    a, b = account_lock(u1), account_lock(u2)
    a.acquire()
    try:
        b.acquire()          # conta DIFERENTE -> não recusa
        b.release()
    finally:
        a.release()
    return "logins diferentes coexistem (o lock é por CONTA, não global)"


def test_release_libera_para_proxima():
    uid = _uid()
    a = account_lock(uid)
    a.acquire()
    a.release()
    c = account_lock(uid)
    try:
        c.acquire()          # dono anterior liberou -> consegue
        c.release()
    except ClientBusy:
        raise AssertionError("após release, a conta deveria estar livre")
    return "release libera a conta para a próxima amarração"


def test_lockfile_stale_pid_morto_nao_trava():
    """Fallback do lockfile (sem mutex): pid dono MORTO não trava a próxima (reaproveita a
    lógica A2 do client_lock). Força o caminho do lockfile anulando o mutex."""
    uid = _uid()
    lk = account_lock(uid)
    # grava um lockfile de pid morto, sem segurar mutex
    dead = 999331
    try:
        import psutil
        while psutil.pid_exists(dead):
            dead += 7
    except Exception:
        pass
    os.makedirs(os.path.dirname(lk.path), exist_ok=True)
    with open(lk.path, "w", encoding="utf-8") as f:
        f.write("pid=%d owner=suprema_agente.py ts=antigo" % dead)
    orig = client_lock.ClientLock._acquire_mutex
    client_lock.ClientLock._acquire_mutex = lambda self: True   # simula "sem mutex do SO"
    try:
        lk.acquire()          # lockfile stale (pid morto) -> NÃO trava
        lk.release()
    finally:
        client_lock.ClientLock._acquire_mutex = orig
        try:
            if os.path.exists(lk.path):
                os.remove(lk.path)
        except Exception:
            pass
    return "lockfile de pid MORTO não trava a nova amarração (A2)"


def main():
    tests = [
        test_segunda_instancia_mesmo_login_recusada,
        test_logins_diferentes_coexistem,
        test_release_libera_para_proxima,
        test_lockfile_stale_pid_morto_nao_trava,
    ]
    fails = 0
    for t in tests:
        try:
            print("  [PASS] %-44s %s" % (t.__name__, t()))
        except AssertionError as e:
            fails += 1
            print("  [FAIL] %-44s %s" % (t.__name__, e))
        except Exception as e:  # noqa: BLE001
            fails += 1
            print("  [ERRO] %-44s %r" % (t.__name__, e))
    print("\n%s — %d/%d testes verdes" % ("OK" if fails == 0 else "FALHOU", len(tests) - fails, len(tests)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
