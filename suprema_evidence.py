"""GRAVADOR DE EVIDÊNCIA DE CLIQUE (Eduardo 29/11: "pare de achar, valide de verdade"). A cada clique do
agente, salva o SCREENSHOT da janela com o(s) PONTO(S) EXATO(S) que ele clicou desenhado(s) — usando a
MESMA função de geometria do executor (frac_to_screen_room), então o que a imagem mostra é LITERALMENTE
onde o cursor foi. Isso dá PROVA de onde o clique cai vs onde o botão está (barra de ação no momento do
clique), em vez de hipótese. Best-effort: nunca derruba o jogo; cap de arquivos p/ não encher o disco."""
from __future__ import annotations

import os
import time

_COLORS = [(255, 0, 0), (0, 160, 255), (255, 165, 0), (0, 220, 0), (255, 0, 255)]


def click_points_screen(plan, hwnd, room_index, n_rooms):
    """Os pontos de TELA que o executor vai clicar p/ este plano — reusa EXATAMENTE a geometria do
    suprema_click (build_sequence + frac_to_screen_room). Lista de (x, y) em coords de tela."""
    import suprema_click as C
    seq = C.build_sequence(plan)
    return [C.frac_to_screen_room(hwnd, fx, fy, int(room_index or 0), int(n_rooms or 1)) for (fx, fy) in seq]


def annotate(img, points_client, label=''):
    """Desenha os pontos (coords de CLIENTE, relativas ao canto da imagem) + rótulo. PURA (recebe/devolve
    um PIL.Image). Alvo = círculo + mira na cor da ordem do clique (1º vermelho, 2º azul...)."""
    from PIL import ImageDraw
    d = ImageDraw.Draw(img)
    for i, (x, y) in enumerate(points_client):
        col = _COLORS[i % len(_COLORS)]
        rr = 13
        d.ellipse([x - rr, y - rr, x + rr, y + rr], outline=col, width=4)
        d.line([x - rr, y, x + rr, y], fill=col, width=2)
        d.line([x, y - rr, x, y + rr], fill=col, width=2)
        d.text((x + rr + 2, y - 6), str(i + 1), fill=col)
    if label:
        d.rectangle([0, 0, 8 * len(label) + 8, 16], fill=(0, 0, 0))
        d.text((4, 2), label, fill=(255, 255, 0))
    return img


def save_click_shot(hwnd, plan, room_index, n_rooms, meta, *, outdir=os.path.join('logs', 'click_shots'),
                    _grab=None, _rect=None, max_files=120):
    """Captura a JANELA e salva com os pontos de clique marcados. meta: dict (ex.: act/tag/tocall/turn).
    Devolve o caminho salvo (ou None). Best-effort, nunca lança p/ fora."""
    try:
        import suprema_click as C
        screens = click_points_screen(plan, hwnd, room_index, n_rooms)
        if _rect is not None:
            left, top, w, h = _rect
        else:
            left, top, w, h = C.client_rect_screen(hwnd)
        if _grab is not None:
            img = _grab(left, top, w, h)
        else:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=(left, top, left + w, top + h)).convert('RGB')
        pts_client = [(sx - left, sy - top) for (sx, sy) in screens]
        label = '%s %s to_call=%s turn=%s' % (meta.get('tag', ''), (meta.get('act') or ''),
                                              meta.get('tocall'), meta.get('turn'))
        annotate(img, pts_client, label=label[:40])
        os.makedirs(outdir, exist_ok=True)
        # cap: se já há >=max_files, não grava mais (evita encher disco em sessão longa)
        try:
            if len([f for f in os.listdir(outdir) if f.endswith('.png')]) >= max_files:
                return None
        except Exception:
            pass
        name = '%s_%s_%s.png' % (meta.get('tagfs', 'c'), time.strftime('%H%M%S'), (meta.get('act') or 'x'))
        path = os.path.join(outdir, name)
        img.save(path)
        return path
    except Exception:
        return None


_BOX_COLORS = {'green': (0, 220, 0), 'orange': (255, 165, 0), 'red': (255, 0, 0),
               'purple': (190, 80, 230)}


def save_abstain_shot(hwnd, det, meta, *, outdir=os.path.join('logs', 'vision_abstain'),
                      _grab=None, _rect=None, max_files=60):
    """EVIDÊNCIA DE ABSTENÇÃO DA VISÃO (Eduardo 02/12 "aproveitar a sessão viva p/ achar bug"): quando a
    guarda de pré-clique ABSTÉM de uma ação NÃO-fold (raise/check/call/all_in — as caras), salva o
    SCREENSHOT da janela desenhando as CAIXAS que o window_detect encontrou (se alguma) + state/why.
    Prova se a barra de ação ESTAVA na tela (falso-negativo da visão -> achado [1]/[2]) ou não era mesmo a
    vez (state=NONE legítimo). Best-effort, nunca derruba o jogo; cap de arquivos. Devolve o caminho/None."""
    try:
        import suprema_click as C
        if _rect is not None:
            left, top, w, h = _rect
        else:
            left, top, w, h = C.client_rect_screen(hwnd)
        if _grab is not None:
            img = _grab(left, top, w, h)
        else:
            from PIL import ImageGrab
            img = ImageGrab.grab(bbox=(left, top, left + w, top + h)).convert('RGB')
        from PIL import ImageDraw
        d = ImageDraw.Draw(img)
        boxes = (det or {}).get('boxes') or []
        for b in boxes:                                      # desenha o que a visão VIU (se viu algo)
            try:
                x, y, bw, bh = b.get('box')
                col = _BOX_COLORS.get(b.get('color'), (0, 160, 255))
                d.rectangle([x, y, x + bw, y + bh], outline=col, width=3)
            except Exception:
                pass
        state = (det or {}).get('state')
        why = meta.get('why') or (det or {}).get('reason') or ''
        nb = (det or {}).get('n_boxes', len(boxes))
        label = ('ABSTAIN act=%s state=%s why=%s n_box=%s' % (meta.get('act'), state, why, nb))[:80]
        d.rectangle([0, 0, 8 * len(label) + 8, 16], fill=(0, 0, 0))
        d.text((4, 2), label, fill=(255, 255, 0))
        os.makedirs(outdir, exist_ok=True)
        try:
            if len([f for f in os.listdir(outdir) if f.endswith('.png')]) >= max_files:
                return None                                  # cap: não enche o disco em sessão longa
        except Exception:
            pass
        name = '%s_%s_%s.png' % (meta.get('tagfs', 'c'), time.strftime('%H%M%S'), (meta.get('act') or 'x'))
        path = os.path.join(outdir, name)
        img.save(path)
        return path
    except Exception:
        return None
