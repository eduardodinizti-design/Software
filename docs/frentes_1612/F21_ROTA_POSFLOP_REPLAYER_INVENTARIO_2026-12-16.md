# F21 — ROTA PÓS-FLOP PRO REPLAYER · Inventário (SÓ PAPEL)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Branch:** `frente/f21-rota-posflop-replayer` (base `17017b5` — já traz o replayer do F17 e o `of1_shadow_live` do F18 mergeados)
**Superfície:** NENHUMA (inventário read-only). **Zero código, zero UI, zero fiação. Nada toca decisão/clique.**

> **Fontes lidas (read-only, nada alterado):**
> - `C:/.../_repo_software/logs/shadow/decisoes.jsonl` (5.294 linhas — rota do cérebro VIVA).
> - `C:/.../_repo_software/logs/shadow/villain_stats_shadow.jsonl` (read sidecar de perfil de vilão).
> - `C:/.../_repo_software/logs/shadow/tag_preflop_shadow.jsonl` (F19, pré-flop) · `fase12_fires.jsonl` (vazio).
> - Código: `replay_reader.py`, `of1_shadow_live.py`, `shadow_mode.py`, `suprema_agente.py`, `suprema_state.py`,
>   `postflop_antispew.py`, `postflop_rangebet_shadow.py`.

---

## 0. Resumo honesto

O replayer (F17) mostra **"rota pós-flop ausente"** porque a rota do cérebro que ele pendura na mão vem do
`decisoes.jsonl`, e para mãos da **Suprema esse log é 100% pré-flop**. Isso **continua verdade hoje**: não existe,
em log durável, a decisão pós-flop REAL do Henrique numa mão da Suprema.

Dois achados que mudam o roteiro em relação ao que o F17 supôs:

1. **A chave de casamento exata JÁ EXISTE e está nos logs — só não é usada.** O `frame` do `decisoes.jsonl` para
   mesas da Suprema **é o `game_counter`** (confirmado: `suprema_state.py:648` grava `hand_id=self._counter`;
   `suprema_agente.py:493` loga `frame=state["hand_id"]`). O `game_counter` é exatamente o `hand['hand_id']` da
   reconstrução do replayer (`suprema_hand_builder.py:174`). Prova dura no corpo vivo: `decisoes` tem
   `frame=23`/`frame=24` na mesa `14625_51768162_5` com spots `open_raise(fold)` e `3bet_shove(all_in)` — os MESMOS
   `#23`/`#24` que a homologação do F17 (§Passo 2) reconstruiu daquela sala. O "hand-id compartilhado" que o F17
   listou como candidato FUTURO **já está presente** como `frame`/`game_counter`; o reader é que casa por chave
   aproximada (janela + `hero_cards`) e ignora o `frame`.
2. **Há 10 decisões pós-flop no `decisoes.jsonl`, mas são INÚTEIS para o replayer da Suprema.** Todas as 10
   (`authority=POSTFLOP_FRACTION`) são de mesas **legado PPPoker** (`27x1`, `33x1`, `19x1` — table-tag curto,
   `table_nao_casavel` pelo reader), com `spot=null`, `node_id=null`, `stack_bb=null`, `result_state=NO_BET_PANEL`
   (a aposta nem saiu), e nelas o `frame` é um **índice de quadro de OCR** (865…871 = o MESMO lance re-lido quadro
   a quadro), **não** o `game_counter`. Ou seja: a semântica do `frame` depende da sala — `game_counter` na Suprema,
   quadro de OCR no PPPoker.

O sinal pós-flop mais próximo de "decisão" que o projeto já desenhou é o **OF-1 em sombra viva (F18)**, cujo log
`logs/shadow/of1_shadow.jsonl` **ainda não existe** (a infra está pronta e provada, mas nunca rodou ao vivo). Quando
rodar, ele carrega a **chave exata** (`table`=roomID + `hand_id`=game_counter + `street`) e daria ao replayer uma
**faixa de sombra pós-flop por rua** — porém só do nó OF-1 (bluffcatch HU flop/turn), não da rota pós-flop inteira.

As sombras pós-flop que rodam hoje no seam do agente (`postflop_antispew`, `postflop_rangebet_shadow`) **anotam o
`advice` em memória e não gravam log durável nenhum** — logo não produzem dado pós-flop recuperável pelo replayer.

---

## 1. Tabela — logs pós-flop disponíveis

| Fonte | Campos (os úteis p/ rota pós-flop) | Chave de casamento c/ a mão do replayer | Cobertura pós-flop HOJE |
|---|---|---|---|
| **`logs/shadow/decisoes.jsonl`** (rota do cérebro VIVA; `shadow_mode.make_record` → `suprema_agente.py:493`) | `ts, frame, table, hero_cards, position, stack_bb, to_call_bb, spot, node_id, validated, gto_status, gto_recommended, bot_action, authority, result_state, click_result, verdict` | **EXATA p/ Suprema** mas não usada: `frame`==`game_counter`==`hand['hand_id']` da reconstrução + `table`==`roomID`. (Reader hoje casa por `table`+janela ts±2s+`hero_cards` e **ignora** o `frame`.) | **Suprema: ZERO (pré-flop only).** 10 linhas `POSTFLOP_FRACTION` existem, mas **todas** são legado PPPoker (`27x1/33x1/19x1`, `table_nao_casavel`), `spot/node_id=null`, `NO_BET_PANEL`, `frame`=quadro de OCR → **não casáveis e sem conteúdo**. |
| **`logs/shadow/of1_shadow.jsonl`** (F18 OF-1 sombra viva; `of1_shadow_live.observe_live` ← hook `suprema_agente.py:968`) | `node, variant, street(FLOP/TURN/RIVER), made, pot_odds, n_opp, facing, pot_type, villain_line, villain_passive, read_present, read_source, decisao_real, decisao_of1, of1_fired, divergence, mdf, inputs_note` + `ts, table, hand_id` | **EXATA (melhor que a do reader):** `table`==`roomID` + `hand_id`==`game_counter` + `street`. Casa 1:1 com a rua da reconstrução sem janela nem `hero_cards`. | **NÃO EXISTE AINDA** (nunca rodou ao vivo — ver §3). Quando existir: só o **nó OF-1** (bluffcatcher 2º/3º/low par, FLOP/TURN, HU, enfrentando 1 aposta), decisão `fold→call`. 1 linha por SPOT (dedup por `table,hand_id,street,decisao_real,made`). **Não** é a rota pós-flop inteira. |
| **`logs/shadow/villain_stats_shadow.jsonl`** (read sidecar: que perfil de vilão casou) | `ts, kind, site, table, mode, street(FLOP…), pos, hero, board, matched, villain_seat, villain_matched, profile_category, profile_nonempty` | **FRACA:** só `table` (table-tag curto PPPoker, ex. `"100"`); **sem `hand_id`/`game_counter`/`frame`** → não isola a mão. | É **READ**, não decisão (indica se havia perfil de vilão na rua). Corpus atual é **PPPoker**, não Suprema. Serviria no máximo p/ um badge "read presente no flop", não como rota. |
| **`logs/shadow/tag_preflop_shadow.jsonl`** (F19) | `spot, klass, hand, tag, hero_pos, live_recommended, would_modulate, shadow_rule, shadow_to` | — | **PRÉ-FLOP por definição** (consumo de tag pré-flop). Fora do escopo da rota pós-flop. |
| **`postflop_antispew` / `postflop_rangebet_shadow`** (seam de sombra pós-flop do agente) | anotam o `advice` em memória (`attach_shadow`) | — (nada persistido) | **NENHUMA:** não gravam `.jsonl`. O que computam morre com o frame; o replayer não recupera. |

---

## 2. O que o replayer JÁ PODERIA exibir HOJE × o que falta

### Já poderia exibir (sem fonte nova, só re-ligar o que há)
- **Nada de rota pós-flop REAL numa mão da Suprema** a partir de log durável — honestamente, o `decisoes.jsonl`
  não tem decisão pós-flop de Suprema, e as 10 de PPPoker são nulas/`NO_BET_PANEL`/não casáveis. A badge
  **"rota pós-flop ausente"** está, portanto, **correta hoje**.
- **Ganho imediato POSSÍVEL (não é rota, mas é correção):** o replayer pode **trocar a junção aproximada pela
  exata** usando `decisoes.frame`==`game_counter` (==`hand_id` da reconstrução) para mesas Suprema. Isso elimina
  a maioria das marcas `associacao_provavel` (8,42% das casadas, medido no F17) — **inclusive no pré-flop** — porque
  o id da mão já está dos dois lados. Como casaria: `physical.suprema_hand_id == int(decisoes.frame)` e
  `physical.table(roomID) == decisoes.table`, igualdade direta, sem janela ±2s nem `hero_cards`.

### Já poderia exibir assim que uma sessão rodar com o OF-1 ligado (F18)
- **Faixa de sombra pós-flop por rua, só do nó OF-1:** por spot pós-flop casado, exibir `decisao_real`
  (ex. `fold`) × `decisao_of1` (ex. `call`) + badge de `divergence` (`of1_pagaria_onde_real_foldou`) + `read_present`.
- **COMO casaria (exato):** `of1_shadow.table`==`roomID` da mão reconstruída **e** `of1_shadow.hand_id`==`game_counter`
  (==`hand['hand_id']`) **e** `of1_shadow.street`∈{FLOP,TURN,RIVER} alinhado à rua já renderizada pelo replayer
  (`_cumulative_board`/`streets[]`). Sem janela, sem `hero_cards` — chave forte.
- Continuaria **display-only** e **parcialidade sinalizada**: é a decisão do nó OF-1 em sombra, **não** a decisão
  real pós-flop do motor; badge explícito ("sombra OF-1", "só flop/turn HU").

### O que CONTINUA faltando
1. **A decisão pós-flop REAL do Henrique, por rua, não é logada** para mãos da Suprema. O caminho pós-flop vivo
   chega às sombras (antispew/rangebet) e ao OF-1, mas a **recomendação real** do motor pós-flop
   (`recommended`/`size`/`node`/`street` com `authority=POSTFLOP_FRACTION`) **não vai para o `decisoes.jsonl`** numa
   mão de Suprema. Sem isso, a rota pós-flop inteira (cbet/barrel/check-raise, size por rua) fica ausente.
2. **Cobertura além do OF-1.** Mesmo com `of1_shadow.jsonl` vivo, é **um nó** (bluffcatch HU flop/turn, fold→call).
   As 7+ outras famílias pós-flop (cbet IP/OOP, turn/river, multiway, squeeze…) não têm log de decisão (ver o
   mapa da F22).
3. **`read_present` provavelmente vazio ao vivo** (depende de armed/HUD/field alimentando o advice — ver F18 §5).
4. **ts em ms:** o dict da mão reconstruída só expõe datetime de 1s; o `ts` em ms existe no cru
   (`data.ts`, lido em `replay_reader._reconstruct_room`). Irrelevante se a junção passar a ser por
   `game_counter` (exata), mas útil como desempate se ainda se usar janela.

---

## 3. Recomendação de próximo passo (papel)

Ordem por retorno × custo, tudo display-only e em sombra; nada arma, nada é código neste passo.

1. **(Mais barato, alto retorno) Junção exata por `game_counter` no reader.** `decisoes.frame` já é o
   `game_counter` para Suprema; o reader só precisa casar por `(roomID, game_counter)` em vez de janela+cartas.
   Deriruba `associacao_provavel` e **prepara** o encaixe da faixa pós-flop (a mesma chave serve ao `of1_shadow`).
   É mudança no `replay_reader.py` (um passo futuro, fora deste inventário). **Candidato de "hand-id compartilhado"
   do F17 — já existe, só falta usar.**
2. **(Sem código novo de produto) Rodar uma sessão com `NVT_OF1_SHADOW` ligado** para **popular** o
   `of1_shadow.jsonl` (hoje inexistente). Depois o replayer pode exibir a **faixa de sombra OF-1 por rua** (chave
   exata da §2). É o primeiro pedaço de "rota pós-flop" exibível, honestamente rotulado como sombra de um nó.
3. **(Fecha a lacuna de fato) Logar a decisão pós-flop REAL** — espelhar no caminho pós-flop vivo o que o
   `decisoes.jsonl` já faz no pré-flop: 1 registro por spot pós-flop com `frame`=`game_counter`, `table`=roomID,
   `street`, `recommended`/`size`/`node`/`authority`/`result_state`. Isso é uma **frente própria em sombra** (padrão
   F14/F18: sidecar, invariância byte-a-byte, diff enumerado), **não** este inventário. Só então a rota pós-flop
   inteira (não só OF-1) aparece no replayer, casada 1:1 pela mesma chave.
4. **(Opcional) Promover `villain_stats_shadow` a badge de read por rua** — só se ganhar `hand_id`/`game_counter`
   e corpus de Suprema; hoje é PPPoker e sem id de mão, serve pouco ao replayer.

---

## 4. Cercas honradas

Nenhum código. Nenhum arquivo de produto alterado. GUI não aberta, agente não rodado, nada armado. Único arquivo
criado: este doc. Leitura apenas de logs e fontes. Rota do cérebro, decisão e clique **intocados**.

---

*F21 — inventário read-only. A fiação da rota pós-flop no replayer (itens 1–3 acima) abre como frente própria a
partir desta recomendação, com a homologação da Camille.*
