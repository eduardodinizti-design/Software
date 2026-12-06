"""PADRÃO DE JOGO (Eduardo 23/11): mão ISO-WORTHY (premium/strong) enfrentando LIMPERS NUNCA joga
passivo (limp/call/check) — ou isola (raise), ou shova (curto), ou folda. Trava o gap #1 que
apareceu ao vivo (AQo no SB vs limpers virou limp). Lixo (72o) PODE ser passivo/fold (guard cirúrgico,
não force-aggress). Pula se os packs reais não existem (lab sem ranges)."""
import os
import sys
import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)
from preflop_advisor import PreflopAdvisor
import auditar_cobertura_preflop as aud

VAL = r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json'
DEEP = r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json'
_PACKS = [p for p in (VAL, DEEP) if os.path.exists(p)]
pytestmark = pytest.mark.skipif(not _PACKS, reason="packs de range reais ausentes (lab)")

PASSIVO = ('limp', 'call', 'check')
AQo = ['Ad', 'Qc']
LIXO = ['7c', '2d']


def _adv():
    return PreflopAdvisor.from_files(*_PACKS)


def _rec(adv, hero_pos, stk, cards, limpers, mode):
    st = aud._table(hero_pos, stk, 'iguais', [(lp, 1.0) for lp in limpers])
    r = adv.advise_from_reading(st, cards, mode=mode, stage='mid')
    return (r.get('recommended') if isinstance(r, dict) else None), r


@pytest.mark.parametrize("mode", ['chip_ev', 'icm', 'pko'])
@pytest.mark.parametrize("hero_pos,stk,limpers", [
    ('SB', 40, ['CO']),
    ('SB', 40, ['LJ', 'CO']),
    ('SB', 12, ['CO']),          # curto -> shove, jamais completar
    ('CO', 40, ['LJ']),
])
def test_isoworthy_vs_limpers_nunca_passivo(mode, hero_pos, stk, limpers):
    adv = _adv()
    rec, r = _rec(adv, hero_pos, stk, AQo, limpers, mode)
    assert rec not in PASSIVO, (
        "AQo %s %dbb vs limp%s [%s] jogou PASSIVO (%s) — viola o Padrão. caveats=%s"
        % (hero_pos, stk, limpers, mode, rec, (r.get('caveats') if isinstance(r, dict) else None)))


@pytest.mark.parametrize("mode", ['chip_ev', 'pko'])
def test_curto_isoworthy_vs_limpers_shova(mode):
    # na zona de shove, iso-worthy enfrentando limper = all_in (fold-equity + equity)
    adv = _adv()
    rec, _ = _rec(adv, 'SB', 12, AQo, ['CO'], mode)
    assert rec == 'all_in', "AQo curto vs limper deveria shovar, veio %s" % rec


def test_lixo_vs_limpers_nao_e_forcado_a_agredir():
    # guard é CIRÚRGICO: 72o (fora da range de iso) NÃO vira raise/all_in por causa do guard
    adv = _adv()
    rec, _ = _rec(adv, 'SB', 40, LIXO, ['CO'], 'chip_ev')
    assert rec not in ('raise', 'all_in'), "72o não deveria ser agredido pelo guard, veio %s" % rec


# ---------------------------------------------------------------------------
# REGRESSÃO DO FIX 24/11 (_iso_worthy cego ao regime de shove + spread ICM):
# a sonda media 358 LEAKS de default passivo — mão iso-worthy LIMPANDO no SB/CO vs
# limpers — porque a régua do upgrade (_iso_worthy, strict) só consultava nós
# `open_raise` com spread=None. No regime CURTO (<~15bb) só existe `open_shove`, e
# os nós ICM/PKO-ICM moram em spread 'iguais' -> a régua nunca casava -> False ->
# o upgrade do passivo não disparava. Fix: _iso_worthy soma a freq agressiva de
# open_raise OU open_shove, tenta spread 'iguais'/None, e empresta bucket vizinho.
# Estes testes TRAVAM que a classe inteira (não só AQo) nunca joga passivo.
ISO_WORTHY = {'KQs': ['Ks', 'Qs'], 'AQs': ['As', 'Qs'], 'TT': ['Td', 'Tc'],
              '99': ['9d', '9c'], 'AJs': ['As', 'Js'], 'AJo': ['Ad', 'Jc']}


@pytest.mark.parametrize("mode,stage", [('chip_ev', 'mid'), ('icm', 'bubble'),
                                        ('icm', 'ft'), ('pko', 'mid'), ('pko_icm', 'bubble')])
@pytest.mark.parametrize("stk", [12, 15, 20, 25])
@pytest.mark.parametrize("hlabel", list(ISO_WORTHY))
def test_isoworthy_classe_sb_vs_limpers_nunca_passivo(mode, stage, stk, hlabel):
    """A classe toda (KQs/AQs/TT/99/AJs/AJo) no SB vs limper NUNCA completa passivo —
    isola (deep) ou shova (curto). Era o buraco invisível do auditor (gap #1 real)."""
    adv = _adv()
    st = aud._table('SB', stk, 'iguais', [('CO', 1.0), ('BB', 1.0)])
    r = adv.advise_from_reading(st, ISO_WORTHY[hlabel], mode=mode, stage=stage)
    rec = r.get('recommended') if isinstance(r, dict) else None
    assert rec not in PASSIVO, (
        "%s SB %dbb vs CO-limp %s/%s jogou PASSIVO (%s) — viola o Padrão. caveats=%s"
        % (hlabel, stk, mode, stage, rec, (r.get('caveats') if isinstance(r, dict) else None)))


# ---------------------------------------------------------------------------
# REGRESSÃO (Eduardo 27/11): "agressivo != spew". SB open e SB/BB vs limper só agridem com
# VALOR real + bloqueador premium; lixo offsuit (Q3o/Q2o/K2o/J4o/63o/A7o) NUNCA vira raise/
# all_in no regime DEEP (>=20bb). O Nash CURTO (<20bb) fica INTACTO (push/fold largo correto).
_OFF = {'A': 'Ad', 'K': 'Kd', 'Q': 'Qd', 'J': 'Jd', 'T': 'Td', '9': '9d', '8': '8d', '7': '7d',
        '6': '6d', '5': '5d', '4': '4d', '3': '3d', '2': '2d'}
_OFF2 = {k: v[0] + 'c' for k, v in _OFF.items()}


def _cards(label):
    """'Q3o'/'A5s'/'99'/'AQo' -> par de cartas (offsuit=cores distintas, suited=mesma cor)."""
    a, b = label[0], label[1]
    if len(label) == 2:                       # par
        return [_OFF[a], _OFF2[b]]
    if label[2] == 's':
        return [a + 'd', b + 'd']
    return [_OFF[a], _OFF2[b]]


def _bb_vs_sb_limp(stk):
    """BB enfrentando o complete (~1bb) do SB — batalha de blinds."""
    return dict(positions={'hero': 'BB', 'sb': 'SB'},
                seats={'hero': {'stack_bb': stk, 'occupied': True},
                       'sb': {'stack_bb': stk, 'occupied': True}},
                bets=[{'seat': 'sb', 'bet_bb': 1.0}], pot={'pot_bb': 2.0},
                to_call={'to_call_bb': 0.0}, dealer={'seat': None})


LIXO_OFFSUIT = ['Q3o', 'Q2o', 'K2o', 'J4o', 'T5o', '63o']
VALOR_ISO = ['A5s', 'KQs', '99', 'AQo']


@pytest.mark.parametrize("hlabel", LIXO_OFFSUIT)
def test_sb_deep_vs_limp_lixo_nao_agride(hlabel):
    # SB 40bb (DEEP) vs CO-limp: lixo offsuit NÃO isola nem shova (fold ou limp-behind).
    adv = _adv()
    rec, r = _rec(adv, 'SB', 40, _cards(hlabel), ['CO'], 'chip_ev')
    assert rec not in ('raise', 'all_in'), (
        "%s SB 40bb vs CO-limp virou AGRESSÃO (%s) — spew. caveats=%s"
        % (hlabel, rec, r.get('caveats') if isinstance(r, dict) else None))


@pytest.mark.parametrize("hlabel", VALOR_ISO)
def test_sb_deep_vs_limp_valor_isola(hlabel):
    # VALOR real continua isolando no deep (não regrediu p/ passivo/fold).
    adv = _adv()
    rec, r = _rec(adv, 'SB', 40, _cards(hlabel), ['CO'], 'chip_ev')
    assert rec == 'raise', (
        "%s SB 40bb vs CO-limp deveria ISOLAR (raise), veio %s. caveats=%s"
        % (hlabel, rec, r.get('caveats') if isinstance(r, dict) else None))


@pytest.mark.parametrize("hlabel", ['Q2o', '63o', 'A7o'])
def test_bb_deep_vs_sb_limp_lixo_checa(hlabel):
    # BB 40bb (DEEP) vs SB-limp: lixo offsuit CHECA de graça (nunca raise/all_in).
    # Era o nó vs_limp deep devolvendo raise/all_in com lixo (Q2o all-in, 63o/A7o raise).
    adv = _adv()
    r = adv.advise_from_reading(_bb_vs_sb_limp(40), _cards(hlabel), mode='chip_ev', stage='mid')
    rec = r.get('recommended') if isinstance(r, dict) else None
    assert rec == 'check', (
        "%s BB 40bb vs SB-limp deveria CHECAR, veio %s. caveats=%s"
        % (hlabel, rec, r.get('caveats') if isinstance(r, dict) else None))


@pytest.mark.parametrize("hlabel", ['KQs', '99', 'AQo'])
def test_bb_deep_vs_sb_limp_valor_isola(hlabel):
    # VALOR real (iso-worthy) segue isolando no blind war deep.
    adv = _adv()
    r = adv.advise_from_reading(_bb_vs_sb_limp(40), _cards(hlabel), mode='chip_ev', stage='mid')
    rec = r.get('recommended') if isinstance(r, dict) else None
    assert rec == 'raise', (
        "%s BB 40bb vs SB-limp deveria ISOLAR (raise), veio %s. caveats=%s"
        % (hlabel, rec, r.get('caveats') if isinstance(r, dict) else None))


def test_nash_curto_shove_largo_intacto():
    # PROTEÇÃO DO NASH: <20bb o push/fold largo NÃO foi tocado (Q2o BB 12bb vs SB-limp
    # continua all_in; AQo continua agressão). As mudanças deep não rebaixam o curto.
    adv = _adv()
    r = adv.advise_from_reading(_bb_vs_sb_limp(12), _cards('Q2o'), mode='chip_ev', stage='mid')
    assert r.get('recommended') == 'all_in', (
        "Q2o BB 12bb vs SB-limp (Nash curto) deveria shovar, veio %s" % r.get('recommended'))
    r2 = adv.advise_from_reading(_bb_vs_sb_limp(12), _cards('AQo'), mode='chip_ev', stage='mid')
    assert r2.get('recommended') in ('all_in', 'raise'), (
        "AQo BB 12bb vs SB-limp deveria agredir, veio %s" % r2.get('recommended'))


def test_steal_exploit_nao_dispara_sobre_limper():
    # GUARDA DE LIMPER (B): roubar SOBRE um limper é contradição. BTN 40bb com SB/BB nits:
    # sem limper T7o/Q7o viram STEAL (exploit); COM um CO-limp o exploit NÃO entra.
    adv = _adv()
    NIT = {'vpip': 9, 'pfr': 7, 'threebet': 3, 'fold3bet': 40, 'cbet': 40, 'foldcbet': 60}

    def mk(limp):
        pos = {'hero': 'BTN', 'sb': 'SB', 'bb': 'BB'}
        seats = {k: {'stack_bb': 40, 'occupied': True} for k in ('hero', 'sb', 'bb')}
        bets = [{'seat': 'sb', 'bet_bb': 0.5}, {'seat': 'bb', 'bet_bb': 1.0}]
        if limp:
            pos['co'] = 'CO'
            seats['co'] = {'stack_bb': 40, 'occupied': True}
            bets.append({'seat': 'co', 'bet_bb': 1.0})
        return dict(positions=pos, seats=seats, bets=bets,
                    hud={s: {'confidence': 'high', 'stats': NIT} for s in ('sb', 'bb')},
                    pot={'pot_bb': 1.5}, to_call={'to_call_bb': 0.0}, dealer={'seat': None})

    for cards in (['Td', '7c'], ['Qd', '7c']):
        r0 = adv.advise_from_reading(mk(False), cards, mode='chip_ev', stage='mid')
        r1 = adv.advise_from_reading(mk(True), cards, mode='chip_ev', stage='mid')
        s0 = [c for c in (r0.get('caveats') or []) if 'STEAL' in c]
        s1 = [c for c in (r1.get('caveats') or []) if 'STEAL' in c]
        assert s0, "pré-condição: sem limper o steal-exploit deveria disparar (%s) caveats=%s" % (
            cards, r0.get('caveats'))
        assert not s1, "%s: steal-exploit disparou SOBRE limper (%s)" % (cards, s1)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
