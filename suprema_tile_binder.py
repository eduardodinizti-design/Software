"""BINDING roomID -> MESA REAL na tela, ANCORADO NA VISÃO (não em palpite de ordem nem em colunas
iguais). Resolve o bug ao vivo 28/11: no multi-mesa da Suprema a janela NÃO são N retratos 9:16
iguais — é **[Lobby (esquerda) | mesa LARGA | mesa LARGA | ...]**, mesas ovais landscape (~550-623px),
com o Lobby ocupando uma coluna à esquerda. O modelo antigo (N colunas iguais a partir de x=0) punha
a coluna 0 SOBRE o Lobby -> o clique de Fold caía no chat do Lobby.

SOLUÇÃO (agnóstica a layout): LOCALIZAR cada mesa pelo **ID impresso no feltro** (texto cinza
"ID: 112814625_<sala>_<x>" no rodapé de cada mesa). Varremos faixas do rodapé, lemos os IDs por OCR,
agrupamos os fragmentos de cada mesa (x-proximidade) e viramos cada grupo numa REGIÃO de mesa. O
Lobby é excluído NATURALMENTE (não tem ID de mesa no feltro). Casamos roomID(stream) -> mesa pela
maior subcadeia comum (LCS) entre o token da MESA do stream e os dígitos lidos (robusto a ruído/OCR
fragmentado). Daí publicamos o RECT REAL de cada mesa (frações do client) no suprema_click, que passa
a clicar na geometria REAL — e, se nenhuma mesa casar, roomID -> None (o agente ABSTÉM, nunca chuta).

Camadas:
  - PURAS/testáveis: _mid_token / _lcs_len / cluster_fragments / boxes_from_fragments /
    match_rooms_to_boxes / rects_from_boxes (casam e geometrizam sem tocar tela/OCR).
  - IO: detect_table_boxes(PIL img) faz o OCR por faixas; read_table_boxes(hwnd) captura + OCR.
  - TileBinder: cacheia o mapa, re-liga quando a grade muda e PUBLICA os rects reais no suprema_click.

Compat: _mid_token / _matches / match_rooms_to_columns seguem existindo (usados por testes e lógica
pura herdada); o novo caminho de VISÃO é por BOXES (detecção por ID), não por colunas fixas.
"""
from __future__ import annotations
import re

_TOKENS = re.compile(r"\d{5,}")
_NONDIGIT = re.compile(r"\D")

# --- parâmetros de detecção (frações do CLIENT) --------------------------------------------------
# faixas verticais onde o ID da mesa aparece no rodapé do feltro. Várias faixas ESTREITAS (robustas a
# enquadramento: janela cheia ~fy0.86, capturas recortadas mais embaixo). Estreitas de propósito: uma
# faixa larga pega linhas MAIS BRILHANTES (blinds/stacks) que dominam o contraste e somem o ID fraco.
ID_BAND_CENTERS = (0.865, 0.805, 0.930, 0.955)
ID_BAND_HALF = 0.018
CLUSTER_GAP_FRAC = 0.11        # fragmentos a <= isto (em x, frac) são a MESMA mesa
MIN_ID_DIGITS = 10             # grupo com menos dígitos que isto NÃO é mesa (exclui "ID:41157" do Lobby)
MATCH_MIN_LCS = 7             # LCS mínima (dígitos) p/ casar roomID<->mesa (abaixo disso = sem casar)
# PISO de EVIDÊNCIA p/ a completagem por ELIMINAÇÃO (NÃO é o limiar primário acima): quando sobra
# EXATAMENTE 1 sala e EXATAMENTE 1 box (nº de boxes == nº de salas, o resto já casou forte), o par
# forçado só é aceito se o box for o ARGMAX da sala (melhor box de TODOS) E a LCS >= este piso. Nasce
# de pixel real (28/11): a mesa da DIREITA tem o ID no feltro apagado/cinza e o OCR troca ~1 dígito do
# token do torneio -> LCS cai p/ 6 e o par honesto (6) fica 1 abaixo do limiar primário (7). 5 dígitos
# contíguos de um token de 8 ainda são SINAL (62%), não ruído, e só valem sob o forte prior de contagem
# (exatamente 1 sobra de cada) -> NÃO baixa o limiar geral, só desempata a ÚLTIMA mesa forçada.
MATCH_ELIM_MIN_LCS = 5


# ----------------------------- PURAS: tokens e casamento herdado ---------------------------------
def _mid_token(id_str):
    """Token da MESA de um roomID/ID de feltro LIMPO. '<torneio>_<TABELA>_<seat>' -> a TABELA (meio).
    Sem a estrutura de 3 partes, cai no maior número. NÃO usar no OCR cru (ruído)."""
    if not id_str:
        return ""
    s = str(id_str)
    parts = [p for p in re.split(r"[_\s]+", s) if p.isdigit()]
    if len(parts) >= 3:
        return parts[1]
    nums = _TOKENS.findall(s)
    return max(nums, key=len) if nums else ""


def _matches(col_ocr, room):
    """(HERDADO) A sala do stream casa com o OCR de uma coluna por SUBSTRING exata do token da mesa
    nos dígitos. Mantido p/ compat; o caminho novo usa LCS (tolerante a OCR fragmentado)."""
    tok = _mid_token(room)
    if not tok or len(tok) < 6:
        return False
    digits = _NONDIGIT.sub("", str(col_ocr or ""))
    return tok in digits


def match_rooms_to_columns(col_ids, rooms):
    """(HERDADO/PURA) {coluna: ocr} + [roomID] -> {roomID: coluna} só p/ casamentos ÚNICOS. Mantido
    p/ compat (substring exata). O binder de VISÃO usa match_rooms_to_boxes (LCS)."""
    out = {}
    used = set()
    for room in rooms:
        hits = [c for c, cid in col_ids.items() if c not in used and _matches(cid, room)]
        if len(hits) == 1:
            out[room] = hits[0]
            used.add(hits[0])
    return out


# ----------------------------- PURAS: detecção por ID (boxes) ------------------------------------
def _lcs_len(a, b):
    """Comprimento da maior SUBCADEIA comum entre a e b (strings de dígitos). PURO. O(len a*len b);
    os IDs são curtos (<= ~30). Tolera dígitos trocados/perdidos nas pontas do OCR fragmentado."""
    a = a or ""
    b = b or ""
    if not a or not b:
        return 0
    prev = [0] * (len(b) + 1)
    best = 0
    for i in range(1, len(a) + 1):
        cur = [0] * (len(b) + 1)
        ai = a[i - 1]
        for j in range(1, len(b) + 1):
            if ai == b[j - 1]:
                cur[j] = prev[j - 1] + 1
                if cur[j] > best:
                    best = cur[j]
        prev = cur
    return best


def cluster_fragments(frags, gap=CLUSTER_GAP_FRAC):
    """PURA. frags = [(digits_str, x0_frac, x1_frac)] (dígitos lidos num pedaço do rodapé e sua faixa
    x em 0..1). Agrupa fragmentos VIZINHOS em x (mesma mesa) e devolve [{digits, x0, x1, cx}] ordenado
    por cx. `digits` = concatenação dos fragmentos do grupo em ordem de x (p/ a LCS casar o token da
    mesa mesmo quando o OCR quebrou o ID em pedaços). Um fragmento começa um novo grupo se seu x0 está
    a mais de `gap` do x1 corrente do grupo."""
    items = sorted([(str(d), float(x0), float(x1)) for (d, x0, x1) in (frags or [])],
                   key=lambda z: z[1])
    groups = []
    for d, x0, x1 in items:
        if groups and (x0 - groups[-1]["x1"]) <= gap:
            g = groups[-1]
            g["parts"].append((x0, d))
            g["x0"] = min(g["x0"], x0)
            g["x1"] = max(g["x1"], x1)
        else:
            groups.append({"parts": [(x0, d)], "x0": x0, "x1": x1})
    out = []
    for g in groups:
        digits = "".join(d for _x, d in sorted(g["parts"], key=lambda z: z[0]))
        out.append({"digits": digits, "x0": g["x0"], "x1": g["x1"],
                    "cx": (g["x0"] + g["x1"]) / 2.0})
    return out


def boxes_from_fragments(frags, gap=CLUSTER_GAP_FRAC, min_digits=MIN_ID_DIGITS):
    """PURA. cluster_fragments + FILTRO: mantém só grupos com >= min_digits dígitos (uma mesa tem um
    ID longo; o Lobby mostra 'ID: 41157' = 5 díg. do CLUBE, e ruído de stack/blind é curto). Devolve
    os BOXES de mesa [{digits, x0, x1, cx}] ordenados por cx (esquerda->direita = colunas 0..n-1)."""
    boxes = [b for b in cluster_fragments(frags, gap=gap)
             if len(_NONDIGIT.sub("", b["digits"])) >= int(min_digits)]
    return sorted(boxes, key=lambda b: b["cx"])


def _box_digits(b):
    return _NONDIGIT.sub("", b["digits"])


def match_rooms_to_boxes(boxes, rooms, min_lcs=MATCH_MIN_LCS, *, complete=True,
                         elim_min_lcs=MATCH_ELIM_MIN_LCS):
    """PURA. Casa cada roomID(stream) com o BOX (mesa localizada) cujos dígitos têm a MAIOR subcadeia
    comum (LCS) com o token da mesa do roomID. Atribuição GULOSA por melhor score, ÚNICA (nunca 2
    salas no mesmo box), só aceita score >= min_lcs. Devolve {roomID: índice_do_box (na lista boxes)}.
    Salas sem casar ficam de fora (o agente ABSTÉM nelas). O Lobby não vira box (não tem ID de mesa).

    COMPLETAGEM POR ELIMINAÇÃO (complete=True): se, DEPOIS do passo guloso, sobra EXATAMENTE 1 sala e
    EXATAMENTE 1 box por casar (as demais já casaram forte), fecha esse último par SE o box for o ARGMAX
    da sala (o melhor box de TODOS, não só dos livres) e a LCS >= elim_min_lcs. Resolve o caso real do
    pixel 28/11 (ID da mesa da direita apagado -> OCR perde ~1 dígito -> LCS 6 < 7): sob o prior forte
    de contagem (1 sobra de cada) e sendo a melhor evidência disponível, a última mesa é forçada sem
    baixar o limiar primário. Não dispara em cenário caótico (nº de boxes != nº de salas -> não fecha)."""
    valid = [r for r in (rooms or []) if _mid_token(r) and len(_mid_token(r)) >= 6]
    pairs = []
    for room in valid:
        tok = _mid_token(room)
        for bi, b in enumerate(boxes or []):
            score = _lcs_len(tok, _box_digits(b))
            if score >= min_lcs:
                pairs.append((score, room, bi))
    pairs.sort(key=lambda z: (-z[0], z[1]))
    out = {}
    used_box = set()
    used_room = set()
    for score, room, bi in pairs:
        if room in used_room or bi in used_box:
            continue
        out[room] = bi
        used_room.add(room)
        used_box.add(bi)
    if complete:
        un_rooms = [r for r in valid if r not in used_room]
        un_boxes = [bi for bi in range(len(boxes or [])) if bi not in used_box]
        if len(un_rooms) == 1 and len(un_boxes) == 1:
            room, bi = un_rooms[0], un_boxes[0]
            tok = _mid_token(room)
            scores = [_lcs_len(tok, _box_digits(b)) for b in boxes]
            # argmax de TODOS os boxes (se o melhor da sala é um box JÁ tomado, scores[bi] < max -> não
            # força contra a evidência) + piso de evidência (não casa ruído: 1 dígito solto não passa).
            if scores[bi] >= int(elim_min_lcs) and scores[bi] == max(scores):
                out[room] = bi
    return out


def _median(xs):
    s = sorted(xs)
    n = len(s)
    if n == 0:
        return None
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2.0


def rects_from_boxes(boxes):
    """PURA. BOXES (ordenados por cx) -> rects REAIS {coluna: (x0_frac, w_frac)} em frações do client,
    altura SEMPRE cheia. Largura = PASSO (mediana da distância centro-a-centro entre mesas vizinhas:
    as mesas da Suprema são EQUI-LARGAS e contíguas). Cada mesa é centrada no seu cx (o ID fica ~no
    centro horizontal do feltro). Clampa a [0,1]. Com <2 mesas NÃO dá p/ estimar o passo -> {} (o
    chamador cai no caminho de 1 mesa). Devolve (rects_frac, n)."""
    n = len(boxes or [])
    if n < 2:
        return {}, n
    centers = [b["cx"] for b in boxes]
    pitch = _median([centers[i + 1] - centers[i] for i in range(n - 1)])
    if not pitch or pitch <= 0:
        return {}, n
    rects = {}
    for i, c in enumerate(centers):
        x0 = c - pitch / 2.0
        w = pitch
        if x0 < 0.0:
            x0 = 0.0
        if x0 + w > 1.0:
            w = 1.0 - x0
        rects[i] = (x0, w)
    return rects, n


# ----------------------------- IO: captura + OCR por faixas --------------------------------------
def _tesseract():
    import os
    import pytesseract
    for cand in (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
                 r"C:\Users\tacao\AppData\Local\Programs\Tesseract-OCR\tesseract.exe"):
        if os.path.exists(cand):
            pytesseract.pytesseract.tesseract_cmd = cand
            break
    return pytesseract


def _band_fragments(green_band, W, *, x_ntile=10, overlap=0.45, scale=5, min_digits=6):
    """OCR de UMA faixa (PIL 'L' do canal verde do rodapé). Varre em tiles horizontais com contraste
    LOCAL (autocontrast por tile -> o ID fraco não é engolido pelo brilho de outra coluna), lê dígitos
    e devolve [(digits, x0_frac, x1_frac)]. IO; nunca lança o processo (erros -> faixa vazia)."""
    import numpy as np
    from PIL import Image, ImageOps
    pt = _tesseract()
    tw = max(40, int(W / x_ntile))
    step = max(10, int(tw * (1 - overlap)))
    out = []
    x = 0
    while x < W:
        x2 = min(W, x + tw)
        try:
            tile = green_band.crop((x, 0, x2, green_band.height))
            tile = tile.resize(((x2 - x) * scale, green_band.height * scale), Image.LANCZOS)
            arr = np.array(ImageOps.autocontrast(tile))
            thr = arr.mean() + arr.std() * 0.6
            P = Image.fromarray((255 - ((arr > thr).astype("uint8") * 255)))
            d = pt.image_to_data(P, config="--psm 7 -c tessedit_char_whitelist=0123456789ID:_ ",
                                 output_type=pt.Output.DICT)
            for i, t in enumerate(d["text"]):
                dg = _NONDIGIT.sub("", (t or ""))
                if len(dg) >= min_digits:
                    out.append((dg, (x + d["left"][i] / scale) / W,
                                (x + (d["left"][i] + d["width"][i]) / scale) / W))
        except Exception:
            pass
        x += step
    return out


def detect_table_boxes(pil_img, *, centers=ID_BAND_CENTERS, half=ID_BAND_HALF,
                       gap=CLUSTER_GAP_FRAC, min_digits=MIN_ID_DIGITS):
    """IO (testável com PNG!). Recebe a imagem da JANELA (PIL) e devolve os BOXES de mesa localizados
    por ID no feltro: [{digits, x0, x1, cx}] (frações do client, ordenados por cx). Varre as faixas do
    rodapé (ID_BAND_CENTERS), junta os fragmentos e filtra os grupos curtos (Lobby/ruído). Nunca lança."""
    try:
        img = pil_img.convert("RGB")
        W, H = img.size
        green = img.split()[1]
        frags = []
        for c in centers:
            y0, y1 = int((c - half) * H), int((c + half) * H)
            if y1 <= y0 or y0 < 0 or y1 > H:
                continue
            frags += _band_fragments(green.crop((0, y0, W, y1)), W)
        return boxes_from_fragments(frags, gap=gap, min_digits=min_digits)
    except Exception:
        return []


def read_table_boxes(hwnd):
    """IO. Captura a janela da Suprema (client) e localiza as mesas por ID no feltro. Devolve a lista
    de BOXES [{digits, x0, x1, cx}] (frações do client). Nunca lança (erros -> [])."""
    try:
        import suprema_click as C
        from PIL import ImageGrab
        left, top, w, h = C.client_rect_screen(hwnd)
        img = ImageGrab.grab(bbox=(left, top, left + w, top + h), all_screens=True)
        return detect_table_boxes(img)
    except Exception:
        return []


# ----------------------------- TileBinder (cache + publicação do rect real) -----------------------
class TileBinder:
    """Mapa roomID -> MESA REAL por VISÃO (OCR do ID no feltro), com cache, re-ligação quando a grade
    muda e PUBLICAÇÃO do rect real no suprema_click (p/ o clique usar a geometria REAL, não colunas
    iguais). Interface usada pelo suprema_agente (inalterada): ensure(rooms) / column_of(room) / n_cols.

        binder = TileBinder(hwnd)
        binder.ensure(live_rooms)        # re-liga se a grade mudou; PUBLICA rects reais
        col = binder.column_of(room)     # coluna 0-based (ou None se não localizou -> ABSTÉM)
        n   = binder.n_cols              # nº de MESAS localizadas na janela
    """
    def __init__(self, hwnd, *, reader=read_table_boxes, max_age=20.0):
        self.hwnd = hwnd
        self._reader = reader
        self._max_age = float(max_age)
        self.n_cols = 0
        self._map = {}             # roomID -> coluna
        self._rects = {}           # coluna -> (x0_frac, w_frac)
        self._key = None           # assinatura (nº mesas, salas) p/ saber se mudou
        self._ts = 0.0
        import threading as _th     # p/ o refresh NÃO-bloqueante (OCR fora do caminho da decisão)
        self._spawn_lock = _th.Lock()
        self._refreshing = False

    def _publish(self):
        """Empurra os rects reais p/ o suprema_click (fonte da geometria do clique). Barato (sem OCR);
        chamado a cada ensure p/ manter o registro FRESCO enquanto o binder está vivo."""
        try:
            import suprema_click as C
            if self._rects and self.n_cols >= 2:
                C.set_room_rects(self.hwnd, self.n_cols, self._rects)
            else:
                C.clear_room_rects(self.hwnd)   # <2 mesas ou sem rect -> caminho de 1 mesa (_tile_rect)
        except Exception:
            pass

    def ensure(self, rooms, *, blocking=True):
        """Re-liga se o conjunto de salas vivas mudou OU passou max_age. Barato quando estável. Localiza
        as mesas por ID, casa roomID->mesa (LCS), calcula os rects reais e PUBLICA. KEEP-LAST-GOOD: se o
        OCR piscar (0 mesas) numa passada, mantém o último mapa bom (um blip não derruba p/ abstenção).
        CLAMP: coluna sempre dentro de 0..n-1.

        blocking=True (default, testes): faz o OCR AGORA (síncrono, comportamento histórico).
        blocking=False (PRODUÇÃO, Eduardo 04/12 'ora clica ora morre'): o OCR (read_table_boxes ~8,8s sob
        contenção de 2 agentes) JAMAIS roda no caminho da decisão — dispara em BACKGROUND e devolve o cache
        atual NA HORA. Era a causa raiz do sit-out: quando o ID cinza não casa, `self._map` fica vazio e o
        `ensure` RE-OCR-ava a cada decisão (8,8s cegos) -> a vez do herói passava -> morre. O cooldown vem
        do `self._ts` (atualizado mesmo em falha): no máximo 1 OCR por max_age, e nunca bloqueante. Enquanto
        o binder não casa, a VISÃO POR-COLUNA do worker roteia (dispensa o OCR)."""
        import time as _t
        rooms = sorted(set(rooms or []))
        if not rooms:
            self.n_cols = 0
            self._map = {}
            self._rects = {}
            self._key = None
            self._ts = _t.time()
            self._publish()
            return self._map
        key = tuple(rooms)
        fresh = (_t.time() - self._ts) < self._max_age
        if key == self._key and self._map and fresh:
            self._publish()                      # mantém o registro do click fresco (sem re-OCR)
            return self._map
        if blocking:
            self._refresh(rooms, key)            # OCR síncrono (default; testes e 1ª carga opcional)
            return self._map
        # NÃO-BLOQUEANTE: só dispara o OCR em background quando está VELHO (cooldown via _ts, atualizado
        # mesmo em falha) e não há refresh em curso. A decisão NUNCA espera o OCR. Devolve o cache atual.
        if not fresh:
            spawn = False
            with self._spawn_lock:
                if not self._refreshing:
                    self._refreshing = True
                    spawn = True
            if spawn:
                import threading as _th
                def _bg(_r=rooms, _k=key):
                    try:
                        self._refresh(_r, _k)
                    finally:
                        self._refreshing = False
                _th.Thread(target=_bg, name='tilebinder-ocr', daemon=True).start()
        self._publish()
        return self._map

    def _refresh(self, rooms, key):
        """OCR + casamento + publicação (o corpo caro). Síncrono; chamado direto (blocking) ou numa thread
        de background (não-bloqueante). Atualiza o estado em ordem segura p/ leitura concorrente de
        column_of/n_cols: n_cols ANTES do _map (quem vê o _map novo já vê o n_cols novo)."""
        import time as _t
        try:
            boxes = self._reader(self.hwnd) or []
        except Exception:
            boxes = []
        matched = match_rooms_to_boxes(boxes, rooms)     # {room: índice do box (na lista completa)}
        if not matched:
            # KEEP-LAST-GOOD: OCR/match não localizou mesa nenhuma nesta passada -> conserva o último
            # mapa bom (binding é ESTÁVEL; um blip não deve virar abstenção-geral). Atualiza ts/chave
            # (= cooldown: no modo não-bloqueante, não re-OCR por max_age).
            self._key = key
            self._ts = _t.time()
            self._publish()
            return
        # COLUNAS só a partir dos boxes CASADOS a uma sala viva (L->R por cx). Assim o Lobby e qualquer
        # box espúrio (sem sala) NUNCA viram coluna nem deslocam os índices das mesas reais.
        used_bi = sorted(set(matched.values()), key=lambda bi: boxes[bi]["cx"])
        col_of_bi = {bi: col for col, bi in enumerate(used_bi)}
        matched_boxes = [boxes[bi] for bi in used_bi]    # mesas casadas, ordenadas por cx
        rects, n = rects_from_boxes(matched_boxes)       # {col:(x0f,wf)}, nº de mesas casadas
        new_map = {room: col_of_bi[bi] for room, bi in matched.items()}
        # KEEP-LAST-GOOD por sala: sala viva que não casou nesta passada mantém a coluna anterior SE
        # ainda estiver dentro da grade atual (0..n-1). Fora de alcance NÃO é mantida (abstém).
        merged = {}
        for r in rooms:
            c = self._map.get(r)
            if c is not None and 0 <= c < n:
                merged[r] = c
        merged.update(new_map)
        self.n_cols = n                          # n_cols ANTES do _map (ordem segura p/ leitor concorrente)
        self._rects = rects
        self._map = merged
        self._key = key
        self._ts = _t.time()
        self._publish()

    def column_of(self, room):
        """Coluna 0-based da sala, SÓ se dentro da grade atual (0..n_cols-1). Senão None (o agente
        ABSTÉM — clicar a coluna errada/Lobby é pior que não agir)."""
        c = self._map.get(room)
        if c is None or not (0 <= c < max(1, self.n_cols)):
            return None
        return c
