# SPEC DE FIAÇÃO — inputs de torneio na decisão (P-D3) — 2026-12-11

**De:** Claude · **Para:** Camille/Eduardo · **Ordem:** Camille, "P-D3 = fiação, não solving. Mapear pelo fonte: quais campos de torneio o estado carrega × o que a decisão consome. A lista de gaps vira spec de fiação." · **Natureza:** SÓ mapa + spec; nenhuma mudança de produção, nenhum solving, nenhum range inventado.

## ⚠️ Correção honesta do RELATÓRIO base
O `RELATORIO_BASE_DECISAO` afirmou P-D3 como "inputs de torneio **não chegam** à decisão". Ao mapear o fonte, isso está **parcialmente errado** e precisa ser corrigido:
- **Suprema**: os inputs **chegam** e **derivam mode/stage** (cadeia abaixo). A caveat `ICM_PKO_NEEDS_TOURNAMENT_INPUTS` não significa "nada chega" — significa "modo de torneio ativo, mas o ICM é **aproximado** (stacks iguais + stage-RP), não um ICM real".
- **PPPoker**: aí sim há **quebra de fiação** real (mode/stage estáticos, `players=9` fixo).

## O que a DECISÃO consome (consumidor)
`preflop_advisor` / `postflop_advisor` + `icm_rp`:
- `mode` ∈ {chip_ev, icm, pko, pko_icm} · `stage` ∈ {mid, pre_itm, bubble, ft}
- `players` (tamanho da mesa) · `spread` (distribuição de stacks; **default `'iguais'`**)
- `bounty_bb` (base + escala pelo bounty do vilão)
- Gate: `_caveats` marca `ICM_PKO_NEEDS_TOURNAMENT_INPUTS` quando `mode != 'chip_ev'`, e `ICM_SPREAD_IGUAIS` quando assume stacks iguais.

## Mapa produtor → consumidor por plataforma

| Campo | SUPREMA produz? | SUPREMA chega à decisão? | PPPOKER produz? | PPPOKER chega à decisão? |
|-------|-----------------|--------------------------|-----------------|--------------------------|
| players_left | ✅ `_gameinfo`←`playerCount` → `table.mtt` | ✅ via `classify_stage` → stage | ⚠️ existe no *tracker* (`tr.get('players_left')`) | ❌ usado só p/ bust/rank, não vai ao advisor |
| places_paid | ✅ ←`mttprizecount` | ✅ → bubble_distance → stage | ❌ não populado no estado | ❌ |
| avg_stack | ✅ ←`avgStack` (fichas) | ✅ → pressure/ratio | ❌ | ❌ |
| players_total | ✅ ←`totalPlayerCount` | ✅ → field_fraction | ❌ | ❌ |
| bounty base | ✅ `bounty_base`=2×min reward | ✅ `scale_bounty_bb` | ❌ | ❌ |
| BB exato | ✅ `mtt_bb`←`blinds` | ✅ | — | — |
| **tamanho de mesa (players)** | lido | ⚠️ cai em 9max ref (P-D2) | — | ❌ **`players=9` hardcoded** (`operar_mesa.py:224`) |
| **mode/stage** | — | ✅ **auto** (`suprema_icm_stage`) | — | ❌ **estático do CLI** (`mode or 'chip_ev'`) |
| **spread de stacks (ICM)** | per-seat existe | ❌ ICM usa `'iguais'` | per-seat existe | ❌ |
| **ladder de prêmios (ICM)** | ❌ não coletado | ❌ | ❌ | ❌ |

## Cadeias (fonte)
- **Suprema (WIRED):** `suprema_state._gameinfo(gi)` (linhas 270-300) → `self.mtt` → `assistir_suprema.make_on_state` (157-172) chama `suprema_icm_stage.decide_for_table(table, mode, stage)` → `decide_and_plan(mode=eff_mode, stage=eff_stage)` → `advise_from_suprema`.
- **PPPoker (BROKEN):** `operar_mesa._protobuf_advice` (163) → `protobuf_state.advise_from_protobuf(sel, advisor, mode=(mode or 'chip_ev'), stage=(stage or 'mid'), players=9)` (224-225). **Nenhuma chamada a `classify_stage`**; `players=9` fixo. O `players_left` do tracker de torneio nunca é injetado.

## Lista de GAPS = spec de fiação (ordenada; cada item é FIAÇÃO, não solving)
- **G-PD3-1 (PPPoker, maior impacto):** portar a auto-fase da Suprema para o caminho PPPoker — injetar `players_left`/`avg_stack`/`places_paid` (já disponíveis no tracker de torneio) em `suprema_icm_stage.classify_stage` (núcleo é PURO, reutilizável) e passar `eff_mode`/`eff_stage` a `advise_from_protobuf`, em vez de mode/stage do CLI.
- **G-PD3-2 (PPPoker):** substituir `players=9` hardcoded (`operar_mesa.py:224`) pelo tamanho real da mesa. (Também destrava P-D2 no PPPoker.)
- **G-PD3-3 (PPPoker):** coletar `places_paid`/payout do estado/tracker PPPoker (hoje ausente) para a mesma precisão de bubble_distance que a Suprema tem.
- **G-PD3-4 (ambos — DECISÃO de design, não fiação pura):** ICM real = alimentar `spread` com a distribuição de stacks per-seat (fim do `'iguais'`) + ladder de prêmios. Hoje `icm_rp` é aproximação por projeto. **Isto é sourcing/modelagem — decisão da Camille/Eduardo**, não fiação simples.
- **G-PD3-5 (medição):** confirmar se os dumps offline carregam frames `game_info` (senão `table.mtt` fica vazio no replay → default; só afeta a MEDIÇÃO, não o vivo).

## O que isto NÃO faz
Nenhuma mudança de produção, nenhum solver, nenhum range/ICM inventado. Só o mapa e a lista de fiação. G-PD3-1/2/3 são fiação pura (reusam código existente); G-PD3-4 é decisão de modelagem.

## Métrica de aceite (destravar ICM/PKO)
No PPPoker: decisões em torneio deixarem de nascer com mode/stage estáticos e `players=9` — verificável no replay/shadow (as caveats `TABLE_IS_9MAX_REFERENCE` + ausência de stage derivado somem onde o dado existe).
