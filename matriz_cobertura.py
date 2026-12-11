"""P-D1+P-D2 — MATRIZ de cobertura a partir das caveats reais (baseline_dump.json).

Classifica cada spot real: resolved | borrowed | absent, por
  faixa de stack  x  nº de jogadores (table size)  x  tipo de spot.
NAO inventa range. A classificacao sai SO do que o cerebro declarou (caveats).
"""
import json, re, sys, collections

dump = sys.argv[1]
with open(dump, encoding='utf-8') as fh:
    decs = json.load(fh)

RE_BUCK = re.compile(r'STACK_BUCKETED_([\d.]+)_TO_(\d+)BB')
RE_BORR = re.compile(r'STACK_BORROWED_(\d+)BB_TO_(\d+)BB')
RE_TBL  = re.compile(r'TABLE_(\d+)HANDED_USING_9MAX_REF')

BORROW_STACK = ('NVT_REFERENCE_SHORT_STACK_ONLY', 'STACK_BUCKETED', 'STACK_BORROWED',
                'NASH_SHADOW_NEAREST_BUCKET_APPROX')
BORROW_POST  = ('POSTFLOP_HEURISTIC_NO_SOLVER', 'SINGLE_FRAME_NO_VILLAIN_MODEL', 'SPR_PROXY')

def stack_bin(bb):
    if bb is None: return '?'
    if bb <= 10: return '<=10bb'
    if bb <= 20: return '10-20bb'
    if bb <= 30: return '20-30bb'
    if bb <= 45: return '30-45bb'
    return '45bb+'

def spot_type(d):
    board = d.get('board') or []
    if len(board) >= 3:
        return {3:'flop',4:'turn'}.get(len(board),'river')
    # preflop
    tc = d.get('to_call')
    cav = ' '.join(d.get('caveats') or [])
    if tc in (0, 0.0, None):
        return 'pre:open(RFI)'
    if 'LIMPERS_PRESENT' in cav or 'ISO' in cav:
        return 'pre:iso-vs-limp'
    return 'pre:vs-acao'

rows = []
for i, d in enumerate(decs):
    cav = d.get('caveats') or []
    cavs = ' '.join(cav)
    # stack real
    bb = None
    m = RE_BUCK.search(cavs)
    if m: bb = float(m.group(1)); bucket = int(m.group(2))
    else:
        m2 = RE_BORR.search(cavs); bb = float(m2.group(1)) if m2 else None
        bucket = int(m2.group(2)) if m2 else None
    # table size
    mt = RE_TBL.search(cavs)
    tbl = f'{mt.group(1)}-handed' if mt else ('2opp(postflop)' if (d.get('board') or []) else '?')
    spt = spot_type(d)
    exploratory = 'EXPLORATORY_NOT_FOR_EXECUTION' in cav
    # classificacao
    is_post = len(d.get('board') or []) >= 3
    borrow_reasons = []
    if any(b in cavs for b in BORROW_STACK): borrow_reasons.append('stack-emprestado')
    if RE_TBL.search(cavs): borrow_reasons.append('mesa->9max')
    if is_post and any(b in cavs for b in BORROW_POST): borrow_reasons.append('pos-flop-heuristico(sem-solver/sem-vilao)')
    klass = 'borrowed' if borrow_reasons else 'resolved'
    rows.append(dict(i=i, file=d.get('_file',''), stack_bin=stack_bin(bb), bb=bb, bucket=bucket,
                     table=tbl, spot=spt, hero=d.get('hero'), rec=d.get('recommended'),
                     klass=klass, exploratory=exploratory, borrow=','.join(borrow_reasons) or '-'))

print('## Spots reais classificados (%d)\n' % len(rows))
print('| # | sessão | tipo spot | mesa | stack | hero | ação | classe | motivo-emprestimo | EXPLORATORY |')
print('|---|--------|-----------|------|-------|------|------|--------|-------------------|-------------|')
for r in rows:
    print(f"| {r['i']} | {r['file'][:14]} | {r['spot']} | {r['table']} | {r['bb']}bb→{r['bucket']} | "
          f"{r['hero']} | {r['rec']} | **{r['klass']}** | {r['borrow']} | {'SIM' if r['exploratory'] else 'nao'} |")

n = len(rows)
res = sum(1 for r in rows if r['klass']=='resolved')
bor = sum(1 for r in rows if r['klass']=='borrowed')
exp = sum(1 for r in rows if r['exploratory'])
print(f"\n## Agregado")
print(f"- resolved: {res}/{n}   borrowed: {bor}/{n}   absent: 0/{n} (Henrique nunca abstém → ausência vira empréstimo)")
print(f"- **Taxa EXPLORATORY nos spots reais: {exp}/{n} = {100*exp//n}%**  (métrica da frente)")

print("\n## Por nº de jogadores (mesa)")
by_t = collections.Counter(r['table'] for r in rows)
for t, c in sorted(by_t.items()):
    bor_t = sum(1 for r in rows if r['table']==t and r['klass']=='borrowed')
    print(f"- {t}: {c} spot(s), {bor_t} emprestado(s). Referência nativa disponível: **9-max apenas**.")

print("\n## Por faixa de stack (pré-flop)")
by_s = collections.Counter(r['stack_bin'] for r in rows if 'pre' in r['spot'])
for s, c in sorted(by_s.items()):
    print(f"- {s}: {c} spot(s). Referência nativa: **short-stack apenas** (+Nash ~5bb).")

print("\n## Por tipo de spot")
by_sp = collections.Counter(r['spot'] for r in rows)
for s, c in sorted(by_sp.items()):
    print(f"- {s}: {c}")

# CELULAS a sourcing (distintas, para decisao do Eduardo estilo Fase 7)
print("\n## Células DISTINTAS que precisam de sourcing (stack × mesa × spot) — NENHUM range inventado")
cells = collections.Counter((r['stack_bin'], r['table'], r['spot']) for r in rows)
for (s, t, sp), c in sorted(cells.items()):
    print(f"- [{t} × {s} × {sp}]  ({c} spot real)  → origem do range = decisão do Eduardo")
