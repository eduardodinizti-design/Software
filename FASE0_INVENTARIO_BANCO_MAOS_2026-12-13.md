# FASE 0 — Banco de mãos completo · INVENTÁRIO (passo 1)

**Data:** 2026-12-13 · **Branch:** `next/fase0-banco-maos-1213` · **Linhagem:** Next/main
**Ordem (Eduardo):** inventariar o que o hook IL2CPP já emite por rua antes de fiar; se a
sequência de ações do vilão já está no stream = fiação; se não, reportar o que falta sem
improvisar hook novo. **Impacto em decisão: ZERO** (read-only; não clica, não lê tela, não
toca o cérebro). Camille audita antes da Fase 1 (tags com cores).

## Achado-chave: a ação do vilão por rua JÁ está no stream → é FIAÇÃO

O `HandAccumulator` (`hand_accumulator.py`), alimentado pelo stream IL2CPP via
`research/ppp_il2cpp/capturar_maos.py`, **já monta a mão completa**:

- `streets` (`on_action`, l.140-186): **ação + valor + `to` + player de TODOS os assentos,
  por rua** (preflop/flop/turn/river). **Fold e check são gravados** (`ppp_actions.to_hh_action`
  → `folds`/`checks`; tipos: 1=fold, 2=check, 3=call, 7=agressão, 8=SB, 9=BB, 10=ante).
- `posts` (ante/sb/bb), `board`, `seats` (seat→uid/stack), `hero`/`hero_cards`,
  `shown` (cartas de vilão reveladas no showdown), `collected`, `total_pot`, `uncalled`, botão.
- **Mão só-fold do herói É capturada**: começa num `RoundStart stage=1` → `_clean=True` →
  `_finalize` grava desde que haja ≥1 ação/post (o fold conta).

## O que FALTA (item separado, sem improvisar)

Hoje o `HandAccumulator` só emite **texto Hand2Note** (`HandTextSink`). **Não existe sink
JSONL rico.** O callback `on_hand(text, hand)` **já expõe o dict `hand` estruturado** — basta
pendurar um sink novo. Nada de hook novo.

## Bifurcação resolvida (decisão do Eduardo: Opção A)

- O `hand_logger.py` (observador de **tela**, snapshot) marca a sequência exata de ações como
  *"fase 2"* — **não tem** ação-por-rua do vilão. Fonte errada.
- O `HandAccumulator` (processo `capturar_maos`, que o `iniciar_bot` **já sobe** na largada)
  **tem** tudo. Fonte certa.
- **Opção A homologada:** pendurar um sink **JSONL rico** no `HandAccumulator` via o
  `on_hand(text, hand)` existente → grava cada mão em `logs/maos/ANO/MÊS/DIA/<torneio>.jsonl`,
  reutilizando o roteamento de `hand_sink.DayTournamentSink`.

## Implementação (itens seguintes deste branch)

- **Item 2:** `maos_rich_jsonl.py` (`to_rich_record` + `RichMaosSink`) + fiação em
  `capturar_maos.py` (`RoomRouter._on_hand`). Grava TODA mão, inclusive só-fold, com assentos,
  board e ações dos vilões por rua.
- **Item 3:** `test_maos_rich_jsonl.py` — prova determinística: 3 mãos (uma só-fold) escritas
  em `logs/maos/*.jsonl`, conferidas campo a campo.
- **Prova ao vivo (DRY):** sessão curta com o jsonl enchendo — exige PPPoker + Frida; roda na
  máquina do operador (não dá p/ dirigir o cliente a partir desta sessão de análise).
