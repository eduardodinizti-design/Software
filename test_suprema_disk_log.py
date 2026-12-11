"""Teste do LOG EM DISCO (TEE) do suprema_agente — instrumentação da VEZ PERDIDA (11/12).

Prova que _install_disk_log grava logs/suprema_agente_<data>.log, redireciona stdout/stderr (TEE)
e espelha o stream original; e que SÓ IMPORTAR o módulo NÃO instala o TEE (sem efeito em testes).
Antes desta instrumentação, o rastro do agente da Suprema (think/visão/turn-lock/exec, 'vez caiu',
ABORTA) só ia pro console que o .exe windowed engole -> vez perdida não era diagnosticável.
"""
from __future__ import annotations

import datetime
import io
import sys

import suprema_agente as SA


def test_import_nao_instala_tee():
    """Só importar o módulo NÃO pode ter trocado stdout por _TeeStdout — instalação é no main()."""
    assert not isinstance(sys.stdout, SA._TeeStdout)
    assert callable(SA._install_disk_log)


def test_install_disk_log_grava_e_redireciona(tmp_path, monkeypatch):
    monkeypatch.setattr(SA, "_HERE", str(tmp_path))
    orig_out, orig_err = sys.stdout, sys.stderr
    try:
        SA._install_disk_log()
        assert isinstance(sys.stdout, SA._TeeStdout)
        assert isinstance(sys.stderr, SA._TeeStdout)
        print("LINHA_DE_TESTE_123", flush=True)
    finally:
        sys.stdout, sys.stderr = orig_out, orig_err
    log = tmp_path / "logs" / ("suprema_agente_%s.log" % datetime.date.today().isoformat())
    assert log.exists(), "log em disco não foi criado"
    txt = log.read_text(encoding="utf-8", errors="replace")
    assert "log em disco aberto" in txt
    assert "LINHA_DE_TESTE_123" in txt


def test_tee_espelha_stream_original(tmp_path, monkeypatch):
    """O TEE ESPELHA: escreve no stream original E no arquivo (não engole o console)."""
    monkeypatch.setattr(SA, "_HERE", str(tmp_path))
    fake = io.StringIO()
    orig_out, orig_err = sys.stdout, sys.stderr
    try:
        sys.stdout = fake              # stream "original" capturável
        SA._install_disk_log()         # TEE envolve o fake
        print("ESPELHO_OK", flush=True)
    finally:
        sys.stdout, sys.stderr = orig_out, orig_err
    assert "ESPELHO_OK" in fake.getvalue()  # chegou no stream original (não só no arquivo)
    log = tmp_path / "logs" / ("suprema_agente_%s.log" % datetime.date.today().isoformat())
    assert "ESPELHO_OK" in log.read_text(encoding="utf-8", errors="replace")  # e no arquivo
