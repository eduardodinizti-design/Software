"""Sink JSONL RICO das mãos capturadas (Fase 0 — banco de mãos completo).

Pendura no `HandAccumulator` (via o callback `on_hand`) e grava CADA mão — inclusive
só-fold do herói — como UMA linha JSONL rica em
`logs/maos/ANO/MÊS/DIA/<torneio>.jsonl`, com assentos, board e as AÇÕES DOS VILÕES POR
RUA (já montadas pelo HandAccumulator: `streets`). Reutiliza o roteamento dia/torneio do
`hand_sink.DayTournamentSink`.

Impacto em DECISÃO: ZERO. É read-only — não clica, não lê tela, não altera o cérebro;
só serializa o dict que a captura já produz. [[nvt-henrique-hud-tags-iniciativa-1312]]

Uso:
    rich = RichMaosSink()                 # base padrão = <repo>/logs/maos
    rich.write(hand)                      # hand = dict finalizado do HandAccumulator
"""
from __future__ import annotations

import os
from datetime import datetime, timezone

from hand_sink import DayTournamentSink

SCHEMA = 'ppp_hand_rich/v1'
DEFAULT_BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'logs', 'maos')


def iso_ts(dt_str):
    """`datetime` do HandAccumulator ('AAAA/MM/DD H:MM:SS', UTC) -> ISO (p/ a pasta do
    dia). Cai no agora (UTC) se vier vazio ou malformado — nunca levanta."""
    if dt_str:
        try:
            dt = datetime.strptime(str(dt_str), '%Y/%m/%d %H:%M:%S').replace(tzinfo=timezone.utc)
            return dt.isoformat()
        except (TypeError, ValueError):
            pass
    return datetime.now(timezone.utc).isoformat()


def to_rich_record(hand, *, schema=SCHEMA):
    """Adapta o dict finalizado do HandAccumulator num registro JSONL roteável.

    Acrescenta `schema`, `ts` (ISO, usado pelo DayTournamentSink p/ a pasta do dia) e
    `tournament.name` (usado p/ o nome do arquivo). PRESERVA todos os campos da mão
    (seats, board, streets com as ações dos vilões, posts, shown, collected, total_pot,
    uncalled, button_seat). Não muta o `hand` original (copia rasa)."""
    rec = dict(hand or {})
    rec['schema'] = schema
    rec['ts'] = iso_ts(rec.get('datetime'))
    rec['tournament'] = {'id': rec.get('tournament_id'),
                         'name': rec.get('table_tag') or rec.get('tournament_id') or 'torneio'}
    return rec


class RichMaosSink:
    """Grava cada mão rica via `DayTournamentSink` (append-only; cria as pastas).

    Expõe `base`, os caminhos tocados (`written`) e a contagem (`count`). NUNCA levanta
    para o chamador: a captura não pode quebrar por uma falha de I/O do log — uma mão que
    falhe ao gravar é perdida no log, não derruba o fluxo."""

    def __init__(self, base=DEFAULT_BASE):
        self._sink = DayTournamentSink(base=base)
        self.count = 0

    @property
    def base(self):
        return self._sink.base

    @property
    def written(self):
        return self._sink.written

    def write(self, hand):
        """Serializa `hand` (dict do HandAccumulator) e devolve o caminho gravado, ou
        None se `hand` for vazio ou o I/O falhar."""
        if not hand:
            return None
        try:
            path = self._sink(to_rich_record(hand))
            self.count += 1
            return path
        except Exception:                                # noqa: BLE001 — log nunca derruba a captura
            return None
