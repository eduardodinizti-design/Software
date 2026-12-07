# SPEC R-2 — União do `showdown_aggregator.py` (F-9 ⊕ 2.6)

**Data:** 2026-12-06
**Fluxo:** F-10 (spec+diff → Camille → impl). **SÓ DOCS** — o diff acompanha como `.patch` e **NÃO é aplicado** nesta branch.
**Worktree:** `C:/NVT_NEXT/wt-r2-aggr` · branch `next/fase2-aggregator-union-diff`
**Base:** tip de `next/fase2-correcao-aggregation-impl` (`b470ca8`), `showdown_aggregator.py` = blob **`d974c0f`** (aggregator F-9).
**Alvo ÚNICO:** `showdown_aggregator.py`. **Produção byte-idêntica** (só docs + `.patch` nesta branch).

---

## 1. Problema (do diagnóstico R-2 `a9073f6`)

As 4 falhas residuais de `test_pipeline_2x_validation.py` têm causa-raiz única: o aggregator canônico `d974c0f` tem a robustez **F-9 em `from_file()`** mas **perdeu** as melhorias da linha **2.6 em `aggregate()`** (campo `"ts"` nas observations + guardas `isinstance`) que a versão `ef6c96a` (validation-2x) tinha. As duas mudanças vivem em **métodos diferentes** ⇒ união limpa.

## 2. Decisão (ratificada)

**O MÓDULO cede** (ganha os dois lados); `pipeline_validator.py` **NÃO muda**. O contrato 2.6 de `ts`/robustez é legítimo e permanece; o aggregator passa a satisfazê-lo **sem abrir mão do F-9**.

## 3. Mudança (reaplicação LITERAL de `ef6c96a` em `aggregate()`)

Nenhum valor/limiar inventado — é exatamente o que `ef6c96a` já tinha em `aggregate()`. `from_file()` F-9 permanece **intacto** (byte-exato de `d974c0f`).

**A. Guardas de iteração (robustez 2.6):**
```
-        for player, rec in sorted((self.store.get("players") or {}).items()):
-            for s in rec.get("samples") or []:
+        players = self.store.get("players")
+        for player, rec in sorted((players if isinstance(players, dict) else {}).items()):
+            samples = rec.get("samples") if isinstance(rec, dict) else None
+            for s in (samples if isinstance(samples, list) else []):
+                if not isinstance(s, dict):
+                    continue  # robustez: store corrompido não derruba a agregação (2.6)
```

**B. Campo `ts` nas observations (contrato 2.6 — alimenta V1 timestamps / V5 stale):**
```
-                    "board": s.get("board"), "actions": s.get("actions"),
+                    "board": s.get("board"), "actions": s.get("actions"), "ts": s.get("ts"),
```

**C. Guarda de `actions`/`act` (robustez 2.6 — alimenta V8 corrupção):**
```
-                for act in s.get("actions") or []:
-                    if act.get("action") in ("bets", "raises", "all-in"):
+                acts = s.get("actions")
+                for act in (acts if isinstance(acts, list) else []):
+                    if isinstance(act, dict) and act.get("action") in ("bets", "raises", "all-in"):
```

**NÃO tocado:** `from_file()` (F-9) — mantém `try/except (FileNotFoundError, ValueError, OSError)` → `cls({"players": {}})` + `isinstance(data, dict)`.

## 4. Mapa falha → cura (do diagnóstico)
| Falha residual | Sub-check | Curada por |
|----------------|-----------|------------|
| V1_integridade | `timestamps` | B (`ts` nas observations) |
| V5_conflito_ausente_stale | `stale` | B (cascata do `ts` → validade STALE) |
| V8_falhas | `corrupcao` (`'str'.get`) | A + C (guardas `isinstance`) |
| veredito | agregado | A+B+C (fecha sozinho) |

## 5. Provas (em scratch descartável; worktree permaneceu limpo, `git diff *.py`=0)
- **`git apply --check` (plain):** OK · **`git apply --check --cached`:** OK — sobre `d974c0f` (base `b470ca8`).
- **py_compile** da cópia TEMP pós-patch: OK · blob resultante = **`7fb9d56`**.
- **Critério de aceite (set reconciliado: observer `13f5c00` + aggregator UNIFICADO `7fb9d56` + stats `c62fc27` + intel `b3c09b9` + counter_hypotheses `b4ec8a5` + pipeline_validator `e9a9b23`):**
  - `test_pipeline_2x_validation.py` → **11 passed**
  - `test_showdown_aggregator.py` (teste F-9) → **16 passed**
- Confirmado: `pipeline_validator.py` permaneceu `e9a9b23` (não mudou nesta spec).

## 6. Aplicação (passo seguinte, FORA desta branch)
Impl: aplicar `DIFF_R2_AGGREGATOR_UNIAO_2026-12-06.patch` byte-exato sobre `d974c0f` → blob `7fb9d56`. Fecha os 3 pontos de falha do pipeline 2.6 preservando o F-9.

> Pendência à parte: observer F-9 ⊕ schema 11-chaves (R-1 separado, já em curso) — fora do escopo deste spec.
