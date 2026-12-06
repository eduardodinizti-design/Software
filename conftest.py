"""R2 — ISOLAMENTO (cinto-e-suspensório).

Garante que a suíte SEMPRE carregue o cérebro do **Next** (este worktree), nunca a cópia
congelada do **Stable** (C:\\Meus Projetos\\Aplicativos\\_repo_software). Complementa:
  - R1: remoção de todos os sys.path.insert(0, Stable) dos testes;
  - R3: guardas de procedência por-arquivo nos importadores pré-flop.

Mecanismo do defeito (ver SPEC_ISOLAMENTO_TESTES_PREFLOP_2026-12-06.md): first-import-wins em
sys.modules — a 1ª importação de um módulo do cérebro durante a coleta decide a cópia (Next ou
Stable) para TODOS os testes. Este conftest, importado pelo pytest ANTES dos módulos de teste,
fixa o Next à frente do sys.path e expurga o Stable; e falha BARULHENTO se, ao fim da coleta,
qualquer módulo-chave tiver vindo do Stable.
"""
import os
import sys

_NEXT_ROOT = os.path.dirname(os.path.abspath(__file__))
_STABLE_NC = os.path.normcase(r"C:\Meus Projetos\Aplicativos\_repo_software")

# 1) Next sempre em sys.path[0].
if _NEXT_ROOT in sys.path:
    sys.path.remove(_NEXT_ROOT)
sys.path.insert(0, _NEXT_ROOT)

# 2) Expurgar qualquer entrada do Stable do sys.path (defesa contra inserts remanescentes).
sys.path[:] = [p for p in sys.path
               if os.path.normcase(os.path.abspath(p)) != _STABLE_NC]

# 3) Guarda central fail-loud: nenhum módulo-chave do cérebro pode vir do Stable.
_GUARDED = (
    "preflop_advisor",
    "auditar_cobertura_preflop",
    "strategy.scenarios",
    "postflop_advisor",
)


def _assert_from_next():
    for name in _GUARDED:
        mod = sys.modules.get(name)
        if mod is None:
            continue
        f = os.path.abspath(getattr(mod, "__file__", "") or "").replace(os.sep, "/")
        assert "_repo_software" not in f, (
            f"ISOLAMENTO: módulo '{name}' carregado da cópia Stable: {f}. "
            "Algum teste reintroduziu sys.path.insert(Stable) ou rodou com cwd errado."
        )


def pytest_configure(config):
    # Cedo: normalmente ainda sem módulos do cérebro em cache (no-op defensivo).
    _assert_from_next()


def pytest_collection_finish(session):
    # Após importar todos os módulos de teste: aqui a guarda é significativa.
    _assert_from_next()
