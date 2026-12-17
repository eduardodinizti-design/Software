# -*- coding: utf-8 -*-
"""F18 — OF-1 EM SOMBRA VIVA (sidecar READ-ONLY sobre o advice/estado pos-flop vivos).

Liga o pacote OF-1 (postflop_overfold_shadow, variante **p1 = gate de textura OFF**, o
default confirmado) para COMPUTAR sobre os FRAMES VIVOS em SHADOW e LOGAR a divergencia
vs a decisao real. NAO toca decisao/clique: le o advice JA PRONTO + o estado, calcula o
que o OF-1 faria, e grava 1 linha por spot pos-flop em logs/shadow/of1_shadow.jsonl.

Por spot pos-flop loga: spot (rua/no), decisao_real x decisao_of1 (fold/call/...),
read_presente? (chegou profile/range de vilao — hoje depende de armed, provavel vazio),
e a classe de divergencia (concorda / of1_pagaria_onde_real_foldou / ...).

CERCA DURA (F18):
  - INVARIANCIA: a decisao VIVA e BYTE-IDENTICA com o sidecar ligado ou desligado.
    `observe_live` NAO muta o advice (nem recommended/sizing/plan nem caveats); so LE o
    advice/estado e grava no LOG PROPRIO. Prova: `python of1_shadow_live.py --invariance`.
  - Nao toca politica base (ranges/sizes/roteamento), clique/executor, nem decisoes.jsonl.
  - Variante FIXA p1 (texture_gate=False). O gate de textura (Passo 2) NAO entra aqui.
  - Kill-switch NVT_OF1_SHADOW p/ DESLIGAR (default LIGADO — a sombra arma em toda sessao).

A decisao do OF-1 e a mesma logica HOMOLOGADA offline (postflop_overfold_shadow.would_defend
+ ab_overfold.py). Este modulo so a transporta para o caminho VIVO, derivando as entradas
do advice+estado reais e registrando a divergencia. So FOLD->CALL no no OF-1; nada mais.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone

import postflop_overfold_shadow as of1

DEFAULT_LOG = os.path.join('logs', 'shadow', 'of1_shadow.jsonl')

# Kill-switch: LIGADO por padrao (instrumentacao arma em toda sessao). Para DESLIGAR,
# NVT_OF1_SHADOW em {0,off,false,no,nao,n,disable,disabled}. (LEI: o switch e p/ DESLIGAR.)
_OFF_VALUES = frozenset({'0', 'off', 'false', 'no', 'nao', 'n', 'disable', 'disabled'})

_NODE = 'OF-1_made_bluffcatcher_single_bet_HU_flop_turn'
_VARIANT = 'p1'  # texture_gate OFF (default confirmado); o gate (Passo 2) NAO entra aqui.


def enabled(env=None):
    """A sombra OF-1 deve gravar? True por padrao; False so se NVT_OF1_SHADOW for um
    valor de desligamento explicito."""
    env = env if env is not None else os.environ
    val = str(env.get('NVT_OF1_SHADOW', '') or '').strip().lower()
    return val not in _OFF_VALUES


def _street_from_board(board):
    n = len(board or [])
    return {3: 'FLOP', 4: 'TURN', 5: 'RIVER'}.get(n)


def _facing(advice, state):
    """True quando o hero enfrenta uma aposta (to_call>0). Le do advice; cai no estado."""
    tc = advice.get('to_call_bb')
    if not isinstance(tc, (int, float)):
        tc = ((state or {}).get('to_call') or {}).get('to_call_bb')
    return bool(isinstance(tc, (int, float)) and tc > 0)


def _n_opp(advice, state):
    """Numero de oponentes. Prefere o que o advisor ja contou (`opponents`); cai no
    contador do estado. None quando nao da p/ saber (would_defend trata como != 1)."""
    n = advice.get('opponents')
    if isinstance(n, int) and n >= 1:
        return n
    try:
        from multiway_equity import count_opponents
        c = count_opponents(state or {})
        if isinstance(c, int) and c >= 1:
            return c
    except Exception:  # noqa: BLE001 — sombra nunca quebra o vivo
        pass
    return None


def _read_present(advice, state):
    """Chegou READ de vilao ao no (profile/range/stats)? Devolve (bool, fonte). Hoje
    depende de armed -> provavel vazio. Best-effort e honesto (so sinaliza o que viu)."""
    adv = advice or {}
    if adv.get('profile'):
        return True, 'profile'
    if adv.get('villain_stats'):
        return True, 'villain_stats'
    src = adv.get('villain_range_source')
    # villain_range_source = meta dict quando houve range; {'reason': ...} quando NAO houve.
    if isinstance(src, dict) and 'reason' not in src and src:
        return True, 'villain_range'
    if adv.get('exploit') or adv.get('exploit_shadow'):
        return True, 'exploit'
    # HUD lido no estado p/ algum assento (sinal fraco de read disponivel)
    if (state or {}).get('hud'):
        return True, 'hud'
    return False, None


def derive_inputs(advice, state):
    """Extrai, do advice+estado VIVOS, as entradas do no OF-1. Campos que o advice vivo
    nao ecoa (villain_line/pot_type/villain_passive) caem no default vivo (None) — o
    MESMO que o advisor ja assume quando a sala nao os informa; registrado em `inputs_note`."""
    adv = advice or {}
    board = (state or {}).get('board') or []
    read_present, read_source = _read_present(adv, state)
    return dict(
        recommended=adv.get('recommended'),
        made=adv.get('made'),
        pot_odds=adv.get('pot_odds'),
        street=adv.get('street') or _street_from_board(board),
        n_opp=_n_opp(adv, state),
        facing=_facing(adv, state),
        # nao ecoados pelo advice vivo -> default vivo (None); honesto e documentado:
        villain_line=adv.get('villain_line'),
        pot_type=adv.get('pot_type'),
        villain_passive=adv.get('villain_passive'),
        read_present=read_present,
        read_source=read_source,
    )


def evaluate(advice, state):
    """PURO (nao muta nada). Devolve o registro de divergencia OF-1 x real para UM spot
    pos-flop, ou None quando nao ha decisao pos-flop concreta p/ comparar.

    Usa a variante FIXA p1 (texture_gate=False) — a mesma de ab_overfold/homologacao."""
    adv = advice or {}
    if adv.get('phase') != 'postflop':
        return None
    rec = adv.get('recommended')
    if not rec:                                   # ABSTAIN/sem recomendacao -> nada a comparar
        return None
    inp = derive_inputs(adv, state)
    fired = of1.would_defend(
        recommended=inp['recommended'], made=inp['made'], pot_odds=inp['pot_odds'],
        street=inp['street'], n_opp=inp['n_opp'] if inp['n_opp'] is not None else 0,
        facing=inp['facing'], villain_line=inp['villain_line'],
        pot_type=inp['pot_type'], villain_passive=inp['villain_passive'],
        texture_gate=False)                       # p1: gate OFF, FIXO
    decisao_real = rec
    decisao_of1 = 'call' if fired else rec
    if fired:
        divergence = 'of1_pagaria_onde_real_foldou'
    elif str(rec).lower() == 'fold':
        divergence = 'concorda_fold'              # real foldou e o no OF-1 NAO casou -> concordam
    else:
        divergence = 'concorda'                   # spot que nao e fold -> OF-1 nunca atua
    return dict(
        node=_NODE, variant=_VARIANT, texture_gate=False,
        street=inp['street'], made=inp['made'], pot_odds=inp['pot_odds'],
        n_opp=inp['n_opp'], facing=inp['facing'], pot_type=inp['pot_type'],
        villain_line=inp['villain_line'], villain_passive=inp['villain_passive'],
        read_present=inp['read_present'], read_source=inp['read_source'],
        decisao_real=decisao_real, decisao_of1=decisao_of1,
        of1_fired=fired, divergence=divergence,
        mdf=of1.mdf(inp['pot_odds']) if fired else None,
        inputs_note='advice+state vivos; villain_line/pot_type/villain_passive = default vivo (None) '
                    'quando a sala nao informa (mesmo que o advisor assume)',
    )


class Of1ShadowLog:
    """Escritor append-only do log proprio da F18 (logs/shadow/of1_shadow.jsonl).

    Dedup por (table, hand_id, street, decisao_real, made) -> 1 linha por SPOT pos-flop
    (nao por frame), evitando spam quando o observador recomputa o mesmo estado a cada
    frame. Best-effort: nunca levanta (sombra jamais derruba o vivo)."""

    def __init__(self, path=DEFAULT_LOG, *, dedup=True, max_seen=20000):
        self.path = path
        self._dedup = dedup
        self._seen = set()
        self._max_seen = max_seen

    def _key(self, rec, table, hand_id):
        return (table, hand_id, rec.get('street'), rec.get('decisao_real'), rec.get('made'))

    def write(self, rec, *, table=None, hand_id=None, ts=None):
        if not isinstance(rec, dict):
            return False
        if self._dedup:
            k = self._key(rec, table, hand_id)
            if k in self._seen:
                return False
            if len(self._seen) >= self._max_seen:
                self._seen.clear()                # cap de memoria em sessao longa
            self._seen.add(k)
        line = dict(rec)
        line['ts'] = ts or datetime.now(timezone.utc).isoformat()
        line['table'] = table
        line['hand_id'] = hand_id
        try:
            directory = os.path.dirname(self.path)
            if directory:
                os.makedirs(directory, exist_ok=True)
            with open(self.path, 'a', encoding='utf-8') as fh:
                fh.write(json.dumps(line, ensure_ascii=False) + '\n')
            return True
        except Exception:  # noqa: BLE001 — log best-effort
            return False


_DEFAULT_LOG_SINGLETON = None


def _default_log():
    global _DEFAULT_LOG_SINGLETON
    if _DEFAULT_LOG_SINGLETON is None:
        _DEFAULT_LOG_SINGLETON = Of1ShadowLog()
    return _DEFAULT_LOG_SINGLETON


def observe_live(advice, state, *, table=None, hand_id=None, log=None, env=None):
    """ENTRADA VIVA (best-effort, NUNCA levanta, NUNCA muta o advice).

    Le o advice pos-flop ja pronto + o estado, calcula a divergencia OF-1 x real (p1) e
    grava 1 linha no log proprio. Devolve o registro (p/ teste/overlay) ou None.

    INVARIANCIA: o advice de entrada sai INTOCADO; nada aqui altera recommended/sizing/
    plan/caveats. A decisao viva e identica com esta chamada presente ou ausente."""
    try:
        if not enabled(env):
            return None
        rec = evaluate(advice, state)
        if rec is None:
            return None
        (log or _default_log()).write(rec, table=table, hand_id=hand_id)
        return rec
    except Exception:  # noqa: BLE001 — sombra jamais derruba o vivo
        return None


# =========================================================================
# CLI: medicao sobre corpus real + provas (invariancia / autoteste).
# =========================================================================
def _corpus_rows(texture_gate=False):
    """Reusa a reconstrucao de spot do scorecard (mesmo corpus do guia, 1826 fixtures)
    e roda a decisao VIVA (evaluate) sobre o advice real de cada fixture. Cruza o
    resultado com ab_overfold (fonte homologada) p/ provar que o caminho vivo reproduz
    a variante p1."""
    import json as _json
    import scorecard_guia_posflop as sc
    import postflop_advisor
    from multiway_equity import count_opponents
    with open(sc.CORPUS, 'r', encoding='utf-8') as f:
        data = _json.load(f)
    out = []
    for fx in data:
        spot = sc.classify_spot(fx)
        ts, kw = sc.build_state(fx, spot)
        adv = postflop_advisor.advise_postflop(ts, fx['hand'], fx['board'], **kw)
        if not isinstance(adv, dict):
            continue
        # o advise_postflop nao ecoa pot_type/villain_line/n_opp no dict publico do mesmo
        # jeito do vivo; p/ medir o no com fidelidade, injeta o contexto conhecido do spot
        # (o vivo faz o mesmo quando tem tracker). read_present=False (corpus do guia nao
        # traz profile/range de vilao).
        adv = dict(adv)
        adv.setdefault('opponents', count_opponents(ts))
        adv['pot_type'] = spot.get('pot_type')
        adv['villain_line'] = spot.get('villain_line')
        rec = evaluate(adv, {'board': fx['board'],
                             'to_call': {'to_call_bb': 1 if spot.get('facing') else 0}})
        out.append((fx, spot, adv, rec))
    return out


def _cmd_corpus():
    rows = _corpus_rows()
    post = [r for r in rows if r[3] is not None]
    fired = [r for r in post if r[3]['of1_fired']]
    folds = [r for r in post if str(r[2].get('recommended')).lower() == 'fold']
    reads = [r for r in post if r[3]['read_present']]
    p = print
    p('=' * 72)
    p('F18 OF-1 SOMBRA VIVA — medicao da decisao viva (evaluate) sobre corpus real')
    p('corpus: guia pos-flop (scorecard) — variante p1 (texture_gate OFF)')
    p('=' * 72)
    p('spots pos-flop com decisao: %d' % len(post))
    p('  folds reais pos-flop     : %d' % len(folds))
    p('  OF-1 DISPAROU (fold->call): %d' % len(fired))
    p('  divergencia (OF-1 x real): %.1f%% dos folds  |  %.1f%% dos spots'
      % (100.0 * len(fired) / max(1, len(folds)), 100.0 * len(fired) / max(1, len(post))))
    p('  spots com READ presente  : %d  (corpus do guia nao traz read de vilao)' % len(reads))
    # cruzamento com a fonte homologada (ab_overfold)
    try:
        import ab_overfold
        ab = ab_overfold._eval_all(texture_gate=False)
        ab_fired = sum(1 for r in ab if r['fired'])
        p('')
        p('CRUZAMENTO com ab_overfold (fonte homologada p1): fired ab=%d  vivo=%d  -> %s'
          % (ab_fired, len(fired), 'IGUAL' if ab_fired == len(fired) else 'DIVERGE'))
    except Exception as e:  # noqa: BLE001
        p('  (cruzamento ab_overfold indisponivel: %s)' % e)
    p('')
    p('amostra de registros vivos (as linhas gravadas em of1_shadow.jsonl):')
    for fx, spot, adv, rec in fired[:5]:
        p('  %-12s %-5s board=%-10s hero=%-5s | real=%s of1=%s div=%s read=%s'
          % (fx['section'], fx['street'], ''.join(fx['board']), ''.join(fx['hand']),
             rec['decisao_real'], rec['decisao_of1'], rec['divergence'], rec['read_present']))


def _cmd_invariance():
    """Prova de invariancia: observe_live NUNCA muta o advice. Compara o advice (json
    canonico) antes e depois da chamada, no no OF-1 (onde o pacote 'atuaria')."""
    import copy
    base = dict(phase='postflop', recommended='fold', made='second_pair', pot_odds=0.27,
                street='FLOP', opponents=1, to_call_bb=2.0, sizing={'size_bb': 0.0},
                caveats=['X'], plan={'action': 'fold'})
    before = json.dumps(base, sort_keys=True, default=str)
    snapshot = copy.deepcopy(base)
    rec = observe_live(base, {'board': ['Ks', '7d', '2c'], 'to_call': {'to_call_bb': 2.0}},
                       table='T', hand_id='H1', log=Of1ShadowLog(path=os.devnull, dedup=False))
    after = json.dumps(base, sort_keys=True, default=str)
    ok = before == after and base == snapshot
    print('INVARIANCIA observe_live: advice byte-identico on/off -> %s' % ('OK' if ok else 'FALHA'))
    print('  OF-1 disparou no no (so-log): %s | decisao_real=%s decisao_of1=%s'
          % (rec and rec['of1_fired'], rec and rec['decisao_real'], rec and rec['decisao_of1']))
    print('  recommended intocado: %s (= fold)' % base['recommended'])
    # DESLIGADO: nada computa/grava
    off = observe_live(base, {'board': ['Ks', '7d', '2c']}, env={'NVT_OF1_SHADOW': 'off'},
                       log=Of1ShadowLog(path=os.devnull))
    print('  kill-switch NVT_OF1_SHADOW=off -> observe_live devolve None: %s' % (off is None))
    return 0 if ok else 1


def main(argv=None):
    import sys
    argv = list(sys.argv[1:] if argv is None else argv)
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    if '--invariance' in argv:
        return _cmd_invariance()
    _cmd_corpus()
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
