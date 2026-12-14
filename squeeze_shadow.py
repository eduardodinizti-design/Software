"""Sidecar de LOG EM SOMBRA do SQUEEZE (Eduardo 14/12, autorizado) — IMPACTO ZERO na
decisão viva.

O cérebro segue decidindo EXATAMENTE como hoje. Este módulo só OBSERVA: em todo spot
REAL de squeeze (enfrentar um open com >=1 caller), registra o que o motor FARIA —
a POLÍTICA (distribuição `mix`), a AÇÃO AMOSTRADA sob uma SEMENTE reproduzível, a
semente usada, e os OVERLAYS aplicados (exploit pré-flop / short-stack) — append-only em
`logs/shadow/squeeze.jsonl`. Nada é armado; `recommended`/`mix`/`sizing` NUNCA são tocados.

Por que amostrar: a política de squeeze é MISTA (freq por ação). O `recommended` vivo é
determinístico (valor puro / argmax). Para estudar se a mistura está CALIBRADA, a sombra
sorteia uma ação da distribuição com uma semente estável por spot (reproduzível no replay).
O auditor (`squeeze_shadow_audit.py`) depois compara, sobre os spots logados, a FREQUÊNCIA
REALIZADA (ações amostradas) × a POLÍTICA (freqs do `mix`). Isso fecha a fase (homologação
Camille) ANTES de fiar qualquer sidecar do 3bet.

Detecção de squeeze: spot `vs_open`/`vs_open_shove` com `callers >= 1`. O spot é computado
FORA (pelo chamador, via `infer_live_spot`) e passado aqui — assim este módulo NÃO importa
`preflop_advisor` (sem ciclo de import).

Kill-switch: LIGADO por padrão (a sombra grava em toda sessão). Para DESLIGAR, defina
NVT_SQUEEZE_SHADOW em {0,off,false,no,nao,disable}. (LEI: o kill-switch é p/ DESLIGAR.)

PURO: não captura tela nem clica; só recebe o que o chamador reporta e grava. Nunca levanta.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'squeeze.jsonl')

_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

# Spots em que enfrentar um open COM caller é squeeze (resteal sobre open + flat(s)).
_SQUEEZE_SPOTS = ('vs_open', 'vs_open_shove')

# Marcadores de squeeze que o núcleo já carimba nos caveats (reforço/diagnóstico).
_SQUEEZE_CAVEATS = ('SQUEEZE_VALOR_PURO', 'SQUEEZE_VIA_3BET_SHOVE', 'MULTIWAY_')


def shadow_enabled(env=None):
    """A sombra do squeeze deve gravar? True por padrão; False só se NVT_SQUEEZE_SHADOW for
    um valor de desligamento explícito."""
    env = env if env is not None else os.environ
    val = str(env.get('NVT_SQUEEZE_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def is_squeeze_spot(spot):
    """O spot (dict de `infer_live_spot`) é um squeeze? Enfrentar open com >=1 caller."""
    if not isinstance(spot, dict):
        return False
    if spot.get('spot') not in _SQUEEZE_SPOTS:
        return False
    try:
        return int(spot.get('callers') or 0) >= 1
    except (TypeError, ValueError):
        return False


def _norm_cards(hero_cards):
    """Cartas do hero -> string estável p/ a semente e p/ o registro. Aceita lista/tupla/str."""
    if hero_cards is None:
        return None
    if isinstance(hero_cards, (list, tuple)):
        return ''.join(str(c) for c in hero_cards)
    return str(hero_cards)


def _normalize_mix(mix):
    """`mix` do motor -> lista [{action, frequency}] com freqs normalizadas (soma 1.0).
    Aceita 'frequency' ou 'freq'. Ignora itens malformados. Soma 0 -> devolve [] (sem
    distribuição amostrável)."""
    out = []
    total = 0.0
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
    """Semente DETERMINÍSTICA e estável por identidade do spot (reproduzível no replay).
    Deriva de (cartas, posição, balde de stack, spot, opener, callers). Balde de stack em
    passos de 1bb p/ não explodir a cardinalidade. Inteiro de 32 bits."""
    stk = ''
    if isinstance(stack_bb, (int, float)):
        stk = str(int(round(stack_bb)))
    key = '|'.join(str(x) for x in (
        _norm_cards(hero_cards) or '', hero_pos or '', stk,
        (spot or {}).get('spot') or '', (spot or {}).get('opener') or '',
        (spot or {}).get('callers') or 0))
    digest = hashlib.sha256(key.encode('utf-8')).hexdigest()
    return int(digest[:8], 16)


def sample_action(mix, seed):
    """Sorteia UMA ação da distribuição `mix` (já normalizada) com `random.Random(seed)`.
    Determinístico p/ a mesma (distribuição, semente). Devolve None se a distribuição é vazia."""
    norm = _normalize_mix(mix)
    if not norm:
        return None
    r = random.Random(seed).random()
    acc = 0.0
    for it in norm:
        acc += it['frequency']
        if r < acc:
            return it['action']
    return norm[-1]['action']   # proteção de borda de ponto-flutuante


def _overlays(result):
    """Overlays aplicados ao `result` -> dict p/ o registro. Captura o exploit pré-flop
    (`result['exploit']` = {base,to,reason}) e caveats de overlay (EXPLOIT_*, *_SHOVE_*,
    SQUEEZE_*). READ-ONLY sobre o result."""
    ov = {}
    exp = result.get('exploit')
    if isinstance(exp, dict):
        ov['exploit'] = {'base': exp.get('base'), 'to': exp.get('to'), 'reason': exp.get('reason')}
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    overlay_cav = [c for c in caveats
                   if c.startswith('EXPLOIT_') or c.startswith('SQUEEZE_')
                   or '_SHOVE_' in c or c.endswith('_SHOVE') or c.startswith('ISO_VS_LIMPERS')]
    if overlay_cav:
        ov['caveats'] = overlay_cav
    return ov


def _squeeze_kind(result):
    """Classifica o tipo de squeeze pelos caveats do núcleo (diagnóstico do registro)."""
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    if any(c == 'SQUEEZE_VALOR_PURO' for c in caveats):
        return 'valor_puro'
    if any(c.startswith('SQUEEZE_VIA_3BET_SHOVE') for c in caveats):
        return '3bet_shove'
    if any(c.startswith('MULTIWAY_') and 'APPROX' in c for c in caveats):
        return 'multiway_approx'
    return 'misto'


def build_record(result, *, spot, table_state=None, hero_cards=None, mode=None,
                 stage=None, seed=None, ts=None):
    """Constrói o DecisionRecord de sombra do squeeze (sem gravar). Devolve None se não é
    squeeze ou se não há política amostrável (status != ADVICE / mix vazio). PURO."""
    if not isinstance(result, dict) or not is_squeeze_spot(spot):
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
    to_call_bb = (table_state.get('to_call') or {}).get('to_call_bb')
    pot_bb = (table_state.get('pot') or {}).get('pot_bb')
    if seed is None:
        env_seed = os.environ.get('NVT_SQUEEZE_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero_cards=hero_cards, hero_pos=hero_pos,
                          stack_bb=stack_bb, spot=spot)
    sampled = sample_action(mix, seed)
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'squeeze_shadow',
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': hero_pos,
        'stack_bb': stack_bb,
        'to_call_bb': to_call_bb,
        'pot_bb': pot_bb,
        'spot': spot.get('spot'),
        'opener': spot.get('opener'),
        'callers': spot.get('callers'),
        'node_id': result.get('node_id') or result.get('node'),
        'validated': result.get('validated'),
        'recommended': result.get('recommended'),
        'squeeze_kind': _squeeze_kind(result),
        'policy': mix,                 # distribuição normalizada (a POLÍTICA)
        'sampled_action': sampled,     # ação sorteada da política sob a semente
        'seed': seed,
        'overlays': _overlays(result),
    }


def _abstention_reason(result):
    """Por que o motor NÃO produziu política amostrável neste spot de squeeze? Devolve a
    string do MOTIVO, ou None se não é abstenção (há política — não deveria chegar aqui)."""
    if not isinstance(result, dict):
        return None
    status = result.get('status')
    if status != 'ADVICE':
        return 'status=%s' % status             # ABSTAIN, OUT_OF_RANGE, erro, etc.
    if result.get('recommended') is None:
        return 'recommended=None'               # ADVICE sem ação concreta
    if not _normalize_mix(result.get('mix')):
        return 'sem_mix_amostravel'             # tem recommended, mas política não amostrável
    return None


def build_abstention(result, *, spot, table_state=None, hero_cards=None, mode=None,
                     stage=None, ts=None):
    """Constrói um registro de ABSTENÇÃO do motor (kind='abstention') p/ o MAPA DE COBERTURA
    da Camille: o spot É de squeeze, mas o motor não tem opinião acionável. Separado do audit
    de política (não polui a comparação realizada×política). Devolve None se não é squeeze ou
    se não é, de fato, uma abstenção (há política)."""
    if not isinstance(result, dict) or not is_squeeze_spot(spot):
        return None
    reason = _abstention_reason(result)
    if reason is None:
        return None
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    hero_seat = (table_state.get('seats') or {}).get('hero') or {}
    stack_bb = hero_seat.get('stack_bb')
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'abstention',
        'motor': 'squeeze',
        'reason': reason,
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': hero_pos,
        'stack_bb': stack_bb,
        'spot': spot.get('spot'),
        'opener': spot.get('opener'),
        'callers': spot.get('callers'),
        'status': result.get('status'),
        'recommended': result.get('recommended'),
    }


def log_decision(result, *, spot, table_state=None, hero_cards=None, mode=None,
                 stage=None, path=DEFAULT_LOG, seed=None, ts=None, env=None):
    """Grava UM registro de sombra do squeeze (se for squeeze). Append-only no JSONL.

    Em spot de squeeze: grava a POLÍTICA (kind='squeeze_shadow') quando há mix amostrável;
    senão grava a ABSTENÇÃO (kind='abstention', com motivo) p/ o mapa de cobertura. Fora de
    squeeze: nada. Devolve o registro gravado, ou None (não-squeeze / desligado / lixo).

    NUNCA levanta e NUNCA altera `result`: é sombra pura. O chamador ainda assim deve
    envolver em try/except (defesa em profundidade)."""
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
        if path:
            directory = os.path.dirname(path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(path, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(rec, ensure_ascii=False) + '\n')
        return rec
    except Exception:   # noqa: BLE001 — sombra nunca quebra a decisão viva
        return None


def load_records(path=DEFAULT_LOG):
    """Todos os registros de sombra do squeeze do JSONL (mais recente por último)."""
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
