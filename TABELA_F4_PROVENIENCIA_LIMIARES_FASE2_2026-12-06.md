# F-4 — Tabela de proveniência dos limiares numéricos de decisão (Fase 2)

Data: 2026-12-06 · Branch: `next/fase2-f4-proveniencia` (base `5c43d7a`) · **SÓ DOCS**

> **Natureza deste documento.** Inventário de rastreabilidade. **Nenhum número é
> alterado, nenhum substituto é proposto.** A tabela é matéria-prima para a decisão do
> Eduardo (padrão da casa). A coluna *status de fonte* classifica a ORIGEM do número, não
> o seu acerto. Produção byte-idêntica: este `.md` é o único arquivo adicionado.

---

## Nota de método

### Arquivos/commits varridos (ESTADO ACEITO via `git show <sha>:<arquivo>`)

| módulo | arquivo | commit | papel na linha 2.x |
|---|---|---|---|
| 2.1 observador | `observer_showdowns.py` | `d82ed06` | captura showdowns em sombra |
| 2.1.1 agregador | `showdown_aggregator.py` | `199e473` | agrega holdings por linha/posição/sizing |
| 2.2 perfil | `villain_profile.py` | `aaa84e5` | perfil + validade + tags VALUE_HEAVY/OVERBLUFFER |
| 2.3 motor estatístico | `villain_stats_engine.py` | `aaa84e5` | freqs + Wilson + encolhimento |
| 2.4 intel | `villain_intel.py` | `7697eb2` | classificação + vulnerabilidades |
| 2.5 contra-hipóteses | `counter_hypotheses.py` | `3318f0c` (com F-5+F-7) | gate + teste de sombra |
| 2.6 validador | `pipeline_validator.py` | `ef5cadb` | valida a linha ponta a ponta |

**Escopo.** A ordem listou 2.3/2.4/2.5/agregador (+ opcionais 2.1/2.6). Para um inventário
COMPLETO, incluí também **2.2 `villain_profile.py`** (`STALE_DAYS`, cutoff
VALUE_HEAVY/OVERBLUFFER): são limiares de DECISÃO reais da Fase 2, consumidos pela 2.4.
Ele está marcado abaixo como módulo adjacente (não estava na lista explícita).

### Classificação de *status de fonte*

- **DOCUMENTADO** — há racional escrito (docstring/comentário) que justifica o número.
- **DERIVADO** — o número sai de um cálculo/fonte matemática rastreável.
- **SEM FONTE** — não há racional rastreável para o VALOR específico.

Convenção importante: em vários limiares o **PAPEL** está documentado (o comentário explica
o que o número gateia) mas o **VALOR** não tem fonte (por que *aquele* número). Nesses casos
marco **`papel DOCUMENTADO / valor SEM FONTE`** — e esses contam como SEM FONTE no total,
porque a pergunta do F-4 é a proveniência do número. Os limiares da família
detecção/robustez (0.70/0.65/0.55/0.35/0.45) têm o **papel** amplamente documentado nas notas
F-5, mas o próprio comentário F-5 declara que **alinhar/justificar os valores é F-4, decisão
do Eduardo** — ou seja, são `SEM FONTE` por declaração explícita dos autores.

---

## 2.5 — `counter_hypotheses.py` (`3318f0c`)

| valor | arquivo:linha | papel (o que decide/gateia) | status de fonte |
|---|---|---|---|
| `target=0.65` | counter_hypotheses.py:40 | EXCESSIVE_CBET: alvo de ROBUSTEZ (IC inferior ≥ 0.65 libera teste) | papel DOCUMENTADO (L34-38, L68-72: papel distinto da detecção 0.70) / **valor SEM FONTE** (F-5 remete o valor a F-4/Eduardo) |
| `target=0.55` | counter_hypotheses.py:45 | OVERFOLD_VS_CBET: robustez (IC inferior ≥ 0.55) | papel DOCUMENTADO / **valor SEM FONTE** |
| `target=0.35` | counter_hypotheses.py:50 | CALLS_TOO_MUCH: robustez (IC superior ≤ 0.35) | papel DOCUMENTADO / **valor SEM FONTE** |
| `target=0.70` | counter_hypotheses.py:55 | OVERFOLD_VS_3BET: robustez (IC inferior ≥ 0.70) | papel DOCUMENTADO / **valor SEM FONTE** |
| `target=0.45` | counter_hypotheses.py:60 | WIDE_STEAL: robustez (IC inferior ≥ 0.45) | papel DOCUMENTADO / **valor SEM FONTE** |
| `min_opportunities=50` | counter_hypotheses.py:43,48,53 | piso de OPORTUNIDADES (não mãos) p/ não ser INSUFFICIENT_DATA (c-bet/foldcbet) | papel DOCUMENTADO (L11-12, L43; "oportunidades, não mãos") / **valor SEM FONTE** |
| `min_opportunities=40` | counter_hypotheses.py:58,63 | idem p/ fold3bet/steal (denominador menor) | papel DOCUMENTADO / **valor SEM FONTE** |
| `max_ci_width=0.25` | counter_hypotheses.py:43,48,53 | teto de largura do IC95 p/ não rebaixar a CANDIDATE | **SEM FONTE** |
| `max_ci_width=0.30` | counter_hypotheses.py:58,63 | idem (contextos de denominador menor) | **SEM FONTE** |
| `max_age_days=90` | counter_hypotheses.py:43,48,53,58,63 | teto de recência do stat p/ não rebaixar | papel DOCUMENTADO (recência) / **valor SEM FONTE** |
| `EXPIRE_DAYS=90` | counter_hypotheses.py:30 (uso L309-311) | expira a hipótese por recência (HypothesisBook.expire) | papel DOCUMENTADO (L8) / **valor SEM FONTE** |
| `rate > 0` | counter_hypotheses.py:175,272 | fronteira de confirmação F-7 (taxa de divergência observada > 0 confirma; 0 rejeita) | **DOCUMENTADO** (F-7, L68-72: decisão deliberada de NÃO ter limiar numérico novo; a fronteira 0 é o critério por desenho) |

Nota: os `kind` de `_SHADOW_TRIGGER` (MEASURABLE/PARTIAL/UNVERIFIABLE) e `STATUS`/`EXPIRE`
são categóricos/estruturais, não limiares numéricos de corte.

---

## 2.4 — `villain_intel.py` (`7697eb2`)

| valor | arquivo:linha | papel (o que decide/gateia) | status de fonte |
|---|---|---|---|
| `_CBET_EXCESSIVE=0.70` | villain_intel.py:37 (uso L193) | limiar de DETECÇÃO: c-bet encolhida ≥ 0.70 LEVANTA EXCESSIVE_CBET | papel DOCUMENTADO (L30-36, muito detalhado) / **valor SEM FONTE** (F-5: alinhar é F-4/Eduardo) |
| `_STATION_FOLDCBET=0.35` | villain_intel.py:29 (uso L153,200) | STATION / CALLS_TOO_MUCH: foldcbet encolhido ≤ 0.35 | papel DOCUMENTADO (L27-29) / **valor SEM FONTE** (= target 0.35 da 2.5 — detecção coincide com robustez) |
| `_OVERFOLD_FOLDCBET=0.55` | villain_intel.py:29 (uso L155,197,234) | OVERFOLDER / OVERFOLD_VS_CBET: foldcbet ≥ 0.55 | papel DOCUMENTADO / **valor SEM FONTE** (= target 0.55 da 2.5) |
| `_OVERFOLD_FOLD3BET=0.70` | villain_intel.py:29 (uso L157,203) | OVERFOLDER / OVERFOLD_VS_3BET: fold3bet ≥ 0.70 | papel DOCUMENTADO / **valor SEM FONTE** (= target 0.70 da 2.5) |
| `_STEAL_HIGH=0.45` | villain_intel.py:38 (uso L206) | WIDE_STEAL: steal encolhido ≥ 0.45 | **SEM FONTE** (= target 0.45 da 2.5) |
| `_LOOSE=0.30` | villain_intel.py:28 (uso L119,145,238) | range_width LOOSE: vpip encolhido ≥ 0.30 | papel DOCUMENTADO ("limiares de classificação") / **valor SEM FONTE** |
| `_TIGHT=0.18` | villain_intel.py:28 (uso L121) | range_width TIGHT: vpip encolhido ≤ 0.18 | papel DOCUMENTADO / **valor SEM FONTE** |
| `_AF_AGG=2.5` | villain_intel.py:39 (uso L129) | aggression AGGRESSIVE: AF ≥ 2.5 | **SEM FONTE** (convenção de AF, sem citação) |
| `_AF_PASS=1.0` | villain_intel.py:39 (uso L132,145) | aggression PASSIVE: AF < 1.0; loose-passivo em player_type | **SEM FONTE** |
| `_MIN_POSTFLOP_ACTIONS=20` | villain_intel.py:40 (uso L128,144) | piso de ações pós-flop p/ AF virar EVIDÊNCIA (aggression e player_type, F-6) | papel DOCUMENTADO (L40, L138-143) / **valor SEM FONTE** |
| `lr["shrunk"] >= 0.15` | villain_intel.py:169 | BOT_SUSPECT: limp-reraise encolhido ≥ 0.15 (tell comportamental) | **SEM FONTE** (literal inline, sem comentário de racional) |
| `_EVID_BASE` 0.80/0.40/0.15 | villain_intel.py:24 (uso L48,53) | pesos de confiabilidade por nível de evidência | **SEM FONTE** (pesos heurísticos) |
| `_VALIDITY_FACTOR` 1.0/0.7/0.4 | villain_intel.py:25 (uso L52-53) | fator de recência FRESH/UNKNOWN/STALE na confiabilidade | **SEM FONTE** |
| pesos `0.5/0.3/0.2` | villain_intel.py:53 | composição do score de confiabilidade (base/tight/vol) | **SEM FONTE** |
| extras `afv/4`, `0.6`, `0.5` | villain_intel.py:130,132,134 | confiança extra das tags de agressão | **SEM FONTE** |
| conf `0.6` / `0.4` | villain_intel.py:214,221 | confiança fixa de BIG_SIZING_STRONG / BOT_SUSPECT | **SEM FONTE** |
| `sigs[:10]` | villain_intel.py:258 | corte de top_signals (apresentação) | **SEM FONTE** (corte de exibição, não gate de decisão) |

---

## 2.3 — `villain_stats_engine.py` (`aaa84e5`)

| valor | arquivo:linha | papel (o que decide/gateia) | status de fonte |
|---|---|---|---|
| `_Z=1.96` | villain_stats_engine.py:31 (uso L50-58) | z do IC95 de Wilson | **DERIVADO** (quantil da normal padrão p/ 95%; comentário "IC 95%") |
| `MIN_FREQ_HIP=15` | villain_stats_engine.py:28 (uso L69) | abaixo → freq INSUFICIENTE; acima → HIPOTESE | papel DOCUMENTADO (L27) / **valor SEM FONTE** |
| `MIN_FREQ_EV=50` | villain_stats_engine.py:29 (uso L67,86; e 2.4 L52) | a partir → EVIDÊNCIA; normaliza confiança/volume | papel DOCUMENTADO / **valor SEM FONTE** |
| `PRIOR_K=30.0` | villain_stats_engine.py:30 (uso L63,112) | força do encolhimento; piso de amostra p/ estimar prior do campo (`tot_opp ≥ 30`) | papel DOCUMENTADO (L30) / **valor SEM FONTE** |
| `_DEVIATION=0.10` | villain_stats_engine.py:32 (uso L204) | desvio do prior p/ chamar "tendência sustentada" | papel DOCUMENTADO (L32) / **valor SEM FONTE** |
| `_DEFAULT_PRIORS` (9 valores) | villain_stats_engine.py:35-38 | priors populacionais (vpip 0.24, pfr 0.18, threebet 0.08, fold3bet 0.55, cbet 0.55, foldcbet 0.45, steal 0.35, limp 0.08, limp_reraise 0.02); alimentam shrink/tendência quando o campo é pequeno | papel DOCUMENTADO (L34; substituídos por campo real se `tot_opp ≥ PRIOR_K`) / **valores SEM FONTE** (sem dataset citado) |
| `confidence = min(1, opp/MIN_FREQ_EV)` | villain_stats_engine.py:86 | confiança do stat | DERIVADO de `MIN_FREQ_EV` (sem número novo) |

Nota: as constantes da fórmula de Wilson (`z²/2`, `4·opp²`) são a própria fórmula
(**DERIVADO**), não limiares de corte. O clamp `phat∈[0,1]` (L54) é robustez numérica.

---

## 2.1.1 — `showdown_aggregator.py` (`199e473`)

| valor | arquivo:linha | papel (o que decide/gateia) | status de fonte |
|---|---|---|---|
| `MIN_HIPOTESE=3` | showdown_aggregator.py:27 (uso L50) | abaixo → amostra INSUFICIENTE (não infere tendência) | papel DOCUMENTADO (L25, "conservadores") / **valor SEM FONTE** |
| `MIN_EVIDENCIA=8` | showdown_aggregator.py:28 (uso L48,99; e 2.6 L135) | a partir → tendência com EVIDÊNCIA; base do `proven` | papel DOCUMENTADO / **valor SEM FONTE** |
| `_CONF_SATURATE=12.0` | showdown_aggregator.py:29 (uso L56) | nº de obs onde a confiança satura (→1.0) | papel DOCUMENTADO ("~12") / **valor SEM FONTE** |
| `DOMINANCE=0.60` | showdown_aggregator.py:30 (uso L99) | fração da categoria top p/ marcar contexto como "padrão" (`proven`) | papel DOCUMENTADO (L30) / **valor SEM FONTE** |
| fronteiras `size_bucket` 1.2 / 3.0 / 8.0 / 20.0 | showdown_aggregator.py:66-73 | classe de sizing (min/small/std/big/huge) em múltiplos de BB; `big/huge/allin` alimentam tags da 2.2 | papel DOCUMENTADO (L59-61, proxy em BB, não fração de pote) / **valores SEM FONTE** |

---

## 2.1 — `observer_showdowns.py` (`d82ed06`)

| valor | arquivo:linha | papel | status de fonte |
|---|---|---|---|
| `max_samples=50` | observer_showdowns.py:90 (uso L158-159) | teto de amostras retidas por jogador (buffer circular); limita o que a 2.1.1 vê | **SEM FONTE** — e é parâmetro de RETENÇÃO, não limiar de decisão/gate |

Sem outros limiares de decisão numéricos (demais checagens, p.ex. `len(cards) < 2`, são
estruturais/validação de formato).

---

## 2.6 — `pipeline_validator.py` (`ef5cadb`)

**Nenhum limiar numérico de decisão de produção.** O validador reutiliza
`AGG.MIN_EVIDENCIA` (L135) e os severity labels `_SEV` são categóricos. Os valores em V4
(`shrunk` 0.9/0.8/0.66; `n` 20/180/80; IC `[0.6,0.99]`/`[0.73,0.86]`/`[0.58,0.74]`,
L147-149) são **fixtures de teste** — escolhidos para cercar a robustez 0.65 (propósito
DOCUMENTADO no próprio V4) — não thresholds da linha. Não entram na contagem.

---

## 2.2 — `villain_profile.py` (`aaa84e5`) — módulo adjacente (fora da lista explícita)

| valor | arquivo:linha | papel (o que decide/gateia) | status de fonte |
|---|---|---|---|
| `STALE_DAYS=90` | villain_profile.py:23 (uso L60,76) | validade: `age > 90d` → STALE (rebaixa recência em toda a linha); conta `fresh_n` | papel DOCUMENTADO (docstring L10) / **valor SEM FONTE** |
| conjunto `_STRONG` | villain_profile.py:37-38 (uso L42,111) | corte VALUE_HEAVY vs OVERBLUFFER: pares 99+ e AKs/o,AQs/o,AJs,KQs = mão "forte" | papel DOCUMENTADO (L36) / **composição SEM FONTE** (cutoff categórico; inclusão dos broadways não justificada) |

Nota: `bucket ∈ {big,huge,allin}` (L106) reutiliza as fronteiras do agregador (não é número novo).

---

## Resumo / contagem

| módulo | commit | limiares inventariados | SEM FONTE (valor) |
|---|---|---|---|
| 2.5 counter_hypotheses | `3318f0c` | 12 | 11 (1 DOCUMENTADO: fronteira `rate>0`) |
| 2.4 villain_intel | `7697eb2` | 17 | 17 |
| 2.3 villain_stats_engine | `aaa84e5` | 7 | 5 (1 DERIVADO: `_Z`; 1 derivado de outro: `confidence`) |
| 2.1.1 showdown_aggregator | `199e473` | 5 | 5 |
| 2.1 observer_showdowns | `d82ed06` | 1 | 1 (retenção, não gate) |
| 2.6 pipeline_validator | `ef5cadb` | 0 | 0 (só fixtures de teste) |
| 2.2 villain_profile (adjacente) | `aaa84e5` | 2 | 2 |
| **TOTAL** | — | **44** | **41** |

### Leitura para o Eduardo (fatos, sem proposta)

1. **Nenhum limiar de decisão tem o VALOR rastreável a cálculo/dataset**, exceto `_Z=1.96`
   (DERIVADO) na 2.3. Todos os demais têm, no máximo, o **papel** documentado.
2. A família **detecção × robustez** cruza dois módulos: a 2.4 detecta em
   `0.70/0.55/0.35/0.45` (ponto-estimativa encolhida) e a 2.5 exige robustez em
   `0.65/0.55/0.35/0.45` (limite pessimista do IC). **Só `EXCESSIVE_CBET` diverge**
   (detecção 0.70 ≠ robustez 0.65); nos outros três os dois números COINCIDEM. O F-5
   documenta que esse (des)alinhamento é matéria de decisão do Eduardo (F-4).
3. `90` aparece em três papéis distintos e com o mesmo número: `EXPIRE_DAYS` (2.5),
   `max_age_days` do gate (2.5) e `STALE_DAYS` (2.2). Nenhum deles justifica por que 90.
4. `MIN_FREQ_EV=50` (2.3) reaparece como piso de `min_opportunities=50` em três gates da
   2.5 e como normalizador de volume na 2.4 — mesmo número, sem fonte comum declarada.

<!-- Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> -->
