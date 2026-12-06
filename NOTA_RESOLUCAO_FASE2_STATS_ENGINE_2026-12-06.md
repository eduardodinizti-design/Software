# Nota de Resolução — Fase 2 · Módulo 2.3 `villain_stats_engine.py`

- **Data:** 2026-12-06
- **Branch:** `next/fase2-correcao-stats-engine` · base `b3fb260`
- **Entrega:** SÓ DOCS (SPEC + `.patch` byte-exato + esta nota). **Patch NÃO aplicado** —
  produção byte-idêntica. Implementação = ordem separada, posterior.

## Achados cobertos

- **F-9 (borda de robustez, engine):** `model()` lia `p.post_aggr`/`p.post_call` por acesso
  direto; corrigido para passar pelo helper defensivo `_raw` (`_pa`/`_pc`). Entrada válida →
  comportamento IDÊNTICO; só trata a ausência do atributo (antes exceção, depois `0`). Resolvido.
- **F-11 (docstring ≠ código):** docstring de `players()` prometia união showdown+field; o código
  sempre devolveu só showdowns. Corrigido = **alinhar a docstring ao comportamento real**. A
  união field∪showdown fica **sinalizada como opção NÃO aplicada** (exige decisão de contrato).
  Resolvido no nível da documentação.

## Reconciliação base↔referência

- Arquivo-alvo em `b3fb260` é **byte-idêntico** à base da referência `f89b25b` (blob
  `fbb8501d3f3a8b4f3990ff3ec7a3baab37a73635`).
- O diff da implementação de referência (`git diff f89b25b 3c40893 -- villain_stats_engine.py`)
  mapeia 1:1 sobre `b3fb260`, sem reconciliação adicional. A linha `index fbb8501..c62fc27` do
  patch casa com o blob real de `b3fb260`.

## Provas

- `git apply --check` (PLAIN) vs `b3fb260`: **OK**
- `git apply --check --cached` vs `b3fb260`: **OK**
- `py_compile` do arquivo pós-patch (cópia TEMPORÁRIA, aplicada e descartada): **OK**
- Produção inalterada: blob de `villain_stats_engine.py` permanece `fbb8501` após todas as
  verificações.

## Decisões em aberto

- **Contrato da união field (F-11):** se/como unir as chaves `(nome, "NA")` do field às chaves
  `(jogador, plataforma)` dos showdowns em `players()`. Hoje: field indexado só por NOME, sem
  plataforma; chaves heterogêneas; **sem consumidores** da função. Decisão/ordem separada —
  não feita aqui.

## Escopo

Sem desvio: nenhum número mudado, nenhuma decisão/EV tocada, nenhum critério inventado, união
field não aplicada ao código. Stable intocável. Sem merge.
