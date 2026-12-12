"""Galeria de prêmios (Eduardo 29/11): salva o print da tela de CLASSIFICAÇÃO numa pasta durável, com
cooldown anti-duplicata. Valida no pixel REAL da premiação capturada ao vivo."""
import os

import numpy as np
from PIL import Image

import suprema_galeria as G
import suprema_bust as SB

FIX = os.path.join(os.path.dirname(__file__), 'research', 'suprema_cocos', 'fixtures', 'premio_2911',
                   'classificacao.png')


def test_deteccao_classificacao_no_pixel_real():
    """A detecção que dispara o hook (_is_classificacao) acerta na tela real de premiação."""
    rgb = np.asarray(Image.open(FIX).convert('RGB'))
    assert SB._is_classificacao(rgb) is True


def test_salva_print_e_respeita_cooldown(tmp_path):
    rgb = np.asarray(Image.open(FIX).convert('RGB'))
    h, w = rgb.shape[:2]
    grab = lambda l, t, ww, hh: Image.fromarray(rgb)       # captura injetada = a premiação real
    base = str(tmp_path)

    p1 = G.save_prize_shot(base, _rect=(0, 0, w, h), _grab=grab, now=1000.0)
    assert p1 and os.path.exists(p1)
    assert os.path.dirname(p1).endswith(os.path.join(base, 'premios').split(base)[-1].lstrip(os.sep)) \
        or p1.endswith('.png')
    assert os.path.getsize(p1) > 1000                      # salvou uma imagem de verdade

    # DENTRO do cooldown: NÃO salva de novo (mesmo pop-up fica segundos na tela)
    assert G.save_prize_shot(base, _rect=(0, 0, w, h), _grab=grab, now=1005.0) is None

    # APÓS o cooldown: salva outro (novo torneio)
    p3 = G.save_prize_shot(base, _rect=(0, 0, w, h), _grab=grab, now=1000.0 + G.COOLDOWN_S + 1)
    assert p3 and os.path.exists(p3)


def test_usa_tile_quando_nao_ha_hwnd(tmp_path):
    rgb = np.asarray(Image.open(FIX).convert('RGB'))
    G._last_save[0] = 0.0                                   # zera cooldown p/ o teste
    p = G.save_prize_shot(str(tmp_path), tile=rgb, now=5000.0)
    assert p and os.path.exists(p)


def test_best_effort_nunca_lanca(tmp_path):
    # sem imagem possível (sem hwnd/rect/tile) -> None, sem exceção
    G._last_save[0] = 0.0
    assert G.save_prize_shot(str(tmp_path), now=9000.0) is None
