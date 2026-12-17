"""F28 — testes do juiz de casamento grade↔cartão do lobby (PURO). Foca a regra do Eduardo:
nome+buy-in+horário; >1 candidato = ambiguous (NÃO clica); nunca por posição."""
import unittest

from suprema_lobby_match import match_lobby_card


def _card(name, buyin, time=None):
    return {'name': name, 'buyin': buyin, 'time': time}


class MatchLobbyCardTests(unittest.TestCase):
    def test_casa_por_nome_normalizado_e_buyin(self):
        # grade "Step SPT Foz" × cartão "Step SPT - Foz" (pontuação difere) + buy-in bate.
        cards = [_card('Step SPT - Foz', 1), _card('Plus+SPT', 5)]
        r = match_lobby_card({'name': 'Step SPT Foz', 'buyin': 1}, cards)
        self.assertEqual(r['status'], 'matched')
        self.assertEqual(r['card']['name'], 'Step SPT - Foz')

    def test_buyin_diferente_nao_casa(self):
        cards = [_card('Step SPT - Foz', 5)]
        r = match_lobby_card({'name': 'Step SPT Foz', 'buyin': 1}, cards)
        self.assertEqual(r['status'], 'not_found')

    def test_nomes_repetidos_sem_desempate_e_ambiguo(self):
        # 8× "#FS Plus" no mesmo buy-in, sem horário -> NÃO clica.
        cards = [_card('#FS Plus', 5) for _ in range(8)]
        r = match_lobby_card({'name': '#FS Plus', 'buyin': 5}, cards)
        self.assertEqual(r['status'], 'ambiguous')
        self.assertEqual(len(r['candidates']), 8)
        self.assertIsNone(r['card'])

    def test_horario_desempata_nomes_repetidos(self):
        cards = [_card('#FS Plus', 5, '19:00'), _card('#FS Plus', 5, '21:00')]
        r = match_lobby_card({'name': '#FS Plus', 'buyin': 5, 'time': '21:03'}, cards)
        self.assertEqual(r['status'], 'matched')
        self.assertEqual(r['card']['time'], '21:00')

    def test_horario_empatado_continua_ambiguo(self):
        # dois cartões mesmo nome, mesmo buy-in, MESMO horário -> indivisível.
        cards = [_card('#FS Plus', 5, '19:00'), _card('#FS Plus', 5, '19:00')]
        r = match_lobby_card({'name': '#FS Plus', 'buyin': 5, 'time': '19:00'}, cards)
        self.assertEqual(r['status'], 'ambiguous')

    def test_nao_achou(self):
        cards = [_card('Omax PKO', 10)]
        r = match_lobby_card({'name': '#FS Plus', 'buyin': 5}, cards)
        self.assertEqual(r['status'], 'not_found')

    def test_casa_so_por_horario_quando_nome_diverge(self):
        # nome do cartão ilegível/diferente, mas buy-in + horário batem e é único.
        cards = [_card('????', 5, '20:00'), _card('Outro', 30, '20:00')]
        r = match_lobby_card({'name': '#FS Plus', 'buyin': 5, 'time': '20:02'}, cards)
        self.assertEqual(r['status'], 'matched')
        self.assertEqual(r['card']['buyin'], 5)

    def test_lista_vazia(self):
        self.assertEqual(match_lobby_card({'name': 'X', 'buyin': 5}, [])['status'], 'not_found')


if __name__ == '__main__':
    unittest.main()
