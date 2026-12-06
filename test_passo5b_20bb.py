"""Passo 5B — alinhamento do 20bb (candidato A: commit-band inclusiva no piso).

O 5B muda UM comparador em advise_from_reading (:~1496): a guarda do despacho de
`_commit_band_vs3bet_cover` passa de `SHOVE_ZONE_MAX_BB < _stk <= VS3BET_JAM_MAX_BB` para
`SHOVE_ZONE_MAX_BB <= _stk <= VS3BET_JAM_MAX_BB`. Efeito: em EXATAMENTE 20,0bb, num vs_3bet
SEM nó (modos pko/pko_icm) com o call-off abstendo, a decisão passa a sair da commit-band
tight hand-aware (núcleo flata/call-off; resto FOLDA) em vez de vazar para o fallback
genérico (que, por `short <= 20`, fazia o premium — inclusive TT/JJ — JAMAR). Fecha a fresta
de 0,1bb (antes: 20,0 all_in via fallback vs 20,1 fold via banda).

Blindagem anti-sombra (igual ao test_rp01_soma_zero): este dir no início do sys.path ANTES
dos imports. O guard de módulo abaixo é PACK-INDEPENDENTE: inspeciona o fonte do advisor
resolvido e exige o comparador `<=` — falha ALTO se a sombra do Stable (com o `<` antigo)
vencer o import.

Os nós reais (chip_ev/icm @20bb) vêm dos packs (fora do repo); testes que dependem deles
PULAM com motivo registrado se os packs faltarem. Os modos pko/pko_icm @20bb NÃO têm nó
(errata R-P0-4) — é onde o 5B age.
"""
import os
import sys
import inspect

# --- Blindagem anti-sombra: Next (este dir) tem precedência.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pytest

from preflop_advisor import PreflopAdvisor
import auditar_cobertura_preflop as aud

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
_need_packs = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab) — skip REGISTRADO")

# --- GUARD ANTI-SOMBRA (pack-independente): exige o comparador do 5B no fonte do advisor
#     resolvido. A sombra do Stable (comparador antigo `<`) falha ALTO aqui.
_src = inspect.getsource(PreflopAdvisor._advise_from_reading_core)
assert 'SHOVE_ZONE_MAX_BB <= _stk <= VS3BET_JAM_MAX_BB' in _src, (
    "comparador do 5B ausente (sombra do Stable sem o 5B?): %s" % PreflopAdvisor.__module__)

TT = ['Th', 'Ts']
JJ = ['Jh', 'Js']
AA = ['Ah', 'As']
KK = ['Kh', 'Ks']

# modos SEM nó vs_3bet@20bb (errata R-P0-4): a commit-band do 5B age aqui.
MODOS_SEM_NO = ('pko', 'pko_icm')


def _vs3bet(stk):
    """Mesa facing-3bet: hero UTG abre 2.5, UTG+1 dá 3bet 8 (combo com nó em chip_ev/icm@20)."""
    return aud._table('UTG', stk, 'iguais',
                      [('UTG', 2.5), ('UTG+1', 8.0), ('SB', 0.5), ('BB', 1.0)])


@pytest.fixture(scope='module')
def adv():
    if not _PACKS:
        pytest.skip("packs reais ausentes — skip REGISTRADO")
    return PreflopAdvisor.from_files(*_PACKS)


def _adv(adv, stk, cards, mode):
    return adv.advise_from_reading(_vs3bet(stk), cards, mode=mode, stage='mid')


def _via_band(r):
    return any('COMMIT_BAND' in c for c in (r.get('caveats') or []))


def _via_fallback(r):
    return any('GAP_APROX' in c for c in (r.get('caveats') or []))


# ------------------------------------------------- T-20bb-1: 20,0 fecha na banda (não vaza)
@_need_packs
@pytest.mark.parametrize('mode', MODOS_SEM_NO)
@pytest.mark.parametrize('name,cards', [('TT', TT), ('JJ', JJ)])
def test_20_0_nao_nucleo_fold_via_band(adv, mode, name, cards):
    """Em 20,0bb (sem nó), NÃO-núcleo TT/JJ -> FOLD pela COMMIT_BAND, nunca GAP_APROX."""
    r = _adv(adv, 20.0, cards, mode)
    assert r['status'] == 'ADVICE'
    assert r['recommended'] == 'fold', (mode, name, r.get('recommended'))
    assert _via_band(r), (mode, name, 'esperava COMMIT_BAND', r.get('caveats'))
    assert not _via_fallback(r), (mode, name, 'NÃO podia vazar p/ fallback', r.get('caveats'))
    assert 'COLD_3BET_COMMIT_BAND_21_25' in r.get('caveats', [])


@_need_packs
@pytest.mark.parametrize('mode', MODOS_SEM_NO)
def test_20_0_nucleo_call_via_band(adv, mode):
    """Em 20,0bb (sem nó), núcleo AA -> call (flat) pela COMMIT_BAND, nunca GAP_APROX."""
    r = _adv(adv, 20.0, AA, mode)
    assert r['recommended'] == 'call', (mode, r.get('recommended'))
    assert _via_band(r) and not _via_fallback(r), (mode, r.get('caveats'))


# ------------------------------------------------- T-20bb-2: chip_ev/icm@20 inalterados (nó)
@_need_packs
def test_20_0_chip_ev_icm_inalterados(adv):
    """chip_ev/icm@20bb TÊM nó -> o 5B não os toca (não passam pela banda)."""
    r_chip = _adv(adv, 20.0, TT, 'chip_ev')
    assert r_chip['status'] == 'ADVICE' and r_chip['recommended'] == 'all_in'
    assert not _via_band(r_chip) and not _via_fallback(r_chip)
    r_icm = _adv(adv, 20.0, TT, 'icm')
    assert r_icm['status'] == 'ADVICE' and r_icm['recommended'] == 'fold'
    assert not _via_band(r_icm) and not _via_fallback(r_icm)


# ------------------------------------------------- T-20bb-3: continuidade (sem cliff)
@_need_packs
@pytest.mark.parametrize('mode', MODOS_SEM_NO)
@pytest.mark.parametrize('name,cards', [('TT', TT), ('JJ', JJ)])
def test_continuidade_20_0_igual_20_1_nao_nucleo(adv, mode, name, cards):
    """Sem cliff: 20,0 == 20,1 para não-núcleo (fold via banda nos dois)."""
    r0 = _adv(adv, 20.0, cards, mode)
    r1 = _adv(adv, 20.1, cards, mode)
    assert r0['recommended'] == r1['recommended'] == 'fold', (mode, name)
    assert _via_band(r0) and _via_band(r1)


@_need_packs
@pytest.mark.parametrize('mode', MODOS_SEM_NO)
def test_continuidade_20_0_igual_20_1_nucleo(adv, mode):
    """Sem cliff: 20,0 == 20,1 para núcleo (call via banda nos dois)."""
    r0 = _adv(adv, 20.0, AA, mode)
    r1 = _adv(adv, 20.1, AA, mode)
    assert r0['recommended'] == r1['recommended'] == 'call', mode
    assert _via_band(r0) and _via_band(r1)


@_need_packs
@pytest.mark.parametrize('mode', MODOS_SEM_NO)
def test_19_9_segue_pushfold(adv, mode):
    """Abaixo de 20 (19,9) segue a zona de shove/push-fold: premium (TT/JJ/AA) JAMA via
    fallback (regime deliberado em SHOVE_ZONE_MAX_BB), não a banda."""
    for cards in (TT, JJ, AA):
        r = _adv(adv, 19.9, cards, mode)
        assert r['recommended'] == 'all_in', (mode, cards, r.get('recommended'))
        assert not _via_band(r)
