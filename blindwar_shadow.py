"""Sidecar de LOG EM SOMBRA do BLIND WAR (BB × SB) — IMPACTO ZERO na decisão viva.

Padrão do SQUEEZE, endurecido (Camille 14/12): hook FAIL-CLOSED com exceções engolidas **E
CONTADAS**. Tudo em SOMBRA; `recommended`/`mix`/`sizing` nunca tocados; nada armado.

Em batalhas de blind BB×SB (hero no BB enfrentando o SB), registra a POLÍTICA (`mix`), a ação
amostrada sob semente, a semente e os overlays, em `logs/shadow/blindwar.jsonl`. Dois
sub-casos:
  - `bb_vs_sb_limp`  : o SB completou o limp (~1bb). Junto, loga a BANDA DE ISO 3–4× INDEXADA
                       POR STACK (complemento 2 da Camille) ao lado do size atual — SOMBRA,
                       não arma o size.
  - `bb_vs_sb_raise` : o SB RAISOU (não limpou). Usa o NÓ PRÓPRIO solver "BB vs raise do SB"
                       (complemento 1, EXPORTADO — cap16_blind_war) como política, pelo bucket
                       de stack 25/40/100bb; SUBSTITUI a defesa genérica NESSE nó. Uma célula
                       "—" impressa = ação OMITIDA naquele stack (NULO; nunca inventada nem
                       redistribuída). A defesa genérica do motor fica como `motor_mix_generico`.

ABSTENÇÃO (complemento Camille 14/12): quando o spot É da família BB×SB mas o motor NÃO tem
opinião acionável (status≠ADVICE, recommended=None, mix vazio), grava `kind='abstention'` com
o MOTIVO — é o MAPA DE COBERTURA (onde o motor não opina), insumo do desenho da integração.
Fora da família, silêncio (não floodar).

Detecção a partir do `table_state` (sem importar `preflop_advisor`): hero no BB + SB com
aposta. SB bet ~1bb => limp; > 1.1bb => raise.

Kill-switch: NVT_BLINDWAR_SHADOW em {0,off,false,...} DESLIGA. PURO; nunca levanta.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'blindwar.jsonl')
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

_ERRORS = {'count': 0}


def error_count():
    return _ERRORS['count']


def reset_errors():
    _ERRORS['count'] = 0


def shadow_enabled(env=None):
    env = env if env is not None else os.environ
    val = str(env.get('NVT_BLINDWAR_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def iso_band(stack_bb):
    """Banda de iso (multiplicadores lo,hi) INDEXADA POR STACK (complemento 2, Camille):
    25/40bb -> 3,0–3,5× ; 100bb -> 3,5–4,0× (onde o range de limp do SB é o mais largo).
    Interpola monotonicamente entre 40 e 100bb. Fora do intervalo, fixa nas pontas.
    SOMBRA: é só o que o iso TERIA; não arma size nenhum."""
    if not isinstance(stack_bb, (int, float)):
        return None
    s = float(stack_bb)
    if s <= 40:
        return (3.0, 3.5)
    if s >= 100:
        return (3.5, 4.0)
    frac = (s - 40.0) / 60.0
    return (round(3.0 + 0.5 * frac, 3), round(3.5 + 0.5 * frac, 3))


# --- Complemento 1 (Camille 14/12): 4º nó solver "BB vs raise do SB" (EXPORTADO) ---------
# Fonte VERBATIM: guia_base/tabelas_solver.json -> cap16_blind_war ->
# solver_preflop_SB_vs_BB_pct_das_maos, linha "BB contra o raise do SB".
# Colunas = stack efetivo 25 / 40 / 100 bb. "—" (impresso) => ação OMITIDA naquele stack
# (NULO; nunca 0 inventado nem redistribuído). As % de cada coluna já somam 100.
_BB_VS_SB_RAISE_PROV = {
    'node': 'blindwar_bb_vs_sb_raise',
    'tabela': 'cap16_blind_war/solver_preflop_SB_vs_BB_pct_das_maos',
    'linha': 'BB contra o raise do SB',
    'proveniencia': 'SOLVER',
    'nota': 'chip EV; blind war SB vs BB',
}
_BB_VS_SB_RAISE_ACTIONS = ('fold', 'call', 'three_bet', 'all_in')
_BB_VS_SB_RAISE_PCT = {
    # stack_bucket_bb -> {acao: pct}; ações AUSENTES = "—" impresso (nulo, não inventar)
    25:  {'fold': 3,  'call': 84, 'three_bet': 7, 'all_in': 6},
    40:  {'call': 87, 'three_bet': 13},             # fold "—", all_in "—"
    100: {'fold': 28, 'call': 60, 'three_bet': 12},  # all_in "—"
}


def _nearest_raise_bucket(stack_bb):
    """Bucket 25/40/100 mais próximo (LEI referência=autoridade, bucket próximo).
    Pontos médios: 32,5 (25|40) e 70 (40|100)."""
    if not isinstance(stack_bb, (int, float)):
        return None
    s = float(stack_bb)
    if s <= 32.5:
        return 25
    if s <= 70.0:
        return 40
    return 100


def bb_vs_sb_raise_node(stack_bb):
    """Nó próprio "BB vs raise do SB" (SOMBRA) pelo bucket de stack mais próximo. Retorna
    {'bucket_bb','policy'(normalizada),'omitidas'(ações "—"), ...proveniência} ou None se não
    dá p/ bucketizar (stack desconhecido). NÃO inventa o "—": a ação omitida fica FORA da
    policy e é listada em 'omitidas'."""
    bucket = _nearest_raise_bucket(stack_bb)
    if bucket is None:
        return None
    pct = _BB_VS_SB_RAISE_PCT[bucket]
    policy = _normalize_mix([{'action': a, 'frequency': pct[a]}
                             for a in _BB_VS_SB_RAISE_ACTIONS if a in pct])
    omitidas = [a for a in _BB_VS_SB_RAISE_ACTIONS if a not in pct]
    node = dict(_BB_VS_SB_RAISE_PROV)
    node.update({'bucket_bb': bucket, 'policy': policy, 'omitidas': omitidas})
    return node


def _sb_seat_and_bet(table_state):
    positions = table_state.get('positions') or {}
    sb_seat = next((s for s, p in positions.items() if p == 'SB'), None)
    if sb_seat is None:
        return None, None
    bet = next((b.get('bet_bb') for b in (table_state.get('bets') or [])
                if b.get('seat') == sb_seat and isinstance(b.get('bet_bb'), (int, float))), None)
    return sb_seat, bet


def classify_blindwar(spot, table_state):
    """-> {'subtype': 'bb_vs_sb_limp'|'bb_vs_sb_raise', 'sb_bet': float} ou None.
    Requer hero no BB e o SB com aposta (limp ~1bb ou raise > 1.1bb)."""
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    if positions.get('hero') != 'BB':
        return None
    _, sb_bet = _sb_seat_and_bet(table_state)
    if not isinstance(sb_bet, (int, float)) or sb_bet <= 0:
        return None
    # opener declarado (se houver) deve ser o SB — senão há outro agressor, não é blind war puro.
    opener = (spot or {}).get('opener')
    if opener not in (None, 'SB'):
        return None
    if 0.9 <= sb_bet <= 1.1:
        return {'subtype': 'bb_vs_sb_limp', 'sb_bet': sb_bet}
    if sb_bet > 1.1:
        return {'subtype': 'bb_vs_sb_raise', 'sb_bet': sb_bet}
    return None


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


def _spot_seed(*, hero_cards, stack_bb, subtype):
    stk = str(int(round(stack_bb))) if isinstance(stack_bb, (int, float)) else ''
    key = '|'.join((_norm_cards(hero_cards) or '', 'BB', stk, subtype or ''))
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
    cav = [c for c in caveats if c.startswith('EXPLOIT_') or 'ISO' in c or 'LIMP' in c
           or 'BLIND' in c or '_SHOVE' in c]
    if cav:
        ov['caveats'] = cav
    return ov


def _has_raise(mix, recommended):
    aggr = ('raise', 'three_bet', 'isolate', 'iso', 'bet', 'all_in', 'open_raise')
    if recommended in aggr:
        return True
    return any(isinstance(it, dict) and it.get('action') in aggr for it in (mix or []))


def _abstention_record(*, subtype, cls, reason, mode, stage, hero_cards, stack_bb,
                       result, node=None, ts=None):
    """Registro de ABSTENÇÃO (mapa de cobertura): o spot É da família mas o motor não opina."""
    rec = {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'abstention',
        'family': 'blindwar',
        'subtype': subtype,
        'reason': reason,
        'sb_bet_bb': cls.get('sb_bet'),
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': 'BB',
        'stack_bb': stack_bb,
        'motor_status': result.get('status'),
        'motor_recommended': result.get('recommended'),
    }
    if node is not None:   # o solver tem cobertura mesmo quando o motor abstém (insumo integração)
        rec['node_referencia'] = {k: node[k] for k in ('node', 'bucket_bb', 'policy', 'omitidas',
                                                       'proveniencia')}
    return rec


def build_record(result, *, spot, table_state=None, hero_cards=None, mode=None,
                 stage=None, seed=None, ts=None):
    """DecisionRecord de sombra do blind war (sem gravar).
    - None se o spot NÃO é da família BB×SB (silêncio, não floodar o log).
    - kind='abstention' (mapa de cobertura) se É família mas o motor não tem opinião acionável.
    - kind='blindwar_shadow' com a POLÍTICA caso contrário. No `bb_vs_sb_raise` a política é o
      NÓ PRÓPRIO solver "BB vs raise do SB" (substitui a defesa genérica nesse nó)."""
    if not isinstance(result, dict):
        return None
    cls = classify_blindwar(spot, table_state)
    if cls is None:
        return None
    subtype = cls['subtype']
    table_state = table_state or {}
    hero_seat = (table_state.get('seats') or {}).get('hero') or {}
    stack_bb = hero_seat.get('stack_bb')
    node = bb_vs_sb_raise_node(stack_bb) if subtype == 'bb_vs_sb_raise' else None

    # ABSTENÇÃO do motor (Camille 14/12): família, mas sem opinião acionável -> mapa de cobertura.
    if result.get('status') != 'ADVICE':
        return _abstention_record(subtype=subtype, cls=cls,
                                  reason='status=%r' % result.get('status'), mode=mode,
                                  stage=stage, hero_cards=hero_cards, stack_bb=stack_bb,
                                  result=result, node=node, ts=ts)

    engine_mix = _normalize_mix(result.get('mix'))

    # Política por subtype: no raise, o NÓ PRÓPRIO substitui a defesa genérica.
    node_source = None
    if subtype == 'bb_vs_sb_raise':
        if node is not None:
            policy = node['policy']
            node_source = {k: node[k] for k in ('node', 'tabela', 'linha', 'proveniencia',
                                                'nota', 'bucket_bb', 'omitidas')}
        else:   # nó exportado, mas sem stack p/ escolher coluna -> cai na defesa genérica
            policy = engine_mix
            node_source = {'node': 'blindwar_bb_vs_sb_raise', 'status': 'STACK_DESCONHECIDO',
                           'proveniencia': 'SOLVER',
                           'nota': 'no exportado, stack desconhecido p/ bucket 25/40/100; '
                                   'logando defesa generica'}
    else:
        policy = engine_mix

    if not policy:   # família + ADVICE, mas sem política amostrável -> abstenção (cobertura)
        reason = 'recommended=None' if result.get('recommended') is None else 'mix vazio'
        return _abstention_record(subtype=subtype, cls=cls, reason=reason, mode=mode,
                                  stage=stage, hero_cards=hero_cards, stack_bb=stack_bb,
                                  result=result, node=node, ts=ts)

    if seed is None:
        env_seed = os.environ.get('NVT_BLINDWAR_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero_cards=hero_cards, stack_bb=stack_bb, subtype=subtype)
    rec = {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'blindwar_shadow',
        'subtype': subtype,
        'sb_bet_bb': cls['sb_bet'],
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero_cards),
        'hero_pos': 'BB',
        'stack_bb': stack_bb,
        'to_call_bb': (table_state.get('to_call') or {}).get('to_call_bb'),
        'pot_bb': (table_state.get('pot') or {}).get('pot_bb'),
        'node_id': result.get('node_id') or result.get('node'),
        'validated': result.get('validated'),
        'recommended': result.get('recommended'),
        'policy': policy,
        'sampled_action': sample_action(policy, seed),
        'seed': seed,
        'overlays': _overlays(result),
    }
    # Complemento 2 (SOMBRA): quando o SB limpa e o motor consideraria raise (iso), loga a
    # BANDA DE ISO 3–4× indexada por stack AO LADO do size atual do motor. Não arma nada.
    if subtype == 'bb_vs_sb_limp' and _has_raise(policy, result.get('recommended')):
        cur = result.get('sizing') or {}
        rec['iso_band_shadow'] = {
            'band_x': iso_band(stack_bb),
            'size_atual_bb': cur.get('size_bb'),
            'nota': 'complemento 2 Camille: iso 3–4x indexado por stack (SOMBRA; size atual intocado)',
        }
    # Complemento 1 (RESOLVIDO): BB vs RAISE do SB usa o NÓ PRÓPRIO solver (substitui a defesa
    # genérica). A defesa genérica do motor fica ao lado como `motor_mix_generico` (divergência).
    if subtype == 'bb_vs_sb_raise':
        rec['node_source'] = node_source
        rec['motor_mix_generico'] = engine_mix
    return rec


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
    """Grava UM registro de sombra do blind war. FAIL-CLOSED: exceção ENGOLIDA E CONTADA,
    nunca propaga; nunca altera `result`."""
    try:
        if not shadow_enabled(env):
            return None
        rec = build_record(result, spot=spot, table_state=table_state,
                           hero_cards=hero_cards, mode=mode, stage=stage, seed=seed, ts=ts)
        if rec is None:
            return None
        _append(path, rec)
        return rec
    except Exception as exc:   # noqa: BLE001 — FAIL-CLOSED contado
        _ERRORS['count'] += 1
        try:
            _append(path, {'ts': datetime.now(timezone.utc).isoformat(),
                           'kind': 'blindwar_shadow_error',
                           'error': '%s: %s' % (type(exc).__name__, exc)})
        except Exception:      # noqa: BLE001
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
