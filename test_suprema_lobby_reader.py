"""F28 — testes do leitor OCR dos cartões do lobby. Os parsers são PUROS; a leitura real
roda sobre a fixture lobby_01.png (skip se tesseract/PIL ausentes) e é cruzada com o
ground-truth visível. Integração: a saída do leitor alimenta o juiz sem afrouxar."""
import os
import unittest

import suprema_lobby_reader as R
from suprema_lobby_match import match_lobby_card

FIX = os.path.join('research', 'suprema_cocos', 'fixtures', 'lobby_1712', 'lobby_01.png')


class ParserTests(unittest.TestCase):
    def test_parse_money(self):
        self.assertEqual(R.parse_money('50'), 50)
        self.assertEqual(R.parse_money('50k'), 50_000)
        self.assertEqual(R.parse_money('1M'), 1_000_000)
        self.assertEqual(R.parse_money('50.'), 50)      # tesseract às vezes cola um ponto
        self.assertIsNone(R.parse_money(''))
        self.assertIsNone(R.parse_money('abc'))

    def test_parse_count(self):
        self.assertEqual(R.parse_count('12/34'), (12, 34))
        self.assertEqual(R.parse_count('219/37'), (219, 37))  # ruído de ícone à esquerda ainda parseia
        self.assertIsNone(R.parse_count('sem barra'))

    def test_sem_tesseract_nao_quebra(self):
        # _ocr injetado que não tem Output -> degrada p/ [] sem lançar.
        class _Bad:  # noqa
            pass
        self.assertEqual(R.read_cards(b'not an image', _ocr=_Bad()), [])


def _tess_ok():
    try:
        import PIL  # noqa
        import pytesseract  # noqa
    except Exception:
        return False
    return R._tess() is not None and os.path.exists(FIX)


@unittest.skipUnless(_tess_ok(), 'tesseract/PIL/fixture ausentes')
class LiveFixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from PIL import Image
        cls.cards = R.read_cards(Image.open(FIX).convert('RGB'))

    def _by_buyin(self, b):
        return next((c for c in self.cards if c['buyin'] == b), None)

    def test_acha_os_dois_cartoes(self):
        self.assertGreaterEqual(len(self.cards), 2)
        self.assertIsNotNone(self._by_buyin(1))
        self.assertIsNotNone(self._by_buyin(5))

    def test_card1_campos(self):
        c = self._by_buyin(1)
        self.assertEqual(c['gtd'], 50)
        self.assertEqual(c['field'], 34)                  # field (depois da barra) é confiável
        self.assertIn('foz', (c['name'] or '').lower())   # "Step SPT - Foz"

    def test_card2_gtd_e_field(self):
        c = self._by_buyin(5)
        self.assertEqual(c['gtd'], 50_000)                # "50k"
        self.assertEqual(c['field'], 37)                  # "19/37" -> field 37
        self.assertIn('spt', (c['name'] or '').lower())   # "Plus+SPT" (OCR "PlustSPT")

    def test_registered_nunca_confiavel(self):
        # a contagem traz artefato do ícone -> 'registered' jamais é marcado confiável.
        for c in self.cards:
            self.assertFalse(c['registered_trusted'])

    def test_leitor_alimenta_o_juiz_matched(self):
        # entrada da grade real (buy-in 1) casa com o cartão lido, sem afrouxar.
        r = match_lobby_card({'name': 'Step SPT Foz', 'buyin': 1}, self.cards)
        self.assertEqual(r['status'], 'matched')
        self.assertEqual(r['card']['buyin'], 1)

    def test_juiz_aborta_em_ambiguidade_da_leitura(self):
        # DOIS cartões lidos com o MESMO nome+buy-in e sem horário p/ desempatar -> ambiguous.
        c1 = self._by_buyin(1)
        dup = self.cards + [dict(c1)]                      # clona o Step SPT Foz (buy-in 1)
        r = match_lobby_card({'name': 'Step SPT Foz', 'buyin': 1}, dup)
        self.assertEqual(r['status'], 'ambiguous')


if __name__ == '__main__':
    unittest.main()
