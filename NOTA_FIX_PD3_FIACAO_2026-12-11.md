# FRENTE 4 — Fiação P-D3 do PPPoker — implementação — 2026-12-11

**De:** Claude · **Para:** Camille · **Escritor único:** `operar_mesa.py` / caminho protobuf. **Sem rebuild** (pousa e espera o rebuild único do Trilho B).

## O que foi implementado: G-PD3-1 (fiação de mode/stage de torneio)
Um ponto, reusando código puro existente. `table_advisor.advise_table` **já** deriva o contexto de torneio: `tourney = read_tournament(crop); auto_mode, auto_stage = tournament_context(tourney); use_mode, use_stage = mode or auto_mode, stage or auto_stage` (table_advisor.py:375-377), e expõe em `result['context']`. Mas o caminho PROTOBUF (`operar_mesa.py:1018`) passava `args.mode`/`args.stage` **estáticos** a `_protobuf_advice` — ignorando essa derivação.

**Fix:** o call-site agora passa `result['context']['mode'/'stage']` (o mesmo `use_mode`/`use_stage` já derivado, que respeita o override do CLI via `mode or auto_mode`), com fallback a `args` quando ausente:
```python
_ctx_ms = result.get('context') or {}
_pb = _protobuf_advice(advisor, _ctx_ms.get('mode') or args.mode,
                       _ctx_ms.get('stage') or args.stage, ...)
```
Diff: `operar_mesa.py` (~+7 linhas no call-site) + `test_operar_pd3_fiacao.py` (novo, 3 testes).

### Bug latente que isto também fecha
Antes, os DOIS caminhos de percepção decidiam com contexto ICM **diferente**: o OCR (`result['advice']`) usava `use_mode/use_stage` (auto), o PROTOBUF usava `args` estáticos. Perto do dinheiro/PKO eles podiam **discordar** na mesma mão. Agora ambos usam o mesmo contexto. Paridade também com a Suprema (que já auto-deriva via `suprema_icm_stage`).

## ⚠️ Autocorreção honesta: G-PD3-2 e G-PD3-3 NÃO eram válidos como escritos
Ao ler o fonte a fundo, a própria spec P-D3 precisa de correção (padrão de autocorreção do projeto):

- **G-PD3-2 (trocar `players=9` pelo tamanho real) — NÃO FAZER (regride).** No pré-flop, `advise_from_protobuf` → `advisor.advise_from_reading`, que **já** calcula `occupied = sum(... s.get('occupied'))` dos assentos e emite `TABLE_%dHANDED_USING_9MAX_REF` honesto (preflop_advisor.py:1725-1727), **independente** do kwarg `players`. E `players=9` é o valor **correto do LOOKUP**: o índice é chaveado por `players` (preflop_advisor.py:531/687) e **só existem packs 9max** — passar 8 faria o lookup ERRAR o nó (`NO_OPEN_NODE_FOR_CONTEXT`) → abstenção/degradação. Ou seja, `players=9` não é mentira: o tamanho real já é lido e sinalizado por outro caminho; mexer nisso seria introduzir bug. **Mantido `players=9`.**
- **G-PD3-3 (coletar `places_paid`) — JÁ FEITO.** `read_tournament` já devolve `{paid, players_left, is_pko, in_money, ...}` (table_reading/tournament.py:63-65); `tournament_context` já usa `paid`+`players_left` para `bubble_distance`. Com G-PD3-1, isso agora **chega** à decisão protobuf. Nada a coletar.

**Conclusão:** o escopo REAL do P-D3 no PPPoker era só a fiação de mode/stage (G-PD3-1). Feito.

## Testes (verde)
`py_compile` OK. `pytest test_operar_pd3_fiacao.py` → **3 passed**:
1. `tournament_context` deriva: longe→chip_ev/mid, bolha→icm/bubble, bolha PKO→pko_icm/bubble, FT→ft, pré-ITM→pre_itm.
2. `_protobuf_advice` **encaminha** mode/stage recebidos até `advise_from_protobuf` (prova o elo que o call-site agora alimenta com o derivado).
3. fallback: sem contexto → chip_ev/mid (zero regressão).

## Evidência de replay + limitação (G-PD3-5, higiene)
`pppoker_replay.py` na captura real (`estado_mesa_multitable_20261120.json`) **ainda decide** as 2 mesas após o fix (sem regressão). **Limitação declarada:** as capturas protobuf são **cegas a torneio** (não carregam `players_left`/`paid` — o sinal vem do OCR do painel via `read_tournament`), então o `pppoker_replay` **não** exercita a derivação de ponta a ponta. A evidência da derivação é por teste unitário (acima). Para prová-la em replay end-to-end, o formato de captura precisaria incluir os dados do painel de torneio — item de higiene G-PD3-5 para a varredura/medição.

## Pendências fora desta frente
`icm_rp` segue aproximação (spread `'iguais'` + stage-RP; G-PD3-4 ESTACIONADO por decisão da Camille). Arquivos deixados no disco para o orquestrador commitar: `operar_mesa.py`, `test_operar_pd3_fiacao.py`, esta nota.
