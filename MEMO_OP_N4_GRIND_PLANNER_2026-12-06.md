# MEMORANDO DE DECISÃO — N4: destino do `grind_planner`

**Data:** 2026-12-06
**Branch/worktree:** `next/op-grade-unica` @ `5c43d7a`
**Natureza:** MEMORANDO (sem diff). **Nenhuma alteração ao `grind_planner` nesta ordem.** A decisão é do **Eduardo**.
**Opções em pauta:** (a) **ligar** o `should_stop` (orçamento/stop-loss) ao runner armado como **gate de registro**; ou (b) **aposentar** o módulo como superado pelos controles do `SessionConfig`/ledger.

---

## 1. O que o `grind_planner` realmente faz (lido no código, não suposto)

`grind_planner.py` (89 linhas, PURO, sem I/O). Expõe:

- `hhmm_to_min(s)` — utilitário "HH:MM"→minutos. **Reusado de verdade** por `grade_store`, `grade_do_dia`, `grade_runner` (só esta função).
- `GrindPlanner.should_stop(spent_bb, pnl_bb)` → `(stop, reason)`:
  - `ORCAMENTO_DIARIO_ATINGIDO` quando `spent_bb >= daily_budget_bb`.
  - `STOP_LOSS_ATINGIDO` quando `pnl_bb <= -stop_loss_bb` (**perda acumulada**).
- `GrindPlanner.due_to_register(now_min, grade, ...)` → escolhe torneios a registrar agora respeitando janela de registro (sem late-reg), `max_simultaneous`, `max_per_day`, orçamento/stop-loss.

### 1.1 Fato crítico de cabeamento

Por busca no repo, **`GrindPlanner` / `should_stop` / `due_to_register` NÃO são chamados por NENHUM módulo de produção** — só por testes (`test_grind_planner.py`, `test_grade_do_dia.py`). O caminho vivo da grade é outro:

- O **runner armado** (`grade_runner.run_tick`/`tick_from_path`) decide o alvo por **`grade_store.next_due`** (estado por tempo: PROXIMO/INICIANDO), **não** por `grind_planner`.
- O gate de clique do runner é o `BotControl.execution_allowed()` (pausa/RUNNING), **não** um gate de orçamento/stop-loss.
- Os limites financeiros/de vaga no caminho vivo moram em `SessionConfig` + `RegistrationLedger`, acionados **no clique** por `registrar_armado.py`.

Ou seja: hoje o runner **não tem circuit-breaker por perda acumulada (stop-loss)**. Ninguém o tem.

---

## 2. O que `SessionConfig` + ledger já fazem (o suposto "substituto")

`session_config.SessionConfig` + `evaluate_card` (usados por `registrar_armado.py`, que É o caminho de clique real) barram por cartão, ANTES de qualquer clique:

- `DAILY_BUDGET_EXCEEDED` (orçamento diário: `committed_cost() + buyin > daily_budget`).
- `MAX_SIMULTANEOUS_REACHED`, `DAILY_TOURNAMENT_LIMIT_REACHED`.
- `PAST_REGISTRATION_CUTOFF` (horário de corte), `BUYIN_ABOVE_CAP`, banca mínima por formato, modalidade, preset, etc.
- Campo financeiro em branco = **BLOQUEADO** (nunca zero) — mesma filosofia preventiva.

`registration_ledger.RegistrationLedger` (SQLite atômico, persistente) garante:

- Orçamento disponível (`available_budget = budget − confirmado − pendente`).
- Limite de vagas **atômico** (`max_active`, `BEGIN IMMEDIATE` + índice único) — anti-corrida entre processos.
- Dedup por identidade; estados de reserva (§5/§6/§9 da spec de inscrição).

### 2.1 Sobreposição e LACUNA

| Controle | `grind_planner.should_stop/due_to_register` | `SessionConfig`+ledger (caminho vivo) |
|---|---|---|
| Orçamento diário | sim (`daily_budget_bb`) | **sim** (duplicado, e melhor: atômico, persistente) |
| Vagas / simultâneos | sim | **sim** (atômico no ledger) |
| Máx. por dia | sim | sim (`max_tournaments_day`) |
| Janela de registro / sem late-reg | sim (`due_to_register`) | parcial (`registration_cutoff`) + `grade_store.next_due` cobre o "quando" |
| Seleção do alvo | sim (`due_to_register`) | **superado** por `grade_store.next_due` (o runner já usa) |
| **Stop-loss por PERDA acumulada (pnl)** | **SIM — único no repo** | **NÃO existe em lugar nenhum** |

Confirmação: `grep stop_loss\|pnl_bb` em produção retorna **somente** `grind_planner.py`.

---

## 3. Análise das opções

### Opção (b) — aposentar o `grind_planner`

- **A favor:** `due_to_register` está de fato superado por `grade_store.next_due`; a metade "orçamento/vagas/máx-dia" do `should_stop` é redundante com `SessionConfig`+ledger, que são superiores (atômicos, persistentes, no ponto de clique). O módulo é código morto em produção (só testes).
- **Contra (decisivo):** aposentar hoje **apaga silenciosamente a ÚNICA noção de stop-loss por perda acumulada do projeto**. Nada em `SessionConfig`/ledger para de registrar porque o dia está perdendo X BdB — eles só olham gasto e vagas, não resultado (pnl). Isso contraria a "proteção de lucro"/metodologia preventiva da casa. Seria preciso antes confirmar que o stop-loss não é desejado — e a memória do projeto sugere o oposto (toggles de proteção de lucro).
- `hhmm_to_min` teria de ser preservado de qualquer forma (3 módulos dependem dele) — então "aposentar" nunca é deletar o arquivo todo; no mínimo é extrair o utilitário.

### Opção (a) — ligar `should_stop` ao runner armado como gate de registro

- **A favor:** fecha a lacuna real (stop-loss) com código que já existe e é testado; é **conservador** (acrescenta um freio, nunca solta um); alinhado à "proteção de lucro" e à metodologia preventiva (na dúvida, NÃO registra).
- **Escopo correto se adotada:** ligar **apenas a função `should_stop` como gate PRÉ-registro** no runner (antes de `next_due`/dispatch), e **não** reativar `due_to_register` (a seleção continua no `grade_store`). A metade "orçamento" de `should_stop` pode ser mantida como segunda-rede ou deixada ao ledger — o valor incremental é o `stop_loss_bb`.
- **Custo honesto:** `should_stop` precisa de `spent_bb` e `pnl_bb` VIVOS. `spent_bb` o ledger já sabe (`committed()`); `pnl_bb` (resultado realizado do dia) viria do pipeline de resultados (`logs/metrics/torneios*.jsonl` / `session_summary`). Essa alimentação de pnl **ainda não existe** cabeada ao runner — é o trabalho real da implementação (ordem separada). Sem feed de pnl, só o `stop_loss` fica inerte; o orçamento funcionaria.

---

## 4. RECOMENDAÇÃO

**Recomendo a opção (a): ligar o `should_stop` ao runner armado como gate de registro, com escopo reduzido.** Decisão final do Eduardo.

Fundamento, em uma linha: **(b) jogaria fora o único stop-loss por perda acumulada do projeto**, enquanto **(a) é o movimento conservador** que fecha uma lacuna de segurança real reusando código já testado, sem soltar nada.

Desenho recomendado para a ordem de implementação (NÃO feito aqui):

1. No `grade_runner` (ponto PRÉ-registro, antes de `next_due`/dispatch, nas vias normal e time-chip), consultar `GrindPlanner.should_stop(spent_bb, pnl_bb)`; se `stop` → tick vira DRY/NONE com o `reason` logado. É um gate EXTRA, somado ao `execution_allowed()` — pausa continua sempre vencendo.
2. Alimentar `spent_bb` pelo `RegistrationLedger.committed()` e `pnl_bb` pelo agregador de resultados do dia (`session_summary`/`torneios*.jsonl`). Enquanto o feed de pnl não existir, ligar só o freio de **orçamento** e manter o **stop-loss** como pendência explícita (honesto: nunca fingir freio que não está armado).
3. **Aposentar `due_to_register`** (marcar deprecated) — superado por `grade_store.next_due`. **Extrair/preservar `hhmm_to_min`** (dependência viva de 3 módulos) onde quer que o módulo termine.

Assim colhe-se o útil de (a) e o verdadeiro de (b) (enxugar `due_to_register`), sem a perda de (b).

### Se o Eduardo preferir (b)

Então registrar formalmente que **o projeto fica SEM stop-loss por perda acumulada**, e abrir ticket para decidir se esse controle deve existir noutro lugar (ex.: um gate de pnl no cockpit/ledger). Não aposentar sem essa decisão explícita.
