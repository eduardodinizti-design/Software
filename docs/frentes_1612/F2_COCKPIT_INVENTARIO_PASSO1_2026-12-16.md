# F2 — Cockpit Tracker/HUD · Passo 1: inventário read-only das fontes

**Despacho:** Camille — F2 (frente paralela, worktree própria; dono único do `painel_cockpit`). Passo 1 = inventário read-only das fontes. Passo 2 = construir os painéis (display + marcação). **Escrita de tag na base do agente = sub-passo separado, com portão da Camille, APÓS este inventário nomear a base.** Não toca `suprema_agente`, autoridade nem clique.

**Escopo/dono (Regra 9):** dono único = **`painel_cockpit`** (e seu HTTP/API headless). **Não escreve** em `suprema_agente`, executor, autoridade ou clique.

---

## 0. O que o cockpit JÁ consome (FASE 1, pronta — não reconstruir)

`painel_cockpit.py` é HEADLESS (HTTP + contrato), tela "Visão Geral": KPIs, lucro, volume/hora, por plataforma. Fontes atuais:
- `logs/metrics/torneios_suprema.jsonl` (contrato `session_summary`, via `ss.load_rows`) — KPIs/lucro/por-sala/por-conta/resultados.
- `logs/estado_mesa.json` — estado vivo.
- `logs/agent_cmd.json` (seq++) — controle do agente (start/pause/resume/stop) que o launcher executa. **(display de controle já existe; F2 não arma nada.)**
- grade via `grade_store` (`GET/POST/PUT/DELETE /api/grade`, import do dia).
- `logs/metrics/result_edits.json`, `logs/day_presets.json`.

## 1. Mãos com ROTAS (fonte para o painel de mãos)

- **Por-mão H2N** (formato PokerStars, com `*** FLOP/TURN/RIVER ***`): `%LOCALAPPDATA%\NvtTracker\live\c0\…\*.txt`. Emissores: `hand_history.py`, `hand_history_emit.py`, `hand_accumulator.py`, `hand_text_sink.py`.
- **Decisões/rota do cérebro por rua**: `logs/shadow/decisoes.jsonl` (spot, node_id, gto_recommended, bot_action, authority, result_state, click_result — agora com `POSTFLOP_FRACTION` e `size_bb` após os commits de hoje).
- **Frames crus (evidência durável)**: `logs/suprema_raw/*.jsonl` (ts epoch).
- **Correlação rua↔clique**: `logs/suprema_c0.log` (linhas `>>> PRE/POS … board=[…] CÉREBRO=… PLANO=…` + `CLIQUE[…]`).

## 2. Stats de vilão (fonte para o painel de jogadores)

- **`exploit_db.json`** (chaveado por **ID do jogador**) — carregado por `field_live.load_exploit_db`.
- `villain_stats_shadow.py` → `field_live.hud_from_seats` (HUD por assento, cacheado por mtime).
- Camadas: `field_stats.py`, `field_exploit.py`, `hud_exploit.py`, `bot_exploit.py`.

## 3. Base de TAGS que o AGENTE lê (nomeada — pré-requisito do sub-passo de escrita)

**A base é `exploit_db.json`** (mesmo arquivo dos stats, chaveado por ID). A camada de tags: `player_tags.py` (modelo/canonicalização) e `tag_plan.py` (plano de tag; `canonical(manual)`), consumida por `bot_exploit.py`/`postflop_exploit.py`. A "lei das cores" (classificação visual do vilão) mapeia sobre o tag/stat do ID.

> **Portão:** o painel pode **exibir e marcar** à vontade. **Escrever tag de volta em `exploit_db.json`** (a base que o agente lê) é o **sub-passo separado, com portão da Camille** — fica fora do Passo 2 até ela liberar.

## 4. Ciclo do TORNEIO (buy-in → queda/posição)

- **Buy-in / grade do dia**: `grade_store.py`, `grade_reader.py`, `grade_do_dia.py`, `grind_planner.py` (buyin==ficha; MICRO/LOW).
- **Resultado/posição/queda**: `table_reading/tournament_end.py` (ranking, players_left, hero_rank), `alarmes.py` (FT/ITM/queda), `logs/metrics/torneios_suprema.jsonl` (session_summary final).
- **Fase/ICM e PKO**: `mtt_rank.py` (FT/ICM), `bounty_model.py`/`bounty_reader.py` (bounty/KO).

## 5. Passo 2 (a construir — NÃO neste passo)

Painéis: (a) **mãos com rotas** (lista + rota por rua, favoritar/marcar), (b) **jogadores** (stats + tag pela lei das cores), (c) **HUD central**, (d) **torneios coerentes** (buy-in→posição→lucro, fase/PKO). **Display e marcação apenas.** A escrita de tag na base é sub-passo com portão da Camille.

**Pendência p/ o build:** criar a worktree própria do F2 (dono `painel_cockpit`) antes de escrever qualquer código (Regra 9).
