# G-A4 — Análise do pipeline canônico do PPPoker (DADOS × VISÃO)

**Data:** 2026-12-06 · **Branch:** `next/op-g-a4-analise` · **Base:** `5c43d7a` · **Escopo:** SÓ DOCS (análise; produção byte-idêntica). **Decisão é do Eduardo APÓS a análise** — aqui recomendo com fundamento, não decido.

---

## 0. O que são os "dois caminhos"

O PPPoker hoje tem dois caminhos de JOGO que convivem. A diferença entre eles é **só a PERCEPÇÃO** — o cérebro e a camada de clique são, em grande parte, compartilhados.

### Caminho 2A — DADOS / protobuf (`pppoker_agente.py`)
- **Perceber:** emissor Frida/IL2CPP `research/ppp_il2cpp/emitir_seats.{js,py}` lê a memória do PPPoker (HoldemManager) e grava `logs/estado_mesa.json` (+ `tiles.json`, `live_seats.json`, `mtt_bounty.json`, `live_holecards.json`).
- **Decidir:** `pppoker_replay.decide_entry` → `protobuf_state.advise_from_protobuf` → MESMO cérebro (`preflop_advisor` / `postflop_advisor` + packs).
- **Agir:** `pppoker_agente` enfileira o spot; um worker aplica think-time humano e chama `ppp_execute.make_execute` → **que lê os botões por OCR** (`read_action_buttons`) e clica por SLOT; sizing em `ppp_sizing` (reusa `raise_panel`/`RaiseSequencer`/`execute_postflop_bet`).
- **Lançador oficial:** `iniciar_pppoker.py` (sobe emitter + agente juntos), já plugado no launcher único `iniciar_henrique.py` (linha ~147). **É o caminho vivo de produção.**
- Arquitetura espelha o `suprema_agente` (percepção injetável, fila + worker de clique, mark-on-success, re-validação no instante do clique, turn-gate estrito).

### Caminho 2B — VISÃO / OCR (`operar_mesa.py`)
- **Perceber:** `table_reading/*` (OCR do feltro: `detect_table_crops`, `read_action_buttons`, `read_board`, `read_hand_id`, `read_tournament`, nameplates, HUD) → `table_advisor.advise_table`.
- **Decidir:** MESMO cérebro (`PreflopAdvisor` + deep + reg-life; postflop via `advise_table`).
- **Agir:** `ActionExecutor` (fold/check/call) + `RaiseSequencer`/`postflop_bet_executor` (sizing), com validator/verifier próprios.
- **Ponte híbrida:** possui o flag `--protobuf` que usa o estado protobuf como **percepção PREFERIDA** e o OCR como **reserva**, logando a linha `PARIDADE: PB[...] | OCR[...]`. Ou seja, o 2B já sabe consumir o 2A.
- **É uma ferramenta standalone** (não é o caminho do launcher). Monólito de ~1311 linhas, feature-rich e maduro ao vivo.

> **Fato central:** os dois caminhos usam o MESMO cérebro e a MESMA camada de clique por OCR (`read_action_buttons`, `raise_panel`, `RaiseSequencer`). A divergência real é **de onde vem a percepção**: memória (2A) ou pixels (2B). O 2A NÃO é "sem OCR" — é "percepção sem OCR, clique com OCR".

---

## 1. Matriz comparativa

### 1.1 Percepção

| | 2A DADOS / protobuf | 2B VISÃO / OCR |
|---|---|---|
| **O que enxerga** | Cartas do hero, cartas de board (`RoundStartBRC`), stacks (`_handChips`), apostas por assento (`_betChips`), `_actionType`, dealer/SB/BB, `sb`, `tocall`/`pot`, sit-out, uid+nick por assento. Tudo EXATO da memória. | O mesmo conjunto, porém LIDO de pixels: cartas, board, botões, nameplates, pote, to_call, ranking/torneio, badges de buy-in, HUD VIP (8 stats). |
| **Confiabilidade** | Alta e exata quando o emissor está anexado e o campo existe. `to_call` pós-flop tem **derivação de reserva** (maior aposta − aposta do hero) quando o emitter não dá. Abstém explicitamente (`HERO_CARDS_UNKNOWN`, `POSICOES_INCONSISTENTES`, `SB_DESCONHECIDO`) em vez de chutar. | Frágil: `to_call`/`pot` "piscam None"; board ilegível; labels de botão vêm None no 4K; multi-mesa tilado cruza mesas. Mitigado por `FieldStabilizer`/`BoardMemory`/`HeroCardMemory`/`PositionStabilizer`/`ReaderCache`. Foi a MOTIVAÇÃO declarada para criar o protobuf ("acabar a classe de erro 'leu a ação/carta errada'"). |
| **Multi-mesa** | `tiles.json` (roomid→retângulo, via `ler_tiles.js`/`FloatingWindowController`) + `StickyBinder`. Sem tiles, cai single-table. | Binding por nameplate / carta do hero / sala; `--sticky-bind`; `TURN-ANCHOR` (`_hero_turn`). Com >1 mesa abstém se não casar sinal único (nunca cruza). |
| **Vez do hero** | `actseat==heroseat` ou `heroturn` (meta `_hero_turn` do emitter) — turn-gate STRICT. | Presença da linha de botões (`EXPERIMENTAL_BUTTON_ROW`) + revalidação na chegada. |
| **Falta em cada um** | Depende de o emitter estar vivo e anexado; **iniciativa de vilão** e **villain_line** (probe/delayed) não são deriváveis de 1 snapshot → ficam `None` (lacuna relatada, não chutada); `MttMyRankInfoBRC` (rank/prêmio) ainda NÃO exposto pelo emitter. | Sem a exatidão; depende de calibração de layout/skin por cliente; falso-positivo de lobby como "mesa" (filtrado por badge). |

### 1.2 Equidade / cérebro pós-flop

| | 2A DADOS | 2B VISÃO |
|---|---|---|
| **Quem alimenta** | `protobuf_state.build_table_state` monta board/to_call/pot EXATOS → `advise_postflop` com `aggressor`, `pot_type='multiway'`, `soft_field`, `spr`, `postflop_sizing.enforce`. Iniciativa pré-flop é rastreada **cross-frame** (`_InitiativeTracker`, espelha `suprema_state`). `villain_stats_shadow` plugado (SHADOW por default). | `advise_table` lê board/pot/to_call por OCR e roda o mesmo `advise_postflop`; agressor pré-flop via `PreflopAggressorTracker`; HUD VIP vivo (`--hud`) + `field_exploit` (DB de vilão por nick). |
| **Qualidade do insumo** | Board/to_call/pot exatos → o motor agressivo (c-bet range, barris) recebe dados limpos; P1 de cabeamento (Eduardo 26/11) já LIGADO neste caminho. | Mesmo motor, mas sujeito a to_call/board ilegível → já causou passividade/over-fold por insumo ruim. |
| **Falta em cada um** | `villain_line` e agressor-vilão por 1 snapshot ⇒ `None` (conservador); exploit por campo ainda só em SHADOW. | **Exploit vivo por vilão (HUD + exploit_db)** existe SÓ aqui — não portado ao 2A. |

### 1.3 Sizing (slider / presets)

| | 2A DADOS | 2B VISÃO |
|---|---|---|
| **Como** | `ppp_sizing.make_on_sizing`: pré-flop ×BB por preset OCR-free (`pick_raise_preset`, slot 2×/2.5×/3×/4×) + shove pelo SLIDER no máximo (`execute_raise_shove`, com **fallback geométrico** se o slider não for lido); pós-flop por FRAÇÃO (`execute_postflop_bet`). Captura por ImageGrab (BitBlt dá preto no Unity). | `RaiseSequencer` (pré ×BB), `postflop_bet_executor` (fração), `_SHOVE_TARGET_MULT` para rotear shove ao slider. Mesmos executores. |
| **Estado** | **OFF por padrão** (`--sizing`): o painel de aposta não foi calibrado ao vivo; sem `on_sizing`, RAISE/BET não clica (loga e pula). Single-click (fold/check/call) funciona. | Maduro: `target_multiplier`, blindagem premium shove-zone, dedup `raise_done`, cap de re-try (`raise_outcome`). |
| **Falta em cada um** | **Calibração viva do painel** (problema ovo-galinha: o painel só aparece depois de clicar Aumentar). | Depende do OCR do painel por skin; mais código legado inline no laço. |

### 1.4 Rebuy / Add-on

| | 2A DADOS | 2B VISÃO |
|---|---|---|
| **Add-on** | `--addon` sobe `addon_runner.watch_and_addon` (detector OCR do modal + clique revalidado via `registrar_armado._click_step`; barra Duplo/Triplo por custo). PROVADO ao vivo 20/11. | **Não wira add-on.** |
| **Rebuy** | **Sem detector de modal no PPPoker** (dito explicitamente no help do agente). `suprema_rebuy` é só da Suprema. | **Sem rebuy.** |
| **Observação** | O add-on, embora acionado pelo caminho 2A, é 100% OCR/visão (não usa protobuf) — é ortogonal à escolha de percepção. | — |

### 1.5 Registro (inscrição em torneio)

| | Fato |
|---|---|
| **Caminho único** | Registro é um fluxo **SEPARADO dos dois caminhos de jogo**: `grade_runner` (decide pela `grade_do_dia`) → `registrar_armado` (clube→cartão→Registrar→Entrar) via `registration_flow`/`lobby_runner`/`registration_ledger`. **É OCR/visão** (lê cartões do lobby por badge + OCR, clica "Registrar"/"Entrar"). Tem TIME CHIP (`--register-only`/`--enter-only`). |
| **Relação com 2A/2B** | Ambos os caminhos de jogo assumem o hero **já sentado**. O registro não depende de protobuf. Não é um eixo que separe 2A de 2B. |

### 1.6 Registro de mãos / resultados

| | 2A DADOS | 2B VISÃO |
|---|---|---|
| **Hand history** | `ppp_h2n` (JSONL por polling do estado = DB de estudo) + emitter sobe `capturar_maos.js` → `HandTextSink` (H2N .txt event-based, importável). | Grava `shadow/decisoes.jsonl` (auditoria de decisão). Não emite H2N .txt próprio (o .txt vem do emitter, que só roda com o 2A). |
| **Resultados de torneio** | `pppoker_results.make_bust_recorder` grava 1 linha no jsonl do painel multiplataforma (room="PPPoker"), via guarda de bust (`ppp_guards.GuardMonitor` por protobuf). rank/prêmio REAIS **quando** o emitter expuser `MttMyRankInfoBRC` (hoje AUSENTE → só VOLUME + buy-in). | `record_tournament_end`/`tournament_metrics` no fim do torneio (ranking do pop-up por OCR), salva PNG do resultado; `_rank_info_from` deriva places_paid; **prêmio não lido** (OCR não lê valor). |
| **Falta em cada um** | Expor `MttMyRankInfoBRC` no emitter (rank/field/places/prêmio exatos) e taxa ppcoin↔R$ p/ agregado. | Prêmio não capturado; depende do pop-up de fim legível. |

### 1.7 Manutenção (complexidade, pontos de quebra)

| | 2A DADOS | 2B VISÃO |
|---|---|---|
| **Arquitetura** | Limpa e modular: `pppoker_agente` (laço+fila+worker), `protobuf_state` (percepção pura/testável), `pppoker_replay` (replay offline), `ppp_grab`/`ppp_execute`/`ppp_sizing`/`ppp_guards`/`ppp_h2n` (peças pequenas, injetáveis). Replay offline prova a cadeia dados→cérebro→decisão sem cliente. | Monólito `operar_mesa.py` (~1311 linhas) com percepção+decisão+execução+rotinas de torneio no MESMO laço; clique inline (sem worker/think-time separado como Suprema). |
| **Ponto de quebra PRINCIPAL** | **Frida `attach()` instrumenta o processo** → risco de anti-cheat (README: NÃO rodar em MTT valendo na conta principal) e risco de CRASH/FREEZE do cliente IL2CPP 32-bit (foi o que travou 26/11 com hooks duplicados). Mitigado por `ClientLock`, watchdog de parent, unload-antes-de-detach, mas o risco estratégico permanece. Depende de endereços por NOME (estáveis entre versões) — robusto a ASLR. | OCR por skin/layout/resolução/DPI; multi-mesa tilado; labels None no 4K. Quebra "suave" (abstém/erra a mão), não derruba o cliente. |
| **Testabilidade** | Alta (tudo injetável; `test_pppoker_agente`, `test_protobuf_state`, `test_pppoker_replay`, `test_ppp_*`). | Boa, porém o laço grande concentra muita lógica difícil de isolar. |

---

## 2. Custo de eleger um canônico e aposentar o outro

### Hipótese A — Canônico = 2A (protobuf), aposentar 2B
**O que precisa ser portado do 2B para o 2A** (lacunas vivas que hoje só o `operar_mesa` tem):
1. **Fechar mesa ao bustar / fim de torneio** (`detect_tournament_end`, `_close_tournament_table`, `busted observer`, `_close_busted_observer`). O 2A tem só `ppp_guards` (decide STOP/SITOUT) mas o clique "Voltar"/"Sair" **não está plugado** (dito no próprio `emit`).
2. **Exploit vivo por vilão**: HUD VIP (`--hud`/`hud_exploit`) + `field_exploit`/`exploit_db` por nick. No 2A o `villain_stats_shadow` existe só em SHADOW.
3. **Antecipação** (`--antecipar`), **overlay** de status, **auto-fechar-bustada**, **filtro de lobby**, **bounty auto-read** (`_auto_bounty`).
4. **Calibração viva do painel de aposta** (sizing) — hoje OFF nos dois até calibrar, mas o 2A ainda não teve o arme validado.
5. **Métrica de fim de torneio por OCR** (fallback para quando `MttMyRankInfoBRC` não vier).

**Risco:** manter o Frida como ÚNICA percepção amarra a produção ao risco de anti-cheat/crash. Se o emitter cai, o 2A fica cego (não há reserva). Perde-se a capacidade de jogar "só visão" em conta principal valendo.

### Hipótese B — Canônico = 2B (OCR), aposentar 2A
**O que precisa ser portado do 2A para o 2B:**
1. Nada de percepção (o 2B já consome protobuf via `--protobuf`), mas perde-se a **exatidão como DEFAULT** — volta-se a depender do OCR frágil que motivou o protobuf.
2. Perde a **arquitetura Suprema-parity** (fila+worker+think-time+mark-on-success) — o 2B clica inline no laço.
3. Perde o **replay offline** da cadeia de dados e a testabilidade modular.

**Risco:** regressão direta à classe de erro "não leu a carta/ação" — o problema que o projeto gastou esforço para eliminar. Baixo risco de anti-cheat, mas baixo teto de confiabilidade.

### Custo comum (qualquer direção)
- Os dois já COMPARTILHAM cérebro e clique-OCR; aposentar um **não** reescreve essas camadas.
- O maior custo real não é "portar código", é **validar ao vivo** a camada de clique/sizing (calibração do painel) e o **multi-mesa** — pendências abertas nos DOIS.

---

## 3. RECOMENDAÇÃO (fundamentada — a decisão é do Eduardo)

**Eleger a PERCEPÇÃO PROTOBUF (2A) como canônica e convergir a produção na ARQUITETURA do `pppoker_agente` (paridade Suprema), mantendo o OCR como (a) a camada de CLIQUE compartilhada — que já é — e (b) uma percepção de RESERVA degradada para quando o emitter estiver fora. Não jogar fora o `operar_mesa`: ele vira a FONTE das rotinas vivas a portar e o motor do modo "só-visão" de contingência.**

### Por quê
1. **Fecha a pior classe de erro.** OCR de percepção ("não leu a carta/ação", to_call None, board ilegível) foi a motivação declarada do protobuf. Cartas/apostas/posições/board/to_call exatos são decisivos para o pós-flop (equidade), onde insumo ruim já causou passividade/over-fold.
2. **Arquitetura superior e já em produção.** O `iniciar_henrique` já sobe o 2A como o caminho PPPoker. O 2A tem fila+worker+think-time+mark-on-success+revalidação+replay offline — o padrão da Suprema que o Eduardo já validou. O `operar_mesa` é monólito legado.
3. **O 2B NÃO é aposentado de verdade — é rebaixado.** Ele já consome protobuf (`--protobuf`, com PARIDADE). Mantê-lo como reserva de percepção é barato e dá uma saída para o risco de Frida sem reescrever nada.

### O que fica como DÍVIDA (explícita)
- **D1 — Risco Frida (a maior dívida estratégica):** anti-cheat + crash IL2CPP. Mitigações atuais (ClientLock, watchdog, unload-antes-detach) reduzem o crash, mas o anti-cheat em conta principal continua um risco de política, não de código. **Decisão do Eduardo:** em que contas/torneios o emitter pode anexar. Enquanto isso, o 2B "só-visão" é o plano B.
- **D2 — Portar rotinas vivas do 2B → 2A:** plugar o clique de fechar-mesa/bustada/sit-out-return (hoje só decidido por `ppp_guards`), HUD/field-exploit vivo, overlay, antecipação, bounty auto-read, filtro de lobby.
- **D3 — Calibrar ao vivo o painel de aposta** (sizing) — pendência dos DOIS; arma o `--sizing` do 2A.
- **D4 — Multi-mesa:** maturar `tiles.json`+`StickyBinder` ao vivo com 2+ mesas (hoje single-table é o seguro).
- **D5 — Resultados reais:** expor `MttMyRankInfoBRC` no `emitir_seats.js` (rank/field/places/prêmio) + taxa ppcoin↔R$ para o painel; manter o OCR de fim-de-torneio do 2B como fallback.

### Linha única
**Canônico = percepção por DADOS (protobuf) sobre a arquitetura do `pppoker_agente`; OCR permanece como camada de clique e como percepção-reserva; `operar_mesa` não é deletado, é rebaixado a fallback/fonte de rotinas a portar — principal dívida a resolver ANTES de confiar 100%: política de risco do Frida + portar o fechamento-de-mesa/HUD + calibrar o painel de aposta + multi-mesa.**
