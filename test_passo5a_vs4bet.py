"""Passo 5A (S-P1-3 / D-C12) — testes dirigidos do ESPELHO hand-aware de `vs_4bet_or_more`.

Antes do 5A, `infer_live_spot` mapeava o cenário 4bet+ para spot='abstain' (reason
MULTIWAY_OR_4BET_NOT_COVERED) -> o núcleo abstinha e o `_never_abstain_fallback` genérico
decidia por TIER. O 5A faz `infer_live_spot` devolver o spot REAL `vs_4bet_or_more` (opener =
4bettor, via classify_scenario.aggressor) e adiciona um ramo ESPELHO do `threebet_cold`
(mesma lógica tight-safe; só os rótulos mudam): núcleo {AA,KK,QQ,AKs,AKo} jam/call-off,
resto FOLD. Produção = exatamente o 5A.patch aprovado.

Blindagem anti-sombra (igual ao test_rp01_soma_zero): este dir entra no início do sys.path
ANTES dos imports, p/ que o `preflop_advisor` resolvido seja o do Next (com o 5A), nunca a
sombra do Stable (que ainda abstém no 4bet). O guard de módulo abaixo é PACK-INDEPENDENTE
(só infer_live_spot) e falha ALTO se a sombra vencer o import.

FINDING D-5A-2 (herdado da nota do diff): dentro de advise_from_reading o `to_call` é derivado
e `_opener_is_shove` passa a ver o hero POT-COMMITTED no short -> spot['allin']=True mesmo quando
o 4bet não é all-in explícito. Logo a perna "5bet-jam" (núcleo + não-allin no short) é
efetivamente INALCANÇÁVEL: o núcleo curto cai sempre no call-off (`call`). Isto é FIEL ao
threebet_cold. Os testes exercitam o que é REALMENTE alcançável, sem forçar o 5bet-jam.
"""
import os
import sys

# --- Blindagem anti-sombra: Next (este dir) tem precedência sobre qualquer insert do Stable.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from preflop_advisor import PreflopAdvisor, infer_live_spot
import auditar_cobertura_preflop as aud

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
_need_packs = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab) — skip REGISTRADO")

NUCLEO = {'AA': ['Ah', 'As'], 'KK': ['Kh', 'Ks'], 'QQ': ['Qh', 'Qs'],
          'AKs': ['Ah', 'Kh'], 'AKo': ['Ah', 'Ks']}
NAO_NUCLEO = {'TT': ['Th', 'Ts'], 'JJ': ['Jh', 'Js'], 'AQo': ['Ah', 'Qs'],
              'KQs': ['Kh', 'Qh'], '99': ['9h', '9s']}


def _vs4bet(hero_pos, stk, fourbet, *, hero_open=2.5, threebet=8.0,
            tb='HJ', fourbettor='CO'):
    """Mesa 4bet+: hero abre (hero_open), `tb` dá 3bet (threebet), `fourbettor` dá 4bet
    (fourbet). 2 níveis acima do hero -> classify = vs_4bet_or_more, agg = fourbettor."""
    return aud._table(hero_pos, stk, 'iguais',
                      [(hero_pos, hero_open), (tb, threebet), (fourbettor, fourbet),
                       ('SB', 0.5), ('BB', 1.0)])


def _threebet_cold(hero_pos, stk, *, open_pos='UTG', open_bet=2.5, cold3_pos='HJ', cold3_bet=8.0):
    """Mesa cold-3bet: hero AINDA não agiu; `open_pos` abre e `cold3_pos` dá 3bet cold.
    2 níveis de raise sem bet do hero -> classify = threebet_cold."""
    bets = [(open_pos, open_bet), (cold3_pos, cold3_bet)]
    if hero_pos != 'SB':
        bets.append(('SB', 0.5))
    if hero_pos != 'BB':
        bets.append(('BB', 1.0))
    return aud._table(hero_pos, stk, 'iguais', bets)


# --- GUARD ANTI-SOMBRA (pack-independente): o 5A roteia vs_4bet_or_more. A sombra do Stable
#     devolveria spot='abstain' aqui -> falha ALTO antes de qualquer teste.
_probe = _vs4bet('UTG', 30, 20.0)
assert infer_live_spot(_probe).get('spot') == 'vs_4bet_or_more', (
    "infer_live_spot NAO roteia vs_4bet_or_more (sombra do Stable sem o 5A?): %s"
    % PreflopAdvisor.__module__)


@pytest.fixture(scope='module')
def adv():
    if not _PACKS:
        pytest.skip("packs reais ausentes — skip REGISTRADO")
    return PreflopAdvisor.from_files(*_PACKS)


def _advise(adv, table, cards):
    return adv.advise_from_reading(table, cards, mode='chip_ev', stage='mid')


# ---------------------------------------------------------------- roteamento / nunca abstém
def test_infer_routes_vs4bet_not_abstain():
    """infer_live_spot roteia o 4bet+ para o spot real (opener = 4bettor), não 'abstain'."""
    sp = infer_live_spot(_vs4bet('UTG', 60, 20.0))
    assert sp['spot'] == 'vs_4bet_or_more'
    assert sp['opener'] == 'CO'            # o 4bettor (agg do topo), via classify.aggressor
    assert sp.get('reason') == 'MULTIWAY_OR_4BET_NOT_COVERED'


@_need_packs
def test_vs4bet_never_abstains(adv):
    """vs_4bet_or_more NUNCA abstém (LEI cobertura) — varre mãos e stacks."""
    for stk in (14, 18, 25, 40, 60, 100):
        for cards in list(NUCLEO.values()) + list(NAO_NUCLEO.values()) + [['7c', '2d']]:
            r = _advise(adv, _vs4bet('UTG', stk, min(20.0, stk)), cards)
            assert r.get('status') == 'ADVICE', (stk, cards, r.get('status'), r.get('reason'))
            assert r.get('recommended') in ('call', 'all_in', 'fold')


# ---------------------------------------------------------------- DEEP (>= 20bb): só núcleo
@_need_packs
@pytest.mark.parametrize('name', list(NUCLEO))
def test_deep_nucleo_call_flat(adv, name):
    """Deep, 4bet NÃO all-in: núcleo -> call (flat do 4bet), tag FLAT_NUCLEO."""
    r = _advise(adv, _vs4bet('UTG', 60, 20.0), NUCLEO[name])
    assert r['recommended'] == 'call', (name, r.get('recommended'))
    assert 'FOURBET_DEEP_TIGHT_HAND_AWARE' in r.get('caveats', [])
    assert 'FOURBET_DEEP_FLAT_NUCLEO_PREMIUM' in r.get('caveats', [])


@_need_packs
@pytest.mark.parametrize('name', list(NAO_NUCLEO))
def test_deep_nao_nucleo_fold(adv, name):
    """Deep: TT/JJ/AQo/KQs/99 -> FOLD (o P0.3 hand-aware: só o núcleo continua deep)."""
    r = _advise(adv, _vs4bet('UTG', 60, 20.0), NAO_NUCLEO[name])
    assert r['recommended'] == 'fold', (name, r.get('recommended'))
    assert 'FOURBET_DEEP_FOLD_NAO_NUT' in r.get('caveats', [])


@_need_packs
def test_deep_nucleo_calloff_quando_4bet_allin(adv):
    """Deep, 4bet ALL-IN: núcleo -> call (call-off), tag CALLOFF (não FLAT)."""
    # 4bettor all-in: stack ATRÁS ~0 (_opener_is_shove cond 1) enquanto o hero tem 60.
    t = _vs4bet('UTG', 60, 25.0)
    t['seats']['CO']['stack_bb'] = 0.0         # o 4bettor foi all-in (nada atrás)
    assert infer_live_spot(t).get('allin') is True
    r = _advise(adv, t, NUCLEO['AA'])
    assert r['recommended'] == 'call'
    assert 'FOURBET_DEEP_CALLOFF_PREMIUM' in r.get('caveats', [])


# ---------------------------------------------------------------- SHORT (< 20bb)
@_need_packs
@pytest.mark.parametrize('name', list(NUCLEO))
def test_short_nucleo_calloff(adv, name):
    """Short: o 4bet comita o hero -> _opener_is_shove True -> núcleo = call (call-off).
    (D-5A-2: a perna 5bet-jam é efetivamente inalcançável; não forçamos.)"""
    r = _advise(adv, _vs4bet('UTG', 18, 14.0), NUCLEO[name])
    assert r['recommended'] == 'call', (name, r.get('recommended'))
    assert 'FOURBET_PUSHFOLD_TIGHT_SAFE' in r.get('caveats', [])


@_need_packs
@pytest.mark.parametrize('name', list(NAO_NUCLEO))
def test_short_nao_nucleo_fold(adv, name):
    """Short: não-núcleo -> FOLD."""
    r = _advise(adv, _vs4bet('UTG', 18, 14.0), NAO_NUCLEO[name])
    assert r['recommended'] == 'fold', (name, r.get('recommended'))
    assert 'FOURBET_PUSHFOLD_TIGHT_SAFE' in r.get('caveats', [])


# ---------------------------------------------------------------- threebet_cold INALTERADO
@_need_packs
def test_threebet_cold_inalterado_deep(adv):
    """O 5A NÃO toca o ramo threebet_cold: deep núcleo = call, não-núcleo = fold (P0.3)."""
    r_nuc = _advise(adv, _threebet_cold('BTN', 60), NUCLEO['AA'])
    assert r_nuc['recommended'] == 'call'
    assert 'COLD_3BET_DEEP_TIGHT_HAND_AWARE' in r_nuc.get('caveats', [])
    r_tt = _advise(adv, _threebet_cold('BTN', 60), NAO_NUCLEO['TT'])
    assert r_tt['recommended'] == 'fold'
    assert 'COLD_3BET_DEEP_FOLD_NAO_NUT' in r_tt.get('caveats', [])


@_need_packs
def test_threebet_cold_inalterado_short(adv):
    """threebet_cold short: núcleo jam/call-off, não-núcleo fold; caveat PUSHFOLD_TIGHT_SAFE."""
    r_nuc = _advise(adv, _threebet_cold('BTN', 18), NUCLEO['AA'])
    assert r_nuc['recommended'] in ('all_in', 'call')
    assert 'COLD_3BET_PUSHFOLD_TIGHT_SAFE' in r_nuc.get('caveats', [])
    r_72 = _advise(adv, _threebet_cold('BTN', 18), ['7c', '2d'])
    assert r_72['recommended'] == 'fold'
