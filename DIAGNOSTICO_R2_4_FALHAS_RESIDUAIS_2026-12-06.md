# DIAGNÓSTICO R-2 — As 4 falhas residuais de `test_pipeline_2x_validation.py`

**Data:** 2026-12-06
**Ordem:** F2-1 / R-2, passo 1 (diagnóstico de causa). **SÓ DOCS** — nenhum patch escrito/aplicado aqui.
**Worktree:** `C:/NVT_NEXT/wt-r2-diag` · branch `next/fase2-residuais-diagnostico` @ `5c43d7a`
**Produção byte-idêntica** (apenas este `.md`).

---

## 0. TL;DR (achado dominante)

As **4 falhas residuais colapsam em UMA única causa-raiz mecânica**: o **aggregator canônico `d974c0f`** (`next/fase2-correcao-aggregation-impl`, correção F-9) contém a robustez F-9 em `from_file()` **mas não contém** as melhorias da linha 2.6 em `aggregate()` (campo `"ts"` nas observations + guardas `isinstance`) que a versão `ef6c96a` do `validation-2x` tinha. O pipeline 2.6 (`pipeline_validator.py` + `test_pipeline_2x_validation.py`) **depende dessas melhorias de `aggregate()`**.

As duas mudanças estão em **métodos diferentes** (`from_file()` vs `aggregate()`) ⇒ **união limpa**. A reconciliação é **MECÂNICA** (o módulo cede: aggregator ganha os dois lados), **análoga ao V5 já aprovado**. **Nenhuma das 4 exige decisão de design do Eduardo.**

**Prova:** aggregator unificado (`aggregate()` da 2.6 + `from_file()` F-9) → `test_pipeline_2x_validation.py` **11 passed** E `test_showdown_aggregator.py` (teste F-9) **16 passed**.

---

## 1. Conjunto reconciliado usado (reprodução)

Blobs (todos conferidos byte-a-byte):
- observer_showdowns.py = `13f5c00` (11 chaves — resolve os 11 setup-errors)
- showdown_aggregator.py = `d974c0f` (canônico / F-9)
- villain_profile.py = `3c43b91`
- villain_stats_engine.py = `c62fc27`
- villain_intel.py = `b3c09b9`
- counter_hypotheses.py = `b4ec8a5` (F-7)
- pipeline_validator.py = `e9a9b23` (`39e887f` + patch V5 `df8b9d4`)
- test = `test_pipeline_2x_validation.py` de `c33a25d`

Resultado: **4 failed, 7 passed** · `verdict: NOT_VALIDATED`.

Falhas (nome · linha · asserção):
| Teste | Linha | Asserção |
|-------|-------|----------|
| `test_v1_integridade` | 80 | `_check("V1_integridade")["status"]` = `FAIL` ≠ `PASS` |
| `test_v5_conflito_ausente_stale` | 96 | `_check("V5_...")["status"]` = `FAIL` ≠ `PASS` |
| `test_v8_falhas` | 107 | `c["status"]` = `FAIL` ≠ `PASS` |
| `test_veredito_sem_falhas_criticas` | 114 | `report["failures"] != []` (agregado das 3 acima) |

Sub-checks que realmente falham (detail dicts):
- **V1** `{'identity': True, 'opportunities': True, 'timestamps': False, 'showdowns': True}` → falha = **`timestamps`**
- **V5** `{'conflito': True, 'stale': False, 'contexto_incompativel': True}` → falha = **`stale`** (note: `contexto_incompativel: True` = a semântica F-7/V5 ratificada pelo Eduardo **já funciona**)
- **V8** `{'corrupcao': False, 'corrupcao_erro': "AttributeError(\"'str' object has no attribute 'get'\")", ...}` → falha = **`corrupcao`**
- **veredito** = agregação de V1+V5+V8

---

## 2. As 4 causas (uma linha cada)

1. **V1 `timestamps:False`** — o aggregator `d974c0f` **não grava `"ts"`** nas `observations` (`aggregate()`); o V1 cruza o `max(ts)` dos samples do observer com o `ts` propagado pelo modelo e, sem ele, o check de timestamp dá FAIL. *(A versão 2.6 `ef6c96a` adiciona `"ts": s.get("ts")` em `aggregate()`.)*
2. **V5 `stale:False`** — a detecção de **STALE** (validade do perfil) depende dos timestamps que fluem pelas `observations`; com o `"ts"` ausente (mesma lacuna do aggregator), `sp.validity`/`model.validity` não chegam a `"STALE"` ⇒ `stale_ok=False`. *(Mesma raiz da V1.)*
3. **V8 `corrupcao` → `AttributeError: 'str' object has no attribute 'get'`** — o `aggregate()` de `d974c0f` **não tem as guardas `isinstance`** da 2.6; um store corrompido (sample = `str`) chama `s.get(...)` e levanta, em vez de ser tolerado. *(A 2.6 `ef6c96a` tem `if not isinstance(s, dict): continue` e checagens análogas.)*
4. **veredito `NOT_VALIDATED`** — **consequência** das 3 acima; não é falha independente.

**Todas as 3 raízes (V1, V5, V8) = o MESMO arquivo: `showdown_aggregator.py`.**

---

## 3. Evidência (A/B isolado do aggregator)

| aggregator | `test_pipeline_2x_validation.py` | `test_showdown_aggregator.py` (F-9) |
|------------|----------------------------------|-------------------------------------|
| `d974c0f` (canônico / F-9) | **3 failed** (V1,V5,V8) | passa F-9 |
| `ef6c96a` (validation-2x / 2.6) | **11 passed** | **3 failed** (perde F-9 `from_file`) |
| **unificado** (2.6 `aggregate` + F-9 `from_file`) | **11 passed** | **16 passed** |

Ou seja: cada versão tem **metade** da verdade. `d974c0f` tem F-9 em `from_file()`; `ef6c96a` tem a 2.6 em `aggregate()`. **Nenhuma sozinha fecha as duas suítes.**

### Por que a união é limpa (métodos disjuntos)
Diff `b470ca8`(F-9) → `c33a25d`(2.6) em `showdown_aggregator.py`:
- **`from_file()`** (~linha 110): robustez F-9 presente só em `b470ca8` (`try/except` + `isinstance(data, dict)` → store vazio).
- **`aggregate()`** (~linha 115): melhorias 2.6 presentes só em `c33a25d` (`"ts": s.get("ts")` nas observations + guardas `isinstance(s/rec/acts, ...)`).

São **dois métodos distintos**; a reconciliação é "manter F-9 em `from_file()` **e** manter 2.6 em `aggregate()`". Verificado: produz pipeline 11-verde **e** F-9 16-verde.

---

## 4. Classificação

| Falha | Raiz | Classe |
|-------|------|--------|
| V1 `timestamps` | aggregator sem `"ts"` em `aggregate()` | **MECÂNICA** (módulo cede; união com a 2.6) |
| V5 `stale` | mesma lacuna de `"ts"` (cascata p/ validade) | **MECÂNICA** (resolvida junto com V1) |
| V8 `corrupcao` | aggregator sem guardas `isinstance` em `aggregate()` | **MECÂNICA** (módulo cede; união com a 2.6) |
| veredito | agregação das acima | **MECÂNICA** (fecha sozinha) |

**Decisão de design do Eduardo necessária: NENHUMA.** As 4 são mecânicas e se resolvem num **único ponto de reconciliação** (`showdown_aggregator.py`), análogo ao V5.

---

## 5. Recomendação de reconciliação por ponto (alimenta o spec+diff do próximo passo)

**Um único spec+diff**, alvo **`showdown_aggregator.py`**:
- **Base:** `d974c0f` (canônico F-9 — mantém a robustez F-9 de `from_file()` que o `test_showdown_aggregator.py` cobre).
- **Reaplicar sobre ele** as melhorias 2.6 de `aggregate()` (de `ef6c96a`): (a) `"ts": s.get("ts")` nas `observations`; (b) guardas `isinstance` (`players`, `rec`, `samples`, `s`, `acts`, `act`).
- **Lado que cede:** o **MÓDULO** (`showdown_aggregator.py`) ganha os dois conjuntos; `pipeline_validator.py` NÃO muda (o contrato 2.6 de ts/robustez é legítimo). Mesma filosofia do V5, invertida no arquivo.
- **Critério de aceite:** `test_pipeline_2x_validation.py` **11 passed** E `test_showdown_aggregator.py` **16 passed** (ambos verificados nesta diagnose com o aggregator unificado).

**Observação importante sobre o observer:** este diagnóstico assume o observer de 11 chaves (`13f5c00`), que elimina os 11 setup-errors mas **não** carrega o fix F-9 do observer (`f593514`). O F-9 do observer é um **ponto de reconciliação SEPARADO** (observer F-9 ⊕ schema 2.6), fora do escopo destas 4 falhas — permanece pendente de spec+diff próprio, exatamente como no meu STOP anterior.

---

## 6. Resumo para o próximo passo (spec+diff)
- **1 ponto** para estas 4 falhas: unificar `showdown_aggregator.py` (F-9 `from_file` + 2.6 `aggregate`). Mecânico.
- **1 ponto já resolvido:** V5 `shadow_compare` (patch `df8b9d4`, aprovado).
- **1 ponto ainda aberto (fora destas 4):** observer F-9 ⊕ schema 2.6.

*Fim do diagnóstico. Sem patch, sem invenção — causas provadas empiricamente por A/B.*
