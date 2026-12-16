"""conftest RAIZ — higiene de ESTADO GLOBAL entre testes (defeito T2 do laudo
docs/laudo_suprema_1512/AUDITORIA_PONTA_A_PONTA_SUPREMA_2026-12-15.md).

Problema nomeado na auditoria: test_suprema_agente.py monkeypatcha os GLOBAIS de módulo
`suprema_click.execute` e `suprema_click._click_sendinput` (e `time.sleep`); a mitigação era um
band-aid POR-ARQUIVO (fixture local) cuja própria docstring admite que, "sem restaurar, o mock
VAZA p/ outros arquivos e quebra o default SendInput". Qualquer teste que troque esses globais SEM
restaurar contamina os arquivos seguintes -> verde/vermelho ORDEM-DEPENDENTE (flakiness de lote).

Esta fixture autouse CENTRALIZA a restauração: fotografa os globais de clique mais sensíveis e
`time.sleep` ANTES de cada teste e os devolve DEPOIS, haja o que houver. É aditiva e defensiva —
não altera produção; só garante que o estado global volte ao original entre testes. Singletons
adicionais (screen_count, click_arbiter, duo_partner registry, logs/) podem ser isolados aqui no
futuro; este passo cobre o vazamento NOMEADO (suprema_click + time.sleep)."""
import time

import pytest


@pytest.fixture(autouse=True)
def _isolate_global_click_state():
    _sc = None
    saved = {}
    try:
        import suprema_click as _sc
        for _name in ("execute", "_click_sendinput"):
            if hasattr(_sc, _name):
                saved[_name] = getattr(_sc, _name)
    except Exception:
        _sc = None
    _saved_sleep = time.sleep
    try:
        yield
    finally:
        if _sc is not None:
            for _name, _val in saved.items():
                try:
                    setattr(_sc, _name, _val)
                except Exception:
                    pass
        try:
            time.sleep = _saved_sleep
        except Exception:
            pass
