import sys, os
sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_wt_f73")
os.chdir(r"C:\Meus Projetos\Aplicativos\_wt_f73")
from preflop_advisor import PreflopAdvisor
import auditar_cobertura_preflop as aud
adv=PreflopAdvisor.from_files(r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json',
                              r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json')
OPEN=aud.OPEN; RANKS='AKQJT98765432'
def all169():
    h=[]
    for i,a in enumerate(RANKS):
        for j,b in enumerate(RANKS):
            if i<j: h.append((a+b+'s',[a+'s',b+'h']))
            elif i>j: h.append((b+a+'o',[b+'s',a+'h']))
            else: h.append((a+b,[a+'s',a+'h']))
    return h
HANDS=all169(); MODES=['chip_ev','icm','pko','pko_icm']
def flat_state(hero,opener,caller,hs,os_):
    st=aud.st_squeeze(hero,opener,caller,hs); 
    for p in (opener,caller):
        if p in st['seats']: st['seats'][p]['stack_bb']=os_
    st['to_call']={'to_call_bb':OPEN}; st['pot']={'pot_bb':OPEN*2+1.5}
    st['legal_actions']=['call','raise','fold']; return st
for label,stk in [('DEEP 40bb (vs_open borrow)',40),('SHORT 15bb (3bet_shove squeeze)',15),('MID 25bb',25)]:
    inert=0; var=0; spots=set()
    for hand,cards in HANDS:
        recs={}
        for m in MODES:
            r=adv.advise_from_reading(flat_state('BTN','UTG','LJ',stk,stk),cards,mode=m,stage='mid',bounty_bb=5)
            recs[m]=r.get('recommended'); spots.add(r.get('spot'))
        if len(set(recs.values()))==1: inert+=1
        else: var+=1
    print(f"{label}: mode-INERT {inert}/169, varies {var}/169, spot(s)={spots}")
