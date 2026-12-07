# SPEC — OP N4 ARMAÇÃO: fazer o freio `should_stop` EXISTIR na produção

**Data:** 2026-12-06
**Branch/worktree:** `next/op-n4-armacao` @ base `5c43d7a` (`C:/NVT_NEXT/wt-n4-arm`)
**Natureza:** SPEC + `.patch` byte-exato, **SÓ DOCS**. Produção **byte-idêntica** (patch **NÃO aplicado**).
**Ordem:** Eduardo (06/12, onda 21:00), Item 3 — armação do N4. Implementação **NÃO** incluída
(volta com a revisão da Camille, fluxo F-10).
**Base de contexto:** `SPEC_OP_N4_GRIND_GATE_2026-12-06.md` + `DIFF_OP_N4_GRIND_GATE_2026-12-06.patch`
(`beab8dd`), que entregou o **gate DORMANT** (nem stop-loss nem orçamento cabeados).

---

## 0. Diagnóstico — por que o freio não EXISTE hoje

O gate do N4 (`grade_runner._grind_should_stop` + kwargs `planner`/`ledger`/`grind_stop`) foi
entregue **100% DORMANT**: a produção (`iniciar_henrique`) **não** injeta `planner`/`ledger`, e o
helper passa `pnl_bb=0.0` fixo. Resultado: nenhuma das duas metades do `should_stop`
(orçamento / stop-loss) dispara no caminho vivo. Para o freio **existir**, faltam três peças —
(a) feed de PnL do dia, (b) fonte de orçamento na unidade certa, (c) injeção no `iniciar_henrique`.

**Fato estrutural que molda tudo (lido no código, não suposto):**

1. O gate do N4 **ainda não está em `5c43d7a`** — o `DIFF_OP_N4_GRIND_GATE` é ele próprio SÓ-DOCS.
   Logo esta armação é **projetada para STACKAR sobre aquele diff** sem tocá-lo (ver §2.4), e o
   `.patch` desta entrega é **seguro de aplicar mesmo ANTES do gate** (degrada para o comportamento
   atual via guarda por assinatura — §2.3).
2. O registrar de produção (`grade_runner.make_pppoker_entry`) dispara o `registrar_armado.py` como
   **SUBPROCESSO** com `--db` **default `':memory:'`** (confirmado em `registrar_armado.py:239` e no
   `cmd` de `grade_runner.py:554-563`, que **não** passa `--db`). Logo um `RegistrationLedger`
   construído no processo do runner **NÃO vê** as reservas do subprocesso: `committed()` lido pelo
   runner é ~0. **Isso mantém a metade ORÇAMENTO do N4 DORMANT** (§4 pend. 2).
3. Clocks consistentes: `grade_runner._today_str` = `time.strftime('%Y-%m-%d')` (LOCAL) e
   `session_summary.summarize_today(today=None)` = `datetime.now().strftime('%Y-%m-%d')` (LOCAL).
   Mesma **fronteira de dia** (meia-noite local). Nada a inventar.

---

## 1. Objetivo (escopo REDUZIDO e honesto)

Armar **o freio que realmente agrega valor**: o **STOP-LOSS por perda acumulada do dia**, cabeando
um feed de PnL REAL ao `should_stop`, **sem tocar no gate do N4** e **sem inventar moeda/limiar**.
A metade **ORÇAMENTO** fica **declaradamente DORMANT** (committed()≈0 em produção — §4) e é
registrada como **PONTO PARA EDUARDO** (redundância com o `DAILY_BUDGET_EXCEEDED` já barrado no
clique — §3.3). Tudo **SÓ DOCS**; nada armado.

**NÃO** faz parte: alterar o gate (`_grind_should_stop`/`grind_planner`), cabear `--db` no
registrar, converter moeda, ou fixar limiar de stop-loss (fica por env do operador).

---

## 2. Desenho (a) / (b) / (c)

### 2.1 (a) Feed de PnL do dia — FONTE REAL, armável

| Item | Decisão |
|---|---|
| **Fonte** | `session_summary.load_rows(log)` + `summarize_today(rows, today, room).profit`. É o MESMO contrato que o painel consome (`painel.py:26/115`). **NÃO** se faz parsing do jsonl na mão. |
| **O que existe** | `torneios_suprema.jsonl` (append-only, schema=1). `profit` = `(prize+bounty)-invested`, **negativo = perda**, em R$ play-money (Suprema). PPPoker grava no MESMO jsonl (`pppoker_results.py`), em `ppcoin` por default OU em R$ se a taxa `ppcoin_to_rs` do Eduardo foi aplicada. |
| **Agregação** | `summarize_today(...).profit` já soma o dia. `room=` escolhe sala de **moeda única** (R$); `room=None` = agregado. |
| **Fronteira de dia** | data LOCAL (`datetime.now`), idêntica ao `grade_runner._today_str`. |
| **Saída `pnl_bb`** | o próprio `profit` (sinal preservado: perda = negativo), passado ao `should_stop` que dispara quando `pnl_bb <= -abs(stop_loss_bb)`. |
| **Robustez** | `daily_pnl_bb(...)` é **best-effort**: erro/ausência → `0.0`. "Sem dado **não** é perda" — nunca dispara stop-loss por engano **nem** levanta (não vira `GRIND_GATE_ERRO` no gate). |

**Como o feed chega ao `should_stop` sem tocar no gate:** o gate chama
`planner.should_stop(spent_bb=committed, pnl_bb=0.0)`. A armação injeta um **`LivePnlGrindPlanner`**
(subclasse de `GrindPlanner`, em `grind_feed.py`) cujo `should_stop` **IGNORA** o `pnl_bb=0.0`
recebido e usa o feed vivo (`pnl_fn()` → `daily_pnl_bb`). Assim o STOP-LOSS **arma** e o gate
permanece **byte-idêntico** ao `DIFF_OP_N4_GRIND_GATE`.

### 2.2 (b) Fonte de `daily_budget_bb` + stop-loss (UNIDADE — decisão nº1)

| Env (operador; em branco → None → ramo DESLIGADO) | Papel | Unidade |
|---|---|---|
| `NVT_DAILY_BUDGET` (já existe; `iniciar_henrique:319/328`) | `daily_budget_bb` do planner | **CUSTO de inscrição** play-money (a MESMA do `--budget` que o registrar/`SessionConfig` já usa) |
| `NVT_STOP_LOSS` (**novo** — só uma LEITURA de env, igual ao padrão do budget; NÃO é limiar inventado) | `stop_loss_bb` (magnitude POSITIVA da perda diária tolerada) | mesma unidade do PnL (R$ play-money) |

**Descasamento de unidade — endereçado (decisão nº1 da armação):**
`RegistrationLedger.committed()` (`registration_ledger.py:268`) devolve `(conf, pend, n)` em
**Decimal no CUSTO do ledger** (play-money). O "bb" em `daily_budget_bb` é **rótulo nominal**; o
`should_stop` é comparação numérica pura. A armação fixa **UMA unidade por sala**: tudo em
**play-money da sala** (R$ para a Suprema). Dentro dela:

- **Metade orçamento:** `committed()` [custo R$] × `NVT_DAILY_BUDGET` [custo R$] → **unidades batem**
  (ambos custo de inscrição; o label "bb" é cosmético). **Mesmo assim fica DORMANT** porque
  `committed()`≈0 em produção (§4 pend. 2) — então **esta armação NÃO arma o gate de orçamento**.
- **Metade stop-loss:** `pnl` [profit R$] × `NVT_STOP_LOSS` [R$] → **unidades batem**.
- **Risco REAL de unidade = CROSS-PLATFORM** (ppcoin × R$), não dentro de uma sala. Por isso o
  feed é parametrizado por `room` (sala de moeda única). O agregado só é honesto quando o jsonl é
  monomoeda (ex.: só Suprema, ou PPPoker gravado com a taxa `ppcoin_to_rs` do Eduardo — **que não
  inventamos**). Ver §4 pend. 1.

> Não há conversor custo↔"bb" nem ppcoin↔R$ real cabeado. Conforme a revisão: **não se arma o gate
> de orçamento com unidades divergentes** — e não armamos (fica DORMANT por committed()≈0).

### 2.3 (c) Injeção no `iniciar_henrique` (diff)

- **Novo módulo `grind_feed.py`** (feed de PnL + envs + `LivePnlGrindPlanner` + `build_ledger`).
  Tudo injetável/testável; nenhuma dependência de contexto do gate (aplica limpo em `5c43d7a`).
- **`iniciar_henrique._build_grind_feed()`** (novo): monta `(planner, ledger)`. Best-effort →
  `(None, None)` em falha (runner segue **sem** freio, inalterado).
- **`iniciar_henrique.start_runner(...)`**: +kwargs `planner=None, ledger=None`. **Guarda por
  assinatura** (`inspect.signature(watch_grade)`): só repassa `planner`/`ledger` se o `watch_grade`
  **já tiver** esses params (gate N4 aplicado). Senão, **ignora e loga** — por isso o patch é
  **seguro de aplicar ANTES do gate** (degrada para o comportamento atual; provado em §6).
- **`iniciar_henrique.start_runner_armed_grade()`**: após montar o registrar, chama
  `_build_grind_feed()` e repassa `planner=/ledger=` ao `start_runner`. O caminho DRY/cockpit
  (`start_runner()` sem planner) fica **inalterado**.

### 2.4 Ordem de aplicação (STACKING) — PONTO A RATIFICAR

```
5c43d7a ──(DIFF_OP_N4_GRIND_GATE, beab8dd)──▶ gate VIVO ──(DIFF_OP_N4_ARMACAO, esta)──▶ freio EXISTE
```

Esta armação **não toca** `grade_runner.py` nem `grind_planner.py` (território do gate) → **sem
conflito** com a frente do N4. O `.patch` aplica limpo em `5c43d7a` (só adiciona `grind_feed.py` e
edita `iniciar_henrique.py`, cujo contexto já existe em `5c43d7a`). A dependência do gate é de
**runtime** (watch_grade precisa aceitar `planner`/`ledger`), resolvida pela guarda da §2.3.

---

## 3. Semântica e redundâncias

### 3.1 O que ARMA de fato
Com `NVT_STOP_LOSS` setado pelo Eduardo e PnL de uma sala monomoeda, o **STOP-LOSS** passa a
transformar ARMADO→DRY no registro quando a perda do dia cruza o limiar. **Este é o valor novo.**

### 3.2 O que permanece DORMANT
A metade ORÇAMENTO (`committed()≈0` em produção — §4 pend. 2). O gate continua chamando o
`should_stop`, mas o ramo orçamento nunca dispara até o `--db` do registrar ser cabeado.

### 3.3 PONTO PARA EDUARDO (não decidido aqui)
A metade ORÇAMENTO do N4 é **redundante** com o `DAILY_BUDGET_EXCEEDED` que o `SessionConfig`+ledger
**já barram atomicamente no clique** (dentro do subprocesso `registrar_armado`). Avaliar se vale
cabear `--db` (persistir+compartilhar o ledger) para ligar essa "2ª-rede" pré-registro, **ou** se
o freio de clique basta e o N4 deve se limitar ao stop-loss. **Decisão do Eduardo.**

---

## 4. PENDÊNCIAS que RESTAM após esta armação

1. **MOEDA / sala (cross-platform).** Agregado mistura R$ (Suprema) e ppcoin (PPPoker) quando a
   taxa `ppcoin_to_rs` do Eduardo não foi aplicada na gravação. A armação expõe `room` (default
   None); **operar em sala de moeda única** para PnL honesto. **NÃO inventamos taxa.**
2. **LEDGER / ORÇAMENTO DORMANT.** O registrar roda em subprocesso com `--db ':memory:'`;
   `committed()` do runner ≈0. A metade orçamento só liga quando o `cmd` do
   `grade_runner.make_pppoker_entry` passar `--db <arquivo persistente>` e o runner abrir o
   **mesmo** arquivo (follow-up fora deste patch — toca território do gate).
3. **`NVT_STOP_LOSS` precisa ser setado pelo Eduardo.** Em branco → stop-loss DESLIGADO (honesto:
   não fingimos freio). A armação lê o env; **o valor é do operador**.
4. **Unidade "bb" vs custo play-money** — ratificar o rótulo (§2.2). Dentro de uma sala as
   unidades batem; o rótulo "bb" é cosmético.
5. **STACKING (§2.4)** — ratificar que esta armação stacka sobre o `DIFF_OP_N4_GRIND_GATE`.
6. **Validação ao vivo** — o freio nunca rodou com registro real; homologar sob gate/pausa.

---

## 5. Plano de testes (LISTADO; a escrever na implementação pós-aprovação)

Todos PUROS/injetados (sem clique): `pnl_fn`/`load_rows`/`summarize_today` fakes, envs via
`monkeypatch`, `watch_grade` espião.

1. **stop-loss ARMA:** `stop_loss_bb=500`, `pnl_fn=-600` ⇒ `should_stop()` = `(True,
   'STOP_LOSS_ATINGIDO')` **mesmo com** `pnl_bb=0.0` do gate (prova a sobreposição do feed).
2. **stop-loss NÃO dispara:** `pnl_fn=-100` (< limiar) ⇒ `(False, None)`.
3. **via gate real:** `grade_runner._grind_should_stop(LivePnlGrindPlanner, None, log)` ⇒
   `'STOP_LOSS_ATINGIDO'` (gate intacto; feed via planner).
4. **feed best-effort:** `daily_pnl_bb(path=inexistente)` ⇒ `0.0` (sem levantar, sem stop).
5. **fronteira de dia:** linhas de ontem/hoje ⇒ só as de hoje (data LOCAL) entram no `profit`.
6. **sinal do PnL:** lucro positivo ⇒ nunca dispara stop-loss.
7. **orçamento DORMANT:** `daily_budget_bb=500`, `committed()`=0 ⇒ `(False, None)`.
8. **env desligado:** sem `NVT_STOP_LOSS` ⇒ `stop_loss_bb=None` ⇒ ramo stop-loss nunca dispara.
9. **injeção guardada (sem gate):** `watch_grade` sem `planner` ⇒ `start_runner` IGNORA planner,
   runner sobe **inalterado** (loga aviso). (com gate) ⇒ repassa `planner`/`ledger`.
10. **DRY/cockpit inalterado:** `start_runner()` sem planner ⇒ kwargs de `watch_grade` idênticos
    ao atual (regressão byte-a-byte do caminho DRY).
11. **ledger best-effort:** `build_ledger` em caminho inválido ⇒ `None` (runner segue com
    freio só de stop-loss).

---

## 6. Provas (desta entrega SÓ-DOCS)

- `git apply --check DIFF_OP_N4_ARMACAO_2026-12-06.patch` (plain) → **OK**.
- `git apply --check --cached ...` → **OK**.
- Pós-patch (cópia TEMP de `5c43d7a` + só a armação): `py_compile` de `grind_feed.py` e
  `iniciar_henrique.py` → **OK**. TEMP descartada.
- STACKED (TEMP de `5c43d7a` + `DIFF_OP_N4_GRIND_GATE` + armação): `py_compile` de
  `grade_runner.py`, `grind_planner.py`, `grind_feed.py`, `iniciar_henrique.py` → **OK**.
- Smoke do freio end-to-end (stacked): stop-loss ARMA via feed (`-600`>`500` ⇒
  `STOP_LOSS_ATINGIDO`), não dispara em `-100`, roda **através do `_grind_should_stop` real**
  (gate intacto), `daily_pnl_bb` em arquivo inexistente ⇒ `0.0`, orçamento dormant (committed 0).
- Degrade-safe (só armação, sem gate): `watch_grade` sem `planner` ⇒ guarda IGNORA o planner e os
  kwargs ficam idênticos ao atual (runner inalterado).
- Produção intocada: `git diff 5c43d7a -- iniciar_henrique.py grade_runner.py grind_planner.py`
  → **0 linhas**.

Commit desta entrega = **SÓ DOCS** (spec + patch + nota). O patch **não é aplicado** à produção.
