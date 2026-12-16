"""SHADOW do villain_stats (stats de vilão por HUD) no PÓS-FLOP — follow-up (b) do P1.

A camada de exploit por HUD (`postflop_exploit` + ramos de `profile` no advisor) estava MORTA
ao vivo porque NENHUM caminho protobuf passava `villain_stats` ao `advise_postflop`. Este módulo
LIGA a fonte que já existe (`field_live.hud_from_seats` sobre o `exploit_db.json` chaveado por ID
numérico) de forma ADITIVA e em SHADOW:

  • SHADOW (default): computa a decisão VIVA SEM `villain_stats` (inalterada) E a decisão COM
    `villain_stats`, LOGA a cobertura de uid e o DELTA quando as duas divergem. NÃO muda a decisão
    viva (passa None pro vivo). Eduardo valida ao vivo (uid batem? delta faz sentido?) e só então flipa.
  • ARMED: passa o `villain_stats` DE VERDADE pro vivo (só quando o Eduardo validar a cobertura).
  • OFF: não faz nada (comportamento pré-P1(b)).

Controle por env `NVT_VILLAIN_STATS` = shadow|armed|off (default shadow). PURO: não lê tela, não
clica, nunca derruba a decisão viva (tudo além do advise vivo é best-effort/try-except).

Uso (pelos caminhos protobuf/suprema): `apply(advise_fn=...)` — o caller fornece um CLOSURE
`advise_fn(villain_stats)` que roda o advise_postflop + enforce e devolve a advice. O módulo decide
quantas vezes chamar (1 no armed/off, 1+1 no shadow quando há vilão casado) e loga.
"""
from __future__ import annotations

import json
import os
import time

_MODES = ('off', 'shadow', 'armed')
_DEFAULT_LOG = os.path.join('logs', 'shadow', 'villain_stats_shadow.jsonl')


def mode():
    """shadow (default) | armed | off, de NVT_VILLAIN_STATS. Valor inválido -> shadow (seguro)."""
    v = (os.environ.get('NVT_VILLAIN_STATS') or 'shadow').strip().lower()
    return v if v in _MODES else 'shadow'


# ------------------------------------------------- BANNER DE ABERTURA / TRANSIÇÃO (F15)
# Condições do flip (preparar, NÃO executar):
#  (1) o modo ATIVO do villain_stats é VISÍVEL no log de abertura — sem estado escondido;
#  (2) voltar pra shadow é um passo EXPLÍCITO e TAMBÉM logado (não silencioso).
# Este módulo é a FONTE da verdade do modo (mode()); o banner apenas o TORNA VISÍVEL. NADA arma
# aqui: quem seta NVT_VILLAIN_STATS=armed é o Eduardo abrindo a sessão (lançador/env), nunca o banner.
_MODE_DESC = {
    'armed': 'ARMADO (stats de vilao ALIMENTAM a decisao; so vilao com >=30 maos na base)',
    'shadow': 'SHADOW (stats so MEDEM/LOGAM; decisao viva = legado byte-a-byte)',
    'off': 'OFF (reads desligados; comportamento pre-P1(b))',
}


def mode_banner():
    """Linha ÚNICA de abertura com o modo VISÍVEL de villain_stats (lido de mode()). String pura;
    não loga nem imprime (p/ o caller compor o banner de boot). Ver emit_mode_banner p/ o efeito."""
    m = mode()
    return '[villain_stats] modo=%s — %s' % (m, _MODE_DESC.get(m, m))


def emit_mode_banner(previous=None, *, reason=None):
    """TORNA O MODO VISÍVEL na abertura (condição 1) e LOGA a transição quando o modo mudou
    (condição 2 — voltar pra shadow é explícito E logado). Imprime a linha de banner no stdout
    (log de abertura) e grava 1 record kind='mode_banner' no JSONL próprio de cobertura.

    `previous`: o modo da sessão anterior/estado anterior, se conhecido — marca a TRANSIÇÃO
    (ex. armed -> shadow = volta ao shadow). `reason`: rótulo livre do gesto (ex. 'boot',
    'volta_shadow'). NUNCA levanta; nunca arma; não lê tela nem clica. Devolve o modo ativo."""
    m = mode()
    line = mode_banner()
    changed = previous is not None and previous != m
    if changed:
        line += ' (transição: %s -> %s)' % (previous, m)
    try:
        print(line, flush=True)
    except Exception:                                       # noqa: BLE001
        pass
    try:
        _write(dict(ts=_now(), kind='mode_banner', mode=m, previous=previous,
                    changed=changed, reason=reason))
    except Exception:                                       # noqa: BLE001
        pass
    return m


def _log_path():
    return os.environ.get('NVT_VILLAIN_STATS_LOG') or _DEFAULT_LOG


# ------------------------------------------------------------------ DB cacheada
# Populações NÃO se misturam (F14 Passo 1 — achado de segurança): os id-spaces da Suprema e
# da base cash PPPoker se sobrepõem numericamente, então casar o uid Suprema contra a cash =
# ler população errada. Cada caminho carrega a base da SUA população (filename), nunca a outra.
CASH_DB = 'exploit_db.json'            # cash PPPoker (default; caminho protobuf/cash)
SUPREMA_DB = 'suprema_field_db.json'   # base construída SÓ do corpus Suprema (F14 Passo 2)

_DB_CACHE = {}        # path -> {'db':..., 'mtime':...}  (uma fatia por base; não mistura)


def load_db(path=None, *, filename=CASH_DB):
    """Carrega a base de stats CACHEADA por CAMINHO (não relê a cada tick; recarrega só se o
    mtime mudar). {} se faltar/invalido (-> hud vazio -> profile vazio -> comportamento de hoje).
    `path` None -> acha via app_paths.find_data(`filename`). `filename` escolhe QUAL população
    (CASH_DB default, ou SUPREMA_DB) — o caller passa a base da sua própria população."""
    if path is None:
        try:
            from app_paths import find_data
            path = find_data(filename)
        except Exception:                                   # noqa: BLE001
            return {}
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return {}
    slot = _DB_CACHE.get(path)
    if slot and slot['mtime'] == mtime and slot['db'] is not None:
        return slot['db']
    try:
        import field_live
        db = field_live.load_exploit_db(path)
    except Exception:                                       # noqa: BLE001
        db = {}
    _DB_CACHE[path] = {'db': db, 'mtime': mtime}
    return db


# ------------------------------------------------------- seleção do vilão / stats
def pick_villain_seat(state):
    """Assento (chave 'seatN'/'hero') do VILÃO cujo stat alimenta o exploit, ou None.
    Modelo igual ao table_advisor._postflop_in_context: agressor-vilão rastreado; senão, HU = o
    único vilão. MULTIWAY sem agressor-vilão conhecido -> None (pula, não chuta)."""
    positions = state.get('positions') or {}
    seats = state.get('seats') or {}
    others = [s for s in positions if s != 'hero'
              and (seats.get(s) or {}).get('occupied', True)]
    aggr = state.get('aggressor')
    if aggr and aggr != 'hero':                             # agressor-vilão conhecido (ex. Suprema)
        vs = next((s for s, p in positions.items() if p == aggr and s != 'hero'), None)
        if vs:
            return vs
    if len(others) == 1:                                    # heads-up: o único vilão
        return others[0]
    return None                                             # multiway sem alvo claro -> pula


def _stats_of(hud, vseat):
    """Stats do vilão SE a leitura é confiável (confidence high E recém-reconfirmada, _age falsy) —
    mesmo gate do table_advisor. A nossa DB (hud_from_seats) sempre marca high/_age=0."""
    if not vseat:
        return None
    entry = (hud or {}).get(vseat)
    if entry and entry.get('confidence') == 'high' and not entry.get('_age'):
        return entry.get('stats')
    return None


def _coverage(seat_to_id, hud, vseat, vstats, db):
    """Relatório de cobertura: quantos assentos de VILÃO casaram na DB vs total identificável."""
    villain_uids = {k: seat_to_id.get(k) for k in seat_to_id if k != 'hero'}
    matched_seats = sorted(k for k in (hud or {}) if k != 'hero')
    return dict(matched=len(matched_seats), total=len(villain_uids),
                uids=villain_uids, matched_seats=matched_seats,
                villain_seat=vseat, villain_matched=bool(vstats),
                db_size=len(db or {}))


# --------------------------------------------------------- dedupe por spot (custo)
_SEEN = {}
_SEEN_MAX = 1024


def _sig(site, table_key, state, hero, board):
    return (site, str(table_key), state.get('street'),
            tuple(hero or ()), tuple(board or ()),
            (state.get('to_call') or {}).get('to_call_bb'))


def _first_time(sig):
    """True só na 1ª vez que vemos este spot (limita o 2º advise/log a 1x por spot)."""
    if sig in _SEEN:
        return False
    if len(_SEEN) >= _SEEN_MAX:
        _SEEN.clear()
    _SEEN[sig] = time.time()
    return True


def reset():
    """Zera caches (DB + dedupe). Para testes."""
    _DB_CACHE.clear()
    _SEEN.clear()


# ------------------------------------------------------------------- logging
def _write(rec):
    """Append best-effort no JSONL + 1 linha no stdout. NUNCA levanta."""
    try:
        print('[villain_stats:%s] %s' % (rec.get('kind'), json.dumps(rec, ensure_ascii=False)),
              flush=True)
    except Exception:                                       # noqa: BLE001
        pass
    path = _log_path()
    try:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception:                                       # noqa: BLE001
        pass


def _now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def _emit_coverage(site, table_key, cov, state, hero, board):
    _write(dict(ts=_now(), kind='coverage', site=site, table=str(table_key),
                mode=mode(), street=state.get('street'),
                pos=(state.get('positions') or {}).get('hero'),
                hero=list(hero or []), board=list(board or []),
                matched=cov['matched'], total=cov['total'], db_size=cov['db_size'],
                uids=cov['uids'], matched_seats=cov['matched_seats'],
                villain_seat=cov['villain_seat'], villain_matched=cov['villain_matched'],
                # INSTRUMENTAÇÃO DE CHEGADA (F14 P2, padrão F12): taxa de profile NÃO-VAZIO que
                # alimentaria a decisão. Na MINHA camada de reads (este log próprio), NUNCA no
                # shadow_mode.make_record / _emit_shadow (superfície do F12).
                profile_category=cov.get('profile_category'),
                profile_nonempty=cov.get('profile_nonempty')))


def _dec(adv):
    """(recommended, fraction, size_bb) comparável. ('?',None,None) se não-dict."""
    if not isinstance(adv, dict):
        return (None, None, None)
    sz = adv.get('sizing') or {}
    return ((adv.get('recommended') or '').lower() or None, sz.get('fraction'), sz.get('size_bb'))


def _emit_delta(site, table_key, live, shadow, cov, state, hero, board):
    without, with_ = _dec(live), _dec(shadow)
    _write(dict(ts=_now(), kind='delta', site=site, table=str(table_key),
                street=state.get('street'),
                pos=(state.get('positions') or {}).get('hero'),
                hero=list(hero or []), board=list(board or []),
                to_call_bb=(state.get('to_call') or {}).get('to_call_bb'),
                pot_bb=(state.get('pot') or {}).get('pot_bb'),
                villain_seat=cov['villain_seat'], villain_uid=cov['uids'].get(cov['villain_seat']),
                without=dict(recommended=without[0], fraction=without[1], size_bb=without[2]),
                with_stats=dict(recommended=with_[0], fraction=with_[1], size_bb=with_[2])))


# ------------------------------------------------------------------- entrada
def _resolve(site, table_key, state, hero, board, seat_to_id, db):
    """hud + seleção do vilão + stats + cobertura; loga cobertura 1x por spot.
    Devolve (vstats, cov, first_time)."""
    seat_to_id = seat_to_id or {}
    db = db or {}
    try:
        import field_live
        hud = field_live.hud_from_seats(seat_to_id, db) if (seat_to_id and db) else {}
    except Exception:                                       # noqa: BLE001
        hud = {}
    vseat = pick_villain_seat(state)
    vstats = _stats_of(hud, vseat)
    cov = _coverage(seat_to_id, hud, vseat, vstats, db)
    # CHEGADA: o profile que ALIMENTARIA a decisão é não-vazio? (category != unknown). É o que
    # o modo armado entregaria; em shadow/off é só medição (a decisão viva segue advise_fn(None)).
    try:
        import hud_exploit
        _p = hud_exploit.classify_villain(vstats) if vstats else None
        cov['profile_category'] = _p['category'] if _p else None
        cov['profile_nonempty'] = bool(_p and _p['category'] != 'unknown')
    except Exception:                                       # noqa: BLE001
        cov['profile_category'], cov['profile_nonempty'] = None, False
    first = _first_time(_sig(site, table_key, state, hero, board))
    if first:
        _emit_coverage(site, table_key, cov, state, hero, board)
    return vstats, cov, first


def apply(*, site, table_key, state, hero, board, seat_to_id, db, advise_fn):
    """Roda a decisão pós-flop aplicando o villain_stats conforme o MODO, e devolve (advice, coverage).

    `advise_fn(villain_stats)` -> advice (o caller faz advise_postflop + enforce dentro dele). O módulo:
      • OFF: chama advise_fn(None) e retorna (= comportamento pré-P1(b)).
      • ARMED: resolve o vstats (defensivo) e chama advise_fn(vstats).
      • SHADOW: o VIVO é SEMPRE advise_fn(None) (idêntico ao legado); se houver vilão casado, roda
        advise_fn(vstats) à parte e LOGA o delta. Nunca altera o vivo.

    INVARIANTE: em shadow/off a advice devolvida é exatamente a de advise_fn(None)."""
    m = mode()
    if m == 'off':
        return advise_fn(None), None
    if m == 'armed':
        vstats, cov = None, None
        try:
            vstats, cov, _ = _resolve(site, table_key, state, hero, board, seat_to_id, db)
        except Exception:                                   # noqa: BLE001 — armar nunca derruba o vivo
            vstats, cov = None, None
        return advise_fn(vstats), cov
    # SHADOW (default): o vivo é o sem-stats, imutável.
    live = advise_fn(None)
    cov = None
    try:
        vstats, cov, first = _resolve(site, table_key, state, hero, board, seat_to_id, db)
        if vstats is not None and first:
            shadow = advise_fn(vstats)
            if _dec(live) != _dec(shadow):              # loga o delta SÓ quando diverge
                _emit_delta(site, table_key, live, shadow, cov, state, hero, board)
    except Exception:                                       # noqa: BLE001 — sombra nunca derruba o vivo
        pass
    return live, cov
