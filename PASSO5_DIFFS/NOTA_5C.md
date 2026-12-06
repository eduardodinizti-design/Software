# NOTA DE RESOLUÇÃO — 5C (proveniência dos ranges: R-P0-3 / R-P0-5 / R-P0-4)

**Patch:** `5C.patch` (código) · **Base:** `418106d` · `git apply --check` OK · `py_compile` OK.
**Doc:** `ERRATA_R-P0-4_PROVENIENCIA.md` (R-P0-4, só texto). Produção byte-idêntica à base.

## Decisões aplicadas (AC3-1 / AC3-2 fechadas)
- **Reusa** o padrão `_log_gap`/`logs/` (B01 `manifest()` + B02 `self.collisions`). Nada de infra nova.
- **AC3-1 (formato final do registro):** JSONL em `logs/proveniencia_ranges.jsonl`, dedup em memória por `(key, reason)`. Campos: `key`, `sha256_winner`, `sha256_loser`, `spot`, `mode`, `stack`, `hero`, `vs`, `reason` (+ `source`, e `chosen`/`dropped` nas colisões).
- **AC3-2 (granularidade):** registro **SOB DEMANDA** (lookup vivo que abstém) **+** lacunas CONHECIDAS da matriz passadas explicitamente (pko/pko_icm@20bb).

## Pontos de inserção exatos (contra 418106d)
1. **Writer `_log_provenance(entry)`** (módulo): inserido logo após `_log_gap` (após `:183`), com `_PROV_SEEN = set()`. Espelha `_log_gap` (best-effort, nunca levanta).
2. **`from_files` (`:485-490`):** marca cada nó com `source_sha256` (= sha256 dos BYTES da fonte) via `setdefault`. **Campo INERTE ao lookup** (`_key_of`/`range_from_node` leem campos específicos) — não muda estratégia.
3. **`__init__`, registro de colisão (`:433`):** acrescenta à colisão `sha256_winner` (nó escolhido), `sha256_loser` (nós descartados) e contexto `spot/mode/stack/hero/vs`.
4. **`advise()` abstain de lookup (`:750`):** antes do `return self._abstain(...)`, chama `_log_provenance(...)` com a chave do contexto, `reason=NO_VALIDATED_NODE_FOR_CONTEXT`/`SHOVE_ZONE_PUSHFOLD_ONLY_NO_BORROW`, sha256 nulas (não há fonte). **SOB DEMANDA; NÃO altera o retorno/ação.**
5. **Método `log_provenance(known_gaps=())`:** despeja (a) cada colisão de merge (com sha256 vencedora/perdedora + contexto) e (b) as lacunas conhecidas passadas. Só registra; devolve a contagem.

## Prova viva (patch em temporário, depois revertido)
- `manifest().collisions[0]` enriquecida: `sha256_winner=d78ad0b9…` (validados, autoritário) / `sha256_loser=[142090a9…]` (deep, sombreado) + `spot=open_raise, mode=chip_ev, stack=40, hero=UTG`.
- **Estratégia INALTERADA:** `advise(TT, vs_3bet, chip_ev, 20bb)` = `ADVICE all_in` (idêntico à base).
- SOB DEMANDA: `advise(..., mode='pko', vs_3bet, 20bb)` → entrada `NO_VALIDATED_NODE_FOR_CONTEXT` logada (sha nulas).
- `log_provenance(known_gaps=[pko@20, pko_icm@20])` → **402** entradas (400 colisões + 2 lacunas), 3 tipos presentes (`NO_VALIDATED_NODE_FOR_CONTEXT`, `MERGE_COLLISION_SHADOWED`, `KNOWN_MATRIX_GAP_NO_NODE`).

## Divergência registrada (não reconciliada — não invento dado)
A auditoria citou **437 chaves**; o merge atual (validados `d78ad0b9…` + deep `142090a9…`) resolve
**400 colisões** (`index_keys` 10352 vs `total_nodes` 10752). Pode depender da versão de pack; a spec
registra a divergência e padroniza o que SE REGISTRA, sem fixar o número.

## Desvios sinalizados
- **D-5C-1 (tag de nó `source_sha256`):** acrescenta uma chave ao dict do nó no load. Verificado inerte à decisão (estratégia idêntica na prova viva). Único toque em estrutura de dados.
- **D-5C-2 (sha nulas no caminho vivo/known-gap):** `sha256_winner/loser = None` quando não há nó (lacuna) — correto por construção (não há fonte vencedora). As sha reais só aparecem em colisões de merge.
- 5C toca regiões DISJUNTAS de 5A/5B; os três aplicam juntos (`apply --check 5A 5B 5C` OK).

## Entregável R-P0-4
`ERRATA_R-P0-4_PROVENIENCIA.md` — texto da errata (sem código), já aprovado na spec: a "ausência global de vs_3bet@20bb" é falsa; a lacuna real é pko/pko_icm@20bb.
