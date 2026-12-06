# NOTA DE RESOLUÇÃO — Fase 2 / 2.1 observer (F-9), diff byte-exato

**Data:** 2026-12-06 · **Base/tip:** `9e7759590d2498a6c891e8f82495fbdff4509abd`.
**Patch:** `DIFF_FASE2_OBSERVER_2026-12-06.patch` (NÃO aplicado — produção byte-idêntica ao tip).
**Spec de origem:** `SPEC_FASE2_CORRECAO_OBSERVER_2026-12-06.md` (F-9).
**Referência:** auditoria `correcoes-sombra` `3c40893` (base `f89b25b`) — correção de `load()`
re-expressa aqui byte-exato contra o tip `9e77595`.
**Natureza:** SÓ diff + spec + nota. Não aplicar, não implementar. SOMBRA (zero decisão, zero EV).

---

## 1. Validação do patch
- `python -m py_compile observer_showdowns.py` (resultado pós-patch, cópia temporária descartada)
  → **OK**. A cópia aplicada é byte-idêntica à cópia corrigida usada para gerar o patch (`cmp` OK).
- `git apply --check DIFF_FASE2_OBSERVER_2026-12-06.patch` → **OK (plain)** e **OK (--cached)**
  contra a árvore limpa em `9e77595`. Após as provas, a árvore permaneceu limpa.
- Patch em **LF puro** (0 linhas com CR), casa com os blobs LF do tip (`autocrlf=true` no working
  tree). Pré-imagem `index e0e02bf..f593514`.
- `git diff 9e77595 -- observer_showdowns.py` = **vazio** → produção byte-idêntica ao tip.
  O patch foi gerado via índice (`update-index --cacheinfo` + `diff --cached`, índice resetado
  em seguida) — a árvore de trabalho NUNCA foi modificada.
- Stat do patch: `observer_showdowns.py` +18/−6.

## 2. Ponto de inserção exato (linhas do tip `9e77595`)
- `ShowdownObserver.load()` (tip :100–108). O hunk é `@@ -98,14 +98,26 @@ class ShowdownObserver:`
  (contexto a partir de `self.load()` na :98). O corpo do `load()` no tip é byte-idêntico ao da base
  `f89b25b` da auditoria — só os números de linha do hunk diferem (lá era `@@ -163,14 +163,26 @@`).
- A reestruturação substitui o bloco `try: … except (FileNotFoundError, ValueError): self.players = {}`
  por: leitura protegida (`+ OSError`, `return` no vazio) → guard `isinstance(data, dict)` →
  `players` só-se-dict → contadores em `try/except (TypeError, ValueError)` com `or 0`.

## 3. Comportamento
- **Entrada inválida (o alvo do F-9):** arquivo ausente, JSON corrompido, JSON de tipo errado
  (lista/str/número), `players` não-dict, contadores não-numéricos → `players = {}` (e contadores 0),
  **sem levantar** e sem abortar a construção. Antes: `AttributeError`/`ValueError` tardio derrubava
  o `__init__`.
- **Entrada válida:** dict bem-formado → resultado **IDÊNTICO** ao de hoje (`players`,
  `hands_observed`, `hands_observed_without_hero` inalterados). Nenhuma mudança de decisão/EV.

## 4. Plano de testes (para a implementação — LISTADO, não adicionado aqui)
Espelha `TestF9LoadRobustez` de `3c40893`:
1. JSON lista → `players == {}`, sem exceção.
2. JSON string → `players == {}`, sem exceção.
3. JSON corrompido → `players == {}`, sem exceção.
4. `players` não-dict + `hands_observed` não-numérico → `players == {}` e `hands_observed == 0`.
5. Regressão: store dict válido → carga idêntica à atual.

## 5. Desvios
Nenhum. Correção é espelho literal da já auditada em `correcoes-sombra`, re-expressa contra o tip.
Sem tocar decisão, sem mudar comportamento em entrada válida, nada inventado. Patch NÃO aplicado.
