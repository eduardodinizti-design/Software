"""PORTÃO DE PERSISTÊNCIA DE TAGS (F11) — escritor único + atômico + auditoria + rollback.

CONSTRUIR != LIGAR (Regra 4/6). Este módulo CONSTRÓI o caminho SEGURO de escrita da tag
MANUAL em ``logs/player_tags.json``. Ele NÃO é acionado automaticamente pelo fluxo vivo: o
FLIP (rotear a marcação do cockpit / ``tag_live`` por aqui) é um gesto GATED do Eduardo. Por
default o portão nasce DESLIGADO — ``enabled()`` é False a menos que ``NVT_TAG_GATE=on`` — e o
único ponto de entrada vivo (``mark_via_gate``) recusa enquanto o kill-switch estiver desligado.
A biblioteca (``TagGate``) existe e é testável, mas ninguém no fluxo vivo a chama ainda.

Garantias construídas (spec F11 — docs/frentes_1612/F11_SPEC_PORTAO_TAGS_2026-12-16.md):
  1. ESCRITOR ÚNICO (§1): ``ClientLock`` (named mutex ``Global\\nvt_client_player_tags_writer`` +
     lockfile espelho ``logs/locks/player_tags_writer.lock``). 2º escritor RECUSA (``TagGateBusy``),
     nunca escreve por cima. (Reusa o lock PROVADO do repo — sem duplicar mecanismo.)
  2. RMW SOB LOCK (§1.2): cada escrita RELÊ do disco o estado corrente ANTES de calcular o
     de->para (anti-lost-update) — nunca confia em cópia em memória entre operações.
  3. ATOMICIDADE (§2): tmp(MESMO dir)+fsync+os.replace, com round-trip de validação antes do
     replace (modelo ``grade_store.save``). A base antiga nunca é truncada.
  4. AUDITORIA append-only INDEFINIDA (§3): ``logs/tags_audit.jsonl``, 1 linha por escrita,
     gravada APÓS o replace, best-effort (nunca derruba a escrita). Nunca trunca/expira.
  5. ROLLBACK (§4): undo por uid (replay da última linha do diário), snapshots retidos, e
     reconstrução da base inteira por replay do diário.

CERCAS (duras):
  - ``exploit_db.json`` NUNCA é aberto para escrita aqui (artefato derivado/reconstruível).
  - O overlay manual (se o Eduardo ligar) é um ARQUIVO SEPARADO (``logs/manual_tags_overlay.json``),
    nunca edição in-place do exploit_db.
  - Marcar != armar: só persiste. Não liga apply/exploit, não decide poker, não clica, não lê tela.
  - NÃO toca ``suprema_state`` nem o emit pré/pós-flop (superfície da F19).
"""
from __future__ import annotations

import glob
import hashlib
import json
import os
import tempfile
import time
from datetime import datetime, timezone

from client_lock import ClientBusy, ClientLock
from player_tags import _norm_tag, _norm_uid
from tag_plan import canonical

_REPO = os.path.dirname(os.path.abspath(__file__))

DEFAULT_TAGS_PATH = os.path.join(_REPO, 'logs', 'player_tags.json')
DEFAULT_AUDIT_PATH = os.path.join(_REPO, 'logs', 'tags_audit.jsonl')
DEFAULT_SNAP_DIR = os.path.join(_REPO, 'logs', 'tags_snapshots')
DEFAULT_OVERLAY_PATH = os.path.join(_REPO, 'logs', 'manual_tags_overlay.json')

# base DERIVADA/reconstruível — o portão NUNCA escreve aqui (cerca §1.4).
EXPLOIT_DB_PATH = os.path.join(_REPO, 'logs', 'exploit_db.json')

# actor = identidade da sessão do cockpit (pacote aceito pelo Eduardo).
DEFAULT_ACTOR = 'eduardo'
# chave do lock de escritor dedicado (mutex Global\nvt_client_player_tags_writer).
WRITER_KEY = 'player_tags_writer'
# quantos snapshots da base reter (os N últimos). Auditoria (diário) é retida INDEFINIDAMENTE.
DEFAULT_SNAP_KEEP = 20

# ações de escrita reconhecidas no diário.
_WRITE_ACTIONS = ('set', 'cycle', 'remove', 'rollback')


def enabled():
    """Kill-switch do FLIP. False por default (construir != ligar). O fluxo vivo só roteia pela
    gate quando ``NVT_TAG_GATE=on``. A biblioteca ``TagGate`` continua testável independente disto."""
    return os.environ.get('NVT_TAG_GATE', 'off').strip().lower() == 'on'


class TagGateBusy(RuntimeError):
    """A base de tags já está sob escrita por outro dono — a 2ª escrita RECUSA (não sobrescreve)."""


def _now_utc():
    return datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def _now_local():
    """Mesmo formato de ``player_tags.TagStore.set`` — registros byte-compatíveis."""
    return time.strftime('%Y-%m-%dT%H:%M:%S')


def _sha(b):
    return hashlib.sha256(b).hexdigest() if b else None


class TagGate:
    """Caminho ÚNICO e SEGURO de escrita em player_tags.json. Instanciar e chamar
    ``set``/``remove``/``undo``. Cada operação: adquire lock -> relê disco -> aplica ->
    snapshot da versão anterior -> grava atômico -> libera lock -> audita (append-only)."""

    def __init__(self, tags_path=None, *, actor=None, audit_path=None, snap_dir=None,
                 overlay_path=None, snap_keep=None, writer_key=None):
        # resolve defaults do MÓDULO em tempo de chamada (não em tempo de definição) —
        # assim o fluxo vivo (e os testes) podem redirecionar os caminhos.
        self.tags_path = tags_path or DEFAULT_TAGS_PATH
        self.actor = actor or DEFAULT_ACTOR
        self.audit_path = audit_path or DEFAULT_AUDIT_PATH
        self.snap_dir = snap_dir or DEFAULT_SNAP_DIR
        self.overlay_path = overlay_path or DEFAULT_OVERLAY_PATH
        self.snap_keep = DEFAULT_SNAP_KEEP if snap_keep is None else int(snap_keep)
        self.writer_key = writer_key or WRITER_KEY
        self.last_audit_ok = None   # None=não tentou; True=gravou; False=falhou (aviso)

    # ------------------------------------------------------------- lock (§1)
    def _acquire(self):
        lock = ClientLock(self.writer_key, owner='tag_gate:' + self.actor)
        try:
            lock.acquire()
        except ClientBusy as e:
            raise TagGateBusy(str(e)) from e
        return lock

    # -------------------------------------------------------- I/O da base (§1.2/§2)
    def _read_current(self):
        """RELÊ do disco o estado corrente (bytes crus + dict). Ausente/corrompido -> ({}, b'')."""
        try:
            with open(self.tags_path, 'rb') as f:
                raw = f.read()
        except OSError:
            return {}, b''
        try:
            data = json.loads(raw.decode('utf-8'))
        except (ValueError, UnicodeDecodeError):
            return {}, raw
        return (data if isinstance(data, dict) else {}), raw

    @staticmethod
    def _serialize(data):
        """Formato IDÊNTICO ao ``TagStore.save`` (indent=1, sort_keys) -> drop-in da base viva."""
        return json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True).encode('utf-8')

    def _atomic_write(self, payload_bytes):
        """tmp(MESMO dir)+fsync+os.replace, com round-trip de validação ANTES do replace.
        Falha -> remove o tmp e PROPAGA; a base antiga permanece intacta (modelo grade_store)."""
        # round-trip: garante JSON válido antes de publicar (defesa anti-corrupção).
        json.loads(payload_bytes.decode('utf-8'))
        d = os.path.dirname(self.tags_path)
        if d:
            os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='player_tags_', dir=d or None)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(payload_bytes)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.tags_path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return self.tags_path

    # --------------------------------------------------------- snapshots (§4.2)
    def _snapshot(self, base_bytes):
        if not base_bytes:
            return None
        try:
            os.makedirs(self.snap_dir, exist_ok=True)
            ts = time.strftime('%Y%m%dT%H%M%S')
            p = os.path.join(self.snap_dir, 'player_tags.%s.json' % ts)
            i = 0
            while os.path.exists(p):
                i += 1
                p = os.path.join(self.snap_dir, 'player_tags.%s_%d.json' % (ts, i))
            with open(p, 'wb') as f:
                f.write(base_bytes)
            self._prune_snaps()
            return p
        except OSError:
            return None

    def _prune_snaps(self):
        try:
            snaps = sorted(glob.glob(os.path.join(self.snap_dir, 'player_tags.*.json')))
            for old in snaps[:-self.snap_keep] if self.snap_keep > 0 else []:
                try:
                    os.remove(old)
                except OSError:
                    pass
        except OSError:
            pass

    # ------------------------------------------------------------ auditoria (§3)
    def _audit(self, fields):
        """Append-only, best-effort, APÓS o replace. NUNCA levanta (não derruba a escrita).
        ``self.last_audit_ok`` vira False se o append falhar (reportável como aviso)."""
        rec = {
            'ts': _now_utc(),
            'actor': fields.pop('actor', None) or self.actor,
            'source': fields.pop('source', 'cockpit'),
            'writer_pid': os.getpid(),
        }
        rec.update(fields)
        line = json.dumps(rec, ensure_ascii=False)
        try:
            d = os.path.dirname(self.audit_path)
            if d:
                os.makedirs(d, exist_ok=True)
            with open(self.audit_path, 'a', encoding='utf-8') as f:   # 'a' = append-only
                f.write(line + '\n')
            self.last_audit_ok = True
        except OSError:
            self.last_audit_ok = False
        return rec

    # ------------------------------------------------------- escrita (RMW completo)
    def _commit(self, uid, new_tag, *, note, source, seat, table, actor, action):
        """Transação completa sob lock: relê -> aplica -> snapshot -> grava atômico -> audita.
        ``new_tag=None`` => remoção. Devolve dict com ok/from/to/versões."""
        uid = _norm_uid(uid)
        if not uid:
            return dict(ok=False, skipped=True, reason='uid_vazio', uid=uid)
        lock = self._acquire()
        try:
            data, base_bytes = self._read_current()          # §1.2 relê do disco
            prev = data.get(uid)
            prev_tag = prev.get('tag') if isinstance(prev, dict) else None
            if new_tag is None:
                existed = data.pop(uid, None) is not None
                if not existed:
                    return dict(ok=False, skipped=True, reason='uid_inexistente',
                                uid=uid, **{'from': prev_tag, 'to': None})
            else:
                new_tag = _norm_tag(new_tag)
                data[uid] = dict(tag=new_tag, note=str(note or ''), source=source,
                                 updated=_now_local())
            new_bytes = self._serialize(data)
            self._snapshot(base_bytes)                        # §4.2 retém versão anterior
            self._atomic_write(new_bytes)                     # §2 tmp+fsync+replace
            base_v, new_v = _sha(base_bytes), _sha(new_bytes)
        finally:
            lock.release()
        # auditoria APÓS o replace (dentro ou fora do lock é indiferente; a base já publicou).
        self._audit({
            'uid': uid, 'seat': seat, 'table': table, 'action': action,
            'from': prev_tag, 'to': new_tag, 'note': str(note or ''),
            'from_canon': canonical(prev_tag) if prev_tag else None,
            'to_canon': canonical(new_tag) if new_tag else None,
            'base_version': base_v, 'new_version': new_v,
            'actor': actor, 'source': source,
        })
        return dict(ok=True, uid=uid, **{'from': prev_tag, 'to': new_tag},
                    base_version=base_v, new_version=new_v, audit_ok=self.last_audit_ok)

    def set(self, uid, tag, *, note='', source='cockpit', seat=None, table=None,
            actor=None, _action='set'):
        """Marca/atualiza o uid com a etiqueta (grava CRU como escrito; apelidos resolvem só na
        leitura — disciplina ADITIVA §5.1). Recusa uid vazio. Não arma nada."""
        if tag is None or str(tag).strip() == '':
            return dict(ok=False, skipped=True, reason='tag_vazia', uid=_norm_uid(uid))
        return self._commit(uid, tag, note=note, source=source, seat=seat, table=table,
                            actor=actor, action=_action)

    def remove(self, uid, *, source='cockpit', seat=None, table=None, actor=None,
               _action='remove'):
        """Remove a marcação do uid. Recusa (skipped) se não existia."""
        return self._commit(uid, None, note='', source=source, seat=seat, table=table,
                            actor=actor, action=_action)

    # ------------------------------------------------------------- rollback (§4)
    def last_audit_for(self, uid):
        """Última linha de escrita do diário para o uid (None se sem histórico)."""
        uid = _norm_uid(uid)
        last = None
        try:
            with open(self.audit_path, encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    if rec.get('uid') == uid and rec.get('action') in _WRITE_ACTIONS:
                        last = rec
        except OSError:
            return None
        return last

    def undo(self, uid, *, actor=None, source='rollback'):
        """Desfaz a última escrita do uid reaplicando o ``from`` dela (ou remove se era vazio).
        Gera uma NOVA linha ``action:"rollback"`` — NUNCA apaga histórico (§4.3)."""
        rec = self.last_audit_for(uid)
        if rec is None:
            return dict(ok=False, reason='sem_historico', uid=_norm_uid(uid))
        restore = rec.get('from')
        if restore in (None, ''):
            out = self.remove(uid, source=source, actor=actor, _action='rollback')
        else:
            out = self.set(uid, restore, note='', source=source, actor=actor, _action='rollback')
        out['rolled_back_ts'] = rec.get('ts')
        return out

    # -------------------------------------------- overlay SEPARADO (§1.4; exploit_db intocado)
    def export_overlay(self):
        """Escreve ``logs/manual_tags_overlay.json`` (uid -> tag canônica) a partir da base manual,
        via o MESMO caminho atômico. ARQUIVO SEPARADO — o ``exploit_db.json`` NUNCA é editado. O
        leitor derivado combinaria este overlay EM MEMÓRIA (fora do escopo do portão mínimo)."""
        data, _ = self._read_current()
        overlay = {uid: canonical(rec.get('tag'))
                   for uid, rec in data.items()
                   if isinstance(rec, dict) and rec.get('tag')}
        payload = json.dumps(overlay, ensure_ascii=False, indent=1, sort_keys=True).encode('utf-8')
        json.loads(payload.decode('utf-8'))
        d = os.path.dirname(self.overlay_path)
        if d:
            os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='overlay_', dir=d or None)
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.overlay_path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        return self.overlay_path


def replay_rebuild(audit_path=DEFAULT_AUDIT_PATH, out_path=None):
    """Reconstrói o dict de player_tags a partir do diário append-only (prova de reconstrução, §4.2).
    Aplica cada linha em ordem (set/cycle/remove/rollback). ``to`` vazio ou ``action:remove`` => tira
    o uid; senão grava ``tag=to`` (+ note). NÃO escreve a base, a menos que ``out_path`` seja dado."""
    state = {}
    try:
        with open(audit_path, encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                try:
                    rec = json.loads(line)
                except ValueError:
                    continue
                if rec.get('action') not in _WRITE_ACTIONS:
                    continue
                uid = rec.get('uid')
                if uid is None:
                    continue
                to = rec.get('to')
                if to in (None, ''):
                    state.pop(uid, None)
                else:
                    state[uid] = dict(tag=to, note=str(rec.get('note') or ''),
                                      source='replay', updated=rec.get('ts'))
    except OSError:
        return {}
    if out_path:
        payload = json.dumps(state, ensure_ascii=False, indent=1, sort_keys=True).encode('utf-8')
        d = os.path.dirname(out_path)
        if d:
            os.makedirs(d, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='replay_', dir=d or None)
        try:
            with os.fdopen(fd, 'wb') as fh:
                fh.write(payload)
                fh.flush()
                os.fsync(fh.fileno())
            os.replace(tmp, out_path)
        except BaseException:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
    return state


def mark_via_gate(uid, tag, *, action='set', **kw):
    """ÚNICO ponto de entrada VIVO (futuro flip). GATED pelo kill-switch: desligado por default,
    devolve ``skipped`` sem tocar a base. Quando o Eduardo ligar (NVT_TAG_GATE=on + portão verde),
    rotear a marcação do cockpit/tag_live por aqui. HOJE: nada no fluxo vivo chama esta função."""
    if not enabled():
        return dict(ok=False, skipped=True, reason='tag_gate_off',
                    hint='flip gated: NVT_TAG_GATE=on + palavra do Eduardo')
    gate = TagGate(actor=kw.pop('actor', DEFAULT_ACTOR))
    if action == 'remove':
        return gate.remove(uid, **kw)
    return gate.set(uid, tag, **kw)
