"""ANTI-CLASSE do bug "painel abriu Nx" (Frente 6, 11/12).

No .exe congelado (PyInstaller) NÃO existe python.exe: os processos filhos re-invocam o PRÓPRIO
executável por SUBCOMANDO do despachante (nvtbot_main). Se um spawn passa o caminho `.py` como argv,
o despachante não reconhece o subcomando e cai no `else` -> ABRE O COCKPIT. Com "Iniciar Sessão" isso
vira N cockpits-fantasma e a sessão nunca sobe.

Este teste tem DUAS camadas:
  1) VARREDURA ESTÁTICA (AST) de TODO o código de produção: nenhum spawn do interpretador Python pode
     carregar um alvo `.py` sem um ramo FROZEN que troque pelo subcomando. Guarda a classe inteira
     contra regressões (qualquer arquivo novo que reintroduza o padrão quebra aqui).
  2) Testes de COMPORTAMENTO dos dois pontos consertados (iniciar_pppoker, grade_runner) e do
     roteamento dos novos subcomandos no despachante (nvtbot_main).

Se a varredura apontar um arquivo FORA do escopo da Frente 6 (além de iniciar_pppoker/grade_runner),
ele entra em `ALLOWLIST_PENDENTE` com a justificativa — e DEVE ser reportado ao orquestrador, NÃO
consertado por esta frente. Hoje a lista está vazia (varredura limpa).
"""
import ast
import os
import subprocess
import sys

import pytest

REPO = os.path.dirname(os.path.abspath(__file__))

# Arquivos de produção que a varredura pode apontar e que NÃO são da Frente 6 (consertar noutra frente).
# Formato: "caminho/relativo.py": "motivo". VAZIO hoje -> a varredura está limpa.
ALLOWLIST_PENDENTE: dict[str, str] = {}

# tokens que denunciam um ramo frozen (o spawn escolhe subcomando quando .exe)
_FROZEN_TOKENS = ("frozen", "_FROZEN", "_agent_head", "_SCRIPT_SUBCMD", "_head", "_cockpit_window_cmd")
_INTERP_CALL_SUBSTR = ("_python_exe", "_find_python", "find_python")


def _src(node):
    try:
        return ast.unparse(node)
    except Exception:
        return ""


def _is_interp(elt):
    """O 1º elemento do comando aponta p/ o interpretador Python (sys.executable / python_exe / helper)?"""
    s = _src(elt)
    if s == "sys.executable" or s.endswith(".executable"):
        return True
    if isinstance(elt, ast.Call) and any(t in _src(elt.func) for t in _INTERP_CALL_SUBSTR):
        return True
    if isinstance(elt, ast.Name):
        low = elt.id.lower()
        if low in ("py", "pyw", "exe", "python", "python_exe", "pythonw", "interp") or "python" in low:
            return True
    if isinstance(elt, ast.Attribute) and elt.attr.lower() in ("_python", "python", "python_exe"):
        return True
    return False


def _collect_py_names(tree):
    """Nomes atribuídos a um caminho/literal `.py` (ex.: EMITTER = os.path.join(..., 'emitir_seats.py'))."""
    names = {}
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            s = _src(n.value)
            if ".py" in s and ("os.path.join" in s or s.strip().strip("'\"").endswith(".py")):
                names[n.targets[0].id] = s
    return names


def _list_has_py(elts, py_names):
    for e in elts:
        if isinstance(e, ast.Constant) and isinstance(e.value, str) and e.value.endswith(".py"):
            return True
        if isinstance(e, ast.Name) and e.id in py_names:
            return True
        if isinstance(e, ast.Call) and "os.path.join" in _src(e.func):
            s = _src(e)
            if s.endswith('.py")') or s.endswith(".py'") or '.py"' in s or ".py'" in s:
                return True
    return False


def _enclosing_has_frozen(tree, target):
    """A função (mais interna) que contém o spawn — ou o módulo — referencia um ramo frozen?"""
    best = None
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
            end = getattr(n, "end_lineno", n.lineno) or n.lineno
            if n.lineno <= target.lineno <= end and (best is None or n.lineno >= best.lineno):
                best = n
    scope = best if best is not None else tree
    return any(t in _src(scope) for t in _FROZEN_TOKENS)


def _scan_file(path):
    """Devolve [(rel, lineno, trecho)] de spawns interpretador+`.py` SEM ramo frozen."""
    try:
        with open(path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (SyntaxError, UnicodeDecodeError, OSError):
        return []
    py_names = _collect_py_names(tree)
    list_assigns = {}
    for n in ast.walk(tree):
        if (isinstance(n, ast.Assign) and len(n.targets) == 1
                and isinstance(n.targets[0], ast.Name) and isinstance(n.value, ast.List)):
            list_assigns[n.targets[0].id] = (n.value, n)
    found = set()
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call) or not n.args:
            continue
        fs = _src(n.func)
        is_spawn = (fs.endswith("Popen") or fs.endswith("subprocess.run") or fs.endswith("subprocess.call")
                    or "spawn" in fs.lower())
        if not is_spawn:
            continue
        arg = n.args[0]
        elts, ref = None, n
        if isinstance(arg, ast.List):
            elts = arg.elts
        elif isinstance(arg, ast.BinOp) and isinstance(arg.left, ast.List):
            elts = arg.left.elts
        elif isinstance(arg, ast.Name) and arg.id in list_assigns:
            lst, assign_node = list_assigns[arg.id]
            elts, ref = lst.elts, assign_node
        if not elts or not elts or not _is_interp(elts[0]):
            continue
        if _list_has_py(elts, py_names) and not _enclosing_has_frozen(tree, ref):
            found.add((os.path.relpath(path, REPO).replace("\\", "/"), ref.lineno, _src(arg)[:100]))
    return sorted(found)


def _production_py_files():
    """Arquivos .py de PRODUÇÃO rastreados pelo git, exceto testes."""
    try:
        out = subprocess.run(["git", "-C", REPO, "ls-files", "*.py"],
                             capture_output=True, text=True, check=True).stdout.split()
    except Exception:
        out = []
        for root, dirs, files in os.walk(REPO):
            dirs[:] = [d for d in dirs if d not in
                       (".git", "__pycache__", "build", "build_tmp", "dist", ".venv", "venv",
                        "node_modules", ".pytest_cache")]
            for f in files:
                if f.endswith(".py"):
                    out.append(os.path.relpath(os.path.join(root, f), REPO))
    prod = []
    for rel in out:
        rel = rel.replace("\\", "/")
        base = os.path.basename(rel)
        parts = rel.split("/")
        if base.startswith("test_") or base.startswith("conftest") or "tests" in parts:
            continue
        prod.append(rel)
    return prod


def _all_violations():
    v = []
    for rel in _production_py_files():
        v += _scan_file(os.path.join(REPO, rel))
    return v


# ---------------------------------------------------------------------------
# 1) VARREDURA ESTÁTICA ANTI-CLASSE
# ---------------------------------------------------------------------------
def test_nenhum_spawn_py_sem_ramo_frozen():
    """TODO spawn do interpretador com alvo .py precisa de ramo frozen (-> subcomando). Único escape =
    ALLOWLIST_PENDENTE (débito de OUTRA frente, a reportar)."""
    viol = [x for x in _all_violations() if x[0] not in ALLOWLIST_PENDENTE]
    assert not viol, (
        "Spawn interpretador+.py SEM ramo frozen (classe 'painel abriu Nx'):\n"
        + "\n".join("  %s:%d  %s" % v for v in viol)
        + "\nConserte na SUA área (ramo frozen -> subcomando) ou, se for de outra frente, "
          "adicione a ALLOWLIST_PENDENTE com justificativa e reporte ao orquestrador.")


def test_detector_pega_o_padrao_bugado(tmp_path):
    """Sanidade: o detector REALMENTE flagra o padrão proibido (senão o teste acima seria vácuo)."""
    bug = tmp_path / "bugado.py"
    bug.write_text(
        "import subprocess, sys\n"
        "subprocess.Popen([sys.executable, 'algo.py', '--x'])\n", encoding="utf-8")
    assert _scan_file(str(bug)), "o detector deveria flagrar [sys.executable, 'algo.py']"

    ok = tmp_path / "ok.py"
    ok.write_text(
        "import subprocess, sys\n"
        "frozen = getattr(sys, 'frozen', False)\n"
        "head = [sys.executable, 'sub'] if frozen else [sys.executable, 'algo.py']\n"
        "subprocess.Popen(head)\n", encoding="utf-8")
    assert not _scan_file(str(ok)), "ramo frozen NÃO deveria ser flagrado"


def test_arquivos_da_frente6_limpos():
    """Os dois pontos consertados por esta frente não podem ter violação."""
    for rel in ("iniciar_pppoker.py", "grade_runner.py"):
        assert _scan_file(os.path.join(REPO, rel)) == [], "%s ainda spawna .py sem ramo frozen" % rel


# ---------------------------------------------------------------------------
# 2) COMPORTAMENTO — iniciar_pppoker (emitter + agente)
# ---------------------------------------------------------------------------
class _FakeProc:
    pid = 321

    def poll(self):
        return 0            # já terminou -> o loop de monitoramento sai na hora

    def wait(self, timeout=None):
        return 0

    def send_signal(self, *a):
        pass

    def terminate(self):
        pass


def _run_pppoker(monkeypatch, frozen, argv=None):
    import iniciar_pppoker as P
    cmds = []
    monkeypatch.setattr(P, "_pppoker_pid_hwnd", lambda: (4242, 99))
    monkeypatch.setattr(P, "_kill_stale_ppp_stacks", lambda *a, **k: 0)
    monkeypatch.setattr(P.time, "sleep", lambda s: None)
    monkeypatch.setattr(P.sys, "frozen", frozen, raising=False)

    def fake_popen(cmd, **k):
        cmds.append([str(x) for x in cmd])
        return _FakeProc()

    monkeypatch.setattr(P.subprocess, "Popen", fake_popen)
    P.main(argv or [])
    return cmds


def test_pppoker_frozen_usa_subcomandos_nao_py(monkeypatch):
    cmds = _run_pppoker(monkeypatch, frozen=True, argv=["--armar", "--sizing"])
    assert len(cmds) == 2, cmds
    emitter, agente = cmds[0], cmds[1]
    # frozen -> [exe, <subcomando>]; NUNCA um .py como argv (cairia no cockpit)
    assert emitter[1] == "emitir" and not emitter[1].endswith(".py")
    assert agente[1] == "pppoker-agente" and not agente[1].endswith(".py")
    assert not any(a.endswith(".py") for a in emitter + agente)
    # argumentos do agente preservados
    assert "--armar" in agente and "--sizing" in agente and "--hwnd" in agente


def test_pppoker_fonte_mantem_py(monkeypatch):
    cmds = _run_pppoker(monkeypatch, frozen=False)
    assert len(cmds) == 2, cmds
    assert cmds[0][1].endswith("emitir_seats.py")
    assert cmds[1][1].endswith("pppoker_agente.py")


# ---------------------------------------------------------------------------
# 2) COMPORTAMENTO — grade_runner (registrar_armado)
# ---------------------------------------------------------------------------
def _grade_entry_cmd(monkeypatch, frozen):
    import grade_runner as G
    monkeypatch.setattr(sys, "frozen", frozen, raising=False)
    captured = {}

    def fake_spawn(cmd):
        captured["cmd"] = [str(x) for x in cmd]
        return 1            # rc=1 (NAO_ENCONTRADO) -> não importa p/ o comando montado

    params = {"hwnd": 7, "currency": "PLAY", "max_entry": 10, "budget": 100,
              "bankroll": 50, "authorized_cost": 10}
    entry = G.make_pppoker_entry(lambda alvo: params, spawn=fake_spawn, arm=True)
    entry({"name": "T1", "buyin": 10})
    return captured["cmd"]


def test_grade_frozen_usa_subcomando_registrar(monkeypatch):
    cmd = _grade_entry_cmd(monkeypatch, frozen=True)
    assert cmd[1] == "registrar-armado" and not cmd[1].endswith(".py")
    assert not cmd[1].endswith(".py")
    assert "--hwnd" in cmd and "--arm" in cmd


def test_grade_fonte_mantem_py(monkeypatch):
    cmd = _grade_entry_cmd(monkeypatch, frozen=False)
    assert cmd[1].endswith("registrar_armado.py")


# ---------------------------------------------------------------------------
# 2) COMPORTAMENTO — despachante nvtbot_main roteia os novos subcomandos
# ---------------------------------------------------------------------------
@pytest.mark.parametrize("sub,modname", [
    ("pppoker-agente", "pppoker_agente"),
    ("xpoker", "iniciar_xpoker"),
    ("xpoker-agente", "xpoker_agente"),
    ("registrar-armado", "registrar_armado"),
    ("emitir", "emitir_seats"),
])
def test_dispatch_roteia_subcomando(monkeypatch, sub, modname):
    import types
    import nvtbot_main
    called = {}
    stub = types.ModuleType(modname)
    stub.main = lambda *a, **k: called.setdefault("hit", True)
    monkeypatch.setitem(sys.modules, modname, stub)
    monkeypatch.setattr(sys, "argv", ["nvtbot", sub])
    nvtbot_main.main()
    assert called.get("hit") is True, "subcomando %r não roteou p/ %s.main()" % (sub, modname)
