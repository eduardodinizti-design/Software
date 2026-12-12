"""R3 (isolamento, Camille 11/12): PROVA de procedência contra a sombra-Stable `_repo_software`.

Os módulos de produção de que dependem os testes 'vítima' do first-import-wins (os 13 da Categoria B
da QUARENTENA: test_rank_confirmation / test_stage_instrumentation / test_bloco0_rescan_battery /
test_suprema_bounty) DEVEM resolver para o NEXT, nunca para o clone stale. Este arquivo é LIMPO
(sem sys.path.insert) e reusa a guarda do conftest. [[nvt-isolamento-testes-preflop-0612]]"""
import importlib
import os
import sys
import types

import conftest

_NEXT = os.path.dirname(os.path.abspath(__file__))

# módulos compartilhados que o first-import-wins envenenava (import por NOME CURTO)
_PROD = ["suprema_bounty", "preflop_advisor", "protobuf_state", "commit_authority",
         "ppp_cards", "table_reading"]


def test_modulos_de_producao_resolvem_no_next():
    fora = []
    for name in _PROD:
        m = importlib.import_module(name)
        f = os.path.abspath(getattr(m, "__file__", "") or "")
        if not f.lower().startswith(_NEXT.lower()):
            fora.append((name, f))
    assert not fora, "módulos resolvidos FORA do Next (sombra-Stable):\n" + \
        "\n".join("  %s <- %s" % t for t in fora)


def test_nenhuma_sombra_repo_software_carregada():
    bad = conftest.shadow_modules()
    assert not bad, "módulos da sombra-Stable _repo_software carregados:\n" + \
        "\n".join("  %s <- %s" % t for t in bad)


def test_guarda_detecta_sombra_plantada():
    """A guarda PEGA uma sombra: planta um módulo fake com __file__ no clone e confirma a detecção
    (prova que shadow_modules() não é um no-op que sempre devolve vazio)."""
    fake = types.ModuleType("_nvt_fake_shadow")
    fake.__file__ = r"C:\Meus Projetos\Aplicativos\_repo_software\_nvt_fake_shadow.py"
    sys.modules["_nvt_fake_shadow"] = fake
    try:
        assert any(n == "_nvt_fake_shadow" for n, _ in conftest.shadow_modules())
    finally:
        sys.modules.pop("_nvt_fake_shadow", None)
    assert not any(n == "_nvt_fake_shadow" for n, _ in conftest.shadow_modules())
