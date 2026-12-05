"""MOTOR DE ACELERAÇÃO do EXEC (cursor + step-delays) do suprema_click (Eduardo 02/12).

Prova, OFFLINE (sem janela/clique real): (1) a curva exec_accel_factor reusa a do think-time com PISO
mais conservador — 1 tela = 1.0 (INALTERADO), N telas < 1.0 e nunca abaixo do piso; (2) _scaled_delay
comprime o delay com piso absoluto e NUNCA aumenta nem muda o de 1 tela; (3) execute() com n_tables
acelera os step/panel-delays (acima do piso) e repassa o speed_factor ao cursor; sem n_tables é idêntico
ao de hoje; (4) o cursor (_click_sendinput) encurta a DURAÇÃO do trajeto por speed_factor (min-jerk).
"""
import inspect

import human_timing as HT
import suprema_click as C
import suprema_act as A
from cursor_trajectory import TrajectoryGenerator


# ---- curva exec_accel_factor ------------------------------------------------------------------
def test_uma_tela_fator_1_inalterado():
    assert C.exec_accel_factor(1) == 1.0
    assert C.exec_accel_factor(n_tables=1) == 1.0


def test_n_telas_acelera_mas_acima_do_piso():
    # monotônico decrescente até saturar no piso; sempre em (EXEC_MIN_FACTOR .. 1.0].
    anterior = 1.0
    for n in (2, 3, 4, 6, 8, 12):
        f = C.exec_accel_factor(n)
        assert C.EXEC_MIN_FACTOR <= f < 1.0, (n, f)
        assert f <= anterior + 1e-9, (n, f, anterior)
        anterior = f


def test_nunca_abaixo_do_piso_conservador():
    # mesmo com MUITAS telas, o fator do EXEC não desce ao piso do think (0.15): fica no EXEC_MIN_FACTOR.
    assert C.exec_accel_factor(999) == C.EXEC_MIN_FACTOR
    assert C.EXEC_MIN_FACTOR > HT._MIN_ACCEL     # EXEC é mais conservador que o think


def test_reusa_a_mesma_curva_do_think():
    # é EXATAMENTE max(piso, human_timing.accel_factor(n)) — reuso da curva existente, não outra.
    for n in (1, 2, 3, 4, 5, 6, 8):
        assert C.exec_accel_factor(n) == max(C.EXEC_MIN_FACTOR, HT.accel_factor(n))


def test_fonte_de_telas_injetavel():
    try:
        C.set_tables_source(lambda: 4)
        assert C.exec_accel_factor() == C.exec_accel_factor(4)
        C.set_tables_source(lambda: 1)
        assert C.exec_accel_factor() == 1.0
        C.set_tables_source(lambda: (_ for _ in ()).throw(RuntimeError))  # fonte quebrada
        assert C.exec_accel_factor() == 1.0                               # falha -> 1 tela (sem accel)
    finally:
        C.set_tables_source(None)


# ---- _scaled_delay ----------------------------------------------------------------------------
def test_scaled_delay_fator_1_intacto():
    assert C._scaled_delay(0.5, 1.0, C.PANEL_DELAY_FLOOR_S) == 0.5
    assert C._scaled_delay(0.15, 1.0, C.STEP_DELAY_FLOOR_S) == 0.15


def test_scaled_delay_comprime_mas_respeita_piso():
    d = 0.5
    s = C._scaled_delay(d, 0.5, C.PANEL_DELAY_FLOOR_S)
    assert s < d and s >= C.PANEL_DELAY_FLOOR_S          # menor, mas não abaixo do piso absoluto
    # piso domina quando d*fator cairia abaixo dele
    assert C._scaled_delay(0.5, 0.2, C.PANEL_DELAY_FLOOR_S) == C.PANEL_DELAY_FLOOR_S


def test_scaled_delay_nunca_aumenta_delay_pequeno():
    # delay já menor que o piso não pode ser AUMENTADO (senão pioraria o timing de 1 tela).
    assert C._scaled_delay(0.15, 0.5, C.STEP_DELAY_FLOOR_S) == 0.15
    assert C._scaled_delay(0.10, 0.5, C.PANEL_DELAY_FLOOR_S) == 0.10


# ---- execute(): delays acelerados vs. inalterados ---------------------------------------------
def _delays_for(plan, **kw):
    _orig = C.frac_to_screen_room
    C.frac_to_screen_room = lambda h, fx, fy, i, n: (int(fx * 1000), int(fy * 1000))
    ds = []
    try:
        C.execute(plan, 1, armed=True, mover=lambda x, y: None,
                  sleeper=lambda d: ds.append(round(d, 4)), **kw)
    finally:
        C.frac_to_screen_room = _orig
    return ds


def test_execute_sem_n_tables_identico_a_hoje():
    # n_tables None => fator 1.0 => delays EXATAMENTE os passados (comportamento atual).
    ds = _delays_for({'action': A.RAISE, 'preset': '2X'}, step_delay=0.15, panel_delay=0.5)
    assert ds == [0.5, 0.15]


def test_execute_multimesa_acelera_os_delays():
    base = _delays_for({'action': A.RAISE, 'preset': '2X'}, step_delay=0.5, panel_delay=0.5)
    acc = _delays_for({'action': A.RAISE, 'preset': '2X'}, step_delay=0.5, panel_delay=0.5, n_tables=6)
    assert acc[0] < base[0] and acc[1] < base[1]          # painel e step menores em multi-mesa
    assert acc[0] >= C.PANEL_DELAY_FLOOR_S                 # painel nunca abaixo do piso (render)
    assert acc[1] >= C.STEP_DELAY_FLOOR_S                  # step nunca abaixo do piso


def test_execute_uma_tela_igual_sem_accel():
    a = _delays_for({'action': A.RAISE, 'preset': '2X'}, step_delay=0.5, panel_delay=0.5, n_tables=1)
    b = _delays_for({'action': A.RAISE, 'preset': '2X'}, step_delay=0.5, panel_delay=0.5)
    assert a == b == [0.5, 0.5]


# ---- execute(): speed_factor chega ao cursor --------------------------------------------------
def test_execute_repassa_speed_factor_ao_cursor():
    _orig_fr = C.frac_to_screen_room
    _orig_click = C._click_sendinput
    C.frac_to_screen_room = lambda h, fx, fy, i, n: (int(fx * 1000), int(fy * 1000))
    got = []
    C._click_sendinput = lambda x, y, speed_factor=None: got.append(speed_factor)
    try:
        got.clear()
        C.execute({'action': A.FOLD}, 1, armed=True, n_tables=4, sleeper=lambda d: None)
        assert got and abs(got[0] - C.exec_accel_factor(4)) < 1e-9
        got.clear()
        C.execute({'action': A.FOLD}, 1, armed=True, sleeper=lambda d: None)   # sem n_tables
        assert got == [1.0]
    finally:
        C.frac_to_screen_room = _orig_fr
        C._click_sendinput = _orig_click


# ---- cursor: a DURAÇÃO do trajeto encolhe por speed_factor (min-jerk) --------------------------
class _FakeAdapter:
    """Adaptador de cursor fake: registra os move_to; cursor começa longe do alvo (trajeto real)."""
    def __init__(self):
        self.moves = []
    def cursor_pos(self):
        return (0, 0)
    def move_to(self, x, y):
        self.moves.append((x, y))
    def click_once(self, x, y):
        self.moves.append(('click', x, y))


def test_cursor_duracao_encolhe_com_speed_factor(monkeypatch):
    # Com RELÓGIO fake (determinístico), o laço de movimento do _click_sendinput roda por ~plan.duration_s.
    # Como plan.duration_s é multiplicado por speed_factor, o acelerado (sf=0.5) gasta MENOS tempo que o
    # cheio (sf=1.0). O relógio avança só nos sleeps (0.008 por tick + 0.04 de assentamento em ambos).
    import time as _time
    import cursor_trajectory as CT

    def run(sf):
        clk = {'t': 0.0}
        monkeypatch.setattr(_time, 'monotonic', lambda: clk['t'])
        monkeypatch.setattr(_time, 'sleep', lambda s: clk.__setitem__('t', clk['t'] + float(s)))
        tg = TrajectoryGenerator(clock=lambda: clk['t'])
        monkeypatch.setattr(C, '_smooth_cursor', lambda: (_FakeAdapter(), tg))
        t0 = clk['t']
        C._click_sendinput(800, 600, speed_factor=sf)
        return clk['t'] - t0

    dur_full = run(1.0)
    dur_fast = run(0.5)
    # alvo longe (dist ~1000px) -> Fitts dá duração substancial; acelerado gasta menos tempo de laço.
    assert dur_fast < dur_full, (dur_fast, dur_full)
    # sanidade: a curva min-jerk (perfil de velocidade) é a mesma — só o TEMPO total muda, não o formato.
    assert CT.min_jerk_s(0.0) == 0.0 and CT.min_jerk_s(1.0) == 1.0


# ---- assinatura: n_tables opcional, default seguro --------------------------------------------
def test_assinatura_n_tables_opcional_default_none():
    sig = inspect.signature(C.execute)
    assert 'n_tables' in sig.parameters
    assert sig.parameters['n_tables'].default is None     # sem informar -> sem aceleração (seguro)


if __name__ == '__main__':
    for name in list(globals()):
        if name.startswith('test_') and callable(globals()[name]):
            fn = globals()[name]
            if 'monkeypatch' in inspect.signature(fn).parameters:
                continue
            fn()
            print('OK', name)
    print('TODOS PASSARAM (exceto os que exigem monkeypatch -> rodar via pytest)')
