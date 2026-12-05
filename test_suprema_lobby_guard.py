"""Guarda anti-lobby (bug 29/11, 2 contas): valida nos PIXELS REAIS das 2 janelas capturadas ao vivo.
lobby_aberto.png = Suprema com o LOBBY ocupando a janela (mesa espremida à direita) -> ABSTER.
mesa_limpa.png   = Suprema com a MESA preenchendo a janela -> seguro clicar."""
import os

import numpy as np
from PIL import Image

import suprema_lobby_guard as G

FIX = os.path.join(os.path.dirname(__file__), 'research', 'suprema_cocos', 'fixtures', 'lobby_guard_2911')


def _rgb(name):
    return np.asarray(Image.open(os.path.join(FIX, name)).convert('RGB'))


def test_lobby_aberto_abstem():
    rgb = _rgb('lobby_aberto.png')
    cov, felt, cx = G.felt_coverage(rgb)
    assert cov < 0.30, cov                      # pouco feltro em colunas (mesa espremida)
    assert G.is_clean_table(rgb) is False       # <<< NÃO clica (cairia no lobby/chat)


def test_mesa_limpa_libera_clique():
    rgb = _rgb('mesa_limpa.png')
    cov, felt, cx = G.felt_coverage(rgb)
    assert cov > 0.60, cov                       # feltro cobre a janela
    assert G.is_clean_table(rgb) is True         # mesa cheia -> seguro clicar


def test_separacao_tem_margem():
    """O limiar (0.40) fica confortavelmente ENTRE os dois casos reais (0.13 vs 0.92)."""
    lob, _, _ = G.felt_coverage(_rgb('lobby_aberto.png'))
    cln, _, _ = G.felt_coverage(_rgb('mesa_limpa.png'))
    assert lob < G.MIN_COVERAGE < cln


def test_fail_open_sem_imagem():
    """Se não consegue capturar/medir -> FAIL-OPEN (True): a guarda não congela o bot."""
    assert G.window_is_clean_table(0, _grab=lambda *a: (_ for _ in ()).throw(RuntimeError('x'))) is True


def test_window_wrapper_usa_rect_e_grab_injetados():
    rgb = _rgb('mesa_limpa.png')
    h, w = rgb.shape[:2]

    class _Img:
        def convert(self, _m):
            return self

        def __array__(self, dtype=None):
            return rgb if dtype is None else rgb.astype(dtype)
    assert G.window_is_clean_table(1, _rect=(0, 0, w, h), _grab=lambda *a: _Img()) is True
