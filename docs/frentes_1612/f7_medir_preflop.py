"""F7 — PRÉ-FLOP MEDIDO (Passo 1, READ-ONLY).

Mede o estado do pré-flop do Henrique a PARTIR DOS LOGS que já existem
(decisoes_*.jsonl do shadow_mode). NÃO importa nem toca código de decisão
(preflop_advisor / decision_contract / ranges / suprema_agente). Só LÊ JSONL.

Uso:
    python -I docs/frentes_1612/f7_medir_preflop.py <arquivo.jsonl> [<arquivo2.jsonl> ...]

Saída: tabelas em texto (itens 1-4 do despacho). Determinístico, sem efeitos colaterais.
"""
import json
import sys
from collections import Counter, defaultdict

# Spots de PRÉ-FLOP (todos os spots nomeados do shadow são pré-flop; spot=None e node=None
# é pós-flop — confirmado: nenhuma linha spot=None tem node_id/stack_bb).
PREFLOP_SPOTS = {
    'open_raise', 'open_shove',                         # first-in (RFI)
    'vs_open', 'vs_limp',                               # defesa / cold
    'vs_3bet', 'threebet_cold', '3bet_shove',           # 3bet/4bet war
    'vs_open_shove', 'call_off_vs_open_shove',
    'call_off_vs_3bet_shove',
}
FIRST_IN = {'open_raise', 'open_shove'}

AGGRO = {'raise', 'all_in', 'bet', 'three_bet', 'four_bet', 'five_bet', 'squeeze', 'isolate'}
CALLFAM = {'call', 'limp', 'overlimp', 'complete'}


def fam(a):
    if not a:
        return None
    r = a.lower().replace('-', '_')
    if any(k in r for k in ('shove', 'jam', 'allin', 'all_in')):
        return 'all_in'
    if any(k in r for k in ('raise', 'bet', 'squeeze', 'iso', '3bet', '4bet', '5bet', 'open')) and 'open_shove' not in r:
        return 'raise'
    if r in CALLFAM or 'limp' in r or 'complete' in r:
        return 'call'
    if r == 'fold':
        return 'fold'
    if r == 'check':
        return 'check'
    return r


def stack_bucket(s):
    if s is None:
        return 'sem_stack'
    try:
        s = float(s)
    except (TypeError, ValueError):
        return 'sem_stack'
    if s <= 10:
        return '<=10bb (shallow/jam)'
    if s <= 20:
        return '10-20bb'
    if s <= 30:
        return '20-30bb'
    if s <= 40:
        return '30-40bb'
    return '>40bb (deep)'


BUCKET_ORDER = ['<=10bb (shallow/jam)', '10-20bb', '20-30bb', '30-40bb', '>40bb (deep)', 'sem_stack']
POS_ORDER = ['UTG', 'UTG+1', 'UTG+2', 'LJ', 'HJ', 'CO', 'BTN', 'SB', 'BB', None]


def load(paths):
    rows = []
    for p in paths:
        for l in open(p, encoding='utf-8'):
            l = l.strip()
            if not l:
                continue
            try:
                rows.append(json.loads(l))
            except ValueError:
                pass
    return rows


def main(paths):
    rows = load(paths)
    pre = [r for r in rows if r.get('spot') in PREFLOP_SPOTS]
    print('=' * 78)
    print('FONTES:', ', '.join(paths))
    print('TOTAL linhas:', len(rows), '| PRÉ-FLOP (spot nomeado):', len(pre),
          '| pós-flop/sem-spot:', len(rows) - len(pre))
    dates = Counter((r.get('ts') or '')[:10] for r in pre)
    print('Datas (pré-flop):', dict(sorted(dates.items())))
    print('Mesas distintas (pré-flop):', len({r.get('table') for r in pre}))

    # ---------- ITEM 1: abertura / limp / cold-call por POSIÇÃO ----------
    print('\n' + '=' * 78)
    print('ITEM 1 — ABERTURA / LIMP / COLD-CALL por POSIÇÃO')
    print('-' * 78)
    print('\n[1a] FIRST-IN (RFI: spots open_raise + open_shove) — ação por posição')
    bypos = defaultdict(Counter)
    for r in pre:
        if r.get('spot') in FIRST_IN:
            bypos[r.get('position')][fam(r.get('bot_action')) or 'ABSTEM(None)'] += 1
    print(f"  {'pos':6} {'n':>4}  {'raise':>6} {'all_in':>6} {'fold':>6} {'call/limp':>9} {'abstem':>7}")
    for pos in POS_ORDER:
        if pos not in bypos:
            continue
        c = bypos[pos]
        n = sum(c.values())
        print(f"  {str(pos):6} {n:>4}  {c.get('raise',0):>6} {c.get('all_in',0):>6} "
              f"{c.get('fold',0):>6} {c.get('call',0):>9} {c.get('ABSTEM(None)',0):>7}")

    print('\n[1b] COLD-CALL / FLAT vs open (spot vs_open) — ação por posição')
    print('     (call = flat/cold-call; raise = 3bet; all_in = shove)')
    byv = defaultdict(Counter)
    for r in pre:
        if r.get('spot') == 'vs_open':
            byv[r.get('position')][fam(r.get('bot_action')) or 'ABSTEM(None)'] += 1
    print(f"  {'pos':6} {'n':>4}  {'fold':>6} {'call':>6} {'raise(3b)':>9} {'all_in':>6} {'abstem':>7}")
    for pos in POS_ORDER:
        if pos not in byv:
            continue
        c = byv[pos]
        n = sum(c.values())
        print(f"  {str(pos):6} {n:>4}  {c.get('fold',0):>6} {c.get('call',0):>6} "
              f"{c.get('raise',0):>9} {c.get('all_in',0):>6} {c.get('ABSTEM(None)',0):>7}")

    print('\n[1c] LIMP do hero — frequência (ação família call em first-in)')
    limp_actions = sum(1 for r in pre if r.get('spot') in FIRST_IN and fam(r.get('bot_action')) == 'call')
    limp_gto = sum(1 for r in pre if fam(r.get('gto_recommended')) == 'call' and r.get('spot') in FIRST_IN)
    print(f"  hero limpou (call em open_*): {limp_actions}  |  GTO recomendou limp/call em open_*: {limp_gto}")
    print(f"  vs_limp (spot): {sum(1 for r in pre if r.get('spot')=='vs_limp')} decisões")

    print('\n[1d] Distribuição de SPOTS pré-flop + ação GTO vs executada')
    for sp in sorted({r.get('spot') for r in pre}):
        sub = [r for r in pre if r.get('spot') == sp]
        acts = Counter(fam(r.get('bot_action')) or 'ABSTEM(None)' for r in sub)
        print(f"  {sp:26} n={len(sub):>4}  acoes={dict(acts)}")

    # ---------- ITEM 2: deep x shallow ----------
    print('\n' + '=' * 78)
    print('ITEM 2 — DEEP × SHALLOW (por faixa de stack, pré-flop)')
    print('-' * 78)
    print(f"  {'faixa':24} {'n':>4} {'fora':>5} {'desv':>5} {'segGTO':>6} {'segREF':>6} {'semNo':>6} {'fora%':>6}")
    bybucket = defaultdict(Counter)
    for r in pre:
        bybucket[stack_bucket(r.get('stack_bb'))][r.get('verdict')] += 1
    for b in BUCKET_ORDER:
        if b not in bybucket:
            continue
        c = bybucket[b]
        n = sum(c.values())
        fora = c.get('fora_dos_trilhos', 0)
        print(f"  {b:24} {n:>4} {fora:>5} {c.get('desvio_seguro',0):>5} "
              f"{c.get('segue_gto',0):>6} {c.get('segue_referencia',0):>6} "
              f"{c.get('sem_no',0):>6} {100.0*fora/n if n else 0:>5.1f}%")
    print('\n  [2b] ABSTENÇÃO pré-flop (bot_action=None) por faixa de stack:')
    for b in BUCKET_ORDER:
        sub = [r for r in pre if stack_bucket(r.get('stack_bb')) == b]
        if not sub:
            continue
        ab = sum(1 for r in sub if r.get('bot_action') is None)
        print(f"    {b:24} abstencoes={ab:>4}/{len(sub):<4} ({100.0*ab/len(sub):.1f}%)")

    # ---------- ITEM 2c: RAISE que abstém (trava conhecida) ----------
    print('\n  [2c] FOCO RAISE: nós pré-flop com GTO=raise-família e execução:')
    raise_nodes = [r for r in pre if fam(r.get('gto_recommended')) in ('raise',)]
    rc = Counter(fam(r.get('bot_action')) or 'ABSTEM(None)' for r in raise_nodes)
    print(f"    GTO recomendou RAISE (3bet/open): n={len(raise_nodes)}  execucao={dict(rc)}")
    shove_nodes = [r for r in pre if fam(r.get('gto_recommended')) == 'all_in']
    sc = Counter(fam(r.get('bot_action')) or 'ABSTEM(None)' for r in shove_nodes)
    print(f"    GTO recomendou ALL_IN (shove): n={len(shove_nodes)}  execucao={dict(sc)}")

    # ---------- ITEM 3: tags / stats ----------
    print('\n' + '=' * 78)
    print('ITEM 3 — EXPLORAÇÃO DE TAGS/STATS (o pré-flop usa a base de vilão?)')
    print('-' * 78)
    all_keys = set()
    for r in pre:
        all_keys |= set(r.keys())
    tag_keys = [k for k in all_keys if any(t in k.lower() for t in
                ('tag', 'stat', 'vpip', 'pfr', 'exploit', 'perfil', 'profile', 'villain', 'read'))]
    print('  Campos no registro de decisão:', sorted(all_keys))
    print('  Campos ligados a tag/stat/perfil de vilão:', tag_keys or 'NENHUM')
    engines = Counter((r.get('node_id') or '').split('|')[0] for r in pre if r.get('node_id'))
    print('  Engine do nó (node_id[0]):', dict(engines))
    print('  -> node_id codifica engine|fase|stack|spot|pos_hero|pos_vilao|extra — SEM eixo de tag/stat.')

    # ---------- ITEM 4: anti-colisão ----------
    print('\n' + '=' * 78)
    print('ITEM 4 — EVENTOS DE ANTI-COLISÃO (duo_avoid / anti-conflito)')
    print('-' * 78)
    coll = [r for r in pre if any('duo' in str(v).lower() or 'avoid' in str(v).lower()
            or 'colis' in str(v).lower() for v in r.values())]
    print('  Linhas de decisão pré-flop com marca de anti-colisão:', len(coll))
    print('  (o registro de decisão do shadow NÃO tem campo de anti-colisão; ver grep nos .out/.err)')


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    main(sys.argv[1:])
