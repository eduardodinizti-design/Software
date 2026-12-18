"""F36 — máquina de estados do ADD-ON + robustez de captura + fim do falso-positivo do lobby.

Cobre a causa-raiz e a correção (Eduardo 17/12, "o agente ARMADO não clicou no add-on"):
  (A) detector crash-proof: frame VAZIO não estoura cv2.cvtColor (!_src.empty), degrada p/ não-detectado;
  (B) máquina de estados do episódio: oferta aberta -> compra 1x (latch idempotente) -> confirma por
      stack/contador; período fechado SEM compra -> FALHA no log E no banner (contrato F35), nunca silêncio;
  (C) sinal ROBUSTO do protocolo (mttaddonbreak) dirige o episódio mesmo SEM captura (minimizada);
  (D) idempotência em dobro (F34): segundo tick do mesmo episódio NÃO re-compra.

Tudo OFFLINE: sem Suprema viva, sem OCR real (frames sintéticos), sem clique físico."""
import numpy as np

import reentry_watcher as W
from reentry_watcher import AddonEpisode


# ----------------------------------------------------------------------------- (A) crash-proof
def test_detect_addon_frame_vazio_nao_crasha():
    import suprema_addon as ADD
    for bad in (None, np.zeros((0, 0, 3), np.uint8), np.zeros((1, 1, 3), np.uint8)):
        d = ADD.detect_addon(bad)                 # NÃO pode levantar OpenCV !_src.empty()
        assert d["detected"] is False and d["clickable"] is False


def test_detect_addon_tiles_frame_vazio_e_recorte_degenerado_nao_crasha():
    import suprema_addon as ADD
    assert ADD.detect_addon_tiles(None) == []
    assert ADD.detect_addon_tiles(np.zeros((0, 0, 3), np.uint8)) == []
    # frame real-ish largo (vira multi-coluna) totalmente preto: recortes não podem crashar.
    assert ADD.detect_addon_tiles(np.zeros((200, 800, 3), np.uint8)) == []


def test_detect_addon_comprar_frame_vazio_degrada():
    import suprema_addon as ADD
    d = ADD.detect_addon_comprar(None)
    assert d["detected"] is False and d["source"] == "comprar"


# --------------------------------------------------------------- máquina de estados (unitário puro)
def _adk(**kw):
    base = dict(present=False, break_active=None, enabled=None, addons_count=None,
                stack_bb=None, window_near=None, clickable=False, tournament_id="T1")
    base.update(kw)
    return base


def test_episodio_confirma_por_contador_addons():
    logs, alerts = [], []
    ep = AddonEpisode(log=logs.append, on_alert=alerts.append, clock=lambda: 0.0)
    ep.update(_adk(break_active=True, present=True, addons_count=0, stack_bb=10.0))
    assert ep.state == AddonEpisode.OPEN and ep.attempted is False
    ep.mark_attempt()                                     # laço clicou 'Comprar'
    # contador do protocolo sobe 0 -> 1: add-on ENTROU.
    ep.update(_adk(break_active=True, present=True, addons_count=1, stack_bb=10.0))
    assert ep.state == AddonEpisode.CONFIRMED
    assert any("CONFIRMADO" in m for m in logs) and alerts == []


def test_episodio_confirma_por_stack_quando_sem_contador():
    ep = AddonEpisode(log=lambda *_: None, clock=lambda: 0.0)
    ep.update(_adk(break_active=True, present=True, stack_bb=12.0))     # baseline 12bb
    ep.update(_adk(break_active=True, present=True, stack_bb=40.0))     # +300k fichas -> stack dispara
    assert ep.state == AddonEpisode.CONFIRMED


def test_episodio_fecha_sem_compra_vira_FALHA_no_log_e_no_banner():
    logs, alerts = [], []
    ep = AddonEpisode(log=logs.append, on_alert=alerts.append, clock=lambda: 0.0)
    ep.update(_adk(break_active=True, present=True, stack_bb=10.0))     # abriu
    ep.update(_adk(break_active=False, present=False, stack_bb=10.0))   # fechou SEM compra
    assert ep.state == AddonEpisode.FAILED
    assert any("ADDON-FALHA" in m for m in logs)          # nunca silêncio: log
    assert alerts and "ADDON-FALHA" in alerts[0]          # e banner (contrato F35)


def test_episodio_latch_idempotente_nao_reabre_no_mesmo_torneio():
    ep = AddonEpisode(log=lambda *_: None, clock=lambda: 0.0)
    ep.update(_adk(break_active=True, present=True, addons_count=0, stack_bb=10.0))
    ep.mark_attempt()
    ep.update(_adk(break_active=True, present=True, addons_count=1, stack_bb=10.0))
    assert ep.state == AddonEpisode.CONFIRMED
    # a oferta continua visível (ticks seguintes) no MESMO torneio -> NÃO reabre nem re-tenta.
    ep.update(_adk(break_active=True, present=True, addons_count=1, stack_bb=10.0, tournament_id="T1"))
    assert ep.state == AddonEpisode.CONFIRMED and ep.attempted is True


def test_episodio_minimizada_pede_reabrir():
    ep = AddonEpisode(log=lambda *_: None, clock=lambda: 0.0)
    adk = _adk(break_active=True, present=True, clickable=False, stack_bb=10.0)
    ep.update(adk)
    assert ep.state == AddonEpisode.OPEN
    assert ep.needs_reopen(adk, armed=True) is True       # aberta no protocolo, sem botão clicável
    assert ep.should_click(adk, armed=True) is False      # não clica no vazio


# ------------------------------------------------------ integração no laço (net dirige, sem pixel)
class _Stepper:
    def __init__(self, n):
        self.left = n

    def is_set(self):
        return self.left <= 0

    def wait(self, _t):
        self.left -= 1
        return self.left <= 0


class _C:
    def frac_to_screen(self, *a, **k):
        return (0, 0)

    def _click_sendinput(self, *a, **k):
        pass


def test_net_dirige_episodio_sem_captura_e_loga_falha(monkeypatch):
    """Janela MINIMIZADA (grab=None) mas o PROTOCOLO diz: break abre e depois fecha SEM compra ->
    o episódio NÃO fica cego e registra FALHA (log + banner). Sinal robusto > pixel frágil."""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    monkeypatch.setattr(ADD, "detect_addon_tiles", lambda f: [])
    seq = iter([
        {"addon_break": True, "addon_enabled": True, "addons_count": 0, "stack_bb": 10.0},
        {"addon_break": True, "addon_enabled": True, "addons_count": 0, "stack_bb": 10.0},
        {"addon_break": False, "addon_enabled": True, "addons_count": 0, "stack_bb": 10.0},
        {"addon_break": False, "addon_enabled": True, "addons_count": 0, "stack_bb": 10.0},
    ])
    logs, alerts = [], []
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: next(seq), stop=_Stepper(4),
                            grab=lambda: None, log=logs.append, clock=lambda: 0.0,
                            on_alert=alerts.append)
    assert any("ADDON-FALHA" in m for m in logs)
    assert alerts and "ADDON-FALHA" in alerts[0]


def test_lobby_like_pixel_sem_break_nao_falha_sem_oferta(monkeypatch):
    """Sanidade: sem oferta nenhuma (pixel não detecta, net diz break=False) o episódio fica IDLE,
    nada de falso-positivo de FALHA. (O FP do lobby 17/12 vinha do pixel; o gate net o neutraliza.)"""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    monkeypatch.setattr(ADD, "detect_addon_tiles", lambda f: [])
    logs = []
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: {"addon_break": False, "stack_bb": 50.0},
                            stop=_Stepper(3), grab=lambda: "FRAME", log=logs.append, clock=lambda: 0.0)
    assert not any("ADDON" in m for m in logs)


def test_net_gate_vence_falso_positivo_do_pixel(monkeypatch):
    """O FP do lobby 17/12: o PIXEL 'detecta' add-on (botão vermelho 'X TUDO' + '879,85') mas o
    PROTOCOLO diz break=False -> NÃO abre episódio, NÃO clica. O net é AUTORIDADE sobre o pixel frágil."""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    # pixel finge detectar (como no FP do lobby): clicável, com confirm.
    monkeypatch.setattr(ADD, "detect_addon_tiles",
                        lambda f: [{"detected": True, "clickable": True, "clipped": False,
                                    "confirm": (0.9, 0.7), "col": 0, "n_cols": 2}])
    clicks = []
    monkeypatch.setattr(ADD, "confirm_addon_click",
                        lambda hwnd, C, det, **k: (clicks.append(("ADDON", k.get("armed"))) or True))
    logs = []
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: {"addon_break": False, "stack_bb": 50.0},
                            stop=_Stepper(3), grab=lambda: "FRAME", log=logs.append, clock=lambda: 0.0)
    assert clicks == []                                   # net=False manda: nada de clique no lobby
    assert not any("ADDON" in m for m in logs)


def test_net_break_true_com_pixel_clicavel_compra_uma_vez(monkeypatch):
    """Protocolo diz break ABERTO e o pixel acha o botão 'Comprar' clicável -> compra 1x e latch."""
    import suprema_rebuy as RB
    import suprema_addon as ADD
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    monkeypatch.setattr(ADD, "detect_addon_tiles",
                        lambda f: [{"detected": True, "clickable": True, "clipped": False,
                                    "confirm": (0.5, 0.6), "col": 0, "n_cols": 1}])
    clicks = []
    monkeypatch.setattr(ADD, "confirm_addon_click",
                        lambda hwnd, C, det, **k: (clicks.append(("ADDON", k.get("armed"))) or True))
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: {"addon_break": True, "addon_enabled": True,
                                              "addons_count": 0, "stack_bb": 10.0},
                            stop=_Stepper(4), grab=lambda: "FRAME", log=lambda *_: None, clock=lambda: 0.0)
    assert clicks == [("ADDON", True)]                    # exatamente 1 clique (anti-duplicado F34)


# --------------------------------------------- (E) CLAIM entre-processos (F36 pt.3, padrão F34)
class _FakeClaimer:
    """Fake do exec_claim da F34: registra a CHAVE (room, hand_id, street, to_call) e concede/nega."""
    def __init__(self, granted=True):
        self.granted = granted
        self.claims = []
        self.releases = []

    def claim(self, room, hand_id, street, *, to_call=None, claimdir=None):
        self.claims.append((room, hand_id, street, to_call))
        return self.granted

    def release(self, room, hand_id, street, *, to_call=None, claimdir=None):
        self.releases.append((room, hand_id, street, to_call))


def _addon_setup(monkeypatch, *, click_result=True):
    import suprema_rebuy as RB
    import suprema_addon as ADD
    monkeypatch.setattr(RB, "find_rebuy", lambda f: None)
    monkeypatch.setattr(ADD, "detect_addon_tiles",
                        lambda f: [{"detected": True, "clickable": True, "clipped": False,
                                    "confirm": (0.5, 0.6), "col": 0, "n_cols": 1}])
    clicks = []
    monkeypatch.setattr(ADD, "confirm_addon_click",
                        lambda hwnd, C, det, **k: (clicks.append(("ADDON", k.get("armed")))
                                                   or click_result))
    return clicks


def _state(room="R9", tid="T7", count=0):
    return {"addon_break": True, "addon_enabled": True, "addons_count": count,
            "stack_bb": 10.0, "room": room, "tournament_id": tid}


def test_addon_claim_concedido_compra_uma_vez_com_chave_f34(monkeypatch):
    """Claim CONCEDIDO: compra 1x e crava a chave F34 (room, tournament_id, 'addon', addons_count)."""
    clicks = _addon_setup(monkeypatch)
    fake = _FakeClaimer(granted=True)
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: _state(), stop=_Stepper(4),
                            grab=lambda: "FRAME", log=lambda *_: None, clock=lambda: 0.0,
                            claimer=fake)
    assert clicks == [("ADDON", True)]                    # exatamente 1 compra
    assert fake.claims == [("R9", "T7", "addon", 0)]      # chave no padrão F34 (room,hand,street,to_call)


def test_addon_claim_colidido_abstem_sem_dupla_compra(monkeypatch):
    """Outro processo já cravou (claim NEGADO) -> NÃO clica, loga colisão, fecha o latch (anti-dupla F34)."""
    clicks = _addon_setup(monkeypatch)
    fake = _FakeClaimer(granted=False)
    logs = []
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: _state(), stop=_Stepper(4),
                            grab=lambda: "FRAME", log=logs.append, clock=lambda: 0.0,
                            claimer=fake)
    assert clicks == []                                   # nenhuma compra
    assert any("colidido" in m for m in logs)             # colisão logada
    assert fake.claims == [("R9", "T7", "addon", 0)]      # tentou cravar UMA vez (latch fecha depois)


def test_addon_claim_liberado_quando_clique_falha(monkeypatch):
    """Clique FALHA (botão sumiu) -> claim é LIBERADO p/ re-tentar no próximo tick (não trava no 'já é meu')."""
    clicks = _addon_setup(monkeypatch, click_result=False)
    fake = _FakeClaimer(granted=True)
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: _state(), stop=_Stepper(2),
                            grab=lambda: "FRAME", log=lambda *_: None, clock=lambda: 0.0,
                            claimer=fake)
    assert len(clicks) >= 1                               # tentou clicar
    assert len(fake.releases) >= 1                        # e liberou o claim no fracasso (retry possível)


def test_addon_sem_claimer_mantem_comportamento_latch(monkeypatch):
    """Sem claimer (None = branch sem exec_claim): compra 1x só pelo latch em memória (comportamento legado)."""
    clicks = _addon_setup(monkeypatch)
    W.watch_suprema_reentry(0x1, _C(), armed=True, seconds=0.0, poll_s=0.0,
                            state_fn=lambda: _state(), stop=_Stepper(4),
                            grab=lambda: "FRAME", log=lambda *_: None, clock=lambda: 0.0,
                            claimer=None)
    assert clicks == [("ADDON", True)]                    # 1 compra, idempotência por latch


if __name__ == "__main__":
    print("rode via pytest")
