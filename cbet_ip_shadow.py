"""Sidecar de LOG EM SOMBRA do C-BET IP (c-bet EM POSIÇÃO no flop) — Camille 14/12 (TRAVA 2a).
IMPACTO ZERO na decisão viva. Espelha o padrão do squeeze (squeeze_shadow), adaptado ao
pós-flop + endurecido FAIL-CLOSED.

O motor pós-flop (`postflop_advisor.advise_postflop`) é HEURÍSTICO: devolve um `recommended`
determinístico, NÃO uma distribuição mista (`mix`). Então a "política" aqui é DEGENERADA —
uma MASSA PONTUAL em `recommended`. Registramos isso HONESTAMENTE (`policy_kind='point_mass'`,
`sampled_action == recommended`); não inventamos uma mistura que o motor não tem. O valor do
log é medir a FREQUÊNCIA REALIZADA de c-bet (bet×check) em spots reais de c-bet IP, por
textura e pelos NÓS v2 (par baixo+draw / OESD), p/ a homologação da Camille.

Detecção C-BET IP: street=FLOP, hero com INICIATIVA (`aggressor=='hero'`), hero EM POSIÇÃO
(`_hero_in_position`), e to_call=0 (primeiro a falar, sem aposta na frente).

Nós v2 (decisão Camille, EM SOMBRA — logados SEPARADAMENTE, freqs diferem; não dobrar):
  - 'par_baixo_mais_draw': PAR BAIXO no flop (G3 Camille: third_pair = par com a MENOR carta
    do board, OU underpair cujo rank fica ABAIXO da menor carta do board; second_pair/par
    médio fica FORA) E alguma gaveta real (oesd/gutshot/flush_draw/combo);
  - 'oesd': oesd sem par feito (made em {air,overcards,high_card}).

FAIL-CLOSED: `log_decision` NUNCA levanta e NUNCA altera `result`. Em qualquer exceção, grava
um registro de erro `{event:'hook_exception'}` (CONTADO e exposto no auditor) e segue.

Kill-switch: LIGADO por padrão. Desliga com NVT_CBET_IP_SHADOW em {0,off,false,no,nao,disable}.
PURO: não captura tela nem clica.
"""
import hashlib
import json
import os
import random
from datetime import datetime, timezone

DEFAULT_LOG = os.path.join('logs', 'shadow', 'cbet_ip.jsonl')
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})
_NO_PAIR = frozenset({'air', 'overcards', 'high_card'})


def shadow_enabled(env=None):
    env = env if env is not None else os.environ
    val = str(env.get('NVT_CBET_IP_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def _hero_in_position(positions):
    """IP/OOP do hero pós-flop (espelha postflop_advisor._hero_in_position; self-contained
    p/ não depender de um privado). True=age por último; None=indeterminado."""
    rank = {'SB': 0, 'BB': 1, 'UTG': 2, 'UTG1': 3, 'UTG2': 4, 'UTG+1': 3, 'UTG+2': 4,
            'LJ': 5, 'MP': 5, 'MP1': 5, 'MP2': 6, 'HJ': 6, 'CO': 7, 'BTN': 8, 'BU': 8}
    if not positions:
        return None
    hp = rank.get(positions.get('hero'))
    if hp is None:
        return None
    vr = [rank[p] for k, p in positions.items() if k != 'hero' and p in rank]
    return (hp > max(vr)) if vr else None


def is_cbet_ip_spot(*, table_state, board, street, aggressor):
    """O spot é um c-bet EM POSIÇÃO no flop? PURO, defensivo."""
    try:
        if len(board or []) != 3:          # c-bet é conceito de FLOP (3 cartas)
            return False
        if street and str(street).upper() not in ('FLOP', ''):
            return False
        if aggressor != 'hero':            # precisa da INICIATIVA
            return False
        positions = (table_state or {}).get('positions') or {}
        if _hero_in_position(positions) is not True:
            return False
        tc = ((table_state or {}).get('to_call') or {}).get('to_call_bb')
        return tc in (0, 0.0, None)
    except Exception:   # noqa: BLE001
        return False


def _rank_int(card):
    """Rank inteiro de uma carta ('Ah'->14) ou tupla (rank, naipe). None em dúvida."""
    try:
        if isinstance(card, str):
            from preflop_equity import parse_card
            return parse_card(card)[0]
        return int(card[0])
    except Exception:   # noqa: BLE001
        return None


def is_par_baixo_flop(made, hero, board):
    """G3 (Camille): PAR BAIXO no flop = third_pair (par com a MENOR carta do board) OU
    underpair cujo rank fica ABAIXO da menor carta do board. second_pair (par médio) e
    low_pair (par só de board pareado) NÃO entram — enumeração FECHADA da decisão, não
    improvisada. Ancorada na ordenação de classes do guia (top>second>third>underpair)."""
    if made == 'third_pair':
        return True
    if made == 'underpair':
        hr = [r for r in (_rank_int(c) for c in (hero or [])) if r is not None]
        br = [r for r in (_rank_int(c) for c in (board or [])) if r is not None]
        if len(hr) == 2 and hr[0] == hr[1] and br:
            return hr[0] < min(br)       # par de mão ABAIXO da menor carta do board
    return False


def classify_v2_node(hero, board):
    """Nó v2 do c-bet IP (SOMBRA): 'par_baixo_mais_draw' | 'oesd' | 'base'. Usa postflop_eval.
    'base' = nenhum dos dois nós próprios. Nunca levanta (devolve 'base' em dúvida)."""
    try:
        import postflop_eval as pe
        st = pe.hand_strength(hero, board)
        if not st:
            return 'base'
        made = st.get('made')
        dr = st.get('draws') or {}
        has_draw = bool(dr.get('oesd') or dr.get('gutshot') or dr.get('flush_draw') or dr.get('combo'))
        if is_par_baixo_flop(made, hero, board) and has_draw:
            return 'par_baixo_mais_draw'
        if dr.get('oesd') and made in _NO_PAIR:
            return 'oesd'
        return 'base'
    except Exception:   # noqa: BLE001
        return 'base'


def _board_texture(board):
    """Rótulo de textura ('wet'/'paired'/'dry') via postflop_eval; None em dúvida.
    String (hashável) p/ o agrupamento do auditor."""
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
    """Caveats/overrides pós-flop relevantes (RANGE-BET, ANTISPEW, etc.) p/ o registro."""
    caveats = [c for c in (result.get('caveats') or []) if isinstance(c, str)]
    sizing = result.get('sizing') if isinstance(result.get('sizing'), dict) else None
    return {'caveats': caveats, 'sizing_basis': (sizing or {}).get('basis')}


def _spot_seed(*, hero, board, hero_pos, recommended):
    key = '|'.join(str(x) for x in (_norm_cards(hero) or '', _norm_cards(board) or '',
                                    hero_pos or '', recommended or ''))
    return int(hashlib.sha256(key.encode('utf-8')).hexdigest()[:8], 16)


def build_record(result, *, table_state=None, hero=None, board=None, street=None,
                 aggressor=None, mode=None, stage=None, seed=None, ts=None):
    """DecisionRecord de sombra do c-bet IP (sem gravar). None se não é c-bet IP ou sem ação.
    Política DEGENERADA: massa pontual em `recommended` (policy_kind='point_mass'). PURO."""
    if not isinstance(result, dict):
        return None
    if not is_cbet_ip_spot(table_state=table_state, board=board, street=street, aggressor=aggressor):
        return None
    rec = result.get('recommended')
    if not rec:
        return None
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    hero_pos = positions.get('hero')
    if seed is None:
        env_seed = os.environ.get('NVT_CBET_IP_SEED')
        if env_seed not in (None, ''):
            try:
                seed = int(env_seed)
            except ValueError:
                seed = None
    if seed is None:
        seed = _spot_seed(hero=hero, board=board, hero_pos=hero_pos, recommended=rec)
    # política degenerada: massa pontual. amostra = recommended (determinística; semente
    # registrada só p/ paridade de formato com o squeeze — NÃO há mistura p/ sortear).
    sampled = random.Random(seed).choice([rec])
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'cbet_ip_shadow',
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
        'v2_node': classify_v2_node(hero, board),   # 'par_baixo_mais_draw' | 'oesd' | 'base'
        'overlays': _overlays(result),
        'status': result.get('status'),
    }


def build_abstention_record(result, *, table_state=None, hero=None, board=None, street=None,
                            aggressor=None, mode=None, stage=None, reason=None, ts=None):
    """Registro de ABSTENÇÃO (Camille 14/12): o spot É c-bet IP, mas o motor NÃO opinou
    (recommended vazio). É MAPA DE COBERTURA — onde o motor não tem opinião — insumo do
    desenho da integração. NÃO é decisão: fica SEPARADO da política (massa pontual) e não
    polui o auditor. Guarda o MOTIVO + status/caveats do motor p/ explicar a lacuna."""
    table_state = table_state or {}
    positions = table_state.get('positions') or {}
    rd = result if isinstance(result, dict) else {}
    return {
        'ts': ts or datetime.now(timezone.utc).isoformat(),
        'kind': 'cbet_ip_shadow',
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
        'v2_node': classify_v2_node(hero, board),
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
    """Grava UM registro de sombra do c-bet IP. FAIL-CLOSED: NUNCA levanta, NUNCA altera
    `result`. Em exceção, grava registro de erro CONTADO (event='hook_exception') e segue.
    Devolve o registro, ou None (não-c-bet-IP / desligado)."""
    try:
        if not shadow_enabled(env):
            return None
        # ABSTENÇÃO (mapa de cobertura): o spot É c-bet IP mas o motor não opinou.
        is_spot = is_cbet_ip_spot(table_state=table_state, board=board, street=street,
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
                          'kind': 'cbet_ip_shadow', 'event': 'hook_exception',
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
