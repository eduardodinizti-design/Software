"""Prova de ISOLAMENTO da linha 2.x (sombra) — confiável mesmo em processo compartilhado.

No pytest completo, OUTRO teste importa commit_authority/decision_contract no sys.modules
global; por isso um `assertNotIn(mod, sys.modules)` in-process dá falso-positivo. A prova
correta é importar o módulo da 2.x num INTERPRETADOR NOVO e conferir o sys.modules dele —
isso captura imports diretos E transitivos, sem contaminação de outros testes.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

FORBIDDEN = ("preflop_advisor", "postflop_advisor", "commit_authority",
             "decision_contract", "room_router", "roomrouter")


def forbidden_after_import(module_name, *, forbidden=FORBIDDEN, timeout=60):
    """Importa `module_name` num processo NOVO e devolve os módulos proibidos que ele
    carregou (direta ou transitivamente). Lista vazia = isolado."""
    root = os.path.dirname(os.path.abspath(__file__))
    code = (
        "import importlib, json, sys\n"
        f"importlib.import_module({module_name!r})\n"
        f"print(json.dumps([m for m in {list(forbidden)!r} if m in sys.modules]))\n"
    )
    env = dict(os.environ, PYTHONPATH=root + os.pathsep + os.environ.get("PYTHONPATH", ""),
               NVT_ROLE="next")
    # sem -I: -I ignoraria PYTHONPATH e a cwd, impedindo o import do módulo do repo.
    # O processo NOVO continua limpo o bastante para provar o grafo de imports da 2.x.
    r = subprocess.run([sys.executable, "-c", code], cwd=root, env=env,
                       capture_output=True, text=True, timeout=timeout)
    if r.returncode != 0:
        raise RuntimeError(f"import de {module_name} falhou: {r.stderr.strip()[-400:]}")
    line = (r.stdout.strip().splitlines() or ["[]"])[-1]
    return json.loads(line)
