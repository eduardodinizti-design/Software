"""Infra de TESTE (F-3 — ticket único de isolamento). SOMBRA: não toca produção/decisão.

A aferição ingênua de isolamento ("o caminho de decisão não está em sys.modules") lê o
`sys.modules` GLOBAL do processo. Com `pytest-randomly`, um teste-irmão de OUTRO arquivo pode
importar o caminho de decisão (preflop_advisor/postflop_advisor/commit_authority/decision_contract)
ANTES do teste de isolamento rodar, poluindo o processo e causando falha ORDEM-DEPENDENTE que não
tem relação com o módulo sob teste.

Técnica (mesma dos R1/R2/R3 do endurecimento de isolamento): snapshot de `sys.modules` →
purga os módulos do caminho de decisão deixados por terceiros → (opcional) re-importa do zero o(s)
módulo(s) sob teste, para PROVOCAR qualquer import tardio do caminho de decisão, se existir →
o teste assevera → restaura o snapshot (não perturba os demais testes). Assim a aferição mede o
grafo de import do PRÓPRIO módulo 2.x, não o ambiente herdado.
"""
import contextlib
import importlib
import sys

DECISION_PATH = ("preflop_advisor", "postflop_advisor", "commit_authority", "decision_contract")


@contextlib.contextmanager
def purged_decision_path(*reimport):
    """Context manager: purga o caminho de decisão do sys.modules (guardando snapshot), re-importa
    do zero cada módulo em `reimport` (grafo de import do módulo sob teste) e restaura no fim."""
    snapshot = dict(sys.modules)
    try:
        for m in DECISION_PATH:
            sys.modules.pop(m, None)
        for m in reimport:
            sys.modules.pop(m, None)
            importlib.import_module(m)
        yield
    finally:
        sys.modules.clear()
        sys.modules.update(snapshot)


def assert_shadow_isolated(testcase, *reimport, modules=DECISION_PATH):
    """Re-importa `reimport` do zero com o caminho de decisão purgado e assevera que nenhum módulo
    de `modules` reaparece em sys.modules. Robusto à ordem; restaura o ambiente no fim."""
    label = reimport[0] if reimport else "2.x"
    with purged_decision_path(*reimport):
        for m in modules:
            testcase.assertNotIn(m, sys.modules, f"{label} puxou {m} (viola a sombra)")
