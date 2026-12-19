import json, sys
from collections import Counter, defaultdict
d=json.load(open(sys.argv[1],encoding='utf-8'))
nodes=d['nodes']
spots=Counter(n['spot'] for n in nodes)
print("=== SPOTS ===")
for s,c in spots.most_common(): print(f"{c:6d}  {s}")
# modes per spot
print("\n=== MODES x SPOT ===")
ms=defaultdict(Counter)
for n in nodes: ms[n['spot']][n['context']['mode']]+=1
for s in sorted(ms): print(s, dict(ms[s]))
# vs patterns (number of villains in vs)
print("\n=== vs-length per spot (how many villains encoded) ===")
vl=defaultdict(Counter)
for n in nodes: vl[n['spot']][len(n.get('vs') or [])]+=1
for s in sorted(vl): print(s, dict(vl[s]))
# Detect cold-caller: a node whose table.actions contains a 'call'/'raise' by someone, i.e. multiway with caller before hero
print("\n=== nodes whose table.actions include a non-blind CALL (potential cold-caller) ===")
callns=0
callspots=Counter()
for n in nodes:
    acts=(n.get('table') or {}).get('actions') or []
    ncall=sum(1 for a in acts if a.get('type') in ('call','call_bet') )
    if ncall>0:
        callns+=1; callspots[n['spot']]+=1
print("count",callns, dict(callspots))
# action types present overall
at=Counter()
for n in nodes:
    for a in (n.get('table') or {}).get('actions') or []:
        at[a.get('type')]+=1
print("\n=== all table.action types ===", dict(at))
