# NOTA DE RESOLUÇÃO — Fase 2 / 2.1.1 aggregator (F-9), diff byte-exato

**Data:** 2026-12-06 · **Base/tip:** `ba0aefdd8399175dd6e113c3c5e39f5fe3ec2b58`.
**Patch:** `DIFF_FASE2_AGGREGATION_2026-12-06.patch` (NÃO aplicado — produção byte-idêntica ao tip).
**Spec de origem:** `SPEC_FASE2_CORRECAO_AGGREGATION_2026-12-06.md` (F-9).
**Referência:** auditoria `correcoes-sombra` `3c40893` (base `f89b25b`) — correção de `from_file`
re-expressa aqui byte-exato contra o tip `ba0aefd`.
**Natureza:** SÓ diff + spec + nota. Não aplicar, não implementar. SOMBRA (zero decisão, zero EV).

---

## 1. Validação do patch
- `python -m py_compile showdown_aggregator.py` (resultado pós-patch, cópia temporária descartada)
  → **OK**. O blob pós-imagem do patch (`d974c0f`) é exatamente `hash-object` da cópia corrigida que
  compila.
- `git apply --check DIFF_FASE2_AGGREGATION_2026-12-06.patch` → **OK (plain)** e **OK (--cached)**
  contra a árvore limpa em `ba0aefd`. Após as provas, a árvore permaneceu limpa.
- Patch em **LF puro** (0 linhas com CR), casa com os blobs LF do tip (`autocrlf=true` no working
  tree). Pré-imagem `index 5d2970c..d974c0f`.
- `git diff ba0aefd -- showdown_aggregator.py` = **vazio** → produção byte-idêntica ao tip. O patch
  foi gerado via índice (`update-index --cacheinfo` + `diff --cached`, índice resetado em seguida) —
  a árvore de trabalho NUNCA foi modificada.
- Stat do patch: `showdown_aggregator.py` +9/−2.

> Nota de método: um replay isolado com `git apply` sob `autocrlf=false` (arquivo-base CRLF vs patch
> LF) falha por descasamento CRLF/LF do ambiente, não do patch. A prova autoritativa é o
> `git apply --check` plain+`--cached` na própria árvore (`autocrlf=true`, blobs LF), que passou.

## 2. Ponto de inserção exato (linhas do tip `ba0aefd`)
- `ShowdownAggregator.from_file()` (tip :109–112). O hunk é `@@ -108,8 +108,15 @@ class ShowdownAggregator:`
  (contexto a partir do comentário `# ---------- carga ----------` na :108) — coincide com o hunk da
  auditoria `3c40893`, pois `from_file` está na mesma posição no tip e na base `f89b25b`.
- Substitui o corpo `with open(path, ...) as fh: return cls(json.load(fh))` por: leitura protegida
  (`try/except (FileNotFoundError, ValueError, OSError)` → `return cls({"players": {}})`) + guard de
  tipo (`return cls(data if isinstance(data, dict) else {"players": {}})`).

## 3. Comportamento
- **Entrada inválida (o alvo do F-9):** arquivo ausente, JSON corrompido, JSON de tipo errado
  (lista/str/número) → agregador de **store vazio** (`{"players": {}}`), **sem levantar**. Antes:
  `FileNotFoundError`/`ValueError` na carga, ou `AttributeError` em `aggregate()` (store não-dict).
- **Entrada válida:** arquivo dict bem-formado → `cls(data)` **IDÊNTICO** ao de hoje (mesmo store,
  mesma agregação). Nenhuma mudança de decisão/EV.
- `aggregate()` (tip :119) já usa `self.store.get("players") or {}`; a correção garante store sempre
  dict, fechando a borda.

## 4. Plano de testes (para a implementação — LISTADO, não adicionado aqui)
Espelha `TestF9FromFileRobustez` de `3c40893`:
1. `from_file` arquivo ausente → `players() == []`, sem exceção.
2. `from_file` JSON corrompido → `players() == []`, sem exceção.
3. `from_file` JSON tipo errado não-dict (lista) → `players() == []`, sem exceção.
4. Regressão: arquivo dict válido → store e agregação idênticos aos atuais.

## 5. Desvios
Nenhum. Correção é espelho literal da já auditada em `correcoes-sombra`, re-expressa contra o tip.
Sem tocar decisão, sem mudar comportamento em entrada válida, nada inventado. Patch NÃO aplicado.
