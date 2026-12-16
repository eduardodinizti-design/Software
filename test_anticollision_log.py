# -*- coding: utf-8 -*-
"""F12 — testes do CAMPO de log anti-colisão (anticollision_log) + a passagem no shadow_mode.

Prova que:
  (1) o campo é montado SÓ da sombra já pendurada no advice (tag_plan_shadow nvt + duo_avoid_shadow);
  (2) "na mesa" × "na mão" sai do `seats` do estado; sem seats -> in_hand None (não chuta);
  (3) o alias de time/parceiro casa via tag_plan.canonical (nvt/time/time_nvt/parceiro), sem F9;
  (4) make_record é PURAMENTE aditivo: o `verdict` é IDÊNTICO com e sem o campo, e sem parceiro o
      registro fica byte-idêntico (campo omitido).

Rodar:  python -I -m pytest test_anticollision_log.py -q
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import anticollision_log as AC
import shadow_mode


# ----------------------------------------------------------- helper puro
def _advice_tag(seat, tag):
    return {'status': 'ADVICE', 'recommended': 'raise',
            'tag_plan_shadow': {'seats': {seat: {'uid': 'U%s' % seat, 'tag': tag}},
                                'suggestions': {}, 'validated': False}}


def test_sem_parceiro_retorna_none():
    adv = {'status': 'ADVICE', 'recommended': 'raise'}
    assert AC.anticollision_field(adv, hero_action='raise') is None
    # vilão com tag NÃO-time não conta
    adv2 = _advice_tag('seat3', 'bote')
    assert AC.anticollision_field(adv2, hero_action='raise') is None


def test_tag_nvt_na_mesa_e_na_mao():
    adv = _advice_tag('seat3', 'nvt')
    seats = {'hero': {'occupied': True}, 'seat3': {'occupied': True}}
    f = AC.anticollision_field(adv, hero_action='raise', seats=seats)
    assert f['red_at_table'] is True
    assert f['red_in_hand'] is True
    assert f['hero_action'] == 'raise'
    assert f['sources'] == ['tag']
    assert f['partners'][0]['seat'] == 'seat3' and f['partners'][0]['tag'] == 'amigo'


def test_aliases_de_time_casam_sem_f9():
    # apelidos pré-F9 do canônico de time/parceiro
    for alias in ('nvt', 'time', 'time_nvt', 'parceiro', 'TIME'):
        adv = _advice_tag('seat2', alias)
        f = AC.anticollision_field(adv, hero_action='fold', seats={'seat2': {'occupied': True}})
        assert f is not None and f['red_at_table'] is True, alias


def test_sem_seats_in_hand_desconhecido():
    adv = _advice_tag('seat4', 'nvt')
    f = AC.anticollision_field(adv, hero_action='call')  # seats=None
    assert f['red_at_table'] is True
    assert f['red_in_hand'] is None            # honesto: não sabemos se está na mão


def test_na_mesa_mas_nao_na_mao():
    adv = _advice_tag('seat5', 'nvt')
    # seat5 presente mas NÃO ativo na mão
    seats = {'hero': {'occupied': True}, 'seat5': {'occupied': False}}
    f = AC.anticollision_field(adv, hero_action='raise', seats=seats)
    assert f['red_at_table'] is True
    assert f['red_in_hand'] is False


def test_fonte_duo_avoid():
    adv = {'status': 'ADVICE', 'recommended': 'fold',
           'duo_avoid_shadow': {'partners': [{'seat': 'seat1', 'uid': 'U_P'}], 'validated': False}}
    f = AC.anticollision_field(adv, hero_action='fold', seats={'seat1': {'occupied': True}})
    assert f['sources'] == ['duo']
    assert f['partners'][0]['source'] == 'duo' and f['partners'][0]['in_hand'] is True


def test_duo_tem_precedencia_de_rotulo_no_mesmo_assento():
    adv = _advice_tag('seat3', 'nvt')
    adv['duo_avoid_shadow'] = {'partners': [{'seat': 'seat3', 'uid': 'U3'}], 'validated': False}
    f = AC.anticollision_field(adv, hero_action='raise', seats={'seat3': {'occupied': True}})
    # dedup por assento: duo vence
    assert len(f['partners']) == 1
    assert f['partners'][0]['source'] == 'duo'


# ----------------------------------------------- invariância do make_record
def test_make_record_verdict_identico_com_e_sem_campo():
    base = dict(frame='H1', table='r', hero_cards=['Ah', 'Kh'], position='BTN',
                stack_bb=40.0, to_call_bb=2.0, spot='RFI', node_id='n',
                validated=True, gto_status='ADVICE', gto_recommended='raise',
                bot_action='raise', authority='VALIDATED', result_state='EXECUTED',
                ts='2026-12-16T00:00:00+00:00')
    r_sem = shadow_mode.make_record(**base)
    r_com = shadow_mode.make_record(**base,
                                    anticollision=dict(red_at_table=True, red_in_hand=True,
                                                       hero_action='raise', partners=[], sources=['tag']))
    # verdict IDÊNTICO: o campo não entra em classify_decision
    assert r_sem['verdict'] == r_com['verdict']
    # sem parceiro -> chave ausente (byte-idêntico ao formato anterior)
    assert 'anticollision' not in r_sem
    # com parceiro -> chave presente, decisão intacta
    assert r_com['anticollision']['red_in_hand'] is True
    assert r_com['bot_action'] == 'raise' and r_com['gto_recommended'] == 'raise'
    # removendo a chave nova, os dois registros são idênticos (prova aditiva pura)
    r_com2 = dict(r_com)
    del r_com2['anticollision']
    assert r_com2 == r_sem


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith('test_') and callable(fn):
            fn()
            print('[OK]', name)
    print('[selftest] test_anticollision_log OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
