"""Sidecar de LOG EM SOMBRA do 3BET (vs_3bet) — IMPACTO ZERO na decisão viva.

Padrão do SQUEEZE (`squeeze_shadow.py`), com o ENDURECIMENTO da Camille (14/12): o hook é
FAIL-CLOSED e as exceções são ENGOLIDAS **E CONTADAS** (contador de módulo + registro de erro
persistido no log), jamais propagam. Nada é armado; `recommended`/`mix`/`sizing` nunca são
tocados.

Em todo spot REAL de 3bet (hero enfrentando um 3bet — `spot=='vs_3bet'`), registra a POLÍTICA
(distribuição `mix`), a AÇÃO AMOSTRADA sob semente reproduzível, a semente, e os OVERLAYS
aplicados. Append-only em `logs/shadow/3bet.jsonl`.

Detecção: `spot=='vs_3bet'` (o spot vem de `infer_live_spot`, computado FORA — este módulo
NÃO importa `preflop_advisor`, sem ciclo).

Kill-switch: LIGADO por padrão. DESLIGA com NVT_3BET_SHADOW em {0,off,false,no,nao,disable}.
PURO: não captura tela, não clica; nunca levanta.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', '3bet.jsonl')
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})
_SPOT = 'vs_3bet'

# Contador de erros do motor (FAIL-CLOSED + CONTADO). Em processo; o audit também conta os
# registros de erro persistidos (kind='3bet_shadow_error') p/ durabilidade entre processos.
_ERRORS = {'count': 0}


def error_count():
    """Quantas exceções a sombra do 3bet engoliu NESTE processo (fail-closed contado)."""
    return _ERRORS['count']


def reset_errors():
    _ERRORS['count'] = 0


def shadow_enabled(env=None):
    env = env if env is not None else os.environ
    val = str(env.get('NVT_3BET_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def is_3bet_spot(spot):
    """O spot (dict de `infer_live_spot`) é um vs_3bet (hero enfrentando um 3bet)?"""
    return isinstance(spot, dict) and spot.get('spot') == _SPOT


def _norm_cards(hero_cards):
    if hero_cards is None:
        return None
    if isinstance(hero_cards, (list, tuple)):
        return ''.join(str(c) for c in hero_cards)
    return str(hero_cards)


def _normalize_mix(mix):
    out, total = [], 0.0
    for it in (mix or []):
        if not isinstance(it, dict):
            continue
        act = it.get('action')
        if not act:
            continue
        f = it.get('frequency')
        if f is None:
            f = it.get('freq')
        try:
            f = float(f)
        except (TypeError, ValueError):
            continue
        if f < 0:
            continue
        out.append({'action': act, 'frequency': f})
        total += f
    if total <= 0:
        return []
    for it in out:
        it['frequency'] = it['frequency'] / total
    return out


def _spot_seed(*, hero_cards, hero_pos, stack_bb, spot):
    stk = str(int(round(stack_bb))) if isinstance(stack_bb, (int, float)) else ''
    key = '|'.join(str(x) for x in (
        _norm_cards(hero_cards) or '', hero_pos or '', stk,
        (spot or {}).get('spot') or '', (spot or {}).get('opener') or '',
        1 if (spot or {}).get('allin') else 0))
    return int(hashlib.sha256(key.encode('utf-8')).hexdigest()[:8], 16)


def sample_action(mix, seed):
    norm = _normalize_mix(mix)
    if not norm:
        return None
    r = random.Random(seed).random()
    acc = 0.0
    for it in norm:
        acc += it['frequency']
        if r < acc:
            return it['action']
    return norm[-1]['action']


def _overlays(result):
    ov = {}
    exp = result.get('exploit')
    if isinstance(exp, dict):
        ov['exploit'] = {'base': exp.get('base'), 'to': exp.get('to'), 'reason': exp.get('reason')}
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    overlay_cav = [c for c in caveats
                   if c.startswith('EXPLOIT_') or '_SHOVE_' in c or c.endswith('_SHOVE')
                   or 'COMMIT' in c or '4BET' in c or 'CALL_OFF' in c]
    if overlay_cav:
        ov['caveats'] = overlay_cav
    return ov


def build_record(result, *, spot, table_state=None, hero_cards=None, mode=None,
                 stage=None, seed=None, ts=None):
    """DecisionRecord de sombra do 3bet (sem gravar). None se não é vs_3bet / sem política."""
    if not isinstance(result, dict) or not is_3bet_spot(spot):
        return None
    if result.get('status') != 'ADVICE':
        return None
    mix = _normalize_mix(result.get('mix'))
    if not mix:
        return None
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    hero_seat = (table_state.get('seats') or {}).get('hero') or {}
    stack_bb = hero_seat.get('stack_bb')
    if seed is None:
        env_seed = os.environ.get('NVT_3BET_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero_cards=hero_cards, hero_pos=hero_pos, stack_bb=stack_bb, spot=spot)
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': '3bet_shadow',
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': hero_pos,
        'stack_bb': stack_bb,
        'to_call_bb': (table_state.get('to_call') or {}).get('to_call_bb'),
        'pot_bb': (table_state.get('pot') or {}).get('pot_bb'),
        'spot': spot.get('spot'),
        'opener': spot.get('opener'),
        'allin': bool(spot.get('allin')),
        'node_id': result.get('node_id') or result.get('node'),
        'validated': result.get('validated'),
        'recommended': result.get('recommended'),
        'policy': mix,
        'sampled_action': sample_action(mix, seed),
        'seed': seed,
        'overlays': _overlays(result),
    }


def _abstention_reason(result):
    """Por que o motor NÃO produziu política amostrável neste vs_3bet? MOTIVO, ou None se há
    política (não é abstenção)."""
    if not isinstance(result, dict):
        return None
    status = result.get('status')
    if status != 'ADVICE':
        return 'status=%s' % status
    if result.get('recommended') is None:
        return 'recommended=None'
    if not _normalize_mix(result.get('mix')):
        return 'sem_mix_amostravel'
    return None


def build_abstention(result, *, spot, table_state=None, hero_cards=None, mode=None,
                     stage=None, ts=None):
    """Registro de ABSTENÇÃO do motor (kind='abstention') p/ o MAPA DE COBERTURA: o spot É
    vs_3bet mas o motor não tem opinião acionável. Separado do audit de política. None se não
    é vs_3bet ou se há política."""
    if not isinstance(result, dict) or not is_3bet_spot(spot):
        return None
    reason = _abstention_reason(result)
    if reason is None:
        return None
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_seat = (table_state.get('seats') or {}).get('hero') or {}
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'abstention',
        'motor': '3bet',
        'reason': reason,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': positions.get('hero'),
        'stack_bb': hero_seat.get('stack_bb'),
        'spot': spot.get('spot'),
        'opener': spot.get('opener'),
        'allin': bool(spot.get('allin')),
        'status': result.get('status'),
        'recommended': result.get('recommended'),
    }


def _append(path, rec):
    if not path:
        return
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')


def log_decision(result, *, spot, table_state=None, hero_cards=None, mode=None,
                 stage=None, path=DEFAULT_LOG, seed=None, ts=None, env=None):
    """Grava UM registro de sombra do 3bet. FAIL-CLOSED: qualquer exceção é ENGOLIDA E
    CONTADA (contador + registro de erro persistido) e NUNCA propaga. Nunca altera `result`."""
    try:
        if not shadow_enabled(env):
            return None
        rec = build_record(result, spot=spot, table_state=table_state,
                           hero_cards=hero_cards, mode=mode, stage=stage, seed=seed, ts=ts)
        if rec is None:
            rec = build_abstention(result, spot=spot, table_state=table_state,
                                   hero_cards=hero_cards, mode=mode, stage=stage, ts=ts)
        if rec is None:
            return None
        _append(path, rec)
        return rec
    except Exception as exc:   # noqa: BLE001 — FAIL-CLOSED contado; a sombra nunca quebra a decisão
        _ERRORS['count'] += 1
        try:
            _append(path, {'ts': datetime.now(timezone.utc).isoformat(),
                           'kind': '3bet_shadow_error', 'error': '%s: %s' % (type(exc).__name__, exc)})
        except Exception:      # noqa: BLE001 — nem o registro de erro pode propagar
            pass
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
