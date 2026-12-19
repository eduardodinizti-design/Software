import sys, os, json
sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_wt_f73")
os.chdir(r"C:\Meus Projetos\Aplicativos\_wt_f73")
from preflop_advisor import PreflopAdvisor
import auditar_cobertura_preflop as aud
adv=PreflopAdvisor.from_files(r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json',
                              r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json')
OPEN=aud.OPEN
RANKS='AKQJT98765432'
def all169():
    hands=[]
    for i,a in enumerate(RANKS):
        for j,b in enumerate(RANKS):
            if i<j: hands.append((a+b+'s',[a+'s',b+'h']))
            elif i>j: hands.append((b+a+'o',[b+'s',a+'h']))
            else: hands.append((a+b,[a+'s',a+'h']))
    return hands
HANDS=all169()

# ==== MULTIWAY CALL-OFF (all-in overcall): covers vs covered x 4 modes ====
def shove_over_state(hero_pos,shover,overcaller,shove_bb,hero_stk,over_stk):
    st=aud.st_squeeze(hero_pos,shover,overcaller,hero_stk)
    st['seats'][shover]['stack_bb']=0.3
    st['seats'][overcaller]['stack_bb']=over_stk
    st['bets']=[{'seat':shover,'bet_bb':shove_bb},{'seat':overcaller,'bet_bb':shove_bb}]
    st['to_call']={'to_call_bb':shove_bb}; st['pot']={'pot_bb':shove_bb*2+1.5}
    st['legal_actions']=['call','fold']; return st
MODES=['chip_ev','icm','pko','pko_icm']
cov_blind=0; cov_sens=0; mode_inert=0; mode_var=0
nonfold_cov={}  # hands that ever call
for hand,cards in HANDS:
    acts_by_mode={}
    covcvd_same=True
    for m in MODES:
        rc=adv.advise_from_reading(shove_over_state('BTN','UTG','LJ',15,60,60),cards,mode=m,stage='bubble',bounty_bb=8)
        rk=adv.advise_from_reading(shove_over_state('BTN','UTG','LJ',15,15,60),cards,mode=m,stage='bubble',bounty_bb=8)
        a=rc.get('recommended'); b=rk.get('recommended')
        acts_by_mode[m]=a
        if a!=b: covcvd_same=False
        if a in ('call','all_in'): nonfold_cov[hand]=nonfold_cov.get(hand,'')+m[0]
    if covcvd_same: cov_blind+=1
    else: cov_sens+=1
    if len(set(acts_by_mode.values()))==1: mode_inert+=1
    else: mode_var+=1
print("=== MULTIWAY ALL-IN OVERCALL (call-off route), 169 hands ===")
print(f" coverage-BLIND (covers==covered all modes): {cov_blind}/169    coverage-sensitive: {cov_sens}")
print(f" mode-INERT (same action all 4 modes): {mode_inert}/169    mode-varies: {mode_var}")
print(f" hands ever NON-FOLD (the 'cover' set): {sorted(nonfold_cov.keys())}")
