"""Detector + watcher do modal de ADD-ON/RE-ENTRADA da Suprema (Eduardo 24/11 — "ensinar o Henrique
a fazer o add-on"). Add-on é habilitado ~5min antes de fechar o late reg; sobe um DRAWER à direita
da mesa com: "Entradas X/Y", o custo (ex. "30,00" + ícone de ficha) e um BOTÃO VERMELHO circular
"add-on/re-entrada" no rodapé. POLÍTICA: confirmar o add-on simples; fichas = play money.

CAPTURADO AO VIVO 24/11 (janela 897x798): o botão vermelho fica no CANTO INFERIOR-DIREITO e, numa
janela ESTREITA, aparece CORTADO pela borda (centro fora da janela) — por isso o detector marca
`clipped` e NÃO deixa clicar (clique na beirada é não-confiável); o agente deve ALARGAR a janela
antes. Detecção por OCR (keyword do drawer) + blob VERMELHO circular na faixa direita. READ-ONLY."""
from __future__ import annotations

import os
import re
import time

import cv2
import numpy as np

# padrão "Entradas X/Y" (ex. "1.932/2.223"). ATENÇÃO: o ratio SOZINHO é FRÁGIL — "15/16"
# (contagem de mesas/registro no painel) e níveis de blind "15/30" também casam. Nunca basta
# por si só (ver _addon_text_signal). Mantido só como SINAL CORROBORANTE do drawer.
_RATIO_RE = re.compile(r"\d[.\d]*\s*/\s*\d[.\d]*")
# custo do add-on (ex. "30,00") — vírgula decimal BR. Âncora que distingue o DRAWER real
# ("Entradas X/Y" + custo) do "15/16" solto do painel. Espelha o rigor do PPPoker, que exige
# "Fichas PP" além do texto de add-on (addon_runner.detect_addon_popup).
_COST_RE = re.compile(r"\d+,\d{2}")

try:
    import pytesseract
    import shutil
    # Inclui o path PER-USER (instalação "só para mim" em LOCALAPPDATA) — sem ele o OCR do
    # add-on falhava EM SILÊNCIO e o add-on nunca era detectado, enquanto o binder (que já
    # tinha esse path) seguia funcionando. shutil.which cobre instalação no PATH.
    for _p in (r'C:\Program Files\Tesseract-OCR\tesseract.exe',
               r'C:\Program Files (x86)\Tesseract-OCR\tesseract.exe',
               os.path.join(os.environ.get('LOCALAPPDATA', ''),
                            r'Programs\Tesseract-OCR\tesseract.exe'),
               shutil.which('tesseract') or ''):
        if _p and os.path.exists(_p):
            pytesseract.pytesseract.tesseract_cmd = _p
            break
except Exception:                                       # pragma: no cover
    pytesseract = None

__all__ = ["detect_addon", "confirm_addon_click", "watch_and_addon"]


def _win_rect(hwnd):
    """Rect EXTERNO da janela (left,top,right,bottom) via user32, ou None."""
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if ctypes.windll.user32.GetWindowRect(int(hwnd), ctypes.byref(r)):
            return (r.left, r.top, r.right, r.bottom)
    except Exception:
        pass
    return None


def _resize_width(hwnd, new_w):
    """Muda só a LARGURA da janela (mantém posição/altura). Devolve a largura anterior ou None."""
    r = _win_rect(hwnd)
    if not r:
        return None
    import ctypes
    left, top, right, bottom = r
    old_w, h = right - left, bottom - top
    SWP_NOZORDER, SWP_NOACTIVATE = 0x0004, 0x0010
    ctypes.windll.user32.SetWindowPos(int(hwnd), 0, left, top, int(new_w), h,
                                      SWP_NOZORDER | SWP_NOACTIVATE)
    return old_w

# keywords que identificam o DRAWER de add-on/re-entrada (na faixa direita da mesa)
_KW = ("entradas", "add-on", "add on", "addon", "re-entrada", "reentrada", "adicional", "opcional")


def _addon_text_signal(txt: str) -> bool:
    """Assinatura de TEXTO do drawer de add-on/re-entrada a partir do OCR da faixa direita.

    REGRA (FIX-5, 11/12): o padrão "X/Y" (_RATIO_RE) NUNCA basta sozinho. "15/16"
    (contagem de mesas/registro no painel) e níveis de blind ("15/30") casavam com o
    regex e davam FALSO-POSITIVO — [[nvt-addon-falso-positivo-ratio-0212]]. Antes, qualquer
    ratio solto + um blob vermelho qualquer (botão fechar/notificação) virava detecção falsa.

    Agora, espelhando o rigor do PPPoker (addon_runner.detect_addon_popup — texto de add-on
    + "Fichas PP" + botão, sem ratio), o drawer é aceito por TEXTO quando:
      (a) há KEYWORD do drawer (_KW) legível — sinal forte e direto; OU
      (b) há "X/Y" (_RATIO_RE) ANCORADO por um custo "NN,NN" (_COST_RE) na MESMA faixa —
          o custo do add-on é o que o painel "15/16" não tem. (A keyword "Entradas" é
          OCR-instável no drawer real — fixture drawer_clipped.png lê só o ratio+custo —
          por isso o caminho (b) é necessário e não pode cair no ratio puro.)
    O blob VERMELHO do botão continua EXIGIDO à parte (detect_addon), nunca dispensado."""
    has_kw = any(k in txt for k in _KW)
    has_ratio = bool(_RATIO_RE.search(txt))
    has_cost = bool(_COST_RE.search(txt))
    return has_kw or (has_ratio and has_cost)


def _ocr_lower(gray, psm=4):
    """OCR com threshold binário (o texto do drawer é claro sobre painel escuro -> binariza bem)."""
    if pytesseract is None:
        return ""
    try:
        _, th = cv2.threshold(gray, 110, 255, cv2.THRESH_BINARY)
        return " ".join(pytesseract.image_to_string(th, config="--psm %d" % psm).split()).lower()
    except Exception:
        return ""


def _red_button(frame, x_from):
    """Maior blob VERMELHO (o botão de add-on) na faixa direita x>=x_from. Retorna
    (cx, cy, w, h, touches_right) ou None. `touches_right`=o blob encosta na borda direita
    (botão CORTADO -> centro real fora da janela)."""
    b = frame[:, :, 0].astype(int)
    g = frame[:, :, 1].astype(int)
    r = frame[:, :, 2].astype(int)
    red = ((r > 170) & (r - g > 55) & (r - b > 55)).astype(np.uint8) * 255
    red[:, :x_from] = 0
    cs, _ = cv2.findContours(red, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    fh, fw = frame.shape[:2]
    best = None
    for c in cs:
        x, y, w, h = cv2.boundingRect(c)
        if w >= 10 and h >= 22 and cv2.contourArea(c) > 180 and 0.25 <= w / float(h) <= 2.4:
            if best is None or y > best[1]:              # botão fica no RODAPÉ do drawer
                best = (x + w // 2, y + h // 2, w, h, (x + w) >= fw - 2)
    return best


def detect_addon(frame) -> dict:
    """Detecta o drawer de add-on. Retorna:
      detected  (bool): drawer de add-on presente (keyword + botão vermelho).
      clickable (bool): o botão está INTEIRO na janela (seguro clicar).
      clipped   (bool): o botão está cortado pela borda (janela estreita -> alargar antes).
      confirm   ((fx,fy)|None): fração do centro do botão (só confiável se clickable).
      raw       (str): OCR da faixa direita (debug)."""
    fh, fw = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    xr = int(fw * 0.74)
    txt = _ocr_lower(gray[:, xr:])
    # assinatura do drawer: keyword de add-on OU "X/Y" ANCORADO por custo (ratio solto NUNCA
    # basta — mata o falso-positivo "15/16"). Blob vermelho segue exigido abaixo. Ver FIX-5.
    sig = _addon_text_signal(txt)
    btn = _red_button(frame, xr) if sig else None
    clipped = bool(btn and btn[4])
    confirm = (btn[0] / fw, btn[1] / fh) if btn else None
    return dict(detected=bool(sig and btn), clickable=bool(btn and not clipped),
                clipped=clipped, confirm=confirm, raw=txt[:120])


def detect_addon_tiles(frame):
    """Varre o drawer de add-on em CADA tile (coluna) de uma janela MULTI-MESA, não só na mesa
    mais à direita (bug: detect_addon só olha os 26% direitos do frame INTEIRO -> em 3/4 mesas
    só enxerga a última). O nº de colunas é deduzido do próprio frame — fw/(fh*0.5625) — igual a
    suprema_click.columns_from_size (cada mesa é um retrato 9:16). Recorta cada tile e roda o
    detect_addon JÁ EXISTENTE nele; a 'confirm' volta RELATIVA AO TILE (p/ frac_to_screen_room),
    e cada detecção leva 'col' (0-based) e 'n_cols'. Devolve a LISTA das mesas com add-on (vazia
    se nenhuma). 1 coluna -> delega ao detect_addon no frame inteiro (col=0). PURO/TESTÁVEL."""
    fh, fw = frame.shape[:2]
    col_w = fh * 0.5625
    n = max(1, int(round(fw / col_w))) if col_w > 0 else 1
    if n == 1:
        d = detect_addon(frame)
        return [dict(d, col=0, n_cols=1)] if d.get("detected") else []
    cell_w = fw / n
    tw = min(int(round(cell_w)), int(round(fh * 0.5625)))   # largura do retrato dentro da coluna
    out = []
    for i in range(n):
        tx = int(round(i * cell_w + (cell_w - tw) / 2.0))   # retrato CENTRADO (idem _tile_rect)
        crop = frame[:, tx:tx + tw]
        d = detect_addon(crop)
        if d.get("detected"):
            out.append(dict(d, col=i, n_cols=n))
    return out


def _click_arbitrated(C, x, y, log):
    """Clica (x,y) por SendInput SOB o árbitro de cursor (click_lock) — NÃO colide com o PPPoker.
    Devolve True se clicou; False se o cursor estava ocupado (ClickBusy) ou a chamada falhou."""
    try:
        from click_arbiter import click_lock, ClickBusy
    except Exception:
        click_lock = ClickBusy = None
    try:
        if click_lock is not None:
            with click_lock():
                C._click_sendinput(x, y)
        else:
            C._click_sendinput(x, y)
        return True
    except Exception as e:
        if ClickBusy is not None and isinstance(e, ClickBusy):
            log("[ADDON] cursor ocupado (outra plataforma) -> pulo o clique")
        else:
            log("[ADDON] clique falhou: %s" % e)
        return False


def _save_addon_evidence(hwnd, C, x, y, det, *, armed, log):
    """PROVA do clique de add-on (Eduardo 02/12: add-on 'clicou' mas NÃO fez -> fecha 'falta validar
    clique'). Captura a janela com o PONTO de clique MARCADO (cruz vermelha) + os dados da detecção,
    p/ comparar onde o clique cai vs o botão REAL do drawer. Igual aos click_shots das ações. Best-effort,
    cap de arquivos, NUNCA derruba o watcher. Desliga com NVT_ADDON_SHOTS=0."""
    try:
        if os.environ.get('NVT_ADDON_SHOTS', '1') == '0':
            return
        from PIL import ImageGrab, ImageDraw
        left, top, w, h = C.client_rect_screen(hwnd)
        if w <= 0 or h <= 0:
            return
        img = ImageGrab.grab(bbox=(left, top, left + int(w), top + int(h)), all_screens=True).convert('RGB')
        d = ImageDraw.Draw(img)
        px, py = int(x - left), int(y - top)              # ponto de clique relativo ao client capturado
        r = 18
        d.ellipse((px - r, py - r, px + r, py + r), outline=(255, 0, 0), width=4)
        d.line((px - r, py, px + r, py), fill=(255, 0, 0), width=3)
        d.line((px, py - r, px, py + r), fill=(255, 0, 0), width=3)
        tag = "CLICOU" if armed else "DRY"
        d.text((6, 6), "ADDON %s client=%dx%d n_cols=%s col=%s clickable=%s clipped=%s confirm=%s raw=%s"
               % (tag, int(w), int(h), det.get('n_cols', 1), det.get('col', 0), det.get('clickable'),
                  det.get('clipped'), det.get('confirm'), (det.get('raw') or '')[:50]), fill=(255, 255, 0))
        out_dir = os.path.join('logs', 'addon_shots')
        os.makedirs(out_dir, exist_ok=True)
        try:                                              # cap: mantém ~40 arquivos mais recentes
            fs = sorted((os.path.join(out_dir, f) for f in os.listdir(out_dir) if f.endswith('.png')),
                        key=os.path.getmtime)
            for old in fs[:-39]:
                try:
                    os.remove(old)
                except Exception:
                    pass
        except Exception:
            pass
        fn = os.path.join(out_dir, 'addon_%s_%s.png' % (time.strftime('%Y%m%d_%H%M%S'), tag))
        img.save(fn)
        log("[ADDON] evidência salva: %s (ponto de clique marcado)" % fn)
    except Exception:
        pass


def confirm_addon_click(hwnd, C, det, *, armed=False, widen_px=240, log=print, grab_detect=None):
    """EXECUTOR do clique de ADD-ON/re-entrada para UMA detecção `det` (saída de detect_addon).
    Se o botão está CORTADO (`clipped`) por janela estreita e estamos `armed`, ALARGA a janela
    (+`widen_px`), re-detecta via `grab_detect()` (que devolve (frame, det)), clica e RESTAURA a
    largura — assim o Henrique IDENTIFICA e CLICA mesmo em janela estreita. Respeita o ÁRBITRO DE
    CURSOR (click_lock). Em DRY (armed=False) só loga. Devolve True se de fato clicou. A POLÍTICA
    (fazer o add-on?) é decidida ANTES, no núcleo puro reentry_policy; aqui é só a mão-de-obra."""
    restore_w = None
    # botão cortado pela janela estreita -> alarga p/ caber e re-detecta (só quando vai clicar).
    if (det.get("clipped") and not det.get("clickable") and armed and grab_detect is not None
            and det.get("n_cols", 1) == 1):              # alargar janela só faz sentido em 1 mesa
        outer = _win_rect(hwnd)
        if outer:
            restore_w = outer[2] - outer[0]
            log("[ADDON] %s botão cortado — alargando janela +%dpx p/ clicar."
                % (time.strftime("%H:%M:%S"), widen_px))
            _resize_width(hwnd, restore_w + widen_px)
            time.sleep(0.4)
            try:
                _frame, det = grab_detect()
            except Exception:
                pass
    clicked = False
    try:
        if det.get("clickable") and det.get("confirm"):
            fx, fy = det["confirm"]
            _col, _ncols = det.get("col", 0), det.get("n_cols", 1)
            if _ncols > 1:                               # multi-mesa: ancora a fração NO TILE certo
                x, y = C.frac_to_screen_room(hwnd, fx, fy, _col, _ncols)
            else:
                x, y = C.frac_to_screen(hwnd, fx, fy)
            log("[ADDON] %s drawer detectado -> add-on (%d,%d)%s"
                % (time.strftime("%H:%M:%S"), x, y, "" if armed else " [DRY]"))
            _save_addon_evidence(hwnd, C, x, y, det, armed=armed, log=log)   # PROVA onde o clique cai
            if armed and _click_arbitrated(C, x, y, log):
                clicked = True
                log("[ADDON] >>> CLIQUE add-on executado.")
        elif det.get("clipped"):
            log("[ADDON] %s botão cortado e não consegui alargar — ALARGUE a janela manualmente."
                % time.strftime("%H:%M:%S"))
    finally:
        if restore_w is not None:                        # restaura a largura original da janela
            time.sleep(0.2)
            _resize_width(hwnd, restore_w)
    return clicked


def watch_and_addon(hwnd, C, *, armed=False, timeout_s=480.0, poll_s=1.5, cooldown_s=40.0,
                    widen_px=240, on_save=None, stop=None):
    """Vigia a janela, detecta o add-on e clica o botão. `C`=suprema_click. Se o botão estiver
    CORTADO por janela estreita (`clipped`), ALARGA a janela temporariamente (+`widen_px`), re-detecta,
    clica e RESTAURA a largura — assim o Henrique IDENTIFICA e CLICA mesmo em janela estreita (Eduardo
    24/11). `on_save(frame)` opcional. Para em `stop` (Event)."""
    from PIL import ImageGrab
    t0 = time.time()
    last = 0.0

    def _grab_detect():
        left, top, w, h = C.client_rect_screen(hwnd)
        img = ImageGrab.grab(bbox=(left, top, left + w, top + h), all_screens=True)
        fr = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)
        return fr, detect_addon(fr)

    while (stop is None or not stop.is_set()) and time.time() - t0 < timeout_s:
        try:
            frame, d = _grab_detect()
        except Exception as e:
            frame, d = None, dict(detected=False, clickable=False, clipped=False, confirm=None,
                                  raw="erro:%s" % e)
        if d["detected"] and on_save and frame is not None:
            try:
                on_save(frame)
            except Exception:
                pass
        if d["detected"] and (time.time() - last) > cooldown_s:
            # Reusa o EXECUTOR único (alarga-se cortado + clique arbitrado + restaura). Mesmo motor
            # usado pelo vigia unificado reentry_watcher -> uma só regra de clique de add-on.
            confirm_addon_click(hwnd, C, d, armed=armed, widen_px=widen_px,
                                log=lambda m: print(m, flush=True), grab_detect=_grab_detect)
            last = time.time()
        time.sleep(poll_s)
