# RELATÓRIO D1 — Inventário FORENSE de mãos MTT + calibração população + overlay PKO

Despacho D1 (Camille, 14/12). MEDIÇÃO pura, zero decisão, nada armado. LEI DO CARIMBO: cada
número abaixo carrega fonte + confiança. Reprodutível: `d1_reconstruct_mtt.py` + agregados
versionados `d1_mtt_aggregates.json`.

## 0. Correção material do 1º passe (TRAVA 3)

O 1º passe concluiu **"PKO = papel, zero captura real"**. Isso estava **ERRADO por omissão de
fonte**: ele olhou `exploit_db.json` (cash), `maos_h2n` (esqueletos) e os resumos de torneio
(`torneios_suprema.jsonl`, onde `bounty/kos = null`), e **não abriu `logs/suprema_raw/`**. A
forense D1 abriu os 342 MB de `suprema_raw` (captura de wire da Suprema, já decodificada) e
encontrou **mãos MTT reais E eventos de bounty reais**. O veredito "papel" fica **revertido e
provado** abaixo — não por suposição, por contagem.

## 1. Inventário forense — o que foi RECUPERADO (carimbado)

**Fonte: `logs/suprema_raw/*.jsonl` — 27 arquivos, 342 MB, datas 2026-11-21 → 2026-12-04.**
Censo de eventos (streaming, reprodutível):

| evento | n | o que é |
|---|---|---|
| gamestart | 12.388 | início de mão (contexto MTT: blinds, playerCount, rebuy, mttstate) |
| gameover | **3.056** | **mão completa, AUTO-CONTIDA** (board + showdown + chipsDiff + game_info) |
| moveturn | 50.928 | ações/turnos (snapshot por assento: chips, chips_round, bounty, ko, vpipC) |
| prompt | 14.664 | pontos de decisão do HERO (fold/check/call/raise/all_in/bet) |
| updateseat | 29.154 | mapa assento→uid (→ posição via dealer_seat) |
| gameinfo | 23.019 | estado da mesa/torneio |
| KOdata | **243** | **eventos de knockout com bounty REAL** |

Derivados robustos (de `gameover`, auto-contido):
- **1.241 showdowns contestados** (≥2 mãos mostradas) · 1.815 não-contestadas.
- **2.732 hole-cards reveladas** no showdown (decodificáveis: rank=code%16, suit=code//16).
- `playerCount` do torneio: mediana **374** jogadores (p25 209 / p75 1.034 / máx 2.211) → campos GRANDES de MTT.

**Fonte: `logs/metrics/torneios_suprema.jsonl` (22) + `torneios.jsonl` (19)** — inventário
nível-torneio: **10 torneios PKO** + 11 regular (+1 n/d) + 2 "MTT: BOX MISTERY"; fields
110…2.384. Aqui `bounty/kos/prize = null` (o resumo NÃO grava bounty) — por isso o 1º passe
achou que não havia; o bounty vive no WIRE (KOdata), não no resumo.

### Irrecuperável / ralo (carimbado, não inflado)
- `maos.jsonl`(2) + `maos_hud.jsonl`(3): gravador rico MTT-aware, mas `hero.cards=null` e ações
  vazias → **~5 linhas sem conteúdo usável**.
- `maos_h2n`: esqueletos (confirmado no 1º passe).
- `pppoker_hands.jsonl`(416): mãos ricas com ações, mas **PPPoker (cash/clube)**, não MTT.
- `exploit_db.json`: 2.658 vilões / 1,47M mãos, **CASH** (serve a gates cash, não a MTT).

## 2. População MTT (NÃO cash) — PARCIAL, com gap nomeado

**O que É recuperável e foi provado:** atribuição de POSIÇÃO funciona (dealer_seat + array
`seats` → BTN/SB/BB/…); os 14.664 `prompt` dão os pontos de decisão do hero; cada `moveturn`
traz estado por assento (chips, chips_round, bounty, ko, vpipC).

**O que NÃO emito como número (recuso fabricar):** VPIP/PFR/3bet/fold-to-3bet/fold-to-squeeze
por posição **com rigor** exigem um classificador de AÇÃO (fold/limp/call/raise/3bet) por rua,
reconstruído por diff de `chips_round` entre snapshots `moveturn`, tratando blinds, all-ins e
troca de mesa (MTT rebalanceia). Fiz só um proxy cru "investiu×ajustou" por posição (carimbo
**confiança BAIXA**, em `d1_mtt_aggregates.json → populacao_best_effort`): serve de sanidade
(SB/BB dominam "ajuste" = postar blind), **não** de VPIP/PFR. 

**GAP NOMEADO (recuperável, não fabricado):** população MTT por posição = reconstrução de ação
por rua sobre os 50.928 `moveturn` + 12.388 `gamestart` (mecanismo: diff `chips_round`
ancorado em `dealer_seat`/`blinds`; voluntariedade = chips postados fora do blind). Dado está
lá; é 1 passe de engenharia dedicado, fora do escopo de um disparo.

## 3. Overlay PKO — CALIBRÁVEL na premissa (REAL), gap no comportamento/bb

Alvo: magnitude de `PKO_BOUNTY_OVERLAY_10BB`. A forense entrega o **lado real do campo** —
285 KOs (de 243 eventos `KOdata`), com valores de bounty REAIS (carimbo: `suprema_raw` KOdata):

| medida | n | mediana | p75 | máx | média |
|---|---|---|---|---|---|
| **reward por KO** (bounty coletado) | 285 | **R$ 2,25** | 2,70 | 158,28 | 3,25 |
| bounty na cabeça do vencedor | 285 | 2,24 | 6,75 | 54,07 | 5,39 |
| bountyTmp (prêmio imediato) | 285 | 2,25 | 2,70 | 27,37 | 2,83 |

Campo `bounty`/`ko` por assento presente em **114.779 snapshots** (mediana 0 → maioria sem
bounty na cabeça a cada instante; cauda até 6,6 na amostra). **10 torneios PKO** confirmados.

**Isto calibra a PREMISSA do overlay:** a recompensa típica de um KO é ~R$2,25 (metade do
bounty da cabeça ~R$2,24 — consistente com o modelo "metade some, metade vira cabeça"). O
overlay existe para precificar justamente esse ganho extra na decisão de call-off.

**DOIS GAPS NOMEADOS para fechar a magnitude EM BB (recuperáveis, não fabricados):**
1. **Conversão R$↔bb:** o overlay age a ~10bb; o reward está em **R$**, os blinds em **chips**.
   Falta o mapa R$↔chips por buy-in (`torneios_suprema` tem `mode:pko` mas `buyin=null`) para
   expressar o bounty em bb no ponto do call-off. Captura mínima: carimbar buy-in/estrutura por
   torneio (ou ler o valor de compra no wire de inscrição).
2. **Comportamento de call-off:** "o campo paga quão largo com bounty ao alcance" exige a
   reconstrução de ação do §2 (quem shovou, quem pagou, com quê, resultado) cruzada com os 285
   KOs. Dado presente (moveturn+prompt+gameover+KOdata); é o mesmo passe de reconstrução.

## 4. Mapa número → o que calibra

- reward mediana R$2,25 / bounty-cabeça R$2,24 → **magnitude-base** de `PKO_BOUNTY_OVERLAY_10BB`
  (quanto vale, em prêmio, o KO que o overlay incentiva a buscar).
- 285 KOs / 3.056 mãos ≈ **9,3% das mãos terminam em KO** → frequência de relevância do overlay.
- playerCount mediana 374 / 10 torneios PKO → contexto de campo (grande, raso) onde o overlay opera.
- proxy população (confiança baixa) → sanidade de posição, **não** entra em nenhum gate.

## Veredito

MTT real **recuperado** (3.056 mãos, 1.241 showdowns, 2.732 hole-cards, 243 KOs). PKO **não é
papel** — há bounty real e mensurável. A magnitude-base do overlay é **calibrável hoje** (reward
~R$2,25). O que falta para fechar a magnitude EM BB e o comportamento de call-off são **dois
gaps nomeados e recuperáveis** (conversão R$↔bb por buy-in; reconstrução de ação), não falta de
dado. Nada foi armado nem alterado.
