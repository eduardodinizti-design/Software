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
    (best-effort); sem ele, o núcleo decide só pela OFERTA (comportamento "recompra simples").

    CONTRATO do state_fn() -> dict (todo campo é OPCIONAL; só entra no `estado` se vier não-None):
      stack_bb, busted          -> estado['hero'] {stack_bb, busted}
      phase, format             -> estado['mtt']  {phase, format}
      rebuy_stack_bb            -> estado['rebuy_stack_bb'] (bb do retorno; gate dos 50bb)
      tournament_id            -> estado['tournament_id']  (teto de 1 rebuy/torneio)
      room (F36)               -> estado['room']          (claim do add-on POR TORNEIO/janela)
      addons_count (F36)       -> estado['addons_count']  (claim do add-on POR CONTAGEM)
      addon_break (F36)        -> estado['addon_break']   (janela de intervalo ~:55->:00, add-on liberado)
    Produtor vivo: suprema_agente._reentry_extra_fields (via _reentry_state_fn)."""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    rebuy_det = RB.find_rebuy(frame)
    # ADD-ON por-TILE: varre cada mesa da grade (não só a da direita). addon_det = a 1ª mesa com
    # oferta (carrega col/n_cols p/ o clique cair no tile certo); próximo ciclo pega a seguinte.
    addon_list = ADD.detect_addon_tiles(frame)
    addon_det = addon_list[0] if addon_list else {"detected": False, "clickable": False,
                                                  "clipped": False, "confirm": None, "raw": ""}
    estado = {
        "rebuy": {"present": bool(rebuy_det)},
        "addon": {"present": bool(addon_list)},
    }
    if state_fn is not None:
        try:
            extra = state_fn() or {}
        except Exception:
            extra = {}
        estado["hero"] = {"stack_bb": extra.get("stack_bb"), "busted": extra.get("busted")}
        estado["mtt"] = {"phase": extra.get("phase"), "format": extra.get("format")}
        # LEI Eduardo: bb com que o hero VOLTARIA se recomprar (gate dos 50bb) + id do torneio (reset do
        # teto de 1 rebuy/torneio). Best-effort: só entram se o state_fn os fornecer.
        if extra.get("rebuy_stack_bb") is not None:
            estado["rebuy_stack_bb"] = extra.get("rebuy_stack_bb")
        if extra.get("tournament_id") is not None:
            estado["tournament_id"] = extra.get("tournament_id")
        # F36-contrato (Eduardo): superfície p/ o claim do ADD-ON distinguir POR TORNEIO/janela (room)
        # e POR CONTAGEM de add-ons (addons_count), + a janela de intervalo (addon_break). Best-effort:
        # cada um só entra no estado se o state_fn o fornecer (a F36 lê estado['room']/['addons_count']/
        # ['addon_break'] p/ chavear o AddonEpisode/claim; ausência => campo some, não quebra).
        if extra.get("room") is not None:
            estado["room"] = extra.get("room")
        if extra.get("addons_count") is not None:
            estado["addons_count"] = extra.get("addons_count")
        if extra.get("addon_break") is not None:
            estado["addon_break"] = extra.get("addon_break")
    return estado, rebuy_det, addon_det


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


def watch_suprema_reentry(hwnd, C, *, armed=False, control=None, cfg=None, seconds=0.0,
                          poll_s=1.5, state_fn=None, stop=None, grab=None, log=print,
                          clock=time.time):
    """Laço do vigia unificado (roda em thread, igual aos outros guardas do suprema_agente).

      hwnd, C   : janela e suprema_click.
      armed     : fallback de permissão se `control` for None (DRY se False).
      control   : BotControl — o clique é gated por control.execution_allowed() (RUNNING clica,
                  PAUSED/DISABLED só loga), igual ao resto do Henrique.
      cfg       : ReentryConfig (política). None = defaults (add-on sempre; rebuy simples c/ gate).
      state_fn  : callable opcional -> {stack_bb, busted, phase, format, rebuy_stack_bb, tournament_id,
                  room, addons_count, addon_break} vivos (enriquece o gate / claim; ver o CONTRATO em
                  build_suprema_estado). Best-effort: cada campo entra só se o state_fn o fornecer.
      grab      : callable opcional -> frame BGR (injeção p/ teste); default captura a janela viva.
      stop      : threading.Event p/ parada limpa.

    NÃO clica em DRY: loga "faria REBUY/ADDON". NUNCA re-clica a mesma oferta (dedup no núcleo puro)."""
    decider = ReentryDecider(cfg=cfg or ReentryConfig(), clock=clock, log=lambda m: log(m))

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
        dec = decider.update(estado)
        if dec is not None:
            allowed = control.execution_allowed() if control is not None else armed
            if not dec.do:
                pass                                 # o núcleo já logou o motivo da ABSTENÇÃO
            elif not allowed:
                st = control.state if control is not None else "DRY"
                log("[REENTRY] faria %s (%s: não clica)" % (dec.kind, st))
            else:
                try:
                    _execute(dec.kind, hwnd, C, rebuy_det, addon_det, armed=True, log=log,
                             grab_detect=_grab_detect)
                except Exception as e:
                    log("[REENTRY] execução de %s falhou: %s" % (dec.kind, e))
        if stop is not None:
            if stop.wait(poll_s):
                break
        else:
            time.sleep(poll_s)
