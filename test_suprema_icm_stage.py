"""Testes do AUTO-ESTÁGIO ICM/BOLHA da Suprema (suprema_icm_stage) + a fiação em
assistir_suprema. Prova OFFLINE (dump real + sintético) que:
  (1) o detector classifica a BOLHA a partir do contexto de MTT real;
  (2) com mode='icm'/stage='bubble' o range APERTA (vs chip_ev) — num stack vulnerável;
  (3) a assimetria CHIP-LEADER vs VULNERÁVEL existe (via icm_rp);
  (4) a fiação respeita override manual e o kill-switch.
"""
import json
import os

import pytest

import suprema_icm_stage as sis
from suprema_state import SupremaTable

DUMP_C0 = os.path.join('logs', 'suprema_raw', 'suprema_c0_2026-11-29.jsonl')
PACKS = [r'C:\Meus Projetos\Aplicativos\nvt-ranges-eduardo.json',
         r'C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json',
         r'C:\Meus Projetos\Aplicativos\nvt-ranges-deep.json']


def _load_advisor():
    from preflop_advisor import PreflopAdvisor
    packs = [p for p in PACKS if os.path.exists(p)]
    if not packs:
        pytest.skip('range packs ausentes')
    return (PreflopAdvisor.from_files(*packs) if len(packs) > 1
            else PreflopAdvisor.from_file(packs[0]))


# ------------------------------------------------------------------ unit: classify_stage
def test_classify_bubble_matches_real_capture():
    # Captura real do task: 28 vivos / 25 pagos = 3 da bolha -> BOLHA (icm/bubble).
    r = sis.classify_stage(28, 25, hero_stack_bb=22.5, avg_stack_bb=38.5)
    assert r['mode'] == 'icm' and r['stage'] == 'bubble', r
    assert r['bubble_distance'] == 3
    assert r['pressure']['cls'] == sis.P_VULNERABLE          # 22.5/38.5 = 0.58 < 1.0


def test_classify_hard_bubble_dist1():
    r = sis.classify_stage(46, 45)
    assert (r['mode'], r['stage']) == ('icm', 'bubble'), r


def test_classify_near_money_pre_itm():
    # 25 pagos -> janela bolha=3, near=max(6, ceil(.3*25)=8)=8. dist=6 -> pre_itm.
    r = sis.classify_stage(31, 25)
    assert (r['mode'], r['stage']) == ('icm', 'pre_itm'), r


def test_classify_far_chip_ev():
    # Longe e field grande (fração > 50%) -> chip_ev/mid.
    r = sis.classify_stage(200, 25, players_total=220)
    assert (r['mode'], r['stage']) == ('chip_ev', 'mid'), r


def test_classify_far_small_field_light_icm():
    # Longe da bolha MAS <=50% do field restante -> icm/mid leve (skill: ICM de ~50% do field).
    r = sis.classify_stage(100, 25, players_total=220)
    assert (r['mode'], r['stage']) == ('icm', 'mid'), r


def test_classify_itm_post_bubble_light_icm():
    r = sis.classify_stage(20, 25)       # já no dinheiro, multi-mesa
    assert (r['mode'], r['stage']) == ('icm', 'mid'), r
    assert r['bubble_distance'] == -5


def test_classify_final_table_and_headsup():
    assert sis.classify_stage(8, 25)['stage'] == 'ft'
    hu = sis.classify_stage(2, 25)
    assert hu['mode'] == 'chip_ev' and hu['stage'] == 'mid'    # heads-up = chip EV puro


def test_classify_missing_data_returns_none():
    r = sis.classify_stage(None, 25)
    assert r['mode'] is None and r['stage'] is None
    r2 = sis.classify_stage(80, None)        # multi-mesa sem pagos -> não mede bolha
    assert r2['mode'] is None and r2['stage'] is None


def test_pressure_labels():
    assert sis.classify_pressure(60, 30)[0] == sis.P_CHIP_LEADER    # 2.0x
    assert sis.classify_pressure(20, 30)[0] == sis.P_VULNERABLE     # 0.67x
    assert sis.classify_pressure(40, 30)[0] == sis.P_MEDIUM         # 1.33x
    assert sis.classify_pressure(None, 30)[0] == sis.P_UNKNOWN


# ------------------------------------------------------- unit: assimetria CL vs vulnerável
def test_icm_rp_asymmetry_cl_vs_vulnerable():
    """Na bolha, o VULNERÁVEL (coberto) sente RP CHEIO; o CHIP LEADER (cobre) sente RP
    REDUZIDO -> o engine (icm_rp), ligado pelo stage='bubble', já faz o CL atacar e o
    curto apertar. Prova a base da regra do Eduardo."""
    import icm_rp
    table_stacks = [50, 40, 22, 18, 12, 10]       # hero ora CL (50), ora curto (12)
    rp_vuln = icm_rp.risk_premium('icm', 'bubble', hero_stack=12, villain_stack=50,
                                  table_stacks=table_stacks)
    rp_cl = icm_rp.risk_premium('icm', 'bubble', hero_stack=50, villain_stack=12,
                                table_stacks=table_stacks)
    assert rp_vuln > rp_cl, (rp_vuln, rp_cl)
    # chip_ev = sem RP (0) p/ os dois -> prova que a diferença vem do ICM.
    assert icm_rp.risk_premium('chip_ev', 'mid', hero_stack=12, villain_stack=50) == 0.0


# ----------------------------------------------- prova LIMPA (advisor direto, sem PKO)
def test_icm_bubble_tightens_vs_open_clean():
    """ICM/bubble APERTA o range vs chip_ev/mid no advisor PURO (sem a camada PKO).
    Stack vulnerável (25bb) na HJ enfrentando open: mãos marginais somem."""
    adv = _load_advisor()

    def rec(mode, stage, cards, spot='open_raise', vs=(), pos='CO', stk=25):
        r = adv.advise(hero_cards=cards, hero_position=pos, stack_bb=stk,
                       mode=mode, stage=stage, players=9, spot=spot, vs=vs)
        return r.get('recommended')

    # T9s abre em chip_ev e FOLDA em icm/bubble (aperto comprovado).
    assert rec('chip_ev', 'mid', ['Th', '9h']) == 'raise'
    assert rec('icm', 'bubble', ['Th', '9h']) == 'fold'
    # medição de LARGURA: a soma de pesos do range de open é MENOR em icm/bubble.
    w_ce = sum(w for _, w in adv.open_range_combos('CO', 25, mode='chip_ev', stage='mid')[0])
    w_icm = sum(w for _, w in adv.open_range_combos('CO', 25, mode='icm', stage='bubble',
                                                    spread='iguais')[0])
    assert w_icm < w_ce, (w_icm, w_ce)


# ----------------------------------------------- prova em DUMP REAL (PKO, representativo)
def _replay_bubble_frames(path, max_frames=40):
    """Reconstrói o SupremaTable linha a linha e devolve os frames de DECISÃO na zona de
    bolha (dist>=0 e <= janela), com (table_snapshot_fields, state, hero)."""
    if not os.path.exists(path):
        pytest.skip('dump real ausente: %s' % path)
    t = SupremaTable()
    frames = []
    with open(path, encoding='utf-8') as fh:
        for line in fh:
            try:
                m = json.loads(line)
            except Exception:
                continue
            t.feed_json(m.get('msg') or {})
            mtt = t.mtt or {}
            pl, pp = mtt.get('players_left'), mtt.get('places_paid')
            if not (isinstance(pl, int) and isinstance(pp, int) and pp > 0):
                continue
            dist = pl - pp
            if 0 <= dist <= sis.bubble_window(pp) and t.legal_actions():
                st, hero = t.to_table_state()
                if st is None:
                    continue
                stk = (st['seats'].get('hero') or {}).get('stack_bb')
                frames.append(dict(pl=pl, pp=pp, dist=dist, avg=mtt.get('avg_stack'),
                                   bb=t.bb(), pos=st['positions'].get('hero'), hero=list(hero),
                                   stack_bb=stk, rec_state=st,
                                   # snapshot imutável do que o detector vê:
                                   mtt=dict(mtt), hero_coins=t.players.get(t.hero_seat, {}).get('coins')))
                if len(frames) >= max_frames:
                    break
    return frames


def test_real_dump_detects_bubble():
    """Em TODO frame de decisão na zona de bolha do dump real, o detector diz icm/bubble."""
    frames = _replay_bubble_frames(DUMP_C0)
    assert frames, 'nenhum frame de bolha reconstruído do dump real'
    seen_dist = set()
    for f in frames:
        avg_bb = (f['avg'] / f['bb']) if (f['avg'] and f['bb']) else None
        r = sis.classify_stage(f['pl'], f['pp'], hero_stack_bb=f['stack_bb'],
                               avg_stack_bb=avg_bb)
        assert r['mode'] == 'icm' and r['stage'] == 'bubble', (f['pl'], f['pp'], r)
        seen_dist.add(f['dist'])
    # o dump real cobre a bolha até a captura 28/25=3 mencionada pelo Eduardo.
    assert 3 in seen_dist, seen_dist


def test_real_dump_end_to_end_tightens_a_shove():
    """END-TO-END em dump REAL (PKO): com a auto-detecção (icm/bubble -> pko_icm), ALGUM
    spot que o DEFAULT atual (chip_ev/mid -> pko) jogava COMMITADO (all_in/call) passa a
    FOLD. Prova que o Henrique para de stackar marginal na bolha."""
    from suprema_state import advise_from_suprema
    adv = _load_advisor()
    frames = _replay_bubble_frames(DUMP_C0)
    assert frames
    flips = []
    # re-replay para ter o objeto table vivo em cada frame (precisamos dele p/ decide_for_table
    # e p/ advise_from_suprema). Repetimos a reconstrução guardando o table em cada decisão.
    t = SupremaTable()
    seen = 0
    with open(DUMP_C0, encoding='utf-8') as fh:
        for line in fh:
            try:
                m = json.loads(line)
            except Exception:
                continue
            t.feed_json(m.get('msg') or {})
            mtt = t.mtt or {}
            pl, pp = mtt.get('players_left'), mtt.get('places_paid')
            if not (isinstance(pl, int) and isinstance(pp, int) and pp > 0):
                continue
            if not (0 <= pl - pp <= sis.bubble_window(pp) and t.legal_actions()):
                continue
            st, hero = t.to_table_state()
            if st is None:
                continue
            seen += 1
            old = advise_from_suprema(t, adv, mode='chip_ev', stage='mid')   # comportamento ANTIGO
            em, es, info = sis.decide_for_table(t, mode='chip_ev', stage='mid')
            new = advise_from_suprema(t, adv, mode=em, stage=es)             # com AUTO
            # a auto SEMPRE aplica na bolha:
            assert info.get('applied') and es == 'bubble', info
            if old.get('recommended') in ('all_in', 'call', 'three_bet') and new.get('recommended') == 'fold':
                flips.append((st['positions'].get('hero'), list(hero),
                              round(st['seats']['hero']['stack_bb'], 1),
                              old.get('recommended'), new.get('recommended')))
    assert seen > 0
    assert flips, 'esperava ao menos 1 spot que deixa de commitar na bolha; nenhum encontrado'


# ------------------------------------------------------------- fiação: override e kill-switch
class _FakeTable:
    def __init__(self, mtt, hero_coins, bb):
        self.mtt = mtt
        self.hero_seat = 1
        self.players = {1: {'coins': hero_coins}}
        self._bb = bb

    def bb(self):
        return self._bb


def test_decide_for_table_auto_applies_on_default(monkeypatch):
    monkeypatch.delenv(sis.ENV_DISABLE, raising=False)
    t = _FakeTable({'players_left': 28, 'places_paid': 25, 'avg_stack': 296857}, 180000, 8000)
    em, es, info = sis.decide_for_table(t, mode='chip_ev', stage='mid')
    assert (em, es) == ('icm', 'bubble'), info
    assert info['applied'] and info['pressure']['cls'] == sis.P_VULNERABLE  # 22.5bb vs 37bb avg


def test_decide_for_table_respects_manual_override():
    t = _FakeTable({'players_left': 28, 'places_paid': 25, 'avg_stack': 296857}, 180000, 8000)
    em, es, info = sis.decide_for_table(t, mode='pko', stage='early')
    assert (em, es) == ('pko', 'early') and not info['applied']
    assert info['reason'] == 'OVERRIDE_MANUAL'


def test_decide_for_table_killswitch(monkeypatch):
    monkeypatch.setenv(sis.ENV_DISABLE, '0')
    t = _FakeTable({'players_left': 28, 'places_paid': 25, 'avg_stack': 296857}, 180000, 8000)
    em, es, info = sis.decide_for_table(t, mode='chip_ev', stage='mid')
    assert (em, es) == ('chip_ev', 'mid') and not info['applied']


def test_decide_for_table_far_keeps_chip_ev(monkeypatch):
    monkeypatch.delenv(sis.ENV_DISABLE, raising=False)
    t = _FakeTable({'players_left': 200, 'places_paid': 25, 'players_total': 220,
                    'avg_stack': 296857}, 180000, 8000)
    em, es, info = sis.decide_for_table(t, mode='chip_ev', stage='mid')
    # longe + field grande -> classifica chip_ev/mid (aplica, mas mantém chip_ev).
    assert (em, es) == ('chip_ev', 'mid'), info
