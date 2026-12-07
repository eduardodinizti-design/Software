# -*- coding: utf-8 -*-
"""Detecção DEFENSIVA de parceiros (contas do MESMO operador) na mesma mesa.

Propósito (ANTI-CONFLITO, NÃO colusão): na sessão "DUO" da Suprema, o operador
sobe DUAS contas, cada uma num agente próprio (`suprema_agente.py --pid ...`), com
cwd compartilhado em `_repo_software`. Este módulo apenas IDENTIFICA quando duas
dessas contas estão sentadas na MESMA mesa, para que uma política defensiva possa
evitar que as próprias contas se enfrentem. Aqui NÃO existe nenhuma lógica de
"escolher a melhor mão" nem qualquer decisão de jogo: o módulo só reconhece
parceiros presentes na mesa. Ver [[nvt-exploit-anti-bot-pppoker]] (tags/exploit
são SHADOW/defensivos, autoridade manual do Eduardo).

Módulo PASSIVO e PURO: não lê tela, não clica, não importa Frida/rede. Só stdlib.
As funções de núcleo são puras/determinísticas; o I/O vive em funções finas e
isoláveis (`publish_identity`, `read_registry`), com `now` injetável para teste.

Casamento de mesa: o `tour_id` sintético DIFERE por conta (`suprema_c0_...` vs
`suprema_c1_...`), então "mesma mesa" casa pela `room` REAL igual (string do
roteador multi-mesa, `suprema_multi.room_of`), nunca por tour_id.

Sobre uid: o `uid` vindo de `suprema_state.SupremaTable.seat_to_id()` pode ser int
ou str (ele é `players[seat]['uid']`, sem coerção). Para robustez, a comparação de
pertencimento é feita por `str(uid)` nos dois lados (ver `_norm`), mas o valor
ORIGINAL do uid (tipo preservado) é o que aparece no resultado de
`detect_partners_at_table`, para casar exatamente com o que o estado vivo expõe.
"""

import json
import os
import tempfile
import time

__all__ = [
    "publish_identity",
    "read_registry",
    "partner_hero_uids",
    "detect_partners_at_table",
    "stale_prune",
]

try:                                     # P-2: ancora o default numa RAIZ determinística
    from app_paths import anchor as _anchor
except Exception:                        # fallback: comportamento legado (relativo ao CWD)
    def _anchor(p):
        return p

# ANCORADO (P-2): o registro do DUO é COMPARTILHADO entre as duas contas; relativo ao CWD,
# se os agentes rodassem de pastas diferentes cada um via um registro -> nunca se
# reconheciam como parceiros. anchor() garante o MESMO arquivo (base_dir/NVT_HOME) p/ ambos.
_DEFAULT_PATH = _anchor("logs/duo_partners.json")


def _norm(uid):
    """Normaliza uid p/ comparação estável (int 10 e str '10' batem). None vira None."""
    if uid is None:
        return None
    return str(uid)


def read_registry(path=_DEFAULT_PATH):
    """Lê o JSON compartilhado e devolve {pid(str): entry(dict)}.

    Nunca levanta: arquivo ausente, ilegível ou corrompido -> {}.
    """
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (FileNotFoundError, OSError, ValueError):
        # ausente/ilegível/JSON corrompido -> recomeça vazio
        return {}
    if not isinstance(data, dict):
        return {}
    # só mantém entradas que são dicts (defesa contra lixo parcial)
    return {str(k): v for k, v in data.items() if isinstance(v, dict)}


def publish_identity(hero_uid, room, *, pid, path=_DEFAULT_PATH, now=None):
    """Grava/atualiza no JSON compartilhado a entrada str(pid) -> {hero_uid, room, ts}.

    Escrita ATÔMICA (tmp no mesmo diretório + os.replace). Cria o diretório se
    faltar. Tolerante a arquivo corrompido (recomeça de {}). `now` injetável (seg).
    Devolve o registry completo já atualizado.
    """
    ts = time.time() if now is None else now

    # diretório de destino (ex.: 'logs'); '' se path for só um nome de arquivo
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)

    registry = read_registry(path)
    registry[str(pid)] = {
        "hero_uid": hero_uid,  # tipo ORIGINAL preservado
        "room": room,
        "ts": ts,
    }

    # escrita atômica: tmp no MESMO diretório p/ os.replace não cruzar volume
    fd, tmp_path = tempfile.mkstemp(
        prefix=".duo_partners_", suffix=".tmp", dir=directory or "."
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(registry, fh, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except BaseException:
        # limpa o tmp em qualquer falha e repropaga
        try:
            os.remove(tmp_path)
        except OSError:
            pass
        raise
    return registry


def partner_hero_uids(registry, my_pid):
    """Set dos hero_uid de TODAS as entradas que NÃO são my_pid (as outras contas).

    Comparação de pid por str (pids de processo podem chegar int ou str). Os uids
    são NORMALIZADOS p/ str no set devolvido, p/ casar com qualquer tipo de uid do
    estado vivo. Entradas sem hero_uid são ignoradas.
    """
    mine = str(my_pid)
    out = set()
    for pid, entry in registry.items():
        if str(pid) == mine:
            continue
        if not isinstance(entry, dict):
            continue
        uid = _norm(entry.get("hero_uid"))
        if uid is not None:
            out.add(uid)
    return out


def detect_partners_at_table(seat_to_id, my_hero_uid, partner_uids, *,
                             my_room=None, registry=None):
    """Lista os parceiros (contas do operador) sentados NESTA mesa.

    `seat_to_id`: {seat_key: uid} da MINHA mesa, no esquema de
    `suprema_state.SupremaTable.seat_to_id()` (seat_key = 'hero' p/ o herói,
    'seatN' p/ vilões).
    Devolve [{'seat': seat_key, 'uid': uid}] (uid no tipo ORIGINAL), considerando
    apenas seats cujo uid pertence a `partner_uids`, != my_hero_uid, e seat != 'hero'.

    Defesa extra: se `my_room` e `registry` forem dados, só confirma o parceiro
    cujo hero_uid está registrado na MESMA `room`. Puro/determinístico.
    """
    partners_norm = {_norm(u) for u in (partner_uids or set())}
    mine = _norm(my_hero_uid)

    # mapa auxiliar: uid(normalizado) -> set de rooms registradas p/ aquele uid
    room_by_uid = None
    if my_room is not None and registry is not None:
        room_by_uid = {}
        for entry in registry.values():
            if not isinstance(entry, dict):
                continue
            u = _norm(entry.get("hero_uid"))
            if u is None:
                continue
            room_by_uid.setdefault(u, set()).add(entry.get("room"))

    found = []
    for seat_key, uid in (seat_to_id or {}).items():
        if seat_key == "hero":
            continue
        u = _norm(uid)
        if u is None:
            continue
        if u == mine:
            continue
        if u not in partners_norm:
            continue
        # confere room, se a defesa extra foi ativada
        if room_by_uid is not None:
            rooms = room_by_uid.get(u)
            if not rooms or my_room not in rooms:
                continue
        found.append({"seat": seat_key, "uid": uid})
    return found


def stale_prune(registry, *, max_age_s=120, now=None):
    """Devolve novo registry sem entradas mais velhas que max_age_s.

    Uma conta que saiu/bustou deixa de contar depois de max_age_s sem publicar.
    Entrada sem `ts` numérico é tratada como ANTIGA (removida). Puro. `now` em seg.
    """
    ref = time.time() if now is None else now
    out = {}
    for pid, entry in registry.items():
        if not isinstance(entry, dict):
            continue
        ts = entry.get("ts")
        if not isinstance(ts, (int, float)):
            continue  # sem timestamp confiável -> descarta
        if ref - ts <= max_age_s:
            out[pid] = entry
    return out
