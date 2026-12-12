"""Testes dos detectores de registro da Suprema contra FRAMES REAIS (Plus 15, 02/12)."""
import os
import unittest

import cv2

import suprema_registro as SR

CAPS = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                    "research", "suprema_cocos", "caps_plus_0212")


def _load(name):
    p = os.path.join(CAPS, name)
    img = cv2.imread(p)
    assert img is not None, "fixture ausente: %s" % p
    return img


class DetalheModalTests(unittest.TestCase):
    def test_registrar_e_laranja_acionavel(self):
        f = _load("plus_detalhe_registrar.png")
        self.assertTrue(SR.detail_open(f))
        c = SR.classify_registration(f)
        self.assertEqual(c['state'], 'actionable')
        self.assertEqual(c['pill']['color'], 'orange')
        self.assertAlmostEqual(c['pill']['fx'], 0.5, delta=0.12)   # centralizado
        self.assertGreater(c['pill']['fy'], 0.80)                   # rodapé

    def test_entrar_e_laranja_acionavel(self):
        f = _load("plus_entrar_state.png")
        self.assertTrue(SR.detail_open(f))
        c = SR.classify_registration(f)
        self.assertEqual(c['state'], 'actionable')
        self.assertEqual(c['pill']['color'], 'orange')

    def test_desregistrar_e_vermelho_inscrito(self):
        f = _load("plus_pos_registro_desregistrar.png")
        self.assertTrue(SR.detail_open(f))
        c = SR.classify_registration(f)
        self.assertEqual(c['state'], 'registered')          # VERMELHO = já inscrito (não clicar!)
        self.assertEqual(c['pill']['color'], 'red')


class MesaNaoEhModalTests(unittest.TestCase):
    def test_mesa_sitout_nao_e_modal_mas_tem_estou_de_volta(self):
        f = _load("mesa_sitout_estou_de_volta.png")
        self.assertFalse(SR.detail_open(f))                 # mesa, não modal de detalhes
        b = SR.find_estou_de_volta(f)
        self.assertIsNotNone(b)                             # botão verde canto inf. direito
        self.assertGreater(b['fx'], 0.60)

    def test_mesa_ativa_3botoes_sem_falso_positivo(self):
        f = _load("mesa_ativo_3botoes.png")
        self.assertFalse(SR.detail_open(f))                 # Desistir/Aumentar nas laterais, não centro
        # 'Pagar X BB' é verde mas CENTRALIZADO -> não pode virar falso 'Estou de volta'
        self.assertIsNone(SR.find_estou_de_volta(f))


if __name__ == "__main__":
    unittest.main()
