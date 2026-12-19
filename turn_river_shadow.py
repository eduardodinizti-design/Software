"""Sidecar de LOG EM SOMBRA do pós-flop TURN/RIVER (barris) — Camille 14/12. IMPACTO ZERO.

O cérebro decide EXATAMENTE como hoje. Este módulo só OBSERVA as decisões de TURN (2º barril)
e RIVER (3º barril): registra o que o motor FARIA — a ação (`recommended`), se é um BARRIL
(aposta com iniciativa), a street, a textura, os caveats/overlays aplicados — append-only em
`logs/shadow/turn_river.jsonl`. `recommended`/`sizing` NUNCA são tocados.

DEGENERAÇÃO NOMEADA: o motor pós-flop é HEURÍSTICO e produz MASSA PONTUAL (um único
`recommended`), NÃO uma distribuição mista como o pré-flop (`mix`). Portanto a "política" aqui
é degenerada ({recommended: 1.0}) e a ação amostrada É o próprio recommended. O campo
`policy_degenerate=True` deixa isso EXPLÍCITO — não inventamos distribuição que o motor não tem.

Kill-switch: LIGADO por padrão. Para DESLIGAR, defina NVT_TURNRIVER_SHADOW em
{0,off,false,no,nao,disable}.

FAIL-CLOSED: `log_decision` engole QUALQUER exceção, CONTA (exception_count) e devolve None —
jamais propaga para a decisão viva. PURO: não captura tela nem clica.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'turn_river.jsonl')

_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

_STREETS = ('TURN', 'RIVER')
_BARREL_LEVEL = {'TURN': 2, 'RIVER': 3}          # 2º barril no turn, 3º no river
_AGGRO = ('bet', 'raise')

# Caveats que marcam OVERLAYS/overrides do motor pós-flop (ARM anti-spew / range-bet / barris).
_OVERLAY_MARKERS = ('ANTISPEW', 'RANGEBET', 'RANGE_BET', 'BARREL', 'BARRIL', 'SCARE',
                    'GEOMETRIC', 'GEOMETRICO', 'POOL', 'OVERRIDE', 'MIXADO', 'VALOR')

# Contador de exceções engolidas (FAIL-CLOSED): exposto no auditor. Nunca some silenciosamente.
_STATE = {'exceptions': 0}


def exception_count():
    """Quantas exceções a sombra engoliu nesta execução (fail-closed, contado)."""
    return _STATE['exceptions']


def reset_exception_count():
    _STATE['exceptions'] = 0


def shadow_enabled(env=None):
    env = env if env is not None else os.environ
    val = str(env.get('NVT_TURNRIVER_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def _street_of(result, board):
    st = (result or {}).get('street')
    if isinstance(st, str) and st.upper() in ('FLOP', 'TURN', 'RIVER'):
        return st.upper()
    if isinstance(board, (list, tuple)):
        return {3: 'FLOP', 4: 'TURN', 5: 'RIVER'}.get(len(board))
    return None


def is_turn_river(result, board=None):
    return _street_of(result, board) in _STREETS


def _norm_cards(cards):
    if cards is None:
        return None
    if isinstance(cards, (list, tuple)):
        return ''.join(str(c) for c in cards)
    return str(cards)


def _overlays(caveats):
    cav = [c for c in (caveats or []) if isinstance(c, str)]
    return [c for c in cav if any(m in c.upper() for m in _OVERLAY_MARKERS)]


def _spot_seed(*, hero, board, street, recommended):
    key = '|'.join(str(x) for x in (_norm_cards(hero) or '', _norm_cards(board) or '',
                                    street or '', recommended or ''))
    return int(hashlib.sha256(key.encode('utf-8')).hexdigest()[:8], 16)


def build_record(result, *, table_state=None, hero=None, board=None, aggressor=None,
                 mode=None, stage=None, seed=None, ts=None):
    """DecisionRecord de sombra do barril turn/river (sem gravar). None se não é turn/river
    ou status != ADVICE. PURO."""
    if not isinstance(result, dict) or not is_turn_river(result, board):
        return None
    if result.get('status') != 'ADVICE':
        return None
    rec = result.get('recommended')
    if not rec:
        return None
    street = _street_of(result, board)
    is_barrel = rec in _AGGRO and aggressor == 'hero'
    if seed is None:
        env_seed = os.environ.get('NVT_TURNRIVER_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero=hero, board=board, street=street, recommended=rec)
    # Política DEGENERADA (massa pontual): o motor não dá mistura. Amostra = o próprio rec.
    policy = [{'action': rec, 'frequency': 1.0}]
    sampled = random.Random(seed).choice([rec])
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    hero_seat = ((table_state or {}).get('seats') or {}).get('hero') or {}
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'turn_river_shadow',
        'street': street,
        'barrel_level': _BARREL_LEVEL.get(street),
        'is_barrel': is_barrel,
        'aggressor': aggressor,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero),
        'board': _norm_cards(board),
        'board_texture': result.get('board_texture'),
        'made': result.get('made'),
        'category': result.get('category'),
        'hero_stack_bb': hero_seat.get('stack_bb'),
        'recommended': rec,
        'policy': policy,
        'policy_degenerate': True,       # NOMEADO: motor heurístico = massa pontual, sem mix
        'sampled_action': sampled,
        'seed': seed,
        'overlays': _overlays(caveats),
        'caveats': caveats,
    }


def build_abstention_record(result, *, table_state=None, hero=None, board=None, aggressor=None,
                            mode=None, stage=None, reason=None, ts=None):
    """Registro de ABSTENÇÃO (Camille 14/12): o spot É turn/river, mas o motor NÃO opinou
    (status != ADVICE ou recommended vazio). MAPA DE COBERTURA — onde o motor não tem opinião,
    insumo da integração. SEPARADO da política, não polui o auditor."""
    rd = result if isinstance(result, dict) else {}
    street = _street_of(rd, board)
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'turn_river_shadow',
        'event': 'abstention',
        'reason': reason or 'sem decisão',
        'street': street,
        'barrel_level': _BARREL_LEVEL.get(street),
        'aggressor': aggressor,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero),
        'board': _norm_cards(board),
        'board_texture': rd.get('board_texture'),
        'made': rd.get('made'),
        'category': rd.get('category'),
        'status': rd.get('status'),
    }


def _append(path, rec):
    if path:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')


def log_decision(result, *, table_state=None, hero=None, board=None, aggressor=None,
                 mode=None, stage=None, path=DEFAULT_LOG, seed=None, ts=None, env=None):
    """Grava UM registro de sombra turn/river. Devolve o registro, ou None. FAIL-CLOSED:
    nunca levanta; exceção é CONTADA (exception_count) e vira None."""
    try:
        if not shadow_enabled(env):
            return None
        # ABSTENÇÃO (mapa de cobertura): o spot É turn/river mas o motor não opinou.
        if isinstance(result, dict) and is_turn_river(result, board):
            status = result.get('status')
            rec_val = result.get('recommended')
            if status != 'ADVICE' or not rec_val:
                reason = ('status=%s' % status) if status != 'ADVICE' else 'recommended=None'
                arec = build_abstention_record(result, table_state=table_state, hero=hero,
                                               board=board, aggressor=aggressor, mode=mode,
                                               stage=stage, reason=reason, ts=ts)
                _append(path, arec)
                return arec
        rec = build_record(result, table_state=table_state, hero=hero, board=board,
                           aggressor=aggressor, mode=mode, stage=stage, seed=seed, ts=ts)
        if rec is None:
            return None
        _append(path, rec)
        return rec
    except Exception:   # noqa: BLE001 — FAIL-CLOSED: conta e segue; a decisão viva não cai
        _STATE['exceptions'] += 1
        return None


def load_records(path=DEFAULT_LOG):
    if not os.path.exists(path):
        return []
    rows = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    rows.append(json.loads(line))
                except ValueError:
                    pass
    return rows
