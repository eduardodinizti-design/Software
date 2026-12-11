"""Testes do OBSERVADOR DRY do X-Poker (fiação offline, 11/12).

Provam a cadeia estado->cérebro COMPARTILHADO->decisão->LOG, que o laço para limpo (stop-file /
seconds), que --armar é RECUSADO (nenhum clique nesta etapa) e que o rótulo do log é X-Poker.
Nada aqui clica, arma ou captura ao vivo — por construção o módulo não tem caminho de execução.
"""
from __future__ import annotations

import os

import pytest

import xpoker_agente as XA


# --------------------------------------------------------------------------- unidades sem cérebro
def test_estado_ausente_nao_quebra():
    """Arquivo ausente -> [] + log claro, sem tocar no advisor (DRY tolerante)."""
    linhas = []
    out = XA.observe_once("nao_existe_zzz.json", advisor=None, log=linhas.append)
    assert out == []
    assert any("estado ausente" in s for s in linhas)


def test_run_live_para_por_seconds():
    """O laço encerra por `seconds` com relógio injetado (determinístico)."""
    ticks = iter([0.0, 0.0, 10.0])  # t0, checagem, >= seconds
    chamadas = {"n": 0}

    def _obs(path, adv, **kw):
        chamadas["n"] += 1
        return []

    orig = XA.observe_once
    XA.observe_once = _obs
    try:
        XA.run_live("x.json", advisor=None, interval=0, seconds=5,
                    clock=lambda: next(ticks), sleep=lambda s: None, log=lambda *a: None)
    finally:
        XA.observe_once = orig
    assert chamadas["n"] >= 1


def test_run_live_para_por_stop_file():
    """should_stop()->True encerra o laço na 1ª passada (parada limpa do painel)."""
    chamadas = {"n": 0}

    def _obs(path, adv, **kw):
        chamadas["n"] += 1
        return []

    orig = XA.observe_once
    XA.observe_once = _obs
    try:
        XA.run_live("x.json", advisor=None, interval=0, should_stop=lambda: True,
                    clock=lambda: 0.0, sleep=lambda s: None, log=lambda *a: None)
    finally:
        XA.observe_once = orig
    assert chamadas["n"] == 1


def test_xpoker_line_tem_rotulo_xpoker():
    """O log do observador sai rotulado como X-Poker, não PPP."""
    d = dict(table="m1", pos="BTN", hero=["Ah", "Kd"], board=[], pot_bb=1.5,
             to_call_bb=1.0, status="OK", recommended="call", size=None, reason="teste")
    linha = XA._xpoker_line(d)
    assert linha.startswith("[XPoker")
    assert "[PPP" not in linha


def test_armar_recusado_sem_clique(monkeypatch, capsys):
    """--armar é ACEITO pelo parser mas RECUSADO em runtime: loga IGNORADO e segue DRY.
    Sem fonte de estado -> 'nada a observar'. Nenhum caminho de clique existe no módulo."""
    monkeypatch.setattr(XA, "_install_disk_log", lambda *a, **k: None)
    monkeypatch.setattr(XA, "_load_advisor", lambda: None)
    XA.main(["--armar"])
    out = capsys.readouterr().out
    assert "IGNORADO" in out
    assert "nada a observar" in out


def test_modulo_nao_tem_caminho_de_clique():
    """Garante que o observador não importa/chama execução (click/press/plan_sized_click/SendInput)."""
    import inspect
    src = inspect.getsource(XA)
    for proibido in ("plan_sized_click", "SendInput", "pyautogui", "click(", ".press("):
        assert proibido not in src, "observador DRY não pode conter %r" % proibido


# --------------------------------------------------------------------------- integração c/ cérebro
def test_decide_sobre_estado_real_com_cerebro():
    """PROVA da fiação: observar uma captura REAL (estado_mesa.json) pelo cérebro COMPARTILHADO
    devolve decisões com status, e o log sai rotulado X-Poker. Pula se o stack não carregar."""
    try:
        import pppoker_replay as PR
        advisor = XA._load_advisor()
    except Exception as e:  # ambiente de teste sem ranges/advisor
        pytest.skip("advisor/cérebro indisponível: %s" % e)
    cap = PR.DEFAULT_CAPTURE
    if not os.path.exists(cap):
        pytest.skip("captura de exemplo ausente: %s" % cap)
    linhas = []
    out = XA.observe_once(cap, advisor, log=linhas.append)
    assert len(out) >= 1, "nenhuma mesa decidida na captura de exemplo"
    assert all("status" in d for d in out)
    assert all(l.startswith("[XPoker") for l in linhas)
