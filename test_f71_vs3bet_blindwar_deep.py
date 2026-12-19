"""F71 — vs_3bet blind war + deep: faixa de continuação (a classe do ATo).

Generaliza a guarda interina F60/H01 (só os 5 premiums) para TODA a faixa de continuação.
Defeito-raiz F52: o nó `vs_3bet` servido ao vivo tem árvore ['call','all_in','fold'] SEM
4bet-por-valor, em TODO bucket 15-100 (censo). Isso empurra a FOLD mãos que uma árvore
CORRETA continuaria. A F71 usa a árvore de REFERÊNCIA 4bet-valor (nó val=False com ação
`four_bet`, presente no pack a 100bb — BORROW) como ORÁCULO:
  - route clicaria FOLD ∧ referência CONTINUA (four_bet/call) -> ABSTAIN (artefato F52);
  - referência também FOLDA (ex.: ATo/KQo deep) -> fold legítimo mantido;
  - sem referência (ex.: hero=BB opener, buraco de sourcing) -> intocado.
NUNCA executa a ação da referência (seria commit não-validado). reason=H01 (compat F60);
caveat distingue premium (H01) de continuação (F71).

Duas ROTAS cobertas: nó validado (ROTA 1) e fallback por tier deep sem nó (ROTA 3 = F60.1).
Pula se os packs reais não existem (lab sem ranges)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auditar_cobertura_preflop as aud
import suprema_act as SA
from preflop_advisor import (PreflopAdvisor, infer_spread,
                             VS3BET_PREMIUM_FOLD_GUARD_H01,
                             VS3BET_F52_CONTINUATION_GUARD)

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
pytestmark = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab)")

CARDS = {'AA': ['Ac', 'Ad'], 'KK': ['Ks', 'Kd'], 'QQ': ['Qs', 'Qd'],
         'AKs': ['As', 'Ks'], 'AKo': ['Ad', 'Kc'],
         'ATo': ['Ad', 'Tc'], 'AJo': ['Ad', 'Jc'], 'KQo': ['Kd', 'Qc'],
         'JJ': ['Js', 'Jd'], 'TT': ['Ts', 'Td'], '99': ['9s', '9d'],
         '72o': ['7c', '2d']}


def _adv():
    return PreflopAdvisor.from_files(*_PACKS)


def _sparse(hero, tb, stk=100.0):
    """vs_3bet (hero abriu, `tb` 3betou) com leitura PARCIAL -> infer_spread=None -> nó
    sem-spread alcançado (caminho vivo)."""
    st = aud.st_vs_3bet(hero, tb, stk)
    for seat, s in st['seats'].items():
        if seat not in ('hero', tb):
            s.pop('stack_bb', None)
    return st


class _FakeTable:
    def __init__(self, legal=('fold', 'call', 'all_in'), call_amount=34.0, bb=1.0):
        self._legal = list(legal)
        self.prompt = {'call_amount': call_amount}
        self.bb = bb

    def legal_actions(self):
        return list(self._legal)


# ---------------------------------------------------------------- ROTA 1 (nó validado)
def test_rota1_reproduz_defeito_f52_tree_sem_4betvalor():
    """Pré-condição: TODO nó `vs_3bet` servido tem árvore sem 4bet-valor (all_in/call/fold)."""
    adv = _adv()
    bad = []
    for n in adv.nodes:
        if n.get('spot') != 'vs_3bet':
            continue
        if not n.get('validated'):
            continue
        acts = n.get('actions') or list((n.get('freq') or {}).keys())
        if 'four_bet' in acts or 'raise' in acts:
            bad.append((n['context']['stack'], acts))
    assert bad == [], "nó VALIDADO com 4bet-valor inesperado: %r" % bad[:3]


@pytest.mark.parametrize("hero,tb", [('SB', 'BB'), ('CO', 'BTN')])
def test_rota1_continuacao_folda_virou_abstain(hero, tb):
    """JJ deep (3bet NÃO-all-in): o nó clicaria FOLD (artefato F52), a referência CONTINUA
    (call) nas DUAS orientações -> ABSTAIN com caveat de continuação (F71), nunca clica.
    JJ é faixa de continuação pura (não está no núcleo-5 da F60)."""
    adv = _adv()
    st = _sparse(hero, tb, 100.0)
    assert infer_spread({p: st['seats'].get(s, {}).get('stack_bb')
                         for s, p in st['positions'].items()}) is None
    r = adv.advise_from_reading(st, CARDS['JJ'], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ABSTAIN', r
    assert r.get('reason') == VS3BET_PREMIUM_FOLD_GUARD_H01
    assert VS3BET_F52_CONTINUATION_GUARD in (r.get('caveats') or [])
    assert r.get('execution_allowed') is False
    plan = SA.plan_action(r, _FakeTable())
    assert plan['action'] == SA.ABSTAIN, plan


def test_rota1_ato_sibling_ajo_abstain_blindwar():
    """A classe literal do ATo na blind war SB-vs-BB: AJo deep (nó folda, referência CALLA)
    -> ABSTAIN. (No CO-vs-BTN a referência FOLDA AJo -> fold legítimo; ver o teste do ATo.)"""
    adv = _adv()
    st = _sparse('SB', 'BB', 100.0)
    r = adv.advise_from_reading(st, CARDS['AJo'], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ABSTAIN', r
    assert VS3BET_F52_CONTINUATION_GUARD in (r.get('caveats') or [])


def test_rota1_ato_fold_legitimo_mantido():
    """ATo deep: a PRÓPRIA referência 4bet-valor FOLDA (dominada OOP) -> a guarda NÃO entra,
    o fold permanece ADVICE/clicável. (A guarda é gated pela referência, não é cobertor.)"""
    adv = _adv()
    st = _sparse('SB', 'BB', 100.0)
    raw = adv.advise(hero_cards=CARDS['ATo'], hero_position='SB', stack_bb=100,
                     mode='pko_icm', stage='mid', spot='vs_3bet', vs=('BB',))
    if raw.get('recommended') != 'fold':
        pytest.skip("ATo não folda nesse nó específico")
    r = adv.advise_from_reading(st, CARDS['ATo'], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ADVICE' and r.get('recommended') == 'fold', r
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])


@pytest.mark.parametrize("hand", ['KK', 'QQ', 'AKs'])
def test_rota1_premium_segue_h01(hand):
    """F60 preservado: premium que o nó foldava deep -> ABSTAIN reason=H01, caveat premium."""
    adv = _adv()
    st = _sparse('CO', 'BTN', 100.0)
    raw = adv.advise(hero_cards=CARDS[hand], hero_position='CO', stack_bb=100,
                     mode='pko_icm', stage='mid', spot='vs_3bet', vs=('BTN',))
    if not (raw.get('status') == 'ADVICE' and raw.get('recommended') == 'fold'):
        pytest.skip("%s não folda nesse nó" % hand)
    r = adv.advise_from_reading(st, CARDS[hand], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ABSTAIN'
    assert r.get('reason') == VS3BET_PREMIUM_FOLD_GUARD_H01
    assert 'PREMIUM_NAO_LARGA_DEEP_VS_3BET_SEM_4BET_VALOR' in (r.get('caveats') or [])
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])


def test_rota1_72o_fold_legitimo_intacto():
    """72o deep: referência também FOLDA -> FOLD clicável, SEM caveat de guarda."""
    adv = _adv()
    st = _sparse('CO', 'BTN', 100.0)
    r = adv.advise_from_reading(st, CARDS['72o'], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ADVICE' and r.get('recommended') == 'fold', r
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])
    assert r.get('reason') != VS3BET_PREMIUM_FOLD_GUARD_H01
    assert SA.plan_action(r, _FakeTable())['action'] == SA.FOLD


# ---------------------------------------------------------- ROTA 3 (fallback = F60.1)
def test_rota3_fallback_continuacao_vira_abstain():
    """Fallback por tier (sem nó validado, ex.: chip_ev 60bb) FOLDAVA TT/99 (continuação).
    A mesma guarda (borrow da referência) -> ABSTAIN. É a rota que a F60 não cobria."""
    adv = _adv()
    st = _sparse('SB', 'BB', 60.0)
    r = adv.advise_from_reading(st, CARDS['TT'], mode='chip_ev', stage='mid')
    assert r.get('status') == 'ABSTAIN', r
    assert VS3BET_F52_CONTINUATION_GUARD in (r.get('caveats') or [])


def test_rota3_fallback_fold_legitimo_mantido():
    """72o no fallback deep: referência folda -> FOLD mantido (não vira abstain cego)."""
    adv = _adv()
    st = _sparse('SB', 'BB', 60.0)
    r = adv.advise_from_reading(st, CARDS['72o'], mode='chip_ev', stage='mid')
    assert r.get('status') == 'ADVICE' and r.get('recommended') == 'fold', r
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])


# ------------------------------------------------------------------- alcance / fences
def test_short_nao_dispara_guarda():
    """<50bb: a guarda NÃO entra (commit-band/jam-fold curto governa)."""
    adv = _adv()
    st = _sparse('SB', 'BB', 15.0)
    r = adv.advise_from_reading(st, CARDS['AJo'], mode='pko_icm', stage='mid')
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])
    assert r.get('reason') != VS3BET_PREMIUM_FOLD_GUARD_H01


def test_3bet_allin_nao_dispara_guarda():
    """3bet ALL-IN -> call-off por equity trata; a guarda (p/ 3bet NÃO-all-in) não entra."""
    adv = _adv()
    st = aud.st_vs_3bet('SB', 'BB', 100.0)
    for b in st['bets']:
        if b.get('seat') == 'BB':
            b['bet_bb'] = 100.0
    st['seats']['BB']['stack_bb'] = 0.0
    st['to_call'] = dict(to_call_bb=98.0)
    for seat, s in st['seats'].items():
        if seat not in ('hero', 'BB'):
            s.pop('stack_bb', None)
    r = adv.advise_from_reading(st, CARDS['AJo'], mode='pko_icm', stage='mid')
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])


def test_sem_referencia_bb_opener_intocado():
    """hero=BB como abridor não tem árvore de referência 4bet-valor (buraco de SOURCING):
    a guarda não pode agir -> fallback fold permanece (documentado, não é bug de rota)."""
    adv = _adv()
    act, bkt = adv._vs3bet_reference_action(CARDS['AJo'], 'BB', ('SB',), 'pko_icm', 100.0)
    assert act is None, "não deveria haver referência 4bet-valor p/ hero=BB (opener)"
    st = _sparse('BB', 'SB', 100.0)
    r = adv.advise_from_reading(st, CARDS['AJo'], mode='pko_icm', stage='mid')
    assert VS3BET_F52_CONTINUATION_GUARD not in (r.get('caveats') or [])
