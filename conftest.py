"""R3 (isolamento de testes, Camille 11/12): guarda de PROCEDÊNCIA contra a sombra-Stable.

Depois do R1 (remoção dos `sys.path.insert(0, _repo_software)` dos testes), NENHUM módulo deve
resolver para o clone stale `C:\\Meus Projetos\\Aplicativos\\_repo_software`. O defeito que isto
mata (ver [[nvt-isolamento-testes-preflop-0612]]): o clone era um checkout ANTIGO do Next; com o
insert, o first-import-wins carregava a CÓPIA ERRADA de um módulo compartilhado e tests que passavam
sozinhos caíam na suíte cheia (os 13 da Categoria B da QUARENTENA).

Esta guarda é PERMANENTE e independe de o clone existir no disco: se qualquer módulo importado vier
de `_repo_software`, a sessão FALHA com o nome do módulo e o arquivo de origem. `shadow_modules()`
também é reusado por test_isolamento_procedencia.py.
"""
import sys

_SHADOW_MARK = "_repo_software"


def shadow_modules():
    """Módulos JÁ importados cujo __file__ resolve para o clone stale `_repo_software`."""
    out = []
    for name, mod in list(sys.modules.items()):
        f = getattr(mod, "__file__", None) or ""
        if _SHADOW_MARK in f.replace("\\", "/").lower():
            out.append((name, f))
    return out


def pytest_sessionfinish(session, exitstatus):
    """Ao fim da sessão: se algum módulo veio da sombra-Stable, FALHA a suíte (gate de isolamento)."""
    bad = shadow_modules()
    if bad:
        session.exitstatus = 1
        rep = "\n".join("   %s <- %s" % (n, f) for n, f in bad)
        print("\n[R3 PROCEDÊNCIA] módulos da SOMBRA-Stable _repo_software importados nesta sessão "
              "(first-import-wins NÃO pode voltar):\n" + rep)
