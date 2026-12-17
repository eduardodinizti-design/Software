"""F28 — CASAMENTO grade ↔ cartão do lobby da Suprema (núcleo PURO, sem pixels).

O registro ao vivo (P1) precisa achar, no lobby, o cartão do torneio que o gestor
SELECIONOU na grade — e **nunca por posição na lista**. A regra do Eduardo (17/12):
casar por **nome + buy-in + horário** contra a entrada da grade; **>1 candidato = NÃO
clica, aborta e reporta**. Este módulo é esse juiz, isolado da percepção (OCR): recebe a
entrada da grade + a lista de cartões já lidos e devolve um veredito explícito
(`matched` / `ambiguous` / `not_found`). O leitor de pixels (OCR dos cartões) o alimenta;
o executor só clica num `matched`.

PURO/TESTÁVEL: sem rede, sem relógio, sem IO. Chave de dinheiro (buy-in) é obrigatória
quando ambos a conhecem; nome entra normalizado (os rótulos do cartão diferem dos da API —
"Step SPT - Foz" × "Step SPT Foz"); horário desempata. NUNCA chuta: na dúvida, `ambiguous`.
"""
from __future__ import annotations

import re

TOL_MIN = 20   # janela (min) p/ casar o horário do cartão com o início agendado da grade


def _norm(s):
    """minúsculas, só alfanumérico (tira '#', '+', '-', espaços). '' -> ''. PURO."""
    return ''.join(ch for ch in str(s or '').lower() if ch.isalnum())


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def _to_min(v):
    """'HH:MM' | int(min) | None -> minutos desde a meia-noite, ou None. PURO."""
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        return int(v)
    m = re.match(r'^\s*(\d{1,2}):(\d{2})\s*$', str(v or ''))
    return int(m.group(1)) * 60 + int(m.group(2)) if m else None


def _name_compat(a, b):
    """Nomes compatíveis após normalização: iguais ou um contido no outro (rótulo do cartão
    costuma ser um pedaço do nome da grade, ou vice-versa). '' de um lado -> não compatível."""
    na, nb = _norm(a), _norm(b)
    if not na or not nb:
        return False
    return na == nb or na in nb or nb in na


def match_lobby_card(entry, cards, *, tol_min=TOL_MIN):
    """Casa a entrada da grade `entry` (dict com name/buyin/time/tournament_id) com os `cards`
    lidos do lobby (lista de dicts name/buyin/time?). Devolve:
        {'status': 'matched',    'card': <dict>, 'candidates': [...]}
        {'status': 'ambiguous',  'card': None,   'candidates': [>1 cartões]}   # NÃO clica
        {'status': 'not_found',  'card': None,   'candidates': []}
    Regras: buy-in é FILTRO forte (quando ambos conhecem, tem de bater ±0.5); um candidato
    precisa de buy-in compatível E (nome compatível OU horário na tolerância); horário
    desempata pelo menor |Δ|; empate indivisível -> ambiguous. PURO."""
    want_name = entry.get('name')
    want_buy = _num(entry.get('buyin'))
    want_min = _to_min(entry.get('time'))

    cands = []
    for c in cards or []:
        if not isinstance(c, dict):
            continue
        cb = _num(c.get('buyin'))
        if want_buy is not None and cb is not None and abs(cb - want_buy) > 0.5:
            continue                                   # dinheiro não bate -> fora
        name_ok = _name_compat(want_name, c.get('name'))
        cmin = _to_min(c.get('time'))
        time_ok = (want_min is not None and cmin is not None and abs(cmin - want_min) <= tol_min)
        if name_ok or time_ok:                         # precisa de ≥1 sinal forte além do buy-in
            cands.append((c, cmin))

    if not cands:
        return {'status': 'not_found', 'card': None, 'candidates': []}
    if len(cands) == 1:
        return {'status': 'matched', 'card': dict(cands[0][0]), 'candidates': [cands[0][0]]}

    # >1 candidato: tenta desempatar pelo HORÁRIO (menor |Δ| ao início agendado)
    if want_min is not None:
        timed = [(c, cm) for c, cm in cands if cm is not None]
        if timed:
            best_d = min(abs(cm - want_min) for _, cm in timed)
            closest = [c for c, cm in timed if abs(cm - want_min) == best_d]
            if len(closest) == 1:
                return {'status': 'matched', 'card': dict(closest[0]),
                        'candidates': [c for c, _ in cands]}
    # não deu p/ isolar um único -> AMBÍGUO (nunca chuta/clica)
    return {'status': 'ambiguous', 'card': None, 'candidates': [c for c, _ in cands]}
