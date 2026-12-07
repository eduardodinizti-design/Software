# SPEC P1 — Convergência do PPPoker (2A canônico) + emenda de equidade (Camille)

**Data:** 2026-12-06 · **Branch:** `next/op-p1-convergencia` · **Base:** `5c43d7a` · **Escopo:** SÓ DOCS (spec executável em papel; produção byte-idêntica). **Nenhuma implementação. Nenhum valor inventado. Onde falta decisão: [DECISÃO DO EDUARDO].**

Baseada em **G-A4 `7bf7002`** (`next/op-g-a4-analise`): percepção protobuf (2A, `pppoker_agente`) é canônica; OCR vira camada de CLIQUE compartilhada + percepção-RESERVA; `operar_mesa` (2B) é REBAIXADO, **não deletado** (fallback + fonte de rotinas a portar).

---

## 0. Objetivo e invariantes

**Objetivo:** convergir o PPPoker num único caminho de produção (2A) sem perder o que o 2B faz melhor ao vivo, e **sem regressão de equidade pós-flop** durante a migração.

**Invariantes inegociáveis (valem em TODOS os passos):**
- **I1 — Nunca pior que hoje.** Nenhum passo pode degradar a decisão viva vs o estado atual (2A single-click + 2B feature-rich). Cada passo é ADITIVO e atrás de flag/gate.
- **I2 — Produção byte-idêntica até arme.** Spec e portes entram em SHADOW/DRY; o arme vivo é decisão separada por passo.
- **I3 — Abstém, nunca chuta.** Mantém a disciplina do 2A (`HERO_CARDS_UNKNOWN`/`POSICOES_INCONSISTENTES` → ABSTAIN) e do 2B (fallback anti-freeze só com cartas lidas).
- **I4 — 2B não é apagado.** Permanece como percepção-reserva (modo "só-visão") e como motor de contingência se o emitter cair. [[G-A4 §3]]
- **I5 — Cérebro e clique-OCR são compartilhados.** A convergência NÃO reescreve `preflop_advisor`/`postflop_advisor` nem `read_action_buttons`/`raise_panel`/`RaiseSequencer`. Só muda de ONDE vem a percepção e ONDE vivem as rotinas.

---

## 1. Emenda de equidade da Camille (eixo transversal)

> **Princípio:** ao tornar o protobuf (2A) a percepção canônica, a equidade pós-flop — **os insumos que alimentam `advise_postflop`** — tem de ser **preservada ou igualada** à do 2B, nunca regredida. A convergência não pode trocar um insumo rico (OCR+HUD+field-exploit vivo) por um insumo mais pobre (protobuf sem exploit) em silêncio.

### 1.1 Mapa dos insumos de equidade (o que chega ao `advise_postflop`)

| Insumo | 2A (protobuf, hoje) | 2B (OCR, hoje) | Risco na convergência |
|---|---|---|---|
| board / to_call / pot | EXATOS (memória; `to_call` com derivação de reserva) | OCR (pisca None, mitigado por memórias) | 2A **melhora** a equidade — sem risco |
| `aggressor` pré→pós | cross-frame (`_InitiativeTracker`, espelha `suprema_state`) | `PreflopAggressorTracker` | paridade; validar em multi-mesa |
| `pot_type` (multiway) | `len(players)>2` | idem | paridade |
| `spr` / sizing enforce | `postflop_sizing.enforce` | idem | paridade |
| `villain_line` (probe/delayed) | **None** (1 snapshot não deriva) | derivável por rastreio de street | **REGRESSÃO POTENCIAL** — ver §1.3 |
| agressor-VILÃO (não-hero) | None por 1 snapshot (cross-frame só rastreia o PFR) | OCR + tracker | **REGRESSÃO POTENCIAL** |
| exploit por vilão (HUD/campo) | só `villain_stats_shadow` (SHADOW) | `--hud` + `field_exploit`/`exploit_db` VIVO | **REGRESSÃO POTENCIAL** se 2B aposentar antes do porte |

### 1.2 Gate de equidade (GE) — critério de não-regressão por passo

**GE aplica-se a TODO passo que toca percepção/decisão.** Antes de armar um passo:
1. **Harness de PARIDADE** (já existe o alicerce): rodar o 2B com `--protobuf` gera a linha `PARIDADE: PB[...] | OCR[...] <-- DIVERGE`. Coletar essas divergências ao vivo + no replay offline (`pppoker_replay` sobre capturas reais `estado_mesa*.json`).
2. **Comparação de equidade via SHADOW:** `villain_stats_shadow.apply` já roda `advise_postflop` com e sem stat e loga cobertura/delta. Usar isso para medir se a decisão 2A (com os insumos portados) é ≥ a 2B.
3. **Critério de aceitação:** a família de ação (fold/check/call/bet/raise) e a direção de equidade do 2A **não podem divergir para pior** vs 2B no conjunto de validação. **O LIMIAR exato de divergência tolerável é [DECISÃO DO EDUARDO]** — não invento número (mesma lição do F-7 `counter_hypotheses`: critério de divergência é decisão de design, não limiar arbitrário [[nvt-fase2-25-counter-hypotheses]]). Usar `_same_family` para não acusar divergência quando só o rótulo difere [[nvt-shadow-veredito-rotulo-familia]].

### 1.3 Tratamento das regressões potenciais (villain_line / agressor-vilão / exploit)

- **villain_line e agressor-vilão:** o 2A STATELESS não deriva de 1 snapshot. **Emenda:** portar para o protobuf o MESMO rastreio cross-frame que a Suprema já tem (`_street_bet`/check-check por rua), ESPELHANDO `suprema_state` — não reinventar. Enquanto não portado, o 2A devolve `None` (conservador, já é o comportamento) e **o GE deve provar que `None` não produz decisão PIOR que o 2B** no conjunto de validação; se produzir, o passo que aposenta o 2B naquele spot FICA BLOQUEADO até o rastreio estar portado.
- **Exploit vivo (HUD/campo):** `villain_stats` só sai de SHADOW→ARMED **depois** de o HUD/field-exploit estar portado ao 2A E o GE verde. Armar o exploit sem o insumo vivo portado seria regressão (o 2A perderia o read de campo que o 2B tem). **Quando armar villain_stats = [DECISÃO DO EDUARDO]** (segue a LEI: validado=LOCK, eu não armo sozinho [[nvt-regra-master-sem-autonomia]]).

---

## 2. Ordem de convergência (passos, gates, decisões)

> Cada passo: **ENTREGA** (o que porta) · **GATE** (o que libera o arme) · **[DECISÃO]** (o que o Eduardo decide antes). Todo passo respeita I1–I5 e o GE (§1.2). **Nada é armado antes do D1.**

### D1 (pré-requisito de TUDO) — Política de risco do Frida
**A maior dívida do G-A4.** O emitter faz `frida.attach()` → risco de anti-cheat + crash IL2CPP 32-bit (travou 26/11). Mitigações de código já existem (`ClientLock`, watchdog de parent, unload-antes-de-detach), mas o risco de POLÍTICA (anexar em conta principal valendo) é do Eduardo.
**[DECISÃO DO EDUARDO]:** em que contas/torneios/modos o emitter pode anexar (ex.: só play money/teste? conta principal fora de MTT valendo?). **Enquanto D1 não for decidido, a produção canônica roda com o 2B "só-visão" como caminho principal e o 2A fica em SHADOW/validação.** Nenhum passo abaixo arma sem D1 resolvido.

### Passo P0 — Fundação de paridade (SHADOW, zero arme)
- **ENTREGA:** harness de PARIDADE consolidado (coleta das linhas `PARIDADE`/`villain_stats_shadow` ao vivo + replay offline sobre capturas reais). Baseline de equidade medido (§1.2).
- **GATE:** baseline existe e é reprodutível; métrica de não-regressão definida.
- **[DECISÃO]:** o LIMIAR/critério de aceitação do GE (§1.2 item 3).

### Passo P1 — Clique das guardas (fechar mesa / bust / sit-out-return)
Hoje o 2A **decide** via `ppp_guards` (STOP/SITOUT_RETURN) mas **o clique não está plugado** (dito no próprio `emit`). O 2B tem `_close_tournament_table` (clica "Sair") e `_close_busted_observer` (clica o X).
- **ENTREGA:** portar o CLIQUE (Sair / X / Voltar) para o 2A, reusando os locators do 2B. SHADOW/DRY primeiro.
- **GATE:** locator calibrado ao vivo; guarda debounced (`GuardMonitor need=3`) antes de agir; só com ARME + `execution_allowed()`.
- **[DECISÃO]:** coordenadas do X multi-layout (o 2B diz "calibração multi-layout do X PENDENTE — medido em 1 tile só").

### Passo P2 — Fim de torneio + resultados reais
- **ENTREGA:** portar `detect_tournament_end`/métrica (`record_tournament_end`, `tournament_metrics`, PNG do resultado) como FALLBACK por OCR; e expor `MttMyRankInfoBRC` no `emitir_seats.js` (rank/field/places/prêmio EXATOS) → `pppoker_results.rank_from_entry` deixa de devolver None.
- **GATE:** com o campo exposto, o painel acende rank/prêmio; sem ele, fallback OCR do 2B mantém VOLUME+buy-in.
- **[DECISÃO]:** D5 — taxa ppcoin↔R$ para o agregado multiplataforma (o Eduardo calibra; NÃO invento taxa).

### Passo P3 — HUD / field-exploit vivo (perna 2 da emenda de equidade)
- **ENTREGA:** portar `--hud` (`hud_exploit`) + `field_exploit`/`exploit_db` (ponte seat→ID→exploit por nick) para o 2A, usando `live_seats.json`/`live_seats_rich.json` que o emitter JÁ grava. Isto dá ao 2A o MESMO insumo de campo que o 2B.
- **GATE:** GE verde COM o exploit portado em SHADOW; só então `villain_stats` pode ir SHADOW→ARMED.
- **[DECISÃO]:** quando armar `villain_stats` (ARMED) — §1.3; validado=LOCK, não armo sozinho.

### Passo P4 — Rastreio cross-frame de villain_line / agressor-vilão
- **ENTREGA:** portar ao `protobuf_state` o rastreio de street (check-check por rua, agressor-vilão) espelhando `suprema_state` — fecha as duas REGRESSÕES potenciais de §1.3.
- **GATE:** GE prova paridade com o 2B nesses spots; enquanto não portado, o passo que aposenta o 2B nesses spots fica BLOQUEADO.
- **[DECISÃO]:** nenhuma nova (é porte espelhado); só ratificar o GE.

### Passo P5 — UX/perf de baixo risco
- **ENTREGA:** portar overlay de status, antecipação (`--antecipar`), bounty auto-read (`_auto_bounty`), filtro de lobby (badge de buy-in).
- **GATE:** itens passivos/seguros; overlay e lobby-filter não tocam decisão; antecipação só reusa fold/check seguros.
- **[DECISÃO]:** nenhuma crítica.

### Passo P6 — Calibração viva do painel de aposta (sizing)
- **ENTREGA:** calibrar ao vivo o painel de raise/bet (problema ovo-galinha: o painel só aparece depois de clicar Aumentar). Arma o `--sizing` do 2A (`ppp_sizing`).
- **GATE:** D3 — calibração validada ao vivo (pendência dos DOIS caminhos hoje); até lá RAISE/BET não clica (loga e pula), como já é.
- **[DECISÃO]:** D3 — ratificar sizes/presets lidos ao vivo (sizes pós-flop = só 1/3,1/2,2/3,allin + Geométrico [[nvt-posflop-sizes-nosso-slider]]).

### Passo P7 — Multi-mesa maduro
- **ENTREGA:** maturar `tiles.json` + `StickyBinder` + TURN-ANCHOR (`_hero_turn`) ao vivo com 2+ mesas.
- **GATE:** D4 — validar com 2+ mesas ao vivo ANTES de confiar; até lá single-table é o seguro (multi abstém, nunca cruza).
- **[DECISÃO]:** D4 — aceitar o binding multi-mesa como confiável.

### Passo P8 — Rebaixar o 2B (não deletar)
- **ENTREGA:** `operar_mesa` passa a FALLBACK/contingência: caminho principal = 2A; 2B só quando o emitter está fora (modo só-visão) ou para diagnóstico de PARIDADE.
- **GATE:** P1–P6 verdes + GE verde em todos; D1 resolvido.
- **[DECISÃO]:** declarar o 2A canônico vivo (fim da convergência).

---

## 3. Dependências e bloqueios

```
D1 (política Frida) ──> bloqueia o ARME de P1..P8 (não bloqueia SHADOW/validação)
P0 (baseline paridade) ──> pré-requisito do GE de todos
GE (gate equidade) ──> aplicado em P1,P2,P3,P4 (todo passo que toca percepção/decisão)
P3 (HUD/field portado) ──> pré-requisito de armar villain_stats
P4 (cross-frame villain_line/agressor-vilão) ──> pré-requisito de aposentar 2B nesses spots
P6 (D3 sizing) e P7 (D4 multi-mesa) ──> pré-requisitos de P8 (rebaixar 2B)
```

Ordem recomendada de execução: **D1 → P0 → P1 → P2 → P3 → P4 → P5 → P6 → P7 → P8.** P2/P5 podem correr em paralelo a P3/P4 (independentes). P8 é o último e só com tudo verde.

---

## 4. Resumo dos pontos [DECISÃO DO EDUARDO]

| Ref | Decisão pendente | Onde |
|---|---|---|
| **D1** | Política de risco do Frida (contas/torneios/modos onde o emitter pode anexar) — **a maior; bloqueia todo arme** | pré-requisito |
| **GE** | Limiar/critério de divergência tolerável do gate de equidade (não inventar número) | §1.2 / P0 |
| **D5** | Taxa ppcoin↔R$ p/ agregado do painel | P2 |
| **villain_stats** | Quando armar o exploit SHADOW→ARMED | §1.3 / P3 |
| **X multi-layout** | Coordenadas do X de fechar mesa bustada em múltiplos layouts | P1 |
| **D3** | Ratificar calibração do painel de aposta ao vivo | P6 |
| **D4** | Aceitar binding multi-mesa como confiável | P7 |
| **canônico** | Declarar 2A canônico vivo e rebaixar 2B | P8 |

---

## 5. Como a equidade é preservada (resumo de 1 parágrafo)

A percepção protobuf **melhora** board/to_call/pot (exatos vs OCR que pisca), então nesses insumos não há risco. As três REGRESSÕES potenciais — `villain_line`, agressor-vilão e exploit de campo — são tratadas por: (a) um **Gate de Equidade (GE)** que, em TODO passo que toca decisão, prova via PARIDADE + `villain_stats_shadow` que o 2A não decide PIOR que o 2B (critério = [DECISÃO], usando `_same_family`); (b) **porte espelhado** do rastreio cross-frame da Suprema para fechar `villain_line`/agressor-vilão (P4); e (c) **porte do HUD/field-exploit vivo** (P3) ANTES de armar `villain_stats`, para o 2A não perder o read de campo do 2B. Enquanto um insumo não estiver portado, o 2A fica `None` (conservador) e o 2B **não é aposentado** naquele spot — I4. Nenhum passo arma antes do D1.
