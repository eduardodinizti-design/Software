# PAINEL + CRONOGRAMA — Henrique (consolidação 2026-12-06)

Estado do dia 06/12/2026. Linhagem integrada base = `5c43d7a` (pré-flop Passos 1–5 + endurecimento de isolamento + supersessão Muse). Tip integrado Operação+N4 = `next/integrada-0612` `6abf882`. Stable (`_repo_software`) intocado; nada armado em runtime; nenhum merge na main.

Legenda: ✅ aceito/verificado · 🟢 entregue+verificado (aguarda aceite/revisão) · 🔄 em curso/sub-projeto · ⏸️ adiado · ❓ aguarda decisão do Eduardo · 🧍 etapa viva do Eduardo (na máquina dele)

---

## 1. PAINEL — status por frente

### 1.1 Pré-flop (Passos 1–5) — integrado em `5c43d7a`
| Frente | Branch/estado | Veredito |
|---|---|---|
| Passo 3 (pote 3bet inalcançável) | aceito 16:25 | ✅ |
| Passo 4 (equidade/defaults) | aceito 16:25 | ✅ |
| Passo 5A (vs_4bet espelho) | aceito 16:25 `cb39d7b` | ✅ |
| Passo 5B (banda 20bb `<`→`<=`) | `324e30c` (linhagem `5c43d7a`) | ✅ |
| Passo 5C (proveniência passiva) | `447e8d6` (linhagem `5c43d7a`) | ✅ |
| Endurecimento isolamento (36 inserts sombra-Stable) | `11258ec` | ✅ |
| Supersessão Muse (fronteira 20bb) | `5c43d7a` | ✅ |

### 1.2 Operação (O-1…O-5) — revisão Camille concluída
| Item | Branch impl | SHA | Veredito Camille |
|---|---|---|---|
| O-1 launcher `--addon` | `next/op-launcher-addon-impl` | `f63eee1` | ✅ APROVA |
| O-2 reentrada (N1/N2) | `next/op-reentrada-impl` | `b26bb25` | ✅ APROVA |
| O-3 bust→grade | `next/op-bust-grade-impl` | `20b0d79` | 🟢 APROVA-COM-RESSALVAS (cobertura do gate via réplica — `_on_bust` real não importável offline/Frida) |
| O-4 painel cartão honesto | `next/op-painel-cartao-impl` | `7617557` | ✅ APROVA (3º commit = consequência forçada do patch, não scope creep) |
| O-5 grade única | `next/op-grade-unica-impl` | `42a61fd` | ✅ APROVA |

### 1.3 N4 (freio de grind pré-registro)
| Item | Branch | SHA | Estado |
|---|---|---|---|
| N4 gate `should_stop` (impl) | `next/op-n4-impl` | `0ab4724` (prod `3c8b839`) | ✅ APROVA + ACEITO (byte-exato; stop-loss inerte documentado; `iniciar_henrique` DORMANT) |
| N4 armação (spec+diff) | `next/op-n4-armacao` | `b9f16c0` | 🟢 entregue |
| N4 armação (impl) | `next/op-n4-armacao-impl` | `5d56f86` | 🟢 entregue — aguarda verificação Camille da impl |

### 1.4 Fase 2 (sensores sombra)
| Item | Branch | SHA | Estado |
|---|---|---|---|
| Correções F-6 (intel) | `next/fase2-correcao-villain-intel-impl` | `7697eb2` | ✅ aceito |
| Correções F-9 (observer/aggregator/stats/validator) | `-impl` por módulo | `d82ed06`/`199e473`/`aaa84e5`/`ef5cadb` | ✅ aceito |
| F-10 (VALIDATED alcançável) + F-11 | `next/fase2-correcao-validation-2x-impl`/stats | `c33a25d` | ✅ aceito |
| F-7 (divergência observada) | `next/fase2-f7-impl` | `3318f0c` | ✅ APROVA (barreira de sombra intacta) |
| Reconciliação pipeval↔F-7 (V5) | `next/fase2-pipeval-f7-diff` | `df8b9d4` | ✅ APROVA + V5=(a) ratificado — impl entra no sub-projeto de reconciliação |

### 1.5 Consolidação (G-A2)
| Item | Branch | SHA | Estado |
|---|---|---|---|
| Plano de consolidação | `next/consolidacao-plano` | `64dde4c` | 🟢 entregue |
| Trilha A (Operação+N4) = TIP INTEGRADO | `next/integrada-0612` | `6abf882` | ✅ **APROVA (Camille)** — byte-checks OK, Passos 1–5 intactos, ∩66=∅, O-6 156 passed×2 seeds; `grade_runner.py` integrado=`4dc6af9` (O-3 + gate N4) |
| Trilha B (Fase 2 interna) | — | — | ⏸️ ADIADA → sub-projeto de reconciliação (ver §2.1) |

### 1.6 Specs/análises (onda da noite) — docs entregues
| Item | Branch | SHA | Próximo passo |
|---|---|---|---|
| F-4 tabela de proveniência dos limiares | `next/fase2-f4-proveniencia` | `a7a4656` | ❓ decisão (41/44 limiares SEM FONTE) |
| F-8 proposta BOT_SUSPECT multi-sinal | `next/fase2-f8-proposta` | `a3ae5e3` | ❓ decisão (10 cortes) |
| G-A4 análise pipeline canônico PPPoker | `next/op-g-a4-analise` | `7bf7002` | ❓ decisão (eleger 2A + política Frida D1) |
| Corpus Fase 2 (spec de construção) | `next/fase2-corpus-spec` | `cece9d3` | ❓ decisão D-CORPUS-2/3 |
| D-CORPUS-1 (esquema observer, spec+diff) | `next/fase2-dcorpus1-diff` | `10e5800` | 🔄 impl pré-autorizada pós-Camille (converge c/ reconciliação do observer) |
| Benchmark solver (spec de escopo) | `next/benchmark-solver-spec` | `deb70f3` | ❓ D1/D2/D3/D5 (D4 já decidido=concordância v1) |
| N3 fiação da fase (spec+diff) | `next/op-n3-diff` | `f076601` | 🧍 impl aguarda captura viva |

---

## 2. CRONOGRAMA — sequência com dependências

### 2.1 Sub-projeto: reconciliação interna da Fase 2 (destrava a Trilha B)
> Motivo: consolidar a Fase 2 por checkout de blobs é impossível — as forks divergiram em ESQUEMA (observer 6-chaves `f593514` × pipeline 2.6 que exige 11-chaves). Nenhum observer satisfaz ao mesmo tempo o teste F-9 e o pipeline 2.6. Exige reconciliação de código em ≥3 pontos (como foi o V5), cada um por **spec→Camille→impl**.

1. **Observer F-9 ⊕ esquema de 11 chaves** — reaplicar o fix F-9 sobre o observer rico (`room/actions/position/ts/bb`). **Converge com o D-CORPUS-1 (`10e5800`)** → tratar como uma frente só.
2. **4 falhas residuais do `test_pipeline_2x_validation`** — diagnóstico + patch (aggregator `d974c0f` / intel `b3c09b9` / counter_hypotheses F-7 × pipeline 2.6), análogo ao V5.
3. **Trilha B retoma** com o conjunto reconciliado (incl. patch pipeval↔F-7 `df8b9d4`) → tip interno Fase 2 verde.
4. **Pouso add-only** do tip Fase 2 sobre `6abf882` → **tip integrado completo** (pré-flop + Operação + N4 + Fase 2).

**Dependência:** 1→2→3→4. Bloqueia o tip integrado completo (hoje só Operação+N4).

### 2.2 Implementações pré-autorizadas pendentes
- **D-CORPUS-1 impl** — pós-revisão da Camille do diff `10e5800` (fluxo F-10). Fundir com o item 2.1(1).

### 2.3 Etapas vivas do Eduardo (na máquina dele) 🧍
- **N3 reentrada:** confirmar por captura ao vivo que `playerCount`/`mttprizecount`/campos de fase chegam no `game_info` → só então a impl do diff `f076601`.
- **N4 armação:** setar `NVT_STOP_LOSS` (número do Eduardo) + validar o stop-loss ao vivo sob gate/pausa. Pendências: moeda cross-platform (operar em sala monomoeda ppcoin×R$); ledger/orçamento dormant (`--db ':memory:'`).
- **G-C6:** validação viva do registro (`registrar_armado`).

### 2.4 Pacotes de decisão pura (Eduardo / Camille) ❓
- **F-4:** alinhar/ratificar limiares (41/44 SEM FONTE; detecção×robustez só diverge em EXCESSIVE_CBET; `90`/`50` repetidos sem justificativa).
- **F-8:** 10 cortes do BOT_SUSPECT multi-sinal.
- **G-A4:** eleger pipeline canônico PPPoker (recomendado 2A protobuf) + política de risco do Frida (D1).
- **Corpus:** D-CORPUS-2 (piso de cenas por vuln×contexto) / D-CORPUS-3 (nº de vilões, horizonte) / D-RET (retenção 90×180d).
- **Benchmark:** D1 (amostra), D2 (ε), D3 (métrica de size), D5 (ICM pct separado de bb).
- **Consolidação:** quando promover `next/integrada-0612` e como integrar a Fase 2 após 2.1.

### 2.5 Futuros (fora do horizonte imediato)
- Execução do benchmark de solver (após as decisões D1/2/3/5).
- Camada C: re-export pós-flop COM EV (mini-projeto de compute, fora da v1 do benchmark).
- Fase 7 (decisões + implementação).

---

## 3. Caminho crítico (resumo)
**Tip integrado completo** depende de: verificação Camille de `6abf882` (✅ APROVA — Operação+N4 consolidado e verificado) → sub-projeto 2.1 (observer reconciliado ⊕ D-CORPUS-1 → 4 patches residuais → Trilha B → add-only). As etapas vivas (2.3) e as decisões (2.4) correm em paralelo e não bloqueiam a consolidação, exceto onde a decisão muda o código (F-4/F-8/G-A4).

---

## 4. Onda 22:17 — Fase 1 / Fase 2 / Operação / Instalador

### 4.1 Fase 1 (Passos 6–7 em papel + ferramenta) — ✅ COMPLETA
| Item | Branch | SHA | Estado |
|---|---|---|---|
| F1-A spec Fase 7 (11 decisões D-F7-1…11) | `next/fase7-spec-decisoes` | `aed0b32` | ✅ docs-only (4 preenchidas 4/5/8/9, 6 slots, D-F7-11 NÃO autorizada); fonte `RESUMO_DECISOES_FASE7` fornecida pelo Eduardo |
| F1-B rascunho Passo 2 Parte A (A-1…A-5) | `next/rp01-partea-rascunho` | `e6792c1` | ✅ docs-only — ❓ aguarda ratificação das 5 escolhas |
| F1-C benchmark v1 (ferramenta nova) | `next/benchmark-v1-impl` | `37403d9`+`1df5319` | ✅ ferramenta+testes (O-6 14, 3 seeds); **ACHADO que virou P0-dado: AA foldado em vs_3bet@100bb = dado HRC corrompido (freq×EV)** |

### 4.2 Fase 2 (reconciliação → Trilha B) — ✅ FECHADA
| Item | Branch | SHA | Estado |
|---|---|---|---|
| R-1/R-2/R-3 reconciliação (observer+aggregator+pipeval↔F-7) | 3 diffs byte-exatos | `e0b17f8`/`2d25c2c`/`df8b9d4` | ✅ Camille APROVA (combinada); impls pousados |
| **TIP INTEGRADO FINAL = Operação+N4+Fase 2** | **`next/integrada-fase2-0612`** | **`a7f98c2`** | ✅ add-only puro sobre `6abf882` (7 módulos+7 testes); **91/91** 3 seeds (ressalva Camille dos guards F-6/F-9/F-11 fechada); produção byte-idêntica ao `6abf882` aprovado |
| F2-C inventário do dado de sombra | `next/fase2-inventario-sombra` | `467ac28` | ✅ **0 showdowns reais** → 1ª validação depende de 🧍 captura viva |
| F2-D clusters F-4+F-8 + F2-E runbook 3/8 | `next/fase2-decisoes-runbook` | `2cd67a4` | ✅ docs-only → ❓ decisões por cluster |
| F2-B harness e2e fixtures sintéticas | — | — | ⏸️ opcional pós-homologação (dado sintético; captura viva é 🧍) |

### 4.3 Operação (P-1…P-6) — ✅ entregues; impls aceitos
| Item | Branch | SHA | Estado |
|---|---|---|---|
| P-1 convergência PPPoker | `next/op-p1-convergencia` | `41de5b1` | ✅ spec docs-only (GE + Frida D1 = decisão) |
| P-2 hardening CWD (impl) | `next/op-p2-cwd-impl` | `ba92d6c` | ✅ Camille APROVA + impl byte-exato (14 arq., O-6 205, 3 seeds); 4 pontos §4.2 pendentes (D-5) |
| P-3 gate real do O-3 (impl) | `next/op-p3-gate-tests` | `fd35dfa` | ✅ Camille ACEITA (extração fiel; comportamento inalterado) |
| P-4 cartão de prontidão (impl) | `next/op-p4-prontidao-impl` | `0f3133b` | ✅ Camille APROVA + impl byte-exato (O-6 32, 3 seeds) |
| P-5 auditoria+spec torneio Suprema | `next/op-p5-suprema-audit` | `c166772` | ✅ S-1…S-9; **P0-1: raise/all-in "morrem" sob tiling** (vai nas notas do instalador) |
| P-6 escopo XPoker vivo | `next/op-p6-xpoker-escopo` | `78b6d24` | ✅ rota protobuf/SSL; G0 Frida D1 = decisão; G1–G5 = etapa viva |

### 4.4 P0-dado (freq×EV) — conserto do AA-fold
| Item | Branch | SHA | Estado |
|---|---|---|---|
| P0-dado original (pack HRC) | `next/p0-dado-freqev` | `286ac54`+`5cc8c16` | ⚠️ **mirou o pack ERRADO**: HRC `strategy_data/preflop_hrc/...` que **produção NÃO carrega** (pego pela revisão do instalador). Mecânica correta, mas não alcança o produto |
| **CONSERTO REAL — packs VIVOS** | `next/p0-dado-packs-vivos` | `9b486df` | ✅ **Camille APROVA**. Quarentena `outOfRange` nos packs que o cérebro carrega (`nvt-ranges-{eduardo,validados,deep}`); **99 (node,hand)** AA60/KK24/QQ15 (open_raise 30+vs_3bet 69); critério freq×EV, open-first-in qualquer stack; **nenhuma freq inventada** (diff só outOfRange), backup feito, 26 testes. Severidade ALTA confirmada (armado foldaria AA abrindo a 30/40bb). **147 FACING@100 FLAG + causa-raiz = Fase 7.** LEI: validar no artefato que RODA |

### 4.5 Instalador do NVT Henrique (BLOCO FINAL)
| Item | Branch | SHA | Estado |
|---|---|---|---|
| Consolidação (base) | `next/instalador-base-0612` | `be2f252` | ✅ `a7f98c2`+P-2+P-3+P-4+P0-dado, 8 cherry-picks sem conflito, O-6 195+308 passed |
| Instalador (wizard+freeze+notas) | `next/instalador-0612` | `12ff646` | 🟡 Inno Setup PT + PyInstaller congelado + ranges EMBARCADOS (já consertados) + auditoria de caminhos + smoke do app congelado VERDE + `INSTALADOR_NOTAS` honesto. **Desbloqueado no mérito do dado.** 🧍 **Falta (Eduardo/notebook): instalar Inno Setup → gerar `setup.exe` → smoke do setup → teste no notebook.** Lacuna tiling P0-1 nas notas |
