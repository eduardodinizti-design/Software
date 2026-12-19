"""Sidecar de LOG EM SOMBRA do C-BET OOP (c-bet FORA DE POSIÇÃO no flop) — Camille 14/12
(TRAVA 2a). IMPACTO ZERO na decisão viva. Espelha o padrão do squeeze (squeeze_shadow),
adaptado ao pós-flop + endurecido FAIL-CLOSED. Gêmeo do cbet_ip_shadow, mas OOP.

É c-bet (o hero TEM a iniciativa e aposta o flop), NÃO donk bet — não viola a LEI "sem donk":
o donk é o DEFENSOR OOP apostando; aqui o hero é o AGRESSOR pré-flop.

O motor pós-flop (`postflop_advisor.advise_postflop`) é HEURÍSTICO: devolve um `recommended`
determinístico, NÃO uma distribuição (`mix`). A "política" aqui é DEGENERADA — MASSA PONTUAL
em `recommended`, registrada HONESTAMENTE (`policy_kind='point_mass'`). Não inventamos mistura.

OBS: os NÓS v2 (par baixo+draw / OESD) são decisão da Camille SÓ p/ o c-bet IP. Aqui NÃO os
aplicamos; agrupamos por TEXTURA e por CLASSE DE MÃO feita (`hand_class`) p/ a homologação.

Detecção C-BET OOP: street=FLOP, hero com INICIATIVA (`aggressor=='hero'`), hero FORA DE
POSIÇÃO (`_hero_in_position` False) e to_call=0.

FAIL-CLOSED: `log_decision` NUNCA levanta e NUNCA altera `result`. Em qualquer exceção, grava
registro de erro `{event:'hook_exception'}` (CONTADO e exposto no auditor) e segue.

Kill-switch: LIGADO por padrão. Desliga com NVT_CBET_OOP_SHADOW em {0,off,false,no,nao,disable}.
PURO: não captura tela nem clica.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'cbet_oop.jsonl')
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})


def shadow_enabled(env=None):
    env = env if env is not None else os.environ
    val = str(env.get('NVT_CBET_OOP_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def _hero_in_position(positions):
    """IP/OOP do hero pós-flop (espelha postflop_advisor._hero_in_position; self-contained).
    True=age por último (IP); False=OOP; None=indeterminado."""
    rank = {'SB': 0, 'BB': 1, 'UTG': 2, 'UTG1': 3, 'UTG2': 4, 'UTG+1': 3, 'UTG+2': 4,
            'LJ': 5, 'MP': 5, 'MP1': 5, 'MP2': 6, 'HJ': 6, 'CO': 7, 'BTN': 8, 'BU': 8}
    if not positions:
        return None
    hp = rank.get(positions.get('hero'))
    if hp is None:
        return None
    vr = [rank[p] for k, p in positions.items() if k != 'hero' and p in rank]
    return (hp > max(vr)) if vr else None


def is_cbet_oop_spot(*, table_state, board, street, aggressor):
    """O spot é um c-bet FORA DE POSIÇÃO no flop? PURO, defensivo."""
    try:
        if len(board or []) != 3:          # c-bet é conceito de FLOP (3 cartas)
            return False
        if street and str(street).upper() not in ('FLOP', ''):
            return False
        if aggressor != 'hero':            # precisa da INICIATIVA (c-bet, não donk)
            return False
        positions = (table_state or {}).get('positions') or {}
        if _hero_in_position(positions) is not False:   # tem de ser OOP (False), não None/True
            return False
        tc = ((table_state or {}).get('to_call') or {}).get('to_call_bb')
        return tc in (0, 0.0, None)
    except Exception:   # noqa: BLE001
        return False


def hand_class(hero, board):
    """Classe de mão feita do hero (rótulo relativo do postflop_eval); 'desconhecida' em dúvida.
    Não é nó v2 — é só um agrupamento honesto p/ a leitura OOP."""
    try:
        import postflop_eval as pe
        st = pe.hand_strength(hero, board)
        return (st or {}).get('made') or 'desconhecida'
    except Exception:   # noqa: BLE001
        return 'desconhecida'


def _board_texture(board):
    """Rótulo de textura ('wet'/'paired'/'dry') via postflop_eval; None em dúvida. String."""
    try:
        import postflop_eval as pe
        return pe._texture_key(pe.classify_board(board))
    except Exception:   # noqa: BLE001
        return None


def _norm_cards(cards):
    if cards is None:
        return None
    if isinstance(cards, (list, tuple)):
        return ''.join(str(c) for c in cards)
    return str(cards)


def _overlays(result):
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    sizing = result.get('sizing') if isinstance(result.get('sizing'), dict) else None
    return {'caveats': caveats, 'sizing_basis': (sizing or {}).get('basis')}


def _spot_seed(*, hero, board, hero_pos, recommended):
    key = '|'.join(str(x) for x in (_norm_cards(hero) or '', _norm_cards(board) or '',
                                    hero_pos or '', recommended or ''))
    return int(hashlib.sha256(key.encode('utf-8')).hexdigest()[:8], 16)


def build_record(result, *, table_state=None, hero=None, board=None, street=None,
                 aggressor=None, mode=None, stage=None, seed=None, ts=None):
    """DecisionRecord de sombra do c-bet OOP (sem gravar). None se não é c-bet OOP ou sem ação.
    Política DEGENERADA: massa pontual em `recommended` (policy_kind='point_mass'). PURO."""
    if not isinstance(result, dict):
        return None
    if not is_cbet_oop_spot(table_state=table_state, board=board, street=street, aggressor=aggressor):
        return None
    rec = result.get('recommended')
    if not rec:
        return None
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    if seed is None:
        env_seed = os.environ.get('NVT_CBET_OOP_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero=hero, board=board, hero_pos=hero_pos, recommended=rec)
    sampled = random.Random(seed).choice([rec])   # degenerada: amostra = recommended
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'cbet_oop_shadow',
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero),
        'board': _norm_cards(board),
        'hero_pos': hero_pos,
        'street': (street or 'FLOP'),
        'aggressor': aggressor,
        'recommended': rec,
        'policy': [{'action': rec, 'frequency': 1.0}],
        'policy_kind': 'point_mass',           # motor pós-flop é determinístico: sem mix
        'sampled_action': sampled,
        'seed': seed,
        'board_texture': _board_texture(board),
        'hand_class': hand_class(hero, board),   # classe de mão feita (não é nó v2)
        'overlays': _overlays(result),
        'status': result.get('status'),
    }


def build_abstention_record(result, *, table_state=None, hero=None, board=None, street=None,
                            aggressor=None, mode=None, stage=None, reason=None, ts=None):
    """Registro de ABSTENÇÃO (Camille 14/12): o spot É c-bet OOP, mas o motor NÃO opinou
    (recommended vazio). MAPA DE COBERTURA — onde o motor não tem opinião — insumo da
    integração. SEPARADO da política (massa pontual), não polui o auditor."""
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    rd = result if isinstance(result, dict) else {}
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'cbet_oop_shadow',
        'event': 'abstention',
        'reason': reason or 'recommended=None',
        'mode': mode,
        'stage': stage,
        'hero_cards': _norm_cards(hero),
        'board': _norm_cards(board),
        'hero_pos': positions.get('hero'),
        'street': (street or 'FLOP'),
        'aggressor': aggressor,
        'board_texture': _board_texture(board),
        'hand_class': hand_class(hero, board),
        'status': rd.get('status'),
        'caveats': [c for c in (rd.get('caveats') or []) if isinstance(c, str)],
    }


def _write(path, rec):
    if not path:
        return
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    with open(path, 'a', encoding='utf-8') as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + '\n')


def log_decision(result, *, table_state=None, hero=None, board=None, street=None,
                 aggressor=None, mode=None, stage=None, path=DEFAULT_LOG, seed=None,
                 ts=None, env=None):
    """Grava UM registro de sombra do c-bet OOP. FAIL-CLOSED: NUNCA levanta, NUNCA altera
    `result`. Em exceção, grava registro de erro CONTADO (event='hook_exception') e segue.
    Devolve o registro, ou None (não-c-bet-OOP / desligado)."""
    try:
        if not shadow_enabled(env):
            return None
        # ABSTENÇÃO (mapa de cobertura): o spot É c-bet OOP mas o motor não opinou.
        is_spot = is_cbet_oop_spot(table_state=table_state, board=board, street=street,
                                   aggressor=aggressor)
        rec_val = result.get('recommended') if isinstance(result, dict) else None
        if is_spot and isinstance(result, dict) and not rec_val:
            arec = build_abstention_record(result, table_state=table_state, hero=hero, board=board,
                                           street=street, aggressor=aggressor, mode=mode,
                                           stage=stage, reason='recommended=None', ts=ts)
            _write(path, arec)
            return arec
        rec = build_record(result, table_state=table_state, hero=hero, board=board,
                           street=street, aggressor=aggressor, mode=mode, stage=stage,
                           seed=seed, ts=ts)
        if rec is None:
            return None
        _write(path, rec)
        return rec
    except Exception as exc:   # noqa: BLE001 — fail-closed: conta o erro, nunca propaga
        try:
            _write(path, {'ts': datetime.now(timezone.utc).isoformat(),
                          'kind': 'cbet_oop_shadow', 'event': 'hook_exception',
                          'error': '%s: %s' % (type(exc).__name__, exc)})
        except Exception:   # noqa: BLE001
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
