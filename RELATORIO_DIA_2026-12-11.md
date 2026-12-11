# Relatório do dia — NVT / Henrique — 2026-12-11

**Para:** Camille (revisão) · **De:** sessão de engenharia (Eduardo) · **Build vivo:** `8ec89b4` (pacote Desktop `NVT-Henrique-2026-12-11-8ec89b4-pacote`)

Regras respeitadas o dia todo: **defeito vira ITEM, não remendo ao vivo**; **nunca armar/clicar sem green**; **sem autonomia de decisão** (Eduardo decide, Camille ratifica); **piso de think ≥3s intocável**. Nenhuma correção de produção foi aplicada ao vivo — o que segue são diagnósticos cravados + tooling READ-ONLY + itens para sua ratificação.

---

## Frente 1 — Sessão viva Suprema / PPPoker (diagnóstico)

### ✅ Feito
- **Fix do "PPPoker cego" entregue no rebuild `8ec89b4`**: o emitter escrevia `estado_mesa.json` no caminho errado no build congelado (frozen path overshoot). Corrigido com `_logs_base(here, frozen)`; pacote reempacotado e atalho repontado.
- Monitor ao vivo (READ-ONLY) acompanhando decisões/cliques/flags/sit-out durante a sessão.
- Análise forense do PPPoker por subagente dedicado (em paralelo, sem interromper a sessão).

### 🧪 Testado / 📥 Evidência
- `suprema_agente_2026-12-11.log`, `pppoker_agente_2026-12-11.log`, `shadow/decisoes.jsonl`, `click_shots/`.
- Reconciliação decisão × clique por mesa; classificação de aborts; contagem de leituras.

### ✔ Validado (com evidência de log)
- **PPPoker fix confirmado ao vivo**: `estado_mesa.json` passou a aparecer em `_internal/logs` (local certo); PPPoker voltou a perceber.
- **Suprema — RAISE e ALL-IN não executam**: linha repetida `PLANO=raise -> ABSTÉM: coluna não localizada (ação multi-passo sem coluna)` (clique vem com `col=mNone`). Idem `PLANO=all_in` (ex.: **AKo no CO abstido** = shove premium perdido). Fold/call/check passam (clique único por visão `CLICOU_VISAO`). **Placar: ~67 eventos de abstenção/vez-caiu/não-age vs ~22 cliques.** Resultado: na Suprema o Henrique **só folda**; **0 decisões pós-flop em 93** (nunca sobe → não entra em pote).
- **PPPoker — COMITA sim** (12 cliques `FOLD/CALL/CHECK OK`) e **decide pós-flop** (ex.: `BB J8 em board 7h6s6h → check`). A ausência em `decisoes.jsonl` é de **canal** (esse arquivo é da Suprema), não de não-commit. O que falha: **RAISE** (`NO_RAISE_PANEL`/`SEM_BOTOES`) e **confirmação de vez** (`sig=NO/UNKNOWN strict=True` não confirma a vez do herói por 8–40s num relógio de 15s → watchdog `DESISTE` 7×; `_myTurnTs` ruidoso/negativo). Os 13 `ABORT_PASSED`+1 `ABORT_HAND` são **guarda-stale LEGÍTIMA** (board/to_call mudaram) = sintoma, não a doença.
- **Motor de aceleração EXONERADO** (refutada a hipótese de subcontagem): `think=3,0s` (piso) com `telas=3`, `n=1` do PPPoker correto. **Nada a mexer em `human_timing`/`screen_count`.**

### 🧩 Síntese
Henrique executa **fold/call/check (passivo)** nas duas plataformas; **toda agressão multi-passo (raise + all-in + probe/bet pós-flop) está morta** — Suprema por `col=mNone`, PPPoker por `NO_RAISE_PANEL`. É **EXECUÇÃO**, não estratégia. O "morre no pós-flop / chega ao check por timeout" é efeito disso + vez que cai.

---

## Frente 2 — X-Poker: de esqueleto cego a protocolo legível

### ✅ Feito
- **Recon de rede** do cliente (`X-Poker.exe`, PonyTech, x86 32-bit, 1 processo/mesa): stack = **OpenSSL (`libssl-1_1`/`libcrypto-1_1`) + libwebsockets (`websockets.dll`) + libcurl + libuv + Cocos + Lua**.
- **Protocolo decifrado**: o dado de jogo chega **PLAINTEXT por `WS2_32!WSARecv`** (não por `SSL_read` — 0 bytes lá). Formato do fio = **JSON** `{"proto_type":"pk.XxxBRC","proto_body":"<base64(protobuf)>"}`. O **`proto_type` é o envelope cmd-id→tipo que faltava** → decode **determinístico** `xpoker_proto.decode(proto_type, b64(proto_body))` (sem `try_decode`).
- **Tooling criado (READ-ONLY, nunca clica):**
  - `xpoker_net.py` — hook `WSARecv` + `JsonFrameExtractor` (reusado da Suprema) + decode por `proto_type`; teardown QUIESCE (sem crash no 32-bit).
  - `capturar_xpoker_net.py` — grava material + tally por tipo.
  - `xpoker_state.py` — modelo normalizado da mão (board/rua/pote/blinds/ações/vez) + **decode de cartas**.
- **Codificação das cartas crackeada** (do board real `[771,524,514,517]`): `rank = code & 0xFF` (2–14), `suit = code >> 8` (0–3). (Ordem das letras de naipe provisória — validar em showdown.)

### 🧪 Testado
- Captura ao vivo em mesa de torneio ativa → **29 mensagens reais** gravadas (`logs/xpoker_raw/ws_7164.jsonl`).
- Attach/teardown Frida em cliente 32-bit: **sem crash** (QUIESCE funciona).

### ✔ Validado
- **Decode determinístico lê o jogo**: `TexasGameActionBRC` (ação/chips/seat), `TexasRoundBeginBRC` (board por rua), `TexasRoundEndBRC` (pote), `ActionInfoBroadcastBRC` (**a vez + `require_call`/`min`/`max` raise**), `CompetitionBlindDetailBRC` (blinds).
- **`xpoker_state` + testes: 18/18 verdes** (proto + agente + state), **incluindo replay do material real** — reconstrói board (≥3 cartas), pote e vez a partir dos 29 msgs.

---

## 📋 ITENS para a Camille (ratificar abordagem → implementar à parte; nenhum mexe em `human_timing`/`screen_count`)

1. **Suprema — raise/all-in `col=mNone`**: resolver o mapeamento `roomID→coluna` ou estender a rota `_raise_by_vision` ao worker assíncrono, para a ação multi-passo (Aumentar→size→Confirmar) não depender da coluna. **Maior ROI** (a Suprema já percebe e clica; só trava a agressão).
2. **PPPoker — confirmação de vez + raise por visão**: reconciliar a assinatura `sig=NO/UNKNOWN strict=True` do agente com o sinal do emitter que JÁ acerta (`heroTurn=true`, `actSeat==heroSeat`, `_myMin/_myMax` válidos) como fallback dentro da janela `leftT` (nunca clicar fora da vez); investigar `_myTurnTs` ruidoso; + consertar raise por visão (`NO_RAISE_PANEL`).
3. **A6o call-off exploratório sendo EXECUTADO**: `advise_call_off` sintetiza call-off por equity (47,31% ≥ 45,18%) com range de vilão (jam Nash 25bb) largo demais, marcado `execution_allowed=False/exploratory=True` — mas a ação é executada. Decidir: estreitar range / respeitar o gate exploratory.
4. **Spew multiway (57s 3bet-jam)**: o classificador de `3bet_shove` não exclui pote multiway → shove inexistente. Excluir multiway do shove de valor.

---

## ⏭ Próximos passos

**X-Poker (desbloqueado; falta só material):**
- Capturar **1 mão completa** (`TexasGameStartBRC`=assentos + `TexasSelfHandBRC`=cartas do herói — não vieram no material parcial) quando houver mesa ativa.
- Escrever `xpoker_state.to_estado_mesa()` no **formato `estado_mesa.json` do PPPoker** (o `xpoker_agente` consome via `pppoker_replay.load_capture`/`decide_entry` — mesmo cérebro).
- Ligar `iniciar_xpoker` → agente **percebe em DRY**. Validar ordem das letras de naipe num showdown.
- Execução/clique (Cocos) = etapa posterior, só depois do DRY green.

**Suprema / PPPoker:**
- Camille ratifica os itens 1 e 2 → implementar à parte → rebuild. São o **maior ROI** (essas plataformas já jogam, só precisam destravar a agressão).

---

### Anexos / arquivos
- Tooling X-Poker: `xpoker_net.py`, `capturar_xpoker_net.py`, `xpoker_state.py`, `test_xpoker_state.py` (18/18 verde).
- Material: `logs/xpoker_raw/ws_7164.jsonl` (29 msgs).
- Memórias do dia: `nvt-suprema-raise-abstem-coluna-mnone-1211`, `nvt-xpoker-net-recon-1211`.
