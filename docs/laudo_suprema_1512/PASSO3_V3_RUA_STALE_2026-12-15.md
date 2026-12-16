# PASSO 3 — V3 (o worker não clica rua velha): conserto + prova (anexo p/ Camille)

Ordem do Eduardo, regime enxuto. Diff SÓ no locus nomeado (`suprema_agente.py` re-validação do
`_click_worker`) + o teste de fiação do eixo da rua.

## O que mudou (produção — `suprema_agente.py`)

A re-validação anti-stale do `_click_worker` cobria **mão** e **to_call**, não a **rua**. Um CHECK do
turn decidido podia ser clicado já no river (mesma `hand_id`, `to_call` 0 → o gate de to_call não
pega) = clique em rua velha.

- **Enfileiramento (`auto_emit`)**: o 11º campo passa de `(revalidate_fn, mão)` para
  `(revalidate_fn, mão, board_decidido)` — `board_decidido = len(board)` no instante da decisão.
- **`_live_snap`**: passa a devolver `(hand_id, to_call_bb, board_len)` — o board VIVO.
- **`_click_worker`**: além de mão e to_call, no instante do clique compara o board da decisão com o
  board vivo; se **o board cresceu** (rua avançou), **ABORTA** com motivo nomeado (mesma família dos
  `ABORTA ...` existentes), **sem clicar e sem re-enfileirar** — a decisão da rua nova nasce do
  caminho normal (vez + `_SpotGate`, já corrigidos no Passo 2). Unpack robusto (2 ou 3-tupla) p/ não
  quebrar caminhos legados.

```
[AG] ABORTA check: rua avançou (board 4->5 cartas após a decisão) -> não clica rua velha, re-decide
```

## Prova — teste de fiação (os DOIS eixos juntos, regra do todo)

```
test_suprema_e2e_wiring.py::test_e2e_vez_do_hero_nunca_fica_sem_decisao       PASSED   (vez — Passo 2, segue VERDE)
test_suprema_e2e_wiring.py::test_e2e_rua_worker_aborta_troca_de_rua_stale     PASSED   (rua — Passo 3, V3)
```
- RUA: CHECK do turn (board=4) enfileirado; no clique a mão está no river (mesma `hand_id`, `to_call`
  0, board=5) → o worker **ABORTA** (board 4→5) → nenhum clique. Antes (Passos 1/2) clicava a rua
  velha → REPROVAVA.
- VEZ: continua VERDE (o board-check é aditivo; com snapshot de 2-tupla ele é ignorado — não há
  regressão). No replay do fixture os ABORTs anti-stale de mão/to_call disparam corretamente.

### Eixo que segue VERMELHO de propósito (Passo 4)
```
test_suprema_bringup_frozen.py::test_bringup_recusado_vira_saida_limpa        FAILED   (S1 — Passo 4)
test_suprema_bringup_frozen.py::test_bringup_frozen_should_kill_agent...      FAILED   (S2 — Passo 4)
```

## Testes do módulo tocado — VERDES
- `test_suprema_agente.py` + `test_suprema_action_vision.py` → 56 passed.
- (Regressão dos Passos anteriores mantida: turn_gate 6/6, state/pot_none/multi 72, assistir_mesa 3.)

Commit isolado + push. Aguardando homologação da Camille antes do Passo 4 (S1+S2 — a subida).
