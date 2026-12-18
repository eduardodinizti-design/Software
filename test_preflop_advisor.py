"""PreflopAdvisor: stack bucketing, context lookup, out-of-range, abstention.

Uses a tiny synthetic pack so it runs without the reference file; the real pack
is consulted live, not committed."""
import unittest

from preflop_study import RANKS, Blocked
from preflop_advisor import (PreflopAdvisor, infer_live_spot, infer_spread,
                             _icm_risk_premium, scale_bounty_bb)

HANDS = [r + r for r in RANKS] + [a + b + s for i, a in enumerate(RANKS) for b in RANKS[i + 1:] for s in ('s', 'o')]


def shove_pack(spot, yes_hands, hero, vs, stack, yes_action):
    """Pack com um nó de shove genérico (3bet_shove/open_shove => all_in;
    vs_open_shove => call), com `yes_action` para as mãos em `yes_hands`."""
    idx = set(yes_hands)
    yes = [1.0 if HANDS[k] in idx else 0.0 for k in range(169)]
    fold = [0.0 if HANDS[k] in idx else 1.0 for k in range(169)]
    node = dict(id=spot + '1', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=stack),
                spot=spot, hero=hero, vs=list(vs), validated=True, evUnit='bb',
                legalActions=['fold', yes_action], actions=[yes_action, 'fold'],
                freq={yes_action: yes, 'fold': fold}, ev={yes_action: [0.0] * 169, 'fold': [0.0] * 169},
                outOfRange=[], source='test')
    return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=[node])


def pack_with_3bet_shove(shove_hands, hero='BTN', vs=('CO',), stack=15, extra_nodes=()):
    """Pack com `3bet_shove` (range do re-shove do vilão) e nada de vs_3bet."""
    p = shove_pack('3bet_shove', shove_hands, hero, vs, stack, 'all_in')
    p['nodes'] += list(extra_nodes)
    return p


def pack_with_node(out_of_range=()):
    idx_aa = HANDS.index('AA')
    freq = {'raise': [1.0 if k == idx_aa else 0.0 for k in range(169)],
            'fold': [0.0 if k == idx_aa else 1.0 for k in range(169)]}
    ev = {'raise': [2.0 if k == idx_aa else 0.0 for k in range(169)], 'fold': [0.0] * 169}
    node = dict(id='n1', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=25),
                spot='open_raise', hero='BTN', vs=[], validated=True, evUnit='bb',
                legalActions=['fold', 'raise'], actions=['raise', 'fold'], freq=freq, ev=ev,
                outOfRange=list(out_of_range), source='test')
    return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=[node])


class ScaleBountyTests(unittest.TestCase):
    """Escala do bounty_bb pelo bounty do vilão (caça mais larga no alvo acumulado)."""

    def test_villain_accumulated_scales_up(self):
        bb, cav = scale_bounty_bb(8.0, {'bot_right': 270, 'hero': 135, 'left_up': 135},
                                  'CO', {'bot_right': 'CO', 'hero': 'BTN', 'left_up': 'HJ'})
        self.assertEqual(bb, 16.0)                 # 270/135 = 2x -> 16bb
        self.assertIn('x2.00', cav)

    def test_base_villain_no_scale(self):
        bb, cav = scale_bounty_bb(8.0, {'bot_right': 135, 'hero': 135},
                                  'CO', {'bot_right': 'CO', 'hero': 'BTN'})
        self.assertEqual(bb, 8.0)                  # 135/135 = 1x

    def test_no_bounties_flat_base(self):
        bb, cav = scale_bounty_bb(8.0, {}, 'CO', {'bot_right': 'CO'})
        self.assertEqual((bb, cav), (8.0, 'BOUNTY_READ_NONE_FLAT_BASE'))

    def test_villain_unread_flat_base(self):
        bb, cav = scale_bounty_bb(8.0, {'hero': 135}, 'CO', {'hero': 'BTN'})
        self.assertEqual((bb, cav), (8.0, 'BOUNTY_VILLAIN_UNREAD_FLAT_BASE'))

    def test_no_base_bb_passthrough(self):
        self.assertEqual(scale_bounty_bb(None, {'hero': 135}, 'CO', {}), (None, None))


class CallOffTests(unittest.TestCase):
    """Síntese do call-off do abridor vs re-shove quando falta o nó vs_3bet curto."""

    def test_calloff_folds_vs_narrow_shove_bad_odds(self):
        a = PreflopAdvisor(pack_with_3bet_shove(['AA'], hero='BTN', vs=('CO',), stack=15))
        # A7o enfrenta re-shove do BTN que só shova AA; pot odds ruins -> fold
        r = a.advise_call_off(hero_cards=['Ah', '7d'], hero_position='CO',
                              villain_position='BTN', stack_bb=15, to_call_bb=12, pot_bb=18)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['recommended'], 'fold')
        self.assertLess(r['equity'], r['required_equity'])
        self.assertIn('CALLOFF_SYNTH_VS_3BET_SHOVE', r['caveats'])
        self.assertFalse(r['execution_allowed'])

    def test_calloff_calls_vs_wide_shove_good_odds(self):
        wide = list(HANDS)                                   # vilão shova qualquer duas
        a = PreflopAdvisor(pack_with_3bet_shove(wide, hero='BTN', vs=('CO',), stack=15))
        r = a.advise_call_off(hero_cards=['Ah', '7d'], hero_position='CO',
                              villain_position='BTN', stack_bb=15, to_call_bb=2, pot_bb=20)
        self.assertEqual(r['recommended'], 'call')
        self.assertGreaterEqual(r['equity'], r['required_equity'])

    def test_equity_is_cached_but_potodds_recomputed(self):
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        r1 = a.advise_call_off(hero_cards=['Ah', '7d'], hero_position='CO',
                               villain_position='BTN', stack_bb=15, to_call_bb=6, pot_bb=11)
        self.assertEqual(len(a._equity_cache), 1)              # cacheou a equity bruta
        # mesma mão/nó, pot odds DIFERENTES -> equity igual (cache), decisão recalculada
        r2 = a.advise_call_off(hero_cards=['Ah', '7d'], hero_position='CO',
                               villain_position='BTN', stack_bb=15, to_call_bb=10, pot_bb=11)
        self.assertEqual(r1['equity'], r2['equity'])           # equity reusada
        self.assertNotEqual(r1['required_equity'], r2['required_equity'])  # pot odds novas
        self.assertEqual(len(a._equity_cache), 1)              # não recomputou

    def test_bounty_overlay_widens_calloff_when_covering(self):
        # PKO: 85o enfrenta shove largo que o hero COBRE (15bb vs 7 a pagar). Sem bounty,
        # pot odds > equity -> fold; com o bounty como POTE EXTRA a exigência cai e vira
        # call (caça do bounty). A equity não muda, só a exigência.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        base = dict(hero_cards=['8d', '5c'], hero_position='CO', villain_position='BTN',
                    stack_bb=15, to_call_bb=7, pot_bb=8)
        no = a.advise_call_off(mode='pko', **base)
        self.assertEqual(no['recommended'], 'fold')
        self.assertEqual(no['bounty_bb'], 0)
        yes = a.advise_call_off(mode='pko', bounty_bb=10, **base)
        self.assertEqual(yes['recommended'], 'call')
        self.assertLess(yes['required_equity_effective'], yes['required_equity'])
        self.assertEqual(yes['bounty_bb'], 10)
        self.assertEqual(yes['equity'], no['equity'])
        self.assertTrue(any(c.startswith('PKO_BOUNTY_OVERLAY') for c in yes['caveats']))

    def test_bounty_ignored_when_hero_does_not_cover(self):
        # Hero NÃO cobre o shove (stack < a quantia a pagar) -> não elimina -> sem bounty.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        r = a.advise_call_off(mode='pko', bounty_bb=10, hero_cards=['8d', '5c'],
                              hero_position='CO', villain_position='BTN',
                              stack_bb=5, to_call_bb=7, pot_bb=8)
        self.assertEqual(r['bounty_bb'], 0)
        self.assertEqual(r['required_equity_effective'], r['required_equity'])

    def test_bounty_ignored_outside_pko(self):
        # Fora de PKO (chip EV/ICM puro) não há bounty a ganhar -> overlay não se aplica.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        r = a.advise_call_off(mode='chip_ev', bounty_bb=10, hero_cards=['8d', '5c'],
                              hero_position='CO', villain_position='BTN',
                              stack_bb=15, to_call_bb=7, pot_bb=8)
        self.assertEqual(r['bounty_bb'], 0)

    FISH = {'vpip': 45, 'pfr': 12, 'cbet': 40, 'foldcbet': 30, 'threebet': 2, 'fold3bet': 70, 'steal': 20, 'cr': 5}
    LAG = {'vpip': 30, 'pfr': 26, 'cbet': 70, 'foldcbet': 40, 'threebet': 11, 'fold3bet': 40, 'steal': 45, 'cr': 8}

    def test_calloff_exploit_by_villain_stats(self):
        # 9d7c borderline (eq≈req): sem HUD paga; vs FISH (shova valor) folda; vs LAG
        # (shova largo) paga mais largo.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        base = dict(hero_cards=['9d', '7c'], hero_position='CO', villain_position='BTN',
                    stack_bb=15, to_call_bb=7, pot_bb=8)
        self.assertEqual(a.advise_call_off(**base)['recommended'], 'call')
        self.assertEqual(a.advise_call_off(**base, villain_stats=self.FISH)['recommended'], 'fold')
        r = a.advise_call_off(**base, villain_stats=self.LAG)
        self.assertEqual(r['recommended'], 'call')
        self.assertIn('EXPLOIT_HUD_LAG', r['caveats'])

    def test_from_reading_applies_hud_exploit_to_calloff(self):
        # state['hud'] (anexado por advise_table) chega ao call-off: vilão BTN é FISH ->
        # folda o borderline que pagaria sem HUD.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        state = dict(positions={'hero': 'CO', 's2': 'BTN'},
                     seats={'hero': dict(stack_bb=15, occupied=True),
                            's2': dict(stack_bb=0, occupied=True)},
                     bets=[dict(seat='hero', bet_bb=2.0), dict(seat='s2', bet_bb=15.0)],
                     to_call=dict(to_call_bb=7.0), pot=dict(pot_bb=8.0),
                     hud={'s2': {'stats': self.FISH, 'confidence': 'high'}})
        r = a.advise_from_reading(state, ['9d', '7c'], mode='chip_ev')
        self.assertEqual(r['spot'], 'call_off_vs_3bet_shove')
        self.assertEqual(r['recommended'], 'fold')
        self.assertIn('EXPLOIT_HUD_FISH', r['caveats'])

    def test_partial_hud_read_not_used_for_exploit(self):
        # Leitura 'partial' (skin/escala não calibrado) NÃO alimenta o exploit -> decide
        # sem HUD (paga o borderline), nunca com stats possivelmente errados.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        state = dict(positions={'hero': 'CO', 's2': 'BTN'},
                     seats={'hero': dict(stack_bb=15, occupied=True),
                            's2': dict(stack_bb=0, occupied=True)},
                     bets=[dict(seat='hero', bet_bb=2.0), dict(seat='s2', bet_bb=15.0)],
                     to_call=dict(to_call_bb=7.0), pot=dict(pot_bb=8.0),
                     hud={'s2': {'stats': self.FISH, 'confidence': 'partial'}})
        r = a.advise_from_reading(state, ['9d', '7c'], mode='chip_ev')
        self.assertEqual(r['recommended'], 'call')              # sem exploit (partial ignorado)
        self.assertNotIn('EXPLOIT_HUD_FISH', r['caveats'])

    def test_calloff_abstains_without_shove_range(self):
        a = PreflopAdvisor(pack_with_3bet_shove(['AA'], hero='BTN', vs=('CO',), stack=15))
        r = a.advise_call_off(hero_cards=['Ah', '7d'], hero_position='UTG',
                              villain_position='LJ', stack_bb=15, to_call_bb=12, pot_bb=18)
        self.assertEqual(r['status'], 'ABSTAIN')
        self.assertEqual(r['reason'], 'NO_SHOVE_RANGE_FOR_CONTEXT')

    def test_calloff_abstains_without_pot_odds(self):
        a = PreflopAdvisor(pack_with_3bet_shove(['AA'], hero='BTN', vs=('CO',), stack=15))
        r = a.advise_call_off(hero_cards=['Ah', '7d'], hero_position='CO',
                              villain_position='BTN', stack_bb=15, to_call_bb=None, pot_bb=18)
        self.assertEqual(r['reason'], 'CANNOT_COMPUTE_POT_ODDS')

    def test_min_3bet_with_stack_behind_is_not_shove(self):
        # #6 do feedback: hero abriu 2bb, vilão aumentou p/ 4bb E tem stack atrás
        # -> NÃO é shove; infer marca allin=False e NÃO sintetiza call-off.
        state = dict(positions={'hero': 'CO', 's2': 'BTN'},
                     seats={'hero': dict(stack_bb=13, occupied=True),
                            's2': dict(stack_bb=11, occupied=True)},
                     bets=[dict(seat='hero', bet_bb=2.0), dict(seat='s2', bet_bb=4.0)])
        spot = infer_live_spot(state)
        self.assertEqual(spot['spot'], 'vs_3bet')
        self.assertFalse(spot['allin'])
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        r = a.advise_from_reading(state, ['Ah', '7d'])
        # LEI "nunca abstém" (Eduardo 19/11): 13bb vs 3bet é zona de COMMIT -> DECIDE.
        # A7o é lixo p/ 4bet-jam -> FOLD (não é call-off falso, não abstém).
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['recommended'], 'fold')
        self.assertNotEqual(r.get('spot'), 'call_off_vs_3bet_shove')

    def test_shove_zone_vs_open_squeeze_routes_to_3bet_shove(self):
        # REGRA do Eduardo (15/11): short stack enfrentando um OPEN (+caller = SQUEEZE)
        # = 3BET ALL-IN pela range validada 3bet_shove, NUNCA o 3bet/call de stack fundo
        # (que abstinha no shove zone e, com caller, virava range HU larga não-validada).
        pack = pack_with_3bet_shove(['AQo', 'A5s'], hero='SB', vs=('LJ',), stack=12)
        a = PreflopAdvisor(pack)
        state = dict(positions={'hero': 'SB', 's_lj': 'LJ', 's_btn': 'BTN'},
                     seats={'hero': dict(stack_bb=12, occupied=True),
                            's_lj': dict(stack_bb=30, occupied=True),
                            's_btn': dict(stack_bb=25, occupied=True)},
                     bets=[dict(seat='s_lj', bet_bb=2.0), dict(seat='s_btn', bet_bb=2.0)])
        sp = infer_live_spot(state)
        self.assertEqual(sp['spot'], 'vs_open')
        self.assertEqual(sp['opener'], 'LJ')
        self.assertEqual(sp.get('callers'), 1)             # squeeze: LJ abre, BTN paga
        r = a.advise_from_reading(state, ['Ad', 'Qh'], mode='chip_ev')
        self.assertEqual(r['recommended'], 'all_in')       # JAM, não call
        self.assertTrue(r['validated'])                    # nó 3bet_shove validado
        self.assertIn('SQUEEZE_VIA_3BET_SHOVE_1C', r.get('caveats', []))
        r2 = a.advise_from_reading(state, ['7c', '2d'], mode='chip_ev')
        self.assertEqual(r2['recommended'], 'fold')        # fora da range -> fold (validado)

    def test_reshove_all_in_still_synthesizes_calloff(self):
        state = dict(positions={'hero': 'CO', 's2': 'BTN'},
                     seats={'hero': dict(stack_bb=15, occupied=True),
                            's2': dict(stack_bb=0, occupied=True)},   # vilão all-in
                     bets=[dict(seat='hero', bet_bb=2.0), dict(seat='s2', bet_bb=15.0)],
                     to_call=dict(to_call_bb=13.0), pot=dict(pot_bb=18.0))
        self.assertTrue(infer_live_spot(state)['allin'])
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        r = a.advise_from_reading(state, ['Ah', '7d'])
        self.assertEqual(r['spot'], 'call_off_vs_3bet_shove')

    def test_from_reading_scales_bounty_by_villain(self):
        # PKO: vilão BTN com bounty acumulado (270) vs base 135 -> 2x; o call-off recebe
        # bounty escalado (8 -> 16bb) e caça mais largo.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        state = dict(positions={'hero': 'CO', 's2': 'BTN'},
                     seats={'hero': dict(stack_bb=15, occupied=True),
                            's2': dict(stack_bb=0, occupied=True)},
                     bets=[dict(seat='hero', bet_bb=2.0), dict(seat='s2', bet_bb=15.0)],
                     to_call=dict(to_call_bb=13.0), pot=dict(pot_bb=18.0),
                     bounties={'s2': 270, 'hero': 135})
        r = a.advise_from_reading(state, ['Ah', '7d'], mode='pko', bounty_bb=8.0)
        self.assertEqual(r['spot'], 'call_off_vs_3bet_shove')
        self.assertEqual(r['bounty_bb'], 16.0)                 # 8 * (270/135)
        self.assertTrue(any('BOUNTY_SCALED_x2.00' in c for c in r['caveats']))

    def test_from_reading_synthesizes_calloff_instead_of_freezing(self):
        # A7 abriu (CO, 2bb), BTN re-shova 15bb: sem nó vs_3bet -> antes abstinha
        # (NO_VALIDATED_NODE); agora sintetiza um call-off e DECIDE.
        a = PreflopAdvisor(pack_with_3bet_shove(list(HANDS), hero='BTN', vs=('CO',), stack=15))
        state = dict(positions={'hero': 'CO', 's2': 'BTN'},
                     seats={'hero': dict(stack_bb=15, occupied=True),
                            's2': dict(stack_bb=0, occupied=True)},
                     bets=[dict(seat='hero', bet_bb=2.0), dict(seat='s2', bet_bb=15.0)],
                     to_call=dict(to_call_bb=13.0), pot=dict(pot_bb=18.0))
        r = a.advise_from_reading(state, ['Ah', '7d'])
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['spot'], 'call_off_vs_3bet_shove')
        self.assertIn(r['recommended'], ('call', 'fold'))
        self.assertIn('AGGRESSOR_INFERRED_BTN', r['caveats'])


class IcmRiskPremiumTests(unittest.TestCase):
    def test_chip_ev_has_no_rp(self):
        self.assertEqual(_icm_risk_premium('chip_ev', 'mid', 10, 10), 0.0)

    def test_bubble_all_in_is_full_rp(self):
        self.assertAlmostEqual(_icm_risk_premium('icm', 'bubble', 10, 10), 0.135, places=3)

    def test_covering_scales_rp_down(self):
        # arrisca 20% do stack (cobre o shove curto) -> RP ~1/5 do da bolha
        self.assertAlmostEqual(_icm_risk_premium('icm', 'bubble', 2, 10), 0.135 * 0.2, places=3)

    def test_pko_discounts_rp(self):
        self.assertAlmostEqual(_icm_risk_premium('pko_icm', 'bubble', 10, 10), 0.135 * 0.6, places=3)

    def test_ft_and_pre_itm(self):
        self.assertAlmostEqual(_icm_risk_premium('icm', 'ft', 10, 10), 0.12, places=3)
        self.assertAlmostEqual(_icm_risk_premium('icm', 'pre_itm', 10, 10), 0.09, places=3)


class CallOffIcmTests(unittest.TestCase):
    """O risk premium de ICM aperta o call-off: mão que paga em chip EV folda na bolha."""

    def _adv(self, mode, stage):
        a = PreflopAdvisor(pack_with_3bet_shove(['AA', 'KK', 'QQ'], hero='BTN', vs=('CO',), stack=15))
        return a.advise_call_off(hero_cards=['7h', '2d'], hero_position='CO',
                                 villain_position='BTN', stack_bb=15, to_call_bb=15, pot_bb=135,
                                 mode=mode, stage=stage)                      # pot odds = 0.10

    def test_chip_ev_calls_icm_bubble_folds(self):
        ce = self._adv('chip_ev', 'mid')
        icm = self._adv('icm', 'bubble')
        self.assertEqual(ce['recommended'], 'call')          # eq (~0.12) >= pot odds 0.10
        self.assertEqual(ce['required_equity_icm'], ce['required_equity'])   # RP 0
        self.assertEqual(icm['recommended'], 'fold')         # eq < 0.10 + 0.135
        self.assertGreater(icm['required_equity_icm'], icm['required_equity'])
        self.assertAlmostEqual(icm['risk_premium'], 0.135, places=3)
        self.assertTrue(any(c.startswith('ICM_RP_APPROX_BY_STAGE') for c in icm['caveats']))


class VsOpenShoveTests(unittest.TestCase):
    """Enfrentar um OPEN-SHOVE (jam de 1ª aposta): roteia p/ o nó validado
    `vs_open_shove` (5-15bb); mais fundo que isso, fallback por equity."""

    def _state(self, villain_remaining, villain_bet, hero_stack=10):
        return dict(positions={'hero': 'BB', 's2': 'SB'},
                    seats={'hero': dict(stack_bb=hero_stack, occupied=True),
                           's2': dict(stack_bb=villain_remaining, occupied=True)},
                    bets=[dict(seat='s2', bet_bb=villain_bet)],
                    to_call=dict(to_call_bb=villain_bet - 1), pot=dict(pot_bb=villain_bet + 1.5))

    def test_infer_classifies_open_shove(self):
        spot = infer_live_spot(self._state(villain_remaining=0, villain_bet=10.0))
        self.assertEqual(spot['spot'], 'vs_open_shove')
        self.assertEqual(spot['opener'], 'SB')

    def test_infer_keeps_normal_open_as_vs_open(self):
        spot = infer_live_spot(self._state(villain_remaining=20, villain_bet=2.0))
        self.assertEqual(spot['spot'], 'vs_open')

    def test_infer_shove_by_size_when_stack_unreadable(self):
        st = self._state(villain_remaining=None, villain_bet=9.0)
        self.assertEqual(infer_live_spot(st)['spot'], 'vs_open_shove')

    def test_uses_validated_node_when_covered(self):
        a = PreflopAdvisor(shove_pack('vs_open_shove', ['AA', 'KK'], 'BB', ('SB',), 10, 'call'))
        r = a.advise_from_reading(self._state(0, 10.0, hero_stack=10), ['As', 'Ac'])
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['spot'], 'vs_open_shove')      # nó validado, não call-off
        self.assertEqual(r['recommended'], 'call')
        self.assertTrue(r['validated'])

    def test_validated_node_folds_trash(self):
        a = PreflopAdvisor(shove_pack('vs_open_shove', ['AA', 'KK'], 'BB', ('SB',), 10, 'call'))
        r = a.advise_from_reading(self._state(0, 10.0, hero_stack=10), ['7h', '2d'])
        self.assertEqual(r['recommended'], 'fold')

    def test_equity_fallback_when_no_validated_node(self):
        # sem nó vs_open_shove, mas há open_shove (range do shover) -> call-off sintetizado
        a = PreflopAdvisor(shove_pack('open_shove', list(HANDS), 'SB', (), 15, 'all_in'))
        r = a.advise_from_reading(self._state(0, 15.0, hero_stack=15), ['As', 'Ac'])
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['spot'], 'call_off_vs_open_shove')
        self.assertIn('CALLOFF_SYNTH_VS_OPEN_SHOVE', r['caveats'])


class AdvisorTests(unittest.TestCase):
    def setUp(self):
        self.a = PreflopAdvisor(pack_with_node())

    def test_bucket_stack(self):
        self.assertEqual(self.a.bucket_stack(20.8)[0], 20)
        self.assertEqual(self.a.bucket_stack(26)[0], 25)
        self.assertEqual(self.a.bucket_stack(65)[0], 60)        # deep ladder: nearest rung (empty rungs borrow)
        self.assertEqual(self.a.bucket_stack(90)[0], 80)
        self.assertEqual(self.a.bucket_stack(150), (100, 'OK'))  # top solved bucket is 100bb; deeper uses it
        self.assertEqual(self.a.bucket_stack(200), (100, 'OK'))
        self.assertEqual(self.a.bucket_stack(0), (None, 'STACK_UNKNOWN'))

    def test_advice_for_covered_hand(self):
        r = self.a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['recommended'], 'raise')
        self.assertEqual(r['mix'], [{'action': 'raise', 'frequency': 1.0}])
        self.assertFalse(r['execution_allowed'])
        self.assertIn('EXPLORATORY_NOT_FOR_EXECUTION', r['caveats'])

    def test_bucketing_is_flagged(self):
        r = self.a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=24)
        self.assertEqual(r['stack_bucket'], 25)
        self.assertTrue(r['bucketed'])
        self.assertIn('STACK_BUCKETED_24_TO_25BB', r['caveats'])

    def test_above_solved_depth_uses_top_bucket_reference(self):
        # The solved pack tops out at the deepest bucket (100bb); a deeper stack
        # (common early in tournaments) uses that top range as a flagged reference
        # instead of abstaining.
        idx_aa = HANDS.index('AA')
        node100 = dict(id='n100', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=100),
                       spot='open_raise', hero='BTN', vs=[], validated=True, evUnit='bb',
                       legalActions=['fold', 'raise'], actions=['raise', 'fold'],
                       freq={'raise': [1.0 if k == idx_aa else 0.0 for k in range(169)],
                             'fold': [0.0 if k == idx_aa else 1.0 for k in range(169)]},
                       ev={'raise': [2.0] * 169, 'fold': [0.0] * 169}, outOfRange=[], source='test')
        pack = pack_with_node()
        pack['nodes'].append(node100)
        a = PreflopAdvisor(pack)
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=200)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['stack_bucket'], 100)
        self.assertIn('STACK_ABOVE_SOLVED_DEPTH_100BB_REFERENCE', r['caveats'])

    def test_infer_spread_classifies_the_table(self):
        even = {p: 40 for p in ('UTG', 'UTG+1', 'UTG+2', 'LJ', 'HJ', 'CO', 'BTN', 'SB', 'BB')}
        self.assertEqual(infer_spread(even), 'iguais')
        early_short = {'UTG': 12, 'UTG+1': 13, 'UTG+2': 18, 'LJ': 20, 'HJ': 25, 'CO': 32, 'BTN': 38, 'SB': 40, 'BB': 30}
        self.assertEqual(infer_spread(early_short), 'curtos_ini')
        late_short = {'UTG': 38, 'UTG+1': 40, 'UTG+2': 32, 'LJ': 30, 'HJ': 25, 'CO': 18, 'BTN': 13, 'SB': 12, 'BB': 20}
        self.assertEqual(infer_spread(late_short), 'curtos_fim')
        self.assertIsNone(infer_spread({'UTG': 40, 'BTN': 20}))   # too few seats -> keep default

    def test_from_reading_uses_inferred_spread_in_icm(self):
        # The ICM caveat reports the spread classified from the table, not a blanket assumption.
        node = dict(id='i1', context=dict(mode='icm', format='regular', stage='bubble', players=9, stack=25),
                    spot='open_raise', hero='BTN', vs=[], validated=False, evUnit='bb', spread='curtos_fim',
                    legalActions=['fold', 'raise'], actions=['raise', 'fold'],
                    freq={'raise': [1.0 if HANDS[k] == 'AA' else 0.0 for k in range(169)],
                          'fold': [0.0 if HANDS[k] == 'AA' else 1.0 for k in range(169)]},
                    ev={'raise': [2.0] * 169, 'fold': [0.0] * 169}, outOfRange=[], source='test')
        pack = pack_with_node()
        pack['nodes'].append(node)
        a = PreflopAdvisor(pack)
        # Late-short (curtos_fim) profile; hero is BTN at 25bb so the open node matches.
        by_pos = {'UTG': 58, 'UTG+1': 58, 'UTG+2': 50, 'LJ': 50, 'HJ': 42, 'CO': 33, 'BTN': 25, 'SB': 25, 'BB': 33}
        seats = {p: {'stack_bb': st} for p, st in by_pos.items()}
        seats['hero'] = {'stack_bb': 25}
        positions = {p: p for p in by_pos}
        positions['hero'] = 'BTN'
        state = dict(positions=positions, seats=seats, bets=[])
        r = a.advise_from_reading(state, ['As', 'Ac'], mode='icm', stage='bubble')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertIn('ICM_SPREAD_CURTOS_FIM', r['caveats'])

    def test_unknown_context_abstains(self):
        r = self.a.advise(hero_cards=['As', 'Ac'], hero_position='UTG', stack_bb=25)  # no UTG node
        self.assertEqual((r['status'], r['reason']), ('ABSTAIN', 'NO_VALIDATED_NODE_FOR_CONTEXT'))

    def test_out_of_range_hand(self):
        idx = HANDS.index('AA')
        a = PreflopAdvisor(pack_with_node(out_of_range=(idx,)))
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)
        self.assertEqual(r['status'], 'OUT_OF_RANGE')

    def test_invalid_cards_abstain(self):
        r = self.a.advise(hero_cards=['As', 'As'], hero_position='BTN', stack_bb=25)
        self.assertEqual(r['status'], 'ABSTAIN')

    def test_advise_from_reading_pulls_position_and_stack(self):
        table_state = dict(positions={'hero': 'BTN'}, seats={'hero': {'stack_bb': 25.0}})
        r = self.a.advise_from_reading(table_state, ['As', 'Ac'])
        self.assertEqual((r['status'], r['recommended']), ('ADVICE', 'raise'))

    def test_advise_from_reading_without_position_abstains(self):
        r = self.a.advise_from_reading(dict(positions={}, seats={}), ['As', 'Ac'])
        self.assertEqual(r['reason'], 'HERO_POSITION_UNKNOWN')


def pack_with_shove():
    idx = HANDS.index('AA')
    freq = {'all_in': [1.0 if k == idx else 0.0 for k in range(169)],
            'fold': [0.0 if k == idx else 1.0 for k in range(169)]}
    node = dict(id='s1', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=10),
                spot='open_shove', hero='BTN', vs=[], validated=True, evUnit='bb',
                legalActions=['fold', 'all_in'], actions=['all_in', 'fold'], freq=freq,
                ev={'all_in': [1.0] * 169, 'fold': [0.0] * 169}, outOfRange=[], source='test')
    return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=[node])


def pack_vs_limp(raise_hands, stack=25):
    z = [0.0] * 169
    idx = set(raise_hands)
    raise_v = [1.0 if HANDS[k] in idx else 0.0 for k in range(169)]
    check_v = [0.0 if HANDS[k] in idx else 1.0 for k in range(169)]
    node = dict(id='vl', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=stack),
                spot='vs_limp', hero='BB', vs=[], validated=True, evUnit='bb',
                legalActions=['check', 'raise', 'all_in'], actions=['all_in', 'raise', 'check'],
                freq={'all_in': z, 'raise': raise_v, 'check': check_v}, ev={}, outOfRange=[], source='t')
    # CO open node: régua do gate BLIND_WAR_DEEP (Eduardo 23/11) que CONFIRMA o ataque sólido antes
    # de isolar (sem ele, strict=True derruba tudo pra check). Em produção o pack real tem CO (+UTG).
    co = dict(id='co', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=stack),
              spot='open_raise', hero='CO', vs=[], validated=True, evUnit='bb',
              legalActions=['fold', 'raise'], actions=['raise', 'fold'],
              freq={'raise': raise_v, 'fold': check_v}, ev={}, outOfRange=[], source='t')
    return dict(format='nvt-range-export', version=1, engineCommit='t', hands=HANDS, nodes=[node, co])


class VsLimpTests(unittest.TestCase):
    def _sb_limp(self, hero_stack=25.0):
        # Batalha de blinds: SB completou (~1bb), hero no BB.
        return dict(positions={'hero': 'BB', 'sb': 'SB'},
                    seats={'hero': {'stack_bb': hero_stack, 'occupied': True},
                           'sb': {'stack_bb': 25.0, 'occupied': True}},
                    bets=[{'seat': 'sb', 'bet_bb': 1.0}], pot={'pot_bb': 2.0},
                    to_call={'to_call_bb': 0.0}, dealer={'seat': None})

    def _co_limp(self):
        # Limp de posição não-blind (CO): o nó SB×BB NÃO se aplica.
        return dict(positions={'hero': 'BB', 'x': 'CO'},
                    seats={'hero': {'stack_bb': 25.0, 'occupied': True},
                           'x': {'stack_bb': 25.0, 'occupied': True}},
                    bets=[{'seat': 'x', 'bet_bb': 1.0}], pot={'pot_bb': 3.5},
                    to_call={'to_call_bb': 0.0}, dealer={'seat': None})

    def test_bb_vs_sb_limp_routes_to_vs_limp_node(self):
        a = PreflopAdvisor(pack_vs_limp(['AKs']))
        r = a.advise_from_reading(self._sb_limp(), ['As', 'Ks'], mode='chip_ev', stage='mid')
        self.assertEqual((r['status'], r['node_id'], r['recommended']), ('ADVICE', 'vl', 'raise'))
        self.assertIn('VS_LIMP_SB_BLIND_BATTLE', r['caveats'])

    def test_weak_hand_checks_the_sb_limp(self):
        a = PreflopAdvisor(pack_vs_limp(['AKs']))
        r = a.advise_from_reading(self._sb_limp(), ['7h', '2d'], mode='chip_ev', stage='mid')
        self.assertEqual(r['recommended'], 'check')

    def test_non_sb_limper_does_not_use_sb_node(self):
        # #1: limp de CO NÃO deve usar o nó SB×BB. LEI "nunca abstém" (Eduardo 19/11):
        # cai no fallback de COBERTURA (GAP flaggeado) e DECIDE — nunca abstém, e não
        # usa o nó da batalha de blinds (SB).
        a = PreflopAdvisor(pack_vs_limp(['AKs']))
        r = a.advise_from_reading(self._co_limp(), ['As', 'Ks'], mode='chip_ev', stage='mid')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertIn('GAP_COBERTURA_APROX', r['caveats'])
        self.assertNotIn('VS_LIMP_SB_BLIND_BATTLE', r.get('caveats', []))

    def test_vs_limp_usa_range_25bb_noutros_stacks(self):
        # vs_limp só existe a 25bb. A batalha BB vs limp do SB é estável -> usa a
        # range de 25bb (que É validada) em qualquer stack, com caveat de aproximacao,
        # em vez de abster/borrar não-validado. Sempre dá decisao executável.
        a = PreflopAdvisor(pack_vs_limp(['AKs'], stack=25))
        r = a.advise_from_reading(self._sb_limp(hero_stack=30.0), ['As', 'Ks'],
                                  mode='chip_ev', stage='mid')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertTrue(r['validated'])                 # a range de 25bb é validada
        # 30->25 (16.7%) agora resolve pelo ALINHAMENTO de grade (caveat BUCKET_ALIGNED);
        # o caveat específico de vs_limp também é aceito (ambos marcam a aproximação 25bb).
        self.assertTrue(any(('VS_LIMP_RANGE25BB_APROX' in c) or c.startswith('BUCKET_ALIGNED')
                            for c in r['caveats']))


class FirstInTests(unittest.TestCase):
    def test_prefers_open_raise_when_present(self):
        r = PreflopAdvisor(pack_with_node()).advise_first_in(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)
        self.assertEqual(r['recommended'], 'raise')

    def test_falls_back_to_open_shove(self):
        r = PreflopAdvisor(pack_with_shove()).advise_first_in(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=10)
        self.assertEqual((r['status'], r['recommended']), ('ADVICE', 'all_in'))

    def test_borrows_nearest_stack_when_bucket_missing(self):
        # Camada heurística ACIMA da zona de shove, gap DISTANTE (fora da tolerância
        # de alinhamento): sem nó de open em 40bb e o nativo mais próximo é 25bb
        # (37.5% > ALIGN_TOL) -> NÃO alinha, empresta o de 25bb — conselho flagged,
        # validated=False. (Gap adjacente <=20%, ex. 30->25, vira alinhamento VALIDADO:
        # ver AlignTests. <20bb NÃO empresta raise: ver ShoveZoneGuardTests.)
        r = PreflopAdvisor(pack_with_node()).advise_first_in(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=40)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertFalse(r['validated'])
        self.assertTrue(any('STACK_BORROWED' in c for c in r['caveats']))

    def test_adjacent_bucket_aligns_validated(self):
        # ALINHAMENTO DE GRADE: 30bb sem nó, nativo mais próximo 25bb (16.7% <= TOL)
        # -> conta como VALIDADO (não é empréstimo), com caveat BUCKET_ALIGNED. É a
        # correção do mismatch de grade por modo (PKO/ICM 25/35 vs grade global 30/40).
        r = PreflopAdvisor(pack_with_node()).advise(
            hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=30, spot='open_raise')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertTrue(r['validated'])
        self.assertIsNone(r['stack_borrowed_from'])
        self.assertEqual(r['stack_bucket'], 25)
        self.assertTrue(any(c.startswith('BUCKET_ALIGNED') for c in r['caveats']))


def pack_with_reference():
    idx = HANDS.index('AA')
    freq = {'raise': [1.0 if k == idx else 0.0 for k in range(169)],
            'fold': [0.0 if k == idx else 1.0 for k in range(169)]}
    node = dict(id='d1', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=40),
                spot='open_raise', hero='BTN', vs=[], validated=False, evUnit='bb',
                legalActions=['fold', 'raise'], actions=['raise', 'fold'], freq=freq, ev=None,
                outOfRange=[], source='reference')
    return dict(format='nvt-range-export', version=1, engineCommit='deep', hands=HANDS, nodes=[node])


class ReferenceTests(unittest.TestCase):
    def test_unvalidated_deep_node_is_flagged(self):
        r = PreflopAdvisor(pack_with_reference()).advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=100)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertFalse(r['validated'])
        self.assertIn('UNVALIDATED_REFERENCE_RANGE', r['caveats'])

    def test_from_files_merges_validated_and_reference(self):
        import json
        import os
        import tempfile
        d = tempfile.mkdtemp()
        p1, p2 = os.path.join(d, 'a.json'), os.path.join(d, 'b.json')
        json.dump(pack_with_node(), open(p1, 'w'))        # validated BTN 25
        json.dump(pack_with_reference(), open(p2, 'w'))   # reference BTN 100
        a = PreflopAdvisor.from_files(p1, p2)
        self.assertTrue(a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)['validated'])
        self.assertFalse(a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=100)['validated'])


def pack_with_vsopen():
    idx = HANDS.index('AA')
    freq = {'call': [1.0 if k == idx else 0.0 for k in range(169)],
            'fold': [0.0 if k == idx else 1.0 for k in range(169)]}
    node = dict(id='v1', context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=25),
                spot='vs_open', hero='BB', vs=['BTN'], validated=True, evUnit='bb',
                legalActions=['fold', 'call'], actions=['call', 'fold'], freq=freq,
                ev={'call': [1.0] * 169, 'fold': [0.0] * 169}, outOfRange=[], source='test')
    return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=[node])


class SpotInferenceTests(unittest.TestCase):
    def _state(self, bets):
        return dict(positions={'hero': 'BB', 'x': 'BTN', 'y': 'CO'}, bets=bets,
                    seats={'hero': {'stack_bb': 25.0}})

    def test_no_raiser_is_first_in(self):
        self.assertEqual(infer_live_spot(self._state([{'seat': 'x', 'bet_bb': 1.0}]))['spot'], 'first_in')

    def test_one_raiser_is_vs_open(self):
        s = infer_live_spot(self._state([{'seat': 'x', 'bet_bb': 2.5}]))
        self.assertEqual((s['spot'], s['opener']), ('vs_open', 'BTN'))

    def test_two_distinct_levels_threebet_cold(self):
        # An open (2.5) and a reraise (7.0): two levels -> a 3bet pot the hero faces
        # cold (threebet_cold). O pack nao cobre; advise_from_reading decide no SHORT
        # (jam QQ+/AK, call-off se all-in, resto fold) e abstem no DEEP. Aqui so o spot.
        s = infer_live_spot(self._state([{'seat': 'x', 'bet_bb': 2.5}, {'seat': 'y', 'bet_bb': 7.0}]))
        self.assertEqual((s['spot'], s['reason']), ('threebet_cold', 'MULTIWAY_OR_3BET_NOT_COVERED'))

    def test_open_with_caller_is_vs_open_against_the_opener(self):
        # Open (BTN 2.5) plus a caller at the same level (CO 2.5): one raise level,
        # so it is vs_open; the opener is the earliest-position seat at that level.
        s = infer_live_spot(self._state([{'seat': 'x', 'bet_bb': 2.5}, {'seat': 'y', 'bet_bb': 2.6}]))
        self.assertEqual((s['spot'], s['opener'], s['callers']), ('vs_open', 'CO', 1))

    def test_multiway_caller_is_flagged_in_advice(self):
        a = PreflopAdvisor(pack_with_vsopen())
        state = dict(positions={'hero': 'BB', 'x': 'BTN', 'z': 'SB'},
                     bets=[{'seat': 'x', 'bet_bb': 2.5}, {'seat': 'z', 'bet_bb': 2.5}],
                     seats={'hero': {'stack_bb': 25.0}})
        r = a.advise_from_reading(state, ['As', 'Ac'])
        self.assertEqual((r['status'], r['spot']), ('ADVICE', 'vs_open'))
        self.assertIn('MULTIWAY_1_CALLERS_APPROX_VS_OPEN', r['caveats'])

    def test_hero_opened_facing_3bet_is_vs_3bet(self):
        state = dict(positions={'hero': 'CO', 'x': 'BTN'},
                     bets=[{'seat': 'hero', 'bet_bb': 2.2}, {'seat': 'x', 'bet_bb': 7.0}])
        s = infer_live_spot(state)
        self.assertEqual((s['spot'], s['opener']), ('vs_3bet', 'BTN'))

    def test_hero_opened_no_reraise_abstains(self):
        s = infer_live_spot(dict(positions={'hero': 'CO'}, bets=[{'seat': 'hero', 'bet_bb': 2.2}]))
        self.assertEqual((s['spot'], s['reason']), ('abstain', 'HERO_OPENED_NO_RERAISE'))

    def test_short_table_and_limpers_are_flagged_not_abstained(self):
        a = PreflopAdvisor(pack_with_node())   # BTN open_raise 25bb node
        seats = {s: {'stack_bb': 25.0, 'occupied': True} for s in ('hero', 'a', 'b', 'c', 'd', 'e')}
        state = dict(positions={'hero': 'BTN', 'a': 'CO', 'b': 'HJ', 'c': 'LJ', 'd': 'SB', 'e': 'BB'},
                     seats=seats, bets=[{'seat': 'a', 'bet_bb': 1.0}])   # CO limped
        r = a.advise_from_reading(state, ['As', 'Ac'])                # stack comes from seats['hero']
        self.assertEqual(r['status'], 'ADVICE')                       # advises, not abstains
        self.assertIn('TABLE_6HANDED_USING_9MAX_REF', r['caveats'])
        self.assertIn('LIMPERS_PRESENT_OPEN_AS_ISO_APPROX', r['caveats'])

    def test_from_reading_routes_to_vs_open(self):
        a = PreflopAdvisor(pack_with_vsopen())
        state = dict(positions={'hero': 'BB', 'x': 'BTN'}, bets=[{'seat': 'x', 'bet_bb': 2.5}],
                     seats={'hero': {'stack_bb': 25.0}})
        r = a.advise_from_reading(state, ['As', 'Ac'])
        self.assertEqual((r['status'], r['spot'], r['recommended']), ('ADVICE', 'vs_open', 'call'))
        self.assertIn('AGGRESSOR_INFERRED_BTN', r['caveats'])


class SourceAndCollisionTests(unittest.TestCase):
    """B01/B02: manifesto por sha256 + colisão de lookup sem sombra silenciosa."""

    def _open_node(self, node_id, *, validated, raise_hand, stack=25, source='test'):
        idx = HANDS.index(raise_hand)
        freq = {'raise': [1.0 if k == idx else 0.0 for k in range(169)],
                'fold': [0.0 if k == idx else 1.0 for k in range(169)]}
        return dict(id=node_id, context=dict(mode='chip_ev', format='regular', stage='mid',
                    players=9, stack=stack), spot='open_raise', hero='BTN', vs=[],
                    validated=validated, evUnit='bb', legalActions=['fold', 'raise'],
                    actions=['raise', 'fold'], freq=freq, ev=None, outOfRange=[], source=source)

    def _pack(self, nodes):
        return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=nodes)

    def test_validated_wins_over_reference_regardless_of_order(self):
        # Nó de REFERÊNCIA (stale) ANTES do validado, MESMA chave: o validado tem de
        # vencer -> um update validado nunca é sombreado por uma range de referência.
        ref = self._open_node('stale', validated=False, raise_hand='22', source='reference')
        good = self._open_node('good', validated=True, raise_hand='AA')
        a = PreflopAdvisor(self._pack([ref, good]))   # strict; só 1 validado -> não é fatal
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)
        self.assertEqual(r['node_id'], 'good')
        self.assertTrue(r['validated'])
        self.assertEqual(len(a.collisions), 1)
        self.assertEqual(a.collisions[0]['chosen'], 'good')
        self.assertIn('stale', a.collisions[0]['dropped'])
        self.assertEqual(a.collisions[0]['resolved_by'], 'validated_over_reference')

    def test_two_validated_same_key_is_fatal_in_strict(self):
        n1 = self._open_node('v1', validated=True, raise_hand='AA')
        n2 = self._open_node('v2', validated=True, raise_hand='KK')
        with self.assertRaises(Blocked) as cm:
            PreflopAdvisor(self._pack([n1, n2]))
        self.assertIn('AMBIGUOUS_RANGE_NODE', str(cm.exception))

    def test_two_validated_same_key_recorded_when_not_strict(self):
        n1 = self._open_node('v1', validated=True, raise_hand='AA')
        n2 = self._open_node('v2', validated=True, raise_hand='KK')
        a = PreflopAdvisor(self._pack([n1, n2]), strict=False)
        self.assertEqual(a.collisions[0]['chosen'], 'v1')
        self.assertIn('v2', a.collisions[0]['dropped'])
        self.assertEqual(a.advise(hero_cards=['As', 'Ac'], hero_position='BTN',
                                  stack_bb=25)['node_id'], 'v1')

    def test_manifest_reports_sha256_and_counts(self):
        import json
        import os
        import tempfile
        d = tempfile.mkdtemp()
        p = os.path.join(d, 'pack.json')
        with open(p, 'w', encoding='utf-8') as fh:
            json.dump(pack_with_node(), fh)
        a = PreflopAdvisor.from_file(p)
        m = a.manifest()
        self.assertEqual(len(m['sources']), 1)
        self.assertEqual(len(m['sources'][0]['sha256']), 64)
        self.assertEqual(m['sources'][0]['nodes'], 1)
        self.assertEqual(m['validated_nodes'], 1)
        self.assertEqual(m['collisions'], [])

    def test_clean_single_pack_has_no_collision(self):
        self.assertEqual(PreflopAdvisor(pack_with_node()).collisions, [])

    def test_from_files_validated_wins_even_when_reference_loaded_first(self):
        # Merge tolerante (strict=False): mesmo com o pack de REFERÊNCIA passado
        # PRIMEIRO, o nó validado vence (resolução independente da ordem) e a colisão
        # é registrada — nunca um downgrade silencioso validado->referência.
        import json
        import os
        import tempfile
        d = tempfile.mkdtemp()
        ref = self._pack([self._open_node('stale', validated=False, raise_hand='22',
                                           source='reference')])
        good = self._pack([self._open_node('good', validated=True, raise_hand='AA')])
        pr, pg = os.path.join(d, 'ref.json'), os.path.join(d, 'good.json')
        with open(pr, 'w', encoding='utf-8') as fh:
            json.dump(ref, fh)
        with open(pg, 'w', encoding='utf-8') as fh:
            json.dump(good, fh)
        a = PreflopAdvisor.from_files(pr, pg)            # referência PRIMEIRO
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=25)
        self.assertEqual((r['node_id'], r['validated']), ('good', True))
        self.assertEqual(a.collisions[0]['resolved_by'], 'validated_over_reference')


class ShoveZoneGuardTests(unittest.TestCase):
    """Guarda anti mini-raise + FAIXA MISTA (F33 dec.3, Eduardo 17/12): ABAIXO de
    MIXED_RAISE_MIN_BB (15bb) é push/fold PURO — open_raise NÃO empresta (mini-raise
    suicida). Na faixa MISTA 15-20bb o open_raise PODE emprestar o nó de 25bb (size ~2bb
    a 15bb = SÃO), e o first-in de PREMIUM (TT+/AK) abre em vez de shovar. Marginal e
    <15bb seguem shove-first."""

    def test_open_raise_below_mixed_band_does_not_borrow(self):
        # <15bb (push/fold puro): open_raise segue bloqueado (guarda anti mini-raise).
        a = PreflopAdvisor(pack_with_node())      # só BTN open_raise @25 validado
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=12, spot='open_raise')
        self.assertEqual(r['status'], 'ABSTAIN')
        self.assertEqual(r['reason'], 'SHOVE_ZONE_PUSHFOLD_ONLY_NO_BORROW')

    def test_open_raise_mixed_band_15_20_borrows(self):
        # FAIXA MISTA 15-20bb (F33 dec.3): open_raise empresta o 25bb (size são ~2bb),
        # flagged validated=False. NÃO é mini-raise — é o open mixto do 15bb.
        a = PreflopAdvisor(pack_with_node())      # só BTN open_raise @25 validado
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=15, spot='open_raise')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['stack_borrowed_from'], 25)   # empréstimo permitido na faixa mista
        self.assertFalse(r['validated'])

    def test_open_raise_above_20bb_still_borrows(self):
        a = PreflopAdvisor(pack_with_node())      # BTN open_raise @25
        # 40bb: nativo 25 está a 37.5% (> ALIGN_TOL) -> não alinha, empresta flagged.
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=40, spot='open_raise')
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['stack_borrowed_from'], 25)   # empréstimo permitido fundo
        self.assertFalse(r['validated'])

    def test_shove_spot_below_20bb_may_borrow(self):
        a = PreflopAdvisor(shove_pack('open_shove', list(HANDS), 'BTN', (), 25, 'all_in'))
        r = a.advise(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=15, spot='open_shove')
        self.assertEqual(r['status'], 'ADVICE')          # push/fold puro pode emprestar
        self.assertEqual(r['stack_borrowed_from'], 25)

    def test_first_in_below_mixed_band_without_pushfold_abstains_no_miniraise(self):
        # <15bb SEM nó de shove: NUNCA um mini-raise emprestado -> ABSTÉM (guarda intacta).
        a = PreflopAdvisor(pack_with_node())      # só open_raise @25, sem nó de shove
        r = a.advise_first_in(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=12)
        self.assertEqual(r['status'], 'ABSTAIN')

    def test_first_in_mixed_band_premium_opens_sane_raise(self):
        # FAIXA MISTA 15-20bb, PREMIUM (AA): abre (raise) emprestando o 25bb — NÃO é
        # mini-raise (vem de um open validado de 25bb, size são). Doutrina do 15bb misto.
        a = PreflopAdvisor(pack_with_node())      # só open_raise @25, sem nó de shove
        r = a.advise_first_in(hero_cards=['As', 'Ac'], hero_position='BTN', stack_bb=15)
        self.assertEqual(r['status'], 'ADVICE')
        self.assertEqual(r['recommended'], 'raise')
        self.assertEqual(r['stack_borrowed_from'], 25)   # open real de 25bb, não inventado
        self.assertFalse(r['validated'])


class B08DelegationTests(unittest.TestCase):
    """infer_live_spot delega ao classificador único (B08): limps deixam de virar
    first_in cego e os callers não somem."""

    def test_two_limps_are_seen_not_ignored(self):
        # Dois limps (bet==1.0), sem raise: antes virava first_in 'cego'; agora o
        # spot é first_in mas com limpers=2 explícito (a camada de iso trata).
        s = infer_live_spot(dict(
            positions={'hero': 'BTN', 'a': 'UTG', 'b': 'CO', 'c': 'SB', 'd': 'BB'},
            bets=[{'seat': 'a', 'bet_bb': 1.0}, {'seat': 'b', 'bet_bb': 1.0},
                  {'seat': 'c', 'bet_bb': 0.5}, {'seat': 'd', 'bet_bb': 1.0}]))
        self.assertEqual(s['spot'], 'first_in')
        self.assertEqual(s.get('limpers'), 2)

    def test_open_with_two_callers_preserves_callers(self):
        s = infer_live_spot(dict(
            positions={'hero': 'BB', 'a': 'UTG', 'b': 'HJ', 'c': 'CO', 'd': 'SB'},
            bets=[{'seat': 'a', 'bet_bb': 2.5}, {'seat': 'b', 'bet_bb': 2.5},
                  {'seat': 'c', 'bet_bb': 2.5}, {'seat': 'd', 'bet_bb': 0.5}]))
        self.assertEqual((s['spot'], s['opener'], s['callers']), ('vs_open', 'UTG', 2))


if __name__ == '__main__':
    unittest.main()
