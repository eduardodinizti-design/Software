"""TRAVA do think-time compartilhado (human_timing): cada ramo da distribuição, os LIMITES de cada
faixa, a normalização de case/ação, e a EQUIVALÊNCIA com suprema_agente._human_delay (fonte única)."""
import random
import unittest

import human_timing as H


class FakeRng:
    """rng determinístico: random()->r fixo; uniform(a,b)->a + u*(b-a) (u=0 -> limite inferior exato)."""
    def __init__(self, r, u=0.0):
        self._r = r
        self._u = u

    def random(self):
        return self._r

    def uniform(self, a, b):
        return a + self._u * (b - a)


class Ramos(unittest.TestCase):
    def _d(self, posflop, action, tc, r, u=0.0):
        # distribuição CRUA (_base_delay) = a FORMA do think-time, ANTES do piso duro de human_delay.
        # (human_delay aplica max(3s, base*accel) -> a forma é testada aqui; o piso, na classe PisoDuro3s.)
        return H._base_delay(posflop, action, tc, FakeRng(r, u))

    def test_posflop_nunca_insta(self):
        self.assertEqual(self._d(True, 'CHECK', 0, r=0.10), 1.8)   # r<0.15 -> uniform(1.8,3.0) -> 1.8
        self.assertEqual(self._d(True, 'CHECK', 0, r=0.50), 0.7)   # senão uniform(0.7,1.8) -> 0.7
        # mesmo o menor valor pós-flop é > 0 (nunca insta)
        self.assertGreater(self._d(True, 'BET', 0, r=0.99), 0.0)

    def test_raise_allin_com_aposta_pondera(self):
        self.assertEqual(self._d(False, 'RAISE', 3.0, r=0.05), 2.2)   # r<0.12 -> uniform(2.2,3.2)
        self.assertEqual(self._d(False, 'ALL_IN', 2.0, r=0.50), 1.0)  # senão uniform(1.0,2.2)
        # sem aposta (tc<=1) NÃO cai no ramo de ponderar -> vai p/ o ramo simples
        self.assertEqual(self._d(False, 'RAISE', 0.0, r=0.10), 0.1)   # r<0.25 -> uniform(0.1,0.3)

    def test_fold_varia(self):
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.10), 0.0)   # insta-fold CRU: uniform(0.0,0.12)->0.0
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.50), 0.3)   # normal: uniform(0.3,1.0)
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.90), 1.0)   # 'hmm': uniform(1.0,1.8)

    def test_simples_open_call(self):
        self.assertEqual(self._d(False, 'CALL', 0.0, r=0.10), 0.1)   # r<0.25 -> uniform(0.1,0.3)
        self.assertEqual(self._d(False, 'CALL', 0.0, r=0.50), 0.4)   # senão uniform(0.4,1.3)

    def test_limite_superior_das_faixas(self):
        self.assertEqual(self._d(True, 'CHECK', 0, r=0.10, u=1.0), 3.0)   # topo de uniform(1.8,3.0)
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.10, u=1.0), 0.12)  # topo do insta-fold

    def test_case_insensitive_e_normalizacao(self):
        self.assertEqual(self._d(False, 'fold', 2.0, r=0.10), 0.0)     # lowercase 'fold' -> ramo FOLD (cru)
        self.assertEqual(self._d(False, 'all_in', 3.0, r=0.05), 2.2)   # 'all_in' -> ramo shove
        self.assertEqual(H._base_delay(False, None, None, FakeRng(0.5)), 0.4)  # ação/tocall None ok


class EquivalenciaSuprema(unittest.TestCase):
    """A Suprema (perfeita) delega a human_timing -> MESMA distribuição p/ a mesma seed/entradas."""
    def test_identico_para_mesma_seed(self):
        try:
            import suprema_agente
            import screen_count
        except Exception as e:
            self.skipTest('suprema_agente não importável offline: %s' % e)
        _orig = screen_count.total                 # fixa 1 tela nos DOIS lados (a aceleração é idêntica;
        screen_count.total = lambda *a, **k: 1     # aqui testamos só a distribuição base)
        try:
            casos = [(False, 'fold', 0.0), (True, 'call', 0.0), (False, 'raise', 3.0),
                     (False, 'all_in', 2.0), (False, 'call', 0.0), (True, 'bet', 1.5), (False, 'fold', 5.0)]
            for args in casos:
                random.seed(20261126)
                a = suprema_agente._human_delay(*args)
                random.seed(20261126)
                b = H.human_delay(*args)
                self.assertEqual(a, b, 'divergiu em %r: suprema=%s human_timing=%s' % (args, a, b))
        finally:
            screen_count.total = _orig

    def test_suprema_tambem_respeita_piso_3s(self):
        """A Suprema delega em human_timing -> o piso duro de 3s vale IGUAL no caminho dela (ordem 11/12)."""
        try:
            import suprema_agente
            import screen_count
        except Exception as e:
            self.skipTest('suprema_agente não importável offline: %s' % e)
        _orig = screen_count.total
        try:
            for n in (1, 4, 16):
                screen_count.total = lambda *a, _n=n, **k: _n       # fixa nº de telas
                for args in [(False, 'fold', 0.0), (True, 'call', 0.0), (False, 'raise', 3.0),
                             (False, 'all_in', 2.0), (True, 'bet', 1.5), (False, 'fold', 5.0)]:
                    for seed in (1, 20261211, 999):
                        random.seed(seed)
                        d = suprema_agente._human_delay(*args)
                        self.assertGreaterEqual(d, 3.0, 'Suprema sub-3s n=%s %r seed=%s -> %s'
                                                % (n, args, seed, d))
        finally:
            screen_count.total = _orig


class Aceleracao(unittest.TestCase):
    """Motor de aceleração: mais TELAS -> decide mais rápido (fator cai), com piso."""
    def test_accel_factor_cai_com_mais_telas(self):
        self.assertEqual(H.accel_factor(1), 1.0)
        self.assertLess(H.accel_factor(2), 1.0)
        self.assertLess(H.accel_factor(4), H.accel_factor(2))
        self.assertGreaterEqual(H.accel_factor(100), H._MIN_ACCEL)   # piso do fator
        self.assertEqual(H.accel_factor(0), 1.0)                     # 0/None -> trata como 1 tela

    def test_aceleracao_molda_o_cru_mas_human_delay_nunca_fura_o_piso(self):
        # o engine de aceleração segue reduzindo o tempo CRU (base*accel); mas human_delay nunca cai <3s
        raw1 = H._base_delay(True, 'bet', 0, FakeRng(0.5, 0.5)) * H.accel_factor(1)
        raw8 = H._base_delay(True, 'bet', 0, FakeRng(0.5, 0.5)) * H.accel_factor(8)
        self.assertLess(raw8, raw1)                                              # aceleração intacta (cru)
        self.assertGreaterEqual(H.human_delay(True, 'bet', 0, n_tables=1, rng=FakeRng(0.5, 0.5)), 3.0)
        self.assertGreaterEqual(H.human_delay(True, 'bet', 0, n_tables=8, rng=FakeRng(0.5, 0.5)), 3.0)

    def test_piso_duro_em_muitas_telas(self):
        d = H.human_delay(False, 'call', 0, n_tables=50, rng=FakeRng(0.10, 0.0))  # base pequeno × 50 telas
        self.assertGreaterEqual(d, 3.0)                                           # nem 50 telas furam o piso


class PisoDuro3s(unittest.TestCase):
    """ORDEM Camille 11/12: decisão->clique NUNCA abaixo de 3s. Varre TODO ramo da distribuição, os dois
    extremos de cada faixa, todas as ações (inclusive insta-fold de lixo), 1..64 telas, e fuzz aleatório.
    Como Suprema e PPPoker delegam em human_delay, esta trava cobre AS DUAS plataformas."""
    ACOES = ['FOLD', 'CHECK', 'CALL', 'BET', 'RAISE', 'ALL_IN', None]

    def test_nunca_abaixo_de_3s_varredura(self):
        for posflop in (False, True):
            for act in self.ACOES:
                for tc in (0.0, 1.0, 3.0, 10.0):
                    for n in (1, 2, 4, 8, 16, 64):
                        for r in (0.0, 0.1, 0.12, 0.15, 0.25, 0.35, 0.5, 0.8, 0.99):
                            for u in (0.0, 0.5, 1.0):
                                d = H.human_delay(posflop, act, tc, n_tables=n, rng=FakeRng(r, u))
                                self.assertGreaterEqual(d, 3.0, 'sub-3s em %r' % ((posflop, act, tc, n, r, u),))

    def test_nunca_abaixo_de_3s_fuzz(self):
        rng = random.Random(20261211)
        for _ in range(3000):
            posflop = rng.random() < 0.5
            act = rng.choice(self.ACOES)
            tc = rng.choice([0.0, 0.5, 1.0, 2.0, 5.0, 20.0])
            n = rng.randint(1, 32)
            d = H.human_delay(posflop, act, tc, n_tables=n, rng=rng)
            self.assertGreaterEqual(d, 3.0, 'sub-3s fuzz em %r' % ((posflop, act, tc, n),))

    def test_insta_fold_de_lixo_com_muitas_telas_tambem(self):
        # o caso mais extremo: insta-fold (base ~0) com 64 telas -> ainda >= 3s
        self.assertGreaterEqual(H.human_delay(False, 'FOLD', 0.0, n_tables=64, rng=FakeRng(0.0, 0.0)), 3.0)


if __name__ == '__main__':
    unittest.main()
