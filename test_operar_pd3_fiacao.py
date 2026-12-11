"""P-D3 / G-PD3-1: evidencia da fiacao de mode/stage de torneio no caminho PPPoker.

Antes: operar_mesa._protobuf_advice recebia args.mode/args.stage ESTATICOS -> o protobuf
ignorava a auto-fase ICM/PKO e podia discordar do caminho OCR (que ja usa use_mode/use_stage
derivado por tournament_context). Agora o call-site passa result['context'] (o mesmo derivado).

Estes testes provam: (a) tournament_context deriva mode/stage do contexto de torneio real
(players_left/paid), e (b) _protobuf_advice encaminha o mode/stage recebido ate
advise_from_protobuf (o elo que o call-site agora alimenta com o valor derivado).
"""
import json
import time

import operar_mesa
import protobuf_state
from table_reading.tournament import tournament_context


def test_tournament_context_deriva_mode_stage():
    # longe do dinheiro -> chip_ev/mid (identico ao comportamento antigo)
    assert tournament_context({'players_left': 500, 'paid': 100}) == ('chip_ev', 'mid')
    # bolha (players_left logo acima de paid, dentro da banda) -> icm/bubble
    assert tournament_context({'players_left': 105, 'paid': 100}) == ('icm', 'bubble')
    # bolha com PKO -> pko_icm/bubble (bounty entra)
    assert tournament_context({'players_left': 105, 'paid': 100, 'is_pko': True}) == ('pko_icm', 'bubble')
    # mesa final -> stage 'ft' (detectavel so pelos sobreviventes)
    assert tournament_context({'players_left': 6, 'paid': 100})[1] == 'ft'
    # pre-ITM -> stage 'pre_itm'
    assert tournament_context({'players_left': 150, 'paid': 100})[1] == 'pre_itm'


def _estado_single(tmp_path):
    estado = {'mesaA': {
        'ts': time.time(), 'room': 'mesaA',
        'table': {'sb': 10.0, 'bbseat': 1, 'sbseat': 0, 'dealer': 0, 'board': [],
                  'pot': 0, 'tocall': 0, 'stage': 'pre', 'minraise': 0, 'maxraise': 0},
        'players': [{'seat': 0, 'uid': 1, 'name': 'h', 'stack': 1000, 'cards': [],
                     'hascard': True, 'bet': 0, 'sit': False, 'act': False}]}}
    p = tmp_path / 'estado.json'
    p.write_text(json.dumps(estado), encoding='utf-8')
    return str(p)


def test_protobuf_advice_encaminha_mode_stage(monkeypatch, tmp_path):
    captured = {}

    def fake_advise(sel, advisor, **kw):
        captured['mode'] = kw.get('mode')
        captured['stage'] = kw.get('stage')
        return dict(status='ADVICE', recommended='fold')

    monkeypatch.setattr(protobuf_state, 'advise_from_protobuf', fake_advise)
    path = _estado_single(tmp_path)
    # mode/stage derivados (como o call-site agora passa via result['context'])
    operar_mesa._protobuf_advice(object(), 'pko_icm', 'bubble', estado_path=path)
    assert captured['mode'] == 'pko_icm'
    assert captured['stage'] == 'bubble'


def test_protobuf_advice_fallback_quando_mode_none(monkeypatch, tmp_path):
    # Sem contexto (result['context'] vazio -> None) cai no default antigo, zero regressao.
    captured = {}
    monkeypatch.setattr(protobuf_state, 'advise_from_protobuf',
                        lambda sel, advisor, **kw: captured.update(mode=kw.get('mode'), stage=kw.get('stage')) or {})
    path = _estado_single(tmp_path)
    operar_mesa._protobuf_advice(object(), None, None, estado_path=path)
    assert captured['mode'] == 'chip_ev'
    assert captured['stage'] == 'mid'
