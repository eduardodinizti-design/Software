"""FIX 11/12 (PPPoker CEGO): o emitter gravava estado_mesa.json DOIS níveis acima do _internal
no frozen (HERE\\..\\..), enquanto o agente lê `logs/estado_mesa.json` relativo ao cwd=_internal.
Emitter escrevia numa pasta, agente lia em outra -> nunca via a mesa -> ZERO clique.
Este teste TRAVA a invariante: emitter e agente coincidem na pasta de logs, nos dois modos.
Import seguro: frida é stubado e o TEE de disco é desligado via NVT_EMIT_NO_TEE=1."""
import os
import sys
import types
import importlib

REPO = os.path.dirname(os.path.abspath(__file__))
PPP = os.path.join(REPO, "research", "ppp_il2cpp")


def _load():
    sys.modules.setdefault("frida", types.ModuleType("frida"))  # frida pode nao existir no CI
    os.environ["NVT_EMIT_NO_TEE"] = "1"                          # sem efeito colateral de disco/stdout
    for p in (REPO, PPP):
        if p not in sys.path:
            sys.path.insert(0, p)
    saved = sys.argv
    sys.argv = ["emitir_seats"]                                  # modulo le sys.argv[1] p/ SECONDS
    try:
        import emitir_seats
        return importlib.reload(emitir_seats)
    finally:
        sys.argv = saved


def test_logs_base_frozen_fica_no_internal():
    m = _load()
    internal = os.path.join("X", "Henrique", "_internal")
    assert m._logs_base(internal, frozen=True) == internal


def test_logs_base_fonte_sobe_para_repo():
    m = _load()
    here = os.path.join("R", "research", "ppp_il2cpp")
    assert m._logs_base(here, frozen=False) == os.path.abspath(os.path.join(here, "..", ".."))


def test_emitter_e_agente_coincidem_no_frozen():
    """A invariante que o bug quebrou. Agente (frozen) roda com cwd=_internal e lê
    'logs/estado_mesa.json' -> _internal/logs/estado_mesa.json. O emitter deve escrever
    em _logs_base(_internal, True)/logs/estado_mesa.json = EXATAMENTE o mesmo caminho."""
    m = _load()
    internal = os.path.join("X", "Henrique", "_internal")
    emitter_escreve = os.path.join(m._logs_base(internal, frozen=True), "logs", "estado_mesa.json")
    agente_le = os.path.join(internal, "logs", "estado_mesa.json")
    assert emitter_escreve == agente_le


def test_fonte_nao_regride():
    """No fonte (frozen=False) a base continua a raiz do repo -> comportamento intacto."""
    m = _load()
    assert m._logs_base(PPP, frozen=False) == REPO
