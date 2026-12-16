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
        return H.human_delay(posflop, action, tc, rng=FakeRng(r, u))

    def test_posflop_nunca_insta(self):
        # 'Mais humano' (Eduardo 04/12): pós-flop de 1 tela ~1,5-5s
        self.assertEqual(self._d(True, 'CHECK', 0, r=0.10), 3.4)   # r<0.15 -> uniform(3.4,5.0) -> 3.4
        self.assertEqual(self._d(True, 'CHECK', 0, r=0.50), 1.5)   # senão uniform(1.5,3.3) -> 1.5
        # mesmo o menor valor pós-flop é > 0 (nunca insta)
        self.assertGreater(self._d(True, 'BET', 0, r=0.99), 0.0)

    def test_raise_allin_com_aposta_pondera(self):
        self.assertEqual(self._d(False, 'RAISE', 3.0, r=0.05), 3.6)   # r<0.12 -> uniform(3.6,5.2)
        self.assertEqual(self._d(False, 'ALL_IN', 2.0, r=0.50), 1.6)  # senão uniform(1.6,3.4)
        # sem aposta (tc<=1) NÃO cai no ramo de ponderar -> vai p/ o ramo simples
        self.assertEqual(self._d(False, 'RAISE', 0.0, r=0.10), 0.3)   # r<0.25 -> uniform(0.3,0.9)

    def test_fold_varia(self):
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.10), 0.08)  # insta-fold piso absoluto (_MIN_DELAY_S)
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.50), 0.5)   # normal: uniform(0.5,1.6)
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.90), 1.6)   # 'hmm': uniform(1.6,3.2)

    def test_simples_open_call(self):
        self.assertEqual(self._d(False, 'CALL', 0.0, r=0.10), 0.3)   # r<0.25 -> uniform(0.3,0.9)
        self.assertEqual(self._d(False, 'CALL', 0.0, r=0.50), 0.8)   # senão uniform(0.8,2.6)

    def test_limite_superior_das_faixas(self):
        self.assertEqual(self._d(True, 'CHECK', 0, r=0.10, u=1.0), 5.0)    # topo de uniform(3.4,5.0)
        self.assertEqual(self._d(False, 'FOLD', 2.0, r=0.10, u=1.0), 0.18)  # topo do insta-fold

    def test_case_insensitive_e_normalizacao(self):
        self.assertEqual(self._d(False, 'fold', 2.0, r=0.10), 0.08)    # lowercase 'fold' -> ramo FOLD (piso)
        self.assertEqual(self._d(False, 'all_in', 3.0, r=0.05), 3.6)   # 'all_in' -> ramo shove
        self.assertEqual(H.human_delay(False, None, None, rng=FakeRng(0.5)), 0.8)  # ação/tocall None ok


class EquivalenciaSuprema(unittest.TestCase):
    """A Suprema delega a human_timing -> MESMA distribuição p/ a mesma seed/entradas NO PRÉ-FLOP; no
    PÓS-FLOP impõe o PISO ≥3s como hard-gate de execução (I1, laudo 8c87740). Então a == piso(b)."""
    def test_identico_no_preflop_e_piso_no_posflop(self):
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
            viu_posflop_piso = False
            for args in casos:
                posflop = args[0]
                random.seed(20261126)
                a = suprema_agente._human_delay(*args)
                random.seed(20261126)
                b = H.human_delay(*args)
                esperado = suprema_agente._postflop_think_floor(b, posflop)   # I1: pré-flop=b; pós-flop=max(b,3)
                self.assertEqual(a, esperado, 'divergiu em %r: suprema=%s esperado=%s (human_timing=%s)'
                                 % (args, a, esperado, b))
                if posflop and b < suprema_agente.POSTFLOP_THINK_FLOOR_S:
                    viu_posflop_piso = True
                    self.assertEqual(a, suprema_agente.POSTFLOP_THINK_FLOOR_S)   # provou o hard-gate elevando
            self.assertTrue(viu_posflop_piso, 'nenhum caso pós-flop exerceu o piso (teste perdeu o ponto)')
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

    def test_mais_telas_decide_mais_rapido(self):
        base = H.human_delay(True, 'bet', 0, n_tables=1, rng=FakeRng(0.5, 0.5))   # pós-flop, 1 tela
        fast = H.human_delay(True, 'bet', 0, n_tables=8, rng=FakeRng(0.5, 0.5))   # 8 telas
        self.assertLess(fast, base)
        self.assertGreaterEqual(fast, H._MIN_DELAY_S)

    def test_piso_absoluto_em_muitas_telas(self):
        d = H.human_delay(False, 'call', 0, n_tables=50, rng=FakeRng(0.10, 0.0))  # base pequeno × 50 telas
        self.assertGreaterEqual(d, H._MIN_DELAY_S)

    def test_think_accel_factor_mais_ingreme_que_cursor(self):
        # o THINK cai MAIS rápido que o CURSOR (curva íngreme) p/ 2+ telas; 1 tela = cheio (1.0)
        self.assertEqual(H.think_accel_factor(1), 1.0)
        self.assertLess(H.think_accel_factor(2), H.accel_factor(2))     # think 0.45 < cursor 0.62
        self.assertLess(H.think_accel_factor(4), H.think_accel_factor(2))
        self.assertGreaterEqual(H.think_accel_factor(100), H._MIN_ACCEL)  # piso
        self.assertEqual(H.think_accel_factor(0), 1.0)                    # 0/None -> 1 tela

    def test_simetrico_poucas_telas_mais_lento(self):
        # Eduardo 04/12: MESMO spot/seed -> 1 tela pensa MAIS que 2, que pensa MAIS que 4 (desacelera
        # quando as telas CAEM; acelera quando sobem).
        mk = lambda n: H.human_delay(True, 'bet', 0, n_tables=n, rng=FakeRng(0.5, 0.5))
        t1, t2, t4 = mk(1), mk(2), mk(4)
        self.assertGreater(t1, t2)
        self.assertGreater(t2, t4)
        self.assertGreaterEqual(t1, 1.5)       # 1 tela: ritmo humano cheio (>= 1,5s no pós-flop)

    def test_quatro_mesas_segue_rapido(self):
        # 4 mesas: o think volta comprimido ao rápido (pós-flop mediano <= ~0,7s) — multi-mesa intacto.
        t4 = H.human_delay(True, 'bet', 0, n_tables=4, rng=FakeRng(0.5, 0.5))
        self.assertLessEqual(t4, 0.7)


if __name__ == '__main__':
    unittest.main()
