# NOTA — resolução R-2 união do aggregator

- **Alvo único:** `showdown_aggregator.py`. Base `d974c0f` (F-9). Resultado `7fb9d56` (F-9 ⊕ 2.6).
- **Lado que cede:** o MÓDULO. `pipeline_validator.py` **não muda** (continua `e9a9b23`).
- **Sem invenção:** o bloco de `aggregate()` reaplicado é **byte-idêntico** ao de `ef6c96a` (validation-2x); `from_file()` F-9 fica intacto. Métodos disjuntos → união limpa.
- **Provas:** `git apply --check` plain+cached OK sobre `d974c0f`; py_compile pós-patch OK; set reconciliado → `test_pipeline_2x_validation.py` **11 passed** e `test_showdown_aggregator.py` **16 passed**.
- **Diff:** `DIFF_R2_AGGREGATOR_UNIAO_2026-12-06.patch` (byte-exato vs `d974c0f`, 2 hunks @123/@135, **NÃO aplicado** nesta branch docs-only).
- **Fora do escopo:** observer F-9 ⊕ 11-chaves (R-1 à parte).
