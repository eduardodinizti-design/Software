"""Testes OFFLINE do vigia unificado de re-entrada (reentry_watcher) SEM Suprema viva: detectores de
imagem e executores de clique MOCKADOS. Valida: DRY NÃO clica (só loga 'faria'), ARMADO clica (1x,
deduplicado), control PAUSADO vence armed, e o roteamento REBUY/ADD-ON p/ o executor certo."""
import reentry_watcher as W
import reentry_policy as P
import suprema_rebuy as RB
import suprema_addon as ADD
from bot_control import BotControl


class _Stepper:
    """stop que deixa rodar exatamente `n` ticks do laço (is_set no topo, wait no rodapé)."""
    def __init__(self, n):
        self.left = n

    def is_set(self):
        return self.left <= 0

    def wait(self, _t):
        self.left -= 1
        return self.left <= 0


class _C:                      # suprema_click dummy (os executores estão mockados -> não é usado)
    def frac_to_screen(self, *a, **k):
        return (0, 0)

    def _click_sendinput(self, *a, **k):
        pass


def _patch(monkeypatch, *, rebuy=None, addon=None):
    """Mocka a PERCEPÇÃO (find_rebuy/detect_addon) e os EXECUTORES (click_recompra/confirm_addon_click),
    devolvendo a lista de cliques executados."""
    monkeypatch.setattr(RB, "find_rebuy", lambda frame: rebuy)
    # o watcher detecta add-on por-TILE (detect_addon_tiles): devolve LISTA de mesas com oferta.
    monkeypatch.setattr(ADD, "detect_addon_tiles",
                        lambda frame: ([dict(addon, col=0, n_cols=1)]
                                       if addon and addon.get("detected") else []))
    clicks = []
    monkeypatch.setattr(RB, "click_recompra",
                        lambda hwnd, C, det, **k: (clicks.append(("REBUY", k.get("armed"))) or True))
    monkeypatch.setattr(ADD, "confirm_addon_click",
                        lambda hwnd, C, det, **k: (clicks.append(("ADDON", k.get("armed"))) or True))
    return clicks


def _run(monkeypatch, *, n=1, armed=False, control=None, state_fn=None, rebuy=None, addon=None):
    clicks = _patch(monkeypatch, rebuy=rebuy, addon=addon)
    logs = []
    W.watch_suprema_reentry(0x1, _C(), armed=armed, control=control, seconds=0.0, poll_s=0.0,
                            state_fn=state_fn, stop=_Stepper(n), grab=lambda: "FRAME",
                            log=logs.append, clock=lambda: 0.0)
    return clicks, logs


# ---- detecção p/ os mocks ----
_REBUY_DET = {"recompra": (0.8, 0.57), "double": (0.8, 0.63), "sair": (0.5, 0.77)}
_ADDON_DET = {"detected": True, "clickable": True, "clipped": False, "confirm": (0.9, 0.9)}


def test_build_estado_marca_ofertas(monkeypatch):
    monkeypatch.setattr(RB, "find_rebuy", lambda f: _REBUY_DET)
    monkeypatch.setattr(ADD, "detect_addon_tiles", lambda f: [dict(_ADDON_DET, col=0, n_cols=1)])
    estado, rb, ad = W.build_suprema_estado("FRAME")
    assert estado["rebuy"]["present"] is True and estado["addon"]["present"] is True
    assert ad.get("col") == 0 and ad.get("n_cols") == 1   # carrega a coluna p/ o clique no tile certo


def test_build_estado_propaga_campos_f36c(monkeypatch):
    """F36-contrato: room/addons_count/addon_break vindos do state_fn entram no estado (p/ o claim
    do add-on da F36 chavear POR TORNEIO/janela e POR CONTAGEM)."""
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    monkeypatch.setattr(ADD, "detect_addon_tiles", lambda f: [dict(_ADDON_DET, col=0, n_cols=1)])
    extra = {"stack_bb": 12.0, "tournament_id": "20261218", "format": "pko",
             "room": "mesa#3", "addons_count": 2, "addon_break": True}
    estado, _rb, _ad = W.build_suprema_estado("FRAME", state_fn=lambda: extra)
    assert estado["room"] == "mesa#3"
    assert estado["addons_count"] == 2
    assert estado["addon_break"] is True
    # addon_break=False (fora do intervalo) também propaga — é bool, não "ausência"
    estado2, _, _ = W.build_suprema_estado("FRAME", state_fn=lambda: {"addon_break": False})
    assert estado2["addon_break"] is False


def test_build_estado_tolera_ausencia_campos_f36c(monkeypatch):
    """F36-contrato best-effort: sem os campos (state_fn mínimo, {} ou None) o estado NÃO ganha as
    chaves novas e NÃO quebra — contrato 'só entra se vier'."""
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    monkeypatch.setattr(ADD, "detect_addon_tiles", lambda f: [])
    for sf in (lambda: {"stack_bb": 30.0}, lambda: {}, lambda: None):
        estado, _rb, _ad = W.build_suprema_estado("FRAME", state_fn=sf)
        assert "room" not in estado
        assert "addons_count" not in estado
        assert "addon_break" not in estado
    # sem state_fn algum: idem (comportamento "recompra simples")
    estado3, _, _ = W.build_suprema_estado("FRAME")
    assert "room" not in estado3 and "addons_count" not in estado3 and "addon_break" not in estado3


def test_dry_addon_nao_clica_so_loga(monkeypatch):
    clicks, logs = _run(monkeypatch, armed=False, addon=_ADDON_DET)
    assert clicks == []                                   # DRY: NÃO clica
    assert any("faria ADDON" in m for m in logs)          # mas loga o que faria


def test_armed_addon_clica_uma_vez(monkeypatch):
    clicks, _ = _run(monkeypatch, n=3, armed=True, addon=_ADDON_DET)
    assert clicks == [("ADDON", True)]                    # clicou 1x e DEDUPLICOU (oferta presente)


def test_armed_rebuy_bust_clica(monkeypatch):
    clicks, _ = _run(monkeypatch, armed=True, rebuy=_REBUY_DET,
                     state_fn=lambda: {"busted": True})
    assert clicks == [("REBUY", True)]


def test_rebuy_stack_alto_nao_clica(monkeypatch):
    """Gate de stack: stack alto (vivo) -> política PULA -> nenhum clique mesmo armado."""
    clicks, logs = _run(monkeypatch, armed=True, rebuy=_REBUY_DET,
                        state_fn=lambda: {"stack_bb": 90.0})
    assert clicks == []


def test_control_pausado_vence_armed(monkeypatch):
    ctrl = BotControl()                                   # default PAUSED
    clicks, logs = _run(monkeypatch, armed=True, control=ctrl, addon=_ADDON_DET)
    assert clicks == [] and any("faria ADDON" in m for m in logs)


def test_control_running_clica(monkeypatch):
    ctrl = BotControl()
    ctrl.resume()                                         # RUNNING
    clicks, _ = _run(monkeypatch, armed=False, control=ctrl, addon=_ADDON_DET)
    assert clicks == [("ADDON", True)]


def test_nada_ofertado_nao_clica(monkeypatch):
    clicks, _ = _run(monkeypatch, armed=True, rebuy=None, addon={"detected": False})
    assert clicks == []


# ---- captura VAZIA / janela minimizada: NÃO estoura, NÃO spamma (bug do c1: !_src.empty em loop) ----
def _run_grab(monkeypatch, grab, *, n=5, armed=True, control=None, addon=None, rebuy=None):
    clicks = _patch(monkeypatch, rebuy=rebuy, addon=addon)
    logs = []
    W.watch_suprema_reentry(0x1, _C(), armed=armed, control=control, seconds=0.0, poll_s=0.0,
                            stop=_Stepper(n), grab=grab, log=logs.append, clock=lambda: 0.0)
    return clicks, logs


def test_grab_none_nao_estoura_e_loga_uma_vez(monkeypatch):
    """Janela minimizada/fora da tela -> grab devolve None: pula, não clica, e loga 1x (não spamma)."""
    clicks, logs = _run_grab(monkeypatch, grab=lambda: None, n=5, addon=_ADDON_DET)
    assert clicks == []
    assert len([m for m in logs if "sem captura" in m]) == 1


def test_grab_excecao_tratada_sem_crash_e_sem_spam(monkeypatch):
    """Se a captura AINDA estourar (ex.: cvtColor !_src.empty), vira 'sem frame' — não derruba, loga 1x."""
    def boom():
        raise RuntimeError("OpenCV !_src.empty() in cvtColor")
    clicks, logs = _run_grab(monkeypatch, grab=boom, n=5, addon=_ADDON_DET)
    assert clicks == []
    assert len([m for m in logs if "sem captura" in m]) == 1


def test_grab_recupera_loga_retomada_e_volta_a_detectar(monkeypatch):
    """Janela volta: loga retomada 1x e a detecção/ clique retomam (dedup de oferta mantido)."""
    seq = iter([None, None, "FRAME", "FRAME"])
    clicks, logs = _run_grab(monkeypatch, grab=lambda: next(seq), n=4, addon=_ADDON_DET)
    assert len([m for m in logs if "sem captura" in m]) == 1
    assert len([m for m in logs if "retomada" in m]) == 1
    assert clicks == [("ADDON", True)]


if __name__ == "__main__":
    print("rode via pytest (usa a fixture monkeypatch)")
