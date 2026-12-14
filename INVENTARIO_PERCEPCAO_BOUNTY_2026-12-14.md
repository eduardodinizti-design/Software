# Inventário da percepção de BOUNTY (offline) — 2026-12-14

Para a Camille. Ordem do Eduardo (14/12): inventário READ-ONLY sobre material **já
capturado**, nada ao vivo, zero código de produção. Pergunta: o bounty de cada jogador
aparece em algum canal que já lemos? Mapa campo→fonte (ou campo→gap) vs o §5 da
SPEC_ICM_PKO.

**Resultado em uma linha:** o *encanamento* de percepção dos campos por-jogador **existe**
(Suprema via rede, PPPoker via IL2CPP), mas **não há NENHUMA captura PKO real no disco** —
todo bounty capturado é **0** (torneios freezeout). A spec é "papel" não por falta de
plumbing, e sim por falta de **dado PKO verificado** + 3 campos de torneio não perceptados.

---

## 1. MAPA campo → fonte / gap (contrato §5)

### Por jogador na mesa

| Campo | Estado | Fonte / Gap (evidência) |
|---|---|---|
| **bounty atual** (cabeça = base + acumulado) | ⚠️ PLUMBING OK, DADO NÃO VERIFICADO | **Suprema (rede):** campo por-jogador `bounty` no payload → `suprema_state.py:343-344` grava `bounty_raw` (cru); cabeça atual = base+acumulado via `suprema_bounty.head_raw()` / `raw_to_bb()`. **PPPoker (IL2CPP):** `bounty` por assento em `research/ppp_il2cpp/capturar_maos.py:109,159,169` e `emitir_seats.py:116-122`→`logs/mtt_bounty.json`. **GAP:** exige (a) `BOUNTY_CHIP_SCALE` calibrado (`suprema_bounty.py:24` = `None` por padrão) e (b) base do torneio (`bounty_base`, só após ≥1 KO visto); e **nenhuma captura real tem valor ≠ 0**. |
| **ko / knockouts** | ✅ PRESENTE (schema) | **Suprema:** `suprema_state.py:345-346` grava `ko`. **PPPoker:** candidato cru em `emitir_seats.py:111`. (Valores não verificados em PKO real.) |
| **stack** | ✅ PRESENTE | `seat.stack_bb` (percepção padrão de ambas as salas; usado em `suprema_bounty.bounty_targets:84-90`). |
| **cobertura (hero cobre?)** | ✅ CALCULADO | `suprema_bounty.bounty_targets:89` (`hero_stack >= vstack`). Derivado dos stacks; não é campo de payload. |

### Por torneio

| Campo | Estado | Fonte / Gap (evidência) |
|---|---|---|
| **estrutura de bounty (split 50/50, 75/25)** | ⚠️ NO PAYLOAD, NÃO PERCEPTADO | O payload AceSoft **carrega** `bounty_type` e `bounty_bps` (visto cru em `Cash-BRASA/fixtures/mtt_capture_20261203_220144.json`: `"bounty_bps":0,"bounty_type":...`). **GAP:** `suprema_state.py` **não** lê esses campos; o split entra só como parâmetro MANUAL `--head-fraction` (default 0.5) — `suprema_agente.py:623`, `suprema_state.py:651`. `bounty_base = 2×min(reward)` existe (`suprema_state.py:252`) mas precisa de ≥1 KO observado. |
| **jogadores restantes** | ✅ PRESENTE | `game_info.playerCount → players_left` (`suprema_state.py:274`); `totalPlayerCount → players_total` (:275). |
| **prize pool restante** | ❌ GAP | Só a CONTAGEM de lugares pagos: `mttprizecount → places_paid` (`suprema_state.py:275`). O **valor** do prize pool não é lido. |
| **próximos payouts (ICM)** | ❌ GAP | ICM é **aproximação por FASE** (`preflop_advisor.ICM_STAGE_RP` + `icm_rp`), não uma escada de payouts resolvida. Nenhum ingestor de ladder de premiação. |

---

## 2. Por sala

### Suprema (AceSoft / rede)
- **Tem captura PKO real?** ❌ **NÃO.** As capturas MTT no disco (`Cash-BRASA/fixtures/mtt_capture_20261203_*.json`) têm `"bounty":0, "bounty_money":"0", "bounty_bps":0` → **freezeout**. Os dumps `logs/estado_suprema_*.json` (varridos todos) não têm `bounty_raw`/`ko`/`bounty_base` populados.
- **Bounty no payload?** ✅ Sim no SCHEMA: `bounty`, `bounty_money`, `bounty_bps`, `bounty_type` por jogador/torneio. **Por jogador?** Sim (campo `bounty` por assento). Via **REDE**, não OCR.
- O código de caça (`suprema_bounty.py`, `suprema_state._auto_calibrate_bounty_scale:595`, `is_pko_table:585`) está pronto e espera esses campos — mas nunca recebeu valor real ≠ 0 no material capturado.

### PPPoker (IL2CPP)
- **Tem captura PKO real?** ❌ **NÃO ENCONTRADA.** `logs/mtt_bounty.json` (saída automática de `emitir_seats.py`) **não existe**. A captura multitable `research/ppp_il2cpp/estado_mesa_multitable_20261120.json` e a sessão H2N `logs/maos_h2n/_live/sessao_2026-11-20_r14604046.json` mostram `"bounty": 0` por assento → não-PKO.
- **Bounty no payload?** ✅ Sim: `bounty` por assento nos eventos DealerInfo/live (`capturar_maos.py:109,154-159,163-169`); `emitir_seats._on_bounty:109-122` separa `bounty` (hero, confiável) de `reward/prize/ko` (candidatos crus). **Por jogador?** Sim no schema; valores reais PKO não capturados.

### X-Poker (Cocos / WSARecv plaintext JSON)
- **Tem captura PKO / bounty?** ❌ **NÃO / N/A.** Nenhuma ocorrência de `bounty/knockout/reward` em `capturar_xpoker_*.py`, `operar_xpoker.py`, `research/xpoker/*`. O recon de X-Poker é de cartas/estado, não PKO.

### Visão / OCR (todas as salas)
- ❌ **Nenhuma região de OCR de bounty** em `suprema_action_vision.py`, `board_memory.py`, `LAYOUT/`, `aparencia/`. O bounty é **campo de REDE**, nunca lido do feltro. (`assistir_suprema.py` só orquestra o `hunt_bounty` sobre o estado de rede.)

---

## 3. Veredito do §5 e caminho mínimo para sair do papel

**É "papel" hoje?** Em parte. O *plumbing* por-jogador (bounty_raw, ko, stack, cobertura)
**existe e está fiado** para Suprema (rede) e PPPoker (IL2CPP) — não precisa ser inventado.
O que falta para a spec deixar de ser papel:

1. **Dado PKO real (o maior gap).** Nenhuma captura no disco tem bounty ≠ 0. Sem uma sessão
   PKO real capturada, as semânticas de `bounty`/`ko`/`bounty_type` dos payloads estão
   **não-verificadas** — o código espera campos que nunca chegaram com valor.
   → *Caminho:* capturar **1 torneio PKO real** na Suprema e **1** no PPPoker (offline, só
   gravar o stream) e re-rodar este inventário sobre o dump real.
2. **Split da estrutura não perceptado.** `bounty_type`/`bounty_bps` estão no payload mas
   `suprema_state` não os lê → hoje o split é o parâmetro manual `--head-fraction=0.5`.
   → *Caminho:* mapear `bounty_type`/`bounty_bps` → `head_fraction` (parse, não chute).
3. **Base do bounty depende de observar ≥1 KO** (`bounty_base = 2×min reward`): até o 1º KO
   da mesa, a cabeça fresca é desconhecida. → *Caminho:* confirmar se há campo de reward-base
   no game_info antes do 1º KO (candidato a investigar no dump PKO real).
4. **ICM sem escada de payouts.** Prize pool restante e próximos payouts não são lidos; ICM é
   aproximação por fase. → *Caminho:* ingerir o ladder de premiação (fonte a definir:
   `mttprizecount` dá só a contagem; falta o valor por lugar).

**Nada disso é código agora** — é o mapa do que a percepção precisa entregar para o contrato
do §6 da SPEC_ICM_PKO funcionar com número real, não com parâmetro assumido.

---

### Evidência (arquivos abertos)
`suprema_bounty.py` (todo), `suprema_state.py:242-288,342-346,480,585-607,651-736`,
`research/ppp_il2cpp/capturar_maos.py:69-169`, `research/ppp_il2cpp/emitir_seats.py:47-135`,
`Cash-BRASA/fixtures/mtt_capture_20261203_220144.json` (bounty=0, tem `bounty_type/bps`),
`logs/estado_suprema_*.json` (varridos, sem bounty populado),
`logs/maos_h2n/_live/sessao_2026-11-20_r14604046.json` (bounty=0),
`research/ppp_il2cpp/estado_mesa_multitable_20261120.json` (não-PKO).
Ausências confirmadas: `logs/mtt_bounty.json` (não existe); nenhuma região OCR de bounty;
nenhum bounty em X-Poker.
