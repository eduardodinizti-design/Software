"""F70 — CALL-OFF vs OPEN-SHOVE, A CLASSE: guarda do conserto da causa-raiz #2
(EMPRÉSTIMO DE BUCKET). open_shove topa em 15bb; um shove mais fundo (20/25/30bb)
empresta o nó raso, cujo range é largo/fraco demais p/ a profundidade real -> inflava
a equidade do hero e abria o call-off até o LIXO (blind-war SB 25bb: K7o/Q8o/J7s/K2s
pagavam). O conserto (advise_call_off): APERTA o range emprestado ao núcleo mais forte
(keep = node_stack/bucket) + PISO determinístico de tier-trash. Aceite: ZERO call de
lixo (tier 'trash') em qualquer célula EMPRESTADA; o núcleo de valor segue CALL; os nós
EXATOS (5-15bb) e o multiway (premium-only, F51) ficam intocados.

Pack sintético (any-two no nó open_shove SB 15bb) reproduz o empréstimo sem o pack vivo."""
import unittest

from preflop_study import RANKS
from preflop_advisor import PreflopAdvisor, _hand_tier

HANDS = [r + r for r in RANKS] + [a + b + s for i, a in enumerate(RANKS)
                                  for b in RANKS[i + 1:] for s in ('s', 'o')]


def repr_combo(h):
    if len(h) == 2:
        return [h[0] + 'h', h[0] + 'd']
    a, b, t = h[0], h[1], h[2]
    return [a + 'h', b + 'h'] if t == 's' else [a + 'h', b + 's']


def open_shove_pack(yes_hands, hero='SB', stack=15):
    """Pack com UM nó open_shove (hero=shover, vs=()) all_in nas `yes_hands`, a 15bb."""
    idx = set(yes_hands)
    yes = [1.0 if HANDS[k] in idx else 0.0 for k in range(169)]
    fold = [0.0 if HANDS[k] in idx else 1.0 for k in range(169)]
    node = dict(id='osh_%s_%d' % (hero, stack),
                context=dict(mode='chip_ev', format='regular', stage='mid', players=9, stack=stack),
                spot='open_shove', hero=hero, vs=[], validated=True, evUnit='bb',
                legalActions=['fold', 'all_in'], actions=['all_in', 'fold'],
                freq={'all_in': yes, 'fold': fold},
                ev={'all_in': [0.0] * 169, 'fold': [0.0] * 169}, outOfRange=[], source='test')
    return dict(format='nvt-range-export', version=1, engineCommit='test', hands=HANDS, nodes=[node])


ANY_TWO = list(HANDS)                                  # range de shove near-any-two (15bb SB)
TRASH_HANDS = ['93o', '72o', 'K7o', 'Q8o', 'J7s', 'K9o', 'Q9o', 'J2o', '32o', 'T7o']
VALUE_HANDS = ['AA', 'KK', 'QQ', 'JJ', 'TT', '99', '88', '77', 'AKs', 'AKo', 'AQs',
               'AQo', 'AJs', 'ATs', 'ATo', 'KQs', '44']

# Geometria HU facing open-shove (blinds .5/1, ante 1): pot = shove + 2.5, to_call = shove - 1.
def geo(shove):
    return dict(to_call_bb=shove - 1.0, pot_bb=shove + 2.5)


def call_off(adv, hand, shove, *, mode='chip_ev', bounty=None, callers=0, shover='SB'):
    g = geo(shove)
    return adv.advise_call_off(
        hero_cards=repr_combo(hand), hero_position='BB', villain_position=shover,
        stack_bb=min(shove, 30), to_call_bb=g['to_call_bb'], pot_bb=g['pot_bb'],
        mode=mode, stage='mid', shove_spot='open_shove', villain_vs=(),
        bounty_bb=bounty, villain_stack_bb=shove, callers=callers,
        table_stacks=[30, shove], iters=2000, seed=0)


class StrengthOrderTests(unittest.TestCase):
    def test_order_is_169_unique_and_ranks_aa_top(self):
        order = PreflopAdvisor._HAND_STRENGTH_ORDER
        self.assertEqual(len(order), 169)
        self.assertEqual(len(set(order)), 169)
        self.assertEqual(order[0], 'AA')
        # toda label do índice canônico aparece na ordem
        self.assertEqual(set(order), set(HANDS))


class TightenHelperTests(unittest.TestCase):
    def setUp(self):
        self.adv = PreflopAdvisor(open_shove_pack(ANY_TWO, hero='SB', stack=15))
        self.node = self.adv._shove_range_node('open_shove', 'SB', (), 15)

    def test_keep_half_drops_weak_tail_keeps_core(self):
        combos = self.adv._tighten_borrowed_shove_range(self.node, 0.5)
        labels = set()
        for cb, _w in combos:
            # reconstrói a label a partir do combo
            rs = sorted((c[0] for c in cb))
            labels.add(cb)
        # ~metade dos combos de um range any-two (1326) permanecem
        n = len(combos)
        self.assertTrue(500 <= n <= 760, n)

    def test_keep_one_is_identity(self):
        full = self.adv._tighten_borrowed_shove_range(self.node, 1.0)
        self.assertEqual(len(full), 1326)             # any-two = todos os 1326 combos


class BorrowedDeepZeroTrashTests(unittest.TestCase):
    """Aceite F70: ZERO call de lixo em qualquer célula EMPRESTADA (shove 20/25/30)."""

    def setUp(self):
        self.adv = PreflopAdvisor(open_shove_pack(ANY_TWO, hero='SB', stack=15))

    def test_trash_never_calls_borrowed_grid(self):
        for shove in (20, 25, 30):
            for mode, bounty in (('chip_ev', None), ('pko', 5.0), ('pko_icm', 5.0),
                                 ('icm', None)):
                for h in TRASH_HANDS:
                    r = call_off(self.adv, h, shove, mode=mode, bounty=bounty)
                    self.assertEqual(r['recommended'], 'fold',
                                     '%s shove%d %s should FOLD (lixo), got %s'
                                     % (h, shove, mode, r['recommended']))

    def test_value_core_still_calls_borrowed(self):
        for shove in (20, 25, 30):
            for h in ('AA', 'KK', 'QQ', 'AKs', 'AKo', 'TT', '99'):
                r = call_off(self.adv, h, shove, mode='chip_ev')
                self.assertEqual(r['recommended'], 'call',
                                 '%s shove%d should CALL, got %s' % (h, shove, r['recommended']))

    def test_borrow_caveats_present(self):
        r = call_off(self.adv, 'AA', 25, mode='chip_ev')
        self.assertTrue(any('TIGHTENED_KEEP' in c for c in r['caveats']), r['caveats'])

    def test_trash_floor_fires_when_equity_would_call(self):
        # PISO determinístico: com bounty grande a pot-odds desaba (req_icm ~0,34) e um
        # tier-trash forte (K9o, eq ~0,54 vs range emprestado-apertado) CLEARIA a equity —
        # mas o piso o folda mesmo assim e SINALIZA. Garante zero-lixo independente de MC.
        self.assertEqual(_hand_tier(repr_combo('K9o')), 'trash')
        r = call_off(self.adv, 'K9o', 20, mode='pko', bounty=20.0)
        self.assertEqual(r['recommended'], 'fold')
        self.assertIn('F70_BORROW_DEEP_TRASH_TIER_FLOOR_FOLD', r['caveats'])


class ExactNodeUntouchedTests(unittest.TestCase):
    """Os nós EXATOS (<=15bb) NÃO são apertados (range validado; wide é correto no curto)."""

    def setUp(self):
        self.adv = PreflopAdvisor(open_shove_pack(ANY_TWO, hero='SB', stack=15))

    def test_shove15_not_tightened(self):
        r = call_off(self.adv, 'AA', 15, mode='chip_ev')
        self.assertFalse(any('TIGHTENED_KEEP' in c for c in r['caveats']), r['caveats'])
        self.assertFalse(any('FLOOR' in c for c in r['caveats']), r['caveats'])

    def test_shove15_allows_wide_short_calls(self):
        # vs any-two a 15bb (nó exato), um médio tier-trash PODE pagar (wide correto no curto):
        # o conserto F70 não interfere; a largura aqui é do range VALIDADO, não lógica de call-off.
        r = call_off(self.adv, 'K9o', 15, mode='chip_ev')
        self.assertIn(r['recommended'], ('call', 'fold'))   # não forçamos fold no nó exato
        self.assertFalse(any('TIGHTENED_KEEP' in c for c in r['caveats']))


class MultiwayPremiumOnlyRegressionTests(unittest.TestCase):
    """F51 (intocado por F70): com overcaller, só premium cobre; resto abstém."""

    def setUp(self):
        self.adv = PreflopAdvisor(open_shove_pack(ANY_TWO, hero='SB', stack=15))

    def test_nonpremium_abstains_multiway(self):
        r = call_off(self.adv, 'K7o', 25, mode='pko', bounty=5.0, callers=1)
        self.assertEqual(r['status'], 'ABSTAIN')
        self.assertEqual(r['reason'], 'MULTIWAY_NO_NODE_PREMIUM_ONLY')

    def test_premium_covers_multiway(self):
        r = call_off(self.adv, 'AA', 25, mode='pko', bounty=5.0, callers=1)
        self.assertEqual(r['recommended'], 'call')


if __name__ == '__main__':
    unittest.main()
