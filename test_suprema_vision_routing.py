"""ROTEAMENTO DE CLIQUE POR VISÃO (Eduardo 29/11, rumo às 8 telas tiladas): prova que
`suprema_action_vision.route_click_screen` devolve o CENTRO REAL do botão (fold/call) a partir da
detecção — em PIXEL REAL e numa janela TILADA (barra numa coluna deslocada). Isso é o que destrava o
tiling sem depender do OCR do ID do feltro: a barra só aparece na mesa da vez, então o centro já está
na coluna certa."""
import os

import numpy as np
from PIL import Image

import suprema_action_vision as AV
import suprema_act as A

SHOTS = os.path.join(os.path.dirname(__file__), 'logs', 'click_shots')
# capturas REAIS da barra Desistir/Pagar/Aumentar (validadas visualmente 29/11)
REAL_BAR = 'AG_14625_51063393_29_140749_fold.png'


def _rgb(path):
    return np.asarray(Image.open(path).convert('RGB'))


def _det_with_roi(rgb, roi):
    det = AV.detect_action_ui(rgb, is_rgb=True)
    det['roi'] = roi
    return det


def test_barra_real_detecta_action_bar_confiante():
    rgb = _rgb(os.path.join(SHOTS, REAL_BAR))
    det = AV.detect_action_ui(rgb, is_rgb=True)
    assert det['state'] == 'ACTION_BAR'
    assert det['confident'] is True
    t = det['targets']
    assert 'fold' in t and 'call' in t and 'raise' in t
    # ordem esperada: fold à ESQUERDA, call no meio, raise à DIREITA
    assert t['fold'][0] < t['call'][0] < t['raise'][0]


def test_route_fold_call_somam_o_offset_do_roi():
    rgb = _rgb(os.path.join(SHOTS, REAL_BAR))
    det = _det_with_roi(rgb, (1000, 500, rgb.shape[1], rgb.shape[0]))
    fcx, fcy = det['targets']['fold']
    ccx, ccy = det['targets']['call']
    assert AV.route_click_screen(det, A.FOLD) == (int(round(1000 + fcx)), int(round(500 + fcy)))
    assert AV.route_click_screen(det, A.CALL) == (int(round(1000 + ccx)), int(round(500 + ccy)))


def test_route_so_fold_e_call_nao_raise_nem_check():
    rgb = _rgb(os.path.join(SHOTS, REAL_BAR))
    det = _det_with_roi(rgb, (0, 0, rgb.shape[1], rgb.shape[0]))
    assert AV.route_click_screen(det, A.RAISE) is None     # multi-passo (abre painel) -> não roteia
    assert AV.route_click_screen(det, A.CHECK) is None      # rótulo ambíguo -> não roteia
    assert AV.route_click_screen(det, A.ALL_IN) is None


def test_route_none_sem_barra_ou_sem_confianca():
    assert AV.route_click_screen(None, A.FOLD) is None
    assert AV.route_click_screen({'state': 'NONE', 'targets': {}, 'confident': False}, A.FOLD) is None
    # ACTION_BAR mas sem confiança (ex.: só 2 botões) -> não roteia
    assert AV.route_click_screen({'state': 'ACTION_BAR', 'confident': False,
                                  'targets': {'fold': (1, 1), 'call': (2, 2)}, 'roi': (0, 0, 9, 9)},
                                 A.FOLD) is None


def test_TILING_barra_na_coluna_direita_roteia_para_a_direita():
    """CRÍTICO: numa janela com 2 mesas tiladas, a barra de ação só aparece na coluna da mesa da vez.
    Compondo a captura REAL da barra na METADE DIREITA de uma tela larga, o detector acha a barra
    DESLOCADA e o roteamento cai na COLUNA DIREITA (não na esquerda). Prova o fix do tiling sem OCR."""
    bar = _rgb(os.path.join(SHOTS, REAL_BAR))          # barra ocupa a largura toda desta captura
    h, w = bar.shape[:2]
    canvas = np.zeros((h, w * 2, 3), dtype=np.uint8)    # janela 2x mais larga (2 colunas)
    canvas[:, w:w * 2, :] = bar                          # mesa/barra só na COLUNA DIREITA
    det = AV.detect_action_ui(canvas, is_rgb=True)
    assert det['state'] == 'ACTION_BAR' and det['confident'] is True
    fold_cx = det['targets']['fold'][0]
    assert fold_cx > w, "fold deveria estar na metade DIREITA (col 1), ficou em %s (w=%s)" % (fold_cx, w)
    det['roi'] = (0, 0, w * 2, h)
    rx, _ry = AV.route_click_screen(det, A.FOLD)
    assert rx > w, "roteamento caiu na coluna esquerda (errada): x=%s" % rx


def test_TILING_barra_na_coluna_esquerda_roteia_para_a_esquerda():
    bar = _rgb(os.path.join(SHOTS, REAL_BAR))
    h, w = bar.shape[:2]
    canvas = np.zeros((h, w * 2, 3), dtype=np.uint8)
    canvas[:, 0:w, :] = bar                              # barra só na COLUNA ESQUERDA
    det = AV.detect_action_ui(canvas, is_rgb=True)
    assert det['state'] == 'ACTION_BAR'
    det['roi'] = (0, 0, w * 2, h)
    rx, _ry = AV.route_click_screen(det, A.FOLD)
    assert rx < w, "roteamento deveria cair na coluna ESQUERDA: x=%s (w=%s)" % (rx, w)
