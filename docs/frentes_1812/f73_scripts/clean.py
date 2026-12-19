import sys, os, json
sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_wt_f73")
os.chdir(r"C:\Meus Projetos\Aplicativos\_wt_f73")
from preflop_advisor import PreflopAdvisor
import auditar_cobertura_preflop as aud
adv=PreflopAdvisor.from_files(r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json',
                              r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json')
OPEN=aud.OPEN
def flat_state(hero_pos,opener,caller,hero_stk,opp_stk):
    st=aud.st_squeeze(hero_pos,opener,caller,hero_stk)
    for p in (opener,caller):
        if p in st['seats']: st['seats'][p]['stack_bb']=opp_stk
    st['to_call']={'to_call_bb':OPEN}; st['pot']={'pot_bb':OPEN*2+1.5}
    st['legal_actions']=['call','raise','fold']; return st
def rr(r): return (r.get('spot'),r.get('recommended'),bool(r.get('validated')))

HANDS={'A5s':['As','5s'],'A3s':['As','3s'],'76s':['7h','6h'],'87s':['8h','7h'],
       '22':['2h','2d'],'55':['5h','5d'],'KQo':['Kh','Qd'],'72o':['7h','2d'],'AA':['Ah','Ad']}
MARGINAL={'A5s','A3s','76s','87s','22','55','KQo'}  # doctrine "mix" hands
MODES=['chip_ev','icm','pko','pko_icm']

# ---- TEST 1: DEEP flat route (both 40bb, effective=40 held) — mode inertia on vs_open borrow ----
print("=== TEST1 DEEP 40bb flat (vs_open borrow), effective held=40, across modes ===")
for hand,cards in HANDS.items():
    recs={}
    for m in MODES:
        st=flat_state('BTN','UTG','LJ',40,40)
        recs[m]=rr(adv.advise_from_reading(st,cards,mode=m,stage='mid',bounty_bb=5))
    acts=set(v[1] for v in recs.values())
    print(f" {hand:4} spot={recs['chip_ev'][0]:10} chip={recs['chip_ev'][1]:5} icm={recs['icm'][1]:5} pko={recs['pko'][1]:5} pkoicm={recs['pko_icm'][1]:5}  {'<INERT>' if len(acts)==1 else 'varies'}")

# ---- TEST 2: TRUE coverage at FIXED effective. Facing an OPEN-SHOVE (all-in) + 1 overcaller.
# effective = shove size, held constant; vary who is bigger -> hero covers vs covered (ICM risk adv).
print("\n=== TEST2 all-in overcall (call-off route): hero covers vs covered, effective fixed ===")
def shove_over_state(hero_pos,shover,overcaller,shove_bb,hero_stk,over_stk):
    st=aud.st_squeeze(hero_pos,shover,overcaller,hero_stk)
    st['seats'][shover]['stack_bb']=0.3   # shover all-in
    st['seats'][overcaller]['stack_bb']=over_stk
    st['bets']=[{'seat':shover,'bet_bb':shove_bb},{'seat':overcaller,'bet_bb':shove_bb}]
    st['to_call']={'to_call_bb':shove_bb}; st['pot']={'pot_bb':shove_bb*2+1.5}
    st['legal_actions']=['call','fold']   # facing all-in
    return st
for hand,cards in HANDS.items():
    line=[]
    for m in ('pko','pko_icm','icm'):
        # hero covers: hero 60 vs shove 15; hero covered: hero 15 vs over 60
        rc=rr(adv.advise_from_reading(shove_over_state('BTN','UTG','LJ',15,60,60),cards,mode=m,stage='bubble',bounty_bb=8))
        rk=rr(adv.advise_from_reading(shove_over_state('BTN','UTG','LJ',15,15,60),cards,mode=m,stage='bubble',bounty_bb=8))
        line.append(f"{m}:cov={rc[1]}/cvd={rk[1]}")
    print(f" {hand:4} "+"  ".join(line))

# ---- TEST 3: squeeze route short (3bet_shove) across modes, effective held ----
print("\n=== TEST3 SHORT 15bb cold-call (squeeze/3bet_shove route), across modes ===")
for hand,cards in HANDS.items():
    recs={m:rr(adv.advise_from_reading(flat_state('BTN','UTG','LJ',15,15),cards,mode=m,stage='mid',bounty_bb=5)) for m in MODES}
    acts=set(v[1] for v in recs.values())
    print(f" {hand:4} spot={recs['chip_ev'][0]:10} chip={recs['chip_ev'][1]:5} icm={recs['icm'][1]:5} pko={recs['pko'][1]:5} pkoicm={recs['pko_icm'][1]:5}  {'<INERT>' if len(acts)==1 else 'varies'}")
