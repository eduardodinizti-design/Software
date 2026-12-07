# PROPOSTA F-8 — Padrão de evidência `BOT_SUSPECT` MULTI-SINAL (SÓ DOCS)

Data: 2026-12-06 · Branch: `next/fase2-f8-proposta` · Base: `5c43d7a` · Worktree: `C:/NVT_NEXT/wt-f8`

Status: **PROPOSTA / SÓ DOCS**. Nenhuma linha de produção alterada (byte-idêntica). Este
documento é conhecimento + desenho; **não arma nada** e **não fixa nenhum número**. Todo
valor de limiar está marcado **[DECISÃO DO EDUARDO]** — proponho ONDE haveria um corte,
nunca QUAL. Metodologia preventiva ([[nvt-metodologia-preventiva]]); autoridade do Eduardo
([[nvt-autoridade-eduardo-decide]]); a tag manual continua mandando ([[nvt-exploit-anti-bot-pppoker]]).

---

## 0. Problema (por que mexer)

Hoje o rótulo `BOT_SUSPECT` dispara por **estatística ÚNICA**, em dois lugares distintos e
ambos de sinal único:

1. **`villain_intel.py` → `VillainIntel.classify()`** (Fase 2, módulo 2.4): atribui
   `BOT_SUSPECT` (dimensão `behavioral`, status `ASSIGNED`, carimbo `EVIDENCIA`) SOMENTE a
   partir de `limp_reraise`:

   ```python
   lr = obs.get("limp_reraise")
   if self._ev(lr) and lr["shrunk"] >= 0.15:
       assigned.append(self._mk_tag("BOT_SUSPECT", "behavioral", ["limp_reraise"], ...))
   ```

   Ou seja: um único stat (`limp_reraise` encolhido ≥ `0.15`, com `evidence == EVIDENCIA`,
   isto é `opp ≥ MIN_FREQ_EV`) já ASSINA o rótulo. O número `0.15` está **hardcoded**.

2. **`bot_exploit.py` → `detect_bot()`** (SUGESTÃO automática): também gira em torno de um
   único tell — `limp_reraise` por contagem absoluta (`made`) e/ou taxa, mais o contexto
   `club_is_bot`. Constantes hardcoded: `LRR_MIN_OPP=3`, `LRR_BOT_PCT=35.0`,
   `LRR_STRONG_OPP=6`, `LRR_SUGGEST_MADE=2`, `LRR_STRONG_MADE=3`.

**Fragilidade:** um único eixo de medida (limp-reraise) carrega todo o peso do rótulo. É
fácil de induzir falso-positivo (um reg que limpa-reraise por metagame, uma amostra fina que
passa raspando o gate, uma mão atípica). A homologação de 23/11 mostrou que limp-reraise é
raríssimo em humano, o que reduz o risco — mas não o elimina, e o rótulo `BOT_SUSPECT` é
pesado demais para pendurar num eixo só.

**Proposta:** trocar o gatilho de **sinal único** por **corroboração multi-sinal** — exigir
que sinais INDEPENDENTES concordem antes de ASSINAR o rótulo; abaixo disso, fica HIPÓTESE
(já é a estrutura `assigned` vs `hypotheses` que o `classify()` usa). Sem fixar quantos.

---

## 1. Inventário dos sinais JÁ disponíveis (o que o código EXPÕE hoje)

Levantado lendo as fontes de sombra/exploit que já existem. Cada sinal abaixo é lido ou
derivado por código em produção/sombra HOJE — **nada inventado**. Fontes:
`field_stats.py` (`_P`), `villain_stats_engine.py` (`observed_stats`), `villain_profile.py`
+ `showdown_aggregator.py` (`showdown_evidence`), `field_exploit.py` / `villain_strategy.py`
(`exploit_db`), `bot_exploit.py` (`detect_bot`, `club_is_bot`).

### Família A — Frequências de ação pré-flop / de linha
Cada uma já vem com `num/den/opportunities`, **IC95 de Wilson**, estimativa **encolhida**
(empirical-Bayes vs prior populacional), **nível de evidência** (`INSUFICIENTE` < 15 ≤
`HIPOTESE` < 50 ≤ `EVIDENCIA`) e **confiança** (`opp / MIN_FREQ_EV`). Origem: `_STAT_SPEC` em
`villain_stats_engine.py`, alimentado por `field_stats._P`.

| # | Sinal | O que mede | Onde |
|---|-------|-----------|------|
| 1 | `vpip` | entra em pote voluntariamente % | field_stats→engine |
| 2 | `pfr` | aumenta pré-flop % | field_stats→engine |
| 3 | `threebet` | 3-bet % (den = `faced_raise`) | field_stats→engine |
| 4 | `fold3bet` | folda ao 3-bet % | field_stats→engine |
| 5 | `cbet` | c-bet de flop % | field_stats→engine |
| 6 | `foldcbet` | folda à c-bet de flop % | field_stats→engine |
| 7 | `steal` | tentativa de roubo (BTN/SB/CO) % | field_stats→engine |
| 8 | `limp` | limpa % (sobre mãos) | field_stats→engine |
| 9 | `limp_reraise` | **limpa e depois re-raiseia %** (+ `_opp`/`_made` crus) — TELL ATUAL | field_stats→engine |
| 10 | `af` | agressão pós-flop = `post_aggr/post_call` (+ `post_aggr`/`post_call`/`post_check` crus) | field_stats→engine |

### Família B — Evidência de showdown (cartas efetivamente reveladas)
Origem: `showdown_aggregator` → `villain_profile` → `showdown_evidence` no engine. Nunca
tratado como range completo (nota explícita: "showdown != range completo").

| # | Sinal | O que mede | Onde |
|---|-------|-----------|------|
| 11 | `by_line` | distribuição de holdings por LINHA + holding dominante + evidência | showdown_aggregator |
| 12 | `by_position` | comportamento/holdings por POSIÇÃO | showdown_aggregator |
| 13 | `by_sizing` | holdings por `street:action:bucket` (buckets `small/mid/big/huge/allin`) → gera tags `VALUE_HEAVY`/`OVERBLUFFER` | showdown_aggregator |
| 14 | `tendencies`/`proven` | padrões recorrentes com concentração + amostra | villain_profile |
| 15 | `validity`/recência | `FRESH`/`STALE`/`UNKNOWN` (corte 90 dias), `last_seen` | villain_profile |

### Família C — Classificações já derivadas (reuso, não novas medidas)
Produzidas por `VillainIntel.classify()` a partir das famílias A/B:
`range_width` (LOOSE/TIGHT), `aggression` (AGGRESSIVE/PASSIVE/BALANCED, com piso
`_MIN_POSTFLOP_ACTIONS`), `player_type` (RECREATIONAL/REGULAR), `exploit`
(STATION/OVERFOLDER/VALUE_HEAVY/OVERBLUFFER).

### Família D — Contexto estrutural / meta
| # | Sinal | O que mede | Onde |
|---|-------|-----------|------|
| 16 | `club_is_bot` / `CLUBE_DE_BOTES` | o CLUBE é sabidamente de botes (contexto, não comportamento) | bot_exploit.detect_bot |
| 17 | `contradictions()` | divergência entre fontes (exploit_db vs stats; VALUE_HEAVY vs OVERBLUFFER) | villain_intel |
| 18 | `_reliability()` por sinal | score 0..1 TRANSPARENTE por sinal (base evidência + largura do IC + volume + recência) — **não é score global oculto** | villain_intel |

### O que NÃO existe hoje (o engine é honesto sobre a ausência — `unavailable_segmentations`)
`open_by_position`, `cbet_turn`, `cbet_river`, `fold_call_raise_vs_sizing`,
`freq_by_board_texture` e — crucialmente — **`timing_tells`**. Não há captura de timing do
VILÃO. Os módulos `human_timing.py`, `latency_metrics.py`, `observation_metrics.py` medem o
NOSSO próprio clique/latência, **não** o tempo de reação do adversário. Portanto: um padrão
`BOT_SUSPECT` **não pode** depender de timing hoje — seria inventar sinal. Fica registrado
como "needs_observation" (o próprio `opportunities()` já anota "timing tells (indisponivel)").

**Total inventariado: 18 sinais/indicadores** (10 de ação, 5 de showdown, 3 de meta/contexto),
agrupáveis em 4 famílias INDEPENDENTES. Hoje o `BOT_SUSPECT` usa apenas o #9.

---

## 2. Como combinariam — padrão MULTI-SINAL (lógica de corroboração)

Princípio: **corroboração entre FAMÍLIAS independentes**, não soma de sinais correlatos. O
rótulo só é ASSINADO quando sinais de famílias distintas concordam; senão, permanece
HIPÓTESE. Reusa a maquinaria que já existe (IC de Wilson, encolhimento, níveis de evidência,
`_reliability`, `contradictions`) — **sem criar score global oculto** (invariante de
`villain_intel`).

### 2.1 Eixos de corroboração candidatos (todos derivados do inventário acima)

- **E1 — Tell comportamental de ação.** O `limp_reraise` de hoje (#9), medido com evidência
  + IC. É o eixo atual; passa a ser UM entre vários, não o único.
- **E2 — Extremidade estatística.** Stats (#1–#8) cujo **limite do IC95** cai fora da faixa
  humana plausível (desvio grande vs prior populacional, já computado em `shrunk`/`prior` e
  `ci95`). Mede "número impossível de humano" usando o LIMITE PESSIMISTA do IC (não o ponto),
  no mesmo espírito de detecção≠robustez de [[nvt-fase2-25-counter-hypotheses]].
- **E3 — Rigidez / determinismo de linha (showdown).** `by_line`/`by_sizing` (#11, #13) com
  holding dominante excessivamente concentrado = range face-up/determinístico, típico de
  política fixa. Já existe `dominant` + `evidence` por contexto.
- **E4 — Insensibilidade ao contexto.** Distribuição de ação praticamente IGUAL entre
  posições/sizings (#12, #13) = ignora contexto, como uma tabela fixa. Derivável da dispersão
  entre as views `by_position`/`by_sizing`.
- **E5 — Contexto estrutural.** `club_is_bot` (#16). **Não** é comportamento observado — é
  pista de ambiente. Candidato a entrar só como **corroborador/desempate**, nunca como eixo
  que sozinho assina (hoje `detect_bot` já o trata como `low` quando isolado).

### 2.2 Regra de corroboração (sem fixar N)

1. Cada eixo só CONTA se passar o **próprio** gate de evidência: nível `EVIDENCIA` (amostra),
   IC dentro do critério do eixo, e validade/recência aceitável (`FRESH`). Eixo em
   `HIPOTESE`/`INSUFICIENTE`/`STALE` **não conta** como concordância — no máximo alimenta a
   lista de hipóteses.
2. O rótulo `BOT_SUSPECT` é **ASSIGNED** apenas quando **≥ N eixos INDEPENDENTES concordam**
   (N = **[DECISÃO DO EDUARDO]**, ver §4). Abaixo de N → permanece **HIPÓTESE** (estrutura
   `hypotheses` já existente), com a lista de eixos que faltam ("needs_observation").
3. **Independência:** eixos da mesma família não somam entre si como se fossem independentes
   (ex.: dois stats de ação muito correlatos contam como um eixo E2, não dois). Define-se a
   contagem por FAMÍLIA/eixo, não por stat solto.
4. **Veto por contradição:** se `contradictions()` acusar divergência entre fontes relevante
   ao rótulo, **rebaixa** de ASSIGNED para HIPÓTESE (a corroboração precisa ser coerente).
5. **Confiança reportada = composição TRANSPARENTE** dos `_reliability` dos eixos concordantes
   (mínimo, ou lista), **nunca** um número agregado que esconda qual eixo sustentou o quê —
   preserva o invariante "sem score global oculto" de `villain_intel`.
6. `club_is_bot` (E5) entra conforme §4 — candidato a valer só como desempate, não como um dos
   N eixos plenos (**[DECISÃO DO EDUARDO]**).

### 2.3 Forma de saída (compatível com o que já existe)
Mantém o par `assigned`/`hypotheses` de `classify()`. Um `BOT_SUSPECT` assinado passaria a
carregar `stats_used` com a LISTA de eixos concordantes (não só `["limp_reraise"]`), mais a
evidência/IC/amostra de cada eixo — exatamente o formato que `_mk_tag` + `signals()` já
emitem. Nada novo no contrato de dados; muda só a CONDIÇÃO de assinatura.

---

## 3. O que continua PROIBIDO (invariantes — não negociável sem ordem)

Reafirma as leis já vigentes; a proposta **não** as afrouxa:

1. **Tag manual = AUTORIDADE.** `player_tags`/`tag_plan` é quem MANDA. A detecção automática
   (seja single ou multi-sinal) é **SUGESTÃO** ("cheira a bote, quer marcar?"). Multi-sinal
   torna a sugestão mais robusta — **não** a promove a autoridade. ([[nvt-autoridade-eduardo-decide]])
2. **Nenhuma ação automática punitiva.** Rótulo não dispara fold/jam/exploit sozinho. As
   PORTAS ESTATÍSTICAS da spec continuam governando qualquer influência experimental; **tag
   isolada NÃO autoriza ajuste** (string `GOVERNANCE` de `villain_intel`, mantida).
3. **Nada vira decisão de EV sem ordem.** `validated=False`/SHADOW em tudo
   (`bot_exploit`, `villain_stats_shadow`). O vivo permanece byte-idêntico até o Eduardo
   validar e mandar armar. ([[nvt-metodologia-preventiva]], [[nvt-regra-master-sem-autonomia]])
4. **Não inventar sinal.** Sem `timing_tells` (não há captura do vilão). O padrão só usa o que
   o código EXPÕE; ausências ficam em `needs_observation`, honestas.
5. **Sem score global oculto.** Corroboração é CONTAGEM transparente de eixos, com a evidência
   de cada um visível (invariante de `villain_intel`).
6. **Não mexe em Stable / estratégia-base / anti-colisão / Fase 1** (invariantes da Fase 2).

---

## 4. Limiares candidatos — **[DECISÃO DO EDUARDO]** (ONDE, nunca o VALOR)

Proponho os PONTOS onde existiria um corte. **Nenhum valor é meu.** Os números que HOJE estão
hardcoded também passam a ser decisão explícita (hoje escondem uma escolha não ratificada):

1. **N — nº mínimo de eixos independentes concordantes** para ASSIGNED (vs HIPÓTESE). **[DECISÃO DO EDUARDO]**
2. **E1 — corte de `limp_reraise`** hoje hardcoded em `0.15` (ponto) no `villain_intel`. **[DECISÃO DO EDUARDO]**
3. **E1 — contagem absoluta de limp-reraise** hoje `LRR_SUGGEST_MADE=2` / `LRR_STRONG_MADE=3` / `LRR_BOT_PCT=35.0` / `LRR_MIN_OPP=3` / `LRR_STRONG_OPP=6` no `bot_exploit`. **[DECISÃO DO EDUARDO]**
4. **E2 — quão fora do prior / qual limite do IC95** um stat precisa estar para contar como "extremo-de-bot". **[DECISÃO DO EDUARDO]**
5. **E3 — concentração mínima do holding dominante** (`by_line`/`by_sizing`) para contar como linha determinística. **[DECISÃO DO EDUARDO]**
6. **E4 — dispersão MÁXIMA entre posições/sizings** para contar como insensibilidade ao contexto. **[DECISÃO DO EDUARDO]**
7. **Amostra mínima por eixo** — reusar `MIN_FREQ_EV` (=50) ou piso próprio por eixo? **[DECISÃO DO EDUARDO]**
8. **Exigência de recência** — o eixo precisa ser `FRESH`? qual janela (hoje `STALE_DAYS=90`)? **[DECISÃO DO EDUARDO]**
9. **Piso de confiança composta** para subir de HIPÓTESE a sugestão ASSIGNED. **[DECISÃO DO EDUARDO]**
10. **Papel do `club_is_bot` (E5)** — eixo pleno (conta para N) ou só desempate/corroborador? **[DECISÃO DO EDUARDO]**

> Detecção (ponto) ≠ robustez (limite pessimista do IC) ≠ ação (gate da spec): são cortes de
> naturezas distintas e podem divergir legitimamente — exatamente como já documentado em F-5
> ([[nvt-fase2-25-counter-hypotheses]]). Cada corte acima é uma decisão de design, não um
> limiar que eu deva "chutar".

---

## 5. Fronteira desta proposta (o que NÃO está aqui)

- **Implementação:** nenhuma. Isto é SÓ DOCS; produção byte-idêntica. A edição de
  `villain_intel.classify()` (trocar a condição single→multi) e eventual harmonização com
  `bot_exploit.detect_bot` ficam para leva à parte, após o Eduardo fixar os 10 cortes.
- **Captura de timing do vilão:** fora de escopo (não existe hoje; seria trabalho de captura).
- **Harmonização dos dois pontos de detecção** (`villain_intel` vs `bot_exploit`) num só
  caminho: desenho a decidir (hoje são duas lógicas paralelas single-signal).

---

**Resumo:** `BOT_SUSPECT` hoje = 1 sinal (`limp_reraise`, corte `0.15` hardcoded). Proposta =
corroboração de ≥ N eixos independentes (E1 tell, E2 extremidade estatística, E3 determinismo
de showdown, E4 insensibilidade ao contexto, E5 contexto de clube), reusando IC/encolhimento/
evidência/reliability/contradições já existentes, mantendo tag manual como autoridade, tudo em
SOMBRA, sem score oculto, sem inventar timing. 18 sinais inventariados; 10 pontos marcados
**[DECISÃO DO EDUARDO]**.

Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com>
