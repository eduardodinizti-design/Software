"""PASSO 6 — C1: TODO clique dos vigias (anti-sit-out e bust) passa pelo MESMO árbitro de cursor
(click_lock), nenhum caminho de clique fora dele.

Defeito do inventário (laudo 8c87740): sit-out (suprema_sitout.py) e bust (suprema_bust.py) clicavam
DIRETO (C._click_sendinput), fora do click_lock que serializa o cursor entre Suprema e PPPoker -> em
duo/multi os dois processos colidiam no mesmo cursor físico. Agora os dois passam pelo árbitro e, se o
cursor estiver ocupado (ClickBusy), PULAM (não forçam).
"""
import contextlib
import sys

sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")

import suprema_sitout as SO
import suprema_bust as B


class _Ctrl:
    def __init__(self, a):
        self._a = a

    def execution_allowed(self):
        return self._a


class _Stop:
    def __init__(self, n):
        self.n = n

    def is_set(self):
        self.n -= 1
        return self.n < 0

    def wait(self, _t):
        return False


def _rec_lock_factory(events):
    @contextlib.contextmanager
    def _rec_lock(*a, **k):
        events.append("enter")
        try:
            yield
        finally:
            events.append("exit")
    return _rec_lock


@contextlib.contextmanager
def _busy_lock(*a, **k):
    raise SO.ClickBusy("cursor ocupado por outra plataforma (teste)")
    yield  # pragma: no cover


def _patch_screen(monkeypatch, mod):
    import suprema_click as C
    import PIL.ImageGrab as IG
    monkeypatch.setattr(C, "columns_from_window", lambda h: 1)
    monkeypatch.setattr(C, "table_rect_for_room", lambda h, i, n: (0, 0, 80, 100))
    monkeypatch.setattr(C, "frac_to_screen_room", lambda h, fx, fy, i, n: (100, 200))
    monkeypatch.setattr(IG, "grab", lambda **k: None)


# ───────────────────────── anti-sit-out ─────────────────────────
def test_c1_sitout_clica_DENTRO_do_arbitro(monkeypatch):
    _patch_screen(monkeypatch, SO)
    events = []
    monkeypatch.setattr(SO, "click_lock", _rec_lock_factory(events))
    SO.sitout_watch(hwnd=1, control=_Ctrl(True), stop=_Stop(1), period=0, cooldown=0,
                    click=lambda x, y: events.append("click"), detect=lambda t: True)
    assert events == ["enter", "click", "exit"], events   # o clique ocorreu DENTRO do lock do cursor


def test_c1_sitout_pula_quando_cursor_ocupado(monkeypatch):
    _patch_screen(monkeypatch, SO)
    monkeypatch.setattr(SO, "click_lock", _busy_lock)
    clicks = []
    SO.sitout_watch(hwnd=1, control=_Ctrl(True), stop=_Stop(1), period=0, cooldown=0,
                    click=lambda x, y: clicks.append((x, y)), detect=lambda t: True)
    assert clicks == []                                   # cursor ocupado -> PULA (não força o clique)


# ───────────────────────── bust (SAIR) ─────────────────────────
def test_c1_bust_clica_DENTRO_do_arbitro(monkeypatch):
    _patch_screen(monkeypatch, B)
    events = []
    monkeypatch.setattr(B, "click_lock", _rec_lock_factory(events))
    B.bust_watch(hwnd=1, control=_Ctrl(True), stop=_Stop(1), period=0, cooldown=0,
                 click=lambda x, y: events.append("click"), detect=lambda t: (10, 20))
    assert events == ["enter", "click", "exit"], events


def test_c1_bust_pula_quando_cursor_ocupado_mas_registra(monkeypatch):
    _patch_screen(monkeypatch, B)
    monkeypatch.setattr(B, "click_lock", _busy_lock)
    clicks, registered = [], []
    B.bust_watch(hwnd=1, control=_Ctrl(True), stop=_Stop(1), period=0, cooldown=0,
                 click=lambda x, y: clicks.append((x, y)), detect=lambda t: (10, 20),
                 on_bust=lambda **k: registered.append(k))
    assert clicks == []                                   # SAIR não forçado (cursor ocupado)
    assert len(registered) == 1                           # mas o bust FOI registrado (evento aconteceu)


if __name__ == "__main__":
    import pytest
    sys.exit(pytest.main([__file__, "-q"]))
