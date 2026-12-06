"""villain_stats SHADOW no PÓS-FLOP (P1 follow-up (b)): liga a ponte uid->exploit_db ao advise_postflop
de forma ADITIVA e em SHADOW. Prova OFFLINE (sem tela, sem clique, sem DB real):

  • seat_to_id a partir dos uid do entry (PPPoker) e do SupremaTable, no esquema de chaves do state;
  • hud_from_seats produz o shape {stats, confidence:'high', _age:0} que o advisor consome;
  • INVARIANTE: em SHADOW/OFF a decisão VIVA é IDÊNTICA à sem-stats (shadow não altera nada);
  • o DELTA é logado SÓ quando as duas decisões diferem; cobertura de uid é reportada;
  • ARMED passa o stat de verdade pro vivo.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)

import field_live
import protobuf_state as PB
import villain_stats_shadow as VSS
from ppp_cards import encode_card as E

_SB = 50
_BB = 2 * _SB


def _mode(monkeypatch, value):
    if value is None:
        monkeypatch.delenv('NVT_VILLAIN_STATS', raising=False)
    else:
        monkeypatch.setenv('NVT_VILLAIN_STATS', value)
    VSS.reset()


# ----------------------------------------------------------------- seat_to_id
def _pl(seat, *, act=2, cards=None, bet=0, stack_bb=80.0, uid=None):
    return dict(seat=seat, uid=(uid if uid is not None else 1000 + seat), name='p%d' % seat,
                stack=int(stack_bb * _BB), bet=int(bet * _BB),
                cards=(cards or []), sit=0, act=act, hascard=1)


def _hu_entry(hero_act, board, hero, *, v_uid=777, hero_uid=111):
    # HU: hero=SB (dealer=hero). vilão=seat0, hero=seat1.
    return dict(ts=0, room='r',
                table=dict(dealer=1, sbseat=1, bbseat=0, sb=_SB, minraise=_BB, maxraise=100 * _BB,
                           stage=2, board=[E(c) for c in board], tocall=0, pot=int(6.0 * _BB)),
                players=[_pl(0, act=2, uid=v_uid),
                         _pl(1, act=hero_act, cards=[E(hero[0]), E(hero[1])], uid=hero_uid)])


def test_seat_to_id_from_entry_mapeia_hero_e_vilao():
    e = _hu_entry(7, ['Kh', '7s', '2d'], ['7h', '7c'], v_uid=777, hero_uid=111)
    s2i = PB.seat_to_id_from_entry(e)
    assert s2i == {'hero': 111, 'seat0': 777}


def test_seat_to_id_from_entry_ignora_sem_uid():
    e = _hu_entry(7, ['Kh', '7s', '2d'], ['7h', '7c'])
    e['players'][0]['uid'] = None
    s2i = PB.seat_to_id_from_entry(e)
    assert 'seat0' not in s2i and s2i.get('hero') == 111


# ----------------------------------------------------- hud_from_seats shape/gate
def test_hud_from_seats_shape_que_o_advisor_consome():
    db = {'777': {'stats': {'vpip': 70, 'pfr': 5}, 'hands': 400, 'category': 'fish', 'tags': ['station']}}
    hud = field_live.hud_from_seats({'hero': 111, 'seat0': 777}, db)
    assert set(hud) == {'seat0'}                      # hero uid 111 não está na DB
    assert hud['seat0']['confidence'] == 'high' and hud['seat0']['_age'] == 0
    assert hud['seat0']['stats'] == {'vpip': 70, 'pfr': 5}


def test_hud_from_seats_amostra_pequena_omite():
    db = {'777': {'stats': {'vpip': 70}, 'hands': 5}}   # < MIN_HANDS
    assert field_live.hud_from_seats({'seat0': 777}, db) == {}


# -------------------------------------------------- pick_villain_seat (modelo)
def _state(positions, seats=None, aggressor=None, street='FLOP'):
    return dict(positions=positions, seats=(seats or {}), aggressor=aggressor,
                street=street, to_call={'to_call_bb': 0.0}, pot={'pot_bb': 6.0})


def test_pick_villain_heads_up_unico_vilao():
    st = _state({'hero': 'SB', 'seat0': 'BB'})
    assert VSS.pick_villain_seat(st) == 'seat0'


def test_pick_villain_multiway_sem_agressor_e_none():
    st = _state({'hero': 'BTN', 'seat0': 'SB', 'seat1': 'BB'})
    assert VSS.pick_villain_seat(st) is None


def test_pick_villain_agressor_vilao_conhecido():
    st = _state({'hero': 'BTN', 'seat0': 'SB', 'seat1': 'BB'}, aggressor='BB')
    assert VSS.pick_villain_seat(st) == 'seat1'


def test_pick_villain_agressor_hero_cai_no_hu():
    st = _state({'hero': 'SB', 'seat0': 'BB'}, aggressor='hero')
    assert VSS.pick_villain_seat(st) == 'seat0'         # agressor=hero -> usa o HU fallback


# --------------------------------------------- INVARIANTE: shadow não altera o vivo
def _advise_fn_factory(seen):
    """advise_fn que registra se recebeu villain_stats e devolve advice diferente c/ stats."""
    def fn(vstats):
        seen.append(vstats)
        if vstats:
            return dict(status='ADVICE', recommended='bet', phase='postflop',
                        sizing={'fraction': 2 / 3, 'size_bb': 4.0}, made='top_pair')
        return dict(status='ADVICE', recommended='bet', phase='postflop',
                    sizing={'fraction': 0.5, 'size_bb': 3.0}, made='top_pair')
    return fn


_DB = {'777': {'stats': {'vpip': 72, 'pfr': 4, 'folds_to_cbet': 10}, 'hands': 500,
               'category': 'fish', 'tags': ['station']}}


def test_shadow_decisao_viva_identica_a_sem_stats(monkeypatch, tmp_path):
    _mode(monkeypatch, 'shadow')
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(tmp_path / 'log.jsonl'))
    seen = []
    st = _state({'hero': 'SB', 'seat0': 'BB'}, seats={'hero': {'occupied': True}, 'seat0': {'occupied': True}})
    adv, cov = VSS.apply(site='t', table_key='k', state=st, hero=['Ah', 'Kd'], board=['Ah', '7s', '2d'],
                         seat_to_id={'hero': 111, 'seat0': 777}, db=_DB, advise_fn=_advise_fn_factory(seen))
    # VIVO = sem stats (1ª chamada com None); a 2ª (com stats) é só a sombra.
    assert adv['recommended'] == 'bet' and adv['sizing']['fraction'] == 0.5
    assert seen[0] is None                              # o vivo nunca recebe o stat em shadow
    assert any(s is not None for s in seen)             # a sombra rodou com o stat
    assert cov['matched'] == 1 and cov['villain_matched'] is True


def test_shadow_loga_delta_quando_difere(monkeypatch, tmp_path):
    _mode(monkeypatch, 'shadow')
    log = tmp_path / 'log.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    st = _state({'hero': 'SB', 'seat0': 'BB'})
    VSS.apply(site='t', table_key='k', state=st, hero=['Ah', 'Kd'], board=['Ah', '7s', '2d'],
              seat_to_id={'seat0': 777}, db=_DB, advise_fn=_advise_fn_factory([]))
    rows = [l for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
    kinds = {__import__('json').loads(l)['kind'] for l in rows}
    assert 'coverage' in kinds and 'delta' in kinds
    import json
    delta = next(json.loads(l) for l in rows if json.loads(l)['kind'] == 'delta')
    assert delta['without']['fraction'] == 0.5 and delta['with_stats']['fraction'] == 2 / 3
    assert delta['villain_uid'] == 777


def test_shadow_sem_delta_quando_igual(monkeypatch, tmp_path):
    _mode(monkeypatch, 'shadow')
    log = tmp_path / 'log.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    st = _state({'hero': 'SB', 'seat0': 'BB'})

    def same(vstats):                                   # decisão NÃO muda com stats
        return dict(status='ADVICE', recommended='check', phase='postflop', sizing={})
    VSS.apply(site='t', table_key='k', state=st, hero=['Ah', 'Kd'], board=['Ah', '7s', '2d'],
              seat_to_id={'seat0': 777}, db=_DB, advise_fn=same)
    import json
    rows = [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines() if l.strip()]
    assert any(r['kind'] == 'coverage' for r in rows)
    assert not any(r['kind'] == 'delta' for r in rows)  # iguais -> não loga delta


def test_off_nao_resolve_nem_loga(monkeypatch, tmp_path):
    _mode(monkeypatch, 'off')
    log = tmp_path / 'log.jsonl'
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(log))
    seen = []
    st = _state({'hero': 'SB', 'seat0': 'BB'})
    adv, cov = VSS.apply(site='t', table_key='k', state=st, hero=['Ah', 'Kd'], board=['Ah', '7s', '2d'],
                         seat_to_id={'seat0': 777}, db=_DB, advise_fn=_advise_fn_factory(seen))
    assert adv['sizing']['fraction'] == 0.5 and seen == [None] and cov is None
    assert not log.exists()


def test_armed_passa_o_stat_pro_vivo(monkeypatch, tmp_path):
    _mode(monkeypatch, 'armed')
    monkeypatch.setenv('NVT_VILLAIN_STATS_LOG', str(tmp_path / 'log.jsonl'))
    seen = []
    st = _state({'hero': 'SB', 'seat0': 'BB'})
    adv, cov = VSS.apply(site='t', table_key='k', state=st, hero=['Ah', 'Kd'], board=['Ah', '7s', '2d'],
                         seat_to_id={'seat0': 777}, db=_DB, advise_fn=_advise_fn_factory(seen))
    assert adv['sizing']['fraction'] == 2 / 3           # ARMED -> a decisão viva JÁ usa o stat
    assert seen[0] is not None
    assert cov['villain_matched'] is True


def test_mode_default_e_shadow(monkeypatch):
    monkeypatch.delenv('NVT_VILLAIN_STATS', raising=False)
    assert VSS.mode() == 'shadow'
    monkeypatch.setenv('NVT_VILLAIN_STATS', 'LIXO')
    assert VSS.mode() == 'shadow'                       # inválido -> shadow (seguro)


# --------------------------------------- end-to-end no protobuf (invariante viva)
def test_protobuf_shadow_nao_muda_a_decisao_viva(monkeypatch):
    """Com um DB sintético injetado (station no vilão), a decisão viva do advise_from_protobuf em
    SHADOW tem de ser IDÊNTICA à de OFF (invariante: shadow não altera nada)."""
    monkeypatch.setattr(VSS, 'load_db', lambda path=None: _DB)
    e = _hu_entry(7, ['Ah', '9h', '3d'], ['Ac', 'Qd'], v_uid=777)  # top pair, hero PFR

    _mode(monkeypatch, 'off')
    off = PB.advise_from_protobuf(e, object(), mode='chip_ev', stage='mid')
    _mode(monkeypatch, 'shadow')
    shadow = PB.advise_from_protobuf(e, object(), mode='chip_ev', stage='mid')

    assert off.get('recommended') == shadow.get('recommended')
    assert (off.get('sizing') or {}).get('size_bb') == (shadow.get('sizing') or {}).get('size_bb')


if __name__ == '__main__':
    import pytest
    raise SystemExit(pytest.main([__file__, '-q']))
