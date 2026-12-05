# Inventário da arquitetura de CAPTURA existente + limitações reais + alternativas (Fase 2)

**Data:** 2026-12-05 · **Natureza:** inventário técnico do que **já existe e funciona** (não é reprojeto). Objetivo: evoluir a inteligência de adversários **preservando** o mecanismo funcional. Ambiente: Next, modo sombra, isolado da decisão.

## 1. Como a captura funciona HOJE (evidência no código)

**Modelo compartilhado — `protobuf_state.py`:** estado multi-assento `players:[{seat, uid, name, stack, sit, hascard, cards, act}]`; `_active` = assentos com `uid`+`hascard`; posições atribuídas por dealer/SB/BB. **Já é multi-jogador por desenho.**

| Plataforma | Canal (read-only) | Observação de TODOS os assentos |
|---|---|---|
| **PPPoker** | Frida il2cpp — `research/ppp_il2cpp/capturar_maos.js` | **Fluxo de ações completo:** `OnActionBRC{seat, actionType, amount}` por assento; `OnDealerInfoRSP`/`OnRoundStartBRC` (botão/SB/BB + stacks de todos); `OnSeatStatusBRC`/`SitDownBRC` → **seat→uid+nick+stack+bounty**; `OnShowHandRSP`/`OnWinnerRSP` → cartas no showdown. Herói = único assento com carta face-up. |
| **Suprema** | hook SSL_read — `suprema_hand_builder.py`/`suprema_state.py` | Servidor manda **ESTADO** (snapshots `game_seat`), não ações. O builder **infere** a ação de cada assento pelo campo `role` (0=ocioso, 82=SB, 93=BB, família 2x=call/raise, família 4x=fold). seat→uid de `room_status.seats`. Todos os assentos observados; uid do herói aprendido 1x e persistido. |
| **X-Poker** | WSARecv — `xpoker_state.py`/`capturar_xpoker_net.py` | **Eventos de ação explícitos** `TEXAS_ACTION_*` (SB/BB/ANTE/FOLD/CHECK/CALL/RAISE/BET/ALLIN) com `actionChips`+`remainingChips` por assento; `ActionInfoBroadcastBRC` → to_call/raise exatos do jogador da vez; `seat_uid` de `TexasGameDetail/SelfDetailRSP`. |

**Armazenamento → perfil (já em sombra):** `hand_accumulator.py` monta histórico H2N (todos os assentos, todas as streets) → `field_exploit.build_field` → `build_exploit_db(min_hands=200)` → `logs/exploit_db.json` (por uid: `hands`, `stats` vpip/pfr/3bet/cbet/foldcbet/af, `category`, `tags`). `villain_stats_shadow.py` liga o `exploit_db` ao `advise_postflop` em **SHADOW** (`NVT_VILLAIN_STATS=shadow` default): calcula a decisão COM e SEM `villain_stats`, loga cobertura de uid e o DELTA, **não muda a decisão viva**. **A camada de exploração em sombra já existe** — a Fase 2 a amplia, não a cria.

## 2. Limitações REAIS para "observar todos os jogadores" (fatos + impacto)

1. **Cartas do vilão antes do showdown são, por fato de protocolo, não observáveis.** O cliente só recebe as cartas dos oponentes no showdown; mão muckada nunca é revelada. **Impacto específico:** o perfil de adversário é necessariamente **baseado em AÇÕES** (o que apostou/pagou/foldou por street) + amostras de showdown — nunca em range de cartas oculto. Não há mudança de arquitetura que recupere o que o servidor não envia. (É o padrão do `exploit_db` hoje.)
2. **Atribuição seat↔uid é a chave do perfil.** As ações de um assento só viram perfil se o `uid` daquele assento for capturado. Já é capturado (PPPoker SeatStatus; X-Poker TexasGameDetail; Suprema room_status), mas quando o uid falta/for parcial, as ações ficam **não atribuíveis**. **Impacto:** com `min_hands=200`, assentos de amostra fina ficam de fora → "nem todo jogador observado vira perfil utilizável".
3. **Suprema: ação é INFERIDA do `role` de estado**, não evento explícito. **Impacto:** fidelidade menor em transições raras de role vs PPPoker/X-Poker (eventos explícitos com chips). Bounded, mas real.
4. **X-Poker: assento do herói** (HERO_SEAT_UNKNOWN até o handshake de entrada). **Impacto:** afeta a decisão do HERÓI, **não** a observação dos vilões (stats de vilão acumulam por `seat_uid` independentemente). Já tratado por abstenção + `set_hero_seat()`.
5. **Cobertura = só mesas com captura anexada enquanto roda.** Sem observação retroativa; perfis crescem só em sessões vivas com captura ativa.

## 3. Alternativas técnicas COMPATÍVEIS (sem substituir o que funciona)

Todas preservam os três coletores atuais e adicionam camada por cima, em Next/sombra:

- **A1 — Perfis provisórios com confiança por amostra.** Emitir perfil abaixo de 200 mãos, **ponderado por tamanho/confiabilidade** (Blueprint Módulo 5: amostra/período/confiabilidade). Amplia a cobertura de "todos os jogadores" sem novo canal de captura.
- **A2 — Persistir o fluxo de ações por assento** (não só o texto H2N) no store da Fase 2 (envelope `EVENTOS_V1`), permitindo recomputar stats mais ricos (buckets de sizing, sequências de linha) para **cada** assento observado. Usa a captura existente; só adiciona armazenamento.
- **A3 — Normalizar os três coletores no `EVENTOS_V1`** (adaptadores): PPPoker `OnActionBRC`, Suprema inferência de `role`, X-Poker `TEXAS_ACTION_*` já entregam ação por assento → unificar num envelope torna o perfilamento **agnóstico de plataforma**. **Preserva** cada captura (camada por cima, não troca).
- **A4 — Robustez de seat↔uid.** Persistir `seat_uid` entre frames por mesa; no X-Poker, capturar o assento do herói pelo handshake de entrada. Incremental; eleva a cobertura de atribuição (limitação nº 2).

## 4. Preservação (regra)
Os três coletores **funcionam** e alimentam o `exploit_db`. **Não substituir** sem necessidade técnica demonstrada. A Fase 2 adiciona, em Next e em sombra: normalização (A3), persistência rica (A2), confiança por amostra (A1) e robustez de atribuição (A4) — sem tocar o caminho real de decisão (v5 §6.1) nem o Stable.
