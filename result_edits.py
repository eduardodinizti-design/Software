"""CAMADA DE EDIÇÃO/CONFIRMAÇÃO de resultados de torneio (Eduardo 03/12).

Por que existe: o jsonl de resultados (`torneios_suprema.jsonl`) é APPEND-ONLY e best-effort — o
prêmio em R$ vem do pop-up de Classificação (OCR bloqueado ao vivo), então quase todo torneio é
gravado com prize=None e Lucro/ROI ficam vazios. Esta camada deixa o Eduardo CONFIRMAR/DIGITAR, pelo
painel, os poucos campos que faltam (prêmio, e buy-in quando a grade não casou) — em cima do bruto,
SEM reescrever o jsonl. O agregador (session_summary) MESCLA estas edições na carga; a edição vence.

Também permite ADICIONAR à mão um torneio que o vigia de bust não registrou (o caso "joguei 2,
apareceu 1"): uma edição `_manual: true` com chave própria vira uma linha nova.

Tudo PURO/tolerante (metodologia preventiva): persistência JSON atômica; arquivo ausente/corrompido
=> vazio (nunca explode). O relógio é injetável. Ver session_summary (contrato) e suprema_results.
"""
from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone

try:                                     # P-2: ancora o default numa RAIZ determinística
    from app_paths import anchor as _anchor
except Exception:                        # fallback: comportamento legado (relativo ao CWD)
    def _anchor(p):
        return p

# ANCORADO (P-2): antes relativo ao CWD -> as edições/confirmações do gestor (prêmio/buy-in
# digitados no painel) iam p/ um arquivo que o agregador podia não achar. Casa com base_dir/NVT_HOME.
DEFAULT_PATH = _anchor(os.path.join('logs', 'metrics', 'result_edits.json'))

# Campos que o gestor pode confirmar/sobrescrever pelo painel. Derivados (invested/profit/itm) NÃO
# entram aqui: são recalculados pelo agregador a partir destes. `account`/`name`/`mode`/`result`
# ajustam rótulos; `final_table_shot` guarda o caminho do print escolhido p/ a galeria.
EDITABLE = ('prize', 'bounty', 'kos', 'rank', 'field', 'places_paid', 'buyin',
            'rebuys', 'rebuy_cost', 'addons', 'addon_cost', 'reached_ft', 'itm',
            'name', 'mode', 'result', 'account', 'note', 'final_table_shot')

# Campos mínimos p/ sintetizar uma linha manual (torneio que não foi gravado).
_MANUAL_BASE = ('session_id', 'tournament_id', 'account', 'date', 'room', 'name')


def edit_key(row):
    """Chave ESTÁVEL de um resultado: session_id|tournament_id|account. Casa a edição à linha bruta.
    (account vazio tolerado — resultados antigos sem conta ainda casam por session+tournament.) PURA."""
    return '|'.join([str((row or {}).get('session_id') or ''),
                     str((row or {}).get('tournament_id') or ''),
                     str((row or {}).get('account') or '')])


def _num(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


# ───────────────────────────── IO tolerante ─────────────────────────────
def load_edits(path=DEFAULT_PATH):
    """Lê o mapa de edições {chave: {campos}}. Ausente/ilegível/corrompido => {} (nunca lança)."""
    try:
        with open(path, encoding='utf-8') as fh:
            d = json.load(fh)
    except (FileNotFoundError, OSError, ValueError):
        return {}
    return {str(k): dict(v) for k, v in d.items() if isinstance(v, dict)} if isinstance(d, dict) else {}


def save_edit(key, fields, path=DEFAULT_PATH, now=None):
    """Mescla `fields` (só os EDITABLE presentes) na edição `key` e grava ATÔMICO. Devolve a edição
    resultante. `_manual`/`_ts` são meta: _manual marca linha adicionada à mão; _ts carimba a edição."""
    key = str(key)
    edits = load_edits(path)
    cur = edits.get(key, {})
    for k, v in (fields or {}).items():
        if k in EDITABLE or k in _MANUAL_BASE or k in ('_manual',):
            cur[k] = v
    cur['_ts'] = (now or (lambda: datetime.now(timezone.utc).isoformat()))()
    edits[key] = cur
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='redits_', dir=d or None)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(edits, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return cur


def delete_edit(key, path=DEFAULT_PATH):
    """Remove a edição `key`. True se removeu. Atômico."""
    edits = load_edits(path)
    if str(key) not in edits:
        return False
    edits.pop(str(key))
    d = os.path.dirname(path)
    fd, tmp = tempfile.mkstemp(suffix='.tmp', prefix='redits_', dir=d or None)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as fh:
            json.dump(edits, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return True


# ───────────────────────── mesclagem (PURA) ─────────────────────────
def _synthesize(key, ed):
    """Linha schema-v1 sintética p/ uma edição `_manual` sem bruto correspondente. PURA."""
    parts = key.split('|')
    sid = ed.get('session_id') or (parts[0] if parts else '')
    tid = ed.get('tournament_id') or (parts[1] if len(parts) > 1 else '')
    acc = ed.get('account') or (parts[2] if len(parts) > 2 else '')
    date = ed.get('date')
    if not date and isinstance(sid, str) and '#' in sid:
        date = sid.split('#')[0]
    row = dict(schema=1, event='tournament_end', session_id=sid, tournament_id=str(tid),
               account=acc or None, date=date, room=ed.get('room') or 'Suprema',
               currency='R$', result=ed.get('result') or 'busted', closed=True, _manual=True)
    return row


def apply_edits(rows, edits):
    """Devolve NOVA lista de linhas com as edições mescladas (edição vence). Para cada bruto cuja
    `edit_key` tem edição, sobrescreve os campos EDITABLE presentes e ZERA os derivados
    (invested/profit) p/ o agregador recalcular de prize/buyin/etc. Edições `_manual` sem bruto
    correspondente viram linhas novas. PURA (não toca disco)."""
    edits = edits or {}
    out = []
    used = set()
    for r in rows:
        r = dict(r)
        k = edit_key(r)
        ed = edits.get(k)
        if ed:
            used.add(k)
            for f in EDITABLE:
                if f in ed and ed[f] is not None:
                    r[f] = ed[f]
            # força o recálculo coerente de invested/profit a partir dos campos editados
            r['invested'] = None
            r['profit'] = None
            # itm: se o rank foi editado e temos places_paid/field, recomputa (a não ser que a edição
            # tenha dado itm explícito)
            if 'itm' not in ed:
                rank, places, fld = r.get('rank'), r.get('places_paid'), r.get('field')
                if isinstance(rank, int):
                    if isinstance(places, int) and places > 0:
                        r['itm'] = rank <= places
                    elif isinstance(fld, int) and fld > 0:
                        r['itm'] = rank <= max(1, fld // 5)
        out.append(r)
    # edições manuais sem bruto correspondente -> linhas novas
    for k, ed in edits.items():
        if k in used or not ed.get('_manual'):
            continue
        row = _synthesize(k, ed)
        for f in EDITABLE:
            if f in ed and ed[f] is not None:
                row[f] = ed[f]
        out.append(row)
    return out
