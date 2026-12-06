# NOTA DE RESOLUÇÃO — OP O-3 (Bust → grade, G-C3)

- **Data:** 2026-12-06 · **Branch:** `next/op-bust-grade` · **Base:** `5c43d7a`
- **Modo:** SÓ DOCS. Patch **não aplicado**; produção **byte-idêntica**. Implementação = ordem
  separada.

## O que foi desenhado
1. **`resolve_id`** (em `grade_runner.py`, patch): `match_grade_row` (PURA) + `make_grade_resolver`
   (fábrica). Casa a identidade que o bust JÁ produz — **sala**=`platform`/`room`('Suprema'),
   **torneio**=`tournament_id`→`name`(exato→substring), **dia**=`date` — com um item da grade e
   devolve o `id` INTERNO a finalizar. Fail-safe **club_grid**: >1 equivalente ⇒ AMBÍGUO ⇒ None
   (não finaliza, só loga); sem match ⇒ None.
2. **Plugagem** (em `suprema_agente._on_bust`, patch): monta `make_bust_finalizer` com esse
   `resolve_id` e o chama APÓS gravar o resultado, **atrás do MESMO gate do clique SAIR**
   (`control.execution_allowed()`). DRY/pausado grava resultado mas NÃO muta a grade.

## Provas (worktree limpo em `5c43d7a`)
- `git apply --check` plain → **OK**
- `git apply --check --cached` → **OK**
- `py_compile` pós-patch de `grade_runner.py` + `suprema_agente.py` (cópia temp, descartada) → **OK**

## Decisões / desvios
- **"horário" = `date` (dia), NÃO o `time` de início agendado.** A linha `*_results` não carrega
  o horário de início; carrega `date`/`ts`. Casar por `time` de início exigiria um critério que a
  identidade do bust não fornece (seria inventar) e um torneio busta horas após começar. O `date`
  é a coordenada temporal real e distingue ocorrências recorrentes por dia. **Interpretação
  declarada, não palpite.**
- **Critério de nome reusa `suprema_results.buyin_from_grade`** (igualdade + substring), que já é o
  precedente de casar a grade por nome — agora com o fail-safe de ambiguidade por cima.
- **`tournament_id` é tiebreaker forte, não âncora:** nas OCORRÊNCIAS recorrentes a grade nasce com
  `tournament_id` VAZIO (o id da Suprema muda a cada dia — `GradeStore.apply_templates`), então o
  nome é o discriminador que sustenta o caso comum.
- **Gate:** finalização = mutação de estado real ⇒ atrás de `execution_allowed()`, igual ao SAIR.
  Recorder permanece ungated (DRY também grava) — não é "finalizador", é registro do fato do bust.
- **Escopo:** só o fluxo **Suprema** (o vivo, com `bust_watch`). PPPoker (`on_bust(table_key,
  entry)`) é análogo, fora do G-C3.

## O que NÃO parei (nada bloqueou)
A identidade do bust FOI suficiente para casar **sem inventar critério** (reuso de nome+id+dia,
precedente `buyin_from_grade`); o chamador real (`suprema_agente._on_bust`) e o gate
(`control.execution_allowed()`, o mesmo do SAIR) estavam claros. Ambiguidade tratada como
fail-safe (não finaliza), não como palpite.

## Pendências p/ a ordem de implementação
- Aplicar o `.patch`; implementar os testes LISTADOS (SPEC §5).
- Validar ao vivo: nomes reais da Suprema vs. os cadastrados na grade (robustez do substring),
  `tournament_id` vazio nas ocorrências, e caminho PPPoker.
