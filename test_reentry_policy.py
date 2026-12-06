"""Testes OFFLINE do núcleo PURO de decisão de re-entrada (reentry_policy): dispara REBUY/ADDON no
momento certo, DEDUPLICA (não re-dispara a mesma oferta) e a POLÍTICA decide certo (add-on default
SIM; rebuy gateado por stack/formato/fase/período). Clock injetado p/ exercitar o cooldown."""
import reentry_policy as P
from reentry_policy import ReentryConfig, ReentryDecider, REBUY, ADDON


class _Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t


def _mk(cfg=None, clock=None):
    return ReentryDecider(cfg=cfg or ReentryConfig(), clock=clock or _Clock())


# ---------------- ADD-ON ----------------
def test_addon_default_faz_uma_vez():
    d = _mk()
    dec = d.update({"addon": {"present": True}})
    assert dec is not None and dec.kind == ADDON and dec.do is True


def test_addon_dedup_nao_redispara_enquanto_presente():
    d = _mk()
    assert d.update({"addon": {"present": True}}) is not None     # borda de subida -> dispara
    assert d.update({"addon": {"present": True}}) is None         # ainda presente -> NÃO redispara
    assert d.update({"addon": {"present": True}}) is None


def test_addon_redispara_depois_de_sumir_e_voltar():
    clk = _Clock()
    d = _mk(clock=clk)
    assert d.update({"addon": {"present": True}}) is not None
    d.update({"addon": {"present": False}})                        # sumiu -> reseta o latch
    clk.t += 100                                                   # passa o cooldown
    assert d.update({"addon": {"present": True}}) is not None      # nova oferta -> dispara de novo


def test_addon_flicker_dentro_do_cooldown_nao_redispara():
    clk = _Clock()
    d = _mk(cfg=ReentryConfig(min_gap_s=30.0), clock=clk)
    assert d.update({"addon": {"present": True}}) is not None
    d.update({"addon": {"present": False}})                        # flicker: sumiu 1 tick...
    clk.t += 5                                                     # ...e volta 5s depois (< min_gap)
    assert d.update({"addon": {"present": True}}) is None          # cooldown barra o re-disparo


def test_addon_desabilitado_decide_pular():
    d = _mk(cfg=ReentryConfig(addon_enabled=False))
    dec = d.update({"addon": {"present": True}})
    assert dec is not None and dec.kind == ADDON and dec.do is False


# ---------------- REBUY ----------------
def test_rebuy_bust_faz():
    d = _mk()
    dec = d.update({"rebuy": {"present": True}, "hero": {"busted": True}})
    assert dec is not None and dec.kind == REBUY and dec.do is True


def test_rebuy_stack_baixo_faz():
    d = _mk(cfg=ReentryConfig(rebuy_trigger_bb=40))
    dec = d.update({"rebuy": {"present": True}, "hero": {"stack_bb": 12.0}})
    assert dec.do is True


def test_rebuy_stack_alto_pula():
    d = _mk(cfg=ReentryConfig(rebuy_trigger_bb=40))
    dec = d.update({"rebuy": {"present": True}, "hero": {"stack_bb": 80.0, "busted": False}})
    assert dec.kind == REBUY and dec.do is False and "gatilho" in dec.reason


def test_rebuy_stack_desconhecido_faz_recompra_simples():
    """Sem stack (None) o default "recompra simples se der tempo" FAZ (comportamento atual Suprema)."""
    d = _mk()
    dec = d.update({"rebuy": {"present": True}})
    assert dec.do is True


def test_rebuy_fora_do_periodo_pula():
    d = _mk()
    dec = d.update({"rebuy": {"present": True, "in_period": False}, "hero": {"busted": True}})
    assert dec.do is False and "período" in dec.reason


def test_rebuy_fase_tardia_pula():
    d = _mk()
    dec = d.update({"rebuy": {"present": True}, "hero": {"stack_bb": 5.0},
                    "mtt": {"phase": "itm"}})
    assert dec.do is False and "fase" in dec.reason


def test_rebuy_pko_only_barra_outro_formato():
    d = _mk(cfg=ReentryConfig(rebuy_pko_only=True))
    dec = d.update({"rebuy": {"present": True}, "hero": {"busted": True},
                    "mtt": {"format": "freezeout"}})
    assert dec.do is False and "pko" in dec.reason.lower()


def test_rebuy_pko_only_libera_pko():
    d = _mk(cfg=ReentryConfig(rebuy_pko_only=True))
    dec = d.update({"rebuy": {"present": True}, "hero": {"busted": True},
                    "mtt": {"format": "pko"}})
    assert dec.do is True


def test_rebuy_pko_only_formato_desconhecido_nao_barra():
    """Formato None (stream ainda não expõe) NÃO barra — não derruba a autonomia por falta de dado."""
    d = _mk(cfg=ReentryConfig(rebuy_pko_only=True))
    dec = d.update({"rebuy": {"present": True}, "hero": {"busted": True}})
    assert dec.do is True


# ---------------- precedência / trilha / nada ----------------
def test_nada_presente_nao_decide():
    d = _mk()
    assert d.update({"addon": {"present": False}, "rebuy": {"present": False}}) is None
    assert d.update({}) is None


def test_addon_tem_precedencia_sobre_rebuy():
    d = _mk()
    dec = d.update({"addon": {"present": True}, "rebuy": {"present": True}})
    assert dec.kind == ADDON


def test_trilha_de_decisoes_registrada():
    d = _mk()
    d.update({"addon": {"present": True}})
    d.update({"addon": {"present": False}})
    assert len(d.decisions) == 1 and d.decisions[0].kind == ADDON


def test_log_recebe_a_decisao():
    seen = []
    d = ReentryDecider(log=seen.append)
    d.update({"rebuy": {"present": True}, "hero": {"busted": True}})
    assert seen and "REBUY" in seen[0] and "FAZER" in seen[0]


# ---------------- LEI Eduardo 26/11: máx 1 rebuy/torneio + voltar >= 50bb ----------------
def _rebuy_est(present=True, return_bb=60.0, tid="T1", stack=10.0):
    e = {"rebuy": {"present": present}, "hero": {"stack_bb": stack, "busted": False},
         "tournament_id": tid}
    if return_bb is not None:
        e["rebuy_stack_bb"] = return_bb
    return e


def test_rebuy_max_um_por_torneio():
    clk = _Clock()
    d = _mk(clock=clk)
    assert d.update(_rebuy_est()).do is True                 # 1º rebuy -> FAZER
    d.update(_rebuy_est(present=False)); clk.t += 60          # oferta some + passa o cooldown
    dec = d.update(_rebuy_est())                              # oferta volta (MESMO torneio)
    assert dec is not None and dec.do is False and "MANUAL" in dec.reason  # capado -> só manual


def test_rebuy_reseta_no_torneio_novo():
    clk = _Clock()
    d = _mk(clock=clk)
    assert d.update(_rebuy_est(tid="T1")).do is True
    d.update(_rebuy_est(present=False, tid="T1")); clk.t += 60
    assert d.update(_rebuy_est(tid="T1")).do is False        # 2º no T1 -> capado
    d.update(_rebuy_est(present=False, tid="T2")); clk.t += 60
    assert d.update(_rebuy_est(tid="T2")).do is True         # TORNEIO NOVO -> libera 1 de novo


def test_rebuy_so_se_voltar_com_50bb():
    d = _mk()
    dec = d.update(_rebuy_est(return_bb=40.0))               # voltaria com 40bb < 50
    assert dec.do is False and "50" in dec.reason


def test_rebuy_voltar_55bb_faz():
    assert _mk().update(_rebuy_est(return_bb=55.0)).do is True


def test_rebuy_return_desconhecido_nao_barra():
    assert _mk().update(_rebuy_est(return_bb=None)).do is True   # sem dado -> não prova <50 -> não barra


def test_rebuy_max_zero_sempre_manual():
    d = _mk(cfg=ReentryConfig(max_rebuys_auto=0))
    dec = d.update(_rebuy_est())
    assert dec.do is False and "MANUAL" in dec.reason        # 0 auto -> toda recompra é manual


# ---------------- O-2 N1: default rebuy_pko_only alinhado ao valor efetivo do agente ----------------
def test_default_rebuy_pko_only_true():
    """N1: o DEFAULT do núcleo isolado nasce True (= valor que suprema_agente SEMPRE passa:
    --rebuy-pko-only default True). Elimina a armadilha default-vs-efetivo p/ quem instancia
    ReentryConfig() sem argumentos."""
    assert ReentryConfig().rebuy_pko_only is True


def test_default_pko_only_barra_freezeout_sem_config_explicita():
    """Com o novo default, ReentryConfig() (sem passar rebuy_pko_only) já barra recompra em
    formato != pko QUANDO o formato é conhecido — comportamento que antes exigia passar True."""
    d = _mk()                                                # default: rebuy_pko_only=True
    dec = d.update({"rebuy": {"present": True}, "hero": {"busted": True},
                    "mtt": {"format": "freezeout"}})
    assert dec.do is False and "pko" in dec.reason.lower()


def test_default_pko_only_formato_none_nao_barra():
    """Fail-open preservado: formato None (desconhecido) NÃO barra mesmo com o novo default True."""
    d = _mk()
    dec = d.update({"rebuy": {"present": True}, "hero": {"busted": True}})   # sem format
    assert dec.do is True


if __name__ == "__main__":
    import sys
    g = dict(globals())
    for name, fn in g.items():
        if name.startswith("test_"):
            fn()
            print("OK", name)
    print("TODOS PASSARAM")
