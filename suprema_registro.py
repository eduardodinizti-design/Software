"""Detectores PUROS do REGISTRO da Suprema (Cocos) — lógica de visão, SEM janela/clique/IO.

Calibrado contra frames REAIS capturados ao vivo no Plus 15 (02/12), em
`research/suprema_cocos/caps_plus_0212/` (janela 656x1167, DPI 144). Recebe um frame BGR
(numpy HxWx3) e devolve dicts com posições FRACIONAIS (0..1) — resolução-independentes, prontas
p/ `suprema_click.frac_to_screen`.

MODELO (descoberto na captura ao vivo): no rodapé do MODAL "Detalhes de Mesas" existe UM botão de
ação centralizado cuja COR carrega o estado — e os 3 botões ficam na MESMA POSIÇÃO:
  - LARANJA centralizado = ação clicável: "Registrar" (antes de inscrever) OU "Entrar" (torneio já
    iniciado, já inscrito). Visualmente iguais — quem distingue é a FASE do chamador, nunca a leitura
    do texto (o OCR do pill laranja é ruim; e não é preciso p/ segurança).
  - VERMELHO centralizado = "Desregistrar" (JÁ inscrito, torneio não iniciado). NUNCA clicar: cancela!
Daí a segurança: cor (laranja≠vermelho) + verificação-por-RESULTADO (register vira vermelho; enter
fecha o modal). O anti-sit-out usa o botão VERDE "Estou de volta" no canto inferior DIREITO.
"""
import cv2
import numpy as np

# Faixas HSV (OpenCV: H 0..179). Calibradas nos frames reais.
_ORANGE = ((8, 120, 120), (28, 255, 255))
_RED_LO = ((0, 120, 120), (7, 255, 255))
_RED_HI = ((160, 120, 120), (179, 255, 255))
_GREEN = ((40, 80, 80), (90, 255, 255))

_BAND_Y0 = 0.86          # rodapé: só abaixo de 86% da altura (os pills de ação ficam em fy~0.90-0.95;
                         # 0.86 descarta o brilho/placa do herói na mesa, que fica em fy~0.81)
_CENTER_TOL = 0.18       # |fx-0.5| <= tol  => "centralizado"
_PILL_RATIO = 1.6        # largura > altura*ratio => formato de pílula (evita ícones/quadrados)
_MIN_AREA = 1200


def _hsv(frame):
    return cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)


def _mask(hsv, rng):
    return cv2.inRange(hsv, np.array(rng[0], np.uint8), np.array(rng[1], np.uint8))


def _color_mask(frame, color):
    hsv = _hsv(frame)
    if color == 'orange':
        return _mask(hsv, _ORANGE)
    if color == 'red':
        return _mask(hsv, _RED_LO) | _mask(hsv, _RED_HI)
    if color == 'green':
        return _mask(hsv, _GREEN)
    raise ValueError('cor desconhecida: %r' % color)


def _bottom_pills(frame, color, *, y0=_BAND_Y0, min_area=_MIN_AREA, x_min=0.0, x_max=1.0):
    """Blobs da COR no rodapé, formato de pílula, ordenados por área (maior 1º)."""
    H, W = frame.shape[:2]
    m = _color_mask(frame, color)
    band = np.zeros((H, W), np.uint8)
    band[int(y0 * H):H, int(x_min * W):int(x_max * W)] = 255
    m = cv2.bitwise_and(m, band)
    cnts, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    out = []
    for c in cnts:
        a = cv2.contourArea(c)
        if a < min_area:
            continue
        x, y, w, h = cv2.boundingRect(c)
        if w < h * _PILL_RATIO:          # tem que ser mais largo que alto (pílula), não ícone
            continue
        cx, cy = x + w / 2.0, y + h / 2.0
        out.append(dict(bbox=(int(x), int(y), int(w), int(h)), area=float(a),
                        fx=cx / W, fy=cy / H))
    out.sort(key=lambda d: -d['area'])
    return out


def centered_pill(frame, *, tol=_CENTER_TOL):
    """O botão de ação do MODAL DE DETALHES: pílula LARANJA ou VERMELHA centralizada no rodapé.
    Devolve dict(color, bbox, fx, fy, area) ou None. (Na MESA os botões ficam nas laterais, não
    no centro em laranja/vermelho — então isto não dispara fora do modal.)"""
    for color in ('orange', 'red'):
        for b in _bottom_pills(frame, color):
            if abs(b['fx'] - 0.5) <= tol:
                b = dict(b); b['color'] = color
                return b
    return None


def detail_open(frame):
    """True se o modal 'Detalhes de Mesas' está aberto (um pill de ação centralizado no rodapé)."""
    return centered_pill(frame) is not None


def classify_registration(frame):
    """Estado do registro pelo pill central:
       'registered' (VERMELHO=Desregistrar, já inscrito) | 'actionable' (LARANJA=Registrar/Entrar) |
       'no_modal' (sem pill central = modal não aberto)."""
    p = centered_pill(frame)
    if p is None:
        return dict(state='no_modal', pill=None)
    return dict(state=('registered' if p['color'] == 'red' else 'actionable'), pill=p)


def find_estou_de_volta(frame, *, min_x_frac=0.60):
    """Botão VERDE 'Estou de volta' no canto inferior DIREITO (anti-sit-out). Devolve o blob ou None.
    Restrição x>=0.60 evita confundir com o 'Pagar X BB' (verde, mas CENTRALIZADO) da barra de ação."""
    for b in _bottom_pills(frame, 'green', min_area=1500, x_min=min_x_frac, x_max=1.0):
        return b
    return None


def read_pill_text(frame, pill, *, ocr=None):
    """BEST-EFFORT (diagnóstico/log): tenta ler o texto do pill. NUNCA é gate de decisão — o OCR do
    botão laranja é ruim. Devolve string (possivelmente vazia/ruidosa). `ocr` injetável p/ teste."""
    try:
        x, y, w, h = pill['bbox']
        crop = frame[max(0, y - 4):y + h + 4, max(0, x - 4):x + w + 4]
        g = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        g = cv2.resize(g, None, fx=3, fy=3, interpolation=cv2.INTER_CUBIC)
        _, th = cv2.threshold(g, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        th = cv2.copyMakeBorder(th, 12, 12, 12, 12, cv2.BORDER_CONSTANT, value=255)
        if ocr is None:
            from table_reading.ocr_runtime import image_to_string as ocr
        return (ocr(th, config='--psm 7') or '').strip()
    except Exception:
        return ''
