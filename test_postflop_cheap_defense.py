"""Testes do anti-over-fold por preço barato (SHADOW). Rodar: python test_postflop_cheap_defense.py"""
import postflop_cheap_defense as CD
from postflop_advisor import advise_postflop


def _state(pot_bb, to_call_bb, stack_bb=40.0, aggressor='hero'):
    return {
        'pot': {'pot_bb': pot_bb},
        'to_call': {'to_call_bb': to_call_bb},
        'seats': {'hero': {'stack_bb': stack_bb}},
        'street': 'FLOP',
        'aggressor': aggressor,
    }


def test_replay_88_j43_reproduz_e_dispara():
    """Caso REAL (log 03/12): 88 abriu UTG+1, flop J-4-3, pote 12,5bb, paga 1bb
    (pot_odds 7,4%). O advisor REPRODUZ o over-fold; a sombra DISPARA; recommended INTACTO."""
    st = _state(12.5, 1.0)
    a = advise_postflop(st, ['8s', '8h'], ['Jh', '4d', '3c'],
                        street='FLOP', mode='chip_ev', stage='mid',
                        aggressor='hero', soft_field=True)
    assert a['made'] == 'underpair', a['made']
    assert a['recommended'] == 'fold', a['recommended']       # reproduz o over-fold
    assert 0.0 < a['pot_odds'] <= 0.15, a['pot_odds']         # preço barato (~0,074)
    rec_antes = a['recommended']
    CD.attach_cheap_defense_shadow(a)
    assert a.get('cheap_call_shadow', {}).get('would') == 'call'
    assert a['cheap_call_shadow']['validated'] is False
    assert 'CHEAP_CALL_SHADOW' in a['caveats']
    assert a['recommended'] == rec_antes == 'fold'            # SOMBRA: não mudou nada
    print('[OK] replay 88 J-4-3: over-fold reproduzido + sombra disparou, recommended INTACTO')


def test_allin_nao_dispara_leak_50k_intacto():
    """Underpair vs ALL-IN (pot_odds alto) NÃO pode disparar — protege o leak de -50k."""
    st = _state(12.0, 12.0)   # paga 12 no pote 12 -> pot_odds = 0,5
    a = advise_postflop(st, ['8s', '8h'], ['Jh', '4d', '3c'],
                        street='FLOP', mode='chip_ev', stage='mid',
                        aggressor='hero', soft_field=True)
    assert a['recommended'] == 'fold'
    assert a['pot_odds'] > 0.15
    CD.attach_cheap_defense_shadow(a)
    assert 'cheap_call_shadow' not in a
    assert 'CHEAP_CALL_SHADOW' not in a['caveats']
    print('[OK] all-in (pot_odds 0,5) NÃO dispara -> leak de 50k intacto')


def test_unit_would_defend_cheap():
    # dispara: par + fold + barato + há aposta
    assert CD.would_defend_cheap('underpair', 0.074, 'fold', 1.0) is True
    assert CD.would_defend_cheap('second_pair', 0.12, 'fold', 2.0) is True
    assert CD.would_defend_cheap('top_pair', 0.15, 'fold', 3.0) is True
    # NÃO dispara:
    assert CD.would_defend_cheap('underpair', 0.40, 'fold', 10.0) is False   # caro
    assert CD.would_defend_cheap('underpair', 0.074, 'call', 1.0) is False   # já paga
    assert CD.would_defend_cheap('air', 0.05, 'fold', 1.0) is False          # sem par
    assert CD.would_defend_cheap(None, 0.05, 'fold', 1.0) is False           # sem made
    assert CD.would_defend_cheap('underpair', 0.0, 'fold', 0.0) is False     # sem aposta
    assert CD.would_defend_cheap('underpair', None, 'fold', 1.0) is False    # pot_odds ausente
    print('[OK] would_defend_cheap: dispara só com par + fold + preço barato + aposta real')


def test_attach_e_shadow_puro():
    base = {'status': 'ADVICE', 'recommended': 'fold', 'made': 'underpair',
            'pot_odds': 0.08, 'to_call_bb': 1.0, 'caveats': ['X'], 'sizing': None}
    CD.attach_cheap_defense_shadow(base)
    assert base['recommended'] == 'fold'          # intacto
    assert base['sizing'] is None                 # intacto
    assert base['caveats'] == ['X', 'CHEAP_CALL_SHADOW']   # só acrescenta
    # dict sem campos / não-dict -> não quebra
    CD.attach_cheap_defense_shadow({})
    CD.attach_cheap_defense_shadow(None)
    print('[OK] attach é shadow puro: recommended/sizing intactos, só acrescenta caveat')


if __name__ == '__main__':
    test_replay_88_j43_reproduz_e_dispara()
    test_allin_nao_dispara_leak_50k_intacto()
    test_unit_would_defend_cheap()
    test_attach_e_shadow_puro()
    print('[selftest] test_postflop_cheap_defense OK')
