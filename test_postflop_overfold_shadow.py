# -*- coding: utf-8 -*-
"""Testes do pacote anti-over-fold (F10) — SHADOW. Cobrem o no OF-1, os carve-outs
de seguranca (underpair/river/3bet/multiway/raise/passivo), a pureza de sombra
(nunca toca recommended) e o MDF."""
import postflop_overfold_shadow as pkg


def _base(**over):
    kw = dict(recommended='fold', made='second_pair', pot_odds=0.27, street='FLOP',
              n_opp=1, facing=True, villain_line=None, pot_type='single_raised',
              villain_passive=None)
    kw.update(over)
    return kw


def test_fires_on_canonical_node():
    assert pkg.would_defend(**_base()) is True
    assert pkg.would_defend(**_base(made='third_pair')) is True
    assert pkg.would_defend(**_base(made='low_pair', street='TURN')) is True


def test_carveout_underpair_never_fires():
    # protege o call-off -50k (H2N #61)
    assert pkg.would_defend(**_base(made='underpair')) is False


def test_carveout_river_multiway_3bet_raise_passive():
    assert pkg.would_defend(**_base(street='RIVER')) is False
    assert pkg.would_defend(**_base(n_opp=2)) is False
    assert pkg.would_defend(**_base(pot_type='three_bet')) is False
    assert pkg.would_defend(**_base(villain_line='check_raise')) is False
    assert pkg.would_defend(**_base(villain_passive=True)) is False


def test_only_on_fold_and_payable_price():
    assert pkg.would_defend(**_base(recommended='call')) is False
    assert pkg.would_defend(**_base(pot_odds=0.50)) is False     # overbet: fica fold
    assert pkg.would_defend(**_base(pot_odds=0.0)) is False
    assert pkg.would_defend(**_base(facing=False)) is False      # lider nunca folda aqui


def test_shadow_is_pure_never_touches_recommended():
    adv = {'recommended': 'fold', 'made': 'second_pair', 'pot_odds': 0.27, 'caveats': ['X']}
    out = pkg.attach_overfold_shadow(adv, street='FLOP', n_opp=1, facing=True,
                                     villain_line=None)
    assert out['recommended'] == 'fold'          # INVARIANCIA: nao arma
    assert out['overfold_shadow']['would'] == 'call'
    assert 'OVERFOLD_DEFENSE_SHADOW' in out['caveats']


def test_shadow_absent_when_node_not_matched():
    adv = {'recommended': 'fold', 'made': 'underpair', 'pot_odds': 0.27, 'caveats': []}
    out = pkg.attach_overfold_shadow(adv, street='FLOP', n_opp=1, facing=True,
                                     villain_line=None)
    assert 'overfold_shadow' not in out
    assert 'OVERFOLD_DEFENSE_SHADOW' not in out['caveats']


def test_mdf_in_defensible_band():
    # no tamanho do no (pot_odds ~0.206..0.284) o MDF teorico fica ~62%..74%
    assert 0.60 <= pkg.mdf(0.284) <= 0.78
    assert 0.60 <= pkg.mdf(0.206) <= 0.80
    assert pkg.mdf(0.5) is None


# ---- Passo 2: gate de textura (OPCIONAL, default OFF) ----

def test_texture_gate_default_off_preserves_p1():
    # sem texture_gate, board broadway-denso ainda dispara (p1 intacto)
    assert pkg.would_defend(**_base(made='second_pair')) is True
    assert pkg.would_defend(**_base(made='second_pair',
                                    texture_gate=True, board=['As', 'Ks', 'Qd'])) is False


def test_board_favors_aggressor_broadway_dense():
    # os 2 boards broadway dos desacordos enumerados
    assert pkg.board_favors_aggressor(['As', 'Ks', 'Qd'], 'second_pair') is True
    assert pkg.board_favors_aggressor(['Kh', 'Qd', 'Tc'], 'second_pair') is True
    # board baixo/desconexo NAO favorece o agressor -> mantem o call
    assert pkg.board_favors_aggressor(['8s', '6c', '2c'], 'second_pair') is False


def test_board_favors_aggressor_low_pair_coordinated_high():
    # Kc5h3s4c: low_pair, straightish>=3, topo alto -> esmaga
    assert pkg.board_favors_aggressor(['Kc', '5h', '3s', '4c'], 'low_pair') is True


def test_texture_gate_keeps_call_on_bluffcatchable_board():
    # board baixo: o gate NAO exclui -> segue call
    assert pkg.would_defend(**_base(made='second_pair', texture_gate=True,
                                    board=['8s', '6c', '2c'])) is True
