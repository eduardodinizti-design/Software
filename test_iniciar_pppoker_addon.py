"""O-1 / G-C8 — testes de SPAWN do launcher PPPoker: repasse do --addon ao agente.

OFFLINE: sem abrir processo, sem janela, sem Frida. Monkeypatch isola o spawn:
  - _pppoker_pid_hwnd -> (pid, hwnd) fake (senão main() aborta por falta de janela);
  - _kill_stale_ppp_stacks -> no-op (não varre processos reais);
  - subprocess.Popen -> FakeProc que REGISTRA o cmd (sem abrir nada);
  - time.sleep -> no-op (emitter_wait + laço de vida do agente).

O cmd do AGENTE é o 2º Popen (o 1º é o EMITTER). Cobre a SPEC O-1:
T1 default ON armado / T2 default ON DRY / T3 --no-addon remove / T4 env remove /
T5 gating não burlado (launcher nunca injeta --armar nem valor novo por causa do add-on).
"""
from __future__ import annotations

import os

import pytest

import iniciar_pppoker as L


class FakeProc:
    """Processo falso: nasce 'morto' (poll()=0) p/ o laço `while agent.poll() is None` não girar."""
    def __init__(self, cmd):
        self.cmd = cmd

    def poll(self):
        return 0

    def send_signal(self, _sig):
        pass

    def wait(self, timeout=None):
        return 0

    def terminate(self):
        pass


def _run_main(monkeypatch, argv):
    """Roda iniciar_pppoker.main(argv) com o spawn isolado; devolve o cmd do AGENTE repassado."""
    criados = []

    def fake_popen(cmd, *a, **k):
        criados.append(list(cmd))
        return FakeProc(cmd)

    monkeypatch.setattr(L, "_pppoker_pid_hwnd", lambda: (1234, 5678))
    monkeypatch.setattr(L, "_kill_stale_ppp_stacks", lambda *a, **k: 0)
    monkeypatch.setattr(L.subprocess, "Popen", fake_popen)
    monkeypatch.setattr(L.time, "sleep", lambda *a, **k: None)

    rc = L.main(argv)
    assert rc == 0, rc
    # 1º Popen = EMITTER; 2º = AGENTE (identificado pelo script do agente no cmd).
    agentes = [c for c in criados if any("pppoker_agente.py" in str(x) for x in c)]
    assert len(agentes) == 1, criados
    return agentes[0]


def test_t1_default_on_armado(monkeypatch):
    """T1 — default LIGADO (armado): o cmd do agente leva --addon (+ --armar/--sizing)."""
    cmd = _run_main(monkeypatch, ["--armar", "--sizing"])
    assert "--addon" in cmd
    assert "--armar" in cmd
    assert "--sizing" in cmd


def test_t2_default_on_dry(monkeypatch):
    """T2 — default LIGADO (DRY): --addon é repassado MESMO sem --armar (gating fica no agente)."""
    cmd = _run_main(monkeypatch, [])
    assert "--addon" in cmd
    assert "--armar" not in cmd
    assert "--sizing" not in cmd


def test_t3_desligavel_por_flag(monkeypatch):
    """T3 — --no-addon remove o repasse de --addon."""
    cmd = _run_main(monkeypatch, ["--armar", "--no-addon"])
    assert "--addon" not in cmd
    assert "--armar" in cmd


def test_t4_desligavel_por_env(monkeypatch):
    """T4 — env NVT_PPP_NO_ADDON=1 remove o repasse de --addon."""
    monkeypatch.setenv("NVT_PPP_NO_ADDON", "1")
    cmd = _run_main(monkeypatch, ["--armar"])
    assert "--addon" not in cmd
    assert "--armar" in cmd


def test_t5_gating_nao_burlado(monkeypatch):
    """T5 — o launcher NÃO burla o gating por causa do add-on:
      - não injeta --armar quando o usuário não armou (DRY segue DRY);
      - não passa --addon-max-cost nem qualquer valor novo (agente usa seu default);
      - desligar por flag OU por env são equivalentes.
    """
    # DRY: --addon presente, mas --armar continua AUSENTE (quem arma o vigia é o agente).
    cmd_dry = _run_main(monkeypatch, [])
    assert "--addon" in cmd_dry and "--armar" not in cmd_dry
    # launcher não inventa valor: nenhum --addon-max-cost no repasse.
    assert "--addon-max-cost" not in cmd_dry
    # flag e env desligam igual (ambos sem --addon).
    cmd_flag = _run_main(monkeypatch, ["--no-addon"])
    monkeypatch.setenv("NVT_PPP_NO_ADDON", "1")
    cmd_env = _run_main(monkeypatch, [])
    assert "--addon" not in cmd_flag
    assert "--addon" not in cmd_env
