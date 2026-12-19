"""F60 — Guarda interina H01 (mitiga o defeito da F52).

CONTEXTO: a 100bb em PKO/ICM, enfrentando um 3bet NORMAL (não all-in), o pack só tem o
nó `vs_3bet|100bb|pko_icm` cuja árvore é ['call','all_in','fold'] SEM 4bet-por-valor ->
premiums {AA,KK,QQ,AKs,AKo} que estão NA range são empurrados a FOLD com validated=True, e
esse fold é CLICADO (suprema_act:138-142 não checa execution_allowed no ramo FOLD).

GUARDA: ação aconselhada == fold ∧ mão ∈ núcleo premium ∧ spot==vs_3bet ∧ 3bet NÃO-all-in ∧
stack>=50bb -> ABSTAIN (execution_allowed=False, caveat VS3BET_PREMIUM_FOLD_GUARD_H01), que
a wrapper "nunca abstém" NÃO re-preenche (abstenção de política) -> plan_action NÃO clica
-> Eduardo adjudica à mão. Fora dessas condições: byte-idêntico.

O nó só é alcançado com spread=None (solves pkoearly/pkomid gravados sem spread). Mesa cheia
de stacks iguais -> infer_spread='iguais' MASCARA o nó; leitura parcial (<5 stacks lidos) ->
infer_spread=None -> nó alcançado (é o cenário vivo). O helper `_sparse` reproduz isso.
Pula se os packs reais não existem (lab sem ranges)."""
import os
import sys

import pytest

# Importa do DIRETÓRIO DESTE TESTE (a worktree F60), nunca da raiz _repo_software —
# senão testaria o advisor SEM a guarda. position 0 garante precedência.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import auditar_cobertura_preflop as aud
import suprema_act as SA
from preflop_advisor import PreflopAdvisor, infer_spread, VS3BET_PREMIUM_FOLD_GUARD_H01

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
pytestmark = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab)")

CARDS = {'AA': ['Ac', 'Ad'], 'KK': ['Ks', 'Kd'], 'QQ': ['Qs', 'Qd'],
         'AKs': ['As', 'Ks'], 'AKo': ['Ad', 'Kc'], 'JJ': ['Js', 'Jd'],
         '72o': ['7c', '2d'], 'K2o': ['Kd', '2c']}


def _adv():
    return PreflopAdvisor.from_files(*_PACKS)


def _sparse(hero, tb, stk=100.0):
    """vs_3bet (hero abriu, `tb` 3betou), com leitura PARCIAL (só hero+3bettor têm stack)
    -> infer_spread=None -> o nó vs_3bet|stk sem-spread é alcançado (caminho vivo)."""
    st = aud.st_vs_3bet(hero, tb, stk)
    for seat, s in st['seats'].items():
        if seat not in ('hero', tb):
            s.pop('stack_bb', None)
    return st


class _FakeTable:
    """Mínimo p/ suprema_act.plan_action: árvore facing-3bet com ficha a pagar."""
    def __init__(self, legal=('fold', 'call', 'all_in'), call_amount=34.0, bb=1.0):
        self._legal = list(legal)
        self.prompt = {'call_amount': call_amount}
        self.bb = bb

    def legal_actions(self):
        return list(self._legal)


def test_sparse_reproduz_defeito_e_guarda_dispara():
    """Pré-condição: no caminho que ALCANÇA o nó, o pack recomenda FOLD validado p/ KK
    (o defeito); a guarda o converte em ABSTAIN com caveat próprio e execution_allowed=False."""
    adv = _adv()
    # o nó é mesmo alcançado (spread None na leitura parcial)
    st = _sparse('CO', 'BTN')
    ps = {pos: st['seats'].get(seat, {}).get('stack_bb') for seat, pos in st['positions'].items()}
    assert infer_spread(ps) is None, "leitura parcial deveria dar spread=None (nó alcançável)"
    # o nó cru recomenda fold validado p/ KK (o defeito da F52)
    raw = adv.advise(hero_cards=CARDS['KK'], hero_position='CO', stack_bb=100,
                     mode='pko_icm', stage='mid', spot='vs_3bet', vs=('BTN',))
    assert raw.get('status') == 'ADVICE' and raw.get('recommended') == 'fold'
    assert raw.get('validated') is True
    # a guarda converte em ABSTAIN
    r = adv.advise_from_reading(st, CARDS['KK'], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ABSTAIN', r
    assert r.get('reason') == VS3BET_PREMIUM_FOLD_GUARD_H01
    assert r.get('execution_allowed') is False
    assert VS3BET_PREMIUM_FOLD_GUARD_H01 in (r.get('caveats') or [])


@pytest.mark.parametrize("hand", ['KK', 'QQ', 'AKs'])
def test_premium_fold_deep_vira_abstain_nunca_clica(hand):
    """KK/QQ/AKs que o nó mandava FOLDAR deep -> ABSTAIN -> plan_action NÃO clica
    (nem fold, nem call). Eduardo adjudica à mão."""
    adv = _adv()
    st = _sparse('CO', 'BTN')
    r = adv.advise_from_reading(st, CARDS[hand], mode='pko_icm', stage='mid')
    # só valida os que o nó realmente foldava (QQ às vezes calla -> então pulamos)
    raw = adv.advise(hero_cards=CARDS[hand], hero_position='CO', stack_bb=100,
                     mode='pko_icm', stage='mid', spot='vs_3bet', vs=('BTN',))
    if not (raw.get('status') == 'ADVICE' and raw.get('recommended') == 'fold'):
        pytest.skip("%s não folda nesse nó específico" % hand)
    assert r.get('status') == 'ABSTAIN'
    plan = SA.plan_action(r, _FakeTable())
    assert plan['action'] == SA.ABSTAIN, plan


# NOTA F71 (2026-12-18): 'JJ' SAIU desta lista. A F60/H01 só cobria os 5 premiums, então
# JJ (faixa de continuação) seguia FOLD clicável. A F71 GENERALIZOU a guarda a TODA a faixa
# de continuação via árvore de referência 4bet-valor (borrow): JJ, que a referência CALLA
# deep, agora ABSTÉM (ver test_f71_vs3bet_blindwar_deep.py::test_rota1_continuacao...). 72o/
# K2o, que a referência também FOLDA, seguem FOLD clicável (guarda gated, não cobertor).
# Edição adjacente ao escopo F71 (região VS3BET_*/F60) — sinalizada p/ ratificação Camille/Eduardo.
@pytest.mark.parametrize("hand", ['72o', 'K2o'])
def test_nao_premium_fold_intacto(hand):
    """Não-premium que a referência também FOLDA segue FOLD (ADVICE), clicável, SEM caveat da
    guarda — byte-idêntico. (JJ, que a referência CALLA, passou a abstain pela F71.)"""
    adv = _adv()
    st = _sparse('CO', 'BTN')
    r = adv.advise_from_reading(st, CARDS[hand], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ADVICE' and r.get('recommended') == 'fold', r
    assert VS3BET_PREMIUM_FOLD_GUARD_H01 not in (r.get('caveats') or [])
    plan = SA.plan_action(r, _FakeTable())
    assert plan['action'] == SA.FOLD


def test_premium_call_deep_intacto():
    """Premium que o nó manda CALAR (defesa legítima) NÃO é tocado pela guarda."""
    adv = _adv()
    # QQ CO-vs-BB calla nesse nó (ver A/B). Confirma intacto.
    st = _sparse('CO', 'BB')
    raw = adv.advise(hero_cards=CARDS['QQ'], hero_position='CO', stack_bb=100,
                     mode='pko_icm', stage='mid', spot='vs_3bet', vs=('BB',))
    if raw.get('recommended') != 'call':
        pytest.skip("QQ CO-vs-BB não é call nesse pack")
    r = adv.advise_from_reading(st, CARDS['QQ'], mode='pko_icm', stage='mid')
    assert r.get('status') == 'ADVICE' and r.get('recommended') == 'call'
    assert VS3BET_PREMIUM_FOLD_GUARD_H01 not in (r.get('caveats') or [])


def test_short_vs3bet_nao_dispara_guarda():
    """Abaixo de 50bb a guarda NÃO entra (o commit-band/jam-fold curto já governa)."""
    adv = _adv()
    st = _sparse('CO', 'BTN', 15.0)
    r = adv.advise_from_reading(st, CARDS['KK'], mode='pko_icm', stage='mid')
    assert VS3BET_PREMIUM_FOLD_GUARD_H01 not in (r.get('caveats') or [])
    assert r.get('reason') != VS3BET_PREMIUM_FOLD_GUARD_H01


def test_vs3bet_allin_nao_dispara_guarda():
    """3bet ALL-IN (shove) do vilão -> spot allin=True: a guarda é p/ 3bet NÃO-all-in.
    O call-off por equity trata o shove; a guarda não entra."""
    adv = _adv()
    st = aud.st_vs_3bet('CO', 'BTN', 100.0)
    # vilão shova (bet enorme) e tira stack de trás -> allin detectado
    for b in st['bets']:
        if b.get('seat') == 'BTN':
            b['bet_bb'] = 100.0
    st['seats']['BTN']['stack_bb'] = 0.0
    st['to_call'] = dict(to_call_bb=98.0)
    for seat, s in st['seats'].items():
        if seat not in ('hero', 'BTN'):
            s.pop('stack_bb', None)
    r = adv.advise_from_reading(st, CARDS['KK'], mode='pko_icm', stage='mid')
    assert r.get('reason') != VS3BET_PREMIUM_FOLD_GUARD_H01
    assert VS3BET_PREMIUM_FOLD_GUARD_H01 not in (r.get('caveats') or [])
