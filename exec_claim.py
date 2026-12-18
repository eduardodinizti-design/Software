"""F34 — CLAIM de EXECUÇÃO ÚNICA ENTRE PROCESSOS (fiado no worktree; corte no vivo é gated).

LEI DO CONSERTO (Eduardo, F34): **uma decisão = uma execução; executou, o spot FECHA;
percepção atrasada NÃO re-dispara ação** — e isso vale TAMBÉM entre processos.

CAUSA-RAIZ (prova nos logs de 17/12, mesa `14625_51804752_15`, frame 102 = JJ no SB):
- `logs/shadow/decisoes.jsonl` tem o MESMO spot (frame 102, SB, JJ, open_shove, all_in)
  gravado DUAS vezes como `EXECUTED` (23:50:13.331Z e 23:50:15.316Z, ~1.985s).
- O stdout de UM processo (`logs/suprema_c0.log`) mostra para esse frame UMA `>>>`
  (decisão) e UMA `CLIQUE` — ou seja, DENTRO de um processo os guards POR-PROCESSO
  (`assistir_suprema._SpotGate._decided` e `suprema_agente.auto_emit` latch `acted`/
  `folded`) funcionam: 1 decisão -> 1 clique.
- `logs/locks/`: DOIS locks de cliente — `supremapoker_exe.lock` (pid 10504) e
  `supremapoker_exe_15984.lock` (pid 8820), ambos `owner=suprema_agente.py`.
- `logs/estado_suprema_10504.json` e `logs/estado_suprema_15984.json`: a MESMA mesa
  `14625_51804752_15`, dados idênticos.
- `logs/duo_partners.json`: duas entradas (`"None"` e `"15984"`) com o MESMO
  `hero_uid=1754193` e a MESMA `room=14625_51804752_15`.

=> DOIS agentes (dois processos) na MESMA conta/mesa. Cada um decidiu/clicou/gravou UMA
vez. A CONTA recebeu a ação DUAS vezes. O `client_lock` (chave por processo/PID,
`suprema_net.py:185`) previne duplo-HOOK do MESMO cliente, mas NÃO impede dois agentes
de agirem na MESMA conta. Os latches de anti-thrash são em memória -> um processo não
enxerga o claim do outro.

ESTE MÓDULO é a GUARDA QUE FALTA: um CLAIM ATÔMICO entre processos por
`(room, hand_id, street, to_call_tier)`. O `to_call_tier` (balde de 0,5bb do to_call) faz
um 3bet/4bet LEGÍTIMO na MESMA rua (to_call sobe) virar um TIER novo = claim novo =
PERMITIDO — não regride a re-ação legítima; já uma RE-PERCEPÇÃO do mesmo spot (mesmo
to_call) cai no mesmo tier = BLOQUEADA. O claim é consultado DEPOIS do latch em memória
(acted/folded), que já aplica a regra do to_call (suprema_agente.py:433) — então o claim
só vê ações que o latch já liberou (é a rede cruzada entre processos, não um 2º portão).
room (string real do roteador multi-mesa) é por conta-mesa:
duas instâncias da MESMA conta compartilham a room; contas distintas têm rooms distintas
(ver `duo_partner.py`), então o claim NUNCA cruza contas diferentes. O 1º agente que vai
agir CRAVA o claim (arquivo `O_EXCL` atômico); o 2º encontra o claim de outro pid VIVO e
NÃO recebe o claim -> ABSTÉM. Reaproveita o padrão stale do `client_lock`: pid morto ->
claim reapado (sobrescreve). PURO/opt-in: não decide, não clica, não toca
range/sizing/roteamento/fila; só concede ou nega a UMA execução por spot.

FIAÇÃO (Eduardo aprovou — decisão 4, passo único no worktree): consultado em
`suprema_agente.auto_emit` ANTES de enfileirar/clicar. É o CINTO entre processos; a
correção de RAIZ é o lock por conta (`client_lock.account_lock`, decisão 5). O corte no
vivo (reiniciar o c0) é passo gated posterior e depende da F38 (desligar-seguro). Ver
`docs/frentes_1612/F34_EXEC_DUPLA_2026-12-17.md`.
"""
from __future__ import annotations

import os
import sys
import time

_CLAIMDIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs", "locks", "claims")


def _safe(s):
    out = "".join(c if c.isalnum() else "_" for c in str(s)).strip("_").lower()
    return out or "x"


def _pid_alive(pid):
    try:
        import psutil
        return psutil.pid_exists(int(pid))
    except Exception:
        # Sem psutil: trata como VIVO (nunca libera um claim por engano -> na dúvida,
        # ABSTÉM; é a escolha segura segundo a lei do conserto).
        return True


def tier(to_call):
    """Balde de 0,5bb do to_call -> compõe a chave. Mesmo facing-bet = mesmo tier
    (re-percepção BLOQUEIA); 3bet/4bet real sobe o to_call = tier novo (PERMITE).
    to_call ausente/não-numérico -> 'na' (ex.: check sem nada a pagar)."""
    try:
        if to_call is None or isinstance(to_call, bool):
            return "na"
        return str(int(round(float(to_call) * 2)))     # 0,5bb por degrau
    except Exception:
        return "na"


def claim_path(room, hand_id, street, *, to_call=None, claimdir=None):
    base = claimdir or _CLAIMDIR
    name = "%s__h%s__%s__t%s.claim" % (
        _safe(room), _safe(hand_id), _safe(street), tier(to_call))
    return os.path.join(base, name)


def _read_pid(path):
    try:
        with open(path, encoding="utf-8") as f:
            for tok in f.read().split():
                if tok.startswith("pid="):
                    return int(tok[4:])
    except Exception:
        return None
    return None


def claim(room, hand_id, street, *, to_call=None, claimdir=None, pid=None):
    """Tenta CRAVAR a execução de UM spot `(room, hand_id, street, to_call_tier)` entre processos.

    Devolve True SE E SOMENTE SE este processo é o 1º a cravar (globalmente, entre todos
    os processos) -> PODE executar. Devolve False se já há um claim VIVO (outro pid vivo,
    ou já é meu: idempotente) -> deve ABSTER. Claim STALE (pid morto) é reapado e o
    chamador atual passa a ser o dono. NUNCA levanta: na dúvida devolve False (abstém)."""
    me = int(pid if pid is not None else os.getpid())
    path = claim_path(room, hand_id, street, to_call=to_call, claimdir=claimdir)
    payload = ("pid=%d ts=%s owner=%s" % (
        me, time.strftime("%Y-%m-%d %H:%M:%S"),
        os.path.basename(sys.argv[0] or "python"))).encode("utf-8")
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
    except Exception:
        return False
    # Caminho atômico: O_CREAT|O_EXCL falha se o arquivo já existir -> cross-process safe.
    try:
        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        # Já existe um claim. SÓ reapa se puder PROVAR que o dono está MORTO (coerente com a
        # lei do conserto: na dúvida, ABSTÉM — nunca reapa um claim que pode estar vivo).
        holder = _read_pid(path)
        if holder == me:
            return False                      # já é meu -> idempotente: não re-executa (cobre ×N)
        if holder is None:
            return False                      # recém-criado por outro (pid ainda não gravado) -> ABSTÉM
        if _pid_alive(holder):
            return False                      # dono VIVO e diferente -> ABSTÉM (é o caso das 2 instâncias)
        # holder PRESENTE e comprovadamente MORTO -> stale -> reapa UMA vez
        try:
            os.replace(path, path + ".stale")
            os.remove(path + ".stale")
        except Exception:
            pass
        try:
            fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except Exception:
            return False                      # alguém cravou no meio-tempo -> ABSTÉM
    except Exception:
        return False
    try:
        os.write(fd, payload)
    finally:
        os.close(fd)
    return True


def release(room, hand_id, street, *, to_call=None, claimdir=None, pid=None):
    """Opcional: remove o claim se for NOSSO. O claim também é auto-reapado por staleness
    (pid morto), então release é só higiene — a correção NÃO depende dele."""
    me = int(pid if pid is not None else os.getpid())
    path = claim_path(room, hand_id, street, to_call=to_call, claimdir=claimdir)
    try:
        if _read_pid(path) == me:
            os.remove(path)
    except Exception:
        pass


def sweep(*, claimdir=None, max_age_s=6 * 3600):
    """Higiene na LARGADA do agente: remove claims de pid MORTO ou mais velhos que
    max_age_s (um torneio não dura dias). Best-effort; nunca levanta. Devolve nº removido."""
    base = claimdir or _CLAIMDIR
    removed = 0
    now = time.time()
    try:
        names = os.listdir(base)
    except Exception:
        return 0
    for nm in names:
        if not nm.endswith(".claim"):
            continue
        p = os.path.join(base, nm)
        try:
            holder = _read_pid(p)
            too_old = (now - os.path.getmtime(p)) > max_age_s
            if (holder is not None and not _pid_alive(holder)) or too_old:
                os.remove(p)
                removed += 1
        except Exception:
            pass
    return removed
