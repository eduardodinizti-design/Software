#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Extrator FIEL do guia pos-flop NVT (guia-posflop-completo-nvt.pdf) -> exemplos_posflop.jsonl
Metodo: PyMuPDF (fitz) palavras com coordenadas. Colunas detectadas por LINHA DE CABECALHO ('#'...),
ancoragem a esquerda (uma palavra pertence a coluna i se header_x[i]-? <= x < header_x[i+1]-eps).
Transcricao fiel: nao inventa. Linha ambigua -> incerto=True.
"""
import fitz, re, json, io, sys

PDF = r"C:/Meus Projetos/Aplicativos/guia-posflop-completo-nvt.pdf"
OUT = r"C:/NVT_NEXT/wt-guia-base/guia_base/exemplos_posflop.jsonl"
LOG = r"C:/Users/tacao/AppData/Local/Temp/claude/s/768662890443/scratchpad/parse_log.txt"

# paginas (0-based) por capitulo: (primeira, ultima) inclusive. Derivado dos banners/titulos.
CHAP_PAGES = {
 1:(2,4),  2:(5,10), 3:(11,16), 4:(17,22), 5:(23,28), 6:(29,35), 7:(36,42),
 8:(43,48),9:(49,54),10:(55,60),11:(61,68),12:(69,74),13:(75,81),14:(82,89),
 15:(90,95),16:(96,101),17:(102,109),18:(110,115)
}

SUITS = "\u2660\u2665\u2666\u2663"  # spade heart diamond club
CARD_RE = re.compile(r"[AKQJT98765432][" + SUITS + r"]")
FREQ_RE = re.compile(r"\((\d+%)\)")

# rotulos de cabecalho -> campo canonico
HDR_MAP = {
    "#": "num",
    "Stack": "stack",
    "Situa\u00e7\u00e3o": "situacao",
    "Board": "board",
    "M\u00e3o": "mao",
    "Voc\u00ea": "classe",   # "Voce tem"
    "Jogada": "jogada",
    "Por": "motivo",         # "Por que"
    "Solver": "jogada",      # preflop solver col
    "Leitura": "motivo",     # preflop motivo col
}

doc = fitz.open(PDF)
log = io.open(LOG, "w", encoding="utf-8")

def get_lines(page):
    """Agrupa palavras em linhas fisicas por y. Retorna lista de (y, [ (x,text) ... ]) ordenada."""
    words = page.get_text("words")
    words.sort(key=lambda w: (w[1], w[0]))
    lines = []
    cur = []
    cury = None
    for w in words:
        x0, y0, x1, y1, txt = w[0], w[1], w[2], w[3], w[4]
        if not txt.strip():
            continue
        if cury is None or abs(y0 - cury) <= 3.0:
            cur.append((x0, txt))
            if cury is None:
                cury = y0
        else:
            cur.sort(key=lambda t: t[0])
            lines.append((cury, cur))
            cur = [(x0, txt)]
            cury = y0
    if cur:
        cur.sort(key=lambda t: t[0])
        lines.append((cury, cur))
    return lines

def line_text(cells):
    return " ".join(t for _, t in cells)

def is_header(cells):
    if not cells:
        return False
    if cells[0][1] != "#":
        return False
    txt = line_text(cells)
    return any(k in txt for k in ("Jogada", "Solver", "Leitura", "qu\u00ea", "Board", "M\u00e3o"))

def parse_header(cells):
    """Retorna lista ordenada de (campo, x_anchor). Trata 'Por que' e 'Voce tem' (ignora 2a palavra)."""
    cols = []
    for x, t in cells:
        if t in HDR_MAP:
            cols.append((HDR_MAP[t], x))
    # dedup mantendo primeira ocorrencia por campo preservando ordem x
    cols.sort(key=lambda c: c[1])
    seen = set()
    out = []
    for field, x in cols:
        if field in seen:
            continue
        seen.add(field)
        out.append((field, x))
    return out

def col_bounds(cols):
    """Dado [(field,x)...] ordenado por x, retorna lista (field, lo, hi)."""
    eps = 4.0
    bounds = []
    for i, (field, x) in enumerate(cols):
        hi = 1e9
        if i + 1 < len(cols):
            hi = cols[i + 1][1] - eps
        bounds.append([field, None, hi])
    for i in range(len(bounds)):
        bounds[i][1] = -1e9 if i == 0 else bounds[i - 1][2]
    return [(f, lo, hi) for f, lo, hi in bounds]

def assign(cells, bounds):
    """Distribui celulas por coluna. Retorna dict field -> lista de tokens (ordem x)."""
    d = {f: [] for f, _, _ in bounds}
    for x, t in cells:
        placed = False
        for f, lo, hi in bounds:
            if lo <= x < hi:
                d[f].append(t)
                placed = True
                break
        if not placed:
            # cai na ultima
            d[bounds[-1][0]].append(t)
    return d

def flush_record(rec):
    """Finaliza um registro acumulado -> dict JSON."""
    # board
    board_txt = " ".join(rec["board"])
    cards = CARD_RE.findall(board_txt)
    board = cards if cards else None
    # mao + prefixo colado em classe
    mao_txt = " ".join(rec["mao"]).strip()
    classe_prefix = ""
    mao = None
    if mao_txt:
        mcards = CARD_RE.findall(mao_txt)
        if mcards:
            mao = "".join(mcards[:2])
            # texto apos as cartas (ex '...top' em 'K\u2660 4\u2660top')
            # remove as cartas do token concatenado
            rest = CARD_RE.sub("", mao_txt).strip()
            if rest:
                classe_prefix = rest
        else:
            # notacao de range (preflop): AKo, 77, 72o, ATs
            mao = mao_txt
    # classe
    classe_parts = []
    if classe_prefix:
        classe_parts.append(classe_prefix)
    classe_parts += rec["classe"]
    classe_txt = " ".join(classe_parts).strip()
    classe = classe_txt if classe_txt else None
    # jogada + frequencia.
    # Junta todas as linhas fisicas da coluna jogada e re-segmenta por VERBO de acao
    # (mixes do solver aparecem como varias acoes; um size que quebrou de linha, ex
    # 'Aposta 33-' / '50%', NAO deve virar duas acoes).
    raw = re.sub(r"\s+", " ", " ".join(rec["jogada_lines"]).strip())
    raw = re.sub(r"–\s+", "–", raw)   # '33- 50%' -> '33-50%'
    jogada = None
    frequencia = None
    if raw:
        verb_pat = re.compile(
            r"(Check-raise|Check-call|Check-fold|Overbet|All-in|Aposta|Check|Call|Fold|"
            r"Raise|Isolar|Isola|Limp|Squeeze|Donk|Lead|Lidera|Slowplay|Blefe|Barril|"
            r"Probe|Shove|Jam|3bet|4bet)")
        starts = [m.start() for m in verb_pat.finditer(raw)]
        if not starts:
            segs = [raw]
        else:
            if starts[0] > 0:
                starts = [0] + starts
            segs = []
            for i, s in enumerate(starts):
                e = starts[i + 1] if i + 1 < len(starts) else len(raw)
                seg = raw[s:e].strip()
                if seg:
                    segs.append(seg)
        freqs = []
        for seg in segs:
            fs = FREQ_RE.findall(seg)
            freqs += fs
        jogada = " | ".join(segs)
        frequencia = " | ".join(freqs) if freqs else None
    # motivo
    motivo_txt = re.sub(r"\s+", " ", " ".join(rec["motivo"]).strip())
    motivo = motivo_txt if motivo_txt else None
    # situacao
    sit_parts = []
    if rec["stack"]:
        sit_parts.append(" ".join(rec["stack"]).strip())
    if rec["situacao_col"]:
        sit_parts.append(re.sub(r"\s+", " ", " ".join(rec["situacao_col"]).strip()))
    if sit_parts:
        situacao = " \u00b7 ".join(p for p in sit_parts if p)
    else:
        situacao = rec["situacao_banner"]
    incerto = False
    # marca incerto se faltam campos essenciais
    if jogada is None:
        incerto = True
    out = {
        "cap": rec["cap"],
        "num": rec["num"],
        "situacao": situacao,
        "board": board,
        "classe": classe,
        "mao": mao,
        "jogada": jogada if jogada is not None else "",
        "frequencia": frequencia,
        "motivo": motivo,
        "proveniencia": rec["prov"],
        "incerto": incerto,
    }
    return out

records = []
chap_counts = {}
anomalies = []

for cap, (p0, p1) in CHAP_PAGES.items():
    expected = 1
    capturing = False
    bounds = None
    field_order = None
    prov = None
    sit_banner = None
    cur = None  # registro atual acumulando
    cnt = 0
    for pi in range(p0, p1 + 1):
        if pi >= doc.page_count:
            break
        for y, cells in get_lines(doc[pi]):
            txt = line_text(cells)
            # banners de proveniencia
            if re.search(r"\bSOLVER\b", txt) or re.search(r"\bHEUR\u00cdSTICA\b", txt):
                if "SOLVER" in txt:
                    prov = "SOLVER"
                elif "HEUR\u00cdSTICA" in txt:
                    prov = "HEURISTICA"
            # banner de situacao
            m = re.match(r"^Situa\u00e7\u00e3o:\s*(.+)$", txt)
            if m:
                sb = re.sub(r"\s+", " ", m.group(1).strip())
                sb = re.sub(r"\s*exemplos\s+\d+\s*[\u2013-]\s*\d+\s*$", "", sb).strip()
                sit_banner = sb
            # cabecalho de tabela de exemplos
            if is_header(cells):
                cols = parse_header(cells)
                if any(f == "num" for f, _ in cols):
                    bounds = col_bounds(cols)
                    field_order = [f for f, _, _ in bounds]
                    capturing = True
                continue
            if not capturing or bounds is None:
                continue
            d = assign(cells, bounds)
            numtoks = d.get("num", [])
            is_start = False
            numval = None
            if numtoks:
                cand = numtoks[0].strip()
                if re.fullmatch(r"\d{1,3}", cand):
                    numval = int(cand)
                    if numval == expected:
                        is_start = True
            if is_start:
                # fecha anterior
                if cur is not None:
                    records.append(flush_record(cur))
                    cnt += 1
                cur = {
                    "cap": cap, "num": numval, "prov": prov,
                    "situacao_banner": sit_banner,
                    "stack": list(d.get("stack", [])),
                    "situacao_col": list(d.get("situacao", [])),
                    "board": list(d.get("board", [])),
                    "mao": list(d.get("mao", [])),
                    "classe": list(d.get("classe", [])),
                    "jogada_lines": [],
                    "motivo": list(d.get("motivo", [])),
                }
                jl = " ".join(d.get("jogada", []))
                if jl.strip():
                    cur["jogada_lines"].append(jl)
                expected += 1
            else:
                if cur is None:
                    continue
                # Linhas de continuacao (wrap de celula) NUNCA tem token na coluna '#'.
                # Banners/titulos/prosa/intervalos ("SOLVER...", "2. C-bet", "122 exemplos
                # praticos", "exemplos 43-72") comecam a esquerda e caem na coluna '#':
                # se ha token em '#', esta linha nao pertence ao registro -> ignora.
                if numtoks:
                    continue
                # linha de continuacao: anexa por coluna
                cur["stack"] += d.get("stack", [])
                cur["situacao_col"] += d.get("situacao", [])
                cur["board"] += d.get("board", [])
                cur["mao"] += d.get("mao", [])
                cur["classe"] += d.get("classe", [])
                cur["motivo"] += d.get("motivo", [])
                jl = " ".join(d.get("jogada", []))
                if jl.strip():
                    cur["jogada_lines"].append(jl)
    # fim do capitulo: fecha ultimo
    if cur is not None:
        records.append(flush_record(cur))
        cnt += 1
        cur = None
    chap_counts[cap] = cnt

# escreve jsonl
with io.open(OUT, "w", encoding="utf-8") as f:
    for r in records:
        f.write(json.dumps(r, ensure_ascii=False) + "\n")

# relatorio de contagem
DECL = {1:0,2:120,3:108,4:105,5:108,6:140,7:130,8:108,9:116,10:106,11:108,
        12:106,13:108,14:122,15:122,16:126,17:135,18:105}
log.write("cap  extraido  declarado  ok?\n")
total = 0
for c in range(1, 19):
    e = chap_counts.get(c, 0)
    total += e
    ok = "OK" if e == DECL[c] else "DIVERGE"
    log.write(f"{c:3d}  {e:8d}  {DECL[c]:9d}  {ok}\n")
log.write(f"TOTAL extraido={total} declarado=1973\n")

# checa contiguidade/duplicatas por capitulo
for c in range(1, 19):
    nums = sorted(r["num"] for r in records if r["cap"] == c)
    if not nums:
        continue
    dups = [n for n in set(nums) if nums.count(n) > 1]
    missing = [n for n in range(1, max(nums) + 1) if n not in nums]
    if dups or missing:
        log.write(f"cap {c}: dups={dups} missing={missing} max={max(nums)}\n")

inc = sum(1 for r in records if r["incerto"])
log.write(f"incertos={inc} / {len(records)} = {100.0*inc/max(1,len(records)):.2f}%\n")
log.close()
print("records:", len(records))
print(io.open(LOG, encoding="utf-8").read())
