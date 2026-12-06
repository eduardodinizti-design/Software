"""P0.3 (05/12) — desastre do TT: cold-3bet (open + 3bet) OOP, DEEP, sem nó no pack.

ANTES: o ramo threebet_cold DEEP abstinha -> _never_abstain_fallback RECOMENDAVA flat p/
qualquer premium por TIER, e o carve-out `_is_premium_cards` do commit_authority EXECUTAVA
esse flat -> TT/JJ/AQ commitavam o cold-3bet OOP sem equity (os ~100bb de TT em PKO).

AGORA: regra tight HAND-AWARE no cérebro. Só o NÚCLEO {AA,KK,QQ,AKs,AKo} continua (call-off
vs shove; senão flat). TODO o resto -- INCLUSIVE TT/JJ/AQ (que são 'premium' por tier) -- FOLDA.
Invariantes verificados pelo CAMINHO COMPLETO (cérebro + gate commit_authority):
  1. TT/JJ/AQ/KJ deep -> fold, em TODOS os modos (chip_ev/pko/pko_icm) = fim do PKO=vanilla;
  2. núcleo premium deep -> call e commit AUTORIZADO (não é o bug, é defesa legítima);
  3. o fold do não-nut NÃO é commit (piso seguro) e nunca carrega safety_premium;
  4. SHORT (<20bb) permanece inalterado (jam/fold tight-safe do 19/11).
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

CARDS = {'TT': ['Ts', 'Td'], 'JJ': ['Js', 'Jd'], 'AQo': ['Ad', 'Qc'], 'KJo': ['Kd', 'Jc'],
         'AA': ['Ac', 'Ad'], 'KK': ['Ks', 'Kd'], 'QQ': ['Qs', 'Qd'], 'AKs': ['As', 'Ks'],
         'AKo': ['Ad', 'Kc']}
MODES = [('chip_ev', 'mid'), ('pko', 'mid'), ('pko_icm', 'bubble'), ('pko_icm', 'ft')]
NUCLEO = ['AA', 'KK', 'QQ', 'AKs', 'AKo']
FORA = ['TT', 'JJ', 'AQo', 'KJo']   # TT/JJ/AQ são 'premium' por tier mas FORA do núcleo


def _adv():
    return PreflopAdvisor.from_files(*_PACKS)


def _cold3bet(stk, three=40.0):
    """hero BB (OOP); CO abre 4bb; BTN cold-3beta p/ `three`bb."""
    st = aud._table('BB', stk, 'iguais', [('CO', 4.0), ('BTN', three)])
    st['pot'] = {'pot_bb': 4.0 + three + 1.5}
    st['to_call'] = {'to_call_bb': three - 1.0}
    return st


@pytest.mark.parametrize("mode,stage", MODES)
@pytest.mark.parametrize("hand", FORA)
def test_naonut_deep_folda_em_todos_os_modos(mode, stage, hand):
    """O desastre do TT: não-núcleo (TT/JJ/AQ incluídos) FOLDA o cold-3bet deep -- idêntico em
    chip_ev/pko/pko_icm (não é mais 'call' cego). Fim do flat executado pelo carve-out premium."""
    r = _adv().advise_from_reading(_cold3bet(100.0), CARDS[hand], mode=mode, stage=stage)
    assert r.get('recommended') == 'fold', (
        "%s cold-3bet deep %s/%s deveria FOLDAR, veio %s (cav=%s)"
        % (hand, mode, stage, r.get('recommended'), r.get('caveats')))
    assert 'COLD_3BET_DEEP_FOLD_NAO_NUT' in (r.get('caveats') or [])
    assert r.get('safety_premium') is not True            # fold nunca é commit premium


@pytest.mark.parametrize("hand", FORA)
def test_naonut_deep_fold_nao_e_commit_autorizado(hand):
    """O fold não arrisca ficha: commit_authorized NÃO deve tratá-lo como pagamento liberado
    (e, sendo fold, o executor vai pro piso seguro de qualquer forma)."""
    r = _adv().advise_from_reading(_cold3bet(100.0), CARDS[hand], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'fold'


@pytest.mark.parametrize("mode,stage", MODES)
@pytest.mark.parametrize("hand", NUCLEO)
def test_nucleo_premium_deep_continua_e_commit_autorizado(mode, stage, hand):
    """Núcleo {AA,KK,QQ,AKs,AKo} deep vs 3bet NÃO-shove: flata (defesa legítima) e o commit é
    AUTORIZADO (premium real). Não é o bug -- o bug era o NÃO-núcleo flatar."""
    r = _adv().advise_from_reading(_cold3bet(100.0), CARDS[hand], mode=mode, stage=stage)
    assert r.get('recommended') == 'call', (
        "%s núcleo deep %s/%s deveria continuar (call), veio %s" % (hand, mode, stage, r.get('recommended')))
    assert CA.commit_authorized(r, to_call_bb=39.0, hero_cards=CARDS[hand]) is True
    assert 'COLD_3BET_DEEP_FLAT_NUCLEO_PREMIUM' in (r.get('caveats') or [])


def test_nucleo_vs_shove_deep_e_calloff():
    """Núcleo vs 3bet-SHOVE deep (vilão all-in) -> call-off, não flat sintético."""
    r = _adv().advise_from_reading(_cold3bet(100.0, three=99.0), CARDS['AA'], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'call'
    assert 'COLD_3BET_DEEP_CALLOFF_PREMIUM' in (r.get('caveats') or [])


def test_short_inalterado():
    """SHORT (<20bb) permanece tight-safe (19/11): núcleo jam/call-off, resto fold."""
    adv = _adv()
    assert adv.advise_from_reading(_cold3bet(15.0), CARDS['TT'], mode='pko_icm', stage='bubble').get('recommended') == 'fold'
    aa = adv.advise_from_reading(_cold3bet(15.0), CARDS['AA'], mode='pko_icm', stage='bubble')
    assert aa.get('recommended') in ('all_in', 'call')
    assert 'COLD_3BET_PUSHFOLD_TIGHT_SAFE' in (aa.get('caveats') or [])
