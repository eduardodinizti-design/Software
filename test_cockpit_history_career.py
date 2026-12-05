"""TRAVA das telas HISTÓRICO + CARREIRA do cockpit (painel_cockpit._history / _career).

OFFLINE e DETERMINÍSTICO: monta linhas sintéticas com datas em dias/meses diferentes e injeta
`today` nos helpers (padrão de _period_rows(today=...)). Cobre:
  - _history separa os períodos certos (hoje vs ontem vs semana vs semana_ant vs mês vs mês_ant vs
    d30 vs d30_ant), intervalos não se sobrepõem, e o shape {label, kpis} bate com _kpis.
  - _career computa torneios/lucro/vitorias/ft/por_mes/maior_volume_diario/extremos corretos; None
    quando falta dado.
  - build_data continua com as chaves ANTIGAS (periods/agent/generated_at/scope) + as NOVAS
    (history/career) — ZERO regressão de contrato.
"""
import unittest

import painel_cockpit as pc


def _row(date, **kw):
    """Linha mínima no schema de session_summary (event=tournament_end p/ passar no load_rows real,
    aqui irrelevante pois passamos as linhas direto)."""
    r = dict(event="tournament_end", date=date, ts=date + "T12:00:00", room="Suprema")
    r.update(kw)
    return r


class HistoryCase(unittest.TestCase):

    TODAY = "2026-11-26"   # quinta-feira

    def rows(self):
        return [
            _row("2026-11-26", invested=100.0, prize=300.0, profit=200.0, rank=1,
                 field=172, itm=True, reached_ft=True),   # hoje
            _row("2026-11-25", invested=50.0, prize=0.0, profit=-50.0, rank=40,
                 field=88, itm=False),                    # ontem (e dentro de semana)
            _row("2026-11-21", invested=75.0, prize=135.0, profit=60.0, rank=5,
                 field=71, itm=True, reached_ft=True),    # dentro dos últimos 7 dias
            _row("2026-11-18", invested=150.0, prize=0.0, profit=-150.0, rank=30,
                 field=116),                              # semana_ant (today-13..-7) e mês atual
            _row("2026-10-15", invested=200.0, prize=500.0, profit=300.0, rank=2,
                 field=258),                              # mês anterior + d30 (today-29..today-30)
            _row("2026-09-01", invested=300.0, prize=0.0, profit=-300.0, rank=37,
                 field=312),                              # fora de tudo menos carreira
        ]

    def test_history_buckets_separados(self):
        h = pc._history(self.rows(), today=self.TODAY)
        # chaves exigidas
        for k in ("hoje", "ontem", "semana", "semana_ant", "mes", "mes_ant", "d30", "d30_ant"):
            self.assertIn(k, h)
            self.assertIn("label", h[k])
            self.assertIn("kpis", h[k])
        # hoje = 1 torneio (26/11)
        self.assertEqual(h["hoje"]["kpis"]["torneios"], 1)
        self.assertEqual(h["hoje"]["kpis"]["lucro"], 200.0)
        # ontem = 1 torneio (25/11)
        self.assertEqual(h["ontem"]["kpis"]["torneios"], 1)
        self.assertEqual(h["ontem"]["kpis"]["lucro"], -50.0)
        # semana = últimos 7 dias incl. hoje (20..26): 26, 25, 21 -> 3
        self.assertEqual(h["semana"]["kpis"]["torneios"], 3)
        # semana_ant = 13..19 (today-13=13/11 .. today-7=19/11): só o 18/11 -> 1
        self.assertEqual(h["semana_ant"]["kpis"]["torneios"], 1)
        self.assertEqual(h["semana_ant"]["kpis"]["lucro"], -150.0)
        # mês atual (2026-11): 26, 25, 21, 18 -> 4
        self.assertEqual(h["mes"]["kpis"]["torneios"], 4)
        # mês anterior (2026-10): só 15/10 -> 1
        self.assertEqual(h["mes_ant"]["kpis"]["torneios"], 1)
        self.assertEqual(h["mes_ant"]["kpis"]["lucro"], 300.0)
        # d30 = últimos 30 dias incl. hoje (28/10..26/11): 26,25,21,18 -> 4 (15/10 fora)
        self.assertEqual(h["d30"]["kpis"]["torneios"], 4)
        # d30_ant = 30 dias anteriores (28/09..27/10): só 15/10 -> 1 (01/09 fora)
        self.assertEqual(h["d30_ant"]["kpis"]["torneios"], 1)

    def test_history_kpis_shape_bate_com_kpis(self):
        h = pc._history(self.rows(), today=self.TODAY)
        ref = set(pc._kpis([]).keys())
        for k, v in h.items():
            self.assertEqual(set(v["kpis"].keys()), ref, "kpis de %s fora do shape" % k)

    def test_history_now_injetavel(self):
        from datetime import datetime
        h = pc._history(self.rows(), now=datetime(2026, 11, 26, 9, 0, 0))
        self.assertEqual(h["hoje"]["kpis"]["torneios"], 1)

    def test_history_vazio_nao_quebra(self):
        h = pc._history([], today=self.TODAY)
        self.assertEqual(h["hoje"]["kpis"]["torneios"], 0)
        self.assertIsNone(h["hoje"]["kpis"]["lucro"])


class CareerCase(unittest.TestCase):

    def rows(self):
        return [
            _row("2026-11-26", invested=100.0, prize=300.0, bounty=20.0, profit=220.0,
                 rank=1, field=172, itm=True, reached_ft=True),
            _row("2026-11-26", invested=50.0, prize=0.0, profit=-50.0,
                 rank=40, field=88, itm=False),
            _row("2026-11-26", invested=75.0, prize=210.0, profit=135.0,
                 rank=1, field=71, itm=True, reached_ft=True),
            _row("2026-10-15", invested=200.0, prize=500.0, profit=300.0,
                 rank=2, field=258, itm=True, reached_ft=True),
        ]

    def test_career_agregados_e_contagens(self):
        c = pc._career(self.rows())
        self.assertEqual(c["torneios"], 4)
        self.assertEqual(c["volume"], 4)
        self.assertEqual(c["buyin_total"], 425.0)
        self.assertEqual(c["vitorias"], 2)             # dois rank==1
        self.assertEqual(c["ft_count"], 3)             # três reached_ft=True
        # lucro = 220 - 50 + 135 + 300 = 605
        self.assertEqual(c["lucro"], 605.0)
        # premiacoes = 300 + 0 + 210 + 500 = 1010
        self.assertEqual(c["premiacoes"], 1010.0)
        self.assertEqual(c["bounty"], 20.0)
        self.assertEqual(c["abi"], round(425.0 / 4, 2))

    def test_career_extremos(self):
        c = pc._career(self.rows())
        self.assertEqual(c["melhor_resultado"], 300.0)   # maior profit isolado
        self.assertEqual(c["maior_premio"], 500.0)       # maior prize isolado
        # melhor_roi: 135/75=180% é o maior (220/100=220%? -> 220 > 180) -> 220.0
        self.assertEqual(c["melhor_roi"], 220.0)
        # media_jogadores = (172+88+71+258)/4 = 147.25 -> round(.,1)=147.2 (banker's rounding)
        self.assertEqual(c["media_jogadores"], 147.2)

    def test_career_por_mes_e_volume_diario(self):
        c = pc._career(self.rows())
        # 3 torneios em 26/11 (mesmo dia) -> maior_volume_diario=3
        self.assertEqual(c["maior_volume_diario"], 3)
        # por_mes ordenado: 2026-10 depois 2026-11
        self.assertEqual(c["por_mes"], [
            {"mes": "2026-10", "n": 1, "lucro": 300.0},
            {"mes": "2026-11", "n": 3, "lucro": 305.0},
        ])

    def test_career_vazio_none(self):
        c = pc._career([])
        self.assertEqual(c["torneios"], 0)
        self.assertIsNone(c["abi"])
        self.assertIsNone(c["lucro"])
        self.assertIsNone(c["melhor_resultado"])
        self.assertIsNone(c["maior_premio"])
        self.assertIsNone(c["melhor_roi"])
        self.assertIsNone(c["maior_volume_diario"])
        self.assertIsNone(c["media_jogadores"])
        self.assertEqual(c["por_mes"], [])
        self.assertEqual(c["vitorias"], 0)
        self.assertEqual(c["ft_count"], 0)

    def test_career_roi_ignora_invested_zero(self):
        # torneio com invested=0 não entra no melhor_roi (evita divisão por zero)
        rows = [_row("2026-11-26", invested=0.0, prize=10.0, profit=10.0)]
        c = pc._career(rows)
        self.assertIsNone(c["melhor_roi"])
        self.assertEqual(c["melhor_resultado"], 10.0)


class BuildDataAditivoCase(unittest.TestCase):
    """build_data continua com as chaves antigas + as novas (ZERO regressão de contrato)."""

    def test_build_data_tem_chaves_antigas_e_novas(self):
        rows = [_row("2026-11-26", invested=100.0, prize=300.0, profit=200.0,
                     rank=1, field=172, itm=True, reached_ft=True)]
        b = pc.build_data(rows)
        # antigas
        for k in ("generated_at", "scope", "agent", "periods"):
            self.assertIn(k, b)
        for k in ("hoje", "7d", "30d"):
            self.assertIn(k, b["periods"])
            for sub in ("kpis", "by_room", "cumulative", "by_hour", "recent"):
                self.assertIn(sub, b["periods"][k])
        # novas
        self.assertIn("history", b)
        self.assertIn("career", b)
        self.assertIn("hoje", b["history"])
        self.assertIn("torneios", b["career"])


if __name__ == "__main__":
    unittest.main()
