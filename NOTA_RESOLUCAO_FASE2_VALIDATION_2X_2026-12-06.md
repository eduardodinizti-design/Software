# Nota de resolução — Fase 2 / módulo 2.6 (validation-2x)

**Data:** 2026-12-06
**Arquivo-alvo:** `pipeline_validator.py`
**Base:** `f89b25b` · **Referência:** `fase2/correcoes-sombra` `3c40893`
**Branch de entrega:** `next/fase2-correcao-validation-2x`

## O que foi feito
Produção da tríade SÓ DOCS para o módulo 2.6:
1. `SPEC_FASE2_CORRECAO_VALIDATION_2X_2026-12-06.md` — os 2 achados (F-9 validador, F-10),
   correção, a alternativa de renomear do F-10 como decisão em aberto, e o plano de testes
   listado.
2. `DIFF_FASE2_VALIDATION_2X_2026-12-06.patch` — patch byte-exato vs `f89b25b`, re-expresso a
   partir do diff `f89b25b -> 3c40893` sobre `pipeline_validator.py`. Como este módulo É o tip
   cumulativo, o diff mapeia direto (confirmado).
3. Esta nota.

## Achados cobertos
- **F-9 (borda, validador):** `validate()` com jogador fora do store levantava `KeyError`
  (V1, `store["players"][player]`) — e `AttributeError` em seguida (`book.profile(...)` → `None`
  → `.to_dict()`). Correção = curto-circuito limpo no topo de `validate()`: entrada válida →
  idêntico; jogador ausente → `V1_integridade=FAIL`, veredito `NOT_VALIDATED`, sem exceção.
- **F-10:** veredito `VALIDATED` inalcançável porque `limitations` (4 caveats estruturais) é
  sempre não-vazia e o critério era `failures or limitations`. Correção de referência (no
  `.patch`) = veredito vem das CHECAGENS (FAIL por severidade + checagens `LIMITATION`), não da
  lista informativa. **Decisão em aberto:** manter esta via ("tornar alcançável") OU renomear o
  veredito — ver SPEC, item F-10, Alternativas A/B. Escolha reservada à revisão/autorização.

## Provas
- `git apply --check` PLAIN vs `f89b25b`: OK.
- `git apply --cached --check` vs `f89b25b`: OK.
- `py_compile` pós-patch (cópia temporária aplicada e revertida no worktree): OK.
- Byte-identidade da produção: `hash-object` antes = depois da aplicação/revert =
  `1fe906833b2532ffcef023ed49db3c6177b29e02`. Patch NÃO aplicado à produção.

## Escopo / regras
SÓ DOCS. Produção byte-idêntica. Zero decisão, zero EV, nenhum limiar alterado. Stable
intocável. Sem merge. Implementação é ordem separada.
