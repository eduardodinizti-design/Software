"""F29 — filtro de TIPO (chips multisseleção) da Grade do Dia do cockpit.

Duas naturezas, porque o filtro vive em duas camadas:

  (1) ALIMENTAÇÃO (Python): os rótulos de TIPO e a FAIXA (band) que viram os chips
      e a coluna Faixa nascem em `suprema_grade_online` (_type_label / band_for).
      Aqui provamos a classificação e as BORDAS dos limiares sobre o fixture real.

  (2) FILTRAGEM (JS embarcado em painel_cockpit.html): gradeFilter / gradeTypes /
      renderTypeFilter. Não dá para importar em Python; então um harness Node
      (f29_type_filter_harness.js) EXTRAI o bloco real do HTML e o executa num
      sandbox mínimo. O teste roda o harness e exige exit 0. Se Node não existir
      no ambiente de homologação, a classe JS é pulada (skip) — a camada (1) e o
      próprio harness continuam como prova offline reproduzível.

Offline, puro, sem rede, sem GUI. `python -I -m pytest test_f29_filtro_tipo.py`.
"""
import json
import os
import shutil
import subprocess
import unittest

import suprema_grade_online as sg

_HERE = os.path.dirname(os.path.abspath(__file__))
_HTML = os.path.join(_HERE, "painel_cockpit.html")
_HARNESS = os.path.join(_HERE, "f29_type_filter_harness.js")
_FIX = os.path.join(_HERE, "fixtures", "suprema_mtt", "mtt_2026-12-15.json")


def _rows():
    with open(_FIX, encoding="utf-8") as f:
        return json.load(f)["data"]


# ---------------------------------------------------------------------------
# (1) ALIMENTAÇÃO — classificação de TIPO e FAIXA que alimentam os chips/coluna
# ---------------------------------------------------------------------------
class TestFeedBandLimiares(unittest.TestCase):
    """Bordas dos limiares de buy-in (R$) — Micro <=40, Low 41..80, Acima >80."""

    def test_borda_micro_low(self):
        self.assertEqual(sg.band_for(39.99), "MICRO")
        self.assertEqual(sg.band_for(40), "MICRO")       # borda superior do MICRO (inclusiva)
        self.assertEqual(sg.band_for(40.01), "LOW")      # logo acima já é LOW

    def test_borda_low_acima(self):
        self.assertEqual(sg.band_for(41), "LOW")
        self.assertEqual(sg.band_for(80), "LOW")         # borda superior do LOW (inclusiva)
        self.assertEqual(sg.band_for(80.01), "ACIMA")    # logo acima já é ACIMA
        self.assertEqual(sg.band_for(81), "ACIMA")

    def test_buyin_invalido_vira_vazio(self):
        # buy-in ausente/lixo => band "" (o chip de Faixa simplesmente não casa)
        self.assertEqual(sg.band_for(None), "")
        self.assertEqual(sg.band_for("lixo"), "")

    def test_constantes_sao_a_decisao_do_eduardo(self):
        # protege a decisão (15/12): se alguém mexer nos limiares, o teste acusa.
        self.assertEqual(sg.BAND_MICRO_MAX, 40)
        self.assertEqual(sg.BAND_LOW_MAX, 80)


class TestFeedTypeLabel(unittest.TestCase):
    """Rótulos de TIPO que viram os chips do F29 (Regular/PKO/Mystery/Turbo/Hyper)."""

    def test_mystery_tem_prioridade(self):
        # 'mystery' no nome manda mesmo com isKO — é o primeiro ramo.
        self.assertEqual(sg._type_label({"name": "Mystery Bounty", "isKO": 1}), "Mystery")

    def test_isko_vira_pko(self):
        self.assertEqual(sg._type_label({"name": "FS Bounty", "isKO": 1}), "PKO")
        self.assertEqual(sg._type_label({"name": "FS Bounty", "isKO": True}), "PKO")

    def test_hyper_e_turbo_pelo_nome(self):
        self.assertEqual(sg._type_label({"name": "Super Hyper"}), "Hyper")
        self.assertEqual(sg._type_label({"name": "Turbo Deep"}), "Turbo")
        # hyper vence turbo (ordem dos ramos) quando ambos aparecem
        self.assertEqual(sg._type_label({"name": "Turbo Hyper"}), "Hyper")

    def test_default_regular(self):
        self.assertEqual(sg._type_label({"name": "Step SPT"}), "Regular")
        self.assertEqual(sg._type_label({}), "Regular")

    def test_fixture_real_so_tem_tipos_conhecidos(self):
        # os chips derivam de t.type; garante que a grade real não gera tipo surpresa.
        items, _ = sg.normalize(_rows())
        tipos = {it["type"] for it in items}
        self.assertTrue(tipos)
        self.assertTrue(tipos.issubset({"Regular", "PKO", "Mystery", "Turbo", "Hyper"}),
                        "tipos inesperados na grade real: %r" % (tipos,))


# ---------------------------------------------------------------------------
# (2) FILTRAGEM — JS embarcado, via harness Node sobre o HTML real
# ---------------------------------------------------------------------------
@unittest.skipUnless(shutil.which("node"), "Node ausente: harness JS do F29 pulado")
class TestJsFilterHarness(unittest.TestCase):
    def test_harness_passa_sobre_html_real(self):
        self.assertTrue(os.path.exists(_HARNESS), "harness JS não encontrado")
        self.assertTrue(os.path.exists(_HTML), "painel_cockpit.html não encontrado")
        proc = subprocess.run(
            [shutil.which("node"), _HARNESS, _HTML],
            capture_output=True, text=True, timeout=60,
        )
        out = (proc.stdout or "").strip().splitlines()
        payload = json.loads(out[-1]) if out else {}
        self.assertEqual(
            proc.returncode, 0,
            "harness F29 falhou: rc=%s payload=%s stderr=%s"
            % (proc.returncode, payload, proc.stderr),
        )
        self.assertTrue(payload.get("ok"), payload)
        # cobre as 10 asserções do harness (deriva/vazio-passa-tudo/um-tipo/união/
        # bucket—/ausente/coexiste-faixa/limpa-morta/chip-on/grade-vazia)
        self.assertEqual(payload.get("total"), payload.get("passed"))
        self.assertGreaterEqual(payload.get("total", 0), 10)


if __name__ == "__main__":
    unittest.main()
