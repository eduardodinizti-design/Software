"""Testes do agente de produção da Suprema (suprema_agente) SEM Suprema viva: valida a lógica do
emit (DRY não clica / armado clica / anti-thrash por mão-rua / abstém), com C.execute mockado."""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))  # Next, nunca Stable (isolamento)
import suprema_agente as AG
import suprema_act as A
import pytest
from bot_control import BotControl


@pytest.fixture(autouse=True)
def _restore_click_globals():
    """_mock_exec() troca suprema_click.execute e time.sleep; sem restaurar, o mock VAZA p/ outros
    arquivos (ex.: test_suprema_click_bg) e quebra o default SendInput. Restaura após cada teste."""
    _orig_exec, _orig_sleep = AG.C.execute, AG.time.sleep
    yield
    AG.C.execute, AG.time.sleep = _orig_exec, _orig_sleep


def _state(hand_id, street, board):
    return dict(hand_id=hand_id, street=street, board=board, positions={'hero': 'BTN'},
                to_call={'to_call_bb': 2.0}, pot={'pot_bb': 5.0})


def _mock_exec():
    calls = []
    AG.C.execute = lambda *a, **k: (calls.append((a, k)) or {'clicked': True, 'reason': 'MOCK'})
    AG.time.sleep = lambda *a, **k: None    # sem think-time real nos testes
    return calls


def test_import_modulo_ok():
    assert hasattr(AG, 'make_auto_emit') and hasattr(AG, 'main') and hasattr(AG, 'SaveStats')


def test_dry_nao_clica():
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=False, delay=0.0, stats=stats)
    emit(_state(1, 'FLOP', ['8d', '3d', '9c']), {'recommended': 'raise'},
         {'action': A.RAISE, 'chips': 100}, ['As', 'Ks'])
    assert calls == [] and stats['acoes'] == 0       # DRY: salva/loga, mas NÃO clica


def test_armed_clica_uma_vez():
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats)
    emit(_state(7, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', '5h'])
    assert stats['acoes'] == 1 and len(calls) == 1


def _state_tc(hand_id, street, board, tocall):
    """Como _state, mas com to_call CUSTOMIZADO (p/ simular vilão apostando atrás na mesma mão)."""
    return dict(hand_id=hand_id, street=street, board=board, positions={'hero': 'BB'},
                to_call={'to_call_bb': tocall}, pot={'pot_bb': 8.5})


def test_fold_trava_a_mao_nao_reage_a_shove_atras():
    """BUG 29/11 (ao vivo, 2 contas): após FOLD, um vilão aposta ATRÁS (to_call PULA acima de _last+1)
    e o agente re-disparava a ação numa mão JÁ FOLDADA -> clique FORA DA VEZ do hero (pré-ação 'Pagar'
    marcada / coordenada da mesa errada). FOLD tem de TRAVAR a mão: nunca mais age nela."""
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats)
    emit(_state_tc(42, 'PREFLOP', [], 5.0), {'recommended': 'fold'}, {'action': A.FOLD}, ['6s', '2d'])
    assert stats['acoes'] == 1 and len(calls) == 1           # foldou 1x
    # vilão shova ATRÁS: to_call 5.0 -> 66.0 (muito acima de _last+1) -> SEM a trava, re-disparava
    emit(_state_tc(42, 'PREFLOP', [], 66.0), {'recommended': 'fold'}, {'action': A.FOLD}, ['6s', '2d'])
    assert stats['acoes'] == 1 and len(calls) == 1           # NÃO agiu de novo: mão TRAVADA


def test_all_in_trava_a_mao():
    """ALL-IN = hero COMITOU -> sem mais decisões nessa mão (mesma trava do fold)."""
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats)
    emit(_state_tc(43, 'PREFLOP', [], 10.0), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])
    emit(_state_tc(43, 'PREFLOP', [], 99.0), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])
    assert stats['acoes'] == 1 and len(calls) == 1           # comitou 1x, não re-age


def test_raise_vs_3bet_real_ainda_re_dispara():
    """REGRESSÃO INVERSA: a trava é SÓ p/ fold/all-in. RAISE não trava — enfrentar aposta MAIOR
    (3bet/4bet real) DEVE re-ativar a decisão, pois o hero CONTINUA na mão. Não quebrar isso."""
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats)
    emit(_state_tc(44, 'PREFLOP', [], 3.0), {'recommended': 'raise'}, {'action': A.RAISE, 'chips': 9}, ['Ah', 'Qh'])
    emit(_state_tc(44, 'PREFLOP', [], 12.0), {'recommended': 'raise'}, {'action': A.RAISE, 'chips': 30}, ['Ah', 'Qh'])
    assert stats['acoes'] == 2 and len(calls) == 2           # 2 decisões: open, depois enfrenta 3bet


def test_click_desacoplado_enfileira_na_thread_do_callback():
    """Com click_q, o callback (thread do Frida) NÃO clica — só ENFILEIRA (senão bloquearia a entrega de
    eventos = backlog/mute). O clique real sai do worker. Esta é a correção da causa raiz do travamento."""
    import queue
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, click_q=q)
    emit(_state(7, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', '5h'])
    assert calls == []                 # NÃO clicou na thread do callback (seria bloquear o Frida)
    assert q.qsize() == 1              # ENFILEIROU a ação
    assert stats['acoes'] == 0         # quem incrementa é o worker, não o callback


def test_click_worker_drena_a_fila_e_clica():
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    # item: (ts, plan, hwnd, ri, nr, posflop, act, tocall, delay, tag)
    q.put((_t.time(), {'action': A.ALL_IN}, 1, 0, 1, False, A.ALL_IN, 2.0, 0.0, '[AG]'))

    class _Stop:
        def __init__(self, n):
            self.n = n

        def is_set(self):
            self.n -= 1
            return self.n < 0

    AG._click_worker(q, stats, _Stop(1))
    assert len(calls) == 1 and stats['acoes'] == 1     # o worker clicou e contou


class _StopAfter:
    def __init__(self, n):
        self.n = n

    def is_set(self):
        self.n -= 1
        return self.n < 0


def _run_worker_once(q, stats):
    import os
    os.environ['NVT_CLICK_SHOTS'] = '0'          # sem gravador de screenshot no teste
    AG._click_worker(q, stats, _StopAfter(1))


def test_revalidacao_aborta_call_quando_entra_shove():
    """BUG REAL 29/11 (rasgou torneio): decidiu CALL 1.33bb (Q7o BB), ~10s depois chegou OVERSHOVE no flop;
    o clique pagaria o all-in. A re-validação relê o to_call VIVO e ABORTA (não paga o shove)."""
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    reval = (lambda: (42, 100.0), 42)            # mesma mão (42), mas to_call VIVO saltou p/ 100bb
    q.put((_t.time(), {'action': A.CALL}, 1, 0, 1, False, A.CALL, 1.33, 0.0, '[AG]', reval))
    _run_worker_once(q, stats)
    assert calls == [] and stats['acoes'] == 0   # ABORTOU -> não clicou o call-off


def test_revalidacao_libera_call_quando_valor_estavel():
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    reval = (lambda: (42, 1.33), 42)             # mesma mão, mesmo to_call -> é seguro pagar
    q.put((_t.time(), {'action': A.CALL}, 1, 0, 1, False, A.CALL, 1.33, 0.0, '[AG]', reval))
    _run_worker_once(q, stats)
    assert len(calls) == 1 and stats['acoes'] == 1   # clicou normalmente (valor não mudou)


def test_revalidacao_aborta_quando_mao_mudou():
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    reval = (lambda: (99, 1.0), 42)              # mão VIVA (99) != mão decidida (42) -> stale
    q.put((_t.time(), {'action': A.CALL}, 1, 0, 1, False, A.CALL, 1.33, 0.0, '[AG]', reval))
    _run_worker_once(q, stats)
    assert calls == [] and stats['acoes'] == 0   # ABORTOU (mão trocou entre decidir e clicar)


def test_revalidacao_aborta_raise_quando_entra_3bet_shove():
    """ESTENDIDO 02/12 (gap 'RAISE não re-valida'): decidiu RAISE enfrentando 1bb; antes do clique entrou
    um 3bet/shove (to_call VIVO saltou). O plano de raise ficou STALE -> ABORTA e re-decide (não clica o
    raise de tamanho errado nem paga o shove com a linha de raise)."""
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    reval = (lambda: (42, 80.0), 42)             # mesma mão, mas to_call saltou (entrou 3bet/shove)
    q.put((_t.time(), {'action': A.RAISE}, 1, 0, 1, False, A.RAISE, 1.0, 0.0, '[AG]', reval))
    _run_worker_once(q, stats)
    assert calls == [] and stats['acoes'] == 0   # ABORTOU o raise stale


def test_revalidacao_libera_raise_quando_valor_estavel():
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    reval = (lambda: (42, 1.0), 42)              # mesma mão, mesmo to_call -> o spot do raise não mudou
    q.put((_t.time(), {'action': A.RAISE}, 1, 0, 1, False, A.RAISE, 1.0, 0.0, '[AG]', reval))
    _run_worker_once(q, stats)
    assert len(calls) == 1 and stats['acoes'] == 1   # raise clicou (nada mudou)


def test_revalidacao_aborta_allin_quando_mao_mudou():
    """ALL_IN também re-valida: se a mão trocou entre decidir e clicar, ABORTA (não jamma a mão errada)."""
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    reval = (lambda: (99, 2.0), 42)              # mão VIVA (99) != decidida (42)
    q.put((_t.time(), {'action': A.ALL_IN}, 1, 0, 1, False, A.ALL_IN, 2.0, 0.0, '[AG]', reval))
    _run_worker_once(q, stats)
    assert calls == [] and stats['acoes'] == 0


def test_revalidacao_nao_afeta_itens_antigos_de_10_campos():
    """Compat: itens SEM o 11º campo (testes/fallback) seguem clicando normalmente."""
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    q.put((_t.time(), {'action': A.ALL_IN}, 1, 0, 1, False, A.ALL_IN, 2.0, 0.0, '[AG]'))  # 10 campos
    _run_worker_once(q, stats)
    assert len(calls) == 1 and stats['acoes'] == 1


def test_click_worker_pula_acao_stale():
    import queue
    import time as _t
    calls = _mock_exec()
    stats = {'acoes': 0}
    q = queue.Queue()
    q.put((_t.time() - 99, {'action': A.ALL_IN}, 1, 0, 1, False, A.ALL_IN, 2.0, 0.0, '[AG]'))  # velha

    class _Stop:
        def __init__(self, n):
            self.n = n

        def is_set(self):
            self.n -= 1
            return self.n < 0

    AG._click_worker(q, stats, _Stop(1))
    assert calls == [] and stats['acoes'] == 0         # ação velha -> NÃO clica fora de hora


def test_antithrash_posflop_uma_acao_por_rua():
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats)
    st = _state(42, 'FLOP', ['8d', '8h', 'Kc'])
    emit(st, {'recommended': 'raise'}, {'action': A.RAISE, 'chips': 100}, ['Kd', 'Td'])   # age
    emit(st, {'recommended': 'check'}, {'action': A.CHECK}, ['Kd', 'Td'])                 # flicker -> ignora
    emit(st, {'recommended': 'fold'}, {'action': A.FOLD}, ['Kd', 'Td'])                   # flicker -> ignora
    assert stats['acoes'] == 1, stats                 # só a 1ª ação do flop vale


def test_abstain_e_wait_nao_agem():
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats)
    emit(_state(1, 'PREFLOP', []), {'recommended': 'abstain'}, {'action': A.ABSTAIN}, ['As', 'Kd'])
    emit(_state(2, 'PREFLOP', []), {'recommended': 'wait'}, {'action': A.WAIT}, ['As', 'Kd'])
    assert calls == [] and stats['acoes'] == 0


# -- _order / roteamento de COLUNA por mesa (mapeamento roomID->room_index, n_rooms vivos) --------
from suprema_multi import RoomOrder


def _emit_para_sala(order, room, stats):
    """Replica a fiação do main(): emit de uma mesa consulta room_index/n_rooms do RoomOrder."""
    return AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, room=room,
                             room_index_fn=(lambda r=room: order.index(r)),
                             n_rooms_fn=order.n_rooms)


def test_order_clica_na_coluna_da_mesa():
    calls = _mock_exec()
    stats = {'acoes': 0}
    order = RoomOrder()
    order.touch("B", 1.0)                 # B aparece 1º -> coluna 0
    order.touch("A", 1.0)                 # A depois -> coluna 1 (append-only, NÃO sorted)
    emit_b = _emit_para_sala(order, "B", stats)
    emit_a = _emit_para_sala(order, "A", stats)
    emit_b(_state(1, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])
    emit_a(_state(2, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['Ad', 'Kd'])
    # execute(plan, hwnd, armed=, step_delay=, room_index=, n_rooms=)
    assert calls[0][1]['room_index'] == 0 and calls[0][1]['n_rooms'] == 2   # mesa B -> coluna 0
    assert calls[1][1]['room_index'] == 1 and calls[1][1]['n_rooms'] == 2   # mesa A -> coluna 1


def test_dry_loga_coluna_para_validacao_multitela(capsys):
    """DRY NÃO clica, mas DEVE logar a COLUNA da mesa (col=mX/Y) — é o que o Eduardo confere
    na validação multi-tela (sala->coluna vs a tela) ANTES de armar. Regressão: antes o log de
    coluna só saía quando --armed (if not armed: return vinha antes), então o DRY não mostrava."""
    _mock_exec()
    stats = {'acoes': 0}
    seen = {'ri': 0, 'nr': 0}

    def _ri():
        seen['ri'] += 1
        return 1

    def _nr():
        seen['nr'] += 1
        return 3
    emit = AG.make_auto_emit(hwnd=1, armed=False, delay=0.0, stats=stats, room='X',
                             room_index_fn=_ri, n_rooms_fn=_nr)
    emit(_state(1, 'PREFLOP', []), {'recommended': 'raise'}, {'action': A.RAISE, 'chips': 50}, ['As', 'Ks'])
    out = capsys.readouterr().out
    assert seen['ri'] >= 1 and seen['nr'] >= 1          # a coluna foi consultada mesmo no DRY
    assert 'col=m1/3' in out                            # e aparece no log p/ conferência
    assert stats['acoes'] == 0                          # mas continua sem clicar


def test_order_bustada_recompacta_coluna_e_n_rooms():
    calls = _mock_exec()
    stats = {'acoes': 0}
    order = RoomOrder(ttl=90.0)
    order.touch("A", 100.0)
    order.touch("B", 100.0)
    order.touch("C", 100.0)
    order.touch("B", 300.0)               # A bustou (fica >ttl atrás); B e C seguem
    order.touch("C", 300.0)
    emit_c = _emit_para_sala(order, "C", stats)
    emit_c(_state(9, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])
    assert calls[-1][1]['n_rooms'] == 2            # só as 2 vivas contam
    assert calls[-1][1]['room_index'] == 1         # C desliza p/ coluna 1 (A saiu, B=0, C=1)


def test_abstem_quando_nao_localiza_a_coluna_da_mesa():
    """Se nem o binder (visão) nem a ordem localizam a COLUNA (room_index_fn devolve None), o emit
    ABSTÉM: não clica a mesa errada / chat / '+' do lobby. Nenhum execute, acoes=0."""
    calls = _mock_exec()
    stats = {'acoes': 0}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, room='X',
                             room_index_fn=lambda: None, n_rooms_fn=lambda: 3)
    emit(_state(5, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])
    assert calls == [] and stats['acoes'] == 0     # coluna não localizada -> não clica nada


def test_abster_nao_trava_a_mao_retenta_quando_a_coluna_religa():
    """A abstenção por coluna-não-localizada DESFAZ a trava anti-thrash (1 tentativa): quando o OCR
    religa e a coluna volta, a MESMA mão/rua ainda pode agir (não ficou presa sem nunca clicar)."""
    calls = _mock_exec()
    stats = {'acoes': 0}
    box = {'ri': None}
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, room='X',
                             room_index_fn=lambda: box['ri'], n_rooms_fn=lambda: 2)
    st = _state(9, 'PREFLOP', [])
    emit(st, {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])   # não localiza -> abstém
    assert calls == []
    box['ri'] = 1                                  # coluna religou (OCR voltou)
    emit(st, {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])   # re-tenta a MESMA mão
    assert len(calls) == 1 and calls[0][1]['room_index'] == 1


# -- PLANO DE CONTROLE (padrão do executável): BotControl gate + badge na tela --------------------
def test_control_pausado_vence_armed_nao_clica():
    """Com control, o gate é execution_allowed() — PAUSED NUNCA clica, mesmo armed=True (você assumiu
    as mesas). Mata o 'não tinha como pausar sem matar o processo'."""
    calls = _mock_exec()
    stats = {'acoes': 0}
    control = BotControl()                       # default PAUSED
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, control=control)
    emit(_state(1, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['As', 'Ks'])
    assert calls == [] and stats['acoes'] == 0


def test_control_running_clica_mesmo_sem_armed():
    calls = _mock_exec()
    stats = {'acoes': 0}
    control = BotControl()
    control.resume()                             # PAUSED -> RUNNING
    emit = AG.make_auto_emit(hwnd=1, armed=False, delay=0.0, stats=stats, control=control)
    emit(_state(2, 'PREFLOP', []), {'recommended': 'all_in'}, {'action': A.ALL_IN}, ['Ad', 'Kd'])
    assert stats['acoes'] == 1 and len(calls) == 1


def test_overlay_mostra_acao_por_mesa_mesmo_pausado():
    """O badge (StatusOverlay.set_table) recebe a ação por mesa SEMPRE — mesmo PAUSADO (loga+mostra,
    não clica). É o feedback na tela que faltava."""
    _mock_exec()
    stats = {'acoes': 0}
    seen = []

    class _Ov:
        def set_table(self, name, text):
            seen.append((name, text))

    control = BotControl()                       # PAUSED
    emit = AG.make_auto_emit(hwnd=1, armed=True, delay=0.0, stats=stats, room='X',
                             control=control, overlay=_Ov())
    emit(_state(3, 'PREFLOP', []), {'recommended': 'raise'}, {'action': A.RAISE, 'chips': 50}, ['As', 'Ks'])
    assert any('mesa X' in n for n, _t in seen) and stats['acoes'] == 0


# ---- classify_mute: separa HOOK MORTO (0 bytes) de PARSER travado (bytes sem evento) + break ----
def test_classify_mute_ok_quando_eventos_frescos():
    kind, m = AG.classify_mute(silence_evt=10, silence_read=10, minute=20)
    assert kind == 'ok' and m == ''


def test_classify_mute_ok_no_limite_do_gate():
    kind, _ = AG.classify_mute(silence_evt=45, silence_read=45, minute=20)   # <= gate ainda é ok
    assert kind == 'ok'


def test_classify_mute_hook_morto_sem_bytes():
    kind, m = AG.classify_mute(silence_evt=120, silence_read=120, minute=20)  # era o c1 (0 bytes crus)
    assert kind == 'hook_dead'
    assert 'HOOK MORTO' in m and 'REABRA' in m


def test_classify_mute_parser_bytes_sem_evento():
    kind, m = AG.classify_mute(silence_evt=120, silence_read=2, minute=20)    # bytes chegam, parser travou
    assert kind == 'parser'
    assert 'PARSER' in m and 'NÃO reabra' in m


def test_classify_mute_break_vence_mesmo_sem_bytes():
    kind, m = AG.classify_mute(silence_evt=300, silence_read=300, minute=57)  # intervalo ~:55->:00
    assert kind == 'break' and 'BREAK' in m


if __name__ == "__main__":
    for name in list(globals()):
        if name.startswith("test_"):
            globals()[name]()
            print("OK", name)
    print("TODOS PASSARAM")
