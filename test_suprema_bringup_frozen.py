"""TESTE DE SUBIDA FROZEN — PASSO 1 (T1), prova de CAPTURA de S1/S2 do laudo 8c87740
(docs/laudo_suprema_1512/AUDITORIA_PONTA_A_PONTA_SUPREMA_2026-12-15.md).

Incidente (c): no .exe, a limpeza de órfãos NÃO enxerga o agente FROZEN (processo real
`Henrique.exe suprema-agente`, não `python.exe ... suprema_agente.py`), então o agente ARMADO
anterior sobrevive e segue dono do mutex; e `nvtbot_main.main()` chama `suprema_agente.main()` SEM
try/except, então um `ClientBusy`->`RuntimeError('RECUSADO:')` legítimo vira crash fatal do
entrypoint PyInstaller ('Failed to execute script nvtbot_main').

CRITÉRIO INVERTIDO: estes testes DEVEM REPROVAR hoje (prova da captura); o conserto é o Passo 4.
"""
from __future__ import annotations

import sys

import pytest


def test_bringup_frozen_should_kill_agent_reconhece_exe():
    """S2: `_should_kill_agent` tem de reconhecer um agente FROZEN órfão (sessão anterior:
    pai diferente, cohort diferente) e mandar MATAR. Hoje exige name=='python.exe'
    (suprema_agente.py:519) -> devolve False p/ Henrique.exe -> o dono ARMADO sobrevive. REPROVA."""
    from suprema_agente import _should_kill_agent
    frozen_orphan = _should_kill_agent(
        pid=20308,
        name="Henrique.exe",
        cmdline=[r"C:\\Meus Projetos\\Aplicativos\\_repo_software\\dist\\Henrique\\Henrique.exe",
                 "suprema-agente", "--base", r"C:\\...\\live", "--armed"],
        ppid=111,            # pai diferente do launcher atual
        cohort=None,         # sessão anterior, sem cohort comum
        me=1000, pp=1001, my_cohort=None)
    assert frozen_orphan is True, (
        "S2: _should_kill_agent NÃO reconhece o agente FROZEN órfão (Henrique.exe suprema-agente) "
        "-> a limpeza de rotina (suprema_agente.py:519,547) é cega ao build .exe; o agente ARMADO "
        "anterior sobrevive e mantém o mutex do hook. (A limpeza do Wizard tem o mesmo furo: "
        "iniciar_suprema.py:178 casa 'suprema_agente' underscore, não 'suprema-agente' hífen.)")


def test_bringup_recusado_vira_saida_limpa(monkeypatch):
    """S1: um `RuntimeError('RECUSADO: ...')` legítimo (lock de hook já dono) ao subir o agente tem
    de virar SAÍDA LIMPA (sem exceção não tratada no entrypoint). Hoje nvtbot_main.main()
    (nvtbot_main.py:55-57) chama suprema_agente.main() SEM try/except -> a exceção estoura
    ('Failed to execute script'). REPROVA."""
    import nvtbot_main
    import suprema_agente

    def _raise_recusado():
        raise RuntimeError("RECUSADO: cliente 'supremapoker_exe' já tem um hook ativo "
                           "(dono: pid=20308 owner=Henrique.exe ts=2026-12-15 22:00:22)")

    monkeypatch.setattr(suprema_agente, "main", _raise_recusado, raising=True)
    monkeypatch.setattr(sys, "argv", ["Henrique.exe", "suprema-agente", "--armed"])

    raised = None
    try:
        nvtbot_main.main()
    except SystemExit:
        pass                      # saída limpa aceitável
    except Exception as e:        # qualquer outra exceção = entrypoint estourou
        raised = e
    assert raised is None, (
        "S1: RECUSADO legítimo estourou o entrypoint (%r) em vez de sair limpo -- "
        "nvtbot_main.py:55-57 chama suprema_agente.main() sem handler de RECUSADO "
        "(o handler existe nos worktrees :109-111, não na raiz)." % raised)
