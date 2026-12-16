"""GALERIA DE PRÊMIOS (Eduardo 29/11): quando o Henrique detecta a tela de CLASSIFICAÇÃO (fim/deal de
torneio), SALVA um PRINT da premiação numa pasta durável p/ o Eduardo guardar. Engancha no `on_bust` do
`suprema_bust` — a detecção do pop-up "CLASSIFICAÇÃO" já existe e é confiável (_is_classificacao=True na
captura real). Best-effort: NUNCA derruba o jogo; cooldown anti-duplicata (o pop-up fica vários segundos
na tela e o vigia varre a cada período).

TELA CHEIA (Eduardo 16/12, F5): o print passa a capturar o MONITOR PRINCIPAL INTEIRO, não o recorte do
client de UMA janela da Suprema. Assim a tela de CLASSIFICAÇÃO/premiação sai completa (não recortada na
moldura de uma mesa). O `hwnd` deixa de reger a geometria — serve só de sinal "há jogo"; a geometria é a
do monitor principal. `tile` segue como fallback; a ASSINATURA e a injeção de `_grab`/`_rect` (testes)
são preservadas."""
from __future__ import annotations

import os
import time

_last_save = [0.0]
COOLDOWN_S = 20.0          # não salva 2 prints do MESMO pop-up (ele fica na tela segundos)


def _primary_monitor_rect():
    """(left, top, w, h) do MONITOR PRINCIPAL em px físicos (DPI-aware se o processo for). Origem (0,0).
    Best-effort via GetSystemMetrics; falha -> (0, 0, 0, 0) (o chamador cai no ImageGrab sem bbox)."""
    try:
        import ctypes
        u = ctypes.windll.user32
        try:
            u.SetProcessDPIAware()
        except Exception:
            pass
        return 0, 0, int(u.GetSystemMetrics(0)), int(u.GetSystemMetrics(1))
    except Exception:
        return 0, 0, 0, 0


def save_prize_shot(base, *, hwnd=None, tile=None, _grab=None, _rect=None, now=None, cooldown=COOLDOWN_S):
    """Salva o print da premiação em <base>/premios/premio_AAAAMMDD_HHMMSS.png.

    Captura a TELA CHEIA do monitor principal quando há jogo (`hwnd` presente) — não o recorte de uma
    janela. Se não houver como capturar a tela, usa o `tile` (crop do pop-up do on_bust) como fallback.
    `_rect`/`_grab` são injetáveis (testes): `_rect` fixa o retângulo; `_grab(left, top, w, h)` substitui
    o ImageGrab. Devolve o caminho salvo, ou None (cooldown/erro/sem imagem). PURA salvo o relógio/disco."""
    now = time.time() if now is None else now
    if now - _last_save[0] < cooldown:
        return None
    try:
        import numpy as np
        from PIL import Image
        img = None
        if hwnd is not None or _grab is not None or _rect is not None:
            # TELA CHEIA do monitor principal, salvo rect injetado explicitamente (teste).
            if _rect is not None:
                left, top, w, h = _rect
            else:
                left, top, w, h = _primary_monitor_rect()
            if _grab is not None:
                img = _grab(left, top, w, h)
            elif _rect is not None:
                if w and h and w > 0 and h > 0:
                    from PIL import ImageGrab
                    img = ImageGrab.grab(bbox=(left, top, left + w, top + h)).convert('RGB')
            else:
                from PIL import ImageGrab
                # bbox=None => monitor PRINCIPAL inteiro (all_screens=False: só o principal, decisão do Eduardo).
                if w and h and w > 0 and h > 0:
                    img = ImageGrab.grab(bbox=(left, top, left + w, top + h)).convert('RGB')
                else:
                    img = ImageGrab.grab().convert('RGB')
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
