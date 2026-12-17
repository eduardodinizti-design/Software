# F8-PREP — Roteiro do Degrau 1 da escada de provas (2 MESAS EM DRY)

**Frente:** F8-PREP (worktree própria `frente/f8prep-roteiro-degrau1`, base no baseline integrado `0a7e858`).
**Natureza deste documento:** **SÓ PAPEL.** Nenhum código, nenhuma sessão, nenhum cliente aberto, nenhuma GUI
lançada, nenhum arme. É o roteiro (runbook) que o **Eduardo** conduz quando *ele* decidir executar o Degrau 1.
**Jogador:** Henrique. **Dono:** Eduardo. **Auditora:** Camille.

**Referência-mãe (só leitura):** `docs/frentes_1612/F8_MECANICA_MULTIMESA_INVENTARIO_PASSO1_2026-12-16.md`
(worktree `frente/f8-mecanica-multimesa`). Este roteiro **expande o Degrau 1 §3** daquele inventário em um
procedimento operacional; não inventa comportamento — tudo abaixo vem do que a mecânica REAL faz (cadeia de
percepção §1, modos de falha §2) e dos critérios de prova já speccados (§3, Degrau 1, itens 1a–1e).

> **Honestidade de método (herdada do inventário §0/§4):** o multi-mesa ao vivo da Suprema **nunca foi
> observado** — a última sessão armada (16/12) rodou **1 mesa**. O próprio código avisa, em dois pontos, que a
> **ordem L→R** e o **re-tiling** "PRECISAM de validação DRY ao vivo" (`suprema_multi.py:72-80`). O Degrau 1 é
> exatamente a sessão que crava isso. Por isso o critério central (1c) é **conferência contra os olhos do
> Eduardo**, não um número que o software gera sozinho.

---

## Regras que atravessam o degrau (inegociáveis)

- **Degrau 1 é DRY puro — zero clique armado.** O agente nasce **PAUSED/DRY** (Regra 4). Observar é read-only.
- **Quem abre GUI / cliente é o Eduardo** (Regra 3). A Camille/eu não lanço nada, não abro cliente, não armo.
- **Arme é gesto deliberado do Eduardo** (Regra 4) — nunca por flag, argumento, atalho ou por mim. No Degrau 1
  **não há arme**: usa-se o **"Iniciar" (start = DRY/legado)** do cockpit, **nunca** o "Iniciar armado!".
- **Não tocar o caminho vivo de 1 mesa** (cerca da frente F8).
- Condições de parada e critérios de fechamento abaixo são **objetivos** (passa/reprova), medíveis por
  `decisoes.jsonl` / stdout do agente / `logs/screens/` — **sem** tocar o código de decisão.

---

## 1. Pré-condições (tudo VERDE antes de começar)

Nada do Degrau 1 começa sem estes itens confirmados. Se algum falhar, **não se abre a sessão**.

**1.1 — Build e superfície.**
- `.exe` validado em DRY disponível pelo caminho canônico (não sobrescrever exe validado — Regra 5). O cockpit
  é o `painel_cockpit`; o agente é o `suprema_agente`; o lançador é o `iniciar_henrique` (vocabulário fechado).
- Nenhuma build nova é feita *para* este degrau — o degrau usa o exe já homologado em DRY.

**1.2 — Estado do agente: PAUSED/DRY.**
- O agente deve **nascer pausado/DRY** (Regra 4). Confirmação via cockpit `GET /api/agent` → campo `paused`
  presente/verdadeiro e `arm_grade` NÃO disparado; nenhuma flag de arme (ex.: flag de FASE 5) presente em `logs/`.
- Nenhum spot armado vigente, nenhuma flag de autodisarm, nenhum vigia de arme rodando.

**1.3 — Zero cliente/processo órfão.**
- Nenhum `Henrique*`/`python` de sessão anterior vivo (confirmar pela CommandLine — Regra 7). **Não matar
  processo que não foi lançado por mim**; se houver órfão, o Eduardo decide (ele clica).
- `click_arbiter` (lock global de cursor) livre; nenhuma outra plataforma/conta disputando o cursor
  (no Degrau 1 só a Suprema importa, mas o lock é global — ver inventário §2.5).

**1.4 — Percepção pronta para ler 2 mesas.**
- Hook de rede READ-ONLY (`suprema_net`) sobe limpo, sem traceback, com o `hero_uid` resolvido (o
  `SupremaRouter` propaga para todas as salas — inventário §1.1).
- Caminho de OCR de ID não-bloqueante ativo (`TileBinder`, `ensure(blocking=False)`), para o roteamento nunca
  esperar o OCR — mesmo que o binder ainda não tenha casado.

**1.5 — Instrumentação de observação pronta (read-only).**
- `decisoes.jsonl` gravando; stdout do agente capturável (é onde sai `col=m<i>/<N>`, `_n_rooms`, bandas).
- `logs/screens/` fresco (frescor 25s — fonte do `screen_count.total()`).
- Relógio/cronômetro para marcar os ≥30s contínuos exigidos em 1a/1c.

**1.6 — Eduardo presente e disponível para conferir.** O critério 1c é conferência visual dele; sem ele
presente, o degrau **não fecha** (no máximo coleta parcial).

**Depende de confirmação do Eduardo / de dado real:** item 1.2 (que o build atual realmente nasce PAUSED/DRY no
fluxo "Iniciar") e o nome exato do artefato de pausa a checar em `logs/` — a confirmar na bringup, pois só a
sessão viva mostra.

---

## 2. O que o Eduardo abre (o gesto dele — Regra 3)

A sequência é toda **do Eduardo**. Eu/Camille apenas observo e anoto. Dois blocos: primeiro as 2 mesas no
cliente da sala; depois o nosso cockpit em DRY.

**2.1 — Abrir o cliente SupremaPoker e entrar em 2 torneios.**
1. Eduardo abre o cliente **SupremaPoker** (play money / fichas fictícias servem — não há receio em DRY).
2. Registra/entra em **2 torneios** cujas mesas fiquem **lado a lado** na tela (2 mesas vivas simultâneas). O
   objetivo é ter o layout real de 2 mesas — e, no sub-passo 1d, também o **Lobby** aberto ocupando uma coluna.
3. Dispõe as janelas como ele joga normalmente (sem organização artificial nossa). A dedução de posição é do
   software; o Eduardo só joga como joga.

**2.2 — Subir o nosso cockpit em DRY (NÃO armado).**
4. Eduardo abre o **cockpit** (`painel_cockpit`) — é ele quem lança a GUI (Regra 3).
5. No cockpit, Eduardo clica **"Iniciar"** (o `start` = DRY/legado; `POST /api/agent/start`). **Nunca** o
   **"Iniciar armado!"** nem o "Iniciar autônomo" (esses enfileiram `arm` = ARMADO). O Degrau 1 roda no caminho
   `start`, que sobe o agente observando, **sem clicar**.
6. (Se o launcher técnico for aberto por `/api/launcher/gui`, ele **não arma por si** — só mostra a tela. No
   Degrau 1 não se toca em "Armar".)

**2.3 — Deixar rodar observando.** A partir daqui ninguém arma nada. O Eduardo joga as 2 mesas normalmente
(inclusive deixando table-moves acontecerem, para exercitar 1a); nós observamos os logs.

**Depende de confirmação do Eduardo / de dado real:** o rótulo exato do botão DRY na build atual ("Iniciar"
vs. outro) e se o cockpit atual expõe o `start` legado na tela principal ou só via launcher — confirmar na
bringup. A mecânica (`start`=DRY, `arm`=armado) está no código (`_CMD_ACTIONS`, `painel_cockpit.py:62-64`).

---

## 3. O que se OBSERVA no Degrau 1 (read-only; nenhum clique armado)

Observação pura. Cada item abaixo é **medido** no stdout/`decisoes.jsonl`/`logs/screens/` e cruzado com os
olhos do Eduardo onde dito. Mapeia 1:1 os critérios 1a–1e do inventário §3.

**3.1 — Contagem de mesas estável (→ critério 1a).**
- Observar `_n_rooms()` no stdout. Com 2 torneios abertos, deve **estabilizar em 2** por **≥30s contínuos**,
  **sem oscilar 2↔3** quando ocorre um table-move (o colapso por torneio, `live_tiles`/`tournament_of`, deve
  manter 1 tile por torneio mesmo quando o roomID muda `..._2 → _4 → _5`).
- Anotar: valor de `_n_rooms` ao longo do tempo; qualquer oscilação e o evento (table-move?) que a causou.

**3.2 — Troca de mesa / foco / ordem das colunas (→ critérios 1b e 1c).**
- `binder.column_of(room)` deve devolver **colunas distintas {0,1}** para as 2 salas. Anotar roomID → coluna.
- **Ordem L→R (o núcleo do degrau):** cruzar **a coluna 0 do log** com **a mesa da ESQUERDA na tela**,
  conferida pelo Eduardo. É isto que fecha a "validação DRY de 30s" que o código pede em letra
  (`suprema_multi.py:72-80`). Registrar o veredito do Eduardo explicitamente (coluna 0 = esquerda? sim/não).
- Observar também o re-tiling: quando uma mesa some/entra, as demais **deslizam fechando o buraco** ou **deixam
  buraco**? Registrar o que o Eduardo vê — é a suposição não validada nº3 do inventário §2.

**3.3 — Degradação honesta quando o OCR não casa (→ critério 1b).**
- Quando o OCR do ID não casa (contenção, ID cinza ~8,8s), o stdout mostra `col=mNone/<N>`. Em DRY isso é
  **esperado e aceitável** desde que a **banda de feltro** (`felt_bands`) resolva o mapeamento (log de banda).
- Confirmar que **nunca há clique** (é DRY): `col=mNone` seguido de clique seria violação do próprio degrau.
- Anotar: frequência de `col=mNone`, e se a rota por visão (banda/barra) cobre nessas vezes.

**3.4 — Leitura cruzada sem confundir as 2 mesas (anti-conflation).**
- Provar que o agente lê as 2 mesas **sem misturar estado**: nenhuma decisão (sombra/DRY) de uma mesa usa o
  board/stacks da outra. O `hero_uid` ancora o herói no assento certo em cada mesa (`SupremaRouter`).
- Observar o anti-conflation da visão: se as barras das 2 mesas forem varridas juntas e virarem um "painel"
  falso, o `pick_active_column` deve **abster** quando **>1 coluna pede ação ao mesmo tempo** (`(None,None)`).
  Em DRY isso aparece como abstenção nomeada, nunca como clique.

**3.5 — Anti-Lobby (→ critério 1d).**
- Com o **Lobby aberto** numa coluna, `felt_bands` deve retornar **exatamente 2 bandas** (o Lobby vira **GAP**,
  pulado). Anotar o nº de bandas que o log reporta com Lobby presente.

**3.6 — Sit-out / janela da vez (observação, não clique).**
- Em DRY não há clique, mas observa-se se a mecânica **perderia** a janela da vez: abstenção repetida numa mesa
  enquanto a outra joga. Anotar se o anti-sit-out dispararia e se o roteamento mantém as duas mesas vivas na
  percepção (sem "morrer" uma mesa). É o ensaio do que o Degrau 2 vai cobrar com clique.

**3.7 — Saúde do processo (→ critério 1e).**
- **Zero traceback.** Se o hook der **mute**, registrar (não bloqueia o degrau, mas é anotado — inventário 1e).
- Observar o `screen_count.total()` subir para ≥2 (2 mesas vivas) — é o que, no Degrau 2, comprime o orçamento
  de think; aqui só se **anota o valor**, para calibrar a expectativa do piso de think ≥3s no próximo degrau.

---

## 4. Condições de PARADA (abortam o degrau na hora)

Qualquer uma destas interrompe a sessão imediatamente. **Parar é gesto do Eduardo** (janela / Ctrl+Alt+D); eu
peço, cito a prova, e ele executa (Regra 1, Regra 7). Não mato processo por conta própria.

- **P1 — Qualquer clique do agente.** O Degrau 1 é DRY; um clique (em qualquer mesa, ou no Lobby/chat) prova que
  algo está armado ou vazou — **abortar e investigar** antes de qualquer retomada.
- **P2 — Estado cruzado entre as 2 mesas.** Se uma decisão (sombra) de uma mesa aparece usando o board/stacks da
  outra (conflation real), parar: a leitura cruzada falhou — é exatamente o risco que o degrau existe para pegar.
- **P3 — Traceback que derruba a percepção** (hook morre, router cai, binder trava bloqueando o caminho da
  decisão). Mute isolado do hook **não** é parada (só anotação); crash que para de ler mesa **é**.
- **P4 — Churn do guardião no meio da observação.** Se o guardião relançar o agente no meio (observação nomeada
  da F4, 33 relançamentos) a ponto de perder a continuidade dos ≥30s, parar e anotar — o degrau não mede nada
  confiável sob relançamento.
- **P5 — Sinal do Eduardo.** Ele pode parar a qualquer momento (é o dono do gesto). Fim de assunto.

> Nota: **screenshot (velho ou novo) NÃO é condição de parada** — foi o erro de 15/12 (matar por screenshot
> velho). Em DRY não há nem vigia de arme. As paradas acima são sobre percepção/estado, não sobre artefatos.

---

## 5. O que FECHA o degrau (critério objetivo para subir ao Degrau 2)

O Degrau 1 **passa** (e só então se cogita o Degrau 2, que exige **nova autorização do Eduardo** para armar —
Regra 4) quando **TODOS** os critérios abaixo são satisfeitos e registrados:

- **F-1a — Contagem estável:** `_n_rooms()` = **2** por **≥30s contínuos**, **sem oscilar 2↔3** sob table-move
  (colapso por torneio provado).
- **F-1b — Mapeamento resolvido com degradação honesta:** `binder.column_of` dá **{0,1}** distintos para as 2
  salas; **ou**, quando o OCR não casa, aparece `col=mNone` **com a banda de feltro resolvendo** — e **nunca** um
  clique (é DRY).
- **F-1c — Ordem L→R confirmada pelos olhos do Eduardo:** **coluna 0 do log = mesa da ESQUERDA na tela**, com
  veredito dele registrado. (Fecha a validação DRY de 30s que o código pede.)
- **F-1d — Anti-Lobby provado:** com o Lobby aberto numa coluna, `felt_bands` retorna **exatamente 2 bandas**
  (Lobby = GAP).
- **F-1e — Saúde:** **zero traceback**; eventual mute do hook **registrado** (não impede o fechamento, mas fica
  anotado); leitura cruzada sem conflation confirmada (3.4).

**REPROVA (não fecha; não sobe para o Degrau 2) se qualquer um:**
- `_n_rooms` oscila sob table-move;
- coluna 0 do log ≠ mesa da esquerda (ordem L→R errada — a suposição do código estava errada, cai a §2.3);
- `felt_bands` acha 1 ou 3 bandas com 2 mesas;
- qualquer clique do agente (viola o próprio degrau);
- estado cruzado entre mesas.

**Entregável do degrau:** um laudo curto (quem conduziu, data, build) com, por critério F-1a..F-1e,
**PASSOU/REPROVOU + a evidência** (linha do stdout, trecho do `decisoes.jsonl`, veredito do Eduardo em 1c/1d),
e a lista de anotações (frequência de `col=mNone`, valor de `screen_count.total()`, comportamento do re-tiling
observado). Esse laudo é o que autoriza a conversa sobre o Degrau 2.

---

## 6. Pendências / o que depende de confirmação do Eduardo ou de dado real

- **Ordem L→R e re-tiling (fecha/deixa buraco):** sem prova offline — **só a mesa viva crava** (critério 1c e a
  observação do re-tiling em 3.2). É o coração do degrau e depende 100% do Eduardo conferindo.
- **Botão/fluxo DRY na build atual:** confirmar que "Iniciar" (`start`) é o caminho DRY exposto e que o agente
  nasce PAUSED/DRY por esse caminho (pré-condição 1.2 e passo 2.2). A mecânica está no código; o rótulo e a
  presença na tela principal confirmam-se na bringup.
- **Artefato de pausa a checar em `logs/`:** o nome exato da flag/estado que comprova PAUSED — a confirmar ao
  vivo.
- **`felt_bands` / `ACTION_BAR` em pixel real:** a rota de visão está validada só em **fixture sintético**
  (laudo 15/12 l.26) — o Degrau 1 em DRY é a primeira chance de ver `felt_bands` sobre pixel real de 2 mesas
  (critério 1d). Se falhar, isso informa, mas **não** é o foco do degrau (que é mapeamento/ordem).
- **Interação com o churn do guardião (F4):** um relançamento no meio da observação atrapalha a continuidade dos
  ≥30s (condição de parada P4). O veredito sobre o churn é da F4; aqui fica como item a vigiar.
- **Piso de think ≥3s sob 2 mesas:** NÃO é cobrado no Degrau 1 (não há clique) — só se **anota** o
  `screen_count.total()` para calibrar o Degrau 2, onde o piso passa a ser critério (2c).
