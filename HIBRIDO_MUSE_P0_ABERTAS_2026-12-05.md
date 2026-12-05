# HÍBRIDO MUSE — aprimoramentos sobre a base P0.3/P4 (05/12/2026) — RODADA 2

**Contexto:** manter a base versionada do Claude (núcleo P0.3 `{AA,KK,QQ,AKs,AKo}`, **sem** reduzir a `{AA,KK}`) e incorporar 3 aprimoramentos da Muse (Camille), só os compatíveis. A 2ª revisão da Camille **reprovou o item 1 na forma original** (defeito real) e reautorizou com ressalvas. Este documento reflete o estado pós-revisão.

**Base:** branch `review/p0-fase1`. Reconciliação sem overwrite (edições cirúrgicas em `preflop_advisor.py`).

---

## ITEM 1 — SPOT-GATING: ❌ REVERTIDO (aguarda nova revisão da Camille)
**Defeito identificado pela Camille (confirmado por captura ao vivo):** a 1ª versão resolvia o spot por `prev['spot']` **top-level**, que **NÃO existe** no abstain real. O abstain não carrega `spot` top-level; o spot vem de `prev['context']['spot']`. Consequência: em `vs_open` sem nó validado, o gating cairia no ramo "não-reraise" e **reexporia um `call` executável de TT/JJ** (via carve-out `_is_premium_cards` da Suprema). Exatamente o resíduo da classe do TT que a Proposta 4 fechou.

**Ação:** revertido (`preflop_advisor.py:1153`) à **proteção P4 COMPLETA** — todo premium **não-núcleo** facing big bet sem nó → **fold**, em QUALQUER spot (vs_3bet, vs_open sem nó, etc.). Nada reexposto.

**Reespecificação proposta (resolução em 3 camadas — a IMPLEMENTAR só após nova revisão):** ver `preflop_advisor.py:1111` `_resolve_fallback_spot` (já criado para o item 2, read-only). A especificação corrigida e o diff esperado do gating estão na mensagem de entrega / no PLANO. **Não implementado o gating.**

**Fato de alcançabilidade (captura ao vivo):** o ÚNICO spot que realmente chega a este ramo do fallback é `vs_3bet` (`context.spot='vs_3bet'`, `reason=NO_VALIDATED_NODE_FOR_CONTEXT`). `vs_open` sempre tem nó (nunca cai no fallback); `threebet_cold` é resolvido a montante pelo ramo P0.3. Logo a proteção P4 completa (revertida) **já cobre** todos os caminhos sem reexpor nada.

---

## ITEM 2 — CAVEAT específico: ✅ APROVADO e IMPLEMENTADO
- **Resolvedor de spot em 3 camadas** (`preflop_advisor.py:1111`, `_resolve_fallback_spot`, READ-ONLY):
  1. `prev['context']['spot']`;
  2. `prev['context']['shove_spot']=='3bet_shove'` → `vs_3bet`;
  3. `infer_live_spot(table_state)['spot']` (rede de segurança).
  `vs_4bet_or_more` é identificado pelo **reason** `MULTIWAY_OR_4BET_NOT_COVERED`, não por spot.
- **Caveat** (`preflop_advisor.py:1192`): no fold de proteção, anexa `FALLBACK_PREMIUM_PROTECT_FOLD` + `PROTECT_FOLD_SPOT_<spot resolvido>`, e `gap_flag.protect_fold=True` + `gap_flag.resolved_spot`. **Não altera ação, sizing nem execução.**

## ITEM 3-A — COBERTURA 21–25bb: ✅ APROVADO e IMPLEMENTADO
Helper `_commit_band_vs3bet_cover` (`preflop_advisor.py:1207`) + wiring (`:1460`). Quando o `advise_call_off` **abstém** em `vs_3bet` com `20 < stack <= 25`, cobre pela regra tight hand-aware: núcleo **mantém flat** (3-B NÃO autorizada); resto **folda**; caveat `COLD_3BET_COMMIT_BAND_21_25`.
- Ressalvas da Camille cumpridas: só `20 < stack <= 25` (20bb EXATO intacto); `co.get('status')=='ABSTAIN'` verificado; `validated=False` e `execution_allowed=False`; usa a divisão núcleo/não-núcleo do fallback como referência; **sem sizing próprio**.

## ITEM 3-B — ❌ NÃO autorizado
Não transformar flat em jam em 21–25bb. Núcleo inalterado.

---

## Evidência comportamental (captura ao vivo, vs_3bet, TT)
| Stack | rec | caveat | nota |
|---|---|---|---|
| 19–20bb | all_in | — | inalterado (3-A não dispara em 20bb exato) |
| 21–25bb | fold | `COLD_3BET_COMMIT_BAND_21_25` | 3-A (mesma ação de antes) |
| ≥26bb | fold | `PROTECT_FOLD_SPOT_*` | fallback P4 |

Núcleo (AA): 20bb→all_in, 22bb→call, `execution_allowed=False`. **Nenhum TT/JJ reexposto.**

## Segurança (requisitos cumpridos)
`_is_premium_cards`/`commit_authority` (+carve-out) **intocados** · `execution_allowed` nunca ampliado · fixes da Fase 1 (P0.1–P0.5, P4) intactos · núcleo preservado · sem range/size novo · **sem merge, push ou deploy**.

## Testes
`test_preflop_hibrido_muse.py` — **50 passed**: unit PACK-FREE (resolver 3 camadas no formato REAL, caveat, proteção P4 completa, núcleo, short/allin, helper 3-A) + **e2e via `advise_from_reading`** no formato real (vs_3bet fold+caveat resolvido; núcleo call+autorizado; fronteira 20bb; banda 21–25bb). `test_preflop_cold3bet_deep` (42) + `test_preflop_fallback_hand_aware` (19) verdes (P0.3/P4). Regressão total: `evidencias_fase1/regressao_hibrido_muse_r2.txt`.

## Manifesto desta rodada
| Arquivo | Mudança |
|---|---|
| `preflop_advisor.py` | resolver `_resolve_fallback_spot` (:1111), item 1 REVERTIDO à proteção P4 (:1153), caveat item 2 (:1192), helper 3-A (:1207) + wiring (:1460) |
| `test_preflop_hibrido_muse.py` | reescrito (+50 testes: pack-free + e2e formato real) |
