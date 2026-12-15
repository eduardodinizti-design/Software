"""Testes OFFLINE dos alarmes sonoros do Henrique (alarmes.py).

Tudo puro/mockado: NENHUM som toca de verdade (substituímos alarmes._beeps por um gravador), nenhum
Windows exigido, nenhum arquivo real. Cobre:
  • AlarmeWatcher dispara CADA alarme 1× na transição certa e NÃO repete;
  • rearma por torneio NOVO (tid reaparece após queda);
  • QUEDA por bust explícito e por sumiço (com debounce);
  • os 4 sons são chamáveis e distinguíveis (sequências de freq diferentes);
  • tolerância: nada lança mesmo com motor de som quebrado;
  • builders puros (snapshot_de_estado_mesa / estado_de_mtt) a partir do estado_mesa.json.
"""
import alarmes
from alarmes import AlarmeWatcher, AlarmeEvent


# --------------------------------------------------------------------------- sons
def _grava_beeps(monkeypatch):
    chamadas = []
    monkeypatch.setattr(alarmes, "_beeps", lambda seq, rep, pausa: chamadas.append((tuple(seq), rep, pausa)))
    return chamadas


def test_os_quatro_sons_sao_chamaveis_e_distintos(monkeypatch):
    chamadas = _grava_beeps(monkeypatch)
    alarmes.alarme_ft(); alarmes.alarme_itm(); alarmes.alarme_crash(); alarmes.alarme_queda_torneio()
    assert len(chamadas) == 4
    seqs = [c[0] for c in chamadas]
    assert len(set(seqs)) == 4                 # 4 timbres diferentes de ouvido = 4 sequências diferentes


def test_crash_reproduz_o_som_historico_do_guardiao(monkeypatch):
    chamadas = _grava_beeps(monkeypatch)
    alarmes.alarme_crash()
    seq, rep, pausa = chamadas[0]
    assert seq == ((300, 120), (300, 120), (300, 220)) and rep == 3 and pausa == 0.25


def test_ft_sobe_e_queda_desce(monkeypatch):
    chamadas = _grava_beeps(monkeypatch)
    alarmes.alarme_ft()
    ft = [f for (f, _d) in chamadas[0][0]]
    assert ft == sorted(ft)                    # FT: frequências ASCENDENTES
    chamadas.clear()
    alarmes.alarme_queda_torneio()
    q = [f for (f, _d) in chamadas[0][0]]
    assert q == sorted(q, reverse=True)        # QUEDA: frequências DESCENDENTES


def test_sons_toleram_motor_quebrado(monkeypatch):
    def boom(*a, **k):
        raise RuntimeError("sem áudio")
    monkeypatch.setattr(alarmes, "_beeps", boom)
    # nenhum deles pode propagar exceção
    alarmes.alarme_ft(); alarmes.alarme_itm(); alarmes.alarme_crash(); alarmes.alarme_queda_torneio()
    assert alarmes.disparar("ft") is True
    assert alarmes.disparar("inexistente") is False


def test_disparar_usa_registry(monkeypatch):
    chamadas = _grava_beeps(monkeypatch)
    assert alarmes.disparar("itm") is True
    assert len(chamadas) == 1
    assert set(alarmes.ALARMES) == {"ft", "itm", "crash", "queda"}


# --------------------------------------------------------------------------- watcher
def _kinds(events):
    return [e.kind for e in events]


def test_ft_dispara_uma_vez_na_transicao():
    aw = AlarmeWatcher()
    assert _kinds(aw.update({"T1": {"at_final_table": False, "itm": False}}, now=0.0)) == []
    assert _kinds(aw.update({"T1": {"at_final_table": True, "itm": False}}, now=1.0)) == ["ft"]
    # segue na FT -> NÃO repete
    assert _kinds(aw.update({"T1": {"at_final_table": True, "itm": False}}, now=2.0)) == []


def test_itm_dispara_uma_vez():
    aw = AlarmeWatcher()
    assert _kinds(aw.update({"T1": {"itm": False}}, now=0.0)) == []
    assert _kinds(aw.update({"T1": {"itm": True}}, now=1.0)) == ["itm"]
    assert _kinds(aw.update({"T1": {"itm": True}}, now=2.0)) == []


def test_itm_e_ft_sao_eventos_distintos_no_mesmo_tick():
    aw = AlarmeWatcher()
    ev = aw.update({"T1": {"at_final_table": True, "itm": True}}, now=1.0)
    assert set(_kinds(ev)) == {"itm", "ft"}
    assert _kinds(ev)[0] == "itm"              # ITM (marco mais cedo) vem antes


def test_queda_por_bust_explicito():
    aw = AlarmeWatcher()
    aw.update({"T1": {"at_final_table": True}}, now=0.0)
    assert _kinds(aw.update({"T1": {"at_final_table": True, "busted": True}}, now=1.0)) == ["queda"]
    assert _kinds(aw.update({"T1": {"at_final_table": True, "busted": True}}, now=2.0)) == []


def test_queda_por_sumico_com_debounce():
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    aw.update({"T1": {"itm": True}}, now=0.0)   # presente (dispara itm)
    assert _kinds(aw.update({}, now=1.0)) == []         # 1 tick ausente -> ainda não
    assert _kinds(aw.update({}, now=2.0)) == ["queda"]  # 2º tick ausente -> confirma QUEDA
    assert _kinds(aw.update({}, now=3.0)) == []         # não repete


def test_sumico_momentaneo_nao_dispara_queda():
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    aw.update({"T1": {"itm": True}}, now=0.0)
    assert _kinds(aw.update({}, now=1.0)) == []         # sumiu 1 tick
    assert _kinds(aw.update({"T1": {"itm": True}}, now=2.0)) == []   # voltou -> nada (itm já disparou)


def test_gap_de_leitor_nao_dispara_burst_de_queda():
    # BLINDAGEM restart (Eduardo 04/12): no restart do DUO TODOS os torneios somem do snapshot de
    # uma vez (gap de leitor). ≥2 torneios sumindo juntos NÃO deve tocar burst de queda.
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    aw.update({"T1": {"itm": True}, "T2": {"itm": True}}, now=0.0)  # 2 torneios presentes
    assert _kinds(aw.update({}, now=1.0)) == []    # snapshot vazio: gap -> nada (debounce)
    assert _kinds(aw.update({}, now=2.0)) == []    # 2º tick vazio: AINDA nada (seria o burst falso)
    # quando o leitor volta, nada de queda retroativa; segue rastreando normal
    assert _kinds(aw.update({"T1": {"itm": True}, "T2": {"itm": True}}, now=3.0)) == []


def test_sumico_de_um_torneio_entre_varios_ainda_dispara():
    # Discriminador: 1 torneio sai enquanto OUTRO segue presente (leitor vivo) = saída real -> queda.
    aw = AlarmeWatcher(absent_confirm_ticks=1)
    aw.update({"T1": {"itm": True}, "T2": {"itm": True}}, now=0.0)
    assert _kinds(aw.update({"T2": {"itm": True}}, now=1.0)) == ["queda"]  # T1 saiu, T2 presente


def test_rearma_para_torneio_novo_no_mesmo_slot():
    aw = AlarmeWatcher(absent_confirm_ticks=1)
    aw.update({"T1": {"at_final_table": True}}, now=0.0)   # ft #1
    assert _kinds(aw.update({}, now=1.0)) == ["queda"]     # fechou -> queda #1
    # novo torneio reusa o mesmo table_key -> rearma: FT dispara DE NOVO
    assert _kinds(aw.update({"T1": {"at_final_table": True}}, now=2.0)) == ["ft"]


def test_dois_torneios_independentes():
    aw = AlarmeWatcher()
    ev = aw.update({"T1": {"at_final_table": True}, "T2": {"itm": True}}, now=0.0)
    kinds = {(e.kind, e.tid) for e in ev}
    assert kinds == {("ft", "T1"), ("itm", "T2")}


def test_watcher_deriva_de_mttrankinfo():
    from mtt_rank import MttRankInfo
    aw = AlarmeWatcher()
    info = MttRankInfo.from_fields(rank=3, itm_player_num=9, total_player_num=58, alive_player_num=8,
                                   current_reward_ppcoins=14640)  # FT + ITM reais
    ev = aw.update({"T1": {"info": info}}, now=0.0)
    assert set(_kinds(ev)) == {"itm", "ft"}


# --------------------------------------------------------------------------- builders
def test_estado_de_mtt_none_para_sem_torneio():
    assert alarmes.estado_de_mtt(None) is None
    assert alarmes.estado_de_mtt({"alive_player_num": 1, "total_player_num": 50}) is None  # 1 vivo
    assert alarmes.estado_de_mtt({"alive_player_num": 8, "total_player_num": 0}) is None   # sem total


def test_snapshot_de_estado_mesa_filtra_mtt_nulo_e_meta():
    estado = {
        "_hero_turn": {"ref": "X"},                         # meta -> ignora
        "A1": {"room": "R", "table": {"mtt": None}},        # sem mtt -> ignora
        "A2": {"room": "R", "table": {"mtt": {"rank": 3, "itm_player_num": 9,
                                              "total_player_num": 58, "alive_player_num": 8,
                                              "current_reward_ppcoins": 14640}}},
    }
    snap = alarmes.snapshot_de_estado_mesa(estado)
    assert set(snap) == {"A2"}
    assert snap["A2"]["at_final_table"] is True and snap["A2"]["itm"] is True


def test_snapshot_tolerante_a_lixo():
    assert alarmes.snapshot_de_estado_mesa(None) == {}
    assert alarmes.snapshot_de_estado_mesa({"x": "não-dict"}) == {}


def test_fluxo_fim_a_fim_pppoker():
    """Simula o estado_mesa.json evoluindo: longe -> ITM -> FT -> fechou. Cada alarme 1×, na ordem."""
    aw = AlarmeWatcher(absent_confirm_ticks=1)

    def est(alive):
        return {"T": {"room": "R", "table": {"mtt": {"rank": 5, "itm_player_num": 9,
                                                     "total_player_num": 58, "alive_player_num": alive,
                                                     "current_reward_ppcoins": 1000}}}}
    out = []
    for alive, t in [(20, 0.0), (9, 1.0), (8, 2.0)]:   # 20 vivos(early) -> 9(itm) -> 8(FT)
        out += _kinds(aw.update(alarmes.snapshot_de_estado_mesa(est(alive)), now=t))
    out += _kinds(aw.update({}, now=3.0))              # mesa sumiu -> queda
    assert out == ["itm", "ft", "queda"]


# --------------------------------------------- QUEDA por TORNEIO (anti falso-positivo de table-move/duo)
def test_tourney_normaliza_so_a_mesa_numerica():
    assert AlarmeWatcher._tourney("14625_51152073_108") == "14625_51152073"
    assert AlarmeWatcher._tourney("14625_51152073_240") == "14625_51152073"
    # chaves simples (PPPoker/legado) ficam INTACTAS:
    assert AlarmeWatcher._tourney("14625_51152073") == "14625_51152073"  # já é torneio
    assert AlarmeWatcher._tourney("12345_67") == "12345_67"              # room_table pppoker
    assert AlarmeWatcher._tourney("977") == "977"
    assert AlarmeWatcher._tourney("T1") == "T1"
    assert AlarmeWatcher._tourney("14625_51152073_SupremaPoker") == "14625_51152073_SupremaPoker"


def test_table_move_no_mesmo_torneio_nao_dispara_queda():
    """Henrique é rebalanceado: a mesa muda de número a cada tick, MESMO torneio -> ZERO queda."""
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    st = {"itm": True}
    assert _kinds(aw.update({"14625_51152073_108": st}, now=0.0)) == ["itm"]
    assert _kinds(aw.update({"14625_51152073_116": st}, now=1.0)) == []   # move
    assert _kinds(aw.update({"14625_51152073_240": st}, now=2.0)) == []   # move
    assert _kinds(aw.update({"14625_51152073_300": st}, now=3.0)) == []   # move


def test_duo_pisca_arquivo_entre_contas_mesmo_torneio_sem_queda():
    """2 agentes clobberam o MESMO estado_suprema.json: o arquivo alterna entre a mesa do c0 e a do
    c1 — mas AMBAS são do mesmo torneio -> nenhum falso QUEDA (a causa do alarme 'gritando do nada')."""
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    st = {"itm": False}
    out = []
    for t, suf in enumerate(["_108", "_116", "_108", "_116", "_108", "_116"]):
        out += _kinds(aw.update({"14625_51152073" + suf: st}, now=float(t)))
    assert out == []


def test_queda_real_do_torneio_dispara_uma_unica_vez():
    """O torneio INTEIRO some (bust real), mesmo após table-moves -> UM queda, e não repete."""
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    st = {"itm": True}
    aw.update({"14625_51152073_108": st}, now=0.0)
    aw.update({"14625_51152073_116": st}, now=1.0)           # move (sem alarme)
    assert _kinds(aw.update({}, now=2.0)) == []              # 1 tick ausente
    assert _kinds(aw.update({}, now=3.0)) == ["queda"]       # 2º tick -> QUEDA (1x)
    assert _kinds(aw.update({}, now=4.0)) == []              # não repete
    assert _kinds(aw.update({}, now=5.0)) == []


def test_reentrada_no_mesmo_torneio_rearma_a_queda():
    aw = AlarmeWatcher(absent_confirm_ticks=1)
    aw.update({"14625_51152073_108": {"itm": False}}, now=0.0)
    assert _kinds(aw.update({}, now=1.0)) == ["queda"]       # bustou (1x)
    aw.update({"14625_51152073_777": {"itm": False}}, now=2.0)  # re-entrada (mesa nova, mesmo torneio) -> rearma
    assert _kinds(aw.update({}, now=3.0)) == ["queda"]       # novo bust -> queda de novo (1x)


# --------------------------------------------- SPLIT POR CONTA (anti-clobber do duo: fim do grito 01/12)
_MTT_ALIVE = {"rank": 0, "itm_player_num": 500, "total_player_num": 2384,
              "alive_player_num": 600, "current_reward_ppcoins": 0}


def test_split_por_conta_bust_de_uma_conta_nao_vira_spam():
    """O cenário que gritava (01/12): c0 ITM/bustando + c1 CONGELADO (hook morto) no MESMO torneio. Com
    o estado split POR CONTA, as chaves viram 'sup:<pid>:<torneio>' -> c0 e c1 são INDEPENDENTES: o bust
    do c0 dá UM queda; o c1 segue presente (zero queda); e NÃO repete tick após tick. Antes, com o slot
    único clobberado, o par piscava sob a MESMA chave e o guardião gritava QUEDA/ITM a cada tick."""
    aw = AlarmeWatcher(absent_confirm_ticks=2)
    c0 = "sup:111:14625_51152073_240"       # conta 0 — ITM, vai bustar
    c1 = "sup:222:14625_51152073_116"       # conta 1 — congelada, segue viva
    assert _kinds(aw.update({c0: {"itm": True}, c1: {"itm": False}}, now=0.0)) == ["itm"]  # só c0 ITM, 1x
    # c0 bustou: cada agente grava o SEU arquivo (sem clobber), então o c0 some e o c1 permanece.
    assert _kinds(aw.update({c1: {"itm": False}}, now=1.0)) == []        # 1 tick ausente (debounce)
    assert _kinds(aw.update({c1: {"itm": False}}, now=2.0)) == ["queda"] # 2º -> QUEDA do c0 (1x)
    out = []
    for t in range(3, 13):                  # c1 segue vivo tick após tick
        out += _kinds(aw.update({c1: {"itm": False}}, now=float(t)))
    assert out == []                        # ZERO spam (c1 nunca busta; c0 não repete)


def test_snapshot_suprema_multi_prefixa_por_conta_e_pula_velho():
    """Lê um arquivo POR CONTA e prefixa 'sup:<pid>:'; mantém o legado 'estado_suprema.json' como
    'sup:' puro (back-compat); e PULA arquivo velho (> fresh_s) p/ não virar torneio-fantasma."""
    files = {
        "/l/estado_suprema_111.json": {"14625_51152073_240": {"table": {"mtt": _MTT_ALIVE}}},
        "/l/estado_suprema_222.json": {"14625_51152073_116": {"table": {"mtt": _MTT_ALIVE}}},
        "/l/estado_suprema_999.json": {"14625_51152073_500": {"table": {"mtt": _MTT_ALIVE}}},  # VELHO
        "/l/estado_suprema.json":     {"77_88": {"table": {"mtt": _MTT_ALIVE}}},                # legado
    }
    mt = {"/l/estado_suprema_111.json": 100.0, "/l/estado_suprema_222.json": 100.0,
          "/l/estado_suprema_999.json": 10.0, "/l/estado_suprema.json": 100.0}                 # 999 = velho
    snap = alarmes.snapshot_suprema_multi(
        "/l", now=100.0, fresh_s=30.0,
        glob_fn=lambda pat: list(files.keys()),
        read_fn=lambda p: files[p],
        mtime_fn=lambda p: mt[p])
    assert "sup:111:14625_51152073_240" in snap
    assert "sup:222:14625_51152073_116" in snap
    assert "sup:77_88" in snap                       # legado -> prefixo 'sup:' puro (back-compat)
    assert not any("999" in k for k in snap)         # arquivo velho pulado (anti-fantasma)
