# Nota de resolução — Fase 2, módulo 2.4 `villain_intel.py` (2026-12-06)

**Branch:** `next/fase2-correcao-villain-intel` @ tip `63732a8`
**Entregáveis:** SÓ DOCS (SPEC + patch byte-exato + esta nota). Patch **NÃO aplicado** à produção.

## Reconciliação da base
- Implementação de referência: `fase2/correcoes-sombra` `3c40893`, a partir de `f89b25b`.
- Diff de referência: `git diff f89b25b 3c40893 -- villain_intel.py`.
- Blob de `villain_intel.py` em `63732a8` (tip desta branch) = `79402565…`, **byte-idêntico** ao
  de `f89b25b` (`79402565…`). A mudança mapeia sem reconciliação; o patch é byte-exato vs `63732a8`.

## Achados cobertos
- **F-6** — `player_type` sem gate de ≥20 ações pós-flop → passa a reusar `_MIN_POSTFLOP_ACTIONS=20`
  (constante dando nome ao `20` já existente na guarda de `aggression`); abaixo do piso vira
  HIPOTESE (sem `_mk_tag`/EVIDENCIA); acima do piso, idêntico.
- **F-5 (lado 2.4)** — comentário documentando `_CBET_EXCESSIVE=0.70` como limiar de DETECÇÃO
  (ponto) e sua distinção do alvo de ROBUSTEZ `0.65` da 2.5. Nenhum número muda. Alinhamento = F-4
  (decisão do Eduardo), fora de escopo.

## Provas
- `git apply --check DIFF_FASE2_VILLAIN_INTEL_2026-12-06.patch` (PLAIN) contra `63732a8`: **OK**.
- `git apply --check --cached …` contra `63732a8`: **OK**.
- `python -m py_compile villain_intel.py` após aplicar o patch em cópia TEMPORÁRIA (descartada):
  **OK**.
- Árvore de produção inalterada: `git status` de `villain_intel.py` vazio; blob segue `79402565…`.

## Escopo / limites
- Nenhum limiar ou número alterado; caminho de decisão não tocado (módulo é sombra).
- Stable (`C:/Meus Projetos/Aplicativos/_repo_software`) intocável. Sem merge.
- Implementação do patch é ordem SEPARADA, posterior.

## Em aberto
- F-4: alinhamento `0.70` (2.4) ↔ `0.65` (2.5) aguarda decisão do Eduardo.
