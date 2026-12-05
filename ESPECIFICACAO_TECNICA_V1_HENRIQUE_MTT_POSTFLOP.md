# ESPECIFICAÇÃO TÉCNICA V1 — HENRIQUE MTT · POSTFLOP INTELLIGENCE
**Data:** 04/12/2026 · **Dono/decisor:** Eduardo (sócio) · **Executor:** auditoria/engenharia
**Status:** V1 — fonte da verdade das regras de decisão pós-flop. Orienta TODA alteração de código daqui em diante.

> Esta especificação nasce da visão do Eduardo sobre a [Auditoria completa](AUDITORIA_HENRIQUE_POSFLOP_2026-12-04.md). Princípio fundador (verbatim do sócio): *"Não queremos um Henrique que simplesmente aumente as frequências de bet e raise. Queremos um Henrique que saiba QUANDO pressionar, POR QUE pressionar, QUAL tamanho usar e QUANDO abandonar a mão. Um jogador tecnicamente combativo, mas disciplinado."*

---

## 0. COMO ESTA ESPEC É USADA (regras do jogo)
1. **A espec precede o código.** Nenhuma alteração entra sem estar aqui, com comportamento esperado + teste + critério de aprovação.
2. **DISCIPLINA ANTI-INVENÇÃO (LEI Eduardo decide / referência=autoridade).** Nenhuma frequência-alvo ou size é inventado neste documento. Onde a estratégia exige um número, fica marcado **`[A CALIBRAR → fonte]`** apontando para: `nvt-ranges-validados.json` / `nvt-ranges-deep.json` (pré-flop LOCK), TexasSolver (`solver_srp`), ou GTOWizard transcrito. Sizes obedecem à LEI do slider: **só 1/3, 1/2, 2/3, all-in** (+ exceção geométrica já validada).
3. **Preservar o que funciona.** O que a auditoria marcou como "faz bem" é blindado por testes antes de qualquer mexida (anti-regressão).
4. **Ordem de maturidade imposta pelo sócio:** Confiabilidade → Ranges → Agressão → Defesa → Calibração. **Proibido** começar por floats/aumento de c-bet.
5. **Erro técnico ≠ resultado.** Uma mão bem jogada que perdeu fichas NÃO é erro. A métrica é a QUALIDADE da decisão, não o resultado de curto prazo.
6. **Limite metodológico declarado:** os 235 spots (≈8,7h) LOCALIZAM vazamentos; **não** definem frequências ideais. Frequências-alvo = Fase 5 (calibração contra solver com configs compatíveis).

---

## 1. PRINCÍPIOS INEGOCIÁVEIS (os 7 do sócio — LOCK permanente)
1. **Agressividade ≠ apostar mais.** É capturar o EV que um passivo deixa passar.
2. **Nenhuma mão é avaliada isoladamente.** Força depende de range adversário, board, posição e ação.
3. **Nenhuma aposta sem objetivo** declarado: valor, proteção, negação de equidade, blefe ou construção de pote.
4. **Nenhum blefe sem justificativa**: equidade, blockers, fold equity e coerência da linha.
5. **Nenhum call só porque "tenho um par".** Avaliar preço × range × frequência de blefes.
6. **Henrique precisa saber desistir.** Combativo não é disputar todo pote; é não entregar disputa lucrativa.
7. **Toda decisão respeita o contexto de MTT.** Chip-EV, ICM e PKO **não** são intercambiáveis.

> Esses 7 viram **asserts do Decision Validator** (módulo 7). Uma decisão que viole qualquer um é rejeitada antes de sair.

---

## 2. MODELO MENTAL — AS 5 PERGUNTAS OBRIGATÓRIAS
Antes de QUALQUER ação pós-flop, o motor responde internamente, nesta ordem:
1. **Quem tem vantagem de RANGE?** (quem tem mais combos que acertam o board → decide **FREQUÊNCIA**)
2. **Quem tem vantagem de NUTS?** (quem representa mais sets/seq/flush → decide **TAMANHO**)
3. **Qual a FUNÇÃO da minha mão?** value / proteção / blefe / semiblefe / bluff-catcher / showdown value
4. **Qual a melhor AÇÃO e TAMANHO?** (check/bet 1/3-1/2-2/3-allin/call/raise/fold)
5. **Qual o PLANO para a próxima rua?** quais turns/rivers me favorecem e em quais continuo pressionando

> Hoje o motor pula direto para a ação a partir da **categoria** da mão. A V1 obriga as 5 perguntas como pré-condição (implementadas como campos exigidos no payload de decisão — ver §3.7).

---

## 3. ARQUITETURA — 6 MÓDULOS + DECISION VALIDATOR
Hoje o cérebro é uma cascata de regras em `postflop_advisor.py`. A V1 reorganiza em **6 módulos com contratos explícitos**, sem jogar fora o que funciona: os módulos são a forma de dar nome, dependência e teste ao que já existe espalhado, e de preencher os buracos.

### 3.1 Módulo 1 — RANGE INTELLIGENCE *(prioridade de infraestrutura — destrava tudo)*
**Função:** estimar o range adversário e daí a vantagem de range/nuts e a equidade do hero contra esse range.
**Entradas:** posição PFR, posição caller, range de open/call/3bet, linha pré-flop, textura do board, nº de adversários, stack efetivo, histórico de ação.
**Saídas:** `villain_range` (estimado), `range_adv ∈ {hero, vilão, neutro}`, `nut_adv ∈ {hero, vilão, neutro}`, `equity` (hero vs range), `eq_bucket`.
**Estado atual (auditoria):** `nuts_holder`/`cbet_check_category` fazem percepção por CLASSE DE BOARD (vivo, OK). Mas os **equity buckets estão MORTOS ao vivo** — nenhum caller passa `villain_range` → `equity=None` (`postflop_texture.py:24-31`; `suprema_state.py:571`, `protobuf_state.py:296`).
**Alvo V1:** derivar `villain_range` ao vivo de posição+ação+linha (mesmo grosseiro) e alimentar os buckets. **`[A CALIBRAR → nvt-ranges-validados.json + solver]`** os ranges de continuação por textura.

### 3.2 Módulo 2 — HAND EVALUATION *(confiabilidade — P0)*
**Função:** classificar a força REAL da mão, independente da decisão estratégica.
**Responde:** categoria; força relativa; quantas mãos melhores existem; quantas piores pagam; quantas melhores desistem; blockers; draws; equidade aproximada.
**Estado atual:** `postflop_eval` classifica, mas **promove underpair a `two_pair` em board pareado** (`postflop_eval.py:241` sem sub-tier; furo do guard `:312`).
**Alvo V1:** taxonomia de força corrigida (§5). **A classificação é independente da decisão** — uma categoria errada nunca pode, sozinha, transformar mão marginal em valor.

### 3.3 Módulo 3 — AGGRESSION ENGINE *(elimina a passividade — P1)*
**Função:** construir linhas de agressão, cada uma com justificativa estratégica obrigatória.
**Sub-estratégias independentes:** 1 c-bet · 2 delayed c-bet · 3 probe · 4 float · 5 stab · 6 check-raise · 7 raise vs c-bet · 8 raise vs donk · 9 double barrel · 10 triple barrel · 11 thin value · 12 bluff c/ blockers · 13 semiblefe c/ draws.
**Regra:** **cada ação carrega sua justificativa** (`reason` + objetivo). Proibida uma regra genérica única que "autoriza raise".
**Estado atual:** aposta valor grosso; checa 76%; c-bet ~100% quando dispara (não é frequência); float≈0 ao vivo; blefe-raise só em board nuts-adv do defensor; OOP cala todas as ruas.

### 3.4 Módulo 4 — DEFENSE ENGINE *(equilíbrio — P2)*
**Função:** pot odds, equidade mínima, defesa por sizing, bluff-catch, defesa vs overbet/raise, implied/reverse-implied, blockers, exploits por perfil.
**Regra:** **defesa não é função exclusiva da categoria da mão.** MDF é **referência de exploração, não obrigação de pagar** X% com qualquer mão.
**Estado atual:** thresholds anti-overbet MORTOS (0,55/0,63 > teto 0,50); over-fold de marginal em campo duro; over-call de top pair vs overbet; piso de preço barato já corrigido (falta deploy).

### 3.5 Módulo 5 — STREET PLANNER *(conecta as ruas — P2/P3)*
**Função:** uma decisão de flop considera o que faremos em cada turn/river. Reconhece e avalia linhas como: bet-bet-check · bet-check-bet · check-bet · check-call→check-raise · bet-fold-vs-raise · check-check-bluff. **Não** obriga executar a linha; obriga **reconhecer e avaliar**.
**Estado atual:** turn_barrel/river já têm peças (give-up, scare, valor relativo, polarização), mas a decisão de flop não carrega plano explícito de rua.

### 3.6 Módulo 6 — TOURNAMENT CONTEXT *(MTT — P0 no pré-flop, P3 no pós)*
**Função:** integrar early/mid/late, pré-ITM, bolha, ITM, semi-FT, FT, risk premium, stack relativo, coberto/não-coberto, valor de bounty, pay jumps.
**Estado atual:** pack indexado por modo (chip_ev/icm/pko/pko_icm) e call-off por equidade com risk premium/bounty EXISTEM. **Mas** o fallback pré-flop é **cego a modo** (`preflop_advisor.py:1110-1153`) → no spot do TT, PKO=vanilla.
**Regra:** **chip-EV ≠ ICM ≠ PKO.** Nunca confundir agressividade de chip-EV com ICM.

### 3.7 DECISION VALIDATOR *(porteiro de saída)*
Antes de emitir qualquer decisão, valida:
- As **5 perguntas** (§2) estão respondidas (campos presentes e coerentes)?
- A ação tem **objetivo** declarado (princípio 3)? Blefe tem **justificativa** (princípio 4)?
- O **size** está no slider permitido?
- A decisão é **coerente com o contexto MTT** (princípio 7)?
- Nenhum **inegociável** (§1) violado?
Falhou → rejeita/rebaixa para a ação segura e registra o motivo (telemetria).

---

## 4. MATRIZ DE COMPORTAMENTO (camada de classificação INICIAL — não regra rígida)
Usada como primeiro filtro; **sempre seguida da análise de contexto** (módulos 1/5/6). Frequências e sizes = `[A CALIBRAR]`.

| Situação | Comportamento desejado |
|---|---|
| Top pair forte, board seco | Apostar por valor com frequência adequada |
| Top pair médio, board dinâmico | Misturar bet e check |
| Segundo par | Preservar showdown, proteger quando necessário, explorar checks |
| Underpair | Controlar pote, defender pelo preço, foldar quando necessário |
| Overcards + backdoors | Considerar c-bet, float e semiblefe |
| Draw forte | Construir agressão e realização de equidade |
| Draw fraco | Preço, posição, implied odds |
| Air com blockers | Selecionar blefes por textura e linha |
| Air sem equidade | Desistir |
| Set / mãos muito fortes | Construir pote e maximizar valor |
| Board pareado | **Recalcular força real** (§5) + distribuição de nuts |
| Board monotone | Flushes, bloqueadores, proteção |
| Board conectado | Respeitar vantagem do defensor e dinâmica das ruas |
| Multiway | Reduzir agressão marginal, priorizar robustez |

---

## 5. TAXONOMIA DE FORÇA EM BOARD PAREADO *(P0 — correção de confiabilidade)*
Nenhuma decisão de valor é tomada antes da classificação relativa correta. O eval passa a distinguir:
- **Two pair legítimo** (duas cartas do hero pareando o board, sem par do board embutido).
- **Par do board + par próprio ACIMA do board** (ex.: QQ em J-J-x → overpair ao board pareado; valor condicional).
- **Par do board + par próprio ABAIXO do board** ← **HOJE é o bug**: tratado como `two_pair` forte. **Deve ser fraco** (bluff-catcher/underpair-equivalente).
- **Board pair only** (hero joga o par do board + kicker, sem par próprio).
- **Full house / Trips** (fortes legítimos).
- **Counterfeit two pair** (já tratado pelo anti-spew quando `own_pair < top_unpaired`).

**Alvo de engenharia:** ver Fase 1 · P0.2 (§6).

---

## 6. ROADMAP — 5 FASES (checklists do sócio) + ESPEC DE ENGENHARIA DA FASE 1

### FASE 1 — ELIMINAR ERROS CRÍTICOS · **P0 · IMEDIATA**
**Objetivo:** impedir decisões tecnicamente incorretas. **Critério de aprovação:** nenhuma mão fraca promovida a forte; nenhuma decisão ignora a estrutura da ação anterior.

- [ ] **P0.1 — Classificação de dois pares em board pareado**
  - *Sintoma:* underpair/bottom pair vira `two_pair` forte → check-raise/raise. Provado: mão real 151 `5s3s`/`Th Tc 5h`; lab 55/884, 77/KK4, JJ/KKT.
  - *Causa:* `postflop_eval.py:241` (`_relative_label` sem sub-tier) + furo `postflop_eval.py:312` (`own_pair < top_unpaired` não pega par próprio abaixo do par do board).
  - *Comportamento esperado:* par próprio **abaixo do par do board** → classe fraca (fora de `_STRONG`), roteia para call/fold de bluff-catcher, nunca value-raise.
  - *Direção (a validar, não armada):* novo rótulo p.ex. `weak_two_pair`/`board_pair_plus_underpair` fora de `_STRONG`, **OU** ampliar `counterfeit_two_pair` para incluir `own_pair < board_pair_rank`.
  - *Testes de regressão:* `84` em `8c4d2s` (top-two legítimo) segue `raise`; `8h7h` em `KdKh7c` segue tratado como valor fino; JJ88 em JJT segue protegido pelo anti-spew.
  - *Aprovação:* nenhum underpair/bottom-pair em board pareado recomenda raise/check-raise de valor.

- [ ] **P0.2 — Thresholds anti-overbet**
  - *Sintoma:* top pair paga overbet até 10x pote sem read; hero-call nunca corta.
  - *Causa:* `required_equity = to_call/(pot+to_call)` satura em 0,50 (fórmula CORRETA); `_OVERBET_POT_ODDS=0.55` e `_HERO_CALL_MAX_POT_ODDS=0.63` (`postflop_advisor.py:86,90`) estão acima do teto → `BLUFFCATCH_OVERBET_FOLD` (`:766-769`) é código morto.
  - *Comportamento esperado:* limiares recalibrados à escala real **[0; 0,50)**: overbet(2x pote)=0,40; grande(pote)=0,333; teto hero-call `[A CALIBRAR]` dentro de [0,40; 0,49].
  - *Testes:* top pair vs 3x pote sem read → não paga automático; vs 1/2 pote segue defendendo.
  - *Aprovação:* a proteção anti-overbet volta a disparar; nenhuma regressão em bet normal.

- [ ] **P0.3 — Leitura de ação pré-flop + fallback do TT**
  - *Sintoma:* flat de 3bet-cold premium OOP + paga shove sem equity. `_never_abstain_fallback` decide só por tier+"tem aposta".
  - *Causa:* `preflop_advisor.py:1110-1153` (núcleo `:1124-1126`) cego a estrutura e modo; `threebet_cold` só tratado <20bb (`:1532-1554`); 0 nós no pack.
  - *Comportamento esperado:* o fallback consulta a ESTRUTURA (nº de níveis de raise, size do 3bet, cold vs HU, OOP) e o MODO. Premium OOP vs 3bet-cold grande deep → **fold/4bet, nunca flat**. Facing-shove → call-off por equidade, nunca all-in cego.
  - *Testes:* reproduzir o TT (BB, CO 4x, BTN 40bb, 100bb) → saída ≠ `call`; e diferente entre chip_ev e pko_icm/bolha.
  - *Aprovação:* nenhuma decisão ignora a estrutura da ação; PKO ≠ vanilla neste spot.

- [ ] **P0.4 — Separar PKO / PKO-ICM / vanilla** (acoplado a P0.3)
  - *Comportamento esperado:* o fallback recebe `mode`/`stage`/`bounty`; em ICM/PKO aperta range (risk premium). Reusar `_icm_risk_premium` (`:338-352`) e `advise_call_off` (`:1730-1833`).
  - *Aprovação:* mesmo spot produz decisão distinta entre chip-EV e PKO/ICM quando a teoria exige.

- [ ] **P0.5 — Validar o piso de pot-odds barato já implementado**
  - *Status:* `CHEAP_POT_ODDS_FLOOR_CALL` no `advise_postflop` (`:589-593`), 223 testes verdes, **INERTE até deploy**. Confirmar em produção antes de novas mudanças.

- [ ] **P0.6 — Regressão das regras existentes** (suíte completa verde antes de fechar a fase).

### FASE 2 — RECONSTRUIR A INTELIGÊNCIA DE RANGES · **P1**
**Objetivo:** parar de decidir isolado da mão do hero. **Aprovação:** o motor dá avaliações DIFERENTES ao mudar posição, range adversário, textura ou nº de jogadores.
- [ ] Estimar range adversário ao vivo (Módulo 1) · [ ] integrar posição+ação pré-flop · [ ] range advantage · [ ] nut advantage · [ ] equity buckets reais (destravar `equity=None`) · [ ] distinguir HU × multiway · [ ] validar resolução de iniciativa/agressor (robustez quando `aggressor=None`).
- *Calibração:* ranges de continuação por textura **`[A CALIBRAR → nvt-ranges-validados + solver_srp]`**.

### FASE 3 — AGRESSIVIDADE TÉCNICA · **P1**
**Objetivo:** eliminar passividade estrutural. **Aprovação:** identificar pressão lucrativa SEM aumentar apostas indiscriminadamente.
- [ ] c-bet por textura×posição (tabela §7.1) · [ ] frequências mistas (não 100%) · [ ] floats IP (§7.2) · [ ] raises de semiblefe (§7.3) · [ ] check-raise com critério valor/equidade · [ ] double barrel · [ ] triple barrel · [ ] thin value · [ ] estratégias OOP estruturadas (check ≠ desistência).
- *Calibração de frequência/size:* **`[A CALIBRAR → solver_srp / GTOWizard]`**; sizes no slider.

### FASE 4 — DEFESA EQUILIBRADA · **P2**
**Aprovação:** menos folds injustificados e menos calls sem sustentação matemática.
- [ ] recalibrar defesa por sizing · [ ] bluff-catching · [ ] separar call-por-preço de call-por-equidade · [ ] defesa vs overbet · [ ] defesa vs raise · [ ] exploits vs passivo · [ ] respostas multiway (§7.4).

### FASE 5 — CALIBRAÇÃO E VALIDAÇÃO PROFISSIONAL · **P3 · PERMANENTE**
**Aprovação:** decisões justificadas, consistentes, validadas em amostra representativa.
- [ ] comparar com solver (configs compatíveis) · [ ] banco de spots de referência · [ ] testes com mãos reais · [ ] comparar por posição/rua/stack depth/modalidade · [ ] acompanhar erros recorrentes.

---

## 7. ESPEC ESTRATÉGICA POR SITUAÇÃO (diretrizes — números a calibrar)

### 7.1 C-bet por textura (diretriz inicial, NÃO frequência universal)
| Textura | Estratégia a desenvolver |
|---|---|
| A-high seco | C-bet frequente e pequena, checks seletivos |
| K-high seco | Frequência elevada considerando ranges pré-flop |
| Low disconnected | Avaliar vantagem do BB; proteger o range de check |
| Low connected | Reduzir c-bet automática; apostar mais seletivamente |
| Middle connected | Mais checks; apostas maiores com ranges adequados |
| Paired | Usar vantagem de range, mas proteger o range de check |
| Monotone | Dimensionar por flushes/bloqueadores |
| Two-tone dinâmico | Proteção, draws, equidade futura |
> **Separar 3 conceitos que hoje se confundem:** *range advantage* (equidade global) → decide **frequência**; *nut advantage* (concentração de mãos muito fortes) → decide **tamanho**; *range betting* (fração do range que aposta). Board favorável ≠ autorização para apostar tudo automaticamente. Frequências/sizes: **`[A CALIBRAR]`**.

### 7.2 Float (habilidade independente — hoje ≈ 0 ao vivo)
É pagar IP uma c-bet com mão que **não precisa de par**, mas tem plano de disputar as ruas seguintes (equidade residual, backdoors, blockers). **Não** é "pagar pra acertar carta". Implementar: float IP no flop; com backdoor flush; com overcards+backdoors; vs c-bet excessiva; com blockers; com plano de stab no turn; abandono quando o turn não favorece. O sistema **distingue float de call defensivo com par/draw**. (Hoje: gate `not soft_field` mata float em early/mid/pre-ITM + sub-cláusula backdoor é dead code — `postflop_advisor.py:931-948`.)

### 7.3 Raise vs c-bet / donk (três categorias)
| Tipo | Objetivo |
|---|---|
| Raise por valor | Extrair de mãos piores |
| Raise por proteção | Cobrar equidade / negar realização |
| Raise de semiblefe | Equidade própria + fold equity |
Quando considerar: defensor com vantagem de nuts; flops dinâmicos com draws fortes; blockers relevantes; vilão que c-beta demais e abandona; sizing adversário que permite pressão. **Blefe puro = mais seletivo.** **Em pote 3-bet, o call segue sendo parte importante da defesa IP** — raise precisa de justificativa de range+textura. **Não** raisar qualquer c-bet.

### 7.4 Multiway (cérebro diferente — hoje sofisticação concentrada em HU)
Em 3+ jogadores: reduzir blefes sem equidade; selecionar melhor semiblefes; valorizar mãos robustas; mais cautela com top pair; respeitar ranges de continuação mais fortes; redimensionar apostas; proteção só quando necessária; avaliar posição relativa. Frequência de blefe cai, ranges que continuam são mais fortes — **concentrar agressão em mãos que suportam pressão**, não jogar passivo.

### 7.5 Turn / River
**Turn (4 classes):** favorável ao agressor → pressão com valor+blefes selecionados; favorável ao defensor → reduzir freq/preservar checks; neutro → seguir a função da mão; perigoso/dinâmico → reavaliar valor/draws/proteção/reversão. Incluir double barrel (valor/proteção/semiblefe), delayed c-bet, probe, check-call, check-raise, give-up consciente. **Turn que completa draw não obriga nem parar nem continuar — avaliar quem ganha vantagem com a carta.**
**River:** APRIMORAR o que já é sofisticado (valor relativo, blefe condicionado, blockers, polarização), não substituir. Desenvolver thin value 2º/3º par; valor vs quem paga demais; extração em check-check; seleção de blockers; missed draws; ranges capped; frequência de blefe adequada ao sizing; bluff-catch por preço×blockers×perfil. **Regra:** não pagar porque "parece forte" — pagar porque preço × frequência de blefes justifica.

---

## 8. PAINEL DE INDICADORES (mede QUALIDADE, não volume de bet/raise)
C-bet accuracy · Missed value · Missed aggression · Float opportunities · Raise opportunities · Barrel accuracy · Bluff selection · Bluff-catching accuracy · Overfold frequency · Overcall frequency · Sizing accuracy · Multiway accuracy.
**Separar erro técnico de erro de execução.** Resultado financeiro negativo com decisão correta **não** conta como erro.

---

## 9. PROTOCOLO DE TREINAMENTO — BANCO "POSTFLOP MASTERY" (10 módulos)
01 Range/nut advantage · 02 C-bet e range betting · 03 Float e defesa IP · 04 Check-raise e raise de semiblefe · 05 Turn strategy · 06 River strategy · 07 Boards pareados e monotone · 08 Multiway · 09 ICM e PKO pós-flop · 10 Exploitative.
Cada módulo tem: 1 fundamento teórico · 2 situações de referência · 3 decisões esperadas · 4 comparação com solver · 5 casos de erro · 6 testes automatizados · 7 validação com mãos reais. Meta: o Henrique reconhecer **por que** uma decisão é melhor que outra, não só reconhecer a situação.

---

## 10. ENTREGÁVEIS
- **A — Especificação estratégica:** regras de decisão por posição × rua × textura × nº de adversários × stack depth × modalidade. (Este documento é a V1; detalha-se por fase.)
- **B — Especificação de engenharia:** cada falha mapeada a arquivo:linha, módulos afetados, dependências, comportamento esperado, testes de regressão. (Fase 1 já está em §6; Fases 2-5 abrem conforme avançam.)
- **C — Benchmark de qualidade:** banco de mãos/spots de referência comparados ao solver com configs compatíveis (posições/stacks/ranges/sizings/premiação). **Proibido** inventar frequência-alvo e chamar de profissional.

---

## 11. ORDEM DE EXECUÇÃO (do sócio) + ESTADO ATUAL
| # | Trabalho | Prioridade | Estado |
|---|---|---|---|
| 1 | Bugs críticos de avaliação e defesa (P0.1, P0.2) | Imediata | especificado, **aguarda ordem p/ codar** |
| 2 | Interpretação da ação pré-flop (P0.3, P0.4) | Imediata | especificado; auditoria pré-flop ainda tinha frentes abertas |
| 3 | Ranges ao vivo (Fase 2 / Módulo 1) | Imediata | especificado |
| 4 | Reconstruir c-bet e agressão OOP | Muito alta | Fase 3 |
| 5 | Floats e raises de semiblefe | Muito alta | Fase 3 |
| 6 | Turn e river | Alta | Fase 3/aprimorar |
| 7 | Multiway | Alta | Fase 4 |
| 8 | Calibrar PKO e ICM | Alta | Fase 4/Módulo 6 |
| 9 | Validar contra solver | Permanente | Fase 5 |

**Confirmações pendentes (do próprio sócio):** (a) o piso de preço barato precisa ser **confirmado em produção** (feito, 223 verdes, inerte até deploy); (b) a investigação pré-flop **não está esgotada** — nem todos os vazamentos pré-flop foram cobertos.

---

## 12. DISCIPLINA / LEIS RESPEITADAS NESTA ESPEC
- **Não inventei frequências/sizes** — tudo marcado `[A CALIBRAR → fonte]`. (LEI referência=autoridade; "não inventar frequência-alvo".)
- **Sizes no slider** 1/3,1/2,2/3,allin (+ geométrico validado). (LEI sizes pós-flop.)
- **Corrigir a REGRA, não a mão.** Cada P0 ataca classe/estrutura, nunca mão a mão.
- **Não armar sem green / não deploy sem ordem do Eduardo.** Esta é espec; código só com a ordem.
- **Primeiro confiabilidade, depois ranges, só então agressão** — ordem do sócio, honrada.

*Fim da Especificação Técnica V1. Este documento orienta todas as próximas alterações de código do Henrique MTT pós-flop.*
