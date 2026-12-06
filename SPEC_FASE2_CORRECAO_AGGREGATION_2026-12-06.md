# SPEC — Fase 2 / 2.1.1 aggregator · correção F-9 (`from_file` robusto a arquivo inválido)

**Data:** 2026-12-06 · **Módulo:** 2.1.1 `showdown_aggregator.py` (SOMBRA — zero decisão, zero EV).
**Base/tip:** `ba0aefdd8399175dd6e113c3c5e39f5fe3ec2b58` (branch `next/fase2-correcao-aggregation`).
**Patch:** `DIFF_FASE2_AGGREGATION_2026-12-06.patch` (NÃO aplicado — produção byte-idêntica ao tip).
**Natureza:** SÓ DOCS (spec + `.patch` + nota de resolução). Implementação é ordem SEPARADA.
**Autorização:** Eduardo 06/12 17:08 — fluxo formal por módulo (spec curta + patch byte-exato + nota).

---

## 1. Achado (F-9)

`ShowdownAggregator.from_file()` (tip `ba0aefd`, linhas 109–112) abre e desserializa sem qualquer
proteção:

```python
@classmethod
def from_file(cls, path: str) -> "ShowdownAggregator":
    with open(path, encoding="utf-8") as fh:
        return cls(json.load(fh))
```

- **Arquivo ausente** → `FileNotFoundError` propaga (construção do agregador aborta).
- **JSON corrompido** → `ValueError`/`json.JSONDecodeError` propaga.
- **JSON de TIPO ERRADO** (válido mas não-dict — `[...]`, `"x"`, número) → passa o `json.load` e é
  entregue como `store` ao `__init__`. `aggregate()` depois faz `self.store.get("players")`
  (`list`/`str`/`int` não têm `.get`) → `AttributeError` em uso.

Impacto: borda de robustez de carga. É SOMBRA (não alimenta decisão/EV), mas um arquivo de store
ausente ou corrompido no disco derruba a carga em vez de degradar para store vazio.

## 2. Correção

Blindar a carga do arquivo, sempre devolvendo um agregador com **store dict** (ponto de inserção:
mesmas linhas 109–112 do tip):

```python
@classmethod
def from_file(cls, path: str) -> "ShowdownAggregator":
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (FileNotFoundError, ValueError, OSError):
        return cls({"players": {}})
    return cls(data if isinstance(data, dict) else {"players": {}})
```

- Ausente / corrompido / I/O → `cls({"players": {}})` (store vazio).
- Tipo errado (não-dict) → `cls({"players": {}})` (store vazio).
- `aggregate()` já tolera store sem `"players"` / com `"players"` falsy (`self.store.get("players") or {}`,
  tip :119); com a correção o `store` é sempre dict, eliminando o `AttributeError`.

**Invariante preservado:** para um arquivo VÁLIDO (dict bem-formado), `from_file` devolve
`cls(data)` **idêntico** ao comportamento atual (mesmo store, mesma agregação). A mudança só altera
o caminho de **entrada inválida** (que hoje levanta; passa a devolver store vazio).

Diff byte-exato no patch. Stat: `showdown_aggregator.py` +9/−2. Re-expresso contra o tip `ba0aefd`
(from_file byte-idêntico ao da base `f89b25b` da auditoria `correcoes-sombra` `3c40893`; o hunk
`@@ -108,8 +108,15 @@` coincide com o da auditoria).

## 3. Plano de testes (LISTADO — a implementar na ordem separada, não aqui)

Classe `TestF9FromFileRobustez` (espelha a adicionada em `correcoes-sombra` `3c40893`), com `tmp`:

1. **`from_file` com arquivo AUSENTE** → não levanta; agregador de store vazio (`ag.players() == []`).
2. **`from_file` com JSON corrompido (`{ nao valido`)** → não levanta; store vazio (`players() == []`).
3. **`from_file` com JSON de tipo errado não-dict (`[1, 2, 3]`)** → não levanta; store vazio
   (`players() == []`); antes: store=list faria `aggregate()` quebrar.
4. **Regressão (entrada VÁLIDA → IDÊNTICO):** arquivo dict bem-formado produz o MESMO store e a
   MESMA agregação de hoje (byte-idêntico no comportamento).

## 4. Provas desta entrega (SÓ DOCS)

- `git apply --check DIFF_FASE2_AGGREGATION_2026-12-06.patch` → **OK (plain)** e **OK (--cached)**
  contra a árvore limpa em `ba0aefd`.
- `python -m py_compile` do resultado **pós-patch** (cópia temporária, descartada) → **OK**; o blob
  pós-imagem do patch (`d974c0f`) é exatamente `hash-object` dessa cópia corrigida.
- Patch em **LF puro** (0 linhas com CR), casa com os blobs LF do tip (`core.autocrlf=true`).
- `git diff ba0aefd -- showdown_aggregator.py` = **vazio** → produção byte-idêntica ao tip.
  Commit só de docs (`.patch` + spec + nota).

## 5. Escopo

Zero mudança de decisão; zero mudança de comportamento em entrada válida; nada inventado além do
espelho literal da correção já auditada em `correcoes-sombra`. Patch NÃO aplicado na árvore.
