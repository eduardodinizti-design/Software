"""F36-contrato — PRODUTOR do state_fn de re-entrada (suprema_agente._reentry_extra_fields).

Prova OFFLINE (sem Suprema viva) que o helper PURO que alimenta _reentry_state_fn devolve os 3 campos
novos do contrato — room, addons_count, addon_break — além do que já existia (stack_bb, tournament_id,
format, rebuy_stack_bb), e que são best-effort (campo sem fonte sai ausente).

Importa a cópia DESटE worktree (insere o dir do teste em sys.path[0], SEM o atalho p/ _repo_software)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import suprema_agente as AG


class _T:
    """Mesa viva dummy: hero_seat/players/bb()/mtt como o router.table(room) real expõe."""
    def __init__(self, *, chips=None, bb=None, seat=1, starting_stack=None, addons=None):
        self.hero_seat = seat
        self.players = {seat: {"chips": chips}} if chips is not None else {}
        self._bb = bb
        self.mtt = {}
        if starting_stack is not None:
            self.mtt["starting_stack"] = starting_stack
        if addons is not None:
            self.mtt["addons"] = addons

    def bb(self):
        return self._bb


def test_produtor_expoe_os_tres_campos():
    # duas mesas do mesmo torneio; a de MENOR stack (mesa#2, 400/40=10bb) é a candidata -> room=mesa#2.
    tables = [
        ("mesa#1", _T(chips=2000, bb=40, starting_stack=1000, addons=1)),
        ("mesa#2", _T(chips=400, bb=40, starting_stack=1000, addons=1)),
    ]
    out = AG._reentry_extra_fields(tables, tour_id="20261218", is_pko=True, now_minute=57)
    assert out["room"] == "mesa#2"               # POR TORNEIO/janela: a candidata (menor stack)
    assert out["addons_count"] == 1              # POR CONTAGEM: 'addons' vivo do stream
    assert out["addon_break"] is True            # :57 está na janela de intervalo (~:55->:00)
    # e o que já existia segue:
    assert out["stack_bb"] == 10.0
    assert out["tournament_id"] == "20261218"
    assert out["format"] == "pko"
    assert out["rebuy_stack_bb"] == 1000 / 40    # bb do retorno (gate dos 50bb)


def test_addon_break_fora_da_janela_eh_false():
    out = AG._reentry_extra_fields([], tour_id="t", is_pko=False, now_minute=30)
    assert out["addon_break"] is False           # :30 não é intervalo
    assert out["format"] == "freezeout"


def test_addons_count_pega_o_maior_entre_mesas():
    # mesas desalinhadas no stream: vale a MAIOR contagem vista (não subestima o nº de add-ons).
    tables = [
        ("a", _T(chips=900, bb=30, addons=0)),
        ("b", _T(chips=900, bb=30, addons=3)),
    ]
    out = AG._reentry_extra_fields(tables, tour_id="t", is_pko=False, now_minute=10)
    assert out["addons_count"] == 3


def test_best_effort_campos_sem_fonte_saem_ausentes():
    # mesa sem chips/bb (nada de stack) e sem mtt -> room/addons_count/rebuy_stack_bb AUSENTES;
    # addon_break é sempre calculado (vem do relógio, não da mesa).
    tables = [("x", _T(chips=None, bb=None))]
    out = AG._reentry_extra_fields(tables, tour_id="t", is_pko=False, now_minute=10)
    assert "room" not in out
    assert "addons_count" not in out
    assert "rebuy_stack_bb" not in out
    assert out["stack_bb"] is None               # sem mesa com stack -> None (contrato tolera)
    assert out["addon_break"] is False


def test_addons_count_ignora_valor_nao_numerico():
    tables = [("x", _T(chips=600, bb=30, addons="n/a"))]
    out = AG._reentry_extra_fields(tables, tour_id="t", is_pko=False, now_minute=10)
    assert "addons_count" not in out             # best-effort: não chuta com lixo


if __name__ == "__main__":
    print("rode via pytest")
