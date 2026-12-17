"""F26 — ABRIR o aplicativo da Suprema a partir do cockpit (gesto cockpit -> app).

Só o atalho: o botão do cockpit pede, o endpoint resolve o .exe e o abre na máquina do
Eduardo. **Recuperação automática pós-queda = FUTURO, fora do escopo.** NUNCA inventa
caminho: resolve por fontes reais, nesta ordem — override de ambiente, processo já aberto,
registro do Windows (App Paths / Uninstall InstallLocation), caminho comum da instalação.
Se já estiver aberto, NÃO reabre. `open_suprema` é best-effort, nunca lança, e **só** abre
quando chamado (nada acontece no import). `launcher`/`running`/`resolver` são injetáveis
(testes NUNCA abrem o app de verdade)."""
from __future__ import annotations

import os

ENV_VAR = "NVT_SUPREMA_EXE"                 # override explícito do caminho do .exe
PROCESS = "SupremaPoker.exe"
COMMON = r"C:\Program Files (x86)\SupremaPoker\SupremaPoker.exe"


def _from_env(exists=os.path.exists):
    p = os.environ.get(ENV_VAR)
    return p if (p and exists(p)) else None


def running_exe_path():
    """Caminho do .exe se o SupremaPoker JÁ está rodando (psutil). None se não/indisponível."""
    try:
        import psutil
        for p in psutil.process_iter(["name", "exe"]):
            if (p.info.get("name") or "").lower() == PROCESS.lower():
                return p.info.get("exe") or True   # True = rodando mas sem caminho
    except Exception:
        pass
    return None


def _from_registry(exists=os.path.exists):
    """App Paths + Uninstall(InstallLocation) do Windows. Best-effort; None fora do Windows."""
    try:
        import winreg
    except Exception:
        return None
    for root in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(
                    root, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\%s" % PROCESS) as k:
                val, _ = winreg.QueryValueEx(k, None)
                if val and exists(val):
                    return val
        except OSError:
            pass
    subs = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
    )
    for root, sub in subs:
        try:
            with winreg.OpenKey(root, sub) as u:
                i = 0
                while True:
                    try:
                        name = winreg.EnumKey(u, i)
                    except OSError:
                        break
                    i += 1
                    try:
                        with winreg.OpenKey(u, name) as kk:
                            dn, _ = winreg.QueryValueEx(kk, "DisplayName")
                            if "suprema" not in str(dn).lower():
                                continue
                            loc, _ = winreg.QueryValueEx(kk, "InstallLocation")
                            cand = os.path.join(loc, PROCESS) if loc else None
                            if cand and exists(cand):
                                return cand
                    except OSError:
                        pass
        except OSError:
            pass
    return None


def _from_common(exists=os.path.exists):
    return COMMON if exists(COMMON) else None


def resolve_suprema_exe(sources=None):
    """Primeiro caminho EXISTENTE, na ordem: env override -> registro -> caminho comum. O
    processo já aberto é tratado em open_suprema (p/ não reabrir). `sources` injetável (lista
    de callables -> path|None). None se nada resolver (NUNCA inventa)."""
    for src in (sources if sources is not None else (_from_env, _from_registry, _from_common)):
        try:
            p = src()
        except Exception:
            p = None
        if p:
            return p
    return None


def open_suprema(*, running=running_exe_path, resolver=resolve_suprema_exe, launcher=None):
    """Abre o app da Suprema (ou informa que já está aberto). Best-effort; NUNCA lança.
    Devolve dict p/ a API do cockpit: {ok, already_running, path, message|error}.
    `launcher(path)` injetável (default os.startfile); testes injetam um gravador."""
    try:
        rp = running()
    except Exception:
        rp = None
    if rp:
        return {"ok": True, "already_running": True,
                "path": (rp if isinstance(rp, str) else None),
                "message": "SupremaPoker já está aberto."}
    try:
        path = resolver()
    except Exception:
        path = None
    if not path:
        return {"ok": False, "already_running": False, "path": None,
                "error": "SupremaPoker.exe não encontrado — defina %s com o caminho do executável." % ENV_VAR}
    fn = launcher or (lambda p: os.startfile(p))   # noqa: os.startfile é Windows-only (ambiente alvo)
    try:
        fn(path)
    except Exception as e:
        return {"ok": False, "already_running": False, "path": path,
                "error": "falha ao abrir SupremaPoker: %s" % e}
    return {"ok": True, "already_running": False, "path": path, "message": "Abrindo SupremaPoker…"}
