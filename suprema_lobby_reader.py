"""F28 — LEITOR (OCR) dos cartões do lobby da Suprema -> lista `cards` p/ o juiz de casamento.

Alimenta `suprema_lobby_match.match_lobby_card` SEM afrouxar: lê o que dá pra ler com
confiança e **deixa em branco o que não leu** (nome ilegível -> ''); o juiz é quem aborta em
ambiguidade. NUNCA inventa um campo.

Âncora: o rótulo **"Buy-in"** aparece 1× por cartão (image_to_data) — a faixa de mesa que
sobrepõe o lobby não tem esse rótulo, então sai de graça. Por cartão, lê por offset relativo
(calibrado nas fixtures `research/suprema_cocos/fixtures/lobby_1712/`):
  nome (faixa laranja ACIMA do rótulo) · buy-in (nº logo abaixo, upscale) · GTD (à direita) ·
  contagem "N/M" (abaixo). O cartão só entra na lista se o **buy-in** (chave de dinheiro) parseou.

LIMITE: calibrado numa amostra parcial (1ª fileira, 2 cartões, "Em andamento"); a face do cartão
**não mostra o horário de início** -> casar por nome+buy-in (horário quando a grade o tiver). OCR
é estágio IO (BLOQUEADO sem tesseract -> devolve []); a geometria/parse é testável sobre a fixture.
"""
from __future__ import annotations

import os
import re

# Caminhos do Tesseract (mesmos de suprema_results/suprema_bust).
_TESS = (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
         r"C:\Users\tacao\AppData\Local\Programs\Tesseract-OCR\tesseract.exe")

# Offsets (px) relativos ao rótulo "Buy-in" (x=bx, y=by, largura=bw), calibrados em lobby_1712.
_NAME_DY = (-46, -11)          # faixa do nome, acima do rótulo
_NAME_DX = 140                 # meia-largura horizontal da coluna do cartão (a partir do centro)
_BUYIN_BOX = (10, 20, 70, 58)  # (dx0,dy0,dx1,dy1) do VALOR do buy-in
_GTD_BOX = (120, 20, 300, 58)
_COUNT_BOX = (-45, 55, 150, 98)
_UPSCALE = 4                   # dígito do buy-in é pequeno/estilizado -> amplia p/ o OCR


def _tess():
    for c in _TESS:
        if os.path.exists(c):
            return c
    return None


def _to_int(s):
    m = re.search(r'\d+', str(s or ''))
    return int(m.group(0)) if m else None


def parse_money(s):
    """'50'->50 ; '50k'->50000 ; '1M'/'1.2M'->... ; '' / sem dígito -> None. PURA."""
    s = str(s or '').strip().lower().replace(' ', '').rstrip('.')
    m = re.match(r'^(\d+(?:[.,]\d+)?)([km]?)$', s)
    if not m:
        n = _to_int(s)
        return float(n) if n is not None else None
    val = float(m.group(1).replace(',', '.'))
    val *= {'k': 1_000, 'm': 1_000_000, '': 1}[m.group(2)]
    return val


def parse_count(s):
    """'12/34' -> (12, 34) ; sem o padrão -> None. PURA."""
    m = re.search(r'(\d+)\s*/\s*(\d+)', str(s or ''))
    return (int(m.group(1)), int(m.group(2))) if m else None


def read_cards(image_rgb, *, _ocr=None):
    """Lê os cartões do lobby (array/Imagem RGB) -> lista de dicts
    {name, buyin, gtd, count, registered, field}. Best-effort; NUNCA lança. Sem tesseract
    (e sem `_ocr` injetado) -> []. `_ocr` injetável p/ teste: (pytesseract_like) com
    image_to_data/image_to_string."""
    try:
        from PIL import Image
        import numpy as np
        if _ocr is not None:
            pt = _ocr
        else:
            import pytesseract as pt
            tc = _tess()
            if tc is None:
                return []
            pt.pytesseract.tesseract_cmd = tc
        im = image_rgb if isinstance(image_rgb, Image.Image) else Image.fromarray(np.asarray(image_rgb))
        im = im.convert('RGB')
    except Exception:
        return []

    W, H = im.size
    try:
        # psm 6 (bloco uniforme) acha o rótulo "Buy-in" na JANELA INTEIRA; psm 11/3/12 falham aqui
        # (segmentação esparsa perde o rótulo no frame grande). Calibrado em lobby_1712.
        data = pt.image_to_data(im, config='--psm 6', output_type=pt.Output.DICT)
    except Exception:
        return []

    # 1) palavras (p/ montar o nome por coluna) + 2) âncoras "Buy-in".
    # ATENÇÃO: no psm 6 o rótulo "Buy-in"/"Buyin" volta com conf 0 (quirk do tesseract) -> a
    # âncora é aceita em QUALQUER conf; o filtro de conf vale só p/ as palavras do nome.
    words, anchors = [], []
    n = len(data.get('text') or [])
    for i in range(n):
        t = (data['text'][i] or '').strip()
        if not t:
            continue
        try:
            conf = int(float(data['conf'][i]))
        except (TypeError, ValueError):
            conf = -1
        x, y, w, h = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
        if t.lower().replace(' ', '') in ('buy-in', 'buyin'):
            anchors.append((x, y, w, h))
        if conf >= 40:
            words.append((x, y, w, t))

    def _ocr_str(box, cfg, upscale=1):
        x0, y0, x1, y1 = (max(0, box[0]), max(0, box[1]), min(W, box[2]), min(H, box[3]))
        if x1 <= x0 or y1 <= y0:
            return ''
        crop = im.crop((x0, y0, x1, y1))
        if upscale > 1:
            crop = crop.resize(((x1 - x0) * upscale, (y1 - y0) * upscale), Image.LANCZOS)
        try:
            return ' '.join(pt.image_to_string(crop, config=cfg).split())
        except Exception:
            return ''

    cards = []
    for (bx, by, bw, bh) in anchors:
        cx = bx + bw // 2
        # nome: palavras na faixa laranja acima do rótulo, dentro da coluna do cartão.
        # guarda à esquerda (x >= bx-30) descarta o ícone de ficha/moeda no canto do cartão.
        nm = [(x, t) for (x, y, w, t) in words
              if by + _NAME_DY[0] <= y <= by + _NAME_DY[1]
              and x >= bx - 30 and (x + w // 2) <= cx + _NAME_DX]
        name = ' '.join(t for _, t in sorted(nm)).strip()
        buyin = parse_money(_ocr_str(
            (bx + _BUYIN_BOX[0], by + _BUYIN_BOX[1], bx + _BUYIN_BOX[2], by + _BUYIN_BOX[3]),
            '--psm 7 -c tessedit_char_whitelist=0123456789', upscale=_UPSCALE))
        if buyin is None:
            continue                                   # sem a chave de dinheiro -> NÃO entra (não chuta)
        gtd = parse_money(_ocr_str(
            (bx + _GTD_BOX[0], by + _GTD_BOX[1], bx + _GTD_BOX[2], by + _GTD_BOX[3]),
            '--psm 7 -c tessedit_char_whitelist=0123456789.,kKmM'))
        # psm 11 é mais estável no "N/M" que o psm 7 (preserva a barra). O 'registered' pode
        # vir inflado por 1 dígito do ÍCONE de jogador à esquerda -> é best-effort e flagado;
        # o 'field' (depois da barra) é confiável. Contagem é informativa, NÃO é chave de casamento.
        cnt = parse_count(_ocr_str(
            (bx + _COUNT_BOX[0], by + _COUNT_BOX[1], bx + _COUNT_BOX[2], by + _COUNT_BOX[3]),
            '--psm 11 -c tessedit_char_whitelist=0123456789/'))
        cards.append({
            'name': name, 'buyin': buyin, 'gtd': gtd,
            'count': ('%d/%d' % cnt if cnt else None),
            'registered': (cnt[0] if cnt else None),   # best-effort (ver nota do ícone)
            'registered_trusted': False,               # NUNCA confiar no 'registered' p/ decisão
            'field': (cnt[1] if cnt else None),         # confiável
            'anchor_x': cx,                            # só p/ log/depuração; NUNCA p/ casar
        })
    return cards
