"""EXECUTOR ÚNICO dos comandos do cockpit (Eduardo 02/12, nova tela inicial).

No mundo com DUAS janelas — o DASHBOARD (nova tela inicial, `iniciar_henrique --dashboard`) e o
LAUNCHER TÉCNICO clássico (`iniciar_henrique --gui`) — AMBOS rodam o mesmo *bridge* que lê
`logs/agent_cmd.json` e executa start/pause/resume/stop (ver LauncherCore.poll_commands). Se os DOIS
executassem o MESMO comando enfileirado, um `start` do cockpit subiria os agentes EM DOBRO.

Este portão elege UM executor por vez, por MUTEX NOMEADO do Windows (um recurso do SO, compartilhado
entre processos). O primeiro processo que chama `acquire()` com o portão livre vira o DONO e segue
dono até morrer; os demais recebem `acquire()==False` e NÃO executam comando (seus botões diretos —
Iniciar/Parar do Tkinter — seguem agindo normalmente, pois chamam o core sem passar por aqui).

A posse do mutex é por THREAD (semântica do Win32): o bridge do dashboard roda numa thread própria e o
refresh do Tkinter na thread principal — então a exclusão vale entre processos E entre essas threads.

Sem suporte (fora do Windows, ou se o ctypes falhar) -> modo LEGADO: `acquire()` SEMPRE concede, como
no mundo de processo único de antes (nada muda p/ quem roda só o launcher clássico).

NÃO altera a lógica de controle do agente: só evita a execução DUPLICADA do mesmo comando.
"""
from __future__ import annotations

import os

_WIN = os.name == "nt"
_DEFAULT_NAME = r"Local\NVT_HENRIQUE_CMD_EXEC"

# retornos do WaitForSingleObject
_WAIT_OBJECT_0 = 0x00000000
_WAIT_ABANDONED = 0x00000080
_WAIT_TIMEOUT = 0x00000102


class CommandExecutor:
    """Portão de executor único. Use `acquire()` antes de `core.poll_commands()`:
    só o DONO do portão executa os comandos enfileirados pelo cockpit."""

    def __init__(self, name=_DEFAULT_NAME):
        self._name = name
        self._owner = False          # este processo/thread já é o dono?
        self._h = None               # HANDLE do mutex
        self._na = False             # indisponível -> modo legado (sempre concede)
        self._k = None
        if not _WIN:
            self._na = True
            return
        try:
            import ctypes
            from ctypes import wintypes
            self._k = ctypes.windll.kernel32
            self._k.CreateMutexW.restype = wintypes.HANDLE
            self._k.CreateMutexW.argtypes = [wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR]
            self._k.WaitForSingleObject.restype = wintypes.DWORD
            self._k.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            self._k.ReleaseMutex.restype = wintypes.BOOL
            self._k.ReleaseMutex.argtypes = [wintypes.HANDLE]
            self._k.CloseHandle.argtypes = [wintypes.HANDLE]
            # CreateMutexW(NULL, FALSE, name): não assume a posse ao criar (bInitialOwner=FALSE);
            # a posse é decidida explicitamente no acquire() via WaitForSingleObject.
            self._h = self._k.CreateMutexW(None, False, name)
            if not self._h:
                self._na = True
        except Exception:
            self._na = True

    def acquire(self):
        """True se ESTE processo é o executor (o dono do portão). Tenta assumir se estiver livre ou
        ABANDONADO (dono anterior morreu). Best-effort: qualquer falha -> concede (modo legado)."""
        if self._na:
            return True
        if self._owner:
            return True
        try:
            r = self._k.WaitForSingleObject(self._h, 0)
            if r in (_WAIT_OBJECT_0, _WAIT_ABANDONED):
                self._owner = True
                return True
            return False               # WAIT_TIMEOUT: outro processo/thread é o dono
        except Exception:
            return True

    def owns(self):
        """True se já é o dono (ou se está em modo legado). NÃO tenta assumir."""
        return self._na or self._owner

    def release(self):
        """Libera a posse (raramente necessário: o SO libera ao fim do processo). Idempotente."""
        if self._na or not self._owner:
            return
        try:
            self._k.ReleaseMutex(self._h)
        except Exception:
            pass
        self._owner = False

    def close(self):
        """Fecha o HANDLE (libera o mutex se ninguém mais o mantém). Best-effort."""
        self.release()
        if self._na or not self._h:
            return
        try:
            self._k.CloseHandle(self._h)
        except Exception:
            pass
        self._h = None
