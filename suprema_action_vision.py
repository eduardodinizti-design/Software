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
    fração). NÃO roteia RAISE/ALL_IN (multi-passo: abre painel). O CHECK tem rota PRÓPRIA em
    `check_click` (F49-conserto) — route_click_screen segue só FOLD/CALL. Validado em pixel real
    (fold/call de logs/click_shots). PURA. Exige ACTION_BAR com confident=True (3 botões Desistir/
    Pagar/Aumentar)."""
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


def check_click(det):
    """CAMINHO DE CLIQUE PRÓPRIO DO CHECK POR VISÃO (F49-conserto, 18/12): devolve o ponto de TELA
    do botão verde CENTRAL ('Passar') a partir de um det de ACTION_BAR confiante, ou None.

    POR QUÊ UMA ROTA PRÓPRIA: o 'Passar' é FISICAMENTE o MESMO botão verde central do 'Pagar'
    (BUTTON_LAYOUT[CHECK] == BUTTON_LAYOUT[CALL] == (0.5, 0.95); a detecção rotula o central como
    'call'). route_click_screen exclui o CHECK só para não LER o rótulo ambíguo Passar/Pagar — mas
    a decisão check-vs-call JÁ foi tomada pelo cérebro (plan_action só emite `check` gated por
    _checking_is_free), então quando o plano diz `check` SABEMOS que é de graça e basta clicar o
    botão central. Antes disto o CHECK era a ÚNICA ação passiva órfã de rota por visão: sem coluna
    (band_mode/tiling, binder read_tile_ids=0) ele ABSTINHA (= timeout = sit-out) enquanto FOLD/CALL
    clicavam o centro real. Esta rota é INDEPENDENTE DE COLUNA — destrava o tiling e honra a LEI
    never_fold_free (um check de graça JAMAIS deixa de agir por falta de coluna).

    SEGURANÇA: clica o MESMO alvo físico que a rota por fração (0.5,0.95); não paga aposta — o
    cérebro só planeja check de graça e a re-validação anti-stale (worker) aborta o check se uma
    aposta entrou entre a decisão e o clique. PURA. Exige ACTION_BAR com confident=True (3 botões)
    e o alvo 'call' (botão central)."""
    if not det or det.get('state') != 'ACTION_BAR' or not det.get('confident'):
        return None
    t = det.get('targets') or {}
    roi = det.get('roi')
    if 'call' not in t or not roi:
        return None
    return target_to_screen(t['call'], roi[0], roi[1])


# --- ROTA DE RAISE/ALL_IN POR VISÃO (Eduardo 04/12): no DUO cada conta joga 2 torneios em RETRATO
# lado a lado; o binder localiza a coluna por OCR do ID CINZA do feltro, que é fraco/intermitente
# (read_tile_ids=0) -> coluna=None -> raise/all-in/check ABSTÊM (só fold/call sobreviviam via visão).
# Aqui a barra/painel é LOCALIZADA por VISÃO (botões coloridos, sinal forte) e a sequência inteira do
# raise é roteada pelos PONTOS REAIS — SEM depender de geometria de coluna (funciona 1-up, 2-up ou
# misto). Puras/testáveis. NUNCA chutam o size: se o painel não entrega o preset pedido -> None (o
# chamador ABSTÉM; clicar size errado = all-in acidental = bust). ---------------------------------
# preset do plano -> SLOT (0..2) esquerda->direita do painel (mesma ordem do PRESET_LAYOUT do
# suprema_click: 2X/3X/4X no painel de raise, 1/2 POT/2/3 POT/1 POT no de aposta).
_PRESET_SLOT = {'2X': 0, '3X': 1, '4X': 2, '1/2 POT': 0, '2/3 POT': 1, '1 POT': 2}


def raise_open_click(det):
    """Ponto de TELA do botão 'Aumentar'/'Apostar' (abre o painel de size) a partir de um det de
    ACTION_BAR confiante (3 botões). None se não for ACTION_BAR confiante, não houver alvo 'raise'
    ou faltar roi. PURA."""
    if not det or det.get('state') != 'ACTION_BAR' or not det.get('confident'):
        return None
    t = det.get('targets') or {}
    roi = det.get('roi')
    if 'raise' not in t or not roi:
        return None
    return target_to_screen(t['raise'], roi[0], roi[1])


def panel_size_click(det, plan, action):
    """Ponto de TELA do botão de SIZE no painel aberto (BET_PANEL): o preset do plano (RAISE) ou o
    'All In' (ALL_IN). None se não for painel, faltar roi, ou o SLOT pedido não foi detectado — nesse
    caso o chamador ABSTÉM (NUNCA clica um size que não leu). PURA."""
    try:
        import suprema_act as A
    except Exception:
        return None
    if not det or det.get('state') != 'BET_PANEL':
        return None
    t = det.get('targets') or {}
    roi = det.get('roi')
    if not roi:
        return None
    if action == A.ALL_IN:
        name = 'all_in'
    else:
        preset = (plan or {}).get('preset')
        if not preset:
            return None                       # RAISE sem preset explícito -> sem clique de size (confirma default)
        slot = _PRESET_SLOT.get(preset)
        if slot is None:
            return None
        name = 'preset_%d' % slot
    if name not in t:
        return None
    return target_to_screen(t[name], roi[0], roi[1])


def panel_confirm_click(det):
    """Ponto de TELA do botão 'Confirmar' (laranja) no painel aberto. None se não for painel/sem alvo.
    PURA."""
    if not det or det.get('state') != 'BET_PANEL':
        return None
    t = det.get('targets') or {}
    roi = det.get('roi')
    if 'confirm' not in t or not roi:
        return None
    return target_to_screen(t['confirm'], roi[0], roi[1])


def column_from_bar(det, n_cols):
    """COLUNA (0..n-1) da mesa ATIVA, derivada da posição x da BARRA DE AÇÃO, p/ alimentar o executor
    por fração quando o binder (OCR do ID do feltro) falhou no tiling do DUO. SEGURANÇA ANTI-CONFLATION:
      - só ACTION_BAR (2-3 botões de UMA mesa). BET_PANEL/UNCLASSIFIED (>=4 botões) pode ser as 2 mesas
        tiladas SOMADAS -> devolve None (clicar ali = misclick entre mesas = bust);
      - os botões precisam estar CLUSTERED em <= 1 coluna de largura; espalhados pelas 2 metades = ambíguo
        -> None.
    Devolve a coluna pela mediana dos centros dos botões / largura do client. PURA."""
    try:
        n = max(1, int(n_cols))
    except (TypeError, ValueError):
        return None
    if not det or det.get('state') != 'ACTION_BAR':
        return None
    roi = det.get('roi')
    boxes = det.get('boxes') or []
    if not roi or len(roi) < 3 or not roi[2] or float(roi[2]) <= 0:
        return None
    w = float(roi[2])
    cxs = [float(b['center'][0]) for b in boxes if b.get('center')]
    if len(cxs) < 2:
        return None
    lo, hi = min(cxs), max(cxs)
    if (hi - lo) / w > (1.0 / n):              # botões espalhados por >1 coluna -> conflation -> não arrisca
        return None
    col = int(((lo + hi) / 2.0 / w) * n)
    return 0 if col < 0 else (n - 1 if col > n - 1 else col)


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


def detect_action_columns(bgr_full, n_cols):
    """Roda detect_action_ui em CADA COLUNA (slice vertical) do BGR do client — evita a CONFLATION das
    mesas tiladas (a janela tem N mesas lado a lado; varrer tudo junto soma as barras das 2 e vira um
    'painel' falso, ou perde a barra fraca). Devolve lista de dets (esq->dir), com targets/boxes já em
    px da IMAGEM INTEIRA (offset do slice somado de volta) e 'col'=índice. As frações de forma passam a
    ser relativas a UMA mesa (como nas capturas de 1 mesa que calibraram os limiares). PURA (recebe BGR)."""
    out = []
    H, W = bgr_full.shape[:2]
    n = max(1, int(n_cols))
    cw = W / float(n)
    for i in range(n):
        x0 = int(round(i * cw))
        x1 = W if i == n - 1 else int(round((i + 1) * cw))
        if x1 - x0 < 120:                         # slice estreito demais p/ detectar -> det vazio
            d = dict(state='NONE', boxes=[], targets={}, confident=False, col=i, reason='SLICE_TOO_SMALL')
            out.append(d)
            continue
        d = detect_action_ui(bgr_full[:, x0:x1], is_rgb=False)
        t = {}
        for k, (cx, cy) in (d.get('targets') or {}).items():
            t[k] = (cx + x0, cy)                  # volta p/ px da imagem inteira
        d['targets'] = t
        for b in (d.get('boxes') or []):
            c = b.get('center')
            if c:
                b['center'] = (c[0] + x0, c[1])
            if b.get('box'):
                b['box'] = [b['box'][0] + x0, b['box'][1], b['box'][2], b['box'][3]]
        d['col'] = i
        out.append(d)
    return out


def pick_active_column(col_dets):
    """(col, det) da ÚNICA coluna com UI de ação (ACTION_BAR/BET_PANEL) = a mesa da VEZ do herói (a barra
    só aparece onde é a vez dele). (None, None) se 0 colunas (não é a vez / barra não renderizou) ou >1
    (ambíguo: 2 mesas pedindo ação ao mesmo tempo sem o binder p/ desempatar -> ABSTÉM, nunca chuta). PURA."""
    act = [(d.get('col', i), d) for i, d in enumerate(col_dets or [])
           if d and d.get('state') in ('ACTION_BAR', 'BET_PANEL')]
    return act[0] if len(act) == 1 else (None, None)


# --- ROTEAMENTO POR REGIÃO DE FELTRO (Eduardo 04/12): robusto ao LOBBY numa coluna ---------------
# Problema (print real [mesa | LOBBY | mesa], bug 28/11): fatiar em COLUNAS IGUAIS assume nº de regiões
# == nº de torneios; com o Lobby ocupando espaço, o índice de 1ª aparição aponta pra coluna errada =
# Fold no Lobby/chat (bust). SOLUÇÃO: achar a BANDA DE FELTRO de cada mesa (o Lobby não tem feltro ->
# vira um GAP) e indexar a mesa PELA BANDA (esq->dir). O Lobby é pulado por construção. As barras de 2
# mesas deixam de conflar porque cada barra é lida DENTRO da banda da sua mesa (1 mesa por slice).

def felt_bands(rgb, *, min_v_frac=0.18, min_w_frac=0.10, max_gap_frac=0.015):
    """Bandas horizontais (x0, x1) de FELTRO VERDE contíguo = o span de cada MESA, esq->dir. Recebe RGB
    HxWx3 (ints 0..255), MESMA máscara do suprema_lobby_guard.felt_coverage. O Lobby/bordas (sem feltro)
    viram GAPS -> separam as mesas. PURA.
      - coluna 'tem feltro' se >= min_v_frac da altura é feltro verde;
      - junta colunas-feltro separadas por <= max_gap_frac*W (buraco fino entre pôs/avatares, não Lobby);
      - descarta bandas mais estreitas que min_w_frac*W (ruído/ícone). Retorna [] se não há feltro."""
    import numpy as np
    a = np.asarray(rgb)
    if a.ndim != 3 or a.shape[2] < 3:
        return []
    a = a[..., :3].astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    felt = (g > 55) & (g > r + 15) & (g > b + 10) & (r < 150)   # idêntica ao lobby_guard
    h, w = felt.shape
    if h == 0 or w == 0:
        return []
    colhas = (felt.sum(axis=0) / float(h)) > min_v_frac          # bool por coluna
    max_gap = max(1, int(round(max_gap_frac * w)))
    min_w = max(1, int(round(min_w_frac * w)))
    bands, x = [], 0
    while x < w:
        if not colhas[x]:
            x += 1
            continue
        x0, last, gap = x, x, 0
        while x < w and (colhas[x] or gap < max_gap):
            if colhas[x]:
                last, gap = x, 0
            else:
                gap += 1
            x += 1
        if last + 1 - x0 >= min_w:
            bands.append((x0, last + 1))
    return bands


def detect_action_bands(bgr_full, bands):
    """Roda detect_action_ui em cada BANDA DE FELTRO (x0,x1) — como detect_action_columns, mas com os
    limites das MESAS reais (de felt_bands) em vez de colunas iguais. Devolve lista de dets (esq->dir),
    targets/boxes já em px da IMAGEM INTEIRA (offset da banda somado), 'band'=(x0,x1) e 'col'=índice. PURA
    (recebe BGR). Fatiar pela banda da mesa == 1 mesa por det -> some a CONFLATION das 2 barras."""
    import numpy as np
    out = []
    a = np.asarray(bgr_full)
    if a.ndim != 3:
        return out
    W = a.shape[1]
    for i, band in enumerate(bands or []):
        x0, x1 = int(band[0]), int(band[1])
        x0 = max(0, min(x0, W)); x1 = max(0, min(x1, W))
        if x1 - x0 < 120:                        # banda estreita demais p/ detectar barra
            out.append(dict(state='NONE', boxes=[], targets={}, confident=False,
                            col=i, band=(x0, x1), reason='BAND_TOO_SMALL'))
            continue
        d = detect_action_ui(a[:, x0:x1], is_rgb=False)
        t = {}
        for k, (cx, cy) in (d.get('targets') or {}).items():
            t[k] = (cx + x0, cy)
        d['targets'] = t
        for bx in (d.get('boxes') or []):
            c = bx.get('center')
            if c:
                bx['center'] = (c[0] + x0, c[1])
            if bx.get('box'):
                bx['box'] = [bx['box'][0] + x0, bx['box'][1], bx['box'][2], bx['box'][3]]
        d['col'] = i
        d['band'] = (x0, x1)
        out.append(d)
    return out


def pick_table_band(band_dets, table_index):
    """(table_index, det) da BANDA da mesa da vez, indexada por `table_index` (ordinal da mesa entre as
    bandas de feltro, esq->dir — vem de RoomOrder.tile_index). SÓ devolve se a banda daquele índice tem
    UI de ação (ACTION_BAR/BET_PANEL); senão (índice fora, banda sem barra = não é a vez / não renderizou)
    -> (None, None) = ABSTÉM, nunca chuta a mesa errada. PURA.
    LEI: só roteia pela banda quando a CONTAGEM bate (o chamador exige len(band_dets)==nº de tiles vivos),
    garantindo que cada banda == uma mesa e o índice casa com a coluna física (Lobby já excluído)."""
    try:
        i = int(table_index)
    except (TypeError, ValueError):
        return None, None
    if not band_dets or i < 0 or i >= len(band_dets):
        return None, None
    d = band_dets[i]
    if d and d.get('state') in ('ACTION_BAR', 'BET_PANEL'):
        return i, d
    return None, None


def window_detect_columns(hwnd, n_cols, *, _grab=None, _rect=None):
    """Captura o client e detecta a UI de ação POR COLUNA (detect_action_columns), com roi=(left,top,w,h)
    do client inteiro em cada det (p/ target_to_screen dar a coord de TELA certa). [] se não capturou."""
    bgr, left, top, w, h = _grab_client(hwnd, _grab=_grab, _rect=_rect)
    if bgr is None:
        return []
    dets = detect_action_columns(bgr, n_cols)
    for d in dets:
        d['roi'] = (int(left), int(top), int(w), int(h))
    return dets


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
