# -*- coding: utf-8 -*-
"""Teste do SEAM anti-colisão DUO EM SOMBRA em assistir_suprema.make_on_state.

Prova, OFFLINE (sem Frida/rede/clique):
  (1) advice_hook=None -> comportamento IDÊNTICO ao anterior: NENHUM 'duo_avoid_shadow' no
      advice e 'recommended' intacto (o default do parâmetro é backward-compatible);
  (2) com PARCEIRO detectado na mesa (a outra conta do operador na MESMA room) -> o hook
      pendura advice['duo_avoid_shadow'] E 'recommended'/plano permanecem INALTERADOS.

O hook do teste é IDÊNTICO ao de produção (suprema_agente._make_advice_hook): mesmos módulos
duo_partner + duo_avoid, mesma sequência publish_identity -> stale_prune/read_registry ->
partner_hero_uids -> detect_partners_at_table -> attach_avoid_shadow. A ÚNICA diferença é o
`path` do registry (temp, p/ não tocar logs/duo_partners.json real).

Rodar:  python -I test_anticolisao_wiring.py
"""
from __future__ import annotations

import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import assistir_suprema
import duo_partner
import duo_avoid


# ---- Dublê de SupremaTable (só a interface que o seam/hook tocam) --------------------------
class FakeTable:
    def __init__(self, state, *, hero_uid=None, seat_map=None,
                 preflop_aggressor_seat=None, hero_seat=None):
        self._state = state
        self.hero_uid = hero_uid
        self._seat_map = dict(seat_map or {})
        self.preflop_aggressor_seat = preflop_aggressor_seat
        self.hero_seat = hero_seat

    def legal_actions(self):
        return list(self._state.get('legal_actions') or [])

    def to_table_state(self):
        return self._state, 'AhKh'          # (state, hero_cards/reason)

    def seat_to_id(self):
        return dict(self._seat_map)


def _base_state():
    return {
        'hand_id': 'H1',
        'board': [],
        'positions': {'hero': 'BTN'},
        'legal_actions': ['fold', 'call', 'raise'],
        'to_call': {'to_call_bb': 2.0},
    }


# A decisão real (advise_from_suprema/plan_action) é pesada e NÃO é o alvo deste teste: o seam
# só precisa de um (state, advice, plan). Fixamos um advice conhecido p/ provar que 'recommended'
# não muda. attach_avoid_shadow exige status='ADVICE'.
_FIXED_ADVICE = {'status': 'ADVICE', 'recommended': 'raise', 'spot': 'RFI', 'caveats': ['X']}
_FIXED_PLAN = {'action': 'raise', 'chips': 1000}


def _install_stubs():
    """Isola o seam: decide_and_plan devolve o advice fixo; o auto-estágio ICM vira no-op."""
    def _fake_decide_and_plan(table, advisor, **kw):
        # devolve uma CÓPIA FRESCA por chamada (cada cenário parte de um advice limpo)
        return table._state, dict(_FIXED_ADVICE, caveats=list(_FIXED_ADVICE['caveats'])), dict(_FIXED_PLAN)
    assistir_suprema.decide_and_plan = _fake_decide_and_plan
    import suprema_icm_stage
    suprema_icm_stage.decide_for_table = lambda table, mode, stage: (mode, stage, {})


@pytest.fixture(autouse=True)
def _stubs_for_pytest():
    # O main() instala os stubs MANUALMENTE; a coleção do pytest NÃO chama main(), então sem esta
    # fixture o decide_and_plan REAL roda e o teste não vê o advice fixo (via fiação, Camille 15/12).
    # Test-harness only: zero impacto no exe; usa o _install_stubs já existente.
    _install_stubs()


def _make_prod_like_hook(room, pid, path):
    """Réplica EXATA do hook de produção (suprema_agente._make_advice_hook), só com `path` temp."""
    def _hook(table, state, advice):
        hero_uid = getattr(table, 'hero_uid', None)
        if hero_uid is None:
            return
        duo_partner.publish_identity(hero_uid, room, pid=pid, path=path)
        registry = duo_partner.stale_prune(duo_partner.read_registry(path))
        partner_uids = duo_partner.partner_hero_uids(registry, pid)
        partners = duo_partner.detect_partners_at_table(
            table.seat_to_id(), hero_uid, partner_uids, my_room=room, registry=registry)
        if not partners:
            return
        hero_was_first_aggressor = bool(
            getattr(table, 'preflop_aggressor_seat', None) is not None
            and getattr(table, 'preflop_aggressor_seat', None) == getattr(table, 'hero_seat', None))
        to_call = None
        if isinstance(state, dict):
            to_call = (state.get('to_call') or {}).get('to_call_bb')
        duo_avoid.attach_avoid_shadow(advice, partners_in_hand=partners,
                                      hero_was_first_aggressor=hero_was_first_aggressor,
                                      to_call=to_call)
    return _hook


def _run_once(table, advice_hook):
    """Roda make_on_state 1x sobre `table` e devolve o advice que o emit RECEBEU (pós-hook)."""
    captured = {}

    def _emit(state, advice, plan, hero):
        captured['advice'] = advice
        captured['plan'] = plan

    on_state = assistir_suprema.make_on_state(advisor=None, emit=_emit, advice_hook=advice_hook)
    on_state(table)
    return captured


def test_hook_none_is_backward_compatible():
    """Sem hook (default None): advice INTACTO, sem 'duo_avoid_shadow'."""
    table = FakeTable(_base_state(), hero_uid='U_HERO',
                      seat_map={'hero': 'U_HERO', 'seat3': 'U_PARTNER'})
    cap = _run_once(table, advice_hook=None)
    adv = cap['advice']
    assert 'duo_avoid_shadow' not in adv, adv
    assert adv['recommended'] == 'raise', adv
    assert adv['caveats'] == ['X'], adv
    assert cap['plan']['action'] == 'raise', cap['plan']
    print('[OK] hook=None -> advice intacto, sem duo_avoid_shadow')


def test_partner_detected_attaches_shadow_without_changing_recommended():
    """Com parceiro na mesa: 'duo_avoid_shadow' presente; 'recommended'/plano INALTERADOS."""
    d = tempfile.mkdtemp(prefix='anticol_')
    path = os.path.join(d, 'duo_partners.json')
    my_pid, partner_pid, room = 111, 222, 'ROOM_A'
    # A OUTRA conta já publicou que está na MESMA room (ROOM_A), com uid U_PARTNER.
    duo_partner.publish_identity('U_PARTNER', room, pid=partner_pid, path=path)

    table = FakeTable(_base_state(), hero_uid='U_HERO',
                      seat_map={'hero': 'U_HERO', 'seat3': 'U_PARTNER'})
    hook = _make_prod_like_hook(room, my_pid, path)
    cap = _run_once(table, advice_hook=hook)
    adv = cap['advice']

    assert 'duo_avoid_shadow' in adv, adv
    sh = adv['duo_avoid_shadow']
    assert sh.get('validated') is False, sh
    assert [p['seat'] for p in sh.get('partners', [])] == ['seat3'], sh
    # SHADOW PURO: recommended e plano NÃO mudam.
    assert adv['recommended'] == 'raise', adv
    assert cap['plan']['action'] == 'raise', cap['plan']
    # a sombra só ACRESCENTA o caveat informativo (preserva os existentes)
    assert adv['caveats'] == ['X', 'DUO_AVOID_SHADOW'], adv
    print('[OK] parceiro detectado -> duo_avoid_shadow presente (sombra=%s), recommended INALTERADO'
          % sh.get('would_recommend'))


def test_no_partner_no_shadow():
    """Herói sozinho (nenhuma outra conta na room): hook é no-op, advice intacto."""
    d = tempfile.mkdtemp(prefix='anticol_')
    path = os.path.join(d, 'duo_partners.json')
    table = FakeTable(_base_state(), hero_uid='U_HERO',
                      seat_map={'hero': 'U_HERO', 'seat3': 'U_VILLAIN'})   # vilão, não parceiro
    hook = _make_prod_like_hook(room='ROOM_A', pid=111, path=path)
    cap = _run_once(table, advice_hook=hook)
    assert 'duo_avoid_shadow' not in cap['advice'], cap['advice']
    assert cap['advice']['recommended'] == 'raise', cap['advice']
    print('[OK] sem parceiro -> no-op, advice intacto')


def main():
    _install_stubs()
    test_hook_none_is_backward_compatible()
    test_partner_detected_attaches_shadow_without_changing_recommended()
    test_no_partner_no_shadow()
    print('[selftest] test_anticolisao_wiring OK')
    return 0


if __name__ == '__main__':
    sys.exit(main())
