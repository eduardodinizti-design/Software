# RELATÓRIO — CALIBRAÇÃO S0 (TRAVA 3) — 2026-12-14

Medição sobre a base LEGADA. **Zero mudança de decisão; nenhum motor alterado.** Dados
agregados versionados (`s0_population_aggregates.json`) + script reprodutível
(`s0_aggregate.py`) para a Camille auditar.

---

## 1. INVENTÁRIO HONESTO (contagens REAIS)

| Fonte (no disco) | Conteúdo | Volume real | Serve para |
|---|---|---|---|
| `logs/exploit_db.json` | DB de vilões por ID (lido no vivo por `field_live.load_exploit_db`) | **2.658 vilões · 1.469.585 mãos somadas** (min 200 / mediana 312 / máx 37.932 por vilão) | **tendências populacionais (§2)** |
| `logs/shadow/villain_stats_shadow.jsonl` | registros de **cobertura** (match do DB por frame) | 5.299 linhas | cobertura do DB, não ação crua |
| `logs/shadow/decisoes.jsonl` | decisões do **hero** (shadow) | 5.235 linhas | auditoria do cérebro, não população |
| `logs/gaps_cobertura.jsonl` | spots do hero sem cobertura | 7.547 linhas | checklist de leaks/cobertura |
| `logs/maos_h2n/**` | "hand histories" H2N | 74 arquivos / ~1.548 marcadores | **ESQUELETOS** — ver gap |
| `Cash-BRASA/fixtures/mtt_capture_*` | capturas MTT (brasa.poker) | 3 arquivos, **`ws_frames: []` vazios** | nada usável |
| `registros.sqlite` | tabela `reservations` | 1 linha | não é mão |

**Plataforma × formato:** a base real é **PPPoker, cash/ring** (o `exploit_db` é chaveado por
ID de jogador PPPoker; `site: "pppoker"` nos shadows). **MTT/torneio:** só os `mtt_capture`
da Brasa, **vazios**. **PKO:** **0 captura real** (confirmado: `ws_frames=[]`, bounty=0 em
toda captura MTT — ver inventário de percepção de bounty). **Período:** shadows de
2026-11-26 a 2026-12-14; o `exploit_db` não carimba período por entrada (GAP de datação).
**Tamanho de mesa:** não há split por tamanho de mesa no DB (GAP).

> ⚠️ **Caveat de proveniência:** o `exploit_db.json` é o DB que o motor consome no vivo; os
> números abaixo são REAIS e operacionais, mas a origem (scraping real × seed) por entrada
> não é carimbada. Camille deve ratificar a proveniência antes de promover qualquer número a
> "norte". As amostras (min 200 mãos/vilão) são consistentes com observação real, não seed trivial.

---

## 2. TENDÊNCIAS POPULACIONAIS (REAL — 2.658 vilões, ponderado por mãos)

| Stat | Média ponderada | Mediana | p25 | p75 | → Calibra |
|---|---|---|---|---|---|
| VPIP | **25,5%** | 24,9 | 20,9 | 30,1 | perfil-base do campo (reg levemente loose-passivo) |
| PFR | **15,6%** | 15,0 | 12,5 | 17,9 | gap VPIP−PFR ≈ 10 → muito flat/limp-call no campo |
| 3bet | **7,7%** | 7,1 | 5,3 | 9,1 | `defesa vs 3bet` e 4bet-blefe (campo 3beta pouco na média) |
| fold-to-3bet | **42,2%** | 40,0 | 27,3 | 52,6 | **gate `THREEBET_BLUFF_VS_FOLD3BET` (FOLD3BET_HIGH=55)** e `NO_3BET_BLUFF_VS_STATION` (<30) |
| steal | **36,0%** | 34,5 | 26,1 | 42,9 | defesa de blinds vs steal; `STEAL_*` |
| c-bet | **46,2%** | 45,5 | 35,7 | 55,2 | tags `cbet_light`(≤45) / `cbet_heavy`(≥65) → check-raise/float/probe |
| fold-to-cbet | **50,7%** | 50,0 | 40,9 | 60,0 | tag `station`(≥55) / agressão de c-bet do hero |
| AF | **2,4** | 2,08 | 1,5 | 2,8 | agressividade pós-flop do campo |

**Categorias:** reg **78,9%** (2.096) · fish **17,5%** (464) · nit **3,0%** (80) · lag **0,7%** (18).
**Tags mais comuns:** cbet_light 1.296 · defends_3bet 1.066 · folds_to_cbet 1.021 · steal_wide 883 · 3bet_happy 712 · folds_to_3bet 437 · station 377 · cbet_heavy 232 · 3bet_nit 160.

### Cada número → o gate que ele calibra (fração da população que o dispara)
| Gate do motor | Fração do campo | Leitura de calibração |
|---|---|---|
| `fold3bet ≥ 55` (FOLD3BET_HIGH → **THREEBET_BLUFF_VS_FOLD3BET**) | **22,0%** | o 3bet-blefe explora ~1/5 do campo; o limiar 55 está no **p75 (52,6)** — bem posicionado, pega a cauda folder |
| `fold3bet < 30` (**station pré**, NO_3BET_BLUFF_VS_STATION) | **28,4%** | ~28% do campo paga 3bet demais → não blefar 3bet contra eles é regra de alto volume |
| `foldcbet ≥ 55` (tag **station**) | **38,4%** | c-bet de valor fino rende contra ~38% do campo |
| `cbet ≤ 45` (tag **cbet_light**) | **48,8%** | **metade do campo c-beta fraco** → "o check dele é força de apostar"; o maior leak explorável |
| `cbet ≥ 65` (tag **cbet_heavy**) | 8,7% | float/check-raise rende contra ~9% |
| `threebet ≥ 10` (campo 3betta muito) | 18,1% | defesa vs 3bet mais larga contra ~18% |

---

## 3. DISTRIBUIÇÕES DE SIZE — **GAP**

Open / 3bet / c-bet por textura / donk / check-raise / probe / barris turn-river: **não
computável**. O `exploit_db` guarda frequências de AÇÃO, não tamanhos; e não há base de mãos
com linhas de aposta reais (ver §4). **Captura mínima:** gravador de mãos com sizes por
street (o `hand_recorder` existe; falta uma base POVOADA de sessões reais).

## 4. LINHAS DE ATAQUE × FORÇA NO SHOWDOWN — **GAP**

raise-vs-cbet %, check-raise × força, float %, probe %, 2º/3º barril %, river-bet × WSD por
faixa de size, WWSF/WTSD/W$SD: **não computável**. Os `maos_h2n` são **ESQUELETOS**
(jogadores "0","1"…, 0 fichas, sem ações nem showdown — exemplo verificado). **Captura
mínima:** hand histories reais com ações por street + showdown (holecards do vilão no
showdown) — hoje inexistentes.

## 5. CHECKLIST DE LEAKS (roteiro) — parcial

Com o que É medível, o leak populacional dominante é **c-bet fraco de metade do campo**
(cbet_light 48,8%) + **fold-to-cbet 50,7%** → agressão de c-bet/barril do hero sub-explorada.
Segundo: **gap VPIP−PFR ≈ 10** (campo flat/limp-call) → isolar e punir limps. Os demais itens
do checklist do guia (float, probe, barris por textura) dependem do §3/§4 (GAP).

## 6. PKO — call-off × bounty → calibrar `PKO_BOUNTY_OVERLAY_10BB` — **GAP (é papel hoje)**

**Veredito:** a magnitude de `PKO_BOUNTY_OVERLAY_10BB` **NÃO é calibrável hoje.** Não há
**nenhuma** mão PKO real: `mtt_capture` com `ws_frames` vazios, bounty=0 em toda captura, e o
DB de vilões é cash. Não existe amostra de "call-off com/sem bounty ao alcance e cobertura"
para contrastar com o que o overlay implica.

**O overlay é um valor de doutrina, não medido** — e, pela LEI, não se fabrica. **Captura
mínima para sair do papel:** N sessões PKO reais (Suprema + PPPoker) com, por mão: bounty por
assento, cobertura (hero cobre?), decisão de call-off do vilão e **showdown**; cruzar
call-off% com-bounty × sem-bounty por faixa de (bounty ÷ stack em risco). Só então a
magnitude do overlay (alargamento do call-off) se ancora em dado. Depende da **Fase 0 do banco
de mãos/HUD + percepção de bounty por assento** (gap declarado na SPEC §5 do ICM/PKO).

---

## Síntese p/ a Camille

- **Computável e sólido (§2):** tendências populacionais sobre **2.658 vilões / 1,47M mãos**
  (PPPoker cash). Cada número mapeado ao gate que calibra; os limiares atuais
  (FOLD3BET_HIGH=55, station<30) caem em percentis sensatos do campo real.
- **Maior leak explorável medido:** c-bet fraco de ~49% do campo (+ fold-to-cbet 51%).
- **GAPS honestos:** sem split por posição, sem sizes, sem linhas×showdown (H2N são
  esqueletos), sem fold-to-squeeze, **sem PKO** → `PKO_BOUNTY_OVERLAY_10BB` é **papel** até
  haver captura PKO real.
- **Nada foi armado nem alterado.** Dados versionados: `s0_population_aggregates.json`
  (gerado por `s0_aggregate.py`, reprodutível).
