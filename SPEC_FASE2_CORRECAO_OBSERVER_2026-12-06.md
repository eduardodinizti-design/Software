# SPEC — Fase 2 / 2.1 observer · correção F-9 (`load()` robusto a JSON inválido)

**Data:** 2026-12-06 · **Módulo:** 2.1 `observer_showdowns.py` (SOMBRA — zero decisão, zero EV).
**Base/tip:** `9e7759590d2498a6c891e8f82495fbdff4509abd` (branch `next/fase2-correcao-observer`).
**Patch:** `DIFF_FASE2_OBSERVER_2026-12-06.patch` (NÃO aplicado — produção byte-idêntica ao tip).
**Natureza:** SÓ DOCS (spec + `.patch` + nota de resolução). Implementação é ordem SEPARADA.
**Autorização:** Eduardo 06/12 17:08 — fluxo formal por módulo (spec curta + patch byte-exato + nota).

---

## 1. Achado (F-9)

`ShowdownObserver.load()` (tip `9e77595`, linhas 100–108) protege apenas contra **arquivo ausente**
e **JSON sintaticamente corrompido** (`except (FileNotFoundError, ValueError)`), mas **não** contra
JSON **sintaticamente válido de TIPO ERRADO** (não-dict — lista, string, número):

```python
with open(self.store_path, encoding="utf-8") as fh:
    data = json.load(fh)
self.players = data.get("players", {})      # <- quebra se data for list/str/int
```

- Um store contendo `[...]`, `"x"` ou `5` **passa** o `json.load` sem `ValueError`.
- A linha seguinte chama `data.get(...)` → `AttributeError` (list/str/int não têm `.get`).
- `AttributeError` **não** é capturado por `except (FileNotFoundError, ValueError)` → a **construção
  do observador aborta** (o `load()` é chamado no `__init__`).
- Bônus relacionado: mesmo com `data` dict, um `"players"` não-dict ou contadores não-numéricos
  (`"hands_observed": "x"`) propagariam tipo errado / `ValueError` tardio.

Impacto: borda de robustez de carga. É SOMBRA (não alimenta decisão/EV), mas um store corrompido
no disco derruba a instanciação em vez de degradar para vazio.

## 2. Correção

Reestruturar `load()` para separar **leitura do arquivo** de **interpretação do conteúdo** e
blindar cada etapa (ponto de inserção: mesmas linhas 100–108 do tip):

- `except (FileNotFoundError, ValueError, OSError)` na leitura → `self.players = {}` + `return`
  (acrescenta `OSError` p/ falhas de I/O além de ausência/corrupção).
- Guard de tipo: `if not isinstance(data, dict): self.players = {}; return`.
- `players` só é adotado se for dict: `self.players = players if isinstance(players, dict) else {}`.
- Contadores em `try/except (TypeError, ValueError)` com `or 0` → 0 em valor inválido, sem quebrar.

**Invariante preservado:** para um store VÁLIDO (dict bem-formado), o resultado é **idêntico** ao
comportamento atual (mesmos `players`, `hands_observed`, `hands_observed_without_hero`). A mudança
só altera o caminho de **entrada inválida** (que hoje quebra; passa a devolver vazio).

Diff byte-exato no patch. Stat: `observer_showdowns.py` +18/−6. Re-expresso contra o tip `9e77595`
(mesmo conteúdo do `load()` que a base `f89b25b` da auditoria `correcoes-sombra` `3c40893`; apenas
os números de linha do hunk diferem: `@@ -98,14 +98,26 @@` aqui vs `@@ -163,14 +163,26 @@` lá).

## 3. Plano de testes (LISTADO — a implementar na ordem separada, não aqui)

Classe `TestF9LoadRobustez` (espelha a adicionada em `correcoes-sombra` `3c40893`), com store em `tmp`:

1. **`load()` com JSON lista (`[1, 2, 3]`)** → não levanta; `observer.players == {}`.
2. **`load()` com JSON string (`"apenas uma string"`)** → não levanta; `observer.players == {}`.
3. **`load()` com JSON corrompido (`{ nao json valido`)** → não levanta; `observer.players == {}`.
4. **`load()` com `players` não-dict + contador inválido**
   (`{"players": [1,2], "hands_observed": "x"}`) → `players == {}` **e** `hands_observed == 0`
   (nenhum dos dois quebra a construção).
5. **Regressão (entrada VÁLIDA → IDÊNTICO):** store dict bem-formado carrega `players`/contadores
   exatamente como hoje (byte-idêntico no comportamento).

## 4. Provas desta entrega (SÓ DOCS)

- `git apply --check DIFF_FASE2_OBSERVER_2026-12-06.patch` → **OK (plain)** e **OK (--cached)**
  contra a árvore limpa em `9e77595`.
- `python -m py_compile` do resultado **pós-patch** (cópia temporária, descartada) → **OK**; o
  resultado aplicado é byte-idêntico à cópia corrigida usada para gerar o patch.
- Patch em **LF puro** (0 linhas com CR), casa com os blobs LF do tip (`core.autocrlf=true` no
  working tree).
- `git diff 9e77595 -- observer_showdowns.py` = **vazio** → produção byte-idêntica ao tip.
  Commit só de docs (`.patch` + spec + nota).

## 5. Escopo

Zero mudança de decisão; zero mudança de comportamento em entrada válida; nada inventado além do
espelho literal da correção já auditada em `correcoes-sombra`. Patch NÃO aplicado na árvore.
