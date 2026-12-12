"""Pipeline de RESULTADOS de torneio do PPPoker -> MESMO jsonl que o PAINEL lê (session_summary),
com room="PPPoker". Espelha o suprema_results, REUSANDO as funções puras agnósticas de lá
(build_row/record/buyin_from_grade/new_session_id) — não duplica. Assim o painel multiplataforma
mostra VOLUME (nº de torneios) e LUCRO ACUMULADO do PPPoker junto com a Suprema (prioridade do Eduardo).

DIFERENÇA p/ a Suprema: o resultado do PPPoker é REAL e imediato — vem do MttMyRankInfoBRC
(`mtt_rank.MttRankInfo`): rank, total_player_num(=field), itm_player_num(=places_paid),
current_reward_ppcoins(=PRÊMIO), alive_player_num. Então rank/field/places_paid/prize não são
aproximados (a Suprema depende de OCR do pop-up). ITM/invested/profit saem do build_row (reuso).

MOEDA (HONESTO, ver [[nvt-painel-diario-suprema]]): o prêmio do PPPoker é em PPCOINS (fichas da sala).
Por PADRÃO grava em ppcoins (`currency="ppcoin"`): prêmio E buy-in-da-grade em ppcoins -> profit REAL
em ppcoins (lucro do PPPoker acende já, consistente DENTRO da sala). Para o AGREGADO em R$ (somar com a
Suprema), passe `ppcoin_to_rs` (R$ por ppcoin, CALIBRAÇÃO do Eduardo — NÃO invento taxa): converte prize
e buyin p/ R$ e marca currency="R$". Sem a taxa, o painel mostra PPPoker em ppcoin e Suprema em R$
(a quebra por sala é nativa; o agregado em R$ só quando a taxa existir).

GAP CONHECIDO (follow-up do emitter, fora deste arquivo): o estado_mesa.json de hoje NÃO carrega os
campos do MttMyRankInfoBRC. Enquanto o emitter (emitir_seats.js) não os expuser, `rank_from_entry`
devolve None -> a linha grava com buy-in/volume (VOLUME conta já), e rank/prize/LUCRO acendem assim que
o emitter emitir o rank. `get_rank` é injetável p/ plugar qualquer fonte de MttRankInfo.
"""
from __future__ import annotations

import suprema_results as SR
from mtt_rank import MttRankInfo

# re-exporta p/ conveniência (mesma origem agnóstica da Suprema)
DEFAULT_LOG = SR.DEFAULT_LOG
new_session_id = SR.new_session_id
buyin_from_grade = SR.buyin_from_grade
record = SR.record

_SESSION_STATE_PPP = SR.os.path.join('logs', 'metrics', '.pppoker_session.json')


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def new_session_id_ppp(now=None):
    """Contador de sessão SEPARADO do da Suprema (cada sala conta a sua)."""
    return SR.new_session_id(now=now, state_path=_SESSION_STATE_PPP)


def rank_from_entry(table_key=None, entry=None):
    """Extrai `MttRankInfo` do estado protobuf do PPPoker, se os campos do MttMyRankInfoBRC estiverem
    presentes (o emitter precisa expô-los — hoje normalmente AUSENTES -> devolve None). Procura um bloco
    'mtt'/'rank' no entry ou na table com as chaves esperadas. PURA; None se não achar/ilegível."""
    try:
        cands = []
        if isinstance(entry, dict):
            cands.append(entry.get('mtt'))
            cands.append(entry.get('rank'))
            tb = entry.get('table')
            if isinstance(tb, dict):
                cands.append(tb.get('mtt'))
                cands.append(tb.get('rank'))
        for m in cands:
            if not isinstance(m, dict):
                continue
            # aceita nomes do broadcast (total_player_num...) OU curtos (field/places/alive)
            total = _num(m.get('total_player_num')) if m.get('total_player_num') is not None else _num(m.get('field'))
            itmp = _num(m.get('itm_player_num')) if m.get('itm_player_num') is not None else _num(m.get('places_paid'))
            alive = _num(m.get('alive_player_num')) if m.get('alive_player_num') is not None else _num(m.get('players_left'))
            rank = _num(m.get('rank'))
            reward = _num(m.get('current_reward_ppcoins')) if m.get('current_reward_ppcoins') is not None else _num(m.get('prize'))
            if rank is None and total is None and reward is None and alive is None:
                continue
            return MttRankInfo.from_fields(
                rank=rank or 0, itm_player_num=itmp or 0, total_player_num=total or 0,
                alive_player_num=alive or 0, current_reward_ppcoins=reward or 0)
    except Exception:
        return None
    return None


def build_pppoker_row(*, session_id, tournament_id, name=None, buyin=None, info=None,
                      currency='ppcoin', ppcoin_to_rs=None, now=None):
    """Monta a linha schema-v1 do PPPoker (room="PPPoker"), REUSANDO suprema_results.build_row p/ derivar
    invested/profit/itm. `info` = MttRankInfo (rank/field/places_paid/prize REAIS) ou None. `ppcoin_to_rs`
    = R$/ppcoin (CALIBRAÇÃO): se dado, converte prize+buyin p/ R$ e currency="R$" (agregado consistente);
    senão fica em ppcoin. VOLUME conta sempre (a linha é gravada mesmo sem `info`). PURA."""
    rank = field = places = None
    prize_pp = None
    alive = None
    if info is not None:
        rank = (int(info.rank) or None) if info.rank else None
        field = (int(info.total_player_num) or None) if info.total_player_num else None
        places = (int(info.itm_player_num) or None) if info.itm_player_num else None
        prize_pp = int(info.current_reward_ppcoins or 0)
        alive = int(info.alive_player_num or 0)
    prize = prize_pp
    bi = _num(buyin)
    cur = currency
    if ppcoin_to_rs is not None:                     # normaliza TUDO p/ R$ (agregado com a Suprema)
        rate = float(ppcoin_to_rs)
        if prize is not None:
            prize = round(prize * rate, 2)
        if bi is not None:
            bi = round(bi * rate, 2)
        cur = 'R$'
    row = SR.build_row(session_id=session_id, tournament_id=tournament_id, name=name, mode=None,
                       buyin=bi, prize=prize, rank=rank, field=field, places_paid=places,
                       result='busted', closed=True, currency=cur, now=now)
    row['room'] = 'PPPoker'                           # build_row fixa 'Suprema' -> sobrescreve
    if prize_pp is not None:
        row['prize_ppcoins'] = prize_pp               # bruto p/ auditoria/calibração da taxa
    if alive is not None:
        row['alive_at_bust'] = alive
    return row


def make_bust_recorder(*, session_id, tournament_id=None, name=None, get_buyin=None, get_rank=None,
                       currency='ppcoin', ppcoin_to_rs=None, path=DEFAULT_LOG, recorded=None):
    """Fábrica do callback de bust do PPPoker: grava UMA linha de resultado por torneio (dedup em
    `recorded` por (session_id, tournament_id)). `get_rank(table_key, entry)->MttRankInfo|None` (default
    rank_from_entry); `get_buyin(name, tid)->buyin` (default buyin_from_grade). tournament_id/name saem
    do table_key/entry quando não dados. Best-effort: nunca lança (roda no gancho de guarda do agente).
    Devolve on_bust(table_key, entry) -> a linha gravada (ou None)."""
    recorded = recorded if recorded is not None else set()
    get_rank = get_rank if get_rank is not None else rank_from_entry
    if get_buyin is None:
        def get_buyin(nm, tid):
            return SR.buyin_from_grade(name=nm, tournament_id=tid)

    def on_bust(table_key=None, entry=None):
        tid = tournament_id if tournament_id is not None else table_key
        nm = name
        if nm is None and isinstance(entry, dict):
            nm = entry.get('room') or None
        key = (session_id, str(tid))
        if key in recorded:
            return None
        try:
            info = get_rank(table_key, entry)
        except Exception:
            info = None
        try:
            bi = get_buyin(nm, tid)
        except Exception:
            bi = None
        row = build_pppoker_row(session_id=session_id, tournament_id=tid, name=nm, buyin=bi,
                                info=info, currency=currency, ppcoin_to_rs=ppcoin_to_rs)
        try:
            record(path, **row)
            recorded.add(key)
        except Exception:
            return None
        return row

    return on_bust
