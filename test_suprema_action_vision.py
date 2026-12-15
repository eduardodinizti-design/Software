"""Testes do DETECTOR DE BOTÕES POR VISÃO (suprema_action_vision) — pixels REAIS + sintéticos.

Fixtures reais (research/suprema_cocos/fixtures/): capturadas no INSTANTE do clique (logs/click_shots,
29/11). O que CADA imagem mostra foi inspecionado visualmente e está documentado em cada teste.

COBERTURA HONESTA: só há UMA captura da UI de ação na vez do herói — o PAINEL DE APOSTA aberto
(*_4_130919_check.png). NÃO há captura limpa da barra Desistir/Pagar/Aumentar (todas as capturas de
fold/call/raise pegaram o FELTRO, sem barra). Por isso BET_PANEL e NONE são validados em pixels REAIS;
a classificação de ACTION_BAR é validada por fixture SINTÉTICO que reproduz a geometria (2-3 botões).
"""
import os
import cv2
import numpy as np
import pytest

import suprema_act as A
import suprema_action_vision as V

FIX = os.path.join('research', 'suprema_cocos', 'fixtures')
AB = os.path.join(FIX, 'action_buttons_2911')
TILED = os.path.join(FIX, 'tiled_2tables_2911')


def _load(path):
    img = cv2.imread(path)
    assert img is not None, 'fixture ausente: %s' % path
    return img


# ----------------------------------------------------------------------- PAINEL DE APOSTA (REAL)
def test_painel_de_aposta_real_detecta_5_botoes():
    """AG_..._4_130919_check.png (598x1063): PAINEL DE APOSTA ABERTO. Rodapé = [1/2 POT | 2/3 POT |
    1 POT | All In | Confirmar(laranja)] + slider com +/-. Inspeção visual: presets verdes ~frac x
    0.09/0.26/0.42/0.58, Confirmar laranja ~0.82, tudo em fy~0.955."""
    img = _load(os.path.join(AB, 'AG_14625_51062590_4_130919_check.png'))
    H, W = img.shape[:2]
    det = V.detect_action_ui(img, is_rgb=False)
    assert det['state'] == 'BET_PANEL'
    assert det['confident'] is True
    assert len(det['boxes']) == 5
    t = det['targets']
    # 4 presets (esq->dir) + confirm, nas frações MEDIDAS nos pixels reais (tol 0.02).
    esperado_x = [0.092, 0.256, 0.420, 0.583]
    for i, ex in enumerate(esperado_x):
        cx, cy = t['preset_%d' % i]
        assert abs(cx / W - ex) < 0.02, (i, cx / W, ex)
        assert abs(cy / H - 0.955) < 0.02
    # Confirmar = laranja mais à direita e mais largo.
    cxc, cyc = t['confirm']
    assert abs(cxc / W - 0.824) < 0.02 and abs(cyc / H - 0.955) < 0.02
    # o preset mais à direita é rotulado 'all_in' por conveniência (= preset_3)
    assert t['all_in'] == t['preset_3']
    # +/- do slider (best-effort) achados nas posições medidas.
    assert 'plus' in t and 'minus' in t
    assert abs(t['plus'][0] / W - 0.624) < 0.03
    assert t['plus'][1] < t['minus'][1]   # '+' fica ACIMA do '-'


def test_painel_confirm_e_laranja_presets_verdes():
    img = _load(os.path.join(AB, 'AG_14625_51062590_4_130919_check.png'))
    det = V.detect_action_ui(img)
    cores = [b['color'] for b in det['boxes']]
    assert cores.count('orange') == 1          # só Confirmar é laranja
    assert cores.count('green') == 4           # 3 presets + All In


# ------------------------------------------------------------------- SEM BARRA = NONE (REAL)
@pytest.mark.parametrize('nome', [
    'AG_14625_51062590_5_132544_check.png',    # retrato, vez de vilão: SEM barra (crosshair caía no felt)
    'AG_14625_51062590_5_130836_call.png',     # retrato, SEM barra
    'AG_14625_51062590_5_131022_raise.png',    # retrato, SEM barra (2 crosshairs no felt)
    'AG_14625_51062590_4_132854_fold.png',     # LOBBY+mesa (1196px): mesa à direita, SEM barra
])
def test_sem_barra_de_acao_retorna_none(nome):
    """Capturas no instante do clique SEM barra de ação -> o detector NÃO inventa botão -> NONE
    (a guarda ABSTÉM; o clique atual caía no feltro = bug provado)."""
    img = _load(os.path.join(AB, nome))
    det = V.detect_action_ui(img)
    assert det['state'] == 'NONE', (nome, det.get('reason'))


@pytest.mark.parametrize('nome', ['conta_2mesas_tiladas.png', 'conta2_2mesas.png'])
def test_janela_tilada_sem_barra_nao_confunde_felt_com_botao(nome):
    """Janela TILADA (2 mesas lado a lado, 795x707) SEM barra de ação. O FELTRO verde oval chega perto
    do rodapé — mas é ALTO (não é um retângulo baixo de botão) -> REJEITADO. Resultado = NONE."""
    img = _load(os.path.join(TILED, nome))
    det = V.detect_action_ui(img)
    assert det['state'] == 'NONE', (nome, det.get('reason'), det['boxes'])


# --------------------------------------------------------- BARRA DE AÇÃO (SINTÉTICO — sem fixture real)
def _btn(img, x, y, w, h, bgr):
    cv2.rectangle(img, (x, y), (x + w, y + h), bgr, -1)


def _scene_action_bar(W=600, H=1060, n=3):
    """Cena SINTÉTICA no mesmo molde geométrico das capturas reais: fundo preto, barra no rodapé
    (fy~0.95), botões DEITADOS. 3 botões = Desistir(vermelho)/Pagar(verde)/Aumentar(laranja);
    2 botões (short all-in) = Desistir(vermelho)/Pagar(verde) mais largos. Cores BGR."""
    img = np.zeros((H, W, 3), np.uint8)
    y = int(H * 0.93)
    bh = int(H * 0.05)
    red, green, orange = (40, 40, 200), (40, 170, 40), (30, 150, 230)
    if n == 3:
        for x, c in zip([int(W * .05), int(W * .37), int(W * .69)], [red, green, orange]):
            _btn(img, x, y, int(W * .26), bh, c)
    else:
        for x, c in zip([int(W * .06), int(W * .52)], [red, green]):
            _btn(img, x, y, int(W * .42), bh, c)
    return img


def test_barra_3_botoes_classifica_fold_call_raise():
    img = _scene_action_bar(n=3)
    det = V.detect_action_ui(img)
    assert det['state'] == 'ACTION_BAR'
    assert set(det['targets']) == {'fold', 'call', 'raise'}
    # ordem x: fold < call < raise
    assert det['targets']['fold'][0] < det['targets']['call'][0] < det['targets']['raise'][0]


def test_barra_2_botoes_short_stack_fold_call():
    img = _scene_action_bar(n=2)
    det = V.detect_action_ui(img)
    assert det['state'] == 'ACTION_BAR'
    assert set(det['targets']) == {'fold', 'call'}


def test_barra_allin_botao_roxo_vira_3_botoes_confident():
    """REGRESSÃO (Eduardo 02/12): no spot raise==all-in a Suprema pinta o 3º botão de ROXO
    ("All In X BB"). Antes escapava das máscaras -> barra de 2 botões -> confident=False -> o
    roteamento por VISÃO (fold/call) NÃO disparava no tiling e a ação ABSTINHA. Agora a máscara roxa
    recupera o 3º botão -> ACTION_BAR confident -> route_click_screen roteia fold/call sem binder."""
    import suprema_act as A
    # cor exata medida no pixel real (HSV OpenCV H145,S230,V162) -> BGR garantido na faixa roxa
    purple = tuple(int(v) for v in cv2.cvtColor(np.uint8([[[145, 230, 162]]]), cv2.COLOR_HSV2BGR)[0][0])
    W, H = 600, 1060
    img = np.zeros((H, W, 3), np.uint8)
    y, bh = int(H * 0.93), int(H * 0.05)
    red, green = (40, 40, 200), (40, 170, 40)
    for x, c in zip([int(W * .05), int(W * .37), int(W * .69)], [red, green, purple]):
        _btn(img, x, y, int(W * .26), bh, c)
    det = V.detect_action_ui(img)
    assert det['state'] == 'ACTION_BAR'
    assert len(det['boxes']) == 3
    assert det['confident'] is True
    assert 'purple' in [b['color'] for b in det['boxes']]
    # o roteamento por visão de FOLD/CALL funciona (destrava o tiling sem OCR do ID do feltro)
    det['roi'] = (0, 0, W, H)
    assert V.route_click_screen(det, A.FOLD) is not None
    assert V.route_click_screen(det, A.CALL) is not None


def test_felt_oval_alto_nunca_vira_botao():
    """Unidade do discriminador ANTI-FELT: um retângulo verde ALTO (como o felt oval chegando ao
    rodapé) NÃO deve ser classificado como botão. Dois 'felts' lado a lado (tiling) -> NONE."""
    W, H = 795, 707
    img = np.zeros((H, W, 3), np.uint8)
    _btn(img, 0, int(H * .45), int(W * .46), int(H * .55), (40, 170, 40))     # felt esq (ALTO)
    _btn(img, int(W * .54), int(H * .45), int(W * .46), int(H * .55), (40, 170, 40))  # felt dir
    det = V.detect_action_ui(img)
    assert det['state'] == 'NONE'


# --------------------------------------------------------------------- GUARDA DE PRÉ-CLIQUE
def test_guarda_abstem_sem_ui_para_qualquer_acao():
    det = {'state': 'NONE'}
    for act in (A.FOLD, A.CHECK, A.CALL, A.RAISE, A.ALL_IN):
        ok, _ = V.preclick_allows(act, det)
        assert ok is False, act


def test_guarda_abstem_check_com_painel_aberto():
    """Bug provado (*_check.png com painel aberto): CHECK/FOLD/CALL de clique único NÃO deve clicar
    quando só há o PAINEL DE APOSTA (o botão simples não está na tela; a fração cai num preset)."""
    det = {'state': 'BET_PANEL'}
    for act in (A.FOLD, A.CHECK, A.CALL):
        ok, reason = V.preclick_allows(act, det)
        assert ok is False, (act, reason)
    # RAISE/ALL_IN com painel = libera (fail-open; pode estar no meio da sequência de aumento)
    for act in (A.RAISE, A.ALL_IN):
        ok, _ = V.preclick_allows(act, det)
        assert ok is True, act


def test_guarda_libera_com_barra_de_acao():
    det = {'state': 'ACTION_BAR'}
    for act in (A.FOLD, A.CHECK, A.CALL, A.RAISE, A.ALL_IN):
        ok, _ = V.preclick_allows(act, det)
        assert ok is True, act


def test_guarda_fail_open_quando_nao_mede():
    """det None (não capturou/erro) -> NÃO bloqueia (fail-open, igual ao lobby_guard): a guarda só
    ABSTÉM quando VÊ a UI errada, nunca por não conseguir medir -> não congela o bot."""
    ok, reason = V.preclick_allows(A.FOLD, None)
    assert ok is True and 'FAIL_OPEN' in reason


def test_window_detect_e_guarda_caminho_real_do_worker():
    """Caminho EXATO do _click_worker: window_detect captura a janela (aqui um _grab injetado que
    devolve o PNG real, em RGB como o ImageGrab) -> preclick_allows decide. Prova o fluxo ponta-a-ponta."""
    def grab_from(path):
        bgr = _load(path)
        rgb = bgr[..., ::-1].copy()            # ImageGrab devolve RGB

        def _grab(left, top, w, h):
            from PIL import Image
            return Image.fromarray(rgb)
        return _grab, (0, 0, bgr.shape[1], bgr.shape[0])

    # (1) PAINEL aberto + plano CHECK -> abstém
    g, rect = grab_from(os.path.join(AB, 'AG_14625_51062590_4_130919_check.png'))
    det = V.window_detect(0, _grab=g, _rect=rect)
    assert det['state'] == 'BET_PANEL'
    assert V.preclick_allows(A.CHECK, det)[0] is False
    assert V.preclick_allows(A.RAISE, det)[0] is True
    # a geometria do roi permite mapear o Confirmar p/ coord de TELA
    sx, sy = V.target_to_screen(det['targets']['confirm'], det['roi'][0], det['roi'][1])
    assert sx > 0 and sy > 0

    # (2) sem barra (retrato) + plano FOLD -> abstém (clicaria no feltro)
    g, rect = grab_from(os.path.join(AB, 'AG_14625_51062590_5_130836_call.png'))
    det = V.window_detect(0, _grab=g, _rect=rect)
    assert det['state'] == 'NONE'
    assert V.preclick_allows(A.FOLD, det)[0] is False

    # (3) janela tilada sem barra + plano RAISE -> abstém (felt não vira botão)
    g, rect = grab_from(os.path.join(TILED, 'conta_2mesas_tiladas.png'))
    det = V.window_detect(0, _grab=g, _rect=rect)
    assert det['state'] == 'NONE'
    assert V.preclick_allows(A.RAISE, det)[0] is False


def test_detect_real_panel_via_wrapper_rgb_roundtrip():
    """detect_action_ui com is_rgb=True deve dar o MESMO estado (troca de canais não quebra matiz):
    simula o caminho PIL/ImageGrab (RGB)."""
    img = _load(os.path.join(AB, 'AG_14625_51062590_4_130919_check.png'))
    rgb = img[..., ::-1].copy()
    det = V.detect_action_ui(rgb, is_rgb=True)
    assert det['state'] == 'BET_PANEL' and len(det['boxes']) == 5


# ---- ROTEAMENTO POR BANDA DE FELTRO (Eduardo 04/12): robusto ao LOBBY numa coluna --------------
def _felt_rgb(H, W, spans, felt=(30, 110, 60), bg=(25, 28, 40)):
    """RGB HxWx3 com FELTRO verde nas colunas de spans=[(x0,x1),...] e fundo (não-feltro) no resto."""
    a = np.zeros((H, W, 3), np.uint8)
    a[:, :] = bg
    for x0, x1 in spans:
        a[:, x0:x1] = felt
    return a


def test_felt_bands_duas_mesas_adjacentes_separam():
    rgb = _felt_rgb(200, 600, [(50, 280), (330, 560)])   # gap de 50px entre as 2 mesas
    bands = V.felt_bands(rgb)
    assert len(bands) == 2
    assert bands[0][0] < bands[0][1] <= bands[1][0] < bands[1][1]


def test_felt_bands_lobby_no_meio_e_excluido():
    # [mesa | LOBBY largo sem feltro | mesa] -> 2 bandas; o meio é PULADO (robusto ao bug 28/11)
    rgb = _felt_rgb(200, 1000, [(30, 300), (700, 970)])
    bands = V.felt_bands(rgb)
    assert len(bands) == 2
    for x0, x1 in bands:                     # o Lobby (300..700) NUNCA vira banda
        assert not (x0 >= 300 and x1 <= 700)


def test_felt_bands_uma_mesa_cheia_e_sem_feltro():
    assert len(V.felt_bands(_felt_rgb(200, 600, [(20, 580)]))) == 1
    assert V.felt_bands(_felt_rgb(200, 600, [])) == []


def test_felt_bands_imagem_real_limpa_duas_mesas():
    img = cv2.imread(os.path.join(FIX, 'felt_bands_0412', 'clean_2tables.png'))
    if img is None:
        pytest.skip('fixture real ausente')
    rgb = img[..., ::-1].copy()
    bands = V.felt_bands(rgb)
    W = rgb.shape[1]
    assert len(bands) == 2, bands
    assert bands[0][1] / W < 0.5 < bands[1][0] / W      # esq na metade esq, dir na dir (L->R)


def test_pick_table_band_indexa_pela_banda():
    dets = [dict(col=0, state='ACTION_BAR', band=(0, 100)),
            dict(col=1, state='BET_PANEL', band=(200, 300))]
    assert V.pick_table_band(dets, 0) == (0, dets[0])
    assert V.pick_table_band(dets, 1) == (1, dets[1])


def test_pick_table_band_abstem_fora_do_range_ou_sem_barra():
    dets = [dict(col=0, state='ACTION_BAR', band=(0, 100)),
            dict(col=1, state='NONE', band=(200, 300))]
    assert V.pick_table_band(dets, 1) == (None, None)    # banda sem barra -> abstém
    assert V.pick_table_band(dets, 5) == (None, None)    # índice fora
    assert V.pick_table_band(dets, None) == (None, None)
    assert V.pick_table_band([], 0) == (None, None)


def test_detect_action_bands_metadata_e_banda_estreita():
    bgr = np.zeros((300, 800, 3), np.uint8)
    dets = V.detect_action_bands(bgr, [(0, 400), (420, 800)])
    assert len(dets) == 2
    assert dets[0]['col'] == 0 and dets[0]['band'] == (0, 400)
    assert dets[1]['col'] == 1 and dets[1]['band'] == (420, 800)
    assert V.detect_action_bands(bgr, [(0, 50)])[0]['reason'] == 'BAND_TOO_SMALL'
