import sys, os, json, itertools
sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_wt_f73")
os.chdir(r"C:\Meus Projetos\Aplicativos\_wt_f73")
from preflop_advisor import PreflopAdvisor
import auditar_cobertura_preflop as aud
PACK=r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP=r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
adv=PreflopAdvisor.from_files(PACK,DEEP)
OPEN=aud.OPEN

def flat_state(hero_pos,opener,caller,hero_stk,opp_stk):
    st=aud.st_squeeze(hero_pos,opener,caller,hero_stk)
    for p in (opener,caller):
        if p in st['seats']: st['seats'][p]['stack_bb']=opp_stk
    st['to_call']={'to_call_bb':OPEN}
    st['pot']={'pot_bb':OPEN*2+1.5}
    st['legal_actions']=['call','raise','fold']
    return st

HANDS={'A5s':['As','5s'],'A4s':['As','4s'],'A3s':['As','3s'],
       '76s':['7h','6h'],'87s':['8h','7h'],'54s':['5s','4s'],
       '22':['2h','2d'],'55':['5h','5d'],'99':['9h','9d'],
       'KQo':['Kh','Qd'],'72o':['7h','2d'],'AA':['Ah','Ad'],'QQ':['Qh','Qd']}
MODES=['chip_ev','icm','pko','pko_icm']
STACKS=[15,25,40,100]
HEROPOS=['BTN','CO','SB','BB']
# coverage: (hero_stk_mult, opp_stk) -> we set hero and opp separately
# covering: hero big opp small; covered: hero small opp big; equal
def rec(r):
    return (r.get('spot'),r.get('recommended'),r.get('status'),bool(r.get('validated')))

rows=[]
for hand,cards in HANDS.items():
    for pos in HEROPOS:
        opener='UTG'; caller='LJ'
        if pos in ('UTG','LJ'): continue
        for stk in STACKS:
            for mode in MODES:
                # three coverage variants at this nominal stack
                variants={
                  'equal':(stk,stk),
                  'hero_covers':(stk, max(5,round(stk*0.4))),
                  'hero_covered':(max(5,round(stk*0.4)), stk),
                }
                cell={}
                for cov,(hs,os_) in variants.items():
                    st=flat_state(pos,opener,caller,hs,os_)
                    r=adv.advise_from_reading(st,cards,mode=mode,stage='mid',bounty_bb=5)
                    cell[cov]=rec(r)
                rows.append(dict(hand=hand,pos=pos,stk=stk,mode=mode,**cell))

json.dump(rows,open(r"C:\Users\tacao\AppData\Local\Temp\claude\s\559154137181\scratchpad\grid_out.json","w"))
print("rows",len(rows))
# ---- GAP ANALYSIS ----
# (b) MODE INERTE: for fixed (hand,pos,stk,coverage=equal), do all 4 modes give same recommended?
from collections import defaultdict
by=defaultdict(dict)
for r in rows:
    by[(r['hand'],r['pos'],r['stk'])][r['mode']]=r['equal']
inert=0; varies=0; inert_examples=[]
for k,md in by.items():
    recs=set(v[1] for v in md.values())  # recommended action
    if len(recs)==1:
        inert+=1
        if len(inert_examples)<12: inert_examples.append((k,list(recs)[0]))
    else:
        varies+=1
print("\n=== (b) MODE INERTE (equal-stack, across 4 modes) ===")
print("cells inert (same action all modes):",inert," cells that vary:",varies)
# (c) COBERTURA CEGA: for fixed (hand,pos,stk,mode), compare hero_covers vs hero_covered recommended
blind=0; sens=0; blind_examples=[]
for r in rows:
    a=r['hero_covers'][1]; b=r['hero_covered'][1]
    if a==b: 
        blind+=1
        if len(blind_examples)<12: blind_examples.append((r['hand'],r['pos'],r['stk'],r['mode'],a))
    else: sens+=1
print("\n=== (c) COBERTURA CEGA (covers vs covered, same action) ===")
print("cells blind (same action):",blind," cells coverage-sensitive:",sens)
# served without caller node: all of them (vs_open borrow). Count spot distribution
spotc=defaultdict(int)
for r in rows: spotc[r['equal'][0]]+=1
print("\n=== spot served (equal) distribution ===",dict(spotc))
print("\nMODE-INERT examples:",inert_examples[:12])
print("\nCOVER-BLIND examples:",blind_examples[:12])
