"""Testes de GradeStore.import_day — importação NÃO-destrutiva da grade online, que
preserva o planejamento manual (seleção/participar, edições, status/progresso)."""
import unittest

import grade_store as gs
import suprema_grade_online as sg

DATE = "2026-12-15"


def _items(n=None):
    rows = __import__("json").load(open(
        __import__("os").path.join(__import__("os").path.dirname(__file__),
                                   "fixtures", "suprema_mtt", "mtt_2026-12-15.json"),
        encoding="utf-8"))["data"]
    items, _ = sg.normalize(rows)
    return items if n is None else items[:n]


class TestImportDay(unittest.TestCase):
    def test_importa_todos(self):
        st = gs.GradeStore()
        items = _items()
        r = st.import_day(DATE, items)
        self.assertEqual(len(r["added"]), len(items))
        self.assertEqual(r["kept"], 0)
        self.assertEqual(len(st.list(DATE)), len(items))

    def test_reimport_idempotente(self):
        st = gs.GradeStore()
        items = _items(10)
        st.import_day(DATE, items)
        r2 = st.import_day(DATE, items)
        self.assertEqual(len(r2["added"]), 0)
        self.assertEqual(r2["kept"], 10)
        self.assertEqual(len(st.list(DATE)), 10)   # não duplica

    def test_preserva_selecao_manual_participar(self):
        st = gs.GradeStore()
        items = _items(5)
        st.import_day(DATE, items)
        # Eduardo seleciona um torneio p/ participar (auto_join=True)
        tid = st.list(DATE)[0]["id"]
        st.update(tid, {"auto_join": True})
        st.import_day(DATE, items)                  # reimporta
        self.assertTrue(st.get(tid)["auto_join"])   # seleção preservada
        self.assertEqual(len(st.list(DATE)), 5)

    def test_remove_importado_que_sumiu(self):
        st = gs.GradeStore()
        items = _items(5)
        st.import_day(DATE, items)
        r = st.import_day(DATE, items[:3])          # grade nova sem os 2 últimos
        self.assertEqual(len(r["removed"]), 2)
        self.assertEqual(len(st.list(DATE)), 3)

    def test_nao_remove_manual_nem_em_execucao(self):
        st = gs.GradeStore()
        items = _items(5)
        st.import_day(DATE, items)
        rows = st.list(DATE)
        st.mark(rows[0]["id"], gs.IGNORADO)         # override manual
        st.update(rows[1]["id"], {"status": gs.EM_EXECUCAO})
        r = st.import_day(DATE, [])                 # grade nova VAZIA
        self.assertEqual(len(r["removed"]), 3)      # só os 3 intocados saem
        ids = {t["id"] for t in st.list(DATE)}
        self.assertIn(rows[0]["id"], ids)           # manual fica
        self.assertIn(rows[1]["id"], ids)           # em execução fica

    def test_nao_mexe_em_torneio_cadastrado_a_mao(self):
        st = gs.GradeStore()
        manual_id = st.add({"name": "Meu torneio", "platform": "Suprema", "date": DATE,
                            "time": "20:00"})       # cadastrado à mão (imported=False)
        st.import_day(DATE, [])                     # import vazio não pode removê-lo
        self.assertIsNotNone(st.get(manual_id))

    def test_completa_campos_vazios_sem_sobrescrever(self):
        st = gs.GradeStore()
        # torneio pré-existente casando por (platform, name, time), sem band/gtd
        st.add({"name": "#FS Bounty", "platform": "Suprema", "date": DATE, "time": "11:00",
                "imported": True, "buyin": 55})
        item = [x for x in _items() if x["name"] == "#FS Bounty"][0]
        st.import_day(DATE, [item])
        got = [t for t in st.list(DATE) if t["name"] == "#FS Bounty"]
        self.assertEqual(len(got), 1)              # casou, não duplicou
        self.assertEqual(got[0]["band"], "LOW")    # completou campo vazio
        self.assertTrue(got[0]["serie"])


if __name__ == "__main__":
    unittest.main()
