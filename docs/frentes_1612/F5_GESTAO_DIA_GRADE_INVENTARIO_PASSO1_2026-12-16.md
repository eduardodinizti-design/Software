# F5 — Gestão do Dia / Grade (Módulo 1) · Passo 1: inventário + spec (read-only)

**Despacho:** Camille — F5 (frente paralela, worktree própria `frente/f5-gestao-dia-grade`). Passo 1 = **inventário + spec, SEM código**. Cobrir: como a grade entra hoje; o que a Grade do Dia do cockpit já faz; mecânica de registro na Suprema (registro PRÉVIO é possível? o que o cliente expõe?); conserto do print de FT (recorte → tela cheia); spec das regras de priorização (máx. 4 telas, janela de registro, "reta segura" até cair a vaga); métricas dia/semana/mês.

**Escopo/dono (Regra 9):** superfície = **gestão do dia/grade (spec)**. **Cerca:** NÃO toca o agente (`suprema_agente`), NÃO toca o tracker (F2), NÃO toca decisão/clique. Só LÊ código e logs. (Aviso do despacho: existe uma branch não-mergeada `frente/f2-cockpit-tracker`; este inventário descreve o cockpit CANÔNICO atual desta worktree, não conta com ela.)

**Natureza:** nenhum código alterado. Tudo abaixo aponta ponto exato (arquivo:linha) para o Eduardo aprovar o passo 2.

---

## 0. Mapa das peças (quem faz o quê)

| Peça | Papel | Pureza |
|---|---|---|
| `grade_do_dia.py` | Loader/validador **fail-safe** da grade ESTÁTICA (`grade_do_dia.json` = lista) → alimenta `grind_planner` | puro I/O validação |
| `grind_planner.py` | **DECISÃO** pura: o que registrar / quando parar (orçamento, stop-loss, janela, teto simultâneas). Não clica, não lê relógio | 100% puro |
| `grade_store.py` | **MODELO DE DADOS** persistente (JSON atômico) do CICLO DE VIDA de cada torneio do dia + janela de operação + MODELOS recorrentes + TIME CHIP | puro quanto ao relógio (`now` injetado) |
| `suprema_grade_online.py` | **IMPORTAÇÃO** da grade oficial da Suprema via API pública pokerbyte (busca + normalização) | núcleo puro; I/O de rede isolado/injetável |
| `grade_runner.py` | **RUNNER**: executa a grade (DRY por default; clique real só ARMADO + gate). Compõe `registrar_armado.py` | núcleo puro `run_tick`; I/O no loop |
| `registrar_armado.py` | Orquestrador do REGISTRO real (OCR cartão→Registrar→Entrar), gated por `BotControl` | vivo (clica, atrás de gate) |
| `suprema_registro.py` | Detectores PUROS de visão do modal de registro Suprema (cor do pill) | puro visão |
| `painel_cockpit.py` | Servidor HTTP headless; endpoints `/api/grade*`, `/api/templates*`, `/api/galeria*` | servidor |
| `suprema_galeria.py` | **PRINT de premiação/FT** (`save_prize_shot`), engatado no `on_bust` | puro salvo relógio/disco |
| `mtt_rank.py` | Percepção de FASE do torneio (FT/bolha/ITM) a partir do broadcast | puro |
| `alarmes.py` | Alarmes SONOROS (FT/ITM/CRASH/QUEDA) — **não** é o print | tolerante |

**Achado de contexto (honesto):** NÃO há nenhum log vivo de execução de grade/registro (`grep` por `GRADE`/`registrar_armado`/`REGISTRO ANTECIPADO`/`premio_` em `logs/` = vazio; `logs/grade.json` e `logs/premios/` ausentes). Ou seja: o runner da grade e o registrador **nunca rodaram armados de verdade** nesta árvore — coerente com o estado "DRY/pendente de validação ao vivo" declarado no próprio código.

---

## 1. Como a GRADE entra hoje (fontes, formato, import)

Há **duas fontes** que convergem no `grade_store`:

### 1a. Grade estática manual — `grade_do_dia.json`
- Formato (ver `grade_do_dia.example.json`): LISTA de `{id, start "HH:MM", buyin_bb, reg_opens?, club?}`.
- `grade_do_dia.load_grade(path)` valida **fail-safe**: entrada inválida vira `errors`, nunca corrige/inventa; `id` duplicado é erro (`grade_do_dia.py:84-114`). Sai normalizada (`start`, `reg_opens_min`) pronta p/ `grind_planner.due_to_register`.
- Observação: este é o formato "BB/fichas" legado do piloto PPPoker; é **independente** do `grade_store` (o store tem schema próprio, mais rico — §2).

### 1b. Import automático da Suprema (site oficial) — `suprema_grade_online.py`
- API pública SEM login: `GET https://api.pokerbyte.com.br/mtt/list/106/all/AAAA-MM-DD/guaranteed/desc` (106 = liga Suprema) → `{"data":[...]}` (`suprema_grade_online.py:29`).
- Cada linha traz: `name, date(ISO UTC início), late(ISO UTC fim do reg), buyin(R$), guaranteed(GTD), type(NLH/PLO5/PLO4), isKO, stack, tournament(série), status`.
- `normalize_row` (puro) → dict pronto p/ `grade_store`: converte UTC→Brasília fixo UTC-3 (`TZ_BRASILIA`, `suprema_grade_online.py:33`), `time`/`date`, `late_reg`, `band` (MICRO ≤40 / LOW 41..80 / ACIMA, decisão Eduardo 15/12, `band_for` l.40-50), `serie` (prefixo `#` no nome, `is_serie` l.53-58), `source="suprema_online"`, `imported=True`.
- **Trava de segurança no import:** `auto_join=False` por padrão (`suprema_grade_online.py:136`) — importa em modo PLANEJAMENTO; nada entra sozinho. O Eduardo liga "Participar automaticamente" manualmente nos escolhidos (teto de 4 = escolha manual).
- Torneio sem horário de início válido é **DESCARTADO com motivo** (reportável), nunca chutado (`normalize_row` l.94-96).
- `build_grade(date)` nunca explode: falha de rede/JSON → `{ok:False, error}` (`fetch_raw` l.162-179).

### 1c. Como as duas entram no store
- `grade_store.import_day(date, items)` (`grade_store.py:344-395`) é **idempotente e NÃO-destrutivo com o planejamento manual**: casa torneio novo com existente por `(platform, tournament_id)` OU `(platform, name, time)`; se casou **preserva** seleção manual/edições/status/progresso e só COMPLETA campos informativos vazios (`_IMPORT_FILL`, l.341-342); importado que sumiu da grade nova E intocado → removido (a grade se "limpa" a cada import); os novos entram via `add`.
- MODELOS recorrentes (`add_template`/`apply_templates`, l.412-500): um MODELO (estrutura fixa + `recur` daily/weekdays/weekend/lista-weekdays) materializa uma OCORRÊNCIA nova por dia, idempotente (casa por `template_id+date`). É assim que "a grade se reaproveita dia após dia".

---

## 2. O que a GRADE DO DIA do cockpit já faz (endpoints/fluxo)

Servidor stdlib em `127.0.0.1` (`painel_cockpit.py`, `_CockpitHandler`). Endpoints de grade (cabeçalho documentado l.23-26):

| Método/Rota | Handler | Faz |
|---|---|---|
| `GET /api/grade?date=` | `_grade_payload` (l.630) | `{window, tournaments, summary}`. Aplica `apply_templates` (materializa recorrentes) + `compute_states(date, now)` + `list_annotated` (estados + `reg_eta`/`entry_eta`/`waiting_table` do time chip) antes de listar. Passa contagem VIVA de telas. |
| `POST /api/grade` | `_grade_add` (l.800) | adiciona torneio → `{id}` |
| `PUT /api/grade/<id>` | `_grade_update` (l.809) | mescla campos |
| `DELETE /api/grade/<id>` | `_grade_remove` (l.818) | remove |
| `POST /api/grade/import {date?}` | `_grade_import` (l.827) | puxa a grade oficial (pokerbyte) e despeja no store preservando o manual |
| `POST /api/grade/window {date,start,end}` | `_grade_set_window` (l.907) | define janela de operação do dia |
| `POST /api/grade/apply {date?}` | `_grade_apply` (l.896) | materializa AGORA os modelos recorrentes do dia |
| `GET/POST/PUT/DELETE /api/templates[/<tid>]` | `_tpl_*` (l.858-893) | CRUD de MODELOS reutilizáveis |

**Tolerância projetada:** `_grade_store()` (l.600) importa `grade_store` de forma defensiva — módulo/método ausente ou qualquer erro no read → **forma vazia** `{"window":{},"tournaments":[],"summary":{}}` (l.597); escrita indisponível → 500 via RuntimeError. O servidor nunca cai por causa da grade.

**Ciclo de vida exposto ao HTML** (`grade_store.STATUSES`, l.28-46): `PROGRAMADO → AGUARDANDO → PROXIMO → INICIANDO → EM_EXECUCAO → FINALIZADO`, mais TIME CHIP (`REGISTRADO`, `AGUARDA_MESA`) e overrides (`CANCELADO/NAO_ENCONTRADO/FALHA/IGNORADO`). `compute_states` nunca reescreve terminal, override manual (`mark`), nem progresso do runner (`_RUNNER_HELD`).

**Lacuna de display (para o passo 2):** o cockpit NÃO tem hoje uma visão de **registro antecipado em curso** nem contagem explícita de "vagas usadas/livres" como painel — o dado existe (`waiting_table`, `_tables_active()`) mas não há card dedicado "fila de registro / reta segura". Candidato natural ao passo 2.

---

## 3. Mecânica de registro na Suprema — registro PRÉVIO é possível? O que o cliente expõe?

### 3a. O que o SITE/API expõe (planejamento)
- `late` (fim do registro) vem da API → vira `late_reg` na grade. Abertura do registro **NÃO vem** na API (`reg_time=""`, `suprema_grade_online.py:119`). Logo, "quando o registro ABRE" não é observável pelo site; só o FECHAMENTO (`late_reg`).

### 3b. O que o CLIENTE (jogo) expõe — detectores puros em `suprema_registro.py`
No rodapé do modal "Detalhes de Mesas" há **UM** botão central cuja **COR carrega o estado** (os 3 ficam na mesma posição):
- **LARANJA** central = ação clicável: "Registrar" (antes de inscrever) **OU** "Entrar" (torneio já iniciado, já inscrito) — visualmente iguais; quem distingue é a FASE do chamador, nunca o texto (OCR do pill é ruim). → `classify_registration` devolve `actionable` (`suprema_registro.py:92-99`).
- **VERMELHO** central = "Desregistrar" (JÁ inscrito, torneio não iniciado) → `registered`. **NUNCA clicar** (cancela a inscrição!).
- Segurança = cor (laranja≠vermelho) + verificação por RESULTADO (register vira vermelho; enter fecha o modal).

**Conclusão (item 3): registro PRÉVIO é possível e detectável.** O pill VERMELHO "Desregistrar" presente ANTES do início prova que a Suprema mantém o jogador inscrito com o torneio ainda não iniciado — exatamente o estado alvo do TIME CHIP. O fluxo já está CODIFICADO em duas fases:
- `registrar_armado.py --register-only` (`l.249-250, 470-472`): clica CARTÃO → "Registrar" e **PARA** (pega o bônus de fichas; mesa NÃO abre). rc0 = `REGISTRADO`.
- `registrar_armado.py --enter-only` (`l.251-252, 425-432`): clica CARTÃO → "Entrar" (abre a mesa do já inscrito, sem Registrar). rc0 = `EM_EXECUCAO`.
- Orquestração pela grade: `grade_runner.run_timechip_tick` (`l.145-190`) dá **PRIORIDADE a ENTRAR** sobre REGISTRAR; `grade_store.next_register_due`/`next_enter_due` (`l.621-669`) decidem a hora de cada fase.

### 3c. Pendências / portão do Eduardo (honesto — não dá p/ cravar só com código)
1. **Validação ao vivo do OCR na Suprema (Cocos):** o `registrar_armado` foi TUNADO no lobby do PPPoker; o cabeçalho avisa que os detectores OCR do cartão/botões PODEM precisar de ajuste na Suprema (`grade_runner.py:491-495`). Enquanto a primitiva viva não for validada, `PlatformRegistrar` devolve FALHA honesta `SEM_EXECUTOR` (l.359-385) — **nunca clica**. → **PENDÊNCIA**: confirmar ao vivo que o `--register-only` acha o cartão e o pill laranja no lobby da Suprema. (Exige abrir o cliente, que por Regra 3 NÃO devo fazer; é gesto/autorização do Eduardo.)
2. **Janela de abertura do registro antecipado:** a API só dá o FECHAMENTO (`late_reg`). A "hora de registrar cedo" hoje é derivada de `reg_lead_min` (default 15min antes do início, `DEFAULT_REG_LEAD_MIN`) — é uma CONVENÇÃO do store, não um fato lido do cliente. → **PENDÊNCIA de observação**: se a Suprema permite registrar além de 15min antes (ex.: horas antes), o `reg_lead_min` por torneio precisa refletir isso; medir ao vivo.
3. **Binding mesa↔grade no bust:** `make_bust_finalizer` depende de `resolve_id(column,tile)→tid` que **ainda não está capturado/validado** (default None → só loga, não marca FINALIZADO, `grade_runner.py:329-353`). Sem ele a grade não fecha sozinha o torneio que bustou. → **PENDÊNCIA**.

---

## 4. Conserto do print de FT (hoje recorte → deveria ser TELA CHEIA) — SPEC, não implementar

### 4a. Fluxo atual
- Gatilho: `suprema_agente._on_bust` (`suprema_agente.py:1299-1317`) — registra o resultado e, SE `_resultado_importante(row)` (ITM / `reached_ft` / prêmio>0 / rank ≤ FT_SEATS, l.1286-1297), chama `suprema_galeria.save_prize_shot(_gal, hwnd=hwnd, tile=tile)` (l.1312).
- `save_prize_shot` (`suprema_galeria.py:15-49`): quando há `hwnd`, faz `left,top,w,h = C.client_rect_screen(hwnd)` (l.31) e `ImageGrab.grab(bbox=(left,top,left+w,top+h))` (l.37). Fallback: `tile` (crop do pop-up do on_bust).

### 4b. Causa do "recorte"
`suprema_click.client_rect_screen(hwnd)` (`suprema_click.py:139-145`) devolve o retângulo do **CLIENT de UMA janela da Suprema** — a mesa individual. O print sai **recortado na janela daquela mesa**: a tela de CLASSIFICAÇÃO/premiação que renderiza sobrepondo além do client, ou o contexto das demais mesas, fica de fora. O docstring já diz "prefere a JANELA inteira" — mas "janela inteira" ≠ "tela inteira"; é justamente o recorte que o Eduardo reclama.

### 4c. Spec do conserto (ponto exato — NÃO implementar)
- **Arquivo/linha:** `suprema_galeria.py:26-37` (ramo `hwnd`/`_grab`/`_rect`).
- **Mudança comportamental:** capturar a **TELA CHEIA** em vez do client da janela. Em Pillow: `ImageGrab.grab(bbox=None, all_screens=True)` (todos os monitores) ou `bbox=None` (monitor primário) — decisão do Eduardo (§portão) se é monitor único ou desktop virtual completo.
- **Preservar:** o `cooldown` anti-duplicata (l.20), o fallback `tile`/`_rect` (p/ testes offline — `test_suprema_galeria.py` injeta `_grab`/`_rect`/`tile`, que devem continuar funcionando), e o salvamento em `<base>/premios/premio_AAAAMMDD_HHMMSS.png`.
- **Compatibilidade de teste:** manter a assinatura (`_grab`, `_rect`, `tile`, `now`, `cooldown`) para os testes não quebrarem; o `hwnd` deixa de mandar na geometria (full-screen não precisa do rect da janela) — ou vira apenas sinalizador "há jogo". Decisão fina = passo 2.
- **Risco/portão:** full-screen pode capturar conteúdo de outras janelas do desktop (privacidade). Ponto para o Eduardo decidir monitor-primário × todos-os-monitores.

> **Não implementado aqui** (Passo 1 é spec). Também não toco `suprema_agente` (cerca F5) — o conserto vive em `suprema_galeria.py`, que é superfície de gestão do dia (print/galeria), e será executado no passo autorizado.

---

## 5. SPEC das regras de PRIORIZAÇÃO (para o Eduardo aprovar)

### 5a. O que JÁ existe (base a formalizar)
- **Teto de 4 telas simultâneas:** `grade_store.MAX_TABLES = 4` (l.62) e `GrindPlanner(max_simultaneous=4)` (l.33). POLÍTICA §3.2 (`POLITICA_SELECAO_E_BANKROLL.md`) confirma 4 no início (sobe p/ 6 após validar multi-mesa).
- **Janela de registro (sem late-reg):** `grind_planner._window_open` só registra em `[reg_opens, start)` (l.50-57) — **nunca** `now>=start` (piloto não permite late-reg). TIME CHIP: `next_register_due` registra em `[início-reg_lead .. início)` (`grade_store.py:621-645`).
- **"Reta segura" (segurar a vaga até cair uma):** JÁ implementada para TIME CHIP — `next_enter_due` devolve None quando `tables_active >= max_tables` (l.655), e `list_annotated` marca `waiting_table=True` (l.683-684): o torneio fica **REGISTRADO (vaga garantida na Suprema)** aguardando uma mesa cair para então ENTRAR. Estado `AGUARDA_MESA` existe no schema (l.38).
- **Janela de OPERAÇÃO do dia:** `set_window(date,start,end)` + `_within_window` (`grade_runner.py:193-208`) — fora da janela, o runner não faz nada.
- **Orçamento/parada:** `GrindPlanner.should_stop` (orçamento diário, stop-loss, l.41-48) + corte por horário/último torneio (POLÍTICA §3.4, §7 `registration_cutoff_at`/`last_tournament` — hoje `null`, não consumidos).
- **Prioridade do Eduardo:** torneios de **SÉRIE** (`serie=True`, prefixo `#`) e faixa (MICRO/LOW, NLH ≤80) — hoje são só rótulos/contagem (`summarize`), **não** entram num ranqueamento automático.

### 5b. Spec proposta (regras de priorização a aprovar)
1. **Teto rígido:** no máx. **4** torneios em tela simultâneos. Aplicar o teto **também à via NORMAL** — hoje `next_due` (não time-chip, l.593-618) NÃO checa contagem de telas; formalizar que a via normal também respeita `tables_active < 4` (hoje só a via time-chip respeita). **(portão: confirmar que o abre-mesa normal deve ceder a vaga ao registro antecipado.)**
2. **Janela de registro:** registrar apenas dentro de `[abertura, início)`; abertura = `reg_opens` (grade estática) ou `início - reg_lead_min` (time chip, default 15min). Sem late-reg por iniciativa própria (lei do piloto). Medir ao vivo (§3c-2) se a Suprema abre o registro mais cedo e ajustar `reg_lead_min` por torneio.
3. **"Reta segura" (promover de recorrência p/ regra):** quando a hora de entrar chega e as 4 telas estão cheias, o torneio **permanece REGISTRADO** (vaga garantida) e **só entra quando uma mesa cair** — nunca abandona a inscrição, nunca estoura o teto. Já é o comportamento de `next_enter_due`+`waiting_table`; a spec só o eleva a REGRA aprovada e pede display no cockpit (§2, lacuna).
4. **Ordem de prioridade (NOVO — a decidir):** quando mais torneios estão "due" do que vagas, por qual ordem entrar? Proposta p/ aprovação: (a) INICIANDO antes de PROXIMO (já em `next_due`); (b) SÉRIE antes de comum; (c) horário mais cedo; (d) desempate por id. Hoje só (a)+(c)+(d) existem; incluir (b) depende de palavra do Eduardo.
5. **Corte diário:** honrar `registration_cutoff_at` / `last_tournament` / orçamento diário (§3) — hoje `null`/não ligados no runner. Spec pede fiá-los ao `watch_grade`.

> Tudo isto é **DECISÃO/spec** — não altera o caminho vivo. A execução (clique) continua DRY até ARME do Eduardo (Regra 4).

---

## 6. MÉTRICAS dia / semana / mês (modelo)

### 6a. O que existe hoje
- `grade_store.summary(date, now)` (l.568-591): por DIA — `programados / concluidos / em_andamento / aguardando` + `buyins_programados` (soma buy-in+fee; cancelado sai da conta). É **planejamento** (o que está na grade), não resultado financeiro.
- Resultado financeiro real mora em outra camada (F2/desempenho): `logs/metrics/torneios_suprema.jsonl` (contrato `session_summary`) + `result_edits` — **fora da cerca F5** (é tracker/desempenho). F5 cobre a GRADE/planejamento.

### 6b. Modelo proposto (planejamento da grade — a construir no passo 2)
Agregar o `summary` do store por janela temporal, lado planejamento:

| Métrica | Dia | Semana | Mês |
|---|---|---|---|
| Torneios programados | `summary.programados` | Σ dias | Σ dias |
| Concluídos / em andamento / aguardando | idem | Σ | Σ |
| Buy-ins comprometidos (R$) | `buyins_programados` | Σ | Σ |
| Registros antecipados feitos (time chip) | contar `REGISTRADO`+`EM_EXECUCAO` c/ `time_chip` | Σ | Σ |
| Falhas/não-encontrados do runner | contar `FALHA`+`NAO_ENCONTRADO` | Σ | Σ |
| Aproveitamento do teto (telas usadas vs 4) | `_tables_active()` vs `MAX_TABLES` | média | média |
| Torneios de SÉRIE jogados | filtro `serie=True` | Σ | Σ |

- **Fonte:** o próprio `grade.json` acumulado por dia (snapshots) ou um log de eventos da grade (ainda inexistente — ver §0: não há log vivo). → **PENDÊNCIA**: para métricas semana/mês confiáveis, o passo 2 precisa persistir histórico diário da grade (hoje o store é "do dia"; não há série temporal). Decisão do Eduardo: snapshot diário de `grade.json` vs. um `grade_events.jsonl`.
- **Cruzar com desempenho (lado tracker, F2):** o ROI/lucro real por torneio vive no `session_summary`; o modelo de métricas de F5 deve **referenciar** (não duplicar) essa fonte, casando `tournament_id`. Casamento é ponto de integração F5↔F2 (Regra 9: superfícies distintas — F5 não escreve no painel do tracker).

---

## 7. Pendências / portões (resumo honesto)

| # | Pendência | Precisa de |
|---|---|---|
| P1 | OCR do registro na Suprema (Cocos) nunca validado ao vivo (`--register-only`/`--enter-only`) | ARME + cliente aberto = gesto/autorização do Eduardo (Regra 3/4) |
| P2 | Abertura do registro antecipado não vem da API; `reg_lead_min`=15min é convenção | medição ao vivo |
| P3 | Binding mesa↔grade no bust (`resolve_id`) não capturado → grade não fecha sozinha | captura/validação (passo futuro) |
| P4 | Conserto do print FT = mudança comportamental (full-screen) | aprovação do Eduardo (monitor único × todos) + passo autorizado (Regra 6) |
| P5 | Teto de 4 não aplicado à via NORMAL (só time-chip) | decisão do Eduardo sobre prioridade registro × abre-mesa |
| P6 | Ordem de prioridade por SÉRIE não existe | palavra do Eduardo |
| P7 | Sem histórico diário da grade → métricas semana/mês exigem nova persistência | decisão de formato (snapshot × eventos) |

**Nada foi implementado. Nenhuma superfície fora de F5 foi tocada.** Próximo passo (2) só após o Eduardo aprovar esta spec.
