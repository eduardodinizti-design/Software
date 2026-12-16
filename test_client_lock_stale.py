"""PASSO 6 — A2: lockfile velho (stale) não pode travar NEM liberar errado a subida.

Inventário (laudo 8c87740): o mutex do SO é a verdade no Windows (libera na morte do dono), mas o
`_pid_alive` que reaparia um lockfile stale era CÓDIGO MORTO — no FALLBACK (não-Windows, ou CreateMutex
falhou) o lockfile não dava proteção nem era reapado. Conserto (coerente com S1/S2 do Passo 4): no
fallback o lockfile decide pelo _pid_alive — dono VIVO bloqueia (ClientBusy -> saída limpa S1); STALE
(pid morto) não trava e é reapado ao sobrescrever.
"""
import os
import uuid

import pytest

import client_lock as CL
from client_lock import ClientLock, ClientBusy


def _fresh_lock():
    lock = ClientLock("a2_%s" % uuid.uuid4().hex[:12])
    # garante que não há lockfile antigo
    try:
        os.remove(lock.path)
    except OSError:
        pass
    return lock


def _write_holder(lock, pid):
    os.makedirs(os.path.dirname(lock.path), exist_ok=True)
    with open(lock.path, "w", encoding="utf-8") as f:
        f.write("pid=%d owner=fake ts=2026-12-16 00:00:00" % pid)


# ───────────────────────── unidade ─────────────────────────
def test_holder_pid_parse():
    lock = _fresh_lock()
    try:
        assert lock._holder_pid() is None            # sem arquivo
        _write_holder(lock, 4242)
        assert lock._holder_pid() == 4242
    finally:
        try:
            os.remove(lock.path)
        except OSError:
            pass


def test_lockfile_stale_or_free(monkeypatch):
    lock = _fresh_lock()
    try:
        assert lock._lockfile_stale_or_free() is True        # ausente -> não bloqueia
        _write_holder(lock, os.getpid())
        assert lock._lockfile_stale_or_free() is True        # nosso pid -> não bloqueia
        _write_holder(lock, 999123)
        monkeypatch.setattr(CL, "_pid_alive", lambda p: False)
        assert lock._lockfile_stale_or_free() is True        # dono MORTO (stale) -> não bloqueia
        monkeypatch.setattr(CL, "_pid_alive", lambda p: True)
        assert lock._lockfile_stale_or_free() is False       # dono VIVO e diferente -> bloqueia
    finally:
        try:
            os.remove(lock.path)
        except OSError:
            pass


# ───────────────────────── acquire no FALLBACK (sem mutex real) ─────────────────────────
def test_acquire_fallback_stale_nao_trava_e_reapa(monkeypatch):
    lock = _fresh_lock()
    try:
        _write_holder(lock, 999123)                          # lockfile velho de um dono morto
        monkeypatch.setattr(CL, "_pid_alive", lambda p: False)
        monkeypatch.setattr(lock, "_acquire_mutex", lambda: True)   # simula fallback (self._mutex fica None)
        lock.acquire()                                        # NÃO levanta -> stale não trava
        assert lock.held is True
        assert lock._holder_pid() == os.getpid()             # reapado: o lockfile agora é NOSSO
    finally:
        lock.release()


def test_acquire_fallback_dono_vivo_recusa(monkeypatch):
    lock = _fresh_lock()
    try:
        _write_holder(lock, 999123)                          # dono VIVO e diferente
        monkeypatch.setattr(CL, "_pid_alive", lambda p: True)
        monkeypatch.setattr(lock, "_acquire_mutex", lambda: True)
        with pytest.raises(ClientBusy):                      # Henrique vivo de verdade -> RECUSA (S1 saída limpa)
            lock.acquire()
        assert lock._holder_pid() == 999123                  # NÃO liberou errado o lockfile do dono vivo
    finally:
        try:
            os.remove(lock.path)
        except OSError:
            pass


# ───────────────────────── caminho normal (mutex do SO) ─────────────────────────
def test_mutex_livre_ignora_lockfile_stale_e_sobrescreve():
    lock = _fresh_lock()
    try:
        _write_holder(lock, 999123)                          # lockfile stale de sessão anterior (hard-kill)
        lock.acquire()                                        # mutex livre -> toma e reapa o lockfile velho
        assert lock.held is True
        assert ("pid=%d" % os.getpid()) in lock._read_holder()
    finally:
        lock.release()
        assert not os.path.exists(lock.path)                 # release NOSSO removeu o lockfile


if __name__ == "__main__":
    import sys
    sys.exit(pytest.main([__file__, "-q"]))
