"""Binding roomID -> MESA REAL por VISÃO (OCR do ID no feltro). Prova, OFFLINE:
  (a) as mesas REAIS são localizadas pelo ID e casadas aos roomIDs (LCS, robusto a OCR fragmentado);
  (b) o LOBBY nunca vira mesa (não tem ID de mesa no feltro);
  (c) sala não localizada -> None (ABSTÉM), nunca coluna-chute;
  (d) o TileBinder PUBLICA os rects reais no suprema_click (geometria real do clique);
  (e) OCR REAL sobre os PNGs do fixture 28/11 (2, 3 e 4 mesas + Lobby) confirma (a)/(b).

Mantém os testes das funções PURAS herdadas (_mid_token/_matches/match_rooms_to_columns)."""
import os
import sys
import unittest

sys.path.insert(0, r"C:\Meus Projetos\Aplicativos\_repo_software")
import suprema_click as C
import suprema_tile_binder as B
from suprema_tile_binder import (_mid_token, _matches, match_rooms_to_columns, _lcs_len,
                                 cluster_fragments, boxes_from_fragments, match_rooms_to_boxes,
                                 rects_from_boxes, TileBinder)

FIXT = r"C:\Meus Projetos\Aplicativos\_repo_software\research\suprema_cocos\fixtures\multitable_2811"
FIXT_TILED = r"C:\Meus Projetos\Aplicativos\_repo_software\research\suprema_cocos\fixtures\tiled_2tables_2911"
# tokens da MESA (parte do meio do ID) lidos no feltro dos PNGs do fixture:
TOK_BATTLE = "99451007547"   # Mesa 9 Battle  (col esquerda)
TOK_PLUS = "99251007571"     # Mesa 7 Plus
TOK_BOUNTY = "32551007426"   # Mesa 1 Bounty  (col direita)


def _box(digits, x0, x1):
    return {"digits": digits, "x0": x0, "x1": x1, "cx": (x0 + x1) / 2.0}


# =============================== PURAS herdadas (compat) =========================================
class HerdadoPuro(unittest.TestCase):
    def test_mid_token(self):
        self.assertEqual(_mid_token("112314625_50050813539_172315"), "50050813539")
        self.assertEqual(_mid_token("14625_50813539_5"), "50813539")
        self.assertEqual(_mid_token(""), "")
        self.assertEqual(_mid_token(None), "")

    def test_matches_substring(self):
        self.assertTrue(_matches("112314625_50050813539_172315", "14625_50813539_5"))
        self.assertFalse(_matches("112314625_50050813539_172315", "14625_50813920_2"))

    def test_match_rooms_to_columns_unica(self):
        col_ids = {0: "112314625_50050813539_172315", 1: "112314625_11950813920_40847"}
        self.assertEqual(match_rooms_to_columns(col_ids, ["14625_50813539_5", "14625_50813920_2"]),
                         {"14625_50813539_5": 0, "14625_50813920_2": 1})


# =============================== PURAS novas (visão por ID) ======================================
class Lcs(unittest.TestCase):
    def test_subcadeia_comum(self):
        self.assertEqual(_lcs_len("99451007547", "xx9451007547156"), 10)   # perdeu 1 dígito na ponta
        self.assertEqual(_lcs_len("abc", ""), 0)
        self.assertEqual(_lcs_len("", "abc"), 0)

    def test_tokens_das_tres_mesas_sao_separaveis(self):
        # os 3 tokens reais têm LCS entre si < limiar (não casam cruzado) e == len consigo.
        for t in (TOK_BATTLE, TOK_PLUS, TOK_BOUNTY):
            self.assertEqual(_lcs_len(t, t), len(t))
        self.assertLess(_lcs_len(TOK_BATTLE, TOK_PLUS), B.MATCH_MIN_LCS)
        self.assertLess(_lcs_len(TOK_BATTLE, TOK_BOUNTY), B.MATCH_MIN_LCS)
        self.assertLess(_lcs_len(TOK_PLUS, TOK_BOUNTY), B.MATCH_MIN_LCS)


class Clustering(unittest.TestCase):
    def test_agrupa_por_x_e_ordena(self):
        frags = [("111222", 0.90, 0.97), ("111222333", 0.10, 0.22), ("777", 0.13, 0.16)]
        g = cluster_fragments(frags, gap=0.11)
        self.assertEqual(len(g), 2)
        self.assertLess(g[0]["cx"], g[1]["cx"])          # ordenado por cx
        self.assertIn("111222333", g[0]["digits"])       # concatena os fragmentos do grupo

    def test_lobby_e_ruido_curto_sao_filtrados(self):
        # "ID: 41157" do Lobby (5 díg.) + stacks curtos -> nenhum vira mesa (min_digits).
        frags = [("41157", 0.05, 0.10), ("462", 0.4, 0.42), ("559", 0.6, 0.62)]
        self.assertEqual(boxes_from_fragments(frags), [])

    def test_box_longo_vira_mesa(self):
        frags = [("112814625994510075", 0.12, 0.20), ("47156299", 0.20, 0.25)]
        boxes = boxes_from_fragments(frags)
        self.assertEqual(len(boxes), 1)
        self.assertGreaterEqual(len(boxes[0]["digits"]), B.MIN_ID_DIGITS)


class MatchBoxes(unittest.TestCase):
    def test_casa_por_lcs_unico_e_correto(self):
        boxes = [_box("112814625" + TOK_BATTLE + "156299", 0.12, 0.25),
                 _box("112814625" + TOK_PLUS + "52392", 0.52, 0.63),
                 _box("112814625" + TOK_BOUNTY + "497", 0.88, 0.99)]
        rooms = ["14625_%s_3" % TOK_PLUS, "14625_%s_9" % TOK_BATTLE, "14625_%s_1" % TOK_BOUNTY]
        m = match_rooms_to_boxes(boxes, rooms)
        self.assertEqual(m["14625_%s_9" % TOK_BATTLE], 0)
        self.assertEqual(m["14625_%s_3" % TOK_PLUS], 1)
        self.assertEqual(m["14625_%s_1" % TOK_BOUNTY], 2)

    def test_tolera_ocr_fragmentado(self):
        # box com dígito perdido na ponta (OCR) ainda casa pelo LCS.
        boxes = [_box("1128146259451007547156298", 0.12, 0.25)]   # '9451007547' (perdeu o 9 inicial)
        m = match_rooms_to_boxes(boxes, ["14625_%s_9" % TOK_BATTLE])
        self.assertEqual(m, {"14625_%s_9" % TOK_BATTLE: 0})

    def test_sala_desconhecida_nao_casa(self):
        boxes = [_box("112814625" + TOK_BATTLE + "1", 0.1, 0.25)]
        self.assertNotIn("14625_88888888888_1", match_rooms_to_boxes(boxes, ["14625_88888888888_1"]))

    def test_nunca_duas_salas_no_mesmo_box(self):
        boxes = [_box("112814625" + TOK_BATTLE, 0.1, 0.25)]
        m = match_rooms_to_boxes(boxes, ["14625_%s_1" % TOK_BATTLE, "14625_%s_2" % TOK_BATTLE])
        self.assertEqual(len(set(m.values())), len(m.values()))
        self.assertLessEqual(len(m), 1)


class MatchElimination(unittest.TestCase):
    """Completagem por ELIMINAÇÃO: quando #boxes == #salas e todas menos UMA já casaram forte, fecha a
    última mesa pelo ARGMAX ainda que a LCS fique 1 abaixo do limiar (OCR do ID apagado perde ~1 dígito).
    Reproduz o pixel real 28/11 e GARANTE que não casa ruído nem dispara em cenário ambíguo."""

    def test_fecha_ultima_mesa_abaixo_do_limiar_por_argmax(self):
        # box esquerdo casa 51063393 forte (LCS 7); box direito tem o ID apagado -> LCS 6 (<7).
        left = "1129146214625974720236974510633106339346346324"   # feltro OCR da Mesa 7 (torn 51063393)
        right = "11291462514625601560151062565211250625902"       # feltro OCR da Mesa 5 (torn 51062590)
        boxes = [_box(left, 0.0, 0.29), _box(right, 0.76, 1.0)]
        rooms = ["14625_51063393_7", "14625_51062590_5"]
        m = match_rooms_to_boxes(boxes, rooms)
        self.assertEqual(m["14625_51063393_7"], 0)        # esquerda (forte)
        self.assertEqual(m["14625_51062590_5"], 1)        # direita fechada por eliminação (argmax=6>=5)

    def test_nao_dispara_sem_contagem_igual(self):
        # 2 boxes, 3 salas: sobra >1 sala -> NÃO força (cenário caótico de table-move).
        left = "1129146214625974720236974510633106339346346324"
        right = "11291462514625601560151062565211250625902"
        boxes = [_box(left, 0.0, 0.29), _box(right, 0.76, 1.0)]
        rooms = ["14625_51063393_7", "14625_51062590_5", "14625_51062590_4"]
        m = match_rooms_to_boxes(boxes, rooms)
        self.assertEqual(m.get("14625_51063393_7"), 0)
        # 51062590_4 e _5 competem pelo mesmo box (mesmo torneio): guloso dá a UM; eliminação não roda
        # (sobra 1 sala e 0 boxes OU 2 salas e 1 box) -> no máx 1 dos dois 51062590 casa.
        n62 = sum(1 for r in ("14625_51062590_5", "14625_51062590_4") if r in m)
        self.assertLessEqual(n62, 1)

    def test_eliminacao_nao_casa_ruido_puro(self):
        # sala totalmente alheia (LCS ~1) NÃO é forçada mesmo sobrando 1 box (piso de evidência).
        boxes = [_box("112814625" + TOK_BATTLE + "9", 0.1, 0.4)]
        m = match_rooms_to_boxes(boxes, ["14625_88888888888_1"])
        self.assertNotIn("14625_88888888888_1", m)

    def test_eliminacao_respeita_argmax_tomado(self):
        # a sobra tem seu MELHOR box já TOMADO -> não força contra a evidência (fica sem casar/ABSTÉM).
        b_strong = _box("112814625" + TOK_BATTLE + "x", 0.0, 0.3)   # 51063393? não: Battle token
        b_other = _box("112814625" + TOK_PLUS + "y", 0.6, 0.9)
        # sala A casa forte com b_strong; sala B (mesmo token de A) teria argmax em b_strong (tomado),
        # não em b_other -> não deve ser forçada em b_other.
        rooms = ["14625_%s_1" % TOK_BATTLE, "14625_%s_2" % TOK_BATTLE]
        m = match_rooms_to_boxes([b_strong, b_other], rooms)
        # só a 1ª casa; a 2ª (argmax no box tomado) não é forçada no box livre errado.
        self.assertLessEqual(len(m), 1)


class RectsFromBoxes(unittest.TestCase):
    def test_tres_mesas_equilargas_centradas_no_cx(self):
        # centros bem dentro da janela (sem clamp de borda): cx 0.20, 0.50, 0.80 -> passo 0.30.
        boxes = [_box("x" * 12, 0.15, 0.25), _box("y" * 12, 0.45, 0.55), _box("z" * 12, 0.75, 0.85)]
        rects, n = rects_from_boxes(boxes)
        self.assertEqual(n, 3)
        for i, c in enumerate((0.20, 0.50, 0.80)):
            x0, w = rects[i]
            self.assertAlmostEqual(x0 + w / 2.0, c, delta=0.02)   # centrada no cx da mesa
            self.assertAlmostEqual(w, 0.30, delta=0.03)           # largura ~ passo (mesas equi-largas)

    def test_uma_mesa_nao_estima_passo(self):
        rects, n = rects_from_boxes([_box("x" * 12, 0.4, 0.5)])
        self.assertEqual((rects, n), ({}, 1))

    def test_clampa_nas_bordas(self):
        boxes = [_box("a" * 12, 0.0, 0.05), _box("b" * 12, 0.33, 0.40), _box("c" * 12, 0.95, 1.0)]
        rects, n = rects_from_boxes(boxes)
        for i in range(n):
            x0, w = rects[i]
            self.assertGreaterEqual(x0, 0.0)
            self.assertLessEqual(x0 + w, 1.0 + 1e-9)


# =============================== TileBinder (cache + publicação) =================================
class Binder(unittest.TestCase):
    HWND = 101

    def tearDown(self):
        C.clear_room_rects(self.HWND)

    @staticmethod
    def _boxes3():
        return [_box("112814625" + TOK_BATTLE + "9", 0.05, 0.30),
                _box("112814625" + TOK_PLUS + "7", 0.40, 0.66),
                _box("112814625" + TOK_BOUNTY + "1", 0.75, 0.99)]

    def _rooms3(self):
        return ["14625_%s_9" % TOK_BATTLE, "14625_%s_7" % TOK_PLUS, "14625_%s_1" % TOK_BOUNTY]

    def test_mapeia_e_publica_rect_real(self):
        calls = {"n": 0}

        def reader(hwnd):
            calls["n"] += 1
            return self._boxes3()
        b = TileBinder(self.HWND, reader=reader)
        b.ensure(self._rooms3())
        self.assertEqual(b.n_cols, 3)
        self.assertEqual(b.column_of("14625_%s_9" % TOK_BATTLE), 0)
        self.assertEqual(b.column_of("14625_%s_1" % TOK_BOUNTY), 2)
        # PUBLICOU rects reais no suprema_click -> table_rect_for_room usa a geometria REAL, não _tile_rect.
        self._orig = C.client_rect_screen
        C.client_rect_screen = lambda hwnd: (0, 0, 1662, 738)
        try:
            real = C.table_rect_for_room(self.HWND, 0, 3)
            tile = C._tile_rect(0, 0, 1662, 738, 0, 3)
            self.assertNotEqual(real, tile)               # mesa larga real != coluna retrato igual
            self.assertGreater(real[2], tile[2])          # a mesa real é MAIS LARGA que o retrato 9:16
        finally:
            C.client_rect_screen = self._orig

    def test_nao_bloqueante_ocr_vai_pra_background(self):
        # Eduardo 04/12 'ora clica ora morre': o OCR do binder (~8,8s) NÃO pode travar a decisão.
        # blocking=False dispara o OCR em BACKGROUND e devolve na hora; o mapa enche quando a thread acaba.
        import time, threading
        calls = {"n": 0}
        started = threading.Event()

        def reader(hwnd):
            calls["n"] += 1
            started.set()
            time.sleep(0.4)                              # OCR "lento"
            return self._boxes3()
        b = TileBinder(self.HWND, reader=reader)
        t0 = time.time()
        b.ensure(self._rooms3(), blocking=False)         # dispara background, NÃO espera o OCR
        self.assertLess(time.time() - t0, 0.2)           # retornou na hora (não bloqueou nos 0,4s)
        self.assertTrue(started.wait(2.0))               # o OCR rodou mesmo (em background)
        deadline = time.time() + 2.0
        while b.column_of("14625_%s_9" % TOK_BATTLE) is None and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(b.column_of("14625_%s_9" % TOK_BATTLE), 0)   # mapa enche após o background
        self.assertEqual(calls["n"], 1)
        b.ensure(self._rooms3(), blocking=False)         # COOLDOWN: fresco -> não re-OCR
        time.sleep(0.1)
        self.assertEqual(calls["n"], 1)

    def test_cache_nao_re_le_quando_estavel(self):
        calls = {"n": 0}

        def reader(hwnd):
            calls["n"] += 1
            return self._boxes3()
        b = TileBinder(self.HWND, reader=reader)
        b.ensure(self._rooms3())
        b.ensure(self._rooms3())
        self.assertEqual(calls["n"], 1)                   # grade estável -> 1 leitura só

    def test_keep_last_good_quando_ocr_pisca(self):
        seq = [self._boxes3(), []]                        # 2ª passada: OCR não achou mesa
        calls = {"n": 0}

        def reader(hwnd):
            i = calls["n"]
            calls["n"] += 1
            return seq[min(i, len(seq) - 1)]
        b = TileBinder(self.HWND, reader=reader, max_age=0.0)   # max_age=0 -> sempre re-lê
        b.ensure(self._rooms3())
        self.assertEqual(b.column_of("14625_%s_9" % TOK_BATTLE), 0)
        b.ensure(self._rooms3())                          # OCR vazio -> mantém o último bom
        self.assertEqual(b.column_of("14625_%s_9" % TOK_BATTLE), 0)

    def test_grade_encolheu_clampa_coluna_fora_de_alcance(self):
        # 3 mesas -> 2 (a Bounty bustou). A sala que era col2 e some fica SEM coluna (None), não bate
        # fora do último tile.
        full = self._boxes3()
        shrunk = full[:2]                                 # só Battle+Plus (2 mesas)
        calls = {"n": 0}

        def reader(hwnd):
            i = calls["n"]
            calls["n"] += 1
            return full if i == 0 else shrunk
        b = TileBinder(self.HWND, reader=reader, max_age=0.0)
        b.ensure(self._rooms3())
        self.assertEqual(b.column_of("14625_%s_1" % TOK_BOUNTY), 2)
        b.ensure(self._rooms3())                          # evento atrasado da Bounty ainda chega
        self.assertEqual(b.n_cols, 2)
        self.assertIsNone(b.column_of("14625_%s_1" % TOK_BOUNTY))   # fora de alcance -> None (ABSTÉM)
        self.assertEqual(b.column_of("14625_%s_9" % TOK_BATTLE), 0)

    def test_sala_sem_casar_abstem(self):
        def reader(hwnd):
            return self._boxes3()
        b = TileBinder(self.HWND, reader=reader)
        b.ensure(self._rooms3() + ["14625_70000000000_5"])
        self.assertIsNone(b.column_of("14625_70000000000_5"))       # não localizada -> None

    def test_sem_mesa_nenhuma_desde_o_inicio_abstem_tudo(self):
        b = TileBinder(self.HWND, reader=lambda hwnd: [])
        b.ensure(self._rooms3())
        for r in self._rooms3():
            self.assertIsNone(b.column_of(r))
        # sem rects publicados -> suprema_click NÃO tem geometria real p/ esta janela (cai no _tile_rect)
        self.assertIsNone(C.real_rect_frac(self.HWND, 0, 3))


# =============================== OCR REAL sobre os PNGs do fixture ===============================
def _has_tesseract():
    try:
        import pytesseract  # noqa: F401
    except Exception:
        return False
    return (os.path.exists(r"C:\Program Files\Tesseract-OCR\tesseract.exe") or
            os.path.exists(r"C:\Users\tacao\AppData\Local\Programs\Tesseract-OCR\tesseract.exe"))


@unittest.skipUnless(_has_tesseract() and os.path.isdir(FIXT), "requer Tesseract + fixtures do 28/11")
class OcrReal(unittest.TestCase):
    """VISÃO REAL (não mock): roda detect_table_boxes sobre os PNGs capturados ao vivo 28/11."""

    def _boxes(self, name):
        from PIL import Image
        return B.detect_table_boxes(Image.open(os.path.join(FIXT, name)))

    def test_janela_3_mesas_casadas_e_sem_lobby(self):
        boxes = self._boxes("janela_completa.png")
        self.assertEqual(len(boxes), 3)                   # 3 mesas largas, Lobby fechado
        rooms = ["14625_%s_9" % TOK_BATTLE, "14625_%s_7" % TOK_PLUS, "14625_%s_1" % TOK_BOUNTY]
        m = match_rooms_to_boxes(boxes, rooms)
        self.assertEqual(m["14625_%s_9" % TOK_BATTLE], 0)   # Battle à esquerda
        self.assertEqual(m["14625_%s_7" % TOK_PLUS], 1)
        self.assertEqual(m["14625_%s_1" % TOK_BOUNTY], 2)   # Bounty à direita

    def test_quatro_telas_mesas_localizadas(self):
        boxes = self._boxes("quatro_telas_1662x738.png")
        self.assertGreaterEqual(len(boxes), 3)
        m = match_rooms_to_boxes(boxes, ["14625_%s_9" % TOK_BATTLE, "14625_%s_7" % TOK_PLUS,
                                         "14625_%s_1" % TOK_BOUNTY])
        self.assertEqual(len(m), 3)                        # as 3 mesas visíveis casam
        self.assertEqual(len(set(m.values())), 3)          # colunas distintas

    def test_duas_mesas_localizadas(self):
        boxes = self._boxes("duas_mesas_direita.png")
        self.assertEqual(len(boxes), 2)
        m = match_rooms_to_boxes(boxes, ["14625_%s_7" % TOK_PLUS, "14625_%s_1" % TOK_BOUNTY])
        self.assertEqual(m["14625_%s_7" % TOK_PLUS], 0)     # Plus à esquerda
        self.assertEqual(m["14625_%s_1" % TOK_BOUNTY], 1)   # Bounty à direita

    def test_lobby_puro_nao_vira_mesa(self):
        self.assertEqual(self._boxes("coluna0_eh_lobby.png"), [])   # Lobby NÃO tem ID de mesa


@unittest.skipUnless(_has_tesseract() and os.path.isdir(FIXT_TILED),
                     "requer Tesseract + fixture tilado 29/11")
class OcrRealTiled(unittest.TestCase):
    """PIXEL REAL do bug-alvo: 2 mesas TILADAS numa única janela OS (795x707), torneios distintos.
    Mesa 7 (torn 51063393) à ESQUERDA, Mesa 5 (torn 51062590) à DIREITA. Prova a separação em 2
    colunas, a leitura dos 2 IDs do feltro e o binding roomID->coluna correto (esq=0, dir=1) — com a
    completagem por eliminação resgatando a mesa da direita (ID apagado -> OCR perde 1 dígito)."""

    def _boxes(self, name):
        from PIL import Image
        return B.detect_table_boxes(Image.open(os.path.join(FIXT_TILED, name)))

    def test_duas_mesas_tiladas_bind_esq_dir(self):
        boxes = self._boxes("conta_2mesas_tiladas.png")
        self.assertEqual(len(boxes), 2)                              # 2 colunas separadas no pixel real
        self.assertLess(boxes[0]["cx"], 0.5)                        # mesa esquerda
        self.assertGreater(boxes[1]["cx"], 0.5)                     # mesa direita
        rooms = ["14625_51063393_7", "14625_51062590_5"]           # stream: Mesa7 esq, Mesa5 dir
        m = match_rooms_to_boxes(boxes, rooms)
        self.assertEqual(m.get("14625_51063393_7"), 0)             # Mesa 7 -> coluna 0 (esquerda)
        self.assertEqual(m.get("14625_51062590_5"), 1)             # Mesa 5 -> coluna 1 (direita)
        self.assertEqual(len(m), 2)                                 # AMBAS as mesas casam (joga as 2)

    def test_binder_publica_duas_colunas(self):
        boxes = self._boxes("conta_2mesas_tiladas.png")
        b = TileBinder(123, reader=lambda hwnd: boxes)
        rooms = ["14625_51063393_7", "14625_51062590_5"]
        b.ensure(rooms)
        try:
            self.assertEqual(b.n_cols, 2)                           # 2 tiles reais (não 1 -> fim do m0/1)
            self.assertEqual(b.column_of("14625_51063393_7"), 0)
            self.assertEqual(b.column_of("14625_51062590_5"), 1)
        finally:
            C.clear_room_rects(123)


if __name__ == "__main__":
    unittest.main()
