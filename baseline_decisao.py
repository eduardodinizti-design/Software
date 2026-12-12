"""Trilho A — linha de base de DECISAO (pelo fonte, offline, read-only).

Roda replay_suprema_raw.replay() sobre cada sessao real gravada e tabula:
spots, acoes recomendadas, abstencoes + causas (caveats), perfil por street.
NAO clica, NAO toca estado vivo.
"""
import json, sys, collections

from replay_suprema_raw import replay

FIX = sys.argv[1:]

def street(board):
    n = len(board or [])
    return 'preflop' if n < 3 else 'flop' if n == 3 else 'turn' if n == 4 else 'river'

all_dec = []
per_file = {}
for path in FIX:
    try:
        dec, stats = replay(path)
    except Exception as e:
        print(f'[ERRO] {path}: {type(e).__name__}: {e}')
        continue
    per_file[path] = (dec, stats)
    for d in dec:
        d['_file'] = path.split('/')[-1]
        d['_street'] = street(d.get('board'))
    all_dec.extend(dec)

print('=' * 70)
print('RESUMO POR SESSAO')
for path, (dec, stats) in per_file.items():
    print(f'  {path.split("/")[-1]:40s} eventos={stats["events"]:4d} '
          f'decisoes={len(dec):3d} erros_feed={stats["erros_feed"]} erros_decide={stats["erros_decide"]}')

print('=' * 70)
print(f'TOTAL decisoes capturadas: {len(all_dec)}')
by_street = collections.Counter(d['_street'] for d in all_dec)
print('  por street:', dict(by_street))

def act_of(d):
    r = d.get('recommended')
    if isinstance(r, dict):
        return r.get('action') or r.get('type') or str(r)[:40]
    return r

by_act = collections.Counter(act_of(d) for d in all_dec)
print('  por acao recomendada:', dict(by_act))

# abstencoes: made falso OU recommended vazio/abstain
def is_abst(d):
    a = act_of(d)
    return (d.get('made') is False) or (a in (None, '', 'abstain', 'ABSTAIN', 'none', 'None')) or (a and 'abst' in str(a).lower())

abst = [d for d in all_dec if is_abst(d)]
print(f'  ABSTENCOES: {len(abst)} / {len(all_dec)}')
cause = collections.Counter()
for d in abst:
    cv = d.get('caveats') or []
    if cv:
        for c in cv:
            cause[str(c)[:60]] += 1
    else:
        cause['(sem caveat registrado)'] += 1
print('  causas de abstencao (caveats):')
for c, n in cause.most_common():
    print(f'     {n:3d}x  {c}')

print('=' * 70)
print('DETALHE de cada decisao (spot -> acao):')
for i, d in enumerate(all_dec):
    print(f'[{i:02d}] {d["_file"][:22]:22s} {d["_street"]:7s} pos={str(d.get("pos")):4s} '
          f'hero={d.get("hero")} opp={d.get("opponents")} pot_type={d.get("pot_type")} '
          f'to_call={d.get("to_call")} -> REC={act_of(d)} made={d.get("made")} '
          f'caveats={d.get("caveats")}')

# dump json p/ o relatorio
with open(sys.argv[0].rsplit('/', 1)[0] + '/baseline_dump.json', 'w', encoding='utf-8') as fh:
    json.dump(all_dec, fh, ensure_ascii=False, indent=1, default=str)
print('\n[dump] baseline_dump.json escrito')
