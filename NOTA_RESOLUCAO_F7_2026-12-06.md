# NOTA DE RESOLUÇÃO — F-7 (diff de produção), módulo 2.5 `counter_hypotheses.py`

- **Data:** 2026-12-06
- **Base:** `51a67d3` (branch `next/fase2-f7-diff` @ worktree `wt-f7`; base já tem o **F-5 pousado** em produção via `c32ae5d` — **não alterado** aqui).
- **Entrega:** SÓ DOCS. `DIFF_FASE2_F7_COUNTER_HYPOTHESES_2026-12-06.patch` é entregável; **NÃO aplicado**. Produção byte-idêntica (blob `6f17c8a` == `51a67d3:counter_hypotheses.py`).
- **HOLD:** implementação (aplicar o diff + atualizar testes) só após aprovação do diff pela Camille + nova autorização do Eduardo.

---

## 1. Decisões aplicadas (spec §5 + D-F7-1/2/3/4/5)

- **Mecanismo (§5.2):** cena = **linha observada** do vilão na taxonomia do agregador
  (`observations[*].line` / `.position`, de `observer_showdowns.line_of`). A candidata só
  **diverge** da linha-base quando o **gatilho** (a linha explorada) está presente na cena;
  onde ausente, **coincidem**. `taxa = cenas_com_gatilho / cenas_aplicáveis`.
- **Confirmar = pré-condição E taxa>0.** Pré-condição = `hyp["status"] == "READY_FOR_SHADOW_TEST"`,
  que **já embute** o IC pessimista + gates de evidência/recência (`_gate`). `taxa > 0` é
  **estrito** (vem do plano de teste) — **nenhum limiar numérico novo**. Rótulo-texto do
  `_VULN_SPEC` **nunca** é critério (o `base != cand` tautológico foi removido).
- **D-F7-1 (cena):** `villain_intel.interpret()` × `observations` do agregador. O `observed`
  passado a `shadow_compare` é o agregado por-vilão do `ShowdownAggregator` (tem
  `observations` com `line`+`position`). **Sem schema novo.**
- **D-F7-2 (fonte):** só saídas gravadas do pipeline, offline. O agregador só vê **showdown**
  (`observer_showdowns` emite apenas cartas reveladas). Nenhum import/execução do caminho de
  decisão — isolamento de sombra **intocado**.
- **D-F7-3/5 (gatilho):** predicado de **subcadeia** sobre a linha (E lógico), `positions`
  restringe por `observations.position` (só WIDE_STEAL). **SEM** cruzamento `by_sizing` na v1.
  Encodado em `_SHADOW_TRIGGER` por `kind`:
  - **MEASURABLE** — `EXCESSIVE_CBET` (applies_when=`preflop:raises`+`flop:`; trigger=`flop:bets`).
  - **PARTIAL** — `CALLS_TOO_MUCH` (applies_when=`flop:`; trigger=`flop:calls`; limitação:
    agressor=PFR não derivável) e `WIDE_STEAL` (positions=CO/BTN/SB; trigger=`preflop:raises`;
    limitação: só steals em showdown, frequência de steal inmensurável). Veredito rotulado
    **PARCIAL** (`CONFIRMED_PARTIAL`), limitação + cobertura reportadas.
  - **UNVERIFIABLE** — `OVERFOLD_VS_CBET`, `OVERFOLD_VS_3BET` (fold não vai a showdown).
- **D-F7-4 (inmensurável):** `kind=UNVERIFIABLE` → `measure` seta **`UNVERIFIABLE_IN_SHADOW`**;
  `rate=None` (**indefinida, ≠ 0**); **nunca** CONFIRMED, **nunca** refutada; o `_set_status`
  grava no `history` (nunca omitida do relatório).

## 2. Pontos de inserção no diff (vs `51a67d3`)

1. **Módulo, após `_VULN_SPEC`:** novo dict `_SHADOW_TRIGGER` (+ comentário do desenho). Não
   toca `_VULN_SPEC` nem o comentário F-5 nem número algum.
2. **`shadow_compare(self, hyp, observed)`:** assinatura muda de `scenarios` → `observed`
   (agregado por-vilão). Corpo reescrito: itera `observations`, aplica `positions` +
   `applies_when` + `trigger`, devolve `kind`/`applicable`/`triggered`/`rate`/`scenes`
   (+`partial`/`limitation`/`coverage` quando PARTIAL; `reason` quando UNVERIFIABLE).
3. **`measure(self, hyp, comparison)`:** reescrito para pré-condição E `taxa>0`; estados
   `UNVERIFIABLE_IN_SHADOW`, `CONFIRMED`/`CONFIRMED_PARTIAL`, `REJECTED` (taxa 0 = divergência
   nula), `UNCONFIRMED_NO_SHADOW_SCENES` (pré-condição OK mas 0 cenas — ver §4).

**Único caller atual de `shadow_compare`/`measure`: `test_counter_hypotheses.py`** (produção
não os chama em nenhum pipeline). A mudança de assinatura **não quebra produção**; os testes
serão atualizados **na etapa de implementação (HOLD)**.

## 3. Provas

- `git apply --check` (simples): **OK**
- `git apply --cached --check`: **OK**
- `py_compile` do estado pós-patch (worktree, antes de reverter): **OK**
- Produção byte-idêntica após revert: blob `6f17c8a` == `51a67d3:counter_hypotheses.py`.
- **Parada:** **NÃO disparou** — nenhum limiar numérico novo; nenhum cruzamento da barreira de
  sombra (lê dado do agregador, não executa estratégia, não popula `sc["observed"]` via
  decisão). `test_isolamento` permanece válido (counter_hypotheses segue sem importar o
  caminho de decisão).

## 4. Pontos que a Camille precisa decidir (antes da implementação)

1. **`UNCONFIRMED_NO_SHADOW_SCENES`** (estado NOVO, minha proposta): vuln mensurável com
   pré-condição OK mas **0 cenas aplicáveis observadas** → `rate=None`. Proposto como estado
   **não-committal** (não refuta, aguarda observação), distinto do `UNVERIFIABLE_IN_SHADOW`
   (que é impossível em princípio). Ratificar nome/semântica, ou colapsar em outro estado.
2. **Contagem por amostra vs por chave `by_line`:** conto sobre `observations` (amostras, com
   `line`+`position`), não sobre chaves distintas de `by_line`. Isso pondera por ocorrência
   (mais fiel à "taxa"). Se a intenção for chaves distintas, ajustar.
3. **Padrões de `applies_when`/`trigger`:** são o rendering concreto do desenho (subcadeias da
   taxonomia `line_of`). Confirmar que casam a intenção (ex.: `flop:bets` como c-bet do PFR;
   `WIDE_STEAL` medido como "abriu de CO/BTN/SB em showdown").
4. **`criterion_text`/`_criterion_text` em `_build`** (não tocado neste diff) ainda descreve o
   critério antigo ("candidata difere da linha-base em cenário(s)"); é texto descritivo, sem
   efeito de comportamento — refrescar na implementação.
5. **`HypothesisBook`** (`by_status`/`expire`): os estados novos (`UNVERIFIABLE_IN_SHADOW`,
   `CONFIRMED_PARTIAL`, `UNCONFIRMED_NO_SHADOW_SCENES`) entram no `history`; revisar se
   `expire()`/`by_status()` devem tratá-los especialmente (ex.: não expirar INMENSURÁVEL).

## 5. Lista de testes (LISTAR — não implementar; vão na etapa HOLD)

Da spec §1.4 (reexpressos sob o mecanismo observado) + residuais:

- **T-F7-1 (divergência ZERO não confirma):** vuln mensurável, pré-condição OK, cenas
  observadas mas **gatilho ausente em todas** (`taxa == 0`) ⇒ `REJECTED` (divergência nula).
- **T-F7-2 (divergência > 0 confirma):** ≥1 cena com gatilho presente (`taxa > 0`) + pré-
  condição OK ⇒ `CONFIRMED`.
- **T-F7-3 (gate como pré-condição):** `status != READY_FOR_SHADOW_TEST` ⇒ `REJECTED`,
  qualquer que seja a taxa.
- **T-F7-4 (fora de contexto não entra no denominador):** amostra que não casa
  `positions`/`applies_when` **não** incrementa `applicable`.
- **T-F7-5 (isolamento preservado):** `assert_shadow_isolated` — `shadow_compare`/`measure`
  não importam/executam o caminho de decisão.
- **T-F7-6 (INMENSURÁVEL):** `OVERFOLD_VS_CBET`/`OVERFOLD_VS_3BET` ⇒ `UNVERIFIABLE_IN_SHADOW`,
  `rate is None` (**≠ 0**), **nunca** `CONFIRMED`, **nunca** refutada, presente no `history`.
- **T-F7-7 (PARCIAL):** `CALLS_TOO_MUCH`/`WIDE_STEAL` com `taxa > 0` ⇒ `CONFIRMED_PARTIAL`,
  com `limitation` e `coverage` no resultado e razão rotulada PARCIAL.
