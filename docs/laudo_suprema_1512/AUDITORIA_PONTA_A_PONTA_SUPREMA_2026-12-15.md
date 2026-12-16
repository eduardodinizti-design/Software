# AUDITORIA DE FIAÇÃO PONTA A PONTA — caminho Suprema/Henrique (congelamento total)

**Data:** 2026-12-15 · **Autorização:** Eduardo (congelamento) · **Verifica:** Camille (seção por seção, no remoto)
**Regime:** CONGELADO. Agente desligado (0 processos, parada LIMPA Ctrl+Alt+D). **Nenhuma linha de produção
alterada**, sem build, sem merge, sem armar. Só este documento + análise read-only. **Sem conserto** — a ordem
de conserto é do Eduardo, depois do inventário, e cada conserto passa pela homologação da Camille.

**Fontes:** código na RAIZ de `_repo_software` (worktrees `.claude\worktrees\` ignorados) + log desta sessão
preservado em `evidence_fase5_2026-12-15/` (`agente_armed.out` 444 linhas, `suprema_raw.jsonl` 769 frames).
**Hero = seat 8, uid 1754193.** `ts` locais (UTC-3). Toda afirmação ancorada em arquivo:linha ou linha do log.

---

## 0. O sistema como UM fluxo (mapa das junções)

```
Atalho/Henrique.exe
  └─ iniciar_suprema.py:664 main → Wizard.run (:631) → _bringup (:527)
       ├─ :542 _cleanup_stale (iniciar_suprema.py:174)         [J1 limpeza de órfão]
       └─ :565 _spawn(_agent_cmd(...)) → subprocess.Popen (:512,:520)   [J2 spawn]
            └─ nvtbot_main.py:55-57 dispatch 'suprema-agente' → suprema_agente.main()  [J3 dispatch, SEM try/except]
                 └─ suprema_agente.py:595 main
                      ├─ :596 _kill_other_agents (:530)          [J4 2ª limpeza]
                      └─ :1293 suprema_net.run_live(on_message, on_read)
                           └─ suprema_net.py:185-192 ClientLock.acquire → ClientBusy→Runtimeado("RECUSADO")  [J5 hook/lock]
                                └─ frida.attach (:199+)           [J6 injeção]
   ── em regime, cada frame SSL_read ──>
   on_message (suprema_agente.py:930-958)        [J7 percepção: grava raw + roteia]
     → router.feed_json → SupremaTable.feed_json (suprema_state.py:184)   [J8 estado + turn-gate]
     → c["on_state"](t)  (assistir_suprema.py:143)                         [J9 GATE da vez + decisão]
        → decide_and_plan → advise_from_suprema (suprema_state.py) → suprema_act.plan_action   [J10 decisão]
        → emit = auto_emit (suprema_agente.py:370)                         [J11 anti-thrash + log + enfileira]
           → click_q → _click_worker (suprema_agente.py:144-356)           [J12 think+visão+roteio+clique]
              → suprema_action_vision (rota por banda/coluna) / suprema_click.execute (fração)  [J13 clique]
```

Watchers paralelos (threads daemon, independentes do hook), todos a partir de `main`: anti-sit-out (:1149),
bust (:1223), re-entrada rebuy+add-on (:1051), guardião de quedas (:999), mute-watchdog (:1124), heartbeat de
telas (:1137), estado-vivo (:1268), stop-file watcher (:990).

---

## 1. SUBIDA + ciclo do hook Frida  → explica o INCIDENTE (c)

**Registro de dono do hook (client_lock.py):** mecanismo DUPLO.
- **Mutex nomeado do Windows** `Global\nvt_client_<key>` (client_lock.py:73) = **único gate que recusa** (acquire
  só olha o mutex, :114). Chave = `supremapoker_exe` quando `pid=None` (suprema_net.py:185).
- **Lockfile** `logs\locks\<key>.lock` (:58) com `pid/owner/ts` (:106-107) = **só informativo** (lido apenas para
  compor a mensagem do RECUSADO, :95-100/:116). `owner` = basename(argv[0]) → no frozen = `Henrique.exe` (:57).
- Liberação: `release()` (:121-132) só em saída LIMPA; `_pid_alive` (:46) que reaparia lockfile stale **nunca é
  chamado** (código morto).

**Modos de falha (provados por leitura):**
- Force-kill (TerminateProcess): o SO solta o mutex na morte (:11-13) → a próxima subida **NÃO** é recusada pelo
  lock. O que fica vazado é só o LOCKFILE (cosmético, pode mentir o pid na mensagem). *(Corrige a premissa de que
  o force-kill "pendura o dono": não pendura o mutex.)*
- As DUAS limpezas são **CEGAS AO BUILD FROZEN**: `_cleanup_stale` casa por substring `suprema_agente`
  (iniciar_suprema.py:178, underscore) e `_kill_other_agents` exige `name=='python.exe'` E `'suprema_agente.py'`
  (suprema_agente.py:545,:547). O agente real frozen é `Henrique.exe suprema-agente` (hífen, sem `.py`) → **nenhuma
  das duas o enxerga**. Só funcionam em modo FONTE.

**INCIDENTE (c) — causa nomeada** (`RECUSADO: cliente 'supremapoker_exe' já tem um hook ativo (dono: pid=20308
owner=Henrique.exe ...)` + `Failed to execute script nvtbot_main`):
1. `ERROR_ALREADY_EXISTS` no `CreateMutexW` (client_lock.py:78) **prova que o dono pid=20308 estava VIVO** — a
   sessão ARMADA anterior (não um órfão morto; morto teria soltado o mutex).
2. As limpezas cegas ao frozen (item acima) deixaram esse agente ARMADO sobreviver à largada e seguir dono do mutex.
3. `run_live` converte `ClientBusy`→`RuntimeError("RECUSADO")` (suprema_net.py:189-192) e **nvtbot_main.py:55-57
   chama `suprema_agente.main()` SEM try/except** → a exceção estoura o entrypoint PyInstaller → `Failed to execute
   script nvtbot_main`. **O handler de saída limpa `if 'RECUSADO:' in str(_e)` existe nos worktrees
   (nvtbot_main.py:109-111) mas NÃO na raiz/produção.**

**Classe:** `quebra-subida` (falta do handler RECUSADO na raiz = lock legítimo vira crash fatal). Coadjuvante:
limpezas cegas ao frozen. **Atalho da Área de Trabalho:** `_ensure_desktop_shortcut` (iniciar_suprema.py:218) é da
mesma família FONTE×FROZEN — a regressão dos atalhos e o crash de subida vêm da **divergência de contrato entre o
que foi validado em FONTE e o que roda FROZEN**; a raiz não tem a mesma blindagem dos worktrees.

---

## 2. PERCEPÇÃO (hook → parser → estado), campo a campo por rua

`on_message` (suprema_agente.py:930) roda **na thread do callback do Frida**: grava o frame cru (:937), roteia por
roomID (:932), alimenta builder/router e chama `on_state` **sincronamente** (:951). Logo: o frame cru existir no
dump **prova que a percepção de rede entregou** aquele frame no `ts` gravado (não há atraso de rede escondido).

Estado por campo (suprema_state.py):
| campo | fonte | modo de falha / None | rua |
|---|---|---|---|
| `bb()` | blinds (role 82/93) / game_info | `BB_DESCONHECIDO`→None (:462-463) | todas |
| `board` | `game_info.shared_cards` (:260-267); só CRESCE | `BOARD_PARCIAL_len1/2`→None (:520-521) | pós |
| `hero_seat` | `hero_uid` na raiz da msg (:189-190) / 2-cartas-reais (fallback, :370-377) | `HERO_CARDS_UNKNOWN`→None (:476-480) | todas |
| `to_call_bb` | prompt.call_amount (:531) senão max_bet−hero_bet (:537) | prompt stale → valor errado entre ruas (reconciliado por check-sem-call :524+) | todas |
| `pot_bb` | game_info.pot (oficial GOVERNA, :268-272); **derivado só PRÉ-FLOP** (:544-547, `_derived_preflop_pot` :445-457) | pós-flop sem pote oficial → sem derivação | **derivado é pré-flop-only** |
| `hero_turn_active` | `countdown.seat` + prompt (:220-236) | ver §3 | todas |

**Achado de percepção (D-PERC-1):** não há fallback de `to_table_state` para **None transitório PÓS-FLOP**. A
derivação/fallback de leitura é PRÉ-FLOP (`_derived_preflop_pot` + ramo `elif not self.board` :544). Quando uma
leitura pós-flop volta None (board parcial, hero sem 2 cartas no frame, posições inconsistentes no tick), `on_state`
cai em `if state is None: return` (**assistir_suprema.py:153-154**) **sem logar nada** → abstenção silenciosa.

---

## 3. DETECÇÃO DE VEZ — pré vs pós-flop  → explica os INCIDENTES (a) e (b)

**É o MESMO código** pré e pós-flop: o gate único é `hero_turn_active`, consumido por `legal_actions()`:
```
suprema_state.py:441-442   if not self.hero_turn_active: return set()
assistir_suprema.py:149    if not table.legal_actions(): gate.reset(); return   # SILENCIOSO
```
`hero_turn_active` é escrito em feed_json (suprema_state.py:212-236) a partir do **relógio** `countdown.seat`
(`_turn_seat`):
- liga: `ev=='prompt'` com ações **e** `_turn_seat ∈ {None, <0, hero}` (:224-234);
- **L235-236 (o ponto crítico): EM QUALQUER evento com `countdown.seat>=0`, sobrescreve
  `hero_turn_active = (cd_seat == hero_seat)`** — incondicional, roda em moveturn/gameinfo/prompt.

Esse gate foi ADICIONADO para consertar o bug oposto (29/11 "clica fora da vez no chat", comentários :212-231):
confiar no relógio em vez do prompt stale. **Mas pós-flop o relógio é hostil ao hero.**

### Prova crua (mão 4d Kd, mesa 14625_51737450_15, hero HJ/seat 8)
`countdown.seat` frame a frame no buraco de 46s (`suprema_raw.jsonl`):
```
22:19:21 moveturn  cd.seat=8   (HERO)   + prompt ['fold','check','all_in','bet']   <- vez REAL abriu
22:19:43 moveturn  cd.seat=1   (VILÃO)                                              <- hero_turn_active:=False
22:19:45..22:20:05 gameinfo    (sem cd)                                             <- nada acionável
22:20:06 moveturn  cd.seat=-1
22:20:07 moveturn  cd.seat=-1  board=5 cartas (RIVER)                               <- mão já virou
```
Stdout do agente no mesmo intervalo (`agente_armed.out`): **NENHUMA linha** entre 22:17:50 e:
```
22:20:07 >>> POS ... board=['Jc','Td','8d','Kh'] pot=9.12bb to_call=0.0bb CÉREBRO=check
22:20:09 CLIQUE[m0/1] ... 'action':'check' ... clicked:True reason='CLICOU'
```

### Leitura (dois defeitos conspiram)
- **D-VEZ-1 (`quebra-vez`, PERCEPÇÃO):** às 22:19:43 um `moveturn` com `countdown.seat=1` (vilão) força
  `hero_turn_active=False` (suprema_state.py:235-236) **mesmo com a vez do hero ainda aberta** (o hero não agiu). O
  sinal "autoritativo" (relógio) aponta o PRÓXIMO a agir enquanto o prompt do hero segue válido; o gate silencia a
  vez real. Janela perdida; só reabre no river.
- **D-PERC-1 (`quebra-vez`, PERCEPÇÃO):** no único frame acionável dentro da janela (o `prompt` de 22:19:21, com o
  relógio ainda no hero), o agente **não logou decisão nem "não age"**. Com o gate aberto e `legal_actions` cheio, a
  única saída silenciosa restante de `on_state` é `state is None` (assistir_suprema.py:153-154) — a leitura None
  pós-flop sem fallback (D-PERC-1/§2). *(Inferência rotulada: não há linha de log que prove `None` diretamente, pois
  essa saída é muda; é a única compatível com "gate aberto + zero log". Alternativa — reordenação de frames no mesmo
  segundo — fica registrada; de todo modo a janela foi perdida.)*

### Incidente (a) "check fora da vez" (o que o Eduardo viu)
Quando o gate reabriu (22:20:07), o board em estado ainda lia o **TURN (4 cartas)** enquanto a mão já ia ao **RIVER
(board=5 às 22:20:07)**. O agente clicou **check do turn às 22:20:09 — sobre uma fronteira de rua que já tinha
passado**. Não é clique sem prompt (todo clique teve prompt ativo); é **clique numa rua STALE porque o gate liberou
~46s atrasado**. Mesmo mecanismo da morte, sintoma a jusante.

### Incidente (b) "morte pós-flop"
= a janela 22:19:21→22:19:43 perdida (D-PERC-1) seguida do desligamento forçado da vez (D-VEZ-1), deixando ~46s sem
decisão. **Contraste pré-flop:** o mesmo gate reconhece a vez em 1–5s (ex.: prompt 22:17:12 → clique 22:17:13) —
porque pré-flop a leitura None tem fallback e o relógio chega ao hero de forma mais limpa. **O gate é o mesmo; o
sinal (`countdown.seat`) é que é não-confiável pós-flop.**

---

## 4. DECISÃO (advisors) e 5. ROTEAMENTO de ação

**Decisão:** `on_state`→`decide_and_plan` (assistir_suprema.py:42) → `advise_from_suprema` (suprema_state.py) →
`suprema_act.plan_action`. Anti-flicker `_SpotGate` (assistir_suprema.py:70-105): `STABLE_FRAMES=1` (decide na 1ª
leitura válida). Abstenções NOMEADAS: `ABSTAIN`/`WAIT` em auto_emit logam "não age" (suprema_agente.py:396);
`SPOT INSTÁVEL` (assistir_suprema.py:189). **Toda decisão pós-flop desta sessão FOI produzida e roteada ao clique**
(`clicked:True`) — roteamento NÃO morreu; a perda é de VEZ (§3), não de decisão.

**Roteamento (auto_emit :370 → _click_worker :144):**
- Fila desacopla o clique da thread do Frida (:479-494) → percepção não bloqueia.
- STALE na fila > `stale_s=6.0` → pula (:161-164). Travas: `folded` (:454-455, mão inteira) e `acted[akey]`
  (:398, 1 tentativa/rua).
- Rota de clique por **VISÃO** (banda de feltro :238-246 / coluna :250-253) ou **FRAÇÃO/COLUNA** (executor
  :340). Abstém sem barra/coluna seguras (:292-295) e por lobby-guard (:189-192). Re-validação anti-stale
  CALL/CHECK/RAISE/ALL_IN (:304-322): aborta se a mão mudou ou o to_call subiu.
  *Observação (coerente com incidente a):* a re-validação cobre mudança de aposta/mão, **mas não cobre a troca de
  RUA** (turn→river) — por isso o check do turn stale não foi abortado no worker.

---

## 6. INVARIANTES

| invariante | onde imposta | contorno/furo |
|---|---|---|
| `execution_allowed` (RUNNING/PAUSED/DISABLED/DRY) | auto_emit :464-478; worker reexecuta via control? **NÃO** — o worker clica o que foi enfileirado | se o estado mudar p/ PAUSED **depois** de enfileirar, o item já na fila ainda clica (gate só no enfileirar) |
| think floor pós-flop ≥3s | `_human_delay`→`human_timing.human_delay` (:127-141) | **não imposto nesta sessão** (turn raise 2.8s, flop check 1.9s — já reportado FASE5); piso não é hard-gate |
| 1 ação por (mão,rua) | `acted` (:365,:398) | ok |
| trava de mão FOLD/ALL_IN | `folded` (:366,:454-455) | ok (populado desde 29/11) |
| clica só na vez | `hero_turn_active` (§3) | **é a própria origem de (a)/(b)** |
| parada limpa | stop-file (:990) + Ctrl+Alt+D (:710-711) | ok (esta sessão parou limpa) |

---

## 7. LOG / TRILHA (dá p/ reconstruir a sessão só pelos logs?)

**Hoje NÃO, sozinho.** Furos:
- `shadow.observe(... result_state="PLAN")` é **sempre "PLAN"** (suprema_agente.py:416), em DRY e ARMADO →
  `decisoes.jsonl` **não distingue plano de clique executado**. A prova de clique real vive só no **stdout**
  (`CLIQUE[...] clicked:True`), que nesta sessão foi para `%TEMP%\agente_armed.out` (efêmero; preservei cópia).
- `NVT_CLICK_SHOTS` default ON (:206) mas **esta sessão não gerou PNG** em `logs/click_shots` (o vigia baseado em
  PNG ficou cego — já documentado).
- `decisoes.jsonl` loga board/rua como None em várias linhas pós-flop.
- **Só o `--dump-raw` + o stdout juntos** reconstroem a sessão. O dump cru foi o que permitiu esta auditoria —
  mas depende de flag e de caminho sem espaço (bug de argparse já visto). **Classe: `corrompe-auditoria`.**

---

## 8. AUTOMAÇÃO DE TORNEIO (fiação no loop)

Nenhum componente órfão (todos partem de `main`). Resumo (detalhe e testes no inventário):
| componente | chamado em | LIGADO? | árbitro de cursor |
|---|---|---|---|
| anti-sit-out | suprema_agente.py:1149-1151 | LIGADO, gated por control | **NÃO** (clica direto, suprema_sitout.py:95) |
| bust | :1223 | LIGADO, gated; registro roda em DRY | **NÃO** (suprema_bust.py:125) |
| rebuy (default via reentry_watcher) | reentry_watcher.py:60-63 | LIGADO, gated | SIM (click_lock) |
| add-on (default via reentry_watcher) | reentry_watcher.py:65 | LIGADO, gated | SIM |
| bounty (enriquece decisão, não clica) | suprema_state.py:780-786 | inerte sem `BOUNTY_CHIP_SCALE` (suprema_bounty.py:24) | n/a |

**Falso-positivo do add-on "15/16": CORRIGIDO na raiz** (suprema_addon.py:75-86 exige keyword OU ratio+custo;
coberto por test_suprema_addon.py). *A memória "FIX NÃO aplicado" está DESATUALIZADA.*

---

## 9. REDE DE PROTEÇÃO (por que milhares de testes não pegaram)

- **Cobertura é PAREADA, nunca a cadeia inteira:** net→state (test_suprema_net.py:57-68), state→vez
  (test_suprema_turn_gate.py:17-88), prompt→plano (test_suprema_act_jam.py), coluna (test_suprema_multi.py).
  **Nenhum teste atravessa `on_message → on_state → emit → _click_worker → clique`.** No único teste do emit
  (test_suprema_agente.py) o executor é **mockado** (:27) e o `_click_worker` real roda contra `hwnd=1` dentro de
  try/except (engolido) — a lógica que posiciona o clique **nunca é exercida**. ⇒ **NENHUM teste de fiação e2e.**
- **Vazamento de estado global / flakiness de LOTE (`corrompe-auditoria`):** sem `conftest.py` na raiz (sem autouse
  de suíte). test_suprema_agente.py:25-29 monkeypatcha globais de módulo `suprema_click.execute`/`time.sleep`; a
  fixture `_restore_click_globals` (:11-17) é band-aid por-arquivo cuja própria docstring admite que "sem restaurar,
  o mock VAZA p/ outros arquivos". Qualquer teste que troque `suprema_click.execute` sem essa fixture vaza →
  verde/vermelho ordem-dependente.
- **Headline inflado (`cosmético`):** `pytest.ini` não exclui `.claude\worktrees\`; há 13 cópias de cada
  `test_suprema_*` → "milhares de testes" é inflado por duplicatas; cobertura real é fração.

---

## INVENTÁRIO DE DEFEITOS (classificado)

| id | classe | defeito | locus (arquivo:linha) | evidência |
|---|---|---|---|---|
| **V1** | **quebra-vez** | `countdown.seat` de vilão força `hero_turn_active=False` com a vez do hero ainda aberta | suprema_state.py:235-236 | raw 22:19:43 cd.seat=1 |
| **V2** | **quebra-vez** | leitura None pós-flop sem fallback → `on_state` abstém SILENCIOSO | suprema_state.py:445-457/:544 (pré-only) + assistir_suprema.py:153-154 | 46s zero-log |
| **V3** | **quebra-vez** (sintoma) | re-validação do worker não cobre troca de RUA → clica rua stale | suprema_agente.py:304-322 | clique check-turn 22:20:09 com board já river |
| **S1** | **quebra-subida** | nvtbot_main raiz sem handler `RECUSADO:` → lock legítimo vira crash fatal | nvtbot_main.py:55-57 (vs worktree :109-111) | log "Failed to execute script" |
| **S2** | **quebra-subida** | limpezas cegas ao build FROZEN (dono ARMADO sobrevive) | iniciar_suprema.py:178; suprema_agente.py:545,:547 | RECUSADO owner=Henrique.exe pid vivo |
| **A1** | **corrompe-auditoria** | `result_state` sempre "PLAN"; clique só no stdout efêmero; sem PNG | suprema_agente.py:416,:206 | decisoes.jsonl indistinto |
| **A2** | **corrompe-auditoria** | lockfile não liberado em hard-kill + `_pid_alive` morto → mensagem mente pid | client_lock.py:121-132,:46 | — |
| **T1** | **corrompe-auditoria** | sem teste de fiação e2e; junções só testadas em pares; emit com executor mockado | test_suprema_agente.py:27 | — |
| **T2** | **corrompe-auditoria** | vazamento de global `suprema_click.execute` entre arquivos (band-aid por-arquivo) | test_suprema_agente.py:11-17,:25-29 | docstring da fixture |
| **C1** | **quebra-clique** | sit-out/bust clicam FORA do árbitro de cursor (colisão em duo/multi) | suprema_sitout.py:95; suprema_bust.py:125 | — |
| **I1** | (invariante) | think floor pós-flop ≥3s não é hard-gate | suprema_agente.py:127-141 | turn raise 2.8s |
| **X1** | **cosmético** | headline de testes inflado por worktrees | pytest.ini | 13 cópias |

**Causa-raiz dos 3 incidentes de hoje:**
- **(a) clique pós-flop fora da vez** → V3 (+ V1/V2 a montante): clique numa rua stale porque o gate liberou tarde.
- **(b) morte pós-flop** → **V1 + V2** (vez desligada pelo relógio do vilão + leitura None sem fallback).
- **(c) cockpit RECUSADO** → **S1 + S2** (crash do entrypoint em lock legítimo + limpeza cega ao frozen).

---

## DESENHO (não construção) do teste de fiação e2e que pegaria esta classe

**Nome:** `test_suprema_e2e_wiring` (offline, sem Frida, sem clique real).

**Ideia:** reproduzir o caminho inteiro `on_message → … → _click_worker` com um **gravador de cliques** no lugar do
cursor, alimentado por **sequências de frames CRUS reais** (os `.jsonl` de `--dump-raw`, inclusive o desta sessão).

**Peças:**
1. **Harness:** monta `suprema_agente` real (router, binder, click_q, worker) com 3 injeções: `C._click_sendinput`
   e `C.execute` → gravam `(ts, action, coord)` numa lista (não clicam); `suprema_action_vision.*` → retornam uma
   barra sintética fixa (coluna conhecida); `_human_delay` → 0.
2. **Entrada:** replay frame-a-frame de um `.jsonl` cru chamando `on_message(msg)` na ORDEM e com os `ts` do dump
   (relógio virtual).
3. **Asserções de FIAÇÃO (as junções, não os módulos):**
   - **vez:** para cada `prompt` real do hero no dump, houve exatamente 1 decisão enfileirada **antes** de a vez
     virar (via `countdown.seat`) — pega V1/V2 (a morte: o replay desta sessão deve FALHAR aqui hoje).
   - **rua:** a ação clicada carrega a MESMA rua/board do frame que a originou — pega V3 (clique em rua stale).
   - **1 ação/rua, trava de fold** — pega re-clique.
   - **sem clique sem vez:** zero cliques enquanto `hero_turn_active=False`.
4. **Regressão de SUBIDA (separado, `test_suprema_bringup_frozen`):** simula cmdline FROZEN
   (`Henrique.exe suprema-agente`) e afirma que `_cleanup_stale`/`_kill_other_agents` o reconhecem, e que um
   `ClientBusy` vira **saída limpa** (não `Failed to execute script`) — pega S1/S2.
5. **Higiene da rede:** `conftest.py` na raiz com autouse que isola globais (`suprema_click.execute`,
   `screen_count`, `click_arbiter`, `logs/`), e `pytest.ini` excluindo `.claude\worktrees\` — mata T2/X1.

**Oráculo de ouro:** o próprio `suprema_raw.jsonl` desta sessão vira fixture — o teste de vez deve reprovar com o
código atual (prova a captura do defeito) e passar após o conserto que a Camille homologar.

---

*Fim. Nenhum arquivo de produção alterado; nenhum build/agente executado. Verificação seção por seção no remoto;
ordem de conserto é do Eduardo, após o inventário.*
