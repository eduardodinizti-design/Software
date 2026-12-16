# RE-AUDITORIA PONTA A PONTA — SUPREMA (FECHO dos Passos 1–6)

**Data:** 2026-12-16 · **Autor:** agente (homologa Camille) · **Regra do Eduardo:** nada é declarado pronto
sem a segunda auditoria de ponta a ponta.

**Escopo e método** idênticos à auditoria `8c87740`
(`docs/laudo_suprema_1512/AUDITORIA_PONTA_A_PONTA_SUPREMA_2026-12-15.md`): o caminho inteiro — **subida →
percepção → vez → decisão → roteamento → execução → log → automação → rede de proteção** — lido e testado
como FIAÇÃO, da primeira letra ao último ponto, sobre o código **com os Passos 1–6 aplicados**.

**Sem conserto dentro da re-auditoria** (LEI). Todo defeito novo vira item NOMEADO e volta à decisão do
Eduardo.

**Linha de base (rodada uma vez na abertura):** eixos de fiação (`test_suprema_e2e_wiring.py` — vez + rua) e
de subida (`test_suprema_bringup_frozen.py`) → **4 passed**. A bateria do fecho é a já rodada no Passo 6
(**3.701 passed**; exceções nomeadas e provadas pré-existentes — ver "Dívidas fora do ciclo") e **não é
re-rodada** aqui.

**Commits dos Passos:** T1 `9bd9f66` · V1+V2 `3e41379` · V3 `b99bb5f` · S1+S2 `249a2ce` · A1 `66f9fab` ·
I1 `25e1c58` · C1 `e4c9a2d` · A2 `aece575`.

---

## 1. Caminho lido como fiação (primeira letra → último ponto)

### SUBIDA (S1/S2/A2)
- `nvtbot_main.main()` (raiz) agora embrulha o dispatch em `try/except RuntimeError`: `RECUSADO:` →
  `print` + `SystemExit(3)` (saída LIMPA, sem "Failed to execute script"); qualquer outro `RuntimeError`
  sobe. O handler está **dentro de `main()`**, então vale também quando o entrypoint frozen chama `main()`
  direto (era o furo do worktree, que só tinha o handler no `__main__`). **Prova:** `test_bringup_recusado_vira_saida_limpa`.
- Limpezas reconhecem o agente FROZEN por casamento EXATO executável+argumento: `_is_suprema_agent_proc`
  (`suprema_agente.py`) casa fonte (`python.exe`+`suprema_agente.py`) OU frozen (`Henrique.exe`+token
  `suprema-agente`); `_cleanup_stale` (`iniciar_suprema.py`) idem via `name=='henrique.exe'` + `"suprema-agente" in cmdl`.
  Travas self/pai/irmão/cohort preservadas; nenhuma varredura genérica de `python.exe`/`Henrique.exe`.
  **Prova:** `test_bringup_frozen_should_kill_agent_reconhece_exe` + `test_kill_other_agents_duo.py` verdes.
- `client_lock.acquire`: o mutex do SO é a verdade no Windows (libera na morte → nunca stale). No FALLBACK
  (não-Windows / `CreateMutex` falhou, `self._mutex is None`) o lockfile decide por `_pid_alive`
  (`_lockfile_stale_or_free`): dono VIVO → `ClientBusy` (que o S1 trata como saída limpa); stale/ausente/nosso
  → não bloqueia e é reapado ao sobrescrever. **Prova:** `test_client_lock_stale.py`.

### PERCEPÇÃO → VEZ (V1/V2)
- `suprema_state`: `countdown.seat` deixou de ser interruptor de DESLIGAR a vez; é relógio CONSULTIVO (liga
  por prompt real, confirma no herói, termina só por prova positiva: prompt `null`, troca de rua, mão nova,
  gameover). `_ingest_board` ingere board de moveturn/prompt (board defasado), só board nunca pote. Fallback
  pré-flop P0 intacto; abstenção NOMEADA em `on_state` (fim do silêncio). **Prova:** eixo VEZ do e2e VERDE +
  `test_suprema_turn_gate` 6/6.

### DECISÃO → ROTEAMENTO (auto_emit)
- `auto_emit` decide 1×/spot (anti-thrash por sala/mão/rua), gateia por `control.execution_allowed()`, calcula
  coluna (binder/ordem) e enfileira. Sem coluna + com fila → enfileira p/ o worker derivar por visão (banda de
  feltro / coluna / `column_from_bar`); senão abstém (LEI: nunca clica coluna adivinhada). Fiação íntegra.

### EXECUÇÃO (V3/I1/C1 + árbitro)
- `_click_worker`: thread única; pula item com `waited > stale_s(6.0)`; lobby-guard; `think` humanizado;
  guarda de pré-clique por visão; **re-validação anti-stale V3** (mão, to_call E board/rua — aborta rua velha);
  clique dentro de `with click_lock():` (árbitro global de cursor); `ClickBusy` → pula (não força).
- **I1:** `_human_delay` aplica `_postflop_think_floor` → pós-flop nunca pondera <3s (hard-gate de execução),
  pré-flop inalterado. O `time.sleep(think)` ocorre ANTES da V3 (o wait maior nunca clica rua velha — V3 cobre)
  e ANTES do `click_lock` (o think NÃO segura o cursor). **Prova:** `test_suprema_think_floor.py`.
- **C1:** sit-out (`suprema_sitout`) e bust (`suprema_bust`) clicam DENTRO de `with click_lock():`; `ClickBusy`
  → pula. **Prova:** `test_suprema_c1_arbiter.py`.

### LOG (A1)
- `auto_emit` não grava mais `observe` eager. Closure `_emit_shadow(result_state, click_result)` grava UMA vez
  no DESFECHO: **PLAN** = planejada (DRY/PAUSADO) ou abortada antes do clique (inclui abortos nomeados do
  worker); **EXECUTED** = clique executado, com o resultado. Caminho síncrono emite após `C.execute`;
  enfileirado passa a closure como 14º campo e o worker emite no `finally` por flag `_executed`.
  `shadow_mode.make_record` ganhou `click_result` opcional. **Prova:** `test_suprema_shadow_executed.py`.

### AUTOMAÇÃO / REDE DE PROTEÇÃO
- rebuy/add-on via `reentry_watcher` já pelo árbitro (inalterado); sit-out/bust agora também (C1). Add-on
  "15/16" segue corrigido na raiz. Lock de instância única coerente com a subida (A2).

---

## 2. DIFF DE INVENTÁRIOS — item a item da `8c87740`

| id | classe | status | prova / observação |
|---|---|---|---|
| **V1** | quebra-vez | **FECHADO** (P2 `3e41379`) | relógio consultivo; eixo VEZ do e2e VERDE |
| **V2** | quebra-vez | **FECHADO** (P2 `3e41379`) | board do moveturn + abstenção nomeada; eixo VEZ VERDE |
| **V3** | quebra-vez (sintoma) | **FECHADO** (P3 `b99bb5f`) | `_click_worker` re-valida a RUA; eixo RUA VERDE |
| **S1** | quebra-subida | **FECHADO** (P4 `249a2ce`) | handler `RECUSADO:` em `main()`; `test_bringup_recusado...` |
| **S2** | quebra-subida | **FECHADO** (P4 `249a2ce`) | limpezas enxergam frozen (casamento exato); bringup + duo verdes |
| **A1** | corrompe-auditoria | **FECHADO** (P5 `66f9fab`) | PLAN vs EXECUTED no desfecho; `test_suprema_shadow_executed` |
| **A2** | corrompe-auditoria | **FECHADO** (P6 `aece575`) | `_pid_alive` vira decisão do fallback; `test_client_lock_stale` |
| **T1** | corrompe-auditoria | **FECHADO** (P1 `9bd9f66`) | `test_suprema_e2e_wiring` atravessa on_state→emit→worker→clique |
| **T2** | corrompe-auditoria | **FECHADO** (P1 `9bd9f66`) | `conftest.py` raiz autouse restaura globais de clique+`time.sleep` |
| **C1** | quebra-clique | **FECHADO** (P6 `e4c9a2d`) | sit-out/bust pelo `click_lock`; `test_suprema_c1_arbiter` |
| **I1** | invariante | **FECHADO** (P6 `25e1c58`) | piso pós-flop ≥3s hard-gate; `test_suprema_think_floor` |
| **X1** | cosmético | **FECHADO** (P1) | `pytest.ini` `norecursedirs` exclui `.claude`/`dist`/`build` |

**ABERTO:** nenhum item da `8c87740` permanece aberto.

**Sub-nota A1 ("sem PNG"):** a evidência em PNG já existe no worker (`suprema_evidence.save_click_shot`,
`NVT_CLICK_SHOTS`); o núcleo do A1 (result_state indistinto) está FECHADO. Sem pendência.

---

## 3. ITENS NOVOS (introduzidos pelos consertos ou não vistos na 1ª leitura) — para decisão do Eduardo

> Nenhum conserto aqui. Cada item é nomeado e volta à decisão.

- **N1 — `corrompe-auditoria` (telemetria), não-quebra.** O A1 (P5) passou a chamar `shadow.observe` de DUAS
  threads: a do callback do Frida (PLAN em DRY/PAUSADO e abortos antes de enfileirar) e a do `_click_worker`
  (EXECUTED/PLAN no caminho enfileirado). `ShadowMonitor.observe` faz `open(a)…write(linha)…close` no mesmo
  `decisoes.jsonl` e muta um `deque` SEM lock. Sob GIL um `write()` de uma linha é quase sempre atômico, mas
  appends concorrentes de 2 threads podem, raramente, interleaver linhas / contar `health` de forma
  concorrente. Antes do P5 o `observe` era monothread (só callback). **Locus:** `shadow_mode.py:173-190`,
  `suprema_agente.py` (`_emit_shadow` chamado no worker). **Não afeta** vez/clique/subida.

- **N2 — `corrompe-auditoria` (completude do log), não-quebra.** No caminho enfileirado, a linha do shadow é
  emitida pelo worker no DESFECHO. Se o agente for parado (`stop`) com itens AINDA na fila (enfileirados e não
  processados), essas decisões NÃO geram linha (antes do P5 havia a linha PLAN eager). Impacto só no
  encerramento (a decisão não foi executada mesmo). **Locus:** `suprema_agente.py` (put 14º campo × worker
  `finally`).

- **N3 — tensão a VALIDAR ao vivo (I1 × `stale_s` × multi-mesa), não-quebra COMPROVADA.** O worker é thread
  ÚNICA e o `stale_s=6.0` é medido pelo tempo do item NA FILA (antes do `think`). Com o piso I1 (≥3s pós-flop)
  somado ao `exec` (~5s), o processamento de um item pós-flop passa a ~8s; um 2º item pós-flop enfileirado
  atrás pode ultrapassar `stale_s` e ser PULADO (= não clica). A tensão `exec≈stale_s` já existia (exec ~5s);
  o I1 a agrava no pós-flop multi-mesa. **NÃO observado** na evidência Fase5 (mesa única). O pulo por stale é a
  SALVAGUARDA desenhada (não clicar janela vencida) e o anti-sit-out recupera — por isso classifico como
  **não-quebra comprovada**, mas é **interação nova a validar em DRY multi-mesa**. **Locus:**
  `suprema_agente.py` (`_click_worker` `stale_s` × `time.sleep(think)` com I1). **Decisão do Eduardo:** validar
  ao vivo multi-mesa e, se preciso, rever `stale_s`/ordem do think vs stale (fora deste ciclo).

- **N4 — teórico, baixíssima severidade.** A2 no FALLBACK: se o lockfile nomear um pid VIVO que foi REUSADO por
  um processo não-Henrique (reuso de pid após hard-kill), o fallback bloquearia por engano. Só no fallback
  (não-Windows / mutex não criado); no Windows o mutex é a verdade. **Locus:** `client_lock._lockfile_stale_or_free`.

---

## 4. Dívidas fora do ciclo (nomeadas; sem ordem não se toca)
- **Bounty caveat nº1** (a Camille lê antes) — `test_bounty_autoarm` (2) provado PRÉ-EXISTENTE em `66f9fab`
  (não importa nenhum arquivo tocado nos Passos 1–6).
- **`suprema_grade_online` hiddenimports.**
- **Poluição de estado entre testes de bounty em lote** (`e2e_vez`/`icm_stage`/`act`/`stage`/`suprema_bounty`
  passam isolados; falham só em bateria grande por ordem) — o `conftest` raiz cobre o vazamento NOMEADO
  (`suprema_click`+`time.sleep`), não o singleton de bounty.

---

## 5. VEREDITO
- **Classes de incidente (a/b/c) e TODOS os itens da `8c87740`: FECHADOS, com prova.** Zero ABERTO.
- **Nenhum item NOVO de quebra-vez / quebra-clique / quebra-subida COMPROVADO.** Os itens novos são telemetria
  (N1, N2), uma interação a validar ao vivo multi-mesa (N3, não-quebra comprovada) e um teórico de fallback
  (N4).
- **Decisão do Eduardo/Camille:** se N3 (interação I1×stale_s multi-mesa) contar como "novo quebra-vez" para o
  critério, ele deve ser decidido ANTES de liberar a conversa de build novo + prova em DRY. Caso contrário, com
  os itens novos registrados para decisão, a re-auditoria está limpa nas três classes.
- **Sem conserto aplicado nesta re-auditoria.** Sessão armada: nem pensar antes da decisão separada do Eduardo.
