"""VIGIA UNIFICADO de RE-ENTRADA da Suprema (REBUY + ADD-ON) — Eduardo 26/11.

Junta as três camadas num só laço autônomo, uma por mesa/janela:
  (1) PERCEPÇÃO  — captura a janela e roda os detectores de IMAGEM já existentes
                   (suprema_rebuy.find_rebuy + suprema_addon.detect_addon) p/ saber se há OFERTA;
  (2) DECISÃO    — alimenta o NÚCLEO PURO reentry_policy.ReentryDecider (quando recomprar / sempre
                   add-on?), DEDUPLICADO (não re-dispara a mesma oferta) e LOGANDO o motivo;
  (3) EXECUÇÃO   — se a decisão é FAZER e o Henrique está ARMADO (control.execution_allowed()/armed),
                   CLICA reusando os executores de suprema_rebuy/suprema_addon, SOB o árbitro de
                   cursor (não arranca o cursor de outra ação). Em DRY, só loga "faria REBUY/ADDON".

READ-ONLY no protocolo; ação só por clique físico (SendInput). Separa percepção de decisão: a regra
vive no reentry_policy (testável offline); aqui é só o laço vivo + a mão-de-obra do clique.
"""
from __future__ import annotations

import time

import reentry_policy
from reentry_policy import ReentryDecider, ReentryConfig, REBUY, ADDON

__all__ = ["build_suprema_estado", "watch_suprema_reentry"]


def build_suprema_estado(frame, *, state_fn=None):
    """Monta o `estado` do reentry_policy a partir de UM frame da Suprema. Devolve
    (estado, rebuy_det, addon_det). `state_fn()` opcional enriquece com stack/fase/formato vivos
    (best-effort); sem ele, o núcleo decide só pela OFERTA (comportamento "recompra simples")."""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    rebuy_det = RB.find_rebuy(frame)
    # ADD-ON por-TILE: varre cada mesa da grade (não só a da direita). addon_det = a 1ª mesa com
    # oferta (carrega col/n_cols p/ o clique cair no tile certo); próximo ciclo pega a seguinte.
    addon_list = ADD.detect_addon_tiles(frame)
    addon_det = addon_list[0] if addon_list else {"detected": False, "clickable": False,
                                                  "clipped": False, "confirm": None, "raw": ""}
    # SINAL ROBUSTO (F36): o protocolo da Suprema expõe `mttaddonbreak` (0/1 = janela de add-on
    # ABERTA), `mtt_addon` (torneio OFERECE add-on) e o contador `addon`/`addons`. Se o state_fn os
    # entrega, a OFERTA é a verdade do protocolo (não depende de pixels frágeis que crasham no break).
    # O pixel continua valendo como FALLBACK e para LOCALIZAR o botão. Ver F34_CONTRACT no laudo.
    net_break = None          # janela de add-on aberta agora? (True/False) — None = state_fn não entrega
    addon_enabled = None      # o torneio oferece add-on?
    addons_count = None       # contador de add-ons já feitos (sobe 1 ao comprar = confirmação)
    if state_fn is not None:
        try:
            extra = state_fn() or {}
        except Exception:
            extra = {}
    else:
        extra = {}
    net_break = extra.get("addon_break")
    addon_enabled = extra.get("addon_enabled")
    addons_count = extra.get("addons_count")
    # oferta de add-on: se o PROTOCOLO está exposto (net_break != None), ele é AUTORIDADE — o pixel
    # sozinho NÃO dispara (mata o FALSO-POSITIVO do lobby de 17/12: botão vermelho 'X TUDO' + '879,85'
    # casavam o detector antigo fora de qualquer add-on). Sem protocolo (net_break None) -> fallback
    # por pixel (comportamento legado). O pixel segue servindo p/ LOCALIZAR o botão quando a janela abre.
    if net_break is not None:
        addon_present = bool(net_break)
    else:
        addon_present = bool(addon_list)
    estado = {
        "rebuy": {"present": bool(rebuy_det)},
        "addon": {"present": addon_present},
    }
    if state_fn is not None:
        estado["hero"] = {"stack_bb": extra.get("stack_bb"), "busted": extra.get("busted")}
        estado["mtt"] = {"phase": extra.get("phase"), "format": extra.get("format")}
        # LEI Eduardo: bb com que o hero VOLTARIA se recomprar (gate dos 50bb) + id do torneio (reset do
        # teto de 1 rebuy/torneio). Best-effort: só entram se o state_fn os fornecer.
        if extra.get("rebuy_stack_bb") is not None:
            estado["rebuy_stack_bb"] = extra.get("rebuy_stack_bb")
        if extra.get("tournament_id") is not None:
            estado["tournament_id"] = extra.get("tournament_id")
    # campos de add-on p/ a MÁQUINA DE ESTADOS do episódio (confirmação por stack/contador, falha, reabrir).
    estado["addon"].update({
        "break_active": net_break,            # None se o protocolo não foi exposto (só pixel)
        "enabled": addon_enabled,
        "addons_count": addons_count,
        "stack_bb": (extra.get("stack_bb") if state_fn is not None else None),
        "window_near": extra.get("addon_window_near") if state_fn is not None else None,
        "clickable": bool(addon_det.get("clickable")),
        "tournament_id": (extra.get("tournament_id") if state_fn is not None else None),
    })
    return estado, rebuy_det, addon_det


class AddonEpisode:
    """MÁQUINA DE ESTADOS do episódio de ADD-ON (F36, spec Eduardo 17/12). Vive FORA do loop de mão —
    a pop-up nasce no INTERVALO. Um episódio = uma janela de add-on (um `tournament_id`/borda de
    `break_active`). Garante: 1 compra por episódio (LATCH idempotente — dois cliques = cobrança DOBRADA),
    confirmação pelo STACK/contador `addons`, e FALHA registrada (log + banner) se a janela fechar sem compra.

    Estados: IDLE -> OPEN (oferta visível) -> CONFIRMED | FAILED. O CLIQUE é feito pelo executor do laço
    (confirm_addon_click); aqui mora a contabilidade do episódio e a decisão 'reabrir' (minimizada)."""

    IDLE, OPEN, CONFIRMED, FAILED = "IDLE", "OPEN", "CONFIRMED", "FAILED"

    def __init__(self, *, log=print, on_alert=None, clock=time.time, confirm_grow=1.10):
        self._log = log or (lambda *_a: None)
        self._on_alert = on_alert
        self._clock = clock
        self._confirm_grow = confirm_grow      # stack cresceu >= 10% = add-on entrou (fallback do contador)
        self.state = self.IDLE
        self._eid = None                       # id do episódio corrente (tournament_id ou carimbo de tempo)
        self._base_stack = None                # stack_bb no início do episódio (baseline p/ confirmação)
        self._base_count = None                # contador `addons` no início (sobe 1 ao comprar)
        self._attempted = False                # LATCH: já tentamos comprar NESTE episódio (anti-duplicado)
        self._t_open = None
        self._faria_logged = False             # "faria ADDON" logado 1x/episódio (DRY/pausado)
        self._reopen_logged = False            # aviso de reabrir logado 1x/episódio (minimizada)

    # --- sinais derivados do `estado['addon']` ---
    @staticmethod
    def _present(adk):
        # oferta ativa = janela do protocolo aberta (break_active True) OU pixel detectou.
        return bool(adk.get("break_active")) or bool(adk.get("present"))

    def _confirmed(self, adk):
        cnt = adk.get("addons_count")
        if cnt is not None and self._base_count is not None and cnt > self._base_count:
            return True                        # contador do protocolo subiu = add-on entrou (sinal forte)
        st = adk.get("stack_bb")
        if st is not None and self._base_stack is not None and st >= self._base_stack * self._confirm_grow:
            return True                        # stack cresceu (fallback quando o contador não vem)
        return False

    def mark_attempt(self):
        """O laço chama ao DISPARAR o clique de compra — fecha o latch (não re-dispara no episódio)."""
        self._attempted = True

    @property
    def attempted(self):
        return self._attempted

    def should_click(self, adk, *, armed):
        """True se é p/ CLICAR 'Comprar' agora: oferta aberta, botão clicável, armado e AINDA não tentado
        (latch). Idempotência em dobro (F34): mesmo que a percepção re-apareça, o episódio não re-compra."""
        return bool(self.state == self.OPEN and armed and not self._attempted
                    and adk.get("clickable"))

    def needs_reopen(self, adk, *, armed):
        """Minimizada: a janela do protocolo está ABERTA (break_active) mas o pixel NÃO acha o botão
        clicável — perdemos a 1ª aparição. Precisa reabrir o drawer/modal p/ então comprar."""
        return bool(self.state == self.OPEN and armed and not self._attempted
                    and adk.get("break_active") and not adk.get("clickable"))

    def update(self, adk):
        """Avança a máquina 1 tick a partir de `estado['addon']`. Loga transições. Retorna o estado."""
        now = self._clock()
        present = self._present(adk)
        eid = adk.get("tournament_id")
        if present and self.state in (self.IDLE, self.FAILED, self.CONFIRMED):
            # Borda de ABERTURA (ou episódio NOVO por tournament_id) -> reseta o latch e baseia a confirmação.
            if self.state != self.OPEN and (self.state != self.CONFIRMED or eid != self._eid):
                self.state = self.OPEN
                self._eid = eid
                self._base_stack = adk.get("stack_bb")
                self._base_count = adk.get("addons_count")
                self._attempted = False
                self._faria_logged = False
                self._reopen_logged = False
                self._t_open = now
                self._log("[REENTRY][ADDON] episódio ABERTO (break=%s enabled=%s stack=%s addons=%s) — "
                          "vigia dedicada; compra 1x idempotente." % (
                              adk.get("break_active"), adk.get("enabled"),
                              adk.get("stack_bb"), adk.get("addons_count")))
        elif self.state == self.OPEN:
            if self._confirmed(adk):
                self.state = self.CONFIRMED
                self._log("[REENTRY][ADDON] >>> CONFIRMADO pelo stack/contador (addons=%s stack=%s) — "
                          "add-on entrou." % (adk.get("addons_count"), adk.get("stack_bb")))
            elif not present:
                # janela FECHOU. Confirmado? então ok (tratado acima). Senão -> FALHA (nunca silêncio).
                if self._confirmed(adk):
                    self.state = self.CONFIRMED
                else:
                    self.state = self.FAILED
                    msg = ("[REENTRY][ADDON-FALHA] janela de add-on encerrada SEM compra confirmada "
                           "(tentou=%s stack=%s->%s addons_base=%s). Período perdido." % (
                               self._attempted, self._base_stack, adk.get("stack_bb"), self._base_count))
                    self._log(msg)
                    if self._on_alert is not None:
                        try:
                            self._on_alert(msg)          # CONTRATO F35: falha aparece no banner (vermelho)
                        except Exception:
                            pass
        return self.state


def _execute(kind, hwnd, C, rebuy_det, addon_det, *, armed, log, grab_detect):
    """Mão-de-obra do clique: roteia a decisão p/ o executor certo (reusa suprema_rebuy/suprema_addon,
    ambos arbitrados). Devolve True se clicou."""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    if kind == REBUY and rebuy_det:
        return RB.click_recompra(hwnd, C, rebuy_det, armed=armed, log=log)
    if kind == ADDON and addon_det:
        return ADD.confirm_addon_click(hwnd, C, addon_det, armed=armed, log=log,
                                       grab_detect=grab_detect)
    return False


def _net_addon_adk(state_fn):
    """Lê SÓ os sinais de add-on do protocolo via state_fn (sem precisar de frame). Usado quando a
    janela está minimizada/fora da tela (sem captura) p/ a máquina de estados do episódio não ficar
    cega no INTERVALO. Devolve um `adk` no formato de estado['addon'] (sem pixel) ou None."""
    if state_fn is None:
        return None
    try:
        extra = state_fn() or {}
    except Exception:
        return None
    if extra.get("addon_break") is None and extra.get("addon_window_near") is None:
        return None                                      # protocolo não expõe add-on -> nada a fazer
    return {"present": bool(extra.get("addon_break")), "break_active": extra.get("addon_break"),
            "enabled": extra.get("addon_enabled"), "addons_count": extra.get("addons_count"),
            "stack_bb": extra.get("stack_bb"), "window_near": extra.get("addon_window_near"),
            "clickable": False, "tournament_id": extra.get("tournament_id")}


def watch_suprema_reentry(hwnd, C, *, armed=False, control=None, cfg=None, seconds=0.0,
                          poll_s=1.5, state_fn=None, stop=None, grab=None, log=print,
                          clock=time.time, on_alert=None):
    """Laço do vigia unificado (roda em thread, igual aos outros guardas do suprema_agente).

      hwnd, C   : janela e suprema_click.
      armed     : fallback de permissão se `control` for None (DRY se False).
      control   : BotControl — o clique é gated por control.execution_allowed() (RUNNING clica,
                  PAUSED/DISABLED só loga), igual ao resto do Henrique.
      cfg       : ReentryConfig (política). None = defaults (add-on sempre; rebuy simples c/ gate).
      state_fn  : callable opcional -> {stack_bb, busted, phase, format} vivos (enriquece o gate).
      grab      : callable opcional -> frame BGR (injeção p/ teste); default captura a janela viva.
      stop      : threading.Event p/ parada limpa.

    NÃO clica em DRY: loga "faria REBUY/ADDON". NUNCA re-clica a mesma oferta (dedup no núcleo puro)."""
    decider = ReentryDecider(cfg=cfg or ReentryConfig(), clock=clock, log=lambda m: log(m))
    # MÁQUINA DE ESTADOS do episódio de add-on (F36): confirmação por stack/contador, falha->banner,
    # latch idempotente (1 compra/episódio). Separada do decider (que faz a borda do clique).
    episode = AddonEpisode(log=log, on_alert=on_alert, clock=clock)

    def _default_grab():
        import cv2
        import numpy as np
        from PIL import ImageGrab
        try:
            left, top, w, h = C.client_rect_screen(hwnd)
        except Exception:
            return None                                  # sem rect (janela sumiu) -> sem frame
        if not w or not h or int(w) <= 1 or int(h) <= 1:
            return None                                  # janela minimizada/sem área -> sem frame
        img = ImageGrab.grab(bbox=(left, top, left + int(w), top + int(h)), all_screens=True)
        arr = np.array(img)
        if arr is None or arr.size == 0 or arr.shape[0] < 2 or arr.shape[1] < 2:
            return None                                  # captura VAZIA (janela fora da tela) -> sem frame
        return cv2.cvtColor(arr, cv2.COLOR_RGB2BGR)      # nunca chama cvtColor em quadro vazio (!_src.empty)

    grab = grab or _default_grab

    def _grab_detect():                              # p/ o alarga-janela do add-on re-detectar
        import suprema_addon as ADD
        fr = grab()
        return fr, ADD.detect_addon(fr)

    t0 = clock()
    _cap_fail_since = None                            # episódio "sem captura": loga 1x, NÃO spamma (c1 minimizado)
    while (stop is None or not stop.is_set()) and (seconds <= 0 or clock() - t0 < seconds):
        frame = None
        try:
            frame = grab()                            # _default_grab devolve None (não estoura) se a janela some
        except Exception:
            frame = None                              # captura que ainda estoure -> trata como sem-frame (não derruba)
        if frame is None:                             # janela minimizada/fora da tela -> pula SEM spammar
            if _cap_fail_since is None:
                _cap_fail_since = clock()
                log("[REENTRY] janela sem captura (minimizada/fora da tela?) — detecção pausada até voltar.")
            # SPEC F36 pt.3/4: mesmo SEM captura, o protocolo (net) pode dizer que a janela de add-on
            # está ABERTA. Dirige a máquina de estados pelo net p/ (a) sinalizar 'reabrir' (minimizada)
            # e (b) NUNCA deixar o período fechar em silêncio -> registra FALHA se fechar sem compra.
            _adk = _net_addon_adk(state_fn)
            if _adk is not None:
                _prev = episode.state
                episode.update(_adk)
                allowed = control.execution_allowed() if control is not None else armed
                if episode.needs_reopen(_adk, armed=allowed) and _prev != episode.OPEN:
                    log("[REENTRY][ADDON] janela ABERTA no protocolo mas sem captura p/ localizar/clicar "
                        "'Comprar' — restaure/abra a mesa p/ o add-on ser comprado.")
            if stop is not None:
                if stop.wait(poll_s):
                    break
            else:
                time.sleep(poll_s)
            continue
        if _cap_fail_since is not None:               # captura voltou -> loga 1x a retomada e rearma o episódio
            log("[REENTRY] captura retomada (após %.0fs) — detecção ativa." % (clock() - _cap_fail_since))
            _cap_fail_since = None
        try:
            estado, rebuy_det, addon_det = build_suprema_estado(frame, state_fn=state_fn)
        except Exception as e:
            log("[REENTRY] detecção falhou: %s" % e)
            if stop is not None and stop.wait(poll_s):
                break
            elif stop is None:
                time.sleep(poll_s)
            continue
        # MÁQUINA DE ESTADOS do episódio de add-on (confirmação/falha/latch) ANTES do clique.
        adk = estado.get("addon") or {}
        episode.update(adk)
        dec = decider.update(estado)                 # emite a DECISÃO (policy + log) p/ REBUY e ADD-ON
        allowed = control.execution_allowed() if control is not None else armed
        # --- REBUY: segue 100% pelo decider (borda única, política de recompra). ---
        if dec is not None and dec.kind == REBUY:
            if not dec.do:
                pass                                 # o núcleo já logou o motivo da ABSTENÇÃO
            elif not allowed:
                st = control.state if control is not None else "DRY"
                log("[REENTRY] faria REBUY (%s: não clica)" % st)
            else:
                try:
                    _execute(REBUY, hwnd, C, rebuy_det, addon_det, armed=True, log=log,
                             grab_detect=_grab_detect)
                except Exception as e:
                    log("[REENTRY] execução de REBUY falhou: %s" % e)
        # --- ADD-ON: o CLIQUE é dirigido pela MÁQUINA DE ESTADOS (retry dentro do período, latch
        #     idempotente), não pela borda única do decider — assim uma 1ª aparição perdida/minimizada
        #     ainda é comprada quando a captura achar o 'Comprar', e NUNCA se compra duas vezes. ---
        addon_ok = bool((cfg or ReentryConfig()).addon_enabled)
        if episode.state == episode.OPEN and addon_ok and not episode.attempted:
            if not allowed:
                st = control.state if control is not None else "DRY"
                if not episode._faria_logged:        # loga "faria ADDON" 1x por episódio (não spamma)
                    log("[REENTRY] faria ADDON (%s: não clica)" % st)
                    episode._faria_logged = True
            elif episode.should_click(adk, armed=allowed):
                try:
                    _clicked = _execute(ADDON, hwnd, C, rebuy_det, addon_det, armed=True, log=log,
                                        grab_detect=_grab_detect)
                    if _clicked:
                        episode.mark_attempt()       # latch: fecha SÓ se clicou de fato (botão achado)
                except Exception as e:
                    log("[REENTRY] execução de ADDON falhou: %s" % e)
            elif episode.needs_reopen(adk, armed=allowed):
                if not episode._reopen_logged:       # minimizada: avisa 1x que precisa reabrir p/ comprar
                    log("[REENTRY][ADDON] oferta ABERTA mas botão 'Comprar' não localizado (minimizada?) "
                        "— restaure/alargue a mesa p/ comprar dentro do período.")
                    episode._reopen_logged = True
        # ANTECIPAÇÃO (SPEC pt.5): o relógio só ADENSA a vigília — janela do add-on se aproximando
        # (net `window_near`) encurta o poll. NUNCA dispara compra: a compra só nasce da LEITURA da oferta.
        _poll = poll_s
        if adk.get("window_near") or (adk.get("break_active") and episode.state == episode.OPEN):
            _poll = min(poll_s, 0.5)
        if stop is not None:
            if stop.wait(_poll):
                break
        else:
            time.sleep(_poll)
