"""Pipeline de RESULTADOS de torneio da Suprema -> jsonl que o PAINEL lê (session_summary).

Grava UMA linha por torneio (schema v1 de session_summary) no fim da mão/bust. Camadas:
  - PURAS/testáveis: new_session_id, buyin_from_grade, mtt_fields, build_row, record.
  - IO/wiring: on_bust_record (callback do vigia de bust) — monta a linha do estado vivo + grade
    e grava uma vez por (sessão, torneio). Best-effort: campo sem fonte confiável fica None (o
    agregador tolera; ITM sai do rank+places_paid, profit/ROI só quando houver prêmio).

UNIDADE: tudo em R$ (Play money) — a MOEDA DE BUY-IN da Suprema, NÃO as fichas de torneio
(buy-in/prêmio/bounty vêm todos nessa moeda). Ver schema em session_summary.py.

rank FINAL e PRÊMIO exatos vivem no pop-up de CLASSIFICAÇÃO (bust). parse_classificacao() LÊ esse
pop-up (OCR) e devolve rank/prize/bounty/kos; make_bust_recorder PROPAGA esses campos ao registro,
então profit/ROI acendem sozinhos no painel assim que o OCR lê o prêmio. Quando o OCR NÃO lê (sem
pop-up, tesseract ausente, ou texto sem rótulo de confiança) o parser devolve {} e a linha é gravada
mesmo assim com prize=None e esqueleto consistente (invested/rebuys/addons/rank-aproximado) — NUNCA
se chuta prêmio. ORIGEM de cada campo: ver docstring de parse_classificacao e de on_bust.

LIMITE CONHECIDO (precisa validação ao vivo): o ESTÁGIO DE OCR (imagem -> texto) de
parse_classificacao está BLOQUEADO em amostra viva — sem um print real calibrado do pop-up não dá p/
afinar crop/psm/limiar nem medir confiança. A LÓGICA DE PARSE (texto -> campos) é pura e testada
offline (_parse_classificacao_text). Enquanto não houver o print, o OCR tende a devolver '' / sem
rótulo e prize fica None (seguro), e o rank cai para a aproximação players_left no bust.
"""
from __future__ import annotations

import json
import os
import re
import unicodedata
from datetime import datetime, timezone

import session_summary as S

try:                                     # P-2: ancora os defaults numa RAIZ determinística
    from app_paths import anchor as _anchor
except Exception:                        # fallback: comportamento legado (relativo ao CWD)
    def _anchor(p):
        return p

DEFAULT_LOG = S.DEFAULT_LOG
# ANCORADO (P-2): antes relativo ao CWD. Casa com a raiz do app (base_dir/NVT_HOME).
_SESSION_STATE = _anchor(os.path.join('logs', 'metrics', '.suprema_session.json'))

# Caminhos do Tesseract (mesmos de suprema_bust) — usados só no estágio de OCR de parse_classificacao.
_TESS = (r"C:\Program Files\Tesseract-OCR\tesseract.exe",
         r"C:\Users\tacao\AppData\Local\Programs\Tesseract-OCR\tesseract.exe")


# ───────────────────────── sessão ─────────────────────────
def new_session_id(now=None, state_path=_SESSION_STATE):
    """ID da sessão: "YYYY-MM-DD#n". Mesmo dia reaberto => n+1; dia novo => n=1. Persistido num
    state minúsculo (best-effort; se não der p/ gravar, devolve "#1" do dia). Chamar 1× na largada."""
    day = (now or datetime.now()).strftime('%Y-%m-%d')
    n = 1
    try:
        if os.path.exists(state_path):
            with open(state_path, encoding='utf-8') as fh:
                st = json.load(fh)
            if isinstance(st, dict) and st.get('date') == day:
                n = int(st.get('n', 0)) + 1
        os.makedirs(os.path.dirname(state_path) or '.', exist_ok=True)
        with open(state_path, 'w', encoding='utf-8') as fh:
            json.dump({'date': day, 'n': n}, fh)
    except Exception:
        pass
    return '%s#%d' % (day, n)


# ───────────────────────── buy-in da grade ─────────────────────────
def _norm(s):
    return ''.join(ch for ch in str(s or '').lower() if ch.isalnum())


def buyin_from_grade(name=None, tournament_id=None, grade=None, grade_path='grade_do_dia.json'):
    """Custo de inscrição (R$ play money) do torneio, cadastrado pelo Eduardo na aba Grade do Dia.
    Casa por nome (normalizado, substring) ou id. None se não achar. `grade` injetável p/ teste."""
    rows = grade
    if rows is None:
        try:
            with open(grade_path, encoding='utf-8') as fh:
                rows = json.load(fh)
        except Exception:
            rows = []
    if not isinstance(rows, list):
        return None
    nn = _norm(name)
    for r in rows:
        if not isinstance(r, dict):
            continue
        rn = _norm(r.get('name'))
        hit = (tournament_id is not None and str(r.get('id')) == str(tournament_id))
        if not hit and nn and rn:
            hit = nn in rn or rn in nn
        if hit:
            v = r.get('buyin_bb')
            if v is None:
                v = r.get('buyin')
            return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    return None


# ───────────────────────── estado MTT -> campos ─────────────────────────
def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def mtt_fields(state):
    """Extrai do estado vivo (SupremaTable.get_state()) os campos de torneio CONFIÁVEIS do stream:
    field (players_total), places_paid, players_left, rebuys/addons, mode (pko por 'type'/bounty_base).
    Tudo best-effort; chaves ausentes -> None. PURA."""
    mtt = (state or {}).get('mtt') or {}
    field = _num(mtt.get('players_total'))
    places = _num(mtt.get('places_paid'))
    left = _num(mtt.get('players_left'))
    mode = None
    t = str(mtt.get('type') or '').lower()
    if 'pko' in t or 'bounty' in t or mtt.get('bounty_base') is not None:
        mode = 'pko'
    elif t:
        mode = 'regular'
    return dict(field=int(field) if field else None,
                places_paid=int(places) if places else None,
                players_left=int(left) if left else None,
                rebuys=int(_num(mtt.get('rebuys')) or 0),
                addons=int(_num(mtt.get('addons')) or 0),
                mode=mode)


def hero_bounty(state):
    """Cash de bounty acumulado do hero (campo seat.bounty = cash ganho). None se não der."""
    try:
        seats = (state or {}).get('players') or (state or {}).get('seats') or {}
        hero_seat = (state or {}).get('hero_seat')
        if isinstance(seats, dict) and hero_seat in seats:
            return _num(seats[hero_seat].get('bounty'))
    except Exception:
        pass
    return None


# ───────────────────────── linha + gravação ─────────────────────────
def build_row(*, session_id, tournament_id, name=None, mode=None, buyin=None,
              rebuys=0, rebuy_cost=None, addons=0, addon_cost=None,
              prize=None, bounty=None, kos=None, rank=None, field=None, places_paid=None,
              reached_ft=None, result='busted', closed=True, now=None, currency='R$',
              account=None):
    """Monta a linha schema-v1 (session_summary). Deriva invested/profit/itm quando há dado. PURA."""
    ts = (now or (lambda: datetime.now(timezone.utc).isoformat()))()
    # dia LOCAL (recorte "Hoje" do painel) a partir do session_id "YYYY-MM-DD#n"
    date = session_id.split('#')[0] if isinstance(session_id, str) and '#' in session_id \
        else datetime.now().strftime('%Y-%m-%d')
    bi = _num(buyin)
    invested = None
    if bi is not None:
        invested = bi + (_num(rebuy_cost) or 0) * (rebuys or 0) + (_num(addon_cost) or 0) * (addons or 0)
    prize_n, bounty_n = _num(prize), _num(bounty)
    profit = None
    if invested is not None or prize_n is not None or bounty_n is not None:
        profit = (prize_n or 0) + (bounty_n or 0) - (invested or 0)
    itm = None
    if isinstance(rank, int) and isinstance(places_paid, int) and places_paid > 0:
        itm = rank <= places_paid
    elif isinstance(rank, int) and isinstance(field, int) and field > 0:
        itm = rank <= max(1, field // 5)         # ~20% quando não há places_paid
    return dict(schema=S.SCHEMA, ts=ts, date=date, session_id=session_id, room='Suprema',
                account=account,
                event='tournament_end', tournament_id=str(tournament_id), name=name, mode=mode,
                currency=currency, buyin=bi, rebuys=int(rebuys or 0), rebuy_cost=_num(rebuy_cost),
                addons=int(addons or 0), addon_cost=_num(addon_cost), invested=invested,
                prize=prize_n, bounty=bounty_n, kos=(int(kos) if isinstance(kos, int) else None),
                profit=profit, rank=(rank if isinstance(rank, int) else None),
                field=(field if isinstance(field, int) else None), itm=itm,
                reached_ft=reached_ft, result=result, closed=bool(closed))


def record(path=DEFAULT_LOG, **row):
    """Acrescenta UMA linha ao jsonl de resultados (cria pasta). Devolve a linha gravada."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(row, ensure_ascii=False) + '\n')
    return row


def _deaccent(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s or ''))
                   if not unicodedata.combining(c))


def _br_number(s):
    """'1.250,00' -> 1250.0 ; '500' -> 500.0 ; '1.234' -> 1234.0 (milhar). None se não parsear.
    Suprema é BR: vírgula = decimal, ponto = milhar. PURA."""
    s = str(s or '').strip().replace(' ', '')
    if not s:
        return None
    if ',' in s:                                    # vírgula decimal BR -> ponto vira milhar
        s = s.replace('.', '').replace(',', '.')
    elif re.fullmatch(r'\d{1,3}(?:\.\d{3})+', s):   # só pontos em grupos de 3 -> milhar
        s = s.replace('.', '')
    try:
        return float(s)
    except ValueError:
        return None


def _find_money(txt, keyword):
    """Valor em R$ logo após `keyword` (exige a marca de moeda r$/rs p/ não confundir com outro
    número do pop-up). None se não achar com confiança. PURA."""
    m = re.search(keyword + r'[^\d]{0,15}?(?:r\$|rs)\s*([\d][\d.,]*)', txt)
    return _br_number(m.group(1)) if m else None


def _parse_classificacao_text(txt):
    """PURA e testável: do TEXTO (OCR) do pop-up de CLASSIFICAÇÃO extrai {rank, prize, bounty, kos},
    só com as chaves lidas COM CONFIANÇA (rótulo explícito). NUNCA chuta: sem rótulo -> chave ausente.

    Gate de confiança: só confia se o texto parece MESMO o pop-up (contém 'classifica' ou 'posi');
    senão devolve {} (texto/ruído aleatório não vira prêmio). Rótulos (pt-BR, sem acento):
      rank   <- 'posicao N' | 'N lugar' | 'rank N'
      prize  <- 'premio ... R$ N'   (exige moeda)
      bounty <- 'bounty|recompensa ... R$ N'  (exige moeda)
      kos    <- 'ko|kos|abate|elimina|cabeca N' (inteiro)
    """
    t = re.sub(r'\s+', ' ', _deaccent(txt).lower()).strip()
    if not t or ('classifica' not in t and 'posi' not in t):
        return {}
    out = {}
    m = (re.search(r'posic\w*[^\d]{0,6}?(\d{1,6})', t)
         or re.search(r'(\d{1,6})\s*(?:o|a|\.)?\s*lugar', t)
         or re.search(r'\brank\w*[^\d]{0,6}?(\d{1,6})', t))
    if m:
        out['rank'] = int(m.group(1))
    prize = _find_money(t, r'pr[e]?mio')
    if prize is not None:
        out['prize'] = prize
    bounty = _find_money(t, r'(?:bount\w*|recompensa)')
    if bounty is not None:
        out['bounty'] = bounty
    m = re.search(r'\b(?:kos?|abates?|elimina\w*|cabecas?)\b[^\d]{0,8}?(\d{1,4})', t)
    if m:
        out['kos'] = int(m.group(1))
    return out


def _ocr_classificacao(tile_rgb):
    """ESTÁGIO DE OCR (IO) — BLOQUEADO em amostra viva: lê o texto cru da faixa SUPERIOR do tile
    (título/posição/prêmio leem melhor que os botões). Devolve '' se tesseract indisponível ou em
    QUALQUER falha. crop/psm provisórios até existir um print real calibrado do pop-up."""
    try:
        import numpy as np
        import pytesseract
        from PIL import Image
        for c in _TESS:
            if os.path.exists(c):
                pytesseract.pytesseract.tesseract_cmd = c
                break
        im = np.asarray(tile_rgb)
        if im.ndim != 3 or im.shape[2] < 3:
            return ''
        h, w = im.shape[:2]
        crop = Image.fromarray(im[int(0.05 * h):int(0.62 * h), int(0.08 * w):int(0.92 * w), :3])
        return ' '.join(pytesseract.image_to_string(crop, config='--psm 6').split())
    except Exception:
        return ''


def parse_classificacao(tile_rgb, ocr_text=None):
    """Lê o pop-up de CLASSIFICAÇÃO (bust) -> {rank, prize, bounty, kos} exatos, p/ o registro de
    fim-de-torneio. Dois estágios:
      1) OCR (IO, _ocr_classificacao) do tile -> texto cru. BLOQUEADO em amostra viva (ver docstring
         do módulo). `ocr_text` injetável p/ testar a propagação offline sem imagem.
      2) _parse_classificacao_text (PURA) -> extrai só o que der p/ ler com rótulo explícito.
    {} se não for o pop-up / OCR falhou / sem rótulo de confiança -> o chamador mantém prize=None e
    grava a linha com esqueleto consistente (NUNCA chuta prêmio)."""
    txt = ocr_text if ocr_text is not None else _ocr_classificacao(tile_rgb)
    return _parse_classificacao_text(txt or '')


def make_bust_recorder(*, session_id, tournament_id, name, buyin=None, path=DEFAULT_LOG,
                       get_state=None, recorded=None, account=None):
    """Fábrica do callback de bust: grava UMA vez por torneio (dedup em `recorded`), montando a linha
    do estado vivo (mtt_fields + hero_bounty) + buy-in da grade. Best-effort: nunca lança no vigia.

    `get_state()` -> estado vivo (SupremaTable.get_state()) ou None. `recorded` = set compartilhado
    (sala/coluna já gravada). Devolve a função (column, tile) p/ passar ao bust_watch como on_bust."""
    recorded = recorded if recorded is not None else set()

    def on_bust(column=None, tile=None):
        key = (session_id, str(tournament_id), column)
        if key in recorded:
            return None
        state = None
        try:
            state = get_state() if get_state else None
        except Exception:
            state = None
        mf = mtt_fields(state) if state else dict(field=None, places_paid=None, players_left=None,
                                                  rebuys=0, addons=0, mode=None)
        extra = {}
        try:
            extra = parse_classificacao(tile) or {}      # rank/prize exatos quando o OCR estiver ligado
        except Exception:
            extra = {}
        # ORIGEM de cada campo gravado:
        #   rank   <- OCR do pop-up (extra); se faltar, aproxima por players_left no bust (stream)
        #   prize  <- OCR do pop-up (extra); None quando o OCR não leu -> NUNCA chutado
        #   bounty <- OCR do pop-up (extra) com prioridade; senão seat.bounty do estado vivo
        #   kos    <- OCR do pop-up (extra)
        #   buyin  <- grade do dia (Eduardo); rebuys/addons/field/places_paid/mode <- stream (mtt_fields)
        rank = extra.get('rank')
        if rank is None and isinstance(mf.get('players_left'), int):
            rank = mf['players_left']                     # aproximação: vivos no bust ~ posição final
        bounty = extra.get('bounty')
        if bounty is None:
            bounty = hero_bounty(state)                   # fallback: cash de bounty do estado vivo
        row = build_row(
            session_id=session_id, tournament_id=tournament_id, name=name,
            mode=mf.get('mode'), buyin=buyin, rebuys=mf.get('rebuys') or 0,
            addons=mf.get('addons') or 0, prize=extra.get('prize'),
            bounty=bounty, kos=extra.get('kos'), rank=rank,
            field=mf.get('field'), places_paid=mf.get('places_paid'), result='busted', closed=True,
            account=account)
        try:
            record(path, **row)
            recorded.add(key)
        except Exception:
            return None
        return row

    return on_bust
