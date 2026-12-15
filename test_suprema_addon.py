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


class TestAddonTextSignature(unittest.TestCase):
    """FIX-5 (FP 02/12 'add-on 15/16'): a assinatura textual exige KEYWORD do drawer; o padrão
    numérico "X/Y" sozinho NÃO dispara. Puro (sem OCR/tesseract/PNG) — roda sempre no laboratório."""

    def test_ratio_sozinho_NAO_dispara(self):
        # FIX-5: ratio "X/Y" SEM keyword e SEM custo nunca é assinatura (o FP "15/16" de late-reg).
        for txt in ("15/16", "late reg 15/16", "mesas 3/4 jogadores 150/160",
                    "nivel 12 00:15 / 16:00", "1.932/2.223"):
            self.assertFalse(A.addon_text_signature(txt),
                             "ratio sem keyword/custo NÃO pode ser assinatura de add-on: %r" % txt)

    def test_ratio_COM_custo_dispara(self):
        # drawer REAL quando o OCR da keyword falha: ratio "X/Y" + custo "NN,NN" juntos.
        for txt in ("nees jjstones 37.2 bb { 1.932/2.22 n , @ 30,00 , q",   # OCR real do drawer_clipped
                    "15/16 custo 30,00", "2/3 30,00"):
            self.assertTrue(A.addon_text_signature(txt),
                            "ratio + custo é a assinatura estrutural do drawer: %r" % txt)

    def test_keyword_dispara(self):
        # drawer: a keyword âncora o sinal (com ou sem o ratio ao lado)
        for txt in ("entradas 1.932/2.223", "entradas 15/16", "add-on 30,00",
                    "re-entrada", "reentrada disponivel", "adicional 30,00", "opcional"):
            self.assertTrue(A.addon_text_signature(txt),
                            "keyword de add-on deve ser assinatura: %r" % txt)

    def test_custo_sozinho_NAO_dispara(self):
        # só o custo (sem ratio e sem keyword) não basta
        for txt in ("30,00", "saldo 1.234,56", "pote 1200 call 300 raise", "", "   ", None):
            self.assertFalse(A.addon_text_signature(txt))


if __name__ == "__main__":
    unittest.main()
