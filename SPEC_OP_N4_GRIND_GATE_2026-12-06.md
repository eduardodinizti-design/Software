# SPEC — OP N4: gate PRÉ-REGISTRO `should_stop` no runner armado (opção **a**, escopo REDUZIDO)

**Data:** 2026-12-06
**Branch/worktree:** `next/op-n4-diff` @ base `5c43d7a` (`C:/NVT_NEXT/wt-op-n4`)
**Natureza:** SPEC + `.patch` byte-exato, **SÓ DOCS**. Produção **byte-idêntica** (patch **NÃO aplicado**).
**Ordem:** Eduardo (06/12, 19:06) — N4 = opção (a), escopo reduzido. Implementação **pré-autorizada** uma vez aprovado o diff pela Camille (fluxo do F-10).
**Base:** `MEMO_OP_N4_GRIND_PLANNER_2026-12-06.md` §4 (`13a1256`).

---

## 1. Objetivo (escopo REDUZIDO)

Ligar **SÓ** `GrindPlanner.should_stop` como **gate PRÉ-REGISTRO** no runner armado, nas vias
**normal** E **time-chip**. É um **FREIO EXTRA** (só acrescenta bloqueio; nunca solta nada):

- **Stop ⇒ o tick vira DRY** com o `reason` logado — **NÃO registra**.
- `execution_allowed()` **continua vencendo**: o gate só é avaliado quando o tick já passou pela
  pausa (`eff_armed`). Se `execution_allowed()` barrou, `eff_armed=False` e o gate **nem é avaliado**
  ("nem chega aqui").
- `spent_bb` vem de `RegistrationLedger.committed()` (confirmado + pendente).
- **Stop-loss = PENDÊNCIA EXPLÍCITA** (não há feed de `pnl_bb` cabeado) — ver §4.
- Nenhum limiar/valor novo inventado. Onde o gate exigiria fonte inexistente → **DORMANT** (§4).

**NÃO** faz parte deste escopo: reativar `due_to_register` (seleção fica no `grade_store.next_due`),
mexer na metade "orçamento" do `SessionConfig`/ledger no ponto de clique (já existe), ou injetar o
planner na produção (`iniciar_henrique`) — ver §4/§6.

---

## 2. Onde pluga (no código, lido — não suposto)

O "runner armado" é `grade_runner.tick_from_path` (tick puro armado) → chama as duas vias:
`run_timechip_tick` (ENTRAR>REGISTRAR antecipado) e, se nada tratou, `run_tick` (via normal).
O gate de clique hoje é `_gate_open(bot_control)` = `execution_allowed()`.

**Pontos de plugagem do patch (`DIFF_OP_N4_GRIND_GATE_2026-12-06.patch`):**

| # | Arquivo / símbolo | Mudança |
|---|---|---|
| 1 | `grade_runner._grind_should_stop` (NOVO helper) | Calcula a `reason` de `should_stop`: `spent_bb` de `ledger.committed()` (conf+pend), `pnl_bb=0.0` fixo (feed pendente). Sem `planner` → `None` (DORMANT). **Falha FECHADO** em erro (mesma filosofia do `_gate_open`). |
| 2 | `grade_runner.tick_from_path` | +kwargs `planner=None, ledger=None`. Após `eff_armed`: `grind_stop = _grind_should_stop(...) if eff_armed else None`. Repassa `grind_stop=` às DUAS vias. |
| 3 | `grade_runner.run_tick` | +kwarg `grind_stop=None`. Se truthy (e armado): loga `[GRIND-STOP]` e retorna `action='DRY'` com `grind_stop`/`reason` (NÃO chama o registrar). |
| 4 | `grade_runner.run_timechip_tick` | +kwarg `grind_stop=None`. Afeta **só a fase REGISTRAR antecipado** (DRY + `reason`). A fase **ENTRAR NÃO é afetada** — é execução de torneio JÁ inscrito, não compromete dinheiro novo. |
| 5 | `grade_runner.watch_grade` | +kwargs `planner=None, ledger=None` repassados a `tick_from_path` (plumbing do loop; DORMANT sem `planner`). |
| 6 | `grind_planner.should_stop` (docstring) | Nota N4 (freio extra, `pnl_bb=0.0` → stop-loss pendente, unidade `spent_bb`≡`daily_budget_bb`). |
| 7 | `grind_planner.due_to_register` (docstring) | Marcado **DEPRECATED** (superado por `grade_store.next_due`); mantido só p/ compat de testes. |

`hhmm_to_min` **preservado** (sem alteração; dependência viva de `grade_store`/`grade_do_dia`/`grade_runner`).

### 2.1 Ordenação dos gates (de fora p/ dentro, todos FECHAM, nenhum ABRE)

```
janela de operação  ->  execution_allowed() (pausa)  ->  [N4] should_stop (orçamento/stop-loss)
   OUT_OF_WINDOW            eff_armed=False (DRY)            grind_stop != None (DRY, só registro)
```

O N4 só pode transformar **ARMADO → DRY** no registro. Nunca o contrário. Pausa é instantânea e
sempre vence (checada antes). ENTRAR (time-chip) não é tocado pelo N4.

---

## 3. Semântica do gate

- **`planner is None`** (default de produção hoje) → `grind_stop=None` → **comportamento inalterado**
  (DORMANT; a produção é byte-idêntica e os testes atuais passam sem mudança).
- **`planner` injetado + `eff_armed`** → consulta `should_stop(spent_bb=committed, pnl_bb=0.0)`:
  - `(True, 'ORCAMENTO_DIARIO_ATINGIDO')` quando `spent_bb >= daily_budget_bb`.
  - `(True, 'STOP_LOSS_ATINGIDO')` **só** com `pnl_bb` real — **nunca por este caminho** (pnl=0.0; §4).
  - stop → via normal e fase REGISTRAR (time-chip) viram **DRY** com `reason` logado; ENTRAR segue.
- **Falha fechado:** erro em `committed()` ou `should_stop()` → `reason='GRIND_GATE_ERRO'` → DRY
  (precaução; só afeta um grind que OPTOU pelo gate).

### Unidade (sem conversão inventada)
`committed()` devolve Decimal no **custo do ledger** (moeda play-money do ambiente). O patch faz
`spent_bb = float(confirmado)+float(pendente)` e passa ao planner **sem converter**. É
responsabilidade do chamador construir o `GrindPlanner(daily_budget_bb=...)` na **mesma unidade**
do ledger. O "bb" no nome é rótulo; `should_stop` é comparação numérica pura.

---

## 4. PENDÊNCIAS / DORMANT (declaradas, não fingidas)

1. **STOP-LOSS = PENDÊNCIA EXPLÍCITA.** Não existe feed de `pnl_bb` (resultado realizado do dia)
   cabeado ao runner. O patch passa `pnl_bb=0.0` fixo, então o ramo `STOP_LOSS_ATINGIDO`
   **nunca dispara**. Isto é deliberado e honesto: **não se finge um freio armado**. Armar o
   stop-loss é ordem futura (cabear `session_summary`/`torneios*.jsonl` → `pnl_bb` do dia).

2. **Injeção na PRODUÇÃO = DORMANT.** `iniciar_henrique.start_runner*/watch_grade` **não** é
   alterado: nenhum `planner`/`ledger` é injetado. Motivos (nenhum valor inventado):
   - Não há fonte de `daily_budget_bb` na **unidade do ledger** cabeada ao loop (o `NVT_DAILY_BUDGET`
     é consumido pelo `params_provider`→`registrar_armado` no ponto de clique, não pelo planner).
   - Não há instância de `RegistrationLedger` passada ao `watch_grade` hoje.
   - Sem feed de pnl (pendência 1).
   O **mecanismo** fica wired e testável; **armá-lo na produção** (injetar planner+ledger numa
   unidade consistente) é ordem futura, separada.

3. **Orçamento já coberto no ponto de clique.** `SessionConfig.evaluate_card` + `ledger` já barram
   `DAILY_BUDGET_EXCEEDED`/capacidade atomicamente no clique. O valor incremental do N4 é o
   **freio pré-registro por resultado (stop-loss)** — que fica pendente do feed. A metade orçamento
   do `should_stop` entra como **segunda-rede** quando/se o planner for injetado.

---

## 5. Plano de testes (LISTADO; a escrever na implementação pós-aprovação)

Todos PUROS/injetados (sem clique): `planner=GrindPlanner(...)`, `ledger` fake/`:memory:`,
`registrar` espião, `now`/`tables` injetados.

1. **stop ⇒ DRY (via normal):** `daily_budget_bb` baixo + ledger `committed` acima → `tick_from_path`
   (armado, planner, ledger) ⇒ `action=='DRY'`, `grind_stop=='ORCAMENTO_DIARIO_ATINGIDO'`,
   registrar **não** chamado, nada marcado.
2. **stop ⇒ DRY (time-chip REGISTRAR):** alvo em `next_register_due` + grind_stop ⇒ `action=='DRY'`,
   `phase=='register'`, `reason` presente, registrar não chamado.
3. **ENTRAR NÃO é bloqueado:** alvo em `next_enter_due` + grind_stop setado ⇒ fase `enter` segue
   **ARMED** (torneio já inscrito; não compromete dinheiro novo).
4. **execution_allowed vence / não burla:** `bot_control` pausado ⇒ `eff_armed=False` ⇒
   `should_stop` **não** é chamado (spy no planner) e o tick é DRY pela pausa (comportamento atual).
5. **`spent_bb` vem do ledger:** cruza a fronteira exatamente quando `committed()` (conf+pend) passa
   `daily_budget_bb` (teste de borda `>=`).
6. **DORMANT (planner=None):** comportamento byte-idêntico ao atual; `should_stop` não é chamado
   (os 67 testes atuais de grade_runner/timechip/planner/grade_do_dia já cobrem a regressão).
7. **stop-loss PENDENTE:** mesmo com `stop_loss_bb` setado, `pnl_bb=0.0` ⇒ **nunca** dispara
   `STOP_LOSS_ATINGIDO` por este caminho (documenta a pendência).
8. **falha FECHADO:** `ledger.committed()` levanta ⇒ gate devolve `GRIND_GATE_ERRO` ⇒ DRY.

---

## 6. Provas (desta entrega SÓ-DOCS)

- `git apply --check DIFF_OP_N4_GRIND_GATE_2026-12-06.patch` → **OK** (plain).
- `git apply --check --cached ...` → **OK**.
- Pós-patch (cópia TEMP de `5c43d7a` + patch): `py_compile` de `grade_runner.py` e
  `grind_planner.py` → **OK**. TEMP descartada.
- Produção intocada: `git diff 5c43d7a -- grade_runner.py grind_planner.py` → **0 linhas**.
- Regressão (sanidade, com o patch aplicado na árvore antes de reverter): `pytest` de
  `test_grade_runner / test_grade_runner_timechip / test_grind_planner / test_grade_do_dia`
  → **67 passed**.

Commit desta entrega = **SÓ DOCS** (spec + patch + nota). O patch **não é aplicado** à produção.
