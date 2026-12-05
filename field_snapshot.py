"""Persistência OFFLINE do field_stats — Fase 2 (Trilha 2, opção i). SHADOW / READ-ONLY.

Reutiliza, SEM duplicar, o parser/acumulador/estrutura já existentes:
`field_stats.read_hand_history`, `build_field`, `_P` e `Field`. Serializa os CONTADORES CRUS de
`_P.__slots__` (todos os denominadores de oportunidade) + metadados + integridade, para o
`intel_report` consumir estatísticas de frequência REAIS offline.

Garantias (requisitos da tarefa):
  • Caminho(s) de corpus EXPLÍCITO(s) e PLATAFORMA obrigatória — NÃO varre diretórios.
  • NÃO mistura corpora de plataformas diferentes (1 snapshot = 1 plataforma).
  • `snapshot()` e `load()` validam VERSÃO e ESTRUTURA; snapshot adulterado/incompatível é
    REJEITADO explicitamente (SnapshotError) — nunca carrega parcial nem vira estatística válida.
  • SHA-256 por arquivo-fonte + HASH determinístico do conteúdo; ambos conferidos no load.
  • NÃO importa advisor/commit_authority/decisão; NÃO altera field_stats/field_exploit/exploit_db/vivo.

O snapshot NÃO contém hand histories nem dados privados do corpus — só contadores agregados por
jogador + metadados. Deve ser gerado localmente a partir do caminho fornecido (não versionado).
"""
from __future__ import annotations

import hashlib
import json
import os
from datetime import datetime, timezone

from field_stats import Field, _P, build_field, read_hand_history

SCHEMA = "nvt.field_snapshot"
VERSION = 1
BUILDER = "field_stats.build_field"
SLOTS = tuple(_P.__slots__)   # schema dos contadores crus (reusa a fonte da verdade)

# Denominadores de OPORTUNIDADE (para registrar totais na proveniência).
_OPP_FIELDS = ("hands", "faced_raise", "steal_opp", "fold3bet_opp", "cbet_opp",
               "foldcbet_opp", "limp_reraise_opp")


class SnapshotError(ValueError):
    """Snapshot ausente de requisito, versão/estrutura incompatível, ou integridade inválida."""


def _utcnow():
    return datetime.now(timezone.utc)


def _sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def content_hash(platform, builder, source_sha256, players):
    """Hash DETERMINÍSTICO do conteúdo derivado do corpus: plataforma + builder + hashes das
    fontes + contadores por jogador. Exclui tempo/paths de ambiente -> mesmo corpus ⇒ mesmo hash.
    Qualquer adulteração de contador/plataforma/hash-de-fonte muda o resultado -> detectada."""
    payload = {"schema": SCHEMA, "version": VERSION, "platform": str(platform),
               "builder": builder, "source_sha256": sorted(source_sha256 or []),
               "players": players}
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def _players_payload(field):
    """{nome: {slot: int}} só para jogadores com mãos (>0). Determinístico (ints)."""
    out = {}
    for name, p in (getattr(field, "players", {}) or {}).items():
        if int(getattr(p, "hands", 0) or 0) <= 0:
            continue
        out[name] = {s: int(getattr(p, s, 0) or 0) for s in SLOTS}
    return out


def opportunity_totals(field):
    tot = {k: 0 for k in _OPP_FIELDS}
    for p in (getattr(field, "players", {}) or {}).values():
        for k in _OPP_FIELDS:
            tot[k] += int(getattr(p, k, 0) or 0)
    return tot


def snapshot(corpus_paths, *, platform, out=None, now=None):
    """Gera o snapshot a partir de ARQUIVOS de HH explícitos de UMA plataforma.
    NÃO varre diretórios; exige `platform`. Grava em `out` (JSON) se fornecido. Devolve o dict."""
    now = now or _utcnow()
    if not platform or not str(platform).strip():
        raise SnapshotError("plataforma obrigatória (sem plataforma não se persiste field)")
    if isinstance(corpus_paths, (str, os.PathLike)):
        corpus_paths = [corpus_paths]
    paths = [os.fspath(p) for p in (corpus_paths or [])]
    if not paths:
        raise SnapshotError("corpus vazio: forneça caminho(s) de arquivo de HH explícito(s)")

    source_files, texts = [], []
    for pth in paths:
        if os.path.isdir(pth):
            raise SnapshotError("diretório não permitido (sem varredura automática): %s" % pth)
        if not os.path.isfile(pth):
            raise SnapshotError("arquivo-fonte inexistente: %s" % pth)
        texts.append(read_hand_history(pth))
        st = os.stat(pth)
        source_files.append({
            "name": os.path.basename(pth), "bytes": st.st_size,
            "sha256": _sha256_file(pth),
            "mtime_utc": datetime.fromtimestamp(st.st_mtime, timezone.utc).isoformat(),
        })

    field = build_field("\n\n".join(texts))        # reusa o builder existente (um só parser)
    players = _players_payload(field)
    mtimes = [sf["mtime_utc"] for sf in source_files]
    source_sha = [sf["sha256"] for sf in source_files]
    snap = {
        "schema": SCHEMA,
        "version": VERSION,
        "meta": {
            "platform": str(platform),
            "builder": BUILDER,
            "builder_version": VERSION,
            "generated_at": now.isoformat(),
            "source_files": source_files,
            "hands_total": sum(pl["hands"] for pl in players.values()),
            "players_count": len(players),
            "opportunity_totals": opportunity_totals(field),
            "period": {"basis": "file_mtime_utc",
                       "from": min(mtimes) if mtimes else None,
                       "to": max(mtimes) if mtimes else None,
                       "per_player": "indisponivel (field_stats nao guarda timestamp por mao)"},
        },
        "players": players,
        "content_hash": content_hash(platform, BUILDER, source_sha, players),
    }
    if out:
        os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
        tmp = out + ".tmp"
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(snap, fh, ensure_ascii=False, indent=1)
        os.replace(tmp, out)
    return snap


def _validate(snap):
    """Valida versão/estrutura/integridade. REJEITA explicitamente; nunca carrega parcial."""
    if not isinstance(snap, dict):
        raise SnapshotError("snapshot não é objeto JSON")
    if snap.get("schema") != SCHEMA:
        raise SnapshotError("schema incompatível: %r (esperado %r)" % (snap.get("schema"), SCHEMA))
    if snap.get("version") != VERSION:
        raise SnapshotError("versão incompatível: %r (suportada %d)" % (snap.get("version"), VERSION))
    meta = snap.get("meta")
    if not isinstance(meta, dict) or not str(meta.get("platform") or "").strip():
        raise SnapshotError("meta/plataforma ausente")
    players = snap.get("players")
    if not isinstance(players, dict):
        raise SnapshotError("players ausente ou inválido")
    for name, rec in players.items():
        if not isinstance(rec, dict):
            raise SnapshotError("registro de jogador inválido: %s" % name)
        missing = [s for s in SLOTS if s not in rec]
        if missing:
            raise SnapshotError("contadores ausentes em %s: %s" % (name, missing))
        for s in SLOTS:
            v = rec[s]
            if not isinstance(v, int) or isinstance(v, bool):
                raise SnapshotError("contador não-inteiro em %s.%s" % (name, s))
    source_sha = [sf.get("sha256") for sf in (meta.get("source_files") or [])]
    recomputed = content_hash(meta["platform"], meta.get("builder", BUILDER), source_sha, players)
    if snap.get("content_hash") != recomputed:
        raise SnapshotError("integridade inválida: content_hash não confere (adulteração?)")
    return snap


def read(path):
    """Lê + valida um snapshot de disco. SnapshotError se ausente/ilegível/inválido."""
    try:
        with open(path, encoding="utf-8") as fh:
            snap = json.load(fh)
    except FileNotFoundError:
        raise SnapshotError("snapshot ausente: %s" % path)
    except (ValueError, OSError) as e:
        raise SnapshotError("snapshot ilegível: %s" % type(e).__name__)
    return _validate(snap)


def to_field(snap):
    """Re-hidrata um `field_stats.Field` a partir do snapshot VALIDADO (reusa _P/Field reais)."""
    players = {}
    for name, rec in snap["players"].items():
        p = _P()
        for s in SLOTS:
            setattr(p, s, int(rec[s]))
        players[name] = p
    return Field(players)


def load(path):
    """Lê+valida (versão/estrutura/integridade) e devolve (Field, meta). Rejeita explicitamente."""
    snap = read(path)
    return to_field(snap), snap["meta"]
