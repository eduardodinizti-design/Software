"""F50 PASSO 2 — DESCOBERTA CONTÍNUA DE TOPOLOGIA no caminho duo (iniciar_suprema_duo.DuoSupervisor).

Prova OFFLINE dos DOIS eventos de janela, com a topologia SIMULADA (nunca processo vivo):
  (i)  JANELA NOVA depois do start  -> ganha UM agente DRY/PAUSED (cmd SEM --armed), MESMO que o
       duo tenha subido --armed (regra 4: a descoberta NUNCA arma; armar é gesto do Eduardo).
  (ii) JANELA FECHADA -> libera SÓ o agente DAQUELA janela (toca SÓ o stop-file dele + encerra SÓ o
       Popen dele); os sobreviventes NÃO são sinalizados nem encerrados (incidente GlóriaDeuss).

`spawn`/`discover`/`open_fn`/`sleep`/`clock` são injetados -> nenhum subprocess, arquivo ou janela real.
"""
import os

import iniciar_suprema_duo as D


class FakeProc:
    """Processo-agente simulado: vivo até terminate(); registra o cmd/slot com que nasceu."""
    def __init__(self, cmd, slot):
        self.cmd = [str(x) for x in cmd]
        self.slot = slot
        self.alive = True
        self.terminated = False

    def poll(self):
        return None if self.alive else 0

    def terminate(self):
        self.terminated = True
        self.alive = False


def make_sup(initial=None, armed=False):
    """DuoSupervisor com fakes. `initial` = [(pid,hwnd),...] subidos como LOTE inicial (honra `armed`).
    Devolve (sup, state) onde state registra spawns e stop-files tocados."""
    state = {"spawns": [], "opened_stopfiles": []}

    def fake_spawn(cmd, slot):
        p = FakeProc(cmd, slot)
        state["spawns"].append(p)
        return p

    class _W:                      # handle de arquivo simulado p/ o stop-file
        def __init__(self, path):
            state["opened_stopfiles"].append(path)

        def close(self):
            pass

    def fake_open(path, mode="r", *a, **k):
        return _W(path)

    # clock constante + grace_s=0 -> release encerra na hora (sem laço de espera no teste)
    sup = D.DuoSupervisor(
        py="py", frozen=False, liveroot=os.path.join("X", "live"), rawdir="raw", logdir="logs",
        day="2026-12-18", spawn=fake_spawn, open_fn=fake_open,
        sleep=lambda s: None, clock=lambda: 0.0, log=lambda *a, **k: None, grace_s=0.0)
    # neutraliza efeitos colaterais de disco do _build_cmd (makedirs / limpeza de stop-file velho)
    import iniciar_suprema_duo as _D
    _orig = {}
    for name in ("makedirs",):
        _orig[name] = getattr(_D.os, name)

    def _noop(*a, **k):
        return None
    _D.os.makedirs = _noop
    sup._test_restore = lambda: setattr(_D.os, "makedirs", _orig["makedirs"])

    if initial:
        for pid, hwnd in initial:
            sup.spawn_agent(pid, hwnd, armed=armed)
    return sup, state


def _rec_for(sup, pid):
    return sup.agents.get(pid)


def _cmd_has_armed(proc):
    return "--armed" in proc.cmd


# ---------------------------------------------------------------------------------------------
# EVENTO 1 — JANELA NOVA depois do start
# ---------------------------------------------------------------------------------------------
def test_janela_nova_ganha_agente_dry_paused():
    sup, state = make_sup(initial=[(111, 2001)], armed=False)
    assert set(sup.agents) == {111}
    # topologia muda: aparece a janela 222 (evento de ABRIR simulado)
    sup._discover = lambda: [(111, 2001), (222, 3002)]
    abertos, fechados = sup.reconcile()
    assert abertos == [222] and fechados == []
    assert set(sup.agents) == {111, 222}
    novo = _rec_for(sup, 222)
    assert novo is not None
    assert not _cmd_has_armed(novo.proc)                      # nasceu DRY/PAUSED (sem --armed)
    assert "--pid 222" in " ".join(novo.proc.cmd)
    sup._test_restore()


def test_janela_nova_nasce_dry_mesmo_com_duo_armado():
    # INVARIANTE: mesmo que o LOTE INICIAL tenha subido --armed (start deliberado), a janela que
    # aparece DEPOIS NÃO herda o armar — nasce DRY/PAUSED (regra 4: armar é gesto do Eduardo).
    sup, state = make_sup(initial=[(111, 2001)], armed=True)
    assert _cmd_has_armed(_rec_for(sup, 111).proc)            # inicial honra o start armado
    sup._discover = lambda: [(111, 2001), (222, 3002)]
    abertos, _ = sup.reconcile()
    assert abertos == [222]
    assert not _cmd_has_armed(_rec_for(sup, 222).proc)        # a NOVA nasce DRY, não arma
    sup._test_restore()


def test_reconcile_idempotente_sem_mudanca():
    # topologia estável -> nenhum spawn/release novo (não duplica agente)
    sup, state = make_sup(initial=[(111, 2001), (222, 3002)], armed=False)
    n0 = len(state["spawns"])
    sup._discover = lambda: [(111, 2001), (222, 3002)]
    abertos, fechados = sup.reconcile()
    assert abertos == [] and fechados == []
    assert len(state["spawns"]) == n0
    sup._test_restore()


# ---------------------------------------------------------------------------------------------
# EVENTO 2 — JANELA FECHADA (libera SÓ o agente dela; GlóriaDeuss-safe)
# ---------------------------------------------------------------------------------------------
def test_janela_fechada_libera_so_o_agente_dela():
    sup, state = make_sup(initial=[(111, 2001), (222, 3002)], armed=False)
    p111 = _rec_for(sup, 111).proc
    p222 = _rec_for(sup, 222).proc
    sf111 = _rec_for(sup, 111).child_stop
    sf222 = _rec_for(sup, 222).child_stop
    state["opened_stopfiles"].clear()                        # ignora limpeza de nascimento

    # evento de FECHAR: a janela 222 some da topologia
    sup._discover = lambda: [(111, 2001)]
    abertos, fechados = sup.reconcile()

    assert abertos == [] and fechados == [222]
    assert set(sup.agents) == {111}                          # 111 permanece supervisionado
    # o agente da janela fechada foi encerrado...
    assert p222.terminated is True
    assert sf222 in state["opened_stopfiles"]                # seu stop-file foi tocado
    # ...e o SOBREVIVENTE ficou INTACTO (nem stop-file, nem terminate) — incidente GlóriaDeuss
    assert p111.terminated is False
    assert p111.alive is True
    assert sf111 not in state["opened_stopfiles"]
    sup._test_restore()


def test_fechar_um_de_tres_nao_toca_os_outros_dois():
    sup, state = make_sup(initial=[(111, 2001), (222, 3002), (333, 4003)], armed=False)
    procs = {pid: _rec_for(sup, pid).proc for pid in (111, 222, 333)}
    state["opened_stopfiles"].clear()
    sup._discover = lambda: [(111, 2001), (333, 4003)]       # fecha SÓ a do meio (222)
    abertos, fechados = sup.reconcile()
    assert fechados == [222]
    assert procs[222].terminated is True
    assert procs[111].terminated is False and procs[333].terminated is False
    assert set(sup.agents) == {111, 333}
    sup._test_restore()


def test_slot_liberado_e_reusado_pela_proxima_janela():
    # fecha c0 (pid 111) -> slot 0 livre -> a PRÓXIMA janela nova reaproveita o slot 0
    sup, state = make_sup(initial=[(111, 2001), (222, 3002)], armed=False)
    assert _rec_for(sup, 111).slot == 0 and _rec_for(sup, 222).slot == 1
    sup._discover = lambda: [(222, 3002)]                    # fecha 111 -> libera slot 0
    sup.reconcile()
    assert 0 not in sup._used_slots
    sup._discover = lambda: [(222, 3002), (444, 5004)]       # nova janela 444
    sup.reconcile()
    assert _rec_for(sup, 444).slot == 0                      # reusou o slot liberado
    sup._test_restore()


# ---------------------------------------------------------------------------------------------
# ABRIR + FECHAR na MESMA passada (topologia com duas mudanças de uma vez)
# ---------------------------------------------------------------------------------------------
def test_abrir_e_fechar_na_mesma_reconcile():
    sup, state = make_sup(initial=[(111, 2001), (222, 3002)], armed=False)
    p222 = _rec_for(sup, 222).proc
    sup._discover = lambda: [(111, 2001), (555, 6005)]       # 222 fecha, 555 abre
    abertos, fechados = sup.reconcile()
    assert abertos == [555] and fechados == [222]
    assert set(sup.agents) == {111, 555}
    assert p222.terminated is True
    assert not _cmd_has_armed(_rec_for(sup, 555).proc)       # a nova nasce DRY
    sup._test_restore()


def test_shutdown_fim_de_sessao_para_todos():
    sup, state = make_sup(initial=[(111, 2001), (222, 3002)], armed=False)
    procs = [_rec_for(sup, pid).proc for pid in (111, 222)]
    sup.shutdown()
    assert all(p.terminated for p in procs)
    assert sup.agents == {}
    sup._test_restore()
