# SPEC — Corpus da Fase 2 (validação em sombra dos sensores de adversário)

**Data:** 2026-12-06 · **Branch:** `next/fase2-corpus-spec` · **Base:** `5c43d7a` · **Natureza:** SÓ DOCS (projeto). Produção byte-idêntica; nenhum módulo tocado. Nenhum número final inventado — onde falta base, está marcado `[DECISÃO DO EDUARDO]`.

**Objetivo.** A validação em sombra da Fase 2 (módulo 2.5, F-7) precisa de um **corpus de adversários** para que os sensores (`villain_intel` → `counter_hypotheses`) saiam do vácuo e produzam vereditos `CONFIRMED` / `REJECTED` / `UNVERIFIABLE_IN_SHADOW` em vez de só `INSUFFICIENT_DATA` / `UNCONFIRMED_NO_SHADOW_SCENES`. Esta spec define **de onde vem o corpus, qual o formato da cena, quanto é o mínimo, como rotular sem executar estratégia, e o protocolo da primeira sessão de validação**. A decisão de fonte (o que o observador precisa passar a gravar) fica concreta aqui.

**Decisão de fonte (resposta curta).** O corpus é **o que o observador da Trilha 2 já grava** — showdowns de adversários — agregado pelo pipeline existente. A fonte funciona **parcialmente** hoje: a dimensão `line` chega íntegra; `position`, `platform` e `sizing` **não chegam** por um defeito de esquema entre o `observer_showdowns` e o `showdown_aggregator` (ver §4). Resolver esse defeito é a única mudança de fonte necessária e é `[DECISÃO DO EDUARDO]` por ser decisão de esquema (código, fora deste commit SÓ-DOCS).

---

## 1. O pipeline da fonte (sombra, já existente)

Nenhuma peça nova; o corpus reaproveita a cadeia que já existe, toda em SOMBRA/OFFLINE (não lê tela, não decide, não importa advisor/commit_authority):

```
CAPTURA (3 coletores)            hand_accumulator            observer_showdowns
PPPoker  il2cpp OnActionBRC  ─┐                          ┌─ ShowdownObserver.observe(hand)
Suprema  SSL_read (role)     ─┼─► HandAccumulator.on_hand ┤   -> showdown_knowledge.json
X-Poker  WSARecv TEXAS_*     ─┘   {hero, shown, streets,  └─  (players[].samples[])
                                   board, room, hand_id}
                                                              │
   villain_profile  ◄── showdown_aggregator.from_file ◄───────┘
        │              (by_line / by_position / by_sizing)
        ▼
   villain_stats_engine.model(player, platform)   ◄── field_stats (freqs vpip/pfr/cbet/…)
        │   observed_stats + showdown_evidence + validity        exploit_db (tags/category)
        ▼
   villain_intel.opportunities(model)  -> candidate_vulnerabilities[{id, evidence:[{stat,shrunk,n,ci95}]}]
        │
        ▼
   counter_hypotheses.formulate(intel_out) -> gate -> status
   counter_hypotheses.shadow_compare(hyp, observed) -> rate   (observed = agregado por-vilão)
   counter_hypotheses.measure(hyp, comparison) -> CONFIRMED / REJECTED / UNVERIFIABLE_IN_SHADOW / …
```

**Dois denominadores distintos, nunca misturados:**

- **Oportunidades de ação** (`field_stats`): denominador das frequências (ex.: `cbet_opp`, `foldcbet_opp`, `steal_opp`). Grande; governa o **gate estatístico** (robustez do IC). É o corpus que faz a vulnerabilidade existir.
- **Cenas de showdown** (`showdown_aggregator`): mão em que o vilão **mostrou** as cartas. Raro; é o corpus que o **F-7** usa para medir a **taxa de divergência observada**. Nunca é usado como substituto de oportunidades no gate (regra de rigor do 2.5).

**`decisoes.jsonl` NÃO é o corpus de adversário.** `logs/shadow/decisoes.jsonl` (`shadow_mode.py`) é o log de auditoria da decisão do **próprio herói** × GTO. É corpus de outra trilha; citado aqui só para não confundir fontes.

---

## 2. Formato do dataset (campos por cena)

### 2.1 Cena bruta — `showdown_knowledge.json` (o que o observador grava HOJE)

Uma **cena** = um showdown de um vilão numa mão. Store por jogador:

```
{ "shadow": true, "updated": "<iso>",
  "hands_observed": <int>, "hands_observed_without_hero": <int>,
  "players": { "<player>": {
      "showdowns": <int>, "last_hand_id": "<id>",
      "samples": [ {                         # <= max_samples (default 50), janela deslizante
          "hand_id": "<id>",
          "cards":   ["Ah","Kd"],            # cartas REVELADAS (fato; nunca inventadas)
          "line":    "preflop:raises->60 | flop:bets 100 | turn:checks | river:calls 100",
          "board":   ["..."],                # flop+turn+river concatenados
          "mucked":  false,
          "hero_in_hand": false              # false => mão observada SEM o herói (não-participação)
      } ] } } }
```

### 2.2 Cena agregada — saída de `showdown_aggregator` (o que o F-7 CONSOME)

Por `(player, platform)`, o agregador expõe **fatos crus** + **visões segmentadas**:

| Campo (por observação em `observations[]`) | Origem | Significado |
|---|---|---|
| `hand_id` | sample | id da mão (idempotência) |
| `cards` | sample | 2 cartas reveladas (fato) |
| `label` | `hand_label(cards)` | rótulo canônico `AKo`/`AA`/`T9s` |
| `line` | sample | linha de ação voluntária por rua (string taxonômica) |
| `position` | sample | posição do vilão na cena (**ver §4 — ausente hoje**) |
| `board` | sample | cartas comunitárias |
| `actions` | sample | ações cruas por rua para buckets de sizing (**ver §4 — ausente hoje**) |

**Visões** (`by_line`, `by_position`, `by_sizing`), cada contexto com:
`n`, `evidence` (`INSUFICIENTE`/`HIPOTESE`/`EVIDENCIA`), `confidence` (0..1, satura em ~12 cenas), `holdings` (labels), `distribution` (`{label:{count,frac}}`), `dominant`, `proven` (`EVIDENCIA` **E** `top_frac ≥ DOMINANCE=0.60`).

### 2.3 Cena como o F-7 a lê — `observed` em `shadow_compare(hyp, observed)`

O F-7 varre `observed["observations"]`; de cada observação usa **somente**:
- `line` — para casar `applies_when` (cena aplicável) e `trigger` (linha explorada presente), ambos como **subcadeias** da string de `line`;
- `position` — só nas vulnerabilidades definidas por posição (`WIDE_STEAL`: `CO`/`BTN`/`SB`).

`taxa = cenas_com_gatilho / cenas_aplicáveis`. **A cena é a string `line` na taxonomia que o `observer_showdowns.line_of` já produz** — o F-7 não introduz nenhum campo novo nem limiar numérico novo.

---

## 3. Mapa cena↔gatilho do F-7 (o que cada vulnerabilidade exige do corpus)

De `_SHADOW_TRIGGER` + `_VULN_SPEC` (já no código; nada reinventado aqui):

| Vuln | `kind` | Cena aplicável (`applies_when`) | Gatilho (`trigger`) | Precisa de | Mensurável no corpus? |
|---|---|---|---|---|---|
| `EXCESSIVE_CBET` | MEASURABLE | `preflop:raises` + `flop:` | `flop:bets` | só `line` | **SIM** (line chega) |
| `CALLS_TOO_MUCH` | PARTIAL | `flop:` | `flop:calls` | só `line` | **SIM, parcial** (agressor=PFR não derivável da linha do vilão) |
| `WIDE_STEAL` | PARTIAL | — | `preflop:raises` | `line` **+ `position`∈{CO,BTN,SB}** | **só com §4** (position ausente hoje → `applicable=0`) |
| `OVERFOLD_VS_CBET` | UNVERIFIABLE | — | — | fold não vai a showdown | **NÃO** → `UNVERIFIABLE_IN_SHADOW` (estrutural) |
| `OVERFOLD_VS_3BET` | UNVERIFIABLE | — | — | fold pré sem showdown | **NÃO** → `UNVERIFIABLE_IN_SHADOW` (estrutural) |

As duas `UNVERIFIABLE` **não são lacuna de corpus**: fold encerra a mão antes do showdown, por fato de protocolo (limitação nº1 do inventário de captura). Nunca viram `CONFIRMED` nem `REJECTED`, nunca expiram, nunca são omitidas. Nenhum volume de corpus muda isso.

---

## 4. Defeito de esquema entre observador e agregador — a ÚNICA mudança de fonte

**Fato (bug real, provado no código):** o `observer_showdowns` **persiste** por sample apenas
`{hand_id, cards, line, board, mucked, hero_in_hand}`. O `showdown_aggregator` **lê** de cada
sample `s.get("room")`, `s.get("position")`, `s.get("actions")`, `s.get("bb")` — **nenhum dos quatro é gravado**. Consequência, hoje, de todo corpus:

| Dimensão | Estado atual | Causa |
|---|---|---|
| `by_line` | **FUNCIONA** | `line` é persistido |
| `platform` | sempre `"desconhecida"` | `room` não é persistido no sample (existe na observação, mas é descartado) |
| `by_position` | sempre `"NA"` | `position` não é persistido (nem extraído em `extract_observations`) |
| `by_sizing` | sempre vazio | `actions`/`bb` não são persistidos |

**Impacto no F-7:** `EXCESSIVE_CBET` e `CALLS_TOO_MUCH` (só `line`) **medem**. `WIDE_STEAL` (precisa `position`) cai em `applicable=0` → `rate=None` → `UNCONFIRMED_NO_SHADOW_SCENES` (não refuta, só aguarda). As visões `by_position`/`by_sizing` do `villain_intel` ficam vazias.

**`[DECISÃO DO EDUARDO]` D-CORPUS-1 — esquema do sample do observador.** Para o corpus alimentar as cenas posicionais e de sizing do F-7, o `observer_showdowns` precisa passar a persistir no sample (a partir do que a captura **já expõe** — `positions` por dealer/SB/BB já existe no `protobuf_state`; `room` já está na observação; `actions`+`bb` já estão em `streets`):
- `room` (→ `platform`, hoje descartado);
- `position` do vilão na cena (derivável de `protobuf_state.positions`);
- `actions` cruas por rua + `bb` (→ buckets de sizing, opcional para a 1ª validação).

É mudança de **esquema/código**, fora deste commit SÓ-DOCS. Sem `room`/`position`, a 1ª validação cobre **apenas** `EXCESSIVE_CBET` e `CALLS_TOO_MUCH` (as `line`-only) — o que já é suficiente para tirar os sensores do vácuo (ver §7). Mínimo recomendado para abrir `WIDE_STEAL`: persistir `room`+`position` (sizing pode vir depois).

---

## 5. Critérios de tamanho mínimo e cobertura

Os sensores têm **dois gatilhos de volume**, já codificados; o corpus precisa cruzar ambos:

### 5.1 Gate estatístico (pré-condição — `counter_hypotheses._gate`)

Por vulnerabilidade, sobre **oportunidades de ação** (não cenas de showdown, não mãos):

| Vuln | `min_opportunities` | `max_ci_width` | `max_age_days` | alvo de robustez (IC pessimista) |
|---|---|---|---|---|
| `EXCESSIVE_CBET` | 50 | 0.25 | 90 | IC inf ≥ 0.65 |
| `OVERFOLD_VS_CBET` | 50 | 0.25 | 90 | IC inf ≥ 0.55 |
| `CALLS_TOO_MUCH` | 50 | 0.25 | 90 | IC sup ≤ 0.35 |
| `OVERFOLD_VS_3BET` | 40 | 0.30 | 90 | IC inf ≥ 0.70 |
| `WIDE_STEAL` | 40 | 0.30 | 90 | IC inf ≥ 0.45 |

Estes valores **já existem** no `_VULN_SPEC` — não são inventados aqui. Abaixo de `min_opportunities` → `INSUFFICIENT_DATA`. IC largo / recência estourada → `CANDIDATE` (não libera o teste de sombra).

### 5.2 Volume de showdown por contexto (para a taxa sair do vácuo)

Limiares existentes do agregador para uma **célula de contexto** (uma `line`/`position`):
`MIN_HIPOTESE=3` (abaixo: amostra insuficiente), `MIN_EVIDENCIA=8` (vira `EVIDENCIA`),
`confidence` satura em `_CONF_SATURATE=12`, `DOMINANCE=0.60` para `proven`.

> **Nota de rigor:** no F-7, a **confirmação não exige** `EVIDENCIA` na célula de showdown — basta a **pré-condição estatística** (§5.1) **E** `taxa > 0` sobre ≥1 cena aplicável. Os limiares do agregador governam quando uma tendência de holdings é "padrão provado", não quando a hipótese confirma. Para a taxa **não** ser dominada por ruído de 1–2 cenas, porém, é prudente um piso de cenas aplicáveis por contexto.

**`[DECISÃO DO EDUARDO]` D-CORPUS-2 — piso de cenas aplicáveis por (vuln × contexto) na 1ª validação.** Não há base empírica para fixar o número (showdowns são raros e dependem do field). Candidatos ancorados no que já existe: usar `MIN_HIPOTESE=3` como piso mínimo para reportar taxa com ressalva, e `MIN_EVIDENCIA=8` para taxa "firme". Eduardo decide o piso final; até lá, a 1ª validação **reporta `applicable` explícito** em cada veredito (sem ocultar amostra fina).

### 5.3 Cobertura alvo (jogadores × plataforma)

**`[DECISÃO DO EDUARDO]` D-CORPUS-3 — nº de vilões distintos e horizonte da sessão.** A cobertura só cresce em sessões vivas com captura ativa (sem observação retroativa — limitação nº5 do inventário). Sem histórico de taxa de showdown por hora de mesa, não há base para fixar "N vilões / M horas". A spec fixa só a **forma** da meta: cobrir ao menos as plataformas ativas e priorizar vilões com `hands` suficientes para cruzar `min_opportunities` (§5.1). Números finais = decisão do Eduardo após a 1ª sessão medir a taxa real de showdown.

---

## 6. Rotulagem a partir dos agregados existentes (sem executar estratégia)

Regra inegociável: **derivar labels dos agregados, nunca rodando a estratégia** — a barreira de sombra fica intacta.

1. **Rótulo de mão (`label`)** — determinístico, de `hand_label(cards)`: `Ah Kd → AKo`, `Ah As → AA`, `Th 9h → T9s`. Fato puro, sem inferência.
2. **Rótulo de cena** — a própria string `line` (taxonomia de `line_of`) + `position`. É o que o F-7 casa por subcadeia. Não há classificador: a cena é rotulada pela ação **observada**, não pela ação que a estratégia tomaria.
3. **Nível de evidência por contexto** — `evidence_level(n)` do agregador (`INSUFICIENTE`/`HIPOTESE`/`EVIDENCIA`) + `confidence(n)` + `proven`. Deriva do **tamanho da amostra**, não de decisão.
4. **Vulnerabilidade candidata** — `villain_intel` rotula `EXCESSIVE_CBET`/`CALLS_TOO_MUCH`/… a partir de `observed_stats` (freqs encolhidas + IC de Wilson), com limiar de **detecção** (`_CBET_EXCESSIVE=0.70`, etc.). Esse limiar de detecção é **distinto** do alvo de **robustez** do gate (§5.1) — papéis diferentes, não o mesmo número (F-5, já fechado).
5. **Veredito** — `measure` rotula `CONFIRMED`/`REJECTED`/`UNVERIFIABLE_IN_SHADOW`/`CONFIRMED_PARTIAL`/`UNCONFIRMED_NO_SHADOW_SCENES` por regra determinística (pré-condição estatística × taxa observada). Sem claim de EV positivo (sem modelo/dados); separa observado / estimativa / hipótese.

Nenhum passo acima importa advisor/commit_authority, lê tela, ou altera Stable/estratégia-base/anti-colisão/Fase 1.

---

## 7. Protocolo da primeira sessão de validação

Passo a passo, tudo em sombra, offline após a coleta:

**Passo 0 — Pré-condição de esquema.** Confirmar se D-CORPUS-1 foi aplicado. Se **não**, a 1ª validação roda só com vulnerabilidades `line`-only (`EXCESSIVE_CBET`, `CALLS_TOO_MUCH`); `WIDE_STEAL` será reportada como `UNCONFIRMED_NO_SHADOW_SCENES` por `applicable=0` (esperado, não é erro).

**Passo 1 — Coletar.** Rodar a sessão viva com a captura anexada e `ShowdownObserver.observe` ligado em sombra (`on_hand=ShowdownObserver().observe`, sob env de sombra). Processa inclusive mãos com `hero=None`. Saída: `logs/next/showdown_knowledge.json` crescendo. Critério de parada da coleta = `[DECISÃO D-CORPUS-3]`.

**Passo 2 — Agregar.** Offline: `ShowdownAggregator.from_file(showdown_knowledge.json).aggregate()`. Conferir, por vilão: `n` de observações, contextos em `by_line` (e `by_position` se D-CORPUS-1 aplicado), e `platform` ≠ `"desconhecida"` (sintoma de D-CORPUS-1 pendente).

**Passo 3 — Montar o modelo e as vulnerabilidades.** `VillainStatsEngine(field=..., showdown_store=..., exploit_db=...).model(player, platform)` → `VillainIntel(engine).opportunities(model)` → `candidate_vulnerabilities`. Verificar `evidence:[{stat,shrunk,n,ci95}]` por vuln (o `n` é a oportunidade que o gate usará).

**Passo 4 — Formular + gate.** `CounterHypotheses().formulate(intel_out)`. Ler `status`: só `READY_FOR_SHADOW_TEST` passa ao teste; `INSUFFICIENT_DATA`/`CANDIDATE` ficam retidos (corpus insuficiente / IC largo / robustez não atingida).

**Passo 5 — `shadow_compare`.** Para cada hipótese `READY_FOR_SHADOW_TEST`, chamar `shadow_compare(hyp, observed)`, onde `observed` é o agregado por-vilão (`{"observations":[{line, position, …}]}` do Passo 2). Ler `kind`/`applicable`/`triggered`/`rate`/`scenes`.

**Passo 6 — `measure` e ler vereditos.** `measure(hyp, comparison)`. Tabela de leitura:

| Veredito | Significado | Ação |
|---|---|---|
| `CONFIRMED` | pré-condição estatística OK **E** `rate>0` em ≥1 cena | hipótese sustentada (sem claim de EV) |
| `CONFIRMED_PARTIAL` | idem, mas `kind=PARTIAL` (sub-predicado); limitação declarada | sustentada com ressalva |
| `REJECTED` | pré-condição OK mas `rate=0` (candidata não difere do baseline) **ou** gate não liberou | descartar; fica no histórico |
| `UNVERIFIABLE_IN_SHADOW` | fold não vai a showdown (`kind=UNVERIFIABLE`); `rate` indefinida | limitação estrutural; nunca expira, nunca omitir |
| `UNCONFIRMED_NO_SHADOW_SCENES` | pré-condição OK, mas 0 cenas aplicáveis (`rate=None`) | aguarda corpus; **não** refuta |
| `INSUFFICIENT_DATA` / `CANDIDATE` | nem chegou ao teste | corpus/IC insuficiente |

**Passo 7 — Registrar.** `HypothesisBook.add_many(...)` + `expire()` (recência 90d; `UNVERIFIABLE_IN_SHADOW` nunca expira). Preservar rejeitadas com motivo. Relatar a Eduardo: cobertura (vilões × plataforma × contextos), vereditos por vuln, e `applicable` de cada um (expor amostra fina).

**Critério de sucesso da 1ª validação:** ao menos uma hipótese `line`-only sai de `UNCONFIRMED_NO_SHADOW_SCENES` para `CONFIRMED`/`REJECTED` — ou seja, o corpus tirou o sensor do vácuo e a taxa observada passou a ter denominador. Isso valida a **fonte**, independentemente de D-CORPUS-1.

---

## 8. Invariantes (barreira de sombra)

- **Puro/sombra/offline:** nenhuma peça da cadeia importa/chama advisor ou commit_authority, conecta ao RoomRouter ou à captura de decisão, lê tela, clica, ou decide.
- **Não altera** Stable / estratégia-base / anti-colisão / Fase 1. Tag/showdown isolado **nunca** autoriza ajuste.
- **Nunca inventa carta nem métrica:** só o que a captura revelou; dado inexistente → `INSUFFICIENT_DATA`/indisponível.
- **Pseudonimização e retenção** regidas por `docs/fase2/RETENCAO_E_EXCLUSAO.md` (projeto pendente de parecer): `player_ref=HMAC(id,sal)` fora da zona bruta; perfil de terceiros em janela móvel (`[DECISÃO DO EDUARDO]` 90 vs 180 dias). O corpus de validação herda essa política — não cria retenção nova.

---

## 9. Pontos `[DECISÃO DO EDUARDO]` (consolidado)

| ID | Decisão | Por que não fixo aqui |
|---|---|---|
| **D-CORPUS-1** | Estender o esquema do sample do `observer_showdowns` para persistir `room` (→platform), `position` e (opcional) `actions`+`bb` (→sizing), a partir do que a captura já expõe | Mudança de esquema/código, fora do SÓ-DOCS; abre `WIDE_STEAL` e `by_position`/`by_sizing` |
| **D-CORPUS-2** | Piso de cenas aplicáveis por (vuln × contexto) para reportar taxa | Showdowns raros; sem base empírica de taxa real. Âncoras existentes: `MIN_HIPOTESE=3`, `MIN_EVIDENCIA=8` |
| **D-CORPUS-3** | Nº de vilões distintos e horizonte da sessão de coleta | Sem histórico de taxa de showdown/hora por field; a 1ª sessão mede isso |
| **D-RET** (herdado) | Janela de retenção do perfil de terceiros (90 vs 180 dias) + revisão de termos | Dados de terceiros → parecer do Eduardo (ver `RETENCAO_E_EXCLUSAO.md`) |

---

**Resumo.** O corpus é o que o observador já grava, agregado pelo pipeline existente. Funciona hoje para as vulnerabilidades `line`-only (`EXCESSIVE_CBET`, `CALLS_TOO_MUCH`), o bastante para a 1ª validação tirar o sensor do vácuo. Para cobrir `WIDE_STEAL` e as visões por posição/sizing, falta uma única mudança de fonte (D-CORPUS-1: esquema do sample). As duas vulnerabilidades de fold são `UNVERIFIABLE_IN_SHADOW` por fato de protocolo — nenhum corpus as resolve. Os números de volume (D-CORPUS-2/3) e retenção (D-RET) dependem de decisão do Eduardo; esta spec não inventa nenhum.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
