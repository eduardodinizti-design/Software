"""Regressão do scan de add-on POR-TILE (suprema_addon.detect_addon_tiles).

Bug: detect_addon só varre os 26% direitos do frame INTEIRO -> com 3/4 mesas tiladas só
enxerga o add-on da mesa mais à direita. detect_addon_tiles recorta cada tile e roda o
detect_addon existente em cada um, deduzindo o nº de colunas do próprio frame. Aqui mockamos
detect_addon (que tem teste próprio p/ OCR/botão) e validamos só a lógica de TILING/dispatch."""
import numpy as np
import suprema_addon as sa

ASPECT = 0.5625


def _frame(n, h=1312):
    w = int(round(n * h * ASPECT))              # janela = n retratos 9:16 lado a lado
    return np.zeros((h, w, 3), dtype=np.uint8)


def test_uma_mesa_delega_ao_detect_addon(monkeypatch):
    monkeypatch.setattr(sa, "detect_addon", lambda fr: {"detected": True, "confirm": (0.8, 0.9)})
    res = sa.detect_addon_tiles(_frame(1))
    assert len(res) == 1 and res[0]["col"] == 0 and res[0]["n_cols"] == 1


def test_conta_colunas_pelo_frame(monkeypatch):
    monkeypatch.setattr(sa, "detect_addon", lambda fr: {"detected": True, "confirm": (0.8, 0.9)})
    assert [d["col"] for d in sa.detect_addon_tiles(_frame(4))] == [0, 1, 2, 3]
    assert [d["col"] for d in sa.detect_addon_tiles(_frame(2))] == [0, 1]
    assert all(d["n_cols"] == 4 for d in sa.detect_addon_tiles(_frame(4)))


def test_detecta_a_coluna_certa_e_nao_a_direita(monkeypatch):
    # pinta SÓ o tile do meio (col 1) e confirma que detect_addon_tiles acha ele (não a última).
    n, h = 3, 1312
    fr = _frame(n, h)
    w = fr.shape[1]
    cell = w / n
    tw = min(int(round(cell)), int(round(h * ASPECT)))
    target = 1
    tx = int(round(target * cell + (cell - tw) / 2.0))
    fr[:, tx:tx + tw] = 255
    monkeypatch.setattr(sa, "detect_addon",
                        lambda f: {"detected": bool(f.size and f.max() > 0), "confirm": (0.5, 0.5)})
    res = sa.detect_addon_tiles(fr)
    assert [d["col"] for d in res] == [1]       # achou o do MEIO, não só a mesa da direita


def test_multiplas_mesas_com_oferta(monkeypatch):
    monkeypatch.setattr(sa, "detect_addon", lambda f: {"detected": True, "confirm": (0.8, 0.9)})
    res = sa.detect_addon_tiles(_frame(3))
    assert len(res) == 3 and [d["col"] for d in res] == [0, 1, 2]


def test_nenhuma_oferta_lista_vazia(monkeypatch):
    monkeypatch.setattr(sa, "detect_addon", lambda f: {"detected": False, "confirm": None})
    assert sa.detect_addon_tiles(_frame(3)) == []
    assert sa.detect_addon_tiles(_frame(1)) == []


def test_confirm_relativo_ao_tile_preservado(monkeypatch):
    # a fração 'confirm' volta como o detect_addon a deu (relativa ao TILE), p/ frac_to_screen_room.
    monkeypatch.setattr(sa, "detect_addon", lambda f: {"detected": True, "confirm": (0.81, 0.95)})
    res = sa.detect_addon_tiles(_frame(2))
    assert all(d["confirm"] == (0.81, 0.95) for d in res)
