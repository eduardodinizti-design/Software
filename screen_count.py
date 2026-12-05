"""Contador CROSS-PLATAFORMA de TELAS (mesas) jogadas AO VIVO — p/ o MOTOR DE ACELERAÇÃO do think-time
(Eduardo 26/11: quanto mais telas, mais rápido o Henrique decide, p/ não estourar o tempo).

Cada agente (Suprema, PPPoker, X-Poker…) REPORTA seu nº de mesas vivas no SEU arquivo em logs/screens/;
`total()` soma as plataformas FRESCAS (ignora as paradas). File-based (sem IPC): decoplado, best-effort,
NUNCA lança — um report perdido é corrigido no próximo tick. Cada plataforma escreve o PRÓPRIO arquivo ->
sem corrida de read-modify-write.
"""
from __future__ import annotations

import json
import os
import time

_DIR = os.path.join('logs', 'screens')
_FRESH_S = 25.0          # entradas mais velhas que isto = plataforma parada -> não conta


def _safe(name):
    return ''.join(c if c.isalnum() else '_' for c in str(name)).strip('_').lower() or 'x'


def report(platform, n, *, dir=_DIR, now=None):
    """Grava o nº de mesas vivas DESTA plataforma (arquivo próprio). Best-effort, nunca lança."""
    now = time.time() if now is None else now
    try:
        os.makedirs(dir, exist_ok=True)
        path = os.path.join(dir, 'tables_%s.json' % _safe(platform))
        tmp = path + '.tmp'
        with open(tmp, 'w', encoding='utf-8') as fh:
            json.dump({'platform': str(platform), 'n': int(n or 0), 'ts': now}, fh)
        os.replace(tmp, path)
    except Exception:
        pass


def total(*, dir=_DIR, now=None, fresh_s=_FRESH_S, default=1):
    """Soma das mesas vivas de TODAS as plataformas frescas. `default` (>=1) quando nada fresco/legível —
    nunca devolve 0 (o motor de aceleração divide por isto)."""
    now = time.time() if now is None else now
    s = 0
    try:
        for fn in os.listdir(dir):
            if not (fn.startswith('tables_') and fn.endswith('.json')):
                continue
            try:
                with open(os.path.join(dir, fn), encoding='utf-8') as fh:
                    d = json.load(fh)
            except Exception:
                continue
            if isinstance(d, dict) and (now - (d.get('ts') or 0)) <= fresh_s:
                s += int(d.get('n') or 0)
    except Exception:
        return max(1, default)
    return s if s > 0 else max(1, default)
