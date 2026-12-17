"""F17 Passo 2 — testes do LEITOR DE REPLAY (read-only, display-only).

Âncora: o corpus de evidência COMMITADO (docs/laudo_suprema_1512/evidence_fase5_2026-12-15),
16 mãos reais da sala 14625_51737450_15. Uma decisão sintética (mesma sala/janela/cartas) casa
com a mão física #445. Prova a junção composta, as flags de parcialidade, o pote derivado e a
invariância READ-ONLY (nenhum arquivo escrito pelo leitor)."""
import json
import os

import replay_reader as rr

_HERE = os.path.dirname(os.path.abspath(__file__))
_EVID = os.path.join(_HERE, "docs", "laudo_suprema_1512", "evidence_fase5_2026-12-15")
_ROOM = "14625_51737450_15"
_HERO = ["Th", "Kc"]                     # cartas reais do hero na mão #445
_TS = "2026-12-16T01:04:31.759000+00:00"  # dentro da janela [gamestart,gameover] da #445


def _write_decisoes(tmp_path, ts=_TS, cards=None, table=_ROOM, frame=445):
    # frame = game_counter da Suprema (== hand_id da reconstrução). Default 445 = a mão real
    # deste corpus -> casa EXATO. frame=None exercita o fallback aproximado.
    rec = dict(ts=ts, frame=frame, table=table, hero_cards=cards if cards is not None else _HERO,
               position="SB", stack_bb=25, to_call_bb=1.0, spot="vs_open",
               node_id="pko|mid|25|vs_open|SB|BTN|-", validated=True, gto_status="ADVICE",
               gto_recommended="call", bot_action="call", authority="VALIDATED",
               result_state="PLAN", verdict="segue_gto")
    p = os.path.join(str(tmp_path), "decisoes.jsonl")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(json.dumps(rec) + "\n")
    return p, rec


def _hand_id_for(rec):
    import cockpit_panels as cp
    return cp.group_hands([rec])[0]["hand_id"]


def test_junction_exata_por_game_counter(tmp_path):
    # frame=445 == game_counter == hand_id da reconstrução -> casa EXATO (1:1 por id, sem janela).
    dec, rec = _write_decisoes(tmp_path, frame=445)
    hid = _hand_id_for(rec)
    pay = rr.build_replay(hid, decisoes_path=dec, raw_dir=_EVID)
    assert pay["matched"] == "1a1"
    assert pay["join"] == "game_counter"            # chave EXATA, não janela
    assert pay["flags"]["associacao_provavel"] is False
    assert pay["candidatos"] == 1
    phys = pay["physical"]
    assert phys is not None
    assert phys["suprema_hand_id"] == "445"
    # board completo rua a rua
    streets = {s["street"]: s for s in phys["streets"]}
    assert streets["river"]["board"] == ["4c", "6d", "9h", "6h", "Ad"]
    # ações de TODOS os jogadores no pré-flop (não só do hero)
    pf_players = {a["player"] for a in streets["preflop"]["actions"]}
    assert len(pf_players) >= 4
    # pote derivado é monotônico não-decrescente ao longo das ações
    pots = [a["pot_after"] for s in phys["streets"] for a in s["actions"]]
    assert pots == sorted(pots)
    # cartas de vilão do showdown presentes (revelado em all-in multiway)
    assert any(sd["cards"] for sd in phys["showdown"])
    # rota do cérebro casada
    assert pay["route"] and pay["route"][0]["bot_action"] == "call"


def test_fallback_aproximado_sem_frame(tmp_path):
    # SEM `frame` (id ausente / legado): cai no fallback por janela+hero_cards, rebaixado a
    # `associacao_provavel` (não é id-exato). Ainda acha a mão física pela janela.
    dec, rec = _write_decisoes(tmp_path, frame=None)
    hid = _hand_id_for(rec)
    pay = rr.build_replay(hid, decisoes_path=dec, raw_dir=_EVID)
    assert pay["matched"] == "provavel"
    assert pay["join"] == "janela"
    assert pay["flags"]["associacao_provavel"] is True
    assert pay["physical"] is not None
    assert pay["physical"]["suprema_hand_id"] == "445"   # mesma mão, só por via aproximada


def test_frame_errado_nao_casa_exato(tmp_path):
    # frame de um game_counter que NÃO existe na reconstrução + ts fora de qualquer janela ->
    # nem exato nem janela: sem mão física (não inventa).
    dec, rec = _write_decisoes(tmp_path, frame=999999, ts="2020-01-01T00:00:00+00:00")
    hid = _hand_id_for(rec)
    pay = rr.build_replay(hid, decisoes_path=dec, raw_dir=_EVID)
    assert pay["matched"] == "sem_mao"
    assert pay["physical"] is None
    assert pay["flags"]["sem_mao_fisica"] is True


def test_runout_board_visivel_sem_acao(tmp_path):
    # #445 foi all-in no pré-flop: flop/turn/river SEM aposta, mas o board surge rua a rua.
    # O replay deve EXIBIR as ruas do runout; e como não houve decisão pós-flop, a flag de
    # lacuna pós-flop NÃO acende (honesto: não falta rota onde não houve jogo pós-flop).
    dec, rec = _write_decisoes(tmp_path)
    hid = _hand_id_for(rec)
    pay = rr.build_replay(hid, decisoes_path=dec, raw_dir=_EVID)
    streets = {s["street"]: s for s in pay["physical"]["streets"]}
    assert "river" in streets and streets["river"]["board"] == ["4c", "6d", "9h", "6h", "Ad"]
    assert streets["river"]["actions"] == []          # runout sem aposta
    assert pay["flags"]["rota_posflop_ausente"] is False


def test_flag_posflop_logic_helpers():
    # LACUNA pós-flop declarada: mão COM ação pós-flop + rota SEM entrada pós-flop.
    phys = {"streets": [{"street": "flop", "actions": [{"player": "x"}]}]}
    assert rr._physical_has_postflop(phys) is True
    assert rr._route_has_postflop([{"street": "preflop"}]) is False
    assert rr._route_has_postflop([{"street": "turn"}]) is True
    # runout (sem ação pós-flop) não é "jogo pós-flop"
    assert rr._physical_has_postflop({"streets": [{"street": "river", "actions": []}]}) is False


def test_table_tag_legado_nao_casavel(tmp_path):
    # table-tag curto (PPPoker legado) NÃO casa com o raw Suprema -> sem mão física, flag acesa.
    dec, rec = _write_decisoes(tmp_path, table="29x3")
    hid = _hand_id_for(rec)
    pay = rr.build_replay(hid, decisoes_path=dec, raw_dir=_EVID)
    assert pay["matched"] == "sem_mao"
    assert pay["flags"]["table_nao_casavel"] is True
    assert pay["physical"] is None


def test_mao_desconhecida(tmp_path):
    dec, _ = _write_decisoes(tmp_path)
    pay = rr.build_replay("idnaoexiste123", decisoes_path=dec, raw_dir=_EVID)
    assert pay["matched"] == "sem_mao"
    assert pay["flags"].get("mao_desconhecida") is True


def test_reader_nao_escreve_nada(tmp_path):
    # INVARIÂNCIA: o leitor NÃO cria/altera arquivo algum no raw_dir nem no diretório de decisões.
    dec, rec = _write_decisoes(tmp_path)
    before = {f: os.path.getmtime(os.path.join(str(tmp_path), f)) for f in os.listdir(str(tmp_path))}
    evid_before = sorted(os.listdir(_EVID))
    hid = _hand_id_for(rec)
    rr.build_replay(hid, decisoes_path=dec, raw_dir=_EVID)
    after = {f: os.path.getmtime(os.path.join(str(tmp_path), f)) for f in os.listdir(str(tmp_path))}
    assert before == after                      # decisões intocadas
    assert sorted(os.listdir(_EVID)) == evid_before   # corpus raw intocado (nada criado)


def test_cumulative_board_helper():
    b = rr._cumulative_board({"flop": ["Ah", "Kd", "2c"], "turn": ["7s"], "river": ["9h"]})
    assert b["preflop"] == []
    assert b["flop"] == ["Ah", "Kd", "2c"]
    assert b["turn"] == ["Ah", "Kd", "2c", "7s"]
    assert b["river"] == ["Ah", "Kd", "2c", "7s", "9h"]
