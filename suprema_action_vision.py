"""DETECTOR POR VISÃO dos BOTÕES DE AÇÃO da Suprema (Eduardo 29/11: "pare de achar, VALIDE").

PROBLEMA PROVADO (logs/click_shots/*.png, 29/11): o executor clica em FRAÇÕES FIXAS do rodapé. Quando
NÃO há barra de ação na tela (era vez de vilão / outra mão) o clique cai no FELTRO (bug). Quando o
PAINEL DE APOSTA está aberto e o plano é só CHECK, a fração (0.5,0.95) cai ENTRE "1 POT" e "All In"
(botão errado). Ver `*_check.png`, `*_call.png`, `*_fold.png`, `*_raise.png`.

ESTE MÓDULO VARRE o screenshot e localiza a barra de ação REAL onde quer que esteja — inclusive no
rodapé de UMA coluna de uma janela TILADA (2 mesas lado a lado): achar a barra já cai na coluna certa.
Classifica o estado da UI e devolve o CENTRO REAL de cada botão (px e fração), p/ o executor clicar no
botão certo e, principalmente, p/ a GUARDA de pré-clique ABSTER quando a UI de ação NÃO está presente.

ESTADOS:
  - 'BET_PANEL' : painel de aposta/aumento aberto (presets 1/2 POT, 2/3 POT, 1 POT / 2X,3X,4X + All In +
                  Confirmar; opcional +/- do slider). Assinatura: >=4 caixas-botão em linha + Confirmar
                  (laranja larga) à direita.
  - 'ACTION_BAR': barra "enfrentando aposta" (2-3 botões: Desistir/Pagar/Aumentar, ou Passar quando
                  to_call=0). Assinatura: 2-3 caixas-botão em linha no rodapé.
  - 'NONE'      : nenhuma linha de botão no rodapé -> NÃO é a vez do herói / estado errado -> ABSTER.

VALIDAÇÃO (offline, pixels REAIS): research/suprema_cocos/fixtures/action_buttons_2911/ e tiled_2tables_2911/.
  - BET_PANEL provado em AG_..._4_130919_check.png (painel aberto, 598x1063).
  - NONE provado em *_132544_check.png, *_130836_call.png (retrato sem barra) e conta_2mesas_tiladas.png
    (janela TILADA sem barra: o detector NÃO confunde o FELTRO oval com botão — felt é ALTO, botão é BAIXO).
  - LIMITAÇÃO HONESTA: NÃO há captura limpa da barra Desistir/Pagar/Aumentar na VEZ do herói (todas as
    capturas de fold/call/raise pegaram o felt, sem barra). A detecção de ACTION_BAR segue os MESMOS
    princípios geométricos do painel, mas está validada só por fixture SINTÉTICO — ver test_suprema_action_vision.

PURO/TESTÁVEL: detect_action_ui recebe um array (BGR ou RGB) e NÃO lê a tela. O wrapper window_* captura
a janela e é FAIL-OPEN (se não consegue medir, NÃO bloqueia — a guarda só ABSTÉM quando VÊ a UI errada).
"""
from __future__ import annotations

# --- parâmetros de forma do botão (frações da ALTURA/LARGURA da imagem analisada) ---------------
_REGION_TOP = 0.56        # analisa o terço/metade INFERIOR: alto o bastante p/ medir a ALTURA REAL do
                          # felt (e assim REJEITÁ-LO), baixo o bastante p/ conter a barra do rodapé.
_BTN_MIN_HFRAC = 0.025    # altura mínima de um botão (fração da imagem): abaixo = ruído/texto
_BTN_MAX_HFRAC = 0.11     # altura MÁXIMA de um botão: ACIMA disso é FELTRO/fundo, não botão (chave anti-felt)
_BTN_MIN_WFRAC = 0.055    # largura mínima de um botão (fração da imagem)
_BTN_MAX_WFRAC = 0.55     # largura máxima de um botão: felt oval chega perto da coluna inteira -> rejeita
_BTN_MIN_AR = 1.15        # botão é MAIS LARGO que alto (retângulo deitado). felt oval clipado ~quadrado/largo
_BTN_MIN_FILL = 0.62      # fração preenchida do boundingRect (retângulo sólido)
_BTN_BOTTOM = 0.86        # o centro-y do botão fica no rodapé (fração da imagem): >= isto
_ROW_Y_TOL = 0.02         # caixas na MESMA linha: topo-y dentro desta tolerância (fração da imagem)
_PANEL_MIN_BTNS = 4       # >=4 caixas em linha + confirmar à direita = PAINEL (presets + All In)


def _to_bgr_u8(img):
    """Normaliza p/ BGR uint8 HxWx3. Aceita BGR (cv2) ou RGB (PIL/ImageGrab). Heurística: PIL vem como
    RGB; como só usamos matizes de VERDE/LARANJA/VERMELHO, troco os canais só se `is_rgb` for pedido.
    Para robustez SEM adivinhar, detect_action_ui recebe `is_rgb` explícito dos wrappers."""
    import numpy as np
    a = np.asarray(img)
    if a.ndim != 3 or a.shape[2] < 3 or a.dtype != np.uint8:
        return None
    return a[..., :3]


def _color_masks(bgr):
    """Máscaras HSV (green, orange, red, purple) de pixels SATURADOS e BRILHANTES (botões). PURO.
    PURPLE (Eduardo 02/12): no spot em que o raise = all-in, a Suprema pinta o botão da direita de
    ROXO ("All In 20.4 BB"), que escapava de green/orange/red -> a barra virava só 2 botões (fold+call)
    -> confident=False -> o roteamento por VISÃO não disparava e a ação caía no caminho de coluna
    (binder) -> ABSTÉM no tiling. Medido em pixel real (AG_..._183747_call.png): H 140-152, S/V altos."""
    import cv2
    import numpy as np
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    green = cv2.inRange(hsv, (40, 60, 60), (90, 255, 255))      # Passar/Pagar/presets/All In (verde)
    orange = cv2.inRange(hsv, (8, 110, 120), (28, 255, 255))    # Aumentar/Apostar/Confirmar (laranja)
    red = cv2.inRange(hsv, (0, 110, 110), (8, 255, 255)) | cv2.inRange(hsv, (168, 110, 110), (180, 255, 255))
    purple = cv2.inRange(hsv, (130, 90, 90), (160, 255, 255))   # "All In" roxo (raise==all-in)
    k = np.ones((3, 3), np.uint8)
    green = cv2.morphologyEx(green, cv2.MORPH_OPEN, k)
    orange = cv2.morphologyEx(orange, cv2.MORPH_OPEN, k)
    red = cv2.morphologyEx(red, cv2.MORPH_OPEN, k)
    purple = cv2.morphologyEx(purple, cv2.MORPH_OPEN, k)
    return green, orange, red, purple


def _button_boxes(bgr):
    """Lista de caixas-BOTÃO (x, y, w, h, color, cx, cy) na imagem inteira, em px. Filtra felt/ruído
    pela FORMA (baixo, largo-mas-não-coluna-inteira, sólido) e posição (rodapé). PURO."""
    import cv2
    H, W = bgr.shape[:2]
    y0 = int(H * _REGION_TOP)
    region = bgr[y0:H]
    masks = _color_masks(region)
    out = []
    for color, mask in zip(('green', 'orange', 'red', 'purple'), masks):
        cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in cnts:
            x, y, bw, bh = cv2.boundingRect(c)
            yy = y + y0
            cx, cy = x + bw / 2.0, yy + bh / 2.0
            if not (_BTN_MIN_HFRAC * H <= bh <= _BTN_MAX_HFRAC * H):   # ALTURA: rejeita felt alto e ruído baixo
                continue
            if not (_BTN_MIN_WFRAC * W <= bw <= _BTN_MAX_WFRAC * W):
                continue
            if bw / float(bh) < _BTN_MIN_AR:                            # botão é deitado
                continue
            if cv2.contourArea(c) / float(bw * bh) < _BTN_MIN_FILL:     # sólido
                continue
            if cy < _BTN_BOTTOM * H:                                    # rodapé
                continue
            out.append((x, yy, bw, bh, color, cx, cy))
    out.sort(key=lambda b: b[5])   # por x (esquerda->direita)
    return out


def _rows(boxes, H):
    """Agrupa caixas em LINHAS horizontais (mesmo topo-y). Devolve a MAIOR linha (mais botões). PURO."""
    tol = _ROW_Y_TOL * H
    rows = []
    for b in boxes:
        placed = False
        for r in rows:
            if abs(b[1] - r[0][1]) <= tol:
                r.append(b); placed = True; break
        if not placed:
            rows.append([b])
    if not rows:
        return []
    rows.sort(key=lambda r: (-len(r), r[0][1]))
    best = sorted(rows[0], key=lambda b: b[5])
    return best


def detect_action_ui(img, *, is_rgb=False):
    """VARRE a imagem e localiza a UI de ação ONDE QUER QUE ESTEJA. Devolve dict:
        {state, boxes:[{box,color,center}], targets:{name:(cx,cy)}, confident:bool}
    state in {'BET_PANEL','ACTION_BAR','NONE'}. `targets` nomeia os botões (px, coords da imagem dada):
      BET_PANEL -> preset_0..preset_k (esq->dir), all_in?, confirm, (plus/minus best-effort).
      ACTION_BAR-> fold, call/check, raise (por ordem x; rótulo por COR quando possível).
    PURO. is_rgb=True troca R<->B antes do HSV (imagens PIL/ImageGrab vêm em RGB)."""
    import numpy as np
    base = dict(state='NONE', boxes=[], targets={}, confident=False)
    bgr = _to_bgr_u8(img)
    if bgr is None:
        return dict(base, reason='INVALID_IMG')
    if is_rgb:
        bgr = bgr[..., ::-1].copy()
    H, W = bgr.shape[:2]
    if H < 120 or W < 120:
        return dict(base, reason='IMG_TOO_SMALL')
    row = _rows(_button_boxes(bgr), H)
    if len(row) < 2:
        return dict(base, reason='NO_BUTTON_ROW', n_boxes=len(row))
    boxes = [dict(box=[int(x), int(y), int(bw), int(bh)], color=col, center=(float(cx), float(cy)))
             for (x, y, bw, bh, col, cx, cy) in row]
    oranges = [b for b in row if b[4] == 'orange']
    greens = [b for b in row if b[4] == 'green']
    targets = {}
    # PAINEL DE APOSTA: >=4 caixas em linha + Confirmar (laranja mais à DIREITA e mais LARGA).
    if len(row) >= _PANEL_MIN_BTNS and oranges:
        confirm = max(oranges, key=lambda b: b[5])          # laranja mais à direita = Confirmar
        presets = [b for b in row if b is not confirm]
        presets.sort(key=lambda b: b[5])
        for i, b in enumerate(presets):
            targets['preset_%d' % i] = (b[5], b[6])
        # o preset mais à direita costuma ser "All In" (verde largo) -> rótulo extra conveniente
        if presets:
            targets['all_in'] = (presets[-1][5], presets[-1][6])
        targets['confirm'] = (confirm[5], confirm[6])
        _add_plus_minus(bgr, targets)
        return dict(base, state='BET_PANEL', boxes=boxes, targets=targets, confident=True)
    # BARRA DE AÇÃO: 2-3 botões (Desistir/Pagar/Aumentar) ou (Desistir/Pagar). Rótulo por ordem+cor.
    if 2 <= len(row) <= 3:
        ordered = sorted(row, key=lambda b: b[5])
        names = _label_action_bar(ordered)
        for nm, b in zip(names, ordered):
            targets[nm] = (b[5], b[6])
        return dict(base, state='ACTION_BAR', boxes=boxes, targets=targets, confident=len(row) == 3)
    return dict(base, state='NONE', boxes=boxes, reason='UNCLASSIFIED_ROW', n_boxes=len(row))


def _label_action_bar(ordered):
    """Nomeia 2-3 botões da barra pela ORDEM (esq->dir) e COR. Desistir(fold, vermelho) esq;
    Pagar/Passar(call/check, verde) centro; Aumentar/Apostar(raise, laranja) dir. Em 2 botões =
    [fold, call]. Usa a cor p/ corrigir a ordem quando disponível (fold=red, raise=orange)."""
    n = len(ordered)
    if n == 2:
        names = ['fold', 'call']
    else:
        names = ['fold', 'call', 'raise']
    # correção por cor: vermelho=fold (mais à esq), laranja=raise (mais à dir)
    for i, b in enumerate(ordered):
        if b[4] == 'orange' and i == n - 1:
            names[i] = 'raise'
        elif b[4] == 'red' and i == 0:
            names[i] = 'fold'
    return names


def _add_plus_minus(bgr, targets):
    """BEST-EFFORT: localiza os botões CINZA +/- do slider (quadrados grandes, à direita-meio). Não
    bloqueia nada se não achar. PURO."""
    import cv2
    import numpy as np
    H, W = bgr.shape[:2]
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    grey = cv2.inRange(hsv, (0, 0, 70), (180, 55, 150))
    grey = cv2.morphologyEx(grey, cv2.MORPH_OPEN, np.ones((5, 5), np.uint8))
    cnts, _ = cv2.findContours(grey, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cand = []
    for c in cnts:
        x, y, bw, bh = cv2.boundingRect(c)
        cx, cy = x + bw / 2.0, y + bh / 2.0
        if bw < 0.10 * W or bh < 0.045 * H:
            continue
        if not (0.9 <= bw / float(bh) <= 2.2):
            continue
        if cv2.contourArea(c) / float(bw * bh) < 0.85:
            continue
        if cy < 0.5 * H or cx < 0.45 * W:     # +/- ficam no meio-direita, acima da barra de presets
            continue
        cand.append((cy, cx, cy))
    cand.sort()
    if len(cand) >= 2:
        targets['plus'] = (cand[0][1], cand[0][2])     # o de cima = '+'
        targets['minus'] = (cand[1][1], cand[1][2])    # o de baixo = '-'


# --- helpers de COORDENADA -----------------------------------------------------------------------
def target_to_screen(target_cx_cy, roi_left, roi_top):
    """Centro do botão (px na IMAGEM analisada) -> coord de TELA, somando o offset do ROI capturado."""
    cx, cy = target_cx_cy
    return int(round(roi_left + cx)), int(round(roi_top + cy))


def route_click_screen(det, action):
    """ROTEAMENTO POR VISÃO (Eduardo 29/11, rumo às 8 telas tiladas): dado o `det` de window_detect e a
    AÇÃO planejada, devolve o ponto de TELA (x,y) do BOTÃO REAL para ações de CLIQUE ÚNICO (FOLD/CALL),
    ou None se não der p/ rotear com segurança. É o que destrava o TILING: a barra de ação só aparece na
    coluna da mesa cuja vez é do herói, então o centro detectado JÁ está na coluna certa — sem depender do
    OCR frágil do ID do feltro. Também corrige a coordenada em qualquer tamanho de janela (centro real, não
    fração). NÃO roteia RAISE/ALL_IN (multi-passo: abre painel) nem CHECK (rótulo ambíguo em 2 botões) —
    esses seguem o caminho de frações/execução. Validado em pixel real (fold/call de logs/click_shots).
    PURA. Exige ACTION_BAR com confident=True (3 botões Desistir/Pagar/Aumentar)."""
    try:
        import suprema_act as A
    except Exception:
        return None
    if not det or det.get('state') != 'ACTION_BAR' or not det.get('confident'):
        return None
    name = {A.FOLD: 'fold', A.CALL: 'call'}.get(action)
    t = det.get('targets') or {}
    roi = det.get('roi')
    if not name or name not in t or not roi:
        return None
    return target_to_screen(t[name], roi[0], roi[1])


# --- wrappers que CAPTURAM a janela (FAIL-OPEN, como o suprema_lobby_guard) -----------------------
def _grab_client(hwnd, _grab=None, _rect=None):
    """Captura o CLIENT da janela -> (bgr_uint8, left, top, w, h) ou (None, ...). Best-effort."""
    import numpy as np
    if _rect is not None:
        left, top, w, h = _rect
    else:
        import suprema_click as C
        left, top, w, h = C.client_rect_screen(hwnd)
    if w <= 0 or h <= 0:
        return None, left, top, w, h
    if _grab is not None:
        arr = np.asarray(_grab(left, top, w, h))
    else:
        from PIL import ImageGrab
        arr = np.asarray(ImageGrab.grab(bbox=(left, top, left + w, top + h)).convert('RGB'))
    if arr.ndim != 3 or arr.shape[2] < 3:
        return None, left, top, w, h
    return arr[..., ::-1].copy(), left, top, w, h     # RGB(PIL) -> BGR


def window_detect(hwnd, *, _grab=None, _rect=None):
    """Captura a janela INTEIRA e detecta a UI de ação em qualquer coluna. Devolve o dict de
    detect_action_ui com left/top do client somados (p/ target_to_screen). None se não capturou."""
    bgr, left, top, w, h = _grab_client(hwnd, _grab=_grab, _rect=_rect)
    if bgr is None:
        return None
    res = detect_action_ui(bgr, is_rgb=False)
    res['roi'] = (int(left), int(top), int(w), int(h))
    return res


def preclick_allows(action, det):
    """GUARDA DE PRÉ-CLIQUE (PURA/TESTÁVEL). Decide se é SEGURO clicar `action` dado o resultado da
    detecção `det` (de window_detect/detect_action_ui). Retorna (ok: bool, reason: str).

    POLÍTICA (LEI Eduardo: clicar errado é PIOR que abster; e NUNCA travar o bot por achismo):
      - det None/erro  -> OK (FAIL-OPEN: não consegui medir, não bloqueio).
      - state NONE     -> ABSTÉM p/ QUALQUER ação (não há barra -> clicaria no FELTRO. Bug provado).
      - FOLD/CHECK/CALL (clique único) com state BET_PANEL -> ABSTÉM (o botão simples NÃO está na tela;
        a fração cairia num preset. Bug provado em *_check.png com painel aberto).
      - demais casos (há ALGUMA barra de botões) -> OK (fail-open p/ as frações atuais; não exijo que a
        classificação de ACTION_BAR — ainda sem fixture real — esteja certa p/ liberar um clique)."""
    import suprema_act as A
    if not det or det.get('state') is None:
        return True, 'FAIL_OPEN_NO_DET'
    state = det.get('state')
    if state == 'NONE':
        return False, 'ABSTAIN_NO_ACTION_UI'
    single = action in (A.FOLD, A.CHECK, A.CALL)
    if single and state == 'BET_PANEL':
        return False, 'ABSTAIN_PANEL_OPEN_FOR_SINGLE_CLICK'
    return True, 'OK_%s' % state
