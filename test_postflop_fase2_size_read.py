"""FASE 2 (Eduardo 04/12, lição AsQs): o NOSSO size define o range do vilão que CONTINUA.
- betamos BIG no turn e ele pagou -> range médio-FORTE -> blefa MENOS no river (só nut-blocker).
- betamos SMALL e ele pagou -> range CAPADO -> blefa MAIS (libera inclusive campo mole).
- tomamos RAISE depois do nosso size-alto -> ar/overcards/marginal FOLDAM (field value-heavy);
  DRAW segue a conta de pot-odds (não é foldado na marra -> [[nvt-nao-matar-matematica-draw-shove]]).
Ver [[nvt-posflop-barril-deep-size-read-0412]]."""
import sys
sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")
from postflop_advisor import advise_postflop

RIVER_SECO = ['Ac', '9d', '4s', 'Kh', '2c']   # board seco, sem flush/seq
QJ_AR = ['Qs', 'Jd']                            # Q-alta sem par; blefa sem SD


def _st(stack_bb=60, pot_bb=12.0, to_call=0.0, aggr_bet=False):
    s = dict(positions={'hero': 'BTN', 'v': 'BB'},
             seats={'hero': {'stack_bb': stack_bb, 'occupied': True},
                    'v': {'stack_bb': stack_bb, 'occupied': True}},
             bets=([{'seat': 'v', 'bet_bb': to_call}] if aggr_bet else []),
             to_call={'to_call_bb': to_call}, pot={'pot_bb': pot_bb}, phase='mid')
    return s


def _river(cards, board=RIVER_SECO, soft=False, hsl=None):
    r = advise_postflop(_st(), cards, board, street='RIVER', aggressor='hero',
                        pot_type='single_raised', soft_field=soft, hero_size_line=hsl)
    return r


# ---- #3a: betamos BIG + vilão pagou -> range FORTE -> blefa MENOS (QJ no seco agora CHECA) ----
def test_big_pago_range_forte_nao_blefa():
    # SEM size line + campo duro, QJ blefaria (baseline test_postflop_barrel). COM turn=big -> CHECK.
    r = _river(QJ_AR, soft=False, hsl={'turn': 'big'})
    assert r.get('recommended') == 'check', r
    cv = r.get('caveats') or []
    assert not any('RIVER_THIRD_BARREL' in c or 'RIVER_BLUFF_POLAR' in c for c in cv), cv


# ---- #3b: betamos SMALL + vilão pagou -> range CAPADO -> blefa MAIS (libera campo MOLE) ----
def test_small_pago_range_capado_blefa_campo_mole():
    # campo MOLE (soft=True) normalmente CHECA o ar; com turn=small (range capado) -> BET.
    r = _river(QJ_AR, soft=True, hsl={'turn': 'small'})
    assert r.get('recommended') == 'bet', r
    assert 'RIVER_BLUFF_RANGE_CAPADO' in (r.get('caveats') or []), r.get('caveats')


def test_small_capado_nao_muda_quando_sem_size_line():
    # regressão: SEM size line, campo mole segue CHECANDO o ar (comportamento legado intacto).
    r = _river(QJ_AR, soft=True, hsl=None)
    assert r.get('recommended') == 'check', r


# ---- #4: fold de ar ao RAISE depois do nosso size-alto ----
def _facing(cards, board, raised_big, soft=False):
    r = advise_postflop(_st(stack_bb=60, pot_bb=20.0, to_call=14.0, aggr_bet=True),
                        cards, board, street='TURN', aggressor='hero',
                        pot_type='single_raised', soft_field=soft,
                        hero_raised_after_big=raised_big)
    return r


TURN_SECO = ['Ac', 'Kd', '4s', '9h']


def test_fold_ar_vs_raise_apos_size_alto():
    r = _facing(['Qs', '7d'], TURN_SECO, raised_big=True)   # Q7 = ar puro, sem draw
    assert r.get('recommended') == 'fold', r
    assert 'FOLD_VS_RAISE_APOS_SIZE_ALTO' in (r.get('caveats') or []), r.get('caveats')


def test_valor_forte_nao_folda_vs_raise_apos_size_alto():
    # set de 9 = valor forte -> NÃO cai no fold do #4 (continua, lógica própria)
    r = _facing(['9c', '9s'], TURN_SECO, raised_big=True)
    assert r.get('recommended') != 'fold', r


def test_draw_nao_e_foldado_na_marra_pelo_4():
    # flush draw NÃO é foldado pelo #4 (respeita pot-odds): o caveat do #4 NÃO aparece.
    r = _facing(['Qd', 'Jd'], ['Ad', 'Kd', '4s', '9h'], raised_big=True)  # QdJd = nut-ish FD
    assert 'FOLD_VS_RAISE_APOS_SIZE_ALTO' not in (r.get('caveats') or []), r.get('caveats')


def test_sem_flag_nao_folda_ar_cedo():
    # regressão: sem hero_raised_after_big, o #4 não dispara (segue a cascata normal).
    r = _facing(['Qs', '7d'], TURN_SECO, raised_big=False)
    assert 'FOLD_VS_RAISE_APOS_SIZE_ALTO' not in (r.get('caveats') or []), r.get('caveats')


if __name__ == '__main__':
    for n in list(globals()):
        if n.startswith('test_'):
            globals()[n](); print('OK', n)
    print('TODOS PASSARAM')
