# RUNBOOK — 1ª Validação de SOMBRA da Fase 2 (SÓ DOCS)

Data: 2026-12-06 · Branch: `next/fase2-decisoes-runbook` (base `5c43d7a`) · **SÓ DOCS**

> **Natureza deste documento.** Runbook operacional da **primeira** validação de sombra da
> linha 2.x (Opponent Intelligence). Descreve **como rodar**, **como ler os vereditos** e
> **o que fazer/NÃO fazer** — com os **pisos já adotados**: **3 = ressalva** (piso mínimo de
> cenas/amostra: sinaliza, não conclui) e **8 = firme** (piso de conclusão). Produção
> byte-idêntica; este `.md` é um dos dois arquivos adicionados pelo pacote.
>
> **Leis que mandam neste runbook** (não negociáveis): sombra **não decide** e **nada arma**
> ([[nvt-metodologia-preventiva]], [[nvt-regra-master-sem-autonomia]]); o Eduardo decide, eu
> obedeço ([[nvt-autoridade-eduardo-decide]]); tag manual = AUTORIDADE
> ([[nvt-exploit-anti-bot-pppoker]]). O objetivo da 1ª validação é **medir e registrar**, não
> concluir estratégia.
>
> **Convenção de marcação:** **[ETAPA VIVA]** = exige a máquina do Eduardo (dado real/execução
> local); **[DECISÃO]** = falta ratificar antes de poder concluir.

---

## 0. De onde vêm os pisos 3 e 8 (e por que há DOIS degraus)

| piso | constante / origem | significado |
|---|---|---|
| **3 = ressalva** | `MIN_HIPOTESE=3` — `showdown_aggregator.py:27` | abaixo → amostra **INSUFICIENTE** (nem sinaliza). A partir de 3 → **sinaliza como ressalva**, mas **não conclui**. |
| **8 = firme** | `MIN_EVIDENCIA=8` — `showdown_aggregator.py:28` | a partir de 8 → tendência com **EVIDÊNCIA**; é a base do `proven`. É o **piso de conclusão**. |

Leitura por faixa de **cenas de showdown** (n = cenas observadas aplicáveis):

- `n < 3` → **INSUFICIENTE** — não sinaliza, não conclui. Fica em `needs_observation`.
- `3 ≤ n < 8` → **RESSALVA** — sinaliza o achado, **marca como não-conclusivo**, aguarda amostra.
- `n ≥ 8` → **FIRME** — pode ser lido como conclusão de sombra (ainda assim **não arma nada**).

> **Atenção — há um SEGUNDO degrau, não confundir.** Os pisos 3/8 governam **cenas de
> SHOWDOWN** (cartas reveladas, agregador 2.1.1). As **frequências de ação** (2.3
> `villain_stats_engine`) têm outro degrau: `INSUFICIENTE < 15 ≤ HIPÓTESE < 50 ≤ EVIDÊNCIA`
> (`MIN_FREQ_HIP=15` / `MIN_FREQ_EV=50`). Esta 1ª validação lê o **showdown por 3/8**; quando
> um veredito depende de frequência de ação (ex.: eixo E1/E2 de bot), ele carrega **também** o
> degrau 15/50. Essa coexistência é o item **C3** do pacote de decisões (doc irmão). **[DECISÃO]**

---

## 1. Pré-condições (dado disponível — cruza com F2-C) [ETAPA VIVA]

Antes de rodar, confirmar:

1. **Módulos de sombra presentes na árvore de execução.** Na base deste branch (`5c43d7a`)
   os `.py` da linha 2.x **não estão landed** — vivem nas branches de sombra
   (`observer_showdowns.py`, `showdown_aggregator.py`, `villain_profile.py`,
   `villain_stats_engine.py`, `villain_intel.py`, `counter_hypotheses.py`,
   `pipeline_validator.py`; presentes p.ex. em `fase2/counter-hypotheses` e
   `next/fase2-f7-impl`). **[DECISÃO]** qual estado aceito de cada módulo compõe o pipeline
   da 1ª validação (os SHAs aceitos de F-4: `d82ed06`/`199e473`/`aaa84e5`/`7697eb2`/`3318f0c`/
   `ef5cadb`). Montar essa árvore é pré-condição, não parte do runbook.
2. **Dado capturado disponível** — **cruza com F2-C** (inventário de dado/captura):
   - `showdown_store` do observer (2.1): **só cartas reveladas** em showdown (o observer não
     emite nada além de showdown — isolamento).
   - `field` (`field_stats._P`): frequências de ação por jogador/campo.
   - `exploit_db`: tags/exploit já acumulados (inclui `club_is_bot`).
   - `now`: carimbo de tempo da execução (governa recência/`STALE_DAYS`).
   - **F2-C é a fonte de verdade** sobre QUANTO desses dados existe hoje; este runbook
     **não** re-inventaria — ele **consome** o inventário do F2-C. **[ETAPA VIVA]**
3. **Ausências conhecidas e honestas (não inventar sinal).** Não há captura de **timing do
   vilão** (`human_timing`/`latency_metrics` medem o NOSSO clique, não o adversário); e
   `open_by_position`, `cbet_turn/river`, `freq_by_board_texture`, `fold_call_raise_vs_sizing`
   ficam em `unavailable_segmentations`. Nenhum veredito pode depender deles (F-8 §1).
4. **Isolamento de sombra íntegro** (pré-requisito duro): os módulos da linha **não** importam
   `preflop_advisor`/`postflop_advisor`/`commit_authority`/`decision_contract`/`room_router`
   (lista `FORBIDDEN_IMPORTS` do validador). Se a varredura de isolamento falhar, **pare** —
   não rode a validação.

---

## 2. Como rodar o pipeline de sombra [ETAPA VIVA]

Tudo **offline/sombra**. O fluxo e o veredito integrado já existem em `pipeline_validator.py`
(2.6), que **exercita a linha ponta a ponta sem alterá-la**:

```
Observer → Showdown Aggregator → Villain Profile → Stats Engine → Villain Intel → Counter Hypotheses
```

Passo a passo:

1. **Montar a árvore de sombra** com os estados aceitos (ver §1.1). **[DECISÃO/ETAPA VIVA]**
2. **Rodar o fluxo por jogador** via `pipeline_validator.run_pipeline(store, field,
   exploit_db, player, platform, now=...)` — devolve `{model, intel, hypotheses}`:
   - `intel` = saída de `VillainIntel.interpret()` (tags `assigned`/`hypotheses`, exploit, confiabilidade transparente);
   - `hypotheses` = `CounterHypotheses.formulate(intel)` + o teste de sombra do F-7
     (`shadow_compare`/`measure`) por hipótese.
3. **Rodar o validador integrado** `PipelineValidator` — produz o relatório com **veredito
   global** e checagens **V1–V8** (PASS / FAIL / LIMITATION), falhas por severidade e
   **evidências de isolamento**.
4. **Conferir que a execução é reprodutível e byte-idêntica** (V6 reprodutibilidade; nenhum
   `.py` alterado). A validação **não popula** `observed` por decisão (lê o agregado de
   showdown), **não executa** o caminho de estratégia (V7 isolamento).

> **Nada neste passo arma, clica ou ajusta EV.** É leitura offline de dado já capturado.

---

## 3. Como ler os vereditos

Há **dois níveis** de veredito: o **global** (do validador 2.6) e o **por-hipótese** (do F-7
em `counter_hypotheses.measure`). Leia os dois.

### 3.1 Veredito GLOBAL (validador 2.6)

| veredito | significado | checagens-chave |
|---|---|---|
| `VALIDATED` | linha consistente ponta a ponta | V1–V8 sem FAIL |
| `VALIDATED_WITH_LIMITATIONS` | consistente, com limitações declaradas | há LIMITATION, sem FAIL crítico |
| `NOT_VALIDATED` | reprovou | FAIL (atenção às CRÍTICAS: V3 sem-conclusão-fraca, V4 gates, V6 reprodutibilidade, V7 isolamento) |

Severidades: `V3`/`V4`/`V6`/`V7` = **CRITICAL**; `V1`/`V2`/`V8` = HIGH; `V5` = MEDIUM. Um FAIL
**CRÍTICO** invalida a leitura — nenhum veredito por-hipótese deve ser lido como conclusão até
o global estar `VALIDATED`/`VALIDATED_WITH_LIMITATIONS`.

### 3.2 Veredito POR-HIPÓTESE (F-7 — `measure`)

| veredito | quando | como ler |
|---|---|---|
| `CONFIRMED` | pré-condição OK (`READY_FOR_SHADOW_TEST`) **E** `taxa > 0` | divergência observada; hipótese sustentada em sombra |
| `CONFIRMED_PARTIAL` | idem, para `CALLS_TOO_MUCH`/`WIDE_STEAL` | sustentada **com limitação** (`limitation`+`coverage` no resultado) |
| `REJECTED` | pré-condição OK mas `taxa == 0`, **ou** `status != READY_FOR_SHADOW_TEST` | divergência nula / gate não passou → não sustentada |
| `UNVERIFIABLE_IN_SHADOW` | `OVERFOLD_VS_CBET`/`OVERFOLD_VS_3BET` (fold não vai a showdown) | **impossível em princípio**: `rate=None`, **≠ 0**, **nunca** CONFIRMED, **nunca** refutada; fica no `history` |
| `UNCONFIRMED_NO_SHADOW_SCENES` | pré-condição OK mas **0 cenas aplicáveis** observadas | não-committal: aguarda observação (`rate=None`). **[DECISÃO — Camille]** ratificar nome/semântica |

### 3.3 Cruzar o veredito por-hipótese com os pisos 3/8

O veredito do F-7 diz **se** confirmou; os pisos 3/8 dizem **com quanta amostra** (n = cenas
aplicáveis observadas, `scenes`). Leia os dois juntos:

- `CONFIRMED`/`CONFIRMED_PARTIAL` com **`n ≥ 8`** → leitura **FIRME** (conclusão de sombra).
- `CONFIRMED`/`CONFIRMED_PARTIAL` com **`3 ≤ n < 8`** → leitura de **RESSALVA** (sinaliza,
  **não** conclui; aguarda amostra).
- qualquer veredito com **`n < 3`** → **INSUFICIENTE** (trate como `needs_observation`, não
  registre como achado).
- `UNVERIFIABLE_IN_SHADOW` → **não** se aplica piso de amostra (é impossível por princípio, não
  por falta de dado); registrar como inmensurável.

---

## 4. O que fazer com cada veredito (ação = REGISTRAR, nunca armar)

| situação | o que fazer |
|---|---|
| Global `NOT_VALIDATED` (FAIL crítico) | **Parar.** Abrir ticket do defeito (isolamento, reprodutibilidade, gate, conclusão-fraca). Não ler por-hipótese. |
| Global `VALIDATED_WITH_LIMITATIONS` | Registrar as LIMITATIONS; seguir para leitura por-hipótese **com as limitações anotadas**. |
| `CONFIRMED`/`CONFIRMED_PARTIAL`, `n ≥ 8` (FIRME) | **Registrar como achado firme de sombra.** NÃO arma. Vira insumo para decisão futura do Eduardo (ratificar limiar / autorizar implementação). Em PARTIAL, registrar `limitation`+`coverage`. |
| `CONFIRMED`/`CONFIRMED_PARTIAL`, `3 ≤ n < 8` (RESSALVA) | Registrar como **ressalva** (sinalizado, não concluído). Agendar mais observação. |
| `REJECTED` | Registrar como não-sustentada nesta rodada. Se foi por gate (`status != READY_FOR_SHADOW_TEST`), anotar que a pré-condição não passou — não é "refutação forte". |
| `UNVERIFIABLE_IN_SHADOW` | Registrar como **inmensurável em sombra** (esperado para OVERFOLD_VS_*). **Nunca** tratar ausência como refutação nem como confirmação. |
| `UNCONFIRMED_NO_SHADOW_SCENES` | Registrar como não-committal; marcar `needs_observation`. **[DECISÃO]** depende da ratificação do estado. |
| `n < 3` em qualquer achado | **Não registrar como achado.** Vai para `needs_observation`. |

**Saída da 1ª validação =** um **relatório de sombra** (vereditos global + por-hipótese + pisos
+ limitações + isolamento). É um **insumo de decisão**, não uma mudança de produção.

---

## 5. O que NÃO fazer (invariantes — não negociável sem ordem do Eduardo)

1. **Sombra NÃO decide e NADA arma.** Nenhum veredito dispara fold/jam/exploit/ajuste de EV.
   O vivo permanece **byte-idêntico**. ([[nvt-metodologia-preventiva]])
2. **Não promover sugestão a autoridade.** `BOT_SUSPECT`/exploit de sombra é SUGESTÃO; **tag
   manual** (`player_tags`/`tag_plan`) é quem manda. ([[nvt-exploit-anti-bot-pppoker]])
3. **Não tratar ausência como evidência.** `UNVERIFIABLE_IN_SHADOW`/`UNCONFIRMED_NO_SHADOW_SCENES`
   (`rate=None`) **não** confirmam nem refutam. `rate=None` ≠ `rate=0`.
4. **Não concluir abaixo do piso.** `n < 8` nunca é "firme"; `n < 3` nunca é nem ressalva.
5. **Não inventar sinal.** Sem timing do vilão; ausências ficam em `needs_observation`. (F-8 §3)
6. **Não cruzar a barreira de isolamento.** Não importar/executar o caminho de decisão
   (`FORBIDDEN_IMPORTS`); se V7 falhar, parar.
7. **Não ratificar limiar durante a validação.** Medir ≠ decidir. Os cortes seguem
   **[DECISÃO]** no pacote F-4+F-8 (doc irmão) até o Eduardo ratificar.
8. **Não tocar Stable / estratégia-base / anti-colisão / Fase 1.**

---

## 6. Checklist operacional (ordem de execução)

1. [ ] **[ETAPA VIVA]** F2-C confirma dado disponível (showdown_store, field, exploit_db, now).
2. [ ] **[DECISÃO]** Estados aceitos dos 6 módulos definidos; árvore de sombra montada.
3. [ ] Varredura de **isolamento** (V7 / `FORBIDDEN_IMPORTS`) → **PASS** (senão, parar).
4. [ ] **[ETAPA VIVA]** `run_pipeline(...)` por jogador → `{model, intel, hypotheses}`.
5. [ ] `PipelineValidator` → veredito **global** + V1–V8 + evidências de isolamento.
6. [ ] Se global = `NOT_VALIDATED` (FAIL crítico) → **parar**, abrir ticket.
7. [ ] Ler **por-hipótese** (F-7) e **cruzar com 3/8** (§3.3).
8. [ ] Registrar relatório: FIRME (`n≥8`), RESSALVA (`3≤n<8`), INSUFICIENTE (`n<3`),
       inmensuráveis, limitações. **Nada arma.**
9. [ ] Entregar relatório como **insumo** ao Eduardo (decisões do pacote F-4+F-8 seguem
       pendentes até ordem).

---

## 7. Pontos [DECISÃO] e [ETAPA VIVA] consolidados

**[DECISÃO] (falta ratificar):**
- D1 — Estados aceitos dos 6 módulos que compõem o pipeline da 1ª validação (§1.1).
- D2 — Coexistência dos degraus 3/8 (showdown) × 15/50 (frequência de ação): qual governa cada
  leitura (= cluster C3 do pacote). (§0, §1.2)
- D3 — Nome/semântica do estado `UNCONFIRMED_NO_SHADOW_SCENES` (revisão da Camille). (§3.2)
- D4 — Todos os limiares/cortes do pacote F-4+F-8 (C1–C9) seguem **[DECISÃO]**; a validação
  **mede**, não ratifica. (§5.7)

**[ETAPA VIVA] (exige a máquina do Eduardo):**
- V1 — Inventário real de dado disponível (cruza com F2-C). (§1.2)
- V2 — Montagem da árvore de sombra e `run_pipeline(...)` sobre dado capturado. (§2)
- V3 — Execução do `PipelineValidator` e coleta do relatório. (§2, §6)

> **Fronteira deste runbook.** Ele descreve **como validar em sombra e ler o resultado**. Ele
> **não** implementa módulo, **não** ratifica limiar e **não** arma nada. A implementação do
> F-7 (aplicar o diff) e a do `BOT_SUSPECT` multi-sinal (F-8) são levas à parte, após o
> Eduardo fixar os cortes do pacote F-4+F-8.

<!-- Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> -->
