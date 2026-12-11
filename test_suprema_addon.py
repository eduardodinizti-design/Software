"""Regressão do detector de ADD-ON/re-entrada da Suprema (Eduardo 24/11). Fixtures = frames REAIS
capturados ao vivo: `drawer_clipped.png` (drawer de add-on presente, botão vermelho CORTADO pela
janela estreita) e `mesa_sem_drawer.png` (mesa normal, sem drawer). Pula se não houver tesseract
(o detector usa OCR p/ o padrão "Entradas X/Y")."""
import os
import unittest

import cv2

import suprema_addon as A

_FIX = os.path.join(os.path.dirname(__file__), "fixtures", "suprema_addon")
_HAS_TESS = any(os.path.exists(p) for p in (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe"))


@unittest.skipUnless(_HAS_TESS, "tesseract não instalado (detector usa OCR)")
class TestSupremaAddon(unittest.TestCase):
    def _load(self, name):
        path = os.path.join(_FIX, name)
        if not os.path.exists(path):
            self.skipTest("fixture ausente (PNG gitignored): %s" % name)
        img = cv2.imread(path)
        self.assertIsNotNone(img, "fixture ilegível: %s" % name)
        return img

    def test_drawer_detectado_e_marcado_cortado(self):
        d = A.detect_addon(self._load("drawer_clipped.png"))
        self.assertTrue(d["detected"], "o drawer de add-on deve ser detectado")
        self.assertTrue(d["clipped"], "o botão está cortado pela janela estreita -> clipped")
        self.assertFalse(d["clickable"], "cortado -> NÃO clicável (não clica na beirada)")
        self.assertIsNotNone(d["confirm"])

    def test_mesa_normal_nao_dispara(self):
        d = A.detect_addon(self._load("mesa_sem_drawer.png"))
        self.assertFalse(d["detected"], "mesa sem drawer NÃO pode dar falso-positivo")
        self.assertFalse(d["clickable"])


class TestAddonTextSignal(unittest.TestCase):
    """FIX-5 (11/12): o ratio "X/Y" SOZINHO nunca pode virar sinal de add-on. Testa a
    assinatura de TEXTO pura (sem OCR -> não pula por falta de tesseract). Fecha o
    falso-positivo "15/16" ([[nvt-addon-falso-positivo-ratio-0212]]) sem regredir o drawer
    real, cujo OCR lê só o ratio + o custo (fixture drawer_clipped.png = "1.932/2.22 ... 30,00")."""

    def test_ratio_sozinho_NAO_dispara(self):
        for t in ("15/16", "mesas 15/16", "registro 15 / 16", "1.932/2.223",
                  "torneio 1.932/2.223", "nivel 15/30", "blinds 15/30"):
            self.assertFalse(A._addon_text_signal(t),
                             "ratio solto NÃO pode sinalizar add-on: %r" % t)

    def test_keyword_dispara(self):
        for t in ("entradas 1.932/2.223", "re-entrada", "reentrada disponivel",
                  "add-on", "addon 30,00", "entrada adicional", "recompra opcional"):
            self.assertTrue(A._addon_text_signal(t), "keyword do drawer deve sinalizar: %r" % t)

    def test_ratio_ancorado_por_custo_dispara(self):
        # drawer real: OCR perde a keyword "Entradas", mas lê o ratio E o custo "30,00"
        self.assertTrue(A._addon_text_signal("nees jjstones 37.2 bb 1.932/2.22 @ 30,00"))
        self.assertTrue(A._addon_text_signal("1.932/2.223 30,00"))

    def test_so_custo_ou_vazio_nao_dispara(self):
        for t in ("", "jjstones 37.2 bb", "30,00", "saldo 1.234,00", "pote 150,00"):
            self.assertFalse(A._addon_text_signal(t), "sem keyword e sem ratio+custo: %r" % t)


if __name__ == "__main__":
    unittest.main()
