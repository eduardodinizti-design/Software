"""Sidecar de LOG EM SOMBRA do pós-flop MULTIWAY — Camille 14/12. IMPACTO ZERO.

O cérebro decide EXATAMENTE como hoje. Este módulo só OBSERVA as decisões pós-flop em potes
MULTIWAY (>2 jogadores ativos: hero + ≥2 oponentes), onde a teoria é MAIS APERTADA que
heads-up. Registra o que o motor FARIA — a ação (`recommended`), o nº de oponentes, a street,
a textura, os caveats/overlays (penalidade multiway) — em `logs/shadow/multiway.jsonl`.
`recommended`/`sizing` NUNCA são tocados.

DEGENERAÇÃO NOMEADA: o motor pós-flop é HEURÍSTICO = MASSA PONTUAL (um `recommended`), sem
distribuição mista (`mix`). A "política" aqui é degenerada ({recommended: 1.0}); `policy_degenerate=True`
deixa explícito — não inventamos distribuição que o motor não tem.

O nº de oponentes é computado FORA (pelo chamador, via `multiway_equity.count_opponents`) e
passado aqui — assim este módulo NÃO importa `postflop_advisor` (sem ciclo de import).

Kill-switch: NVT_MULTIWAY_SHADOW em {0,off,false,no,nao,disable} DESLIGA (default ON).

FAIL-CLOSED: `log_decision` engole QUALQUER exceção, CONTA (exception_count) e devolve None —
jamais propaga para a decisão viva. PURO: não captura tela nem clica.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'multiway.jsonl')

_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

# Caveats que marcam a adaptação MULTIWAY / overlays do motor (penalidade, bloqueio de blefe).
_OVERLAY_MARKERS = ('MULTIWAY', 'PENALTY', 'PENALIDADE', 'BLUFF_BLOCK', 'N_OPP', 'OVERFOLD',
                    'ANTISPEW', 'RANGEBET', 'RANGE_BET')

_STATE = {'exceptions': 0}


def exception_count():
    """Quantas exceções a sombra engoliu nesta execução (fail-closed, contado)."""
    return _STATE['exceptions']


def reset_exception_count():
    _STATE['exceptions'] = 0


def shadow_enabled(env=None):
    env = env if env is not None else os.environ
    val = str(env.get('NVT_MULTIWAY_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def is_multiway(n_opp):
    """Pote multiway = hero + ≥2 oponentes ativos -> n_opp >= 2."""
    try:
        return int(n_opp) >= 2
    except (TypeError, ValueError):
        return False


def _street_of(result, board):
    st = (result or {}).get('street')
    if isinstance(st, str) and st.upper() in ('FLOP', 'TURN', 'RIVER'):
        return st.upper()
    if isinstance(board, (list, tuple)):
        return {3: 'FLOP', 4: 'TURN', 5: 'RIVER'}.get(len(board))
    return None


def _norm_cards(cards):
    if cards is None:
        return None
    if isinstance(cards, (list, tuple)):
        return ''.join(str(c) for c in cards)
    return str(cards)


def _overlays(caveats):
    cav = [c for c in (caveats or []) if isinstance(c, str)]
    return [c for c in cav if any(m in c.upper() for m in _OVERLAY_MARKERS)]


def _spot_seed(*, hero, board, n_opp, recommended):
    key = '|'.join(str(x) for x in (_norm_cards(hero) or '', _norm_cards(board) or '',
                                    n_opp, recommended or ''))
    return int(hashlib.sha256(key.encode('utf-8')).hexdigest()[:8], 16)


def build_record(result, *, n_opp, table_state=None, hero=None, board=None, aggressor=None,
                 mode=None, stage=None, seed=None, ts=None):
    """DecisionRecord de sombra multiway (sem gravar). None se não é multiway (n_opp<2) ou
    status != ADVICE. PURO."""
    if not isinstance(result, dict) or not is_multiway(n_opp):
        return None
    if result.get('status') != 'ADVICE':
        return None
    rec = result.get('recommended')
    if not rec:
        return None
    if seed is None:
        env_seed = os.environ.get('NVT_MULTIWAY_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero=hero, board=board, n_opp=n_opp, recommended=rec)
    policy = [{'action': rec, 'frequency': 1.0}]          # massa pontual (degenerada)
    sampled = random.Random(seed).choice([rec])
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    hero_seat = ((table_state or {}).get('seats') or {}).get('hero') or {}
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'multiway_shadow',
        'n_opp': int(n_opp),
        'n_players': int(n_opp) + 1,                      # hero + oponentes
        'street': _street_of(result, board),
        'aggressor': aggressor,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero),
        'board': _norm_cards(board),
        'board_texture': result.get('board_texture'),
        'made': result.get('made'),
        'category': result.get('category'),
        'pot_type': result.get('pot_type'),
        'hero_stack_bb': hero_seat.get('stack_bb'),
        'recommended': rec,
        'policy': policy,
        'policy_degenerate': True,       # NOMEADO: motor heurístico = massa pontual, sem mix
        'sampled_action': sampled,
        'seed': seed,
        'overlays': _overlays(caveats),
        'caveats': caveats,
    }


def build_abstention_record(result, *, n_opp, table_state=None, hero=None, board=None,
                            aggressor=None, mode=None, stage=None, reason=None, ts=None):
    """Registro de ABSTENÇÃO (Camille 14/12): o spot É multiway (n_opp>=2), mas o motor NÃO
    opinou (status != ADVICE ou recommended vazio). MAPA DE COBERTURA — onde o motor não tem
    opinião, insumo da integração. SEPARADO da política, não polui o auditor."""
    rd = result if isinstance(result, dict) else {}
    try:
        no = int(n_opp)
    except (TypeError, ValueError):
        no = None
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'multiway_shadow',
        'event': 'abstention',
        'reason': reason or 'sem decisão',
        'n_opp': no,
        'n_players': (no + 1) if no is not None else None,
        'street': _street_of(rd, board),
        'aggressor': aggressor,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero),
        'board': _norm_cards(board),
        'board_texture': rd.get('board_texture'),
        'made': rd.get('made'),
        'category': rd.get('category'),
        'pot_type': rd.get('pot_type'),
        'status': rd.get('status'),
    }


def _append(path, rec):
    if path:
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with open(path, 'a', encoding='utf-8') as fh:
            fh.write(json.dumps(rec, ensure_ascii=False) + '\n')


def log_decision(result, *, n_opp, table_state=None, hero=None, board=None, aggressor=None,
                 mode=None, stage=None, path=DEFAULT_LOG, seed=None, ts=None, env=None):
    """Grava UM registro de sombra multiway. Devolve o registro, ou None. FAIL-CLOSED:
    nunca levanta; exceção é CONTADA (exception_count) e vira None."""
    try:
        if not shadow_enabled(env):
            return None
        # ABSTENÇÃO (mapa de cobertura): o spot É multiway mas o motor não opinou.
        if isinstance(result, dict) and is_multiway(n_opp):
            status = result.get('status')
            rec_val = result.get('recommended')
            if status != 'ADVICE' or not rec_val:
                reason = ('status=%s' % status) if status != 'ADVICE' else 'recommended=None'
                arec = build_abstention_record(result, n_opp=n_opp, table_state=table_state,
                                               hero=hero, board=board, aggressor=aggressor,
                                               mode=mode, stage=stage, reason=reason, ts=ts)
                _append(path, arec)
                return arec
        rec = build_record(result, n_opp=n_opp, table_state=table_state, hero=hero,
                           board=board, aggressor=aggressor, mode=mode, stage=stage,
                           seed=seed, ts=ts)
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
