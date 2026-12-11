"""BLOCO 0 — RE-SCAN EXECUTOR (rascunho, ainda NÃO fiado no caminho vivo).

Orquestra a localização da UI de ação da Suprema SEM abstenção silenciosa: quando é a vez do herói
(prova de PROTOCOLO: `SupremaTable.hero_turn_active`) e a barra de ação não é achada na 1ª leitura,
RE-ESCANEIA com backoff DENTRO do relógio da mão; só desiste com FALHA ALTA (nunca o antigo
`ABSTAIN_NO_ACTION_UI` silencioso). A prova de turno é de ESTADO, não de visão — a visão é só a
*affordance* de clique (trava da Camille: painel de preseleção NÃO prova turno).

PURO/INJETÁVEL: `detect`, `turn_active`, `now`, `sleep` são injetados — testável sem tela e sem dormir.
Usa a guarda de pré-clique REAL `suprema_action_vision.preclick_allows` (não reimplementa a política).

DESFECHOS:
  - CLICK  : a vez está ligada e a barra está presente e segura -> pode clicar (revalidado no instante).
  - FALHA  : a vez seguia ligada mas a UI não apareceu até o teto do relógio -> FALHA_EXECUCAO_UI (log
             ALTO + screenshot via `on_fail`), NUNCA silêncio.
  - STOP   : a vez caiu (relógio foi p/ vilão / fim de mão / preseleção) -> não clica, NÃO é falha.
  - ABORT  : a vez caiu ENTRE achar a barra e o clique -> revalidação no clique aborta.

Parâmetros default = SUGESTÃO (decisão de design nº1, aguarda aval da Camille): N=4 tentativas,
backoff 150/300/600/1200 ms, teto <= 40% do `countdown.sec` restante (piso 1s, teto 8s).
"""
import time as _time

import suprema_action_vision as _AV

# --- desfechos (strings estáveis p/ log/relatório) ---------------------------------------------------
CLICK = 'CLICK'
FALHA = 'FALHA_EXECUCAO_UI'
STOP = 'STOP_TURN_LOST'
ABORT = 'ABORT_TURN_LOST_AT_CLICK'

# --- parâmetros default (decisão de design nº1 — Camille ratifica) ----------------------------------
DEFAULT_BACKOFF = (0.15, 0.30, 0.60, 1.20)     # N=4 tentativas
DEFAULT_BUDGET_FRAC = 0.40                      # teto <= 40% do countdown.sec restante
DEFAULT_BUDGET_FLOOR = 1.0                      # piso conservador quando não há relógio
DEFAULT_BUDGET_CAP = 8.0                        # teto absoluto (não re-escanear a mão inteira)


def budget_from_clock(countdown_sec, *, frac=DEFAULT_BUDGET_FRAC,
                      floor=DEFAULT_BUDGET_FLOOR, cap=DEFAULT_BUDGET_CAP):
    """Teto de tempo (s) do re-scan a partir do relógio RESTANTE da mão. Sem relógio/<=0 -> piso."""
    try:
        s = float(countdown_sec)
    except (TypeError, ValueError):
        return floor
    if s <= 0:
        return floor
    return max(floor, min(cap, frac * s))


def rescan_until_actionable(detect, turn_active, action, *, budget_s,
                            backoff=DEFAULT_BACKOFF, now=None, sleep=None,
                            on_attempt=None, on_fail=None):
    """Re-escaneia a UI de ação até poder clicar, falhar ALTO, ou parar (vez caiu).

    detect()      -> det (dict de `detect_action_ui`/`window_detect`; {'state': ...}).
    turn_active() -> bool (hero_turn_active VIVO, relido a cada volta).
    action        -> ação planejada (p/ a guarda real preclick_allows; ex.: suprema_act.FOLD).
    budget_s      -> teto de tempo (use `budget_from_clock(countdown.sec)`).
    backoff       -> delays entre re-tentativas (default 150/300/600/1200 ms).
    now/sleep     -> relógio/espera injetáveis (default time.monotonic/time.sleep).
    on_attempt(i, why, det) -> callback best-effort a cada miss (diagnóstico).
    on_fail(why, det)       -> callback best-effort na FALHA (log ALTO + screenshot).

    Retorna (outcome, reason, det_final).
    """
    now = now or _time.monotonic
    sleep = sleep or _time.sleep
    t0 = now()
    attempt = 0
    last_det = None
    while True:
        if not turn_active():                         # trava de turno: fora da vez -> não clica
            return STOP, 'vez_caiu', last_det
        det = detect()
        last_det = det
        ok, why = _AV.preclick_allows(action, det)
        if ok:
            if not turn_active():                     # revalidação NO instante do clique
                return ABORT, 'vez_caiu_no_clique', det
            return CLICK, why, det
        # não-OK: barra ausente (NONE) ou painel aberto p/ clique único -> re-scan se couber no relógio
        if on_attempt:
            try:
                on_attempt(attempt, why, det)
            except Exception:
                pass
        if attempt >= len(backoff) or (now() - t0) >= budget_s:
            if on_fail:
                try:
                    on_fail(why, det)                 # FALHA_EXECUCAO_UI: log ALTO + screenshot
                except Exception:
                    pass
            return FALHA, why, last_det
        sleep(backoff[attempt])
        attempt += 1
