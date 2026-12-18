"""F34 — teste OFFLINE da AÇÃO DUPLICADA (universal ×N) + prova da guarda idempotente.

CAUSA-RAIZ provada nos logs de 17/12 (ver docs/frentes_1612/F34_EXEC_DUPLA_2026-12-17.md):
DUAS instâncias do agente caíram na MESMA conta/mesa (dois PIDs, dois locks, dois estados
na mesma mesa, duo_partners com o MESMO hero_uid duas vezes). Cada instância decide e
clica -> a CONTA executa a ação N vezes. Pré-flop isso dá ×2 (JJ f102: 2x EXECUTED);
pós-flop o mesmo frame é re-percebido M vezes e CADA instância re-dispara -> ×(2·M)
(f7 'postflop' na mesa 14625_51793361_13: 3 pares ~2.4s = 2 instâncias × 3 percepções = ×6).

Os guards POR-PROCESSO (SpotGate._decided, auto_emit acted/folded) são em memória -> um
processo não vê o outro. A guarda que falta é um CLAIM ENTRE PROCESSOS por
(room, hand_id, street), persistido e idempotente: o 1º a agir crava; QUALQUER outra
instância ou re-percepção abstém. Cobre ×2, ×6 e N>2.

NÃO arma, NÃO clica, NÃO lança GUI, NÃO toca o caminho vivo. Rodar:
    python test_f34_exec_dupla.py
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # robusto sob python -I/-P
import exec_claim

# ---- Âncoras: spots REAIS do log -------------------------------------------------------
PRE = ("14625_51804752_15", 102, "pre")                 # JJ no SB, open_shove -> all_in (×2)
POST = ("14625_51793361_13", 7, "flop")                 # postflop JcKs, o caso ×6


def _exec_without_guard(executions, _claimdir, spot, pid):
    """Sem guarda: sempre executa (= o comportamento de HOJE, duplicado)."""
    executions.append(pid)
    return True


def _exec_with_guard(executions, claimdir, spot, pid):
    """Com guarda: só executa se CRAVOU o claim entre processos."""
    room, hand, street = spot
    if not exec_claim.claim(room, hand, street, claimdir=claimdir, pid=pid):
        return False
    executions.append(pid)
    return True


def _run_scenario(do_exec, spot, instances, perceptions):
    """Modela `instances` agentes, cada um re-percebendo o MESMO spot `perceptions` vezes."""
    with tempfile.TemporaryDirectory() as d:
        ex = []
        for _ in range(perceptions):
            for pid in instances:
                do_exec(ex, d, spot, pid)
        return ex


def test_reproduz_bug_pre_x2():
    ex = _run_scenario(_exec_without_guard, PRE, instances=[10504, 8820], perceptions=1)
    assert len(ex) == 2, "sem guarda, 2 instâncias no pré -> ×2, veio %r" % ex
    return "BUG pré reproduzido: 2 instâncias -> ×2 (== f102 JJ 2x EXECUTED)"


def test_reproduz_bug_post_x6():
    ex = _run_scenario(_exec_without_guard, POST, instances=[10504, 8820], perceptions=3)
    assert len(ex) == 6, "sem guarda, 2 instâncias × 3 percepções -> ×6, veio %r" % ex
    return "BUG pós reproduzido: 2 instâncias × 3 percepções -> ×6 (== f7 postflop ×6)"


def test_guarda_pre_colapsa_para_1():
    with _patched_alive():
        ex = _run_scenario(_exec_with_guard, PRE, instances=[10504, 8820], perceptions=1)
    assert len(ex) == 1, "guarda no pré deveria dar 1 execução, veio %r" % ex
    return "GUARDA pré: ×2 -> 1 (uma decisão = uma execução)"


def test_guarda_post_xN_colapsa_para_1():
    """O coração do pedido: mesmo o ×6 (N>2) vira UMA execução com a guarda."""
    with _patched_alive():
        ex = _run_scenario(_exec_with_guard, POST, instances=[10504, 8820], perceptions=3)
    assert len(ex) == 1, "guarda no ×6 deveria dar 1 execução (idempotente N>2), veio %r" % ex
    return "GUARDA pós: ×6 -> 1 (idempotente para N>2 — all_in/raise/add-on seguros)"


def test_tocall_tier_nao_regride_3bet_na_mesma_rua():
    """to_call_tier: re-percepção do MESMO facing-bet BLOQUEIA (idempotente); 3bet/4bet real
    (to_call sobe) = tier novo = PERMITE. Não regride a re-ação legítima na mesma rua."""
    with _patched_alive(), tempfile.TemporaryDirectory() as d:
        room, hand, street = ("14625_51804752_15", 50, "pre")
        a = exec_claim.claim(room, hand, street, to_call=2.0, claimdir=d, pid=10504)   # open 2bb
        b = exec_claim.claim(room, hand, street, to_call=2.0, claimdir=d, pid=10504)   # re-percepção
        c = exec_claim.claim(room, hand, street, to_call=7.0, claimdir=d, pid=10504)   # 3bet -> tier novo
        assert a is True and b is False and c is True, "a=%r b=%r c=%r" % (a, b, c)
    return "to_call_tier: re-percepção bloqueia, 3bet/4bet (tier novo) passa — sem regressão"


def test_guarda_spots_diferentes_nao_colidem():
    """A guarda trava só o MESMO (room, hand, street): mão/rua/mesa novas seguem livres."""
    with _patched_alive(), tempfile.TemporaryDirectory() as d:
        ex = []
        _exec_with_guard(ex, d, ("14625_51804752_15", 102, "pre"), 1)    # JJ SB
        _exec_with_guard(ex, d, ("14625_51804752_15", 103, "pre"), 1)    # mão seguinte
        _exec_with_guard(ex, d, ("14625_51804752_15", 102, "flop"), 1)   # mesma mão, rua nova
        _exec_with_guard(ex, d, ("14625_51793361_21", 102, "pre"), 1)    # outra mesa
        assert len(ex) == 4, "spots distintos não podem colidir, veio %r" % ex
    return "GUARDA não é cega: (room, hand, street) distintos seguem livres"


def test_reap_stale_pid_morto():
    """Claim de um pid comprovadamente MORTO é reapado (crash recovery, como o client_lock)."""
    with tempfile.TemporaryDirectory() as d:
        dead = _pick_dead_pid()
        p = exec_claim.claim_path(*PRE, claimdir=d)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("pid=%d ts=antigo owner=suprema_agente.py" % dead)
        got = exec_claim.claim(*PRE, claimdir=d, pid=424242)
        assert got is True, "claim de pid morto deveria ser reapado (got=%r)" % got
    return "REAP ok: claim de pid MORTO não trava o agente vivo"


def test_corrida_real_dois_processos():
    """CORRIDA REAL entre PROCESSOS (onde o bug vivo nasce): dois subprocessos disputam o
    MESMO claim e SEGURAM-no vivos (sleep) — exatamente UM imprime GRANTED (atomicidade
    O_EXCL + abstenção quando o dono está vivo)."""
    with tempfile.TemporaryDirectory() as d:
        room, hand, street = POST
        args = [sys.executable, os.path.abspath(__file__), "--race",
                d, room, str(hand), street, "1.5"]      # 1.5s de hold = instâncias vivas juntas
        p1 = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        p2 = subprocess.Popen(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        o1, _ = p1.communicate(timeout=60)
        o2, _ = p2.communicate(timeout=60)
        grants = o1.count("GRANTED") + o2.count("GRANTED")
        absts = o1.count("ABSTAIN") + o2.count("ABSTAIN")
        assert grants == 1 and absts == 1, (
            "corrida: esperado 1 GRANTED + 1 ABSTAIN; veio grants=%d absts=%d\n--p1--\n%s--p2--\n%s"
            % (grants, absts, o1, o2))
    return "CORRIDA real ok: 2 processos vivos, exatamente 1 GRANTED (atomicidade entre processos)"


# ---- infra de teste --------------------------------------------------------------------
class _patched_alive:
    """Modela instâncias simuladas (pids fictícios) como VIVAS, p/ isolar a LÓGICA do claim
    (first-wins/idempotência/N>2) da checagem real de pid. A corrida real usa pids reais."""
    def __enter__(self):
        self._orig = exec_claim._pid_alive
        exec_claim._pid_alive = lambda pid: True
        return self

    def __exit__(self, *exc):
        exec_claim._pid_alive = self._orig
        return False


def _pick_dead_pid():
    cand = 999331
    try:
        import psutil
        while psutil.pid_exists(cand):
            cand += 7
    except Exception:
        pass
    return cand


def main():
    if len(sys.argv) >= 2 and sys.argv[1] == "--race":
        _, d, room, hand, street, hold = sys.argv[1:7]
        ok = exec_claim.claim(room, int(hand), street, claimdir=d)
        sys.stdout.write("GRANTED\n" if ok else "ABSTAIN\n")
        sys.stdout.flush()
        time.sleep(float(hold))      # SEGURA o claim vivo enquanto a outra instância tenta
        return 0
    tests = [
        test_reproduz_bug_pre_x2,
        test_reproduz_bug_post_x6,
        test_guarda_pre_colapsa_para_1,
        test_guarda_post_xN_colapsa_para_1,
        test_tocall_tier_nao_regride_3bet_na_mesma_rua,
        test_guarda_spots_diferentes_nao_colidem,
        test_reap_stale_pid_morto,
        test_corrida_real_dois_processos,
    ]
    fails = 0
    for t in tests:
        try:
            print("  [PASS] %-36s %s" % (t.__name__, t()))
        except AssertionError as e:
            fails += 1
            print("  [FAIL] %-36s %s" % (t.__name__, e))
        except Exception as e:  # noqa: BLE001
            fails += 1
            print("  [ERRO] %-36s %r" % (t.__name__, e))
    print("\n%s — %d/%d testes verdes" % ("OK" if fails == 0 else "FALHOU", len(tests) - fails, len(tests)))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
