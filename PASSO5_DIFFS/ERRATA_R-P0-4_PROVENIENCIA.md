# ERRATA R-P0-4 — cobertura de `vs_3bet` a 20bb

**Data:** 2026-12-06 · **Natureza:** registro de errata (proveniência). Nenhum código.
**Fontes verificadas (sha256 dos BYTES):**
- `nvt-ranges-validados.json` = `d78ad0b9e1bd98ed8f86995fac71704a449868515edb9ceb30c206e66a0d760e`
- `nvt-ranges-deep.json` = `142090a9f2be773cbe40da8a12a0da66ab38d8880ecbae8c8b4177f33464f947`

## Texto da errata

A auditoria afirmou que `vs_3bet` a 20bb **inexistia** nos ranges validados. **É FALSO.**

Existem **382 nós** `vs_3bet` @20bb no `nvt-ranges-validados.json` (sha256 `d78ad0b9…`):

| modo | nós `vs_3bet` @20bb |
|---|---|
| `chip_ev` | 36 |
| `icm` | 346 |
| `pko` | **0** |
| `pko_icm` | **0** |
| **total** | **382** |

O pack `deep` (`142090a9…`) cobre apenas 25/40/100bb — não cobre 20bb por desenho (é pack de stacks profundos).

**A lacuna real é restrita a `pko`@20bb e `pko_icm`@20bb** (zero nós cada). Toda referência à
"ausência global de vs_3bet@20bb" deve ser lida como **"ausência em pko/pko_icm@20bb"**.

## Consequência prática (ligada ao Passo 5B)
Nos modos sem nó (pko/pko_icm), um `vs_3bet` @20bb abstém no lookup → o fluxo sintetiza o call-off
por equity; quando este também abstém, a **commit-band** (após o alinhamento 5B, inclusiva no piso
`20 <= stk <= 25`) decide de forma tight hand-aware (núcleo flata/call-off; resto folda) — fechando a
antiga fresta onde 20,0bb caía no fallback genérico.

## Registro de proveniência (R-P0-3/R-P0-5, ligado ao 5C)
Estas duas chaves (`pko|…|20|vs_3bet|…` e `pko_icm|…|20|vs_3bet|…`) são **lacunas conhecidas da
matriz** e devem ser passadas a `PreflopAdvisor.log_provenance(known_gaps=[...])`
(reason `KNOWN_MATRIX_GAP_NO_NODE`), além do registro SOB DEMANDA quando o lookup vivo abstém. O
re-solve eventual dessas células é Fase 7 (depende de solver/parâmetros/quem roda — D-F7-1/2/9).
