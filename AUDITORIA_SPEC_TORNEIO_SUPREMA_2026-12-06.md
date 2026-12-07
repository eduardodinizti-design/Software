# Auditoria + Spec — Torneio ATUAL da Suprema (agente de produção A1)

**Operação:** OP-1 / P-5 (ordem do Eduardo 06/12 22:17) — SÓ DOCS (levantamento de estado + spec de lacunas).
**Branch:** `next/op-p5-suprema-audit` — **base `5c43d7a`**.
**Produção:** byte-idêntica (nenhum `.py` alterado; este é o único arquivo novo).
**Escopo:** como o Henrique lida HOJE com o torneio em curso na Suprema, ponta a ponta, e o que falta para cobrir o torneio ATUAL sem armar nada.

> **LEI aplicada:** nenhum valor/size/threshold inventado. Onde a decisão não é mecânica → **[DECISÃO DO EDUARDO]**. Onde exige captura/validação na máquina dele → **[ETAPA VIVA]**. Nada aqui arma nada.

---

## 0. Método e evidência

Leitura do caminho vivo de produção a partir de `5c43d7a`, cruzada com a memória de sessões anteriores. Arquivos-fonte auditados (todos sob `C:/NVT_NEXT/wt-p5`):

- `suprema_agente.py` (1250 ln) — o processo único, 1 hook de rede, que **decide + clica + salva H2N** + sobe todos os vigias.
- `suprema_net.py` (299) — ponte de rede (hook SSL_read / SSL_read_ex), extrator JSON, diagnóstico de mute.
- `suprema_state.py` (729) — percepção (`SupremaTable`, `to_table_state`, `advise_from_suprema`).
- `assistir_suprema.py` (252) — fiação percepção→cérebro→plano (`make_on_state`, `decide_and_plan`, `_SpotGate`).
- `suprema_act.py` (242) — planejador de ação (`plan_action`).
- `suprema_action_vision.py` (305) — detector por visão da barra de ação + roteamento de clique.
- `suprema_icm_stage.py` (240) — auto-estágio ICM/bolha.
- `suprema_bounty.py` (178) — caça de bounty PKO.
- `reentry_policy.py` + `reentry_watcher.py` — núcleo + laço de re-entrada (rebuy + add-on).
- `suprema_addon.py` (293), `suprema_rebuy.py` (85), `suprema_sitout.py` (99), `suprema_bust.py` (128), `suprema_registro.py` (124), `suprema_results.py`, `suprema_multi.py` (216), `suprema_tile_binder.py` (395), `suprema_lobby_guard.py` (66).
- `iniciar_suprema.py` (719) — launcher Wizard que sobe o agente.
- `research/suprema_cocos/FINDINGS_SUPREMA.md`, `SUPREMA_PROTOCOL.md`.

---

## 1. Arquitetura do caminho vivo (A1)

Um só processo (`suprema_agente.py`), um só hook Frida por cliente (trava anti-injeção-dupla, `suprema_net.run_live:178-192`), fundindo **percepção + decisão + clique + H2N** porque o `run_live` só deixa 1 hook por cliente (`suprema_agente.py:1-8`).

```
SSL_read / SSL_read_ex (Frida, READ-ONLY)        suprema_net._AGENT:131-163
   └─ JsonFrameExtractor (reassembla JSON)        suprema_net.py:20-99
       └─ on_message(msg)                          suprema_agente.py:857
            ├─ SupremaRouter.feed_json (por roomID) suprema_multi (1 estado/cérebro/builder por sala)
            ├─ SupremaHandBuilder.feed → H2N (.txt) suprema_agente.py:871, 846
            └─ on_state(table) = make_on_state      assistir_suprema.py:143
                 ├─ _SpotGate (anti-flicker)         assistir_suprema.py:70-117
                 ├─ suprema_icm_stage.decide_for_table (auto ICM/bolha) :162
                 ├─ advise_from_suprema (cérebro)     suprema_state.py:569
                 ├─ plan_action (plano gated p/ legais) suprema_act.py:113
                 ├─ advice_hook (sombra: anti-colisão duo + anti-spew + range-bet) :747
                 └─ auto_emit → ENFILEIRA no click_q  suprema_agente.py:325, 422
                      └─ _click_worker (1 thread, 1 clique/vez) suprema_agente.py:143
                           ├─ lobby_guard (não clica no Lobby)     :186
                           ├─ action_vision.preclick_allows (abstém se UI errada/ausente) :224
                           ├─ route_click_screen (FOLD/CALL por visão) :241
                           ├─ re-validação anti-stale (mão mudou / to_call subiu) :260
                           └─ click_lock + C.execute / _click_sendinput :286
```

Vigias paralelos (threads daemon, todos gated por `BotControl.execution_allowed()` = RUNNING):
- **Re-entrada unificada** (rebuy + add-on) — `suprema_agente.py:937`, `reentry_watcher.watch_suprema_reentry`.
- **Anti-sit-out** — `:1074`, `suprema_sitout.sitout_watch` (OCR do botão "Estou de volta").
- **Bust** — `:1086`, `suprema_bust.bust_watch` → clica SAIR + registra resultado + galeria de prêmios.
- **Mute watchdog** — `:1014`, classifica hook_dead vs parser (`classify_mute:505`).
- **Guardião de quedas** (alarme de crash) — `:919`.
- **Estado vivo p/ alarmes** (`estado_suprema_<pid>.json`) — `:1164`.
- **Shadow mode** (registra toda decisão) — `:676`.

**Default = DRY** (observa + salva H2N + loga o plano, NÃO clica). `--armed`/checkbox "Armar" → RUNNING. O launcher (`iniciar_suprema.py`) exige a **Suprema já aberta numa mesa** e lê o flag `suprema_armed` só no início (`iniciar_suprema.py:563, 10-11`).

---

## 2. Estado atual — o que JÁ cobre o torneio ponta a ponta

Com o Henrique **sentado numa mesa** do torneio em curso, com evidência no código:

| Função | Estado | Evidência |
|---|---|---|
| **Percepção de rede** (TLS descriptografado, multi-instância por PID) | OK | `suprema_net.run_live:168`, hooks SSL_read **e** SSL_read_ex (:146-163 cobre libs que leem por read_ex) |
| **Decisão pré-flop** (mesmo cérebro/ranges do OCR/protobuf; ranges do Eduardo têm prioridade) | OK | `suprema_state.advise_from_suprema:569`, `assistir_suprema.load_advisor:35` (EDUARDO→PACK→DEEP) |
| **Decisão pós-flop** (motor pós-flop real, não lógica pré) | OK (shadow) | `suprema_state.py:596-647` — `advise_postflop` + `postflop_sizing.enforce`; `validated=False` (heurístico até homologar) |
| **Auto-estágio ICM/bolha** (sente a bolha de ITM; chip-EV→ICM) | OK (default-on) | `suprema_icm_stage.classify_stage:118`, fiação `assistir_suprema.py:162`; banner `suprema_agente.py:1205` |
| **Caça de bounty PKO** (auto-detecta PKO pelo stream, injeta cabeça por vilão no call-off) | OK **se calibrado** | `suprema_state.py:582-595`, `suprema_bounty.hunt:168`; auto-calibra via `scale_from_state` (depende de stack inicial detectado) |
| **Clique** (cursor físico SendInput, think-time humano, 1 ação/vez, anti-thrash por mão/rua) | OK | `_click_worker:143`, `_human_delay:126`, trava `acted`/`folded` em `auto_emit:320-393` |
| **Clique por VISÃO** (acha a barra de ação na coluna certa; abstém se UI ausente/errada) | OK p/ **FOLD/CALL** | `action_vision.route_click_screen:230`, `preclick_allows:285` |
| **Re-validação anti-stale** (aborta CALL/CHECK/RAISE/ALL_IN se a mão mudou ou entrou raise/shove) | OK | `_click_worker:260-278`, `_live_snap:733` |
| **Salvar mãos H2N** (fecha o gap da auditoria: operador não gravava hand history) | OK | `SupremaHandBuilder → HandAccumulator('SupremaPoker') → HandTextSink`, `suprema_agente.py:846`; re-valida saldo 0 (`SaveStats:74`) |
| **Mãos observadas** (sem hero, pós-bust) → sink separado p/ stats de vilão | OK | `observed_sink`/`observed_acc`, `suprema_agente.py:662, 832` |
| **Re-entrada: ADD-ON** (sempre que ofertado — +EV, play money) | OK (com ressalva, §3) | `reentry_policy._policy_addon:124`, `reentry_watcher:85` |
| **Re-entrada: REBUY** (simples, gated: ≤40bb, ≥50bb de volta, 1 auto/torneio, PKO-only default) | OK | `reentry_policy._policy_rebuy:129`, `ReentryConfig:43` |
| **Anti-sit-out** (OCR "Estou de volta", não por cor) | OK | `suprema_agente.py:1074`, `suprema_registro.find_estou_de_volta:102` |
| **Vigia de bust** → clica SAIR + registra resultado + print da galeria (só resultado importante) | OK | `suprema_agente.py:1086-1155`, `_resultado_importante:1117` |
| **Multi-mesa** (roomID→coluna por visão do ID no feltro; tile=1 torneio) | OK p/ FOLD/CALL | `suprema_multi.SupremaRouter`, `suprema_tile_binder.TileBinder`, `_room_index:712` |
| **Mute watchdog** (distingue hook morto de parser travado; escala a cada 60s) | OK (só AVISA) | `classify_mute:505`, `_mute_watchdog:1014` |
| **Parada limpa** (quiesce→drain→unload→detach; relança sem fechar a Suprema) | OK | `suprema_net.py:280-296`, `_clean_stop:626`, stop-file `:905` |
| **Limpeza de órfãos na largada** (hook único; nunca mata irmão do duo) | OK | `_kill_other_agents:462`, `_should_kill_agent:443` |

**Resumo honesto:** da mão sentada até o bust, o laço **decide→clica→salva→re-entra→sai** está completo e armável para **FOLD/CALL em qualquer layout** e para **raise/all-in/check em MESA ÚNICA mapeada**. As lacunas ficam (a) nos cliques multi-passo sob tiling, (b) na entrada/saída do torneio pelo lobby (registro/grade), e (c) em robustez de calibração/percepção. Detalhado abaixo.

---

## 3. Lacunas reais para cobrir o torneio ATUAL

Priorizadas. Cada uma com evidência e cruzamento com outras frentes (para NÃO duplicar).

### P0-1 — RAISE / ALL-IN / CHECK "morrem" sob tiling (sem coluna) → ABSTÉM
**O quê:** o roteamento por visão (`route_click_screen:230`) só devolve ponto para **FOLD e CALL** (clique único); RAISE/ALL_IN (multi-passo, abre painel) e CHECK (rótulo ambíguo em 2 botões) **não são roteados**. No `auto_emit`, quando a coluna não é localizada (`ri is None`) e a ação **não** é FOLD/CALL, o agente **abstém** (`suprema_agente.py:381-385`). Em mesa única mapeada o raise vai pela fração do executor (`C.execute`), que já teve clique no preset errado (bug provado `*_check.png`).
**Impacto:** em multi-mesa real (o alvo das "4 telas"/duo), todo raise/3bet/shove de valor pode virar abstenção = passividade cara. É o "raise que morre" da memória (`nvt-suprema-duo-raise-visao-0612`).
**Evidência de que NÃO está nesta base:** `grep` por `_raise_by_vision`/`route_raise` em `suprema_*.py` → **sem matches**. A memória registra um FIX `_raise_by_vision` (re-detecta painel→preset→Confirmar) datado 06/12, que **não existe em `5c43d7a`**.
**Cruzamento:** é frente própria (não é O-1..O-5). Spec em §5 (S-1).

### P0-2 — Registro / entrada / grade NÃO estão no caminho vivo do agente
**O quê:** o agente e o launcher **assumem o Henrique já sentado**. `iniciar_suprema.py` exige "a Suprema aberta numa mesa" (`:10-11, 531-537`) e não chama registro. `suprema_registro.py` tem só **detectores puros** (`classify_registration:92`, `centered_pill:75`) — **nada no pipeline os invoca**. Não há inscrição automática, nem "Entrar" no torneio iniciado, nem leitura da grade do dia dentro do agente.
**Impacto:** "ponta a ponta" do torneio (registrar → entrar → jogar → bustar → re-registrar no próximo) tem as **pontas** fora do agente.
**Cruzamento (NÃO duplicar):** **O-5** (grade única + `grind_planner`) e **O-3** (bust→grade, fail-safe `club_grid`) já endereçam o lado da **grade/agenda e do re-registro pós-bust**. A lacuna A1 remanescente é **a mão-de-obra de clique do registro** (usar `suprema_registro` para Registrar/Entrar com segurança laranja≠vermelho). Spec S-5 depende de O-5/O-3 — **gate**.

### P1-1 — ADD-ON: falso-positivo por ratio (`_RATIO_RE`) — FIX não aplicado
**O quê:** `detect_addon` considera o drawer presente se há keyword de add-on **OU** o padrão "Entradas X/Y" (`suprema_addon.py:20, 115`). O regex `\d[.\d]*\s*/\s*\d[.\d]*` casa também com contadores do painel (ex.: "15/16"). A detecção final exige **também** um botão vermelho na faixa direita (`detected=bool(sig and btn)`, `:119`), o que mitiga, mas o risco permanece (memória `nvt-addon-falso-positivo-ratio-0212`: dispara em "15/16"; **FIX NÃO aplicado → add-on manual**).
**Impacto:** add-on automático pode disparar fora de hora (ou é deixado manual por segurança, perdendo +EV).
**Cruzamento:** **O-1** é o *launcher* `--addon` (wiring de subir o vigia), **não** o fix do falso-positivo. O reforço da assinatura é frente própria. Spec S-3.

### P1-2 — Re-entrada: FASE e FORMATO ainda são proxy frágil
**O quê:** o `_reentry_state_fn` do agente devolve `format` por **regex no NOME do torneio** (`suprema_agente.py:941`, `bounty|pko|mystery|knockout|ca[çc]a|\bko\b`) e **não** devolve `phase`. Logo o gate de fases tardias do núcleo (`reentry_policy.rebuy_block_phases`, `:54, 162-164`) **nunca barra** (phase sempre None) e o `rebuy_pko_only` depende do nome do cadastro.
**Impacto:** rebuy pode disparar perto da bolha/ITM (onde "não vale") e o PKO-only erra se o nome não bate.
**Cruzamento (NÃO duplicar):** **O-2** já redesenha a re-entrada com **N3 = fase do campo REAL via `mtt_rank`** (não proxy). Esta lacuna é **exatamente** o que O-2/N3 fecham → **apenas referenciar**; spec S-6 é "consumir o `phase`/`format` reais de O-2/N3 no `state_fn`".

### P1-3 — Caça de bounty depende de stack inicial DETECTADO
**O quê:** sem `BOUNTY_CHIP_SCALE` calibrado (default None, `suprema_bounty.py:24`), a caça não estima (`note='SEM_CALIBRACAO'`, nunca chuta). A auto-calibração (`scale_from_state:156`) precisa de `base` (kodata) **e** `starting_stack`; o stack inicial vem de detecção pelo menor `avgStack` (nível 1 = exato) ou estimativa ruidosa (`resolve_starting_stack:141`, `est_starting_stack:127`).
**Impacto:** se o torneio atual não expõe a base/stack inicial cedo, o Henrique joga PKO **sem** o desconto de equity do bounty (chip-EV + nome), perdendo o ajuste de caça do alvo curto coberto.
**Cruzamento:** parcialmente ligado a O-2/N3 (percepção de campo). Spec S-4 = **[ETAPA VIVA]** confirmar que base+ss chegam no torneio atual; senão expor `--starting-stack`/`--head-fraction` (já existem, `suprema_agente.py:555-558`).

### P1-4 — Hook mudo (hook_dead): só AVISA, sem auto-recuperação
**O quê:** quando o cliente lê por um caminho que o hook perde, o watchdog classifica `hook_dead` (0 bytes crus) e **manda reabrir a Suprema** (`classify_mute:520-522`) — o auto-re-attach foi **revertido** porque re-injetar não traz dados (`suprema_net.py:263-267`). O c1 ficou ~2h mudo (memória).
**Impacto:** numa sessão longa de torneio, uma conta pode ficar congelada (sit-out/bust) sem intervenção.
**Cruzamento:** nenhuma frente ativa fecha isso. Causa-raiz **em investigação** (documentado no código). Spec S-7 = **[ETAPA VIVA]** instrumentar/decidir política de reabrir automático **[DECISÃO DO EDUARDO]** (reabrir sozinho a Suprema é intrusivo).

### P2-1 — Cobertura pré-flop `vs_limp` (lacuna do cérebro, compartilhada)
**O quê:** a Suprema usa o mesmo `PreflopAdvisor`; `vs_limp` é o gap #1 de cobertura pré-flop conhecido (memórias `nvt-padrao-de-jogo-henrique`, `nvt-suprema-agente-producao`). No campo mole da Suprema (muitos limpers) isso é frequente.
**Impacto:** spots com limpers podem cair em teoria mais próxima (LEI "nunca abstém") sem range dedicada de iso/limp-behind calibrada.
**Cruzamento:** é cérebro (não Suprema). Spec S-8 = só **sinalizar** e referir à frente de cobertura pré-flop; não é trabalho de A1.

### P2-2 — Ordem de coluna L↔R (binder) não validada ao vivo no tiling real
**O quê:** `_room_index`/`RoomOrder` ancoram por visão do ID; sem mapa de visão em 2+ mesas o agente **abstém** (`suprema_agente.py:724-731`) — correto e seguro, mas significa que o tiling multi-mesa real ainda **não foi validado DRY** (memória `nvt-suprema-multitable-4telas`: "falta DRY L→R").
**Impacto:** em layouts [Lobby | mesa | mesa] a coluna errada = clique no Lobby (já blindado por abstenção). O custo é abstenção, não erro.
**Cruzamento:** liga-se a P0-1 (visão destrava tiling). Spec S-2 = **[ETAPA VIVA]** sessão DRY multi-mesa.

### P2-3 — Pós-flop em `validated=False` (shadow heurístico)
**O quê:** toda recomendação pós-flop da Suprema sai `validated=False` (`suprema_state.py:626`) — motor pós-flop real, mas ainda não homologado para a Suprema. Idem sombras pendentes (anti-spew, range-bet, cheap-defense, anti-colisão duo — `suprema_agente.py:760-823`).
**Impacto:** o Henrique **joga** o pós-flop (não abstém), mas sem o selo de homologação; as sombras não influem.
**Cruzamento:** frente de homologação pós-flop (fora de A1). Spec S-9 = sinalizar.

---

## 4. Mapa de "não duplicar" (o que outra frente já cobre)

| Lacuna | Já endereçada por | A1 remanescente |
|---|---|---|
| Grade/agenda + re-registro pós-bust | **O-5** (grade única + `grind_planner`), **O-3** (bust→grade, `club_grid`) | mão-de-obra de clique do registro (S-5) |
| Fase/formato reais p/ re-entrada | **O-2** + **N3** (fase via `mtt_rank`, campo real, não proxy) | consumir `phase`/`format` no `_reentry_state_fn` (S-6) |
| Launcher do add-on | **O-1** (`--addon`) | fix do falso-positivo por ratio (S-3) |
| Painel/resultado do torneio | **O-4** (painel cartão), `suprema_results`/galeria (já no agente) | — |
| vs_limp (cérebro) | frente de cobertura pré-flop | só sinalizar (S-8) |

**Lacunas SEM frente ativa (próprias de A1):** P0-1 (raise por visão), P1-1 (ratio add-on), P1-4 (hook mudo), P2-2 (DRV tiling), P2-3 (homologação pós-flop).

---

## 5. Spec de fechamento (em ordem, com gates)

> Nada abaixo é implementação; é o roteiro. Sizes/thresholds: nenhum inventado — herdar dos existentes ou **[DECISÃO DO EDUARDO]**.

### S-1 — Roteamento por VISÃO de RAISE/ALL-IN (e CHECK) — **P0-1** (prioridade máxima)
- **Objetivo:** destravar o clique multi-passo sob tiling/sem-coluna, sem depender do OCR do ID.
- **Desenho (mecânico, segue o que já existe):** estender o caminho da visão para, quando a ação é RAISE/ALL_IN: achar a `ACTION_BAR` (centro de "Aumentar"/"Apostar" via `action_vision`), clicar → re-detectar o `BET_PANEL` (já classificado, `detect_action_ui:154`) → escolher o preset/slider correspondente ao `plan.chips`/`preset` (de `plan_action`) → "Confirmar" (laranja à direita, já nomeado `targets['confirm']`). Para CHECK em 2 botões: desambiguar por cor/posição antes de liberar o clique único.
- **Gate 1 (bloqueante):** **[ETAPA VIVA]** capturar a barra REAL "Desistir/Pagar/Aumentar" na vez do herói e o painel aberto — a `LIMITAÇÃO HONESTA` registrada (`suprema_action_vision.py:24-27`) diz que não há fixture limpo da `ACTION_BAR`; `confident` para raise exige fixture real.
- **Gate 2:** manter FAIL-SAFE atual (abster se não enxergar) — nunca clicar preset às cegas.
- **Dependência:** nenhuma; é o item que mais amplia a cobertura armável.

### S-2 — Validação DRY do tiling multi-mesa (L↔R) — **P2-2**
- **[ETAPA VIVA]** sessão DRY com 2–4 mesas: conferir `room_index`/`n_rooms` vs a tela, ordem de coluna e que o Lobby não vira coluna 0. Pré-requisito de confiança para armar S-1 em multi-mesa.

### S-3 — Endurecer a assinatura do ADD-ON (matar o falso-positivo "X/Y") — **P1-1**
- **Desenho:** exigir keyword de add-on/re-entrada como sinal **primário**; o ratio "Entradas X/Y" só como **reforço** quando acompanhado da keyword OU do contexto de drawer (não sozinho). Manter a exigência do botão vermelho.
- **[DECISÃO DO EDUARDO]:** qual o critério mínimo aceitável (keyword obrigatória? teto de custo no clique já existe em `addon_max_cost`).
- **Gate:** fixture do drawer real vs painel com "15/16" (regressão).

### S-4 — Confirmar calibração de bounty no torneio atual — **P1-3**
- **[ETAPA VIVA]** verificar que `bounty_base` (kodata) e `starting_stack` (nível-1 por `avgStack`) chegam cedo no torneio ATUAL. Se não → documentar o uso de `--starting-stack`/`--head-fraction` (já existem) como override.
- Sem decisão de valor (o scale é derivado da estrutura, `scale_from_structure:34`).

### S-5 — Mão-de-obra de clique do REGISTRO / ENTRAR — **P0-2** (gate: O-5/O-3)
- **Desenho:** novo vigia (ou passo do launcher) que, a partir da grade (O-5 `grind_planner`) e do gatilho de bust→grade (O-3), abre o modal "Detalhes de Mesas", usa `suprema_registro.classify_registration` (laranja="Registrar"/"Entrar", vermelho="Desregistrar" = NUNCA clicar) e confirma com verificação-por-RESULTADO.
- **Gate (bloqueante):** depende de O-5 e O-3 ratificados (não duplicar a grade). **PARA aqui** até O-5/O-3 definirem a interface (qual torneio, quando).
- **[DECISÃO DO EDUARDO]:** política de inscrição/bankroll (já existe memória `visualpilot-politica-inscricao-bankroll`) — re-registro automático pós-bust sim/não e limites.

### S-6 — Consumir FASE/FORMATO reais na re-entrada — **P1-2** (gate: O-2/N3)
- **Desenho:** `_reentry_state_fn` passa a devolver `phase` (de `mtt_rank`/N3) e `format` real; o núcleo `reentry_policy` já tem os gates prontos (`rebuy_block_phases`, `rebuy_pko_only`). Trabalho = **fiação**, não lógica nova.
- **Gate:** O-2/N3 entregues.

### S-7 — Política para hook mudo (hook_dead) — **P1-4**
- **[ETAPA VIVA]** instrumentar a frequência/condição real do hook_dead no torneio longo.
- **[DECISÃO DO EDUARDO]:** reabrir a Suprema automaticamente (intrusivo) vs. só alarme sonoro (hoje). Sem decisão, mantém-se o aviso escalado atual.

### S-8 — Cobertura pré-flop `vs_limp` — **P2-1** (fora de A1)
- Apenas **sinalizar** à frente de cobertura pré-flop (cérebro). Não é trabalho do agente Suprema.

### S-9 — Homologar o pós-flop da Suprema (sair do `validated=False`) — **P2-3** (fora de A1)
- Sinalizar à frente de homologação pós-flop; inclui armar as sombras hoje passivas (anti-spew, range-bet, cheap-defense).

**Ordem recomendada de execução:** S-1 → S-2 (destrava o maior EV armável e valida o tiling) → S-3/S-4 (robustez de re-entrada/bounty) → S-6 (assim que O-2/N3 chegam) → S-5 (assim que O-5/O-3 chegam) → S-7 → S-8/S-9 (outras frentes).

---

## 6. Resumo executivo

- **Já ponta a ponta (sentado→bust):** decisão pré/pós-flop (pós em shadow), auto-ICM/bolha, caça de bounty (se calibrado), clique humano com re-validação anti-stale, H2N + mãos observadas, re-entrada (add-on/rebuy gated), anti-sit-out, bust+resultado+galeria, multi-mesa por visão, mute-watchdog e parada limpa. **Armável hoje:** FOLD/CALL em qualquer layout; raise/all-in/check em **mesa única mapeada**.
- **Lacunas próprias de A1 (sem outra frente):** **P0-1** raise/all-in por visão (o maior buraco de EV sob tiling; o FIX `_raise_by_vision` da memória **não está** em `5c43d7a`); **P1-1** falso-positivo do add-on por ratio; **P1-4** hook mudo sem auto-recuperação; **P2-2** DRY do tiling; **P2-3** homologação pós-flop.
- **Já cobertas por outras frentes (não duplicar):** grade/registro pós-bust → **O-5/O-3**; fase/formato reais da re-entrada → **O-2/N3**; launcher add-on → **O-1**; painel → **O-4**; vs_limp → cérebro.
- **Pontos [DECISÃO DO EDUARDO]:** critério da assinatura do add-on (S-3); política de inscrição/re-registro pós-bust (S-5); reabrir Suprema no hook mudo (S-7).
- **Pontos [ETAPA VIVA]:** fixture real da barra de ação p/ raise (S-1); DRY multi-mesa (S-2); calibração de bounty no torneio atual (S-4); frequência do hook mudo (S-7).

**Nenhum `.py` alterado; produção byte-idêntica à base `5c43d7a`.**
