"""HÍBRIDO MUSE (Camille) — 05/12. Rodada 2 (pós-revisão que reprovou o item 1 original).

ESTADO:
  * Item 1 (SPOT-GATING) — REVERTIDO. A 1ª versão resolvia o spot por prev['spot'] TOP-LEVEL,
    que NÃO existe no abstain real (confirmado por captura ao vivo: o spot vem de
    prev['context']['spot']). Isso reexporia calls executáveis de TT/JJ em vs_open sem nó.
    Voltou à proteção P4 COMPLETA (todo premium não-núcleo facing big bet -> fold). A
    reespecificação (resolução em 3 camadas) aguarda nova revisão da Camille.
  * Item 2 (CAVEAT) — APROVADO e implementado. O fold de proteção registra
    FALLBACK_PREMIUM_PROTECT_FOLD + PROTECT_FOLD_SPOT_<spot resolvido em 3 camadas>.
  * Item 3-A (COBERTURA 21-25bb) — APROVADO e implementado. Núcleo mantém flat; resto folda;
    20<=stack<=25 (piso inclusivo pelo 5B, 2026-12-06); validated/execution_allowed=False; sem
    sizing próprio; 20bb exato AGORA NA banda (superseção 5B — ver test_e2e_fronteira_20bb_exato_na_banda_5b).
  * Item 3-B — NÃO autorizado (núcleo não vira jam em 21-25bb).

Testes: unit PACK-FREE (instância crua) + e2e com advise_from_reading no FORMATO REAL dos
abstains (packs presentes). Regras do Eduardo: não toca _is_premium_cards/commit_authority;
não amplia execução; núcleo {AA,KK,QQ,AKs,AKo} preservado; sem range/size novo."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)
from preflop_advisor import PreflopAdvisor
import preflop_advisor as _pa_iso  # R3 isolamento
assert '_repo_software' not in os.path.abspath(_pa_iso.__file__).replace(os.sep, '/'), \
    f"ISOLAMENTO: sombra do Stable carregada em preflop_advisor: {_pa_iso.__file__}"

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]

CARDS = {'TT': ['Ts', 'Td'], 'JJ': ['Js', 'Jd'], 'QQ': ['Qs', 'Qd'], 'AQo': ['Ad', 'Qc'],
         'AA': ['Ac', 'Ad'], 'KK': ['Ks', 'Kd'], 'AKs': ['As', 'Ks'], 'AKo': ['Ad', 'Kc']}
NUCLEO = ['AA', 'KK', 'QQ', 'AKs', 'AKo']
NAO_NUCLEO_PREMIUM = ['TT', 'JJ']


def _raw():
    # instância CRUA (sem packs): _never_abstain_fallback, _commit_band_vs3bet_cover e
    # _resolve_fallback_spot não usam estado de self (só funções de módulo).
    return PreflopAdvisor.__new__(PreflopAdvisor)


def _state(stack, to_call, bets):
    return dict(positions={'hero': 'CO'}, seats={'hero': {'stack_bb': stack}},
                to_call={'to_call_bb': to_call}, bets=[{'bet_bb': b} for b in bets])


def _real_abstain(spot=None, shove_spot=None, reason='NO_VALIDATED_NODE_FOR_CONTEXT'):
    """Reproduz o FORMATO REAL do abstain recebido pelo fallback (sem 'spot' top-level;
    o spot real mora em context). Confirmado por captura ao vivo em advise_from_reading."""
    ctx = {}
    if spot is not None:
        ctx['spot'] = spot
    if shove_spot is not None:
        ctx['shove_spot'] = shove_spot
    prev = dict(status='ABSTAIN', reason=reason, exploratory=True, execution_allowed=False)
    if ctx:
        prev['context'] = ctx
    return prev


# ===================== UNIT PACK-FREE =====================

# ---- Resolver de spot em 3 camadas (item 2 — formato REAL) ----
def test_resolver_camada1_context_spot():
    assert _raw()._resolve_fallback_spot(_real_abstain(spot='vs_3bet'), _state(100, 15, [24, 9])) == 'vs_3bet'


def test_resolver_camada2_shove_spot_3bet():
    # abstain do call-off: context.shove_spot=='3bet_shove' -> vs_3bet
    assert _raw()._resolve_fallback_spot(_real_abstain(shove_spot='3bet_shove'), _state(100, 15, [24, 9])) == 'vs_3bet'


def test_resolver_camada3_infer_live_spot_rede_de_seguranca():
    # sem context -> recomputa do table_state (rede de segurança). Não deve estourar.
    r = _raw()._resolve_fallback_spot(_real_abstain(), _state(100, 15, [24, 9]))
    assert r is None or isinstance(r, str)


def test_resolver_nunca_usa_spot_toplevel_inexistente():
    # garante que NÃO depende de prev['spot'] (defeito do item 1 original): mesmo com um
    # 'spot' top-level plantado, a resolução vem do context.
    prev = _real_abstain(spot='vs_3bet'); prev['spot'] = 'LIXO_TOPLEVEL'
    assert _raw()._resolve_fallback_spot(prev, _state(100, 15, [24, 9])) == 'vs_3bet'


# ---- Item 2: caveat específico (proteção P4 completa + rótulo correto) ----
@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_p2_caveat_no_fold_de_protecao(hand):
    r = _raw()._never_abstain_fallback(_state(100, 15, [24, 9]), CARDS[hand], _real_abstain(spot='vs_3bet'))
    assert r['recommended'] == 'fold'
    assert 'FALLBACK_PREMIUM_PROTECT_FOLD' in r['caveats']
    assert 'PROTECT_FOLD_SPOT_vs_3bet' in r['caveats']
    assert r['gap_flag'].get('protect_fold') is True
    assert r['gap_flag'].get('resolved_spot') == 'vs_3bet'


def test_p2_caveat_vs4bet_por_reason():
    # vs_4bet_or_more é identificado pelo REASON, não por spot.
    r = _raw()._never_abstain_fallback(_state(100, 15, [40, 9]), CARDS['TT'],
                                       _real_abstain(reason='MULTIWAY_OR_4BET_NOT_COVERED'))
    assert r['recommended'] == 'fold'
    assert 'PROTECT_FOLD_SPOT_vs_4bet_or_more' in r['caveats']


def test_p2_sem_fold_sem_caveat():
    r = _raw()._never_abstain_fallback(_state(100, 15, [24, 9]), CARDS['AA'], _real_abstain(spot='vs_3bet'))
    assert r['recommended'] == 'call'
    assert 'FALLBACK_PREMIUM_PROTECT_FOLD' not in r['caveats']
    assert r['gap_flag'].get('protect_fold') is None


# ---- Proteção P4 COMPLETA preservada (item 1 revertido -> folda em TODO spot facing) ----
@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
@pytest.mark.parametrize("prev", [
    _real_abstain(spot='vs_3bet'),
    _real_abstain(shove_spot='3bet_shove'),
    _real_abstain(reason='MULTIWAY_OR_4BET_NOT_COVERED'),
    _real_abstain(spot='vs_open', reason='SPOT_NOT_COVERED'),   # vs_open sem nó: AINDA folda
    _real_abstain(),                                            # sem context nenhum: ainda folda
])
def test_p1_revertido_folda_em_todo_facing(hand, prev):
    r = _raw()._never_abstain_fallback(_state(100, 15, [24, 9]), CARDS[hand], prev)
    assert r['recommended'] == 'fold', "%s deveria FOLDAR (proteção P4), veio %s" % (hand, r['recommended'])


@pytest.mark.parametrize("hand", NUCLEO)
def test_nucleo_preservado_fallback(hand):
    adv = _raw()
    assert adv._never_abstain_fallback(_state(100, 15, [24, 9]), CARDS[hand], _real_abstain(spot='vs_3bet'))['recommended'] == 'call'
    assert adv._never_abstain_fallback(_state(15, 12, [12]), CARDS[hand], _real_abstain(spot='vs_3bet'))['recommended'] == 'all_in'
    assert adv._never_abstain_fallback(_state(100, 99, [99]), CARDS[hand], dict(_real_abstain(spot='vs_3bet'), allin=True))['recommended'] == 'all_in'


@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_naonucleo_short_e_allin_preservado(hand):
    adv = _raw()
    assert adv._never_abstain_fallback(_state(15, 12, [12]), CARDS[hand], _real_abstain(spot='vs_3bet'))['recommended'] == 'all_in'
    assert adv._never_abstain_fallback(_state(100, 99, [99]), CARDS[hand], dict(_real_abstain(spot='vs_3bet'), allin=True))['recommended'] == 'all_in'


@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_aposta_pequena_flata(hand):
    assert _raw()._never_abstain_fallback(_state(100, 2.5, [2.5]), CARDS[hand], _real_abstain(spot='vs_3bet'))['recommended'] == 'call'


# ---- Item 3-A: helper do commit-band (pack-free) ----
@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM + ['AQo'])
def test_p3a_naonucleo_folda(hand):
    o = _raw()._commit_band_vs3bet_cover(CARDS[hand], 22.0, 'CO')
    assert o['recommended'] == 'fold'
    assert 'COLD_3BET_COMMIT_BAND_21_25' in o['caveats']
    assert o['validated'] is False and o['execution_allowed'] is False


@pytest.mark.parametrize("hand", NUCLEO)
def test_p3a_nucleo_mantem_flat(hand):
    o = _raw()._commit_band_vs3bet_cover(CARDS[hand], 22.0, 'CO')
    assert o['recommended'] == 'call'            # 3-B (jam) NÃO autorizada
    assert o.get('safety_premium') is True
    assert o['validated'] is False and o['execution_allowed'] is False
    assert 'sizing' not in o                     # sem sizing próprio


# ===================== E2E (FORMATO REAL via advise_from_reading) =====================
_e2e = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab)")


def _adv():
    return PreflopAdvisor.from_files(*_PACKS)


def _vs3bet(stk, tc=15.0):
    import auditar_cobertura_preflop as aud
    o = 24.0 if stk > 30 else min(stk, 8.0)
    st = aud._table('BTN', stk, 'iguais', [('UTG', o), ('BTN', min(9.0, stk / 3))])
    st['to_call'] = {'to_call_bb': tc}
    st['pot'] = {'pot_bb': 34.5}
    return st


@_e2e
@pytest.mark.parametrize("hand", NAO_NUCLEO_PREMIUM)
def test_e2e_vs3bet_deep_folda_com_caveat_resolvido(hand):
    r = _adv().advise_from_reading(_vs3bet(100.0), CARDS[hand], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'fold'
    assert 'PROTECT_FOLD_SPOT_vs_3bet' in (r.get('caveats') or [])   # spot resolvido do context


@_e2e
@pytest.mark.parametrize("hand", NUCLEO)
def test_e2e_vs3bet_deep_nucleo_mantem_e_autorizado(hand):
    import commit_authority as CA
    r = _adv().advise_from_reading(_vs3bet(100.0), CARDS[hand], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'call'
    assert CA.commit_authorized(r, to_call_bb=15.0, hero_cards=CARDS[hand]) is True


@_e2e
def test_e2e_fronteira_20bb_exato_na_banda_5b():
    # SUPERSEDIDO PELO 5B (candidato A, aprovado pelo Eduardo 2026-12-06): em 20,0bb exato a
    # commit-band DISPARA quando o call-off abstém (comparador <= inclusivo no piso). ANTES este
    # teste pinava a fronteira antiga (banda só em 20<stack<=25; 20,0 NÃO disparava). O pin
    # canônico determinístico do 20,0 passou a ser test_passo5b_20bb.py.
    r = _adv().advise_from_reading(_vs3bet(20.0), CARDS['TT'], mode='pko_icm', stage='bubble')
    assert 'COLD_3BET_COMMIT_BAND_21_25' in (r.get('caveats') or [])   # banda dispara em 20,0 (5B)
    assert r.get('recommended') == 'fold'                              # TT não-núcleo folda pela banda
    # guarda do OUTRO lado da fronteira: 19,9 (abaixo do piso) NÃO dispara a banda
    r199 = _adv().advise_from_reading(_vs3bet(19.9), CARDS['TT'], mode='pko_icm', stage='bubble')
    assert 'COLD_3BET_COMMIT_BAND_21_25' not in (r199.get('caveats') or [])


@_e2e
@pytest.mark.parametrize("stk", [21.0, 22.0, 25.0])
def test_e2e_banda_21_25_naonucleo_folda(stk):
    r = _adv().advise_from_reading(_vs3bet(stk), CARDS['TT'], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'fold'
    assert r.get('execution_allowed') is False


@_e2e
@pytest.mark.parametrize("stk", [21.0, 22.0])
def test_e2e_banda_21_25_commit_band_caveat(stk):
    r = _adv().advise_from_reading(_vs3bet(stk), CARDS['TT'], mode='pko_icm', stage='bubble')
    assert 'COLD_3BET_COMMIT_BAND_21_25' in (r.get('caveats') or [])


@_e2e
@pytest.mark.parametrize("stk", [21.0, 22.0])
def test_e2e_banda_21_25_nucleo_mantem_flat(stk):
    r = _adv().advise_from_reading(_vs3bet(stk), CARDS['AA'], mode='pko_icm', stage='bubble')
    assert r.get('recommended') == 'call'
    assert r.get('execution_allowed') is False      # não amplia execução
