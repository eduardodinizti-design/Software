"""PROPOSTA 4 / Opção A (05/12) — defesa em profundidade do `_never_abstain_fallback`.

RESÍDUO (mesma classe do desastre do TT): spots que ABSTÊM sem nó (vs_3bet/ambíguo) caíam no
fallback, que recomendava flat para QUALQUER premium por TIER. O carve-out `_is_premium_cards`
do commit_authority (Suprema) EXECUTAVA esse flat -> TT/JJ commitavam reraise grande deep sem nó.

FIX (hand-aware, mesmo núcleo do P0.3, SEM tocar commit_authority/_is_premium_cards): no fallback
enfrentando aposta, premium:
  - short/allin -> all_in (inalterado);
  - núcleo {AA,KK,QQ,AKs,AKo} -> flat (valor legítimo, inalterado);
  - NÃO-núcleo (TT/JJ) -> flata só aposta PEQUENA (to_call<=3); reraise grande deep -> FOLDA.
Só rebaixa p/ fold (nunca amplia execução). strong/playable/não-facing inalterados.

Regras do Eduardo honradas: não mexe em _is_premium_cards nem commit_authority; não amplia execução;
não inventa range/size; preserva P0.3 e os caminhos cobertos.
Pula se os packs reais não existem (lab sem ranges)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)
import auditar_cobertura_preflop as aud
import commit_authority as CA
from preflop_advisor import PreflopAdvisor
import preflop_advisor as _pa_iso  # R3 isolamento
assert '_repo_software' not in os.path.abspath(_pa_iso.__file__).replace(os.sep, '/'), \
    f"ISOLAMENTO: sombra do Stable carregada em preflop_advisor: {_pa_iso.__file__}"

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
pytestmark = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab)")

CARDS = {'TT': ['Ts', 'Td'], 'JJ': ['Js', 'Jd'], 'QQ': ['Qs', 'Qd'], 'AQo': ['Ad', 'Qc'],
         'AA': ['Ac', 'Ad'], 'KK': ['Ks', 'Kd'], 'AKs': ['As', 'Ks'], 'AKo': ['Ad', 'Kc']}
NUCLEO = ['AA', 'KK', 'QQ', 'AKs', 'AKo']
NAO_NUCLEO_PREMIUM = ['TT', 'JJ']


def _adv():
    return PreflopAdvisor.from_files(*_PACKS)


# ---------- UNIT: _never_abstain_fallback direto (determinístico, isola a regra) ----------
def _fb_state(stack, to_call, bets):
    return dict(positions={'hero': 'CO'}, seats={'hero': {'stack_bb': stack}},
                to_call={'to_call_bb': to_call},
                bets=[{'bet_bb': b} for b in bets])


def _fb(adv, hand, stack, to_call, bets, allin=False):
    prev = dict(reason='NO_VALIDATED_NODE_FOR_CONTEXT', spot='vs_3bet', allin=allin)
    return adv._never_abstain_fallback(_fb_state(stack, to_call, bets), CARDS[hand], prev)


@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_fb_naonucleo_reraise_grande_deep_FOLDA(hand):
    # TT/JJ enfrentando reraise grande (to_call 15) deep (100bb) -> FOLDA (fecha o resíduo)
    r = _fb(_adv(), hand, stack=100.0, to_call=15.0, bets=[24.0, 9.0])
    assert r['recommended'] == 'fold', "%s deveria FOLDAR o reraise grande deep, veio %s" % (hand, r['recommended'])


@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_fb_naonucleo_aposta_pequena_ainda_flata(hand):
    # TT/JJ enfrentando aposta PEQUENA (to_call 2.5 = min-raise) -> call preservado (não é o resíduo)
    r = _fb(_adv(), hand, stack=100.0, to_call=2.5, bets=[2.5])
    assert r['recommended'] == 'call', "%s vs min-raise barato deveria flatar (preservado), veio %s" % (hand, r['recommended'])


@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_fb_naonucleo_short_e_allin_inalterado(hand):
    adv = _adv()
    assert _fb(adv, hand, stack=15.0, to_call=12.0, bets=[12.0])['recommended'] == 'all_in'      # short
    assert _fb(adv, hand, stack=100.0, to_call=99.0, bets=[99.0], allin=True)['recommended'] == 'all_in'  # vs shove


@pytest.mark.parametrize("hand", NUCLEO)
def test_fb_nucleo_inalterado(hand):
    adv = _adv()
    # reraise grande deep -> núcleo FLATA (inalterado); short/allin -> all_in (inalterado)
    assert _fb(adv, hand, stack=100.0, to_call=15.0, bets=[24.0, 9.0])['recommended'] == 'call'
    assert _fb(adv, hand, stack=15.0, to_call=12.0, bets=[12.0])['recommended'] == 'all_in'


def test_fb_strong_AQ_reraise_grande_folda_inalterado():
    # AQ é tier 'strong' (não premium): já foldava reraise grande (to_call>3) -> inalterado
    r = _fb(_adv(), 'AQo', stack=100.0, to_call=15.0, bets=[24.0, 9.0])
    assert r['recommended'] == 'fold'


# ---------- CAMINHO COMPLETO: cérebro -> gate de execução da Suprema ----------
def _vs3bet_sem_no(stk=100.0):
    """vs_3bet SEM nó p/ o contexto -> cai no fallback (confirmado pelo caveat GAP)."""
    st = aud._table('BTN', stk, 'iguais', [('UTG', 24.0), ('BTN', 9.0)])
    st['pot'] = {'pot_bb': 24.0 + 9.0 + 1.5}
    st['to_call'] = {'to_call_bb': 15.0}
    return st


@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_e2e_naonucleo_vs3bet_sem_no_folda_e_nao_executa(hand):
    """TT/JJ em vs_3bet sem nó, deep: cérebro -> FOLD; nenhuma ação inadequada executa."""
    r = _adv().advise_from_reading(_vs3bet_sem_no(), CARDS[hand], mode='pko_icm', stage='bubble')
    assert 'GAP_COBERTURA_APROX' in (r.get('caveats') or []), "deveria estar no fallback (gap), veio %s" % (r.get('caveats'))
    assert r.get('recommended') == 'fold', "%s deveria FOLDAR no fallback vs_3bet, veio %s" % (hand, r.get('recommended'))


@pytest.mark.parametrize("hand", ['AA', 'KK', 'QQ', 'AKs', 'AKo'])
def test_e2e_nucleo_vs3bet_sem_no_mantem_e_autorizado(hand):
    """AA/KK/QQ/AK em vs_3bet sem nó: mantêm o comportamento (flat) e o commit é AUTORIZADO
    (premium legítimo) -- NÃO é o resíduo; Eduardo exige preservar."""
    r = _adv().advise_from_reading(_vs3bet_sem_no(), CARDS[hand], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'call', "%s núcleo deveria manter call, veio %s" % (hand, r.get('recommended'))
    assert CA.commit_authorized(r, to_call_bb=15.0, hero_cards=CARDS[hand]) is True
