"""GALERIA DE PRÊMIOS (Eduardo 29/11): quando o Henrique detecta a tela de CLASSIFICAÇÃO (fim/deal de
torneio), SALVA um PRINT da premiação numa pasta durável p/ o Eduardo guardar. Engancha no `on_bust` do
`suprema_bust` — a detecção do pop-up "CLASSIFICAÇÃO" já existe e é confiável (_is_classificacao=True na
captura real). Best-effort: NUNCA derruba o jogo; cooldown anti-duplicata (o pop-up fica vários segundos
na tela e o vigia varre a cada período)."""
from __future__ import annotations

import os
import time

_last_save = [0.0]
COOLDOWN_S = 20.0          # não salva 2 prints do MESMO pop-up (ele fica na tela segundos)


def save_prize_shot(base, *, hwnd=None, tile=None, _grab=None, _rect=None, now=None, cooldown=COOLDOWN_S):
    """Salva o print da premiação em <base>/premios/premio_AAAAMMDD_HHMMSS.png. Prefere a JANELA inteira
    (hwnd) p/ pegar o pop-up completo; se não houver hwnd, usa o `tile` (crop do pop-up do on_bust).
    Devolve o caminho salvo, ou None (cooldown/erro/sem imagem). PURA salvo o relógio e o disco."""
    now = time.time() if now is None else now
    if now - _last_save[0] < cooldown:
        return None
    try:
        import numpy as np
        from PIL import Image
        img = None
        if hwnd is not None or _grab is not None or _rect is not None:
            if _rect is not None:
                left, top, w, h = _rect
            else:
                import suprema_click as C
                left, top, w, h = C.client_rect_screen(hwnd)
            if w and h and w > 0 and h > 0:
                if _grab is not None:
                    img = _grab(left, top, w, h)
                else:
                    from PIL import ImageGrab
                    img = ImageGrab.grab(bbox=(left, top, left + w, top + h)).convert('RGB')
        if img is None and tile is not None:
            img = Image.fromarray(np.asarray(tile).astype('uint8')[..., :3])
        if img is None:
            return None
        outdir = os.path.join(base or '.', 'premios')
        os.makedirs(outdir, exist_ok=True)
        path = os.path.join(outdir, 'premio_%s.png' % time.strftime('%Y%m%d_%H%M%S', time.localtime(now)))
        img.save(path)
        _last_save[0] = now
        return path
    except Exception:
        return None
