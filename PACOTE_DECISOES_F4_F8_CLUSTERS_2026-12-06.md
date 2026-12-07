# PACOTE DE DECISÕES F-4 + F-8 — agrupamento POR CLUSTER (SÓ DOCS)

Data: 2026-12-06 · Branch: `next/fase2-decisoes-runbook` (base `5c43d7a`) · **SÓ DOCS**

> **Natureza deste documento.** Empacota as decisões pendentes de **F-4** (proveniência dos
> limiares — `TABELA_F4_PROVENIENCIA_LIMIARES_FASE2_2026-12-06.md`, branch
> `next/fase2-f4-proveniencia` @ `a7a4656`) e **F-8** (padrão `BOT_SUSPECT` multi-sinal —
> `PROPOSTA_F8_BOT_SUSPECT_MULTISINAL_2026-12-06.md`, branch `next/fase2-f8-proposta` @
> `a3ae5e3`) em **clusters coerentes**, para o Eduardo decidir **cluster a cluster** em vez
> de limiar a limiar.
>
> **Regra dura.** Nenhum número novo é inventado como decidido. Onde F-4 marcou **SEM FONTE**,
> não há recomendação de VALOR — apenas recomendação de **processo** (o que ratificar, o que
> consolidar). Onde há fonte (F-5 para a família detecção×robustez; F-8 para a arquitetura
> multi-sinal), a recomendação é citada e marcada. Produção byte-idêntica: este `.md` é um
> dos dois arquivos adicionados pelo pacote.

---

## Como ler este pacote

- Cada **cluster** reúne decisões da mesma natureza (o Eduardo decide o cluster como um todo).
- **Decisões que o compõem** — lista objetiva (origem F-4 e/ou F-8, com arquivo:linha de F-4).
- **Recomendação** — só ONDE existe fonte. Caso contrário: *"sem recomendação de valor
  (SEM FONTE); recomendação apenas de processo"*.
- **Trade-off** — o que se ganha/perde em cada direção.
- Marcações: **[DECISÃO]** = falta ratificar (valor ou desenho); **[FONTE: …]** = há racional
  rastreável citado.

**Cobertura.** 44 limiares de F-4 + 10 cortes de F-8 = **10 clusters** + 1 apêndice de itens
que **não** exigem decisão do Eduardo (derivados/retenção/exibição). O corte `limp_reraise
0.15` é o MESMO número no F-4 (2.4, `villain_intel`) e no F-8 (#2) — contado uma vez, no
cluster da arquitetura `BOT_SUSPECT` (C9).

---

## Cluster C1 — Detecção de exploit (ponto) × robustez (IC pessimista): c-bet, fold-c-bet, fold-3bet, steal

**Decisões que o compõem** (10 valores = 5 pares detecção/robustez):

| exploit | detecção (2.4 `villain_intel`) | robustez (2.5 `counter_hypotheses`) | coincide? |
|---|---|---|---|
| EXCESSIVE_CBET | `_CBET_EXCESSIVE=0.70` (:37) | `target=0.65` (:40) | **NÃO** (0.70 ≠ 0.65) |
| CALLS_TOO_MUCH / STATION | `_STATION_FOLDCBET=0.35` (:29) | `target=0.35` (:50) | sim |
| OVERFOLD_VS_CBET | `_OVERFOLD_FOLDCBET=0.55` (:29) | `target=0.55` (:45) | sim |
| OVERFOLD_VS_3BET | `_OVERFOLD_FOLD3BET=0.70` (:29) | `target=0.70` (:55) | sim |
| WIDE_STEAL | `_STEAL_HIGH=0.45` (:38) | `target=0.45` (:60) | sim |

**Recomendação.** **[FONTE: F-5]** O *papel* está amplamente documentado: detecção usa a
**ponto-estimativa encolhida**; robustez usa o **limite pessimista do IC95**; são cortes de
naturezas distintas e **podem divergir legitimamente**. O F-5 registra explicitamente que
*alinhar/justificar os VALORES é decisão do Eduardo (F-4)*. Portanto a única decisão de
*desenho* real aqui é **EXCESSIVE_CBET** (hoje diverge 0.70 vs 0.65) — manter a divergência
(detecção mais sensível que a barra de robustez, coerente com o espírito detecção≠robustez)
ou alinhar. Os cinco VALORES em si são **SEM FONTE** (nenhum dataset/cálculo citado) → sem
recomendação de valor.

**Trade-off.** Subir os cortes de detecção → menos falsos-positivos de exploit, mais vilões
escapam do rótulo. Baixar → mais sensível, mais ruído. Para a divergência do EXCESSIVE_CBET:
mantê-la deixa a detecção "levantar a mão" antes de a robustez confirmar (padrão hipótese→
teste); alinhar simplifica a leitura mas perde esse degrau.

---

## Cluster C2 — Classificação de perfil: largura de range e agressão

**Decisões que o compõem** (4, todas 2.4 `villain_intel`):

- `_LOOSE=0.30` (:28) — vpip encolhido ≥ 0.30 → LOOSE.
- `_TIGHT=0.18` (:28) — vpip encolhido ≤ 0.18 → TIGHT.
- `_AF_AGG=2.5` (:39) — AF ≥ 2.5 → AGGRESSIVE.
- `_AF_PASS=1.0` (:39) — AF < 1.0 → PASSIVE / loose-passivo.

**Recomendação.** *Sem recomendação de valor (SEM FONTE).* F-4: `_AF_AGG`/`_AF_PASS` são
"convenção de AF, sem citação"; `_LOOSE`/`_TIGHT` têm o papel documentado ("limiares de
classificação") mas valor sem fonte. Recomendação de processo: ratificar como **convenção
assumida** (AF 2.5/1.0 são cortes de HUD usuais; vpip 30/18 são faixas usuais loose/tight),
registrando que são convenção e não medição — ou substituir por faixa derivada do campo.

**Trade-off.** Estreitar a faixa TIGHT↔LOOSE → mais vilões caem em BALANCED/REGULAR
(classificação conservadora). Alargar → mais rótulos extremos, mais exploit potencial e mais
risco de rótulo sobre amostra fina.

---

## Cluster C3 — Pisos de amostra e níveis de evidência (inclui os pisos 3/8 do runbook)

**Decisões que o compõem** (9 = 8 de F-4 + 1 de F-8):

- `MIN_FREQ_HIP=15` (2.3 :28) — abaixo → freq INSUFICIENTE; acima → HIPÓTESE.
- `MIN_FREQ_EV=50` (2.3 :29) — a partir → EVIDÊNCIA; normaliza confiança/volume.
- `min_opportunities=50` (2.5 :43,48,53) — piso de **oportunidades** (c-bet/foldcbet) p/ não ser INSUFFICIENT_DATA.
- `min_opportunities=40` (2.5 :58,63) — idem p/ fold3bet/steal (denominador menor).
- `_MIN_POSTFLOP_ACTIONS=20` (2.4 :40) — piso de ações pós-flop p/ AF virar EVIDÊNCIA.
- `MIN_HIPOTESE=3` (2.1.1 :27) — **piso de RESSALVA** do showdown: abaixo → amostra INSUFICIENTE.
- `MIN_EVIDENCIA=8` (2.1.1 :28) — **piso FIRME** do showdown: a partir → tendência com EVIDÊNCIA (base do `proven`).
- `_CONF_SATURATE=12.0` (2.1.1 :29) — nº de obs onde a confiança satura (→1.0).
- **[F-8 #7]** amostra mínima **por eixo** do `BOT_SUSPECT` — reusar `MIN_FREQ_EV` (=50) ou piso próprio por eixo? **[DECISÃO]**

**Recomendação.** *Sem recomendação de valor (SEM FONTE em todos, exceto o papel documentado).*
Recomendação de **processo**, com dois fatos a decidir juntos:
1. **Dois degraus coexistem e medem coisas diferentes** — e isso precisa ficar explícito:
   os pisos **3/8** governam **cenas de SHOWDOWN** (contagem de cartas reveladas, 2.1.1), e
   são os pisos **adotados no runbook** (3 = ressalva, 8 = firme). Os pisos **15/50** governam
   **oportunidades de FREQUÊNCIA de ação** (2.3). Não são o mesmo degrau; o runbook da 1ª
   validação lê o showdown pelo 3/8.
2. **`MIN_FREQ_EV=50` reaparece** como piso de `min_opportunities=50` (2.5), como normalizador
   de volume (2.4) e é candidato a piso por eixo do F-8 (#7) — **mesmo número, sem fonte
   comum declarada**. Decidir se é **uma constante compartilhada única** (um botão) ou pisos
   independentes por contexto (vários botões).

**Trade-off.** Pisos altos (ex.: exigir 8/50) → conclusões mais firmes, porém mais spots caem
em INSUFICIENTE/HIPÓTESE e demoram a "provar". Pisos baixos → conclui mais cedo, com mais
risco de concluir sobre ruído. Unificar `MIN_FREQ_EV` → menos botões, menos flexibilidade;
separar → ajuste fino por contexto, mais superfície de decisão.

---

## Cluster C4 — Janela de recência / expiração (o "90 dias")

**Decisões que o compõem** (4 = 3 de F-4 + 1 de F-8):

- `STALE_DAYS=90` (2.2 `villain_profile` :23) — `age > 90d` → STALE (rebaixa recência em toda a linha).
- `max_age_days=90` (2.5 :43,48,53,58,63) — teto de recência do stat p/ não rebaixar a candidata.
- `EXPIRE_DAYS=90` (2.5 :30) — expira a hipótese por recência.
- **[F-8 #8]** o eixo do `BOT_SUSPECT` precisa ser `FRESH`? qual janela? **[DECISÃO]**

**Recomendação.** *Sem recomendação de valor (SEM FONTE — nenhum dos três justifica por que
90).* Recomendação de processo: **consolidar num único conceito de recência** (um `RECENCY_DAYS`
nomeado, reusado pelos três papéis e pelo eixo do F-8) **ou** ratificar explicitamente cada um
dos 90 como decisão independente. Hoje o número coincide por acaso de escolha, não por fonte
comum.

**Trade-off.** Janela curta → só perfis "quentes" contam; reage rápido a mudança de campo, mas
descarta histórico e aumenta STALE/INSUFICIENTE. Janela longa → mais amostra retida, porém
arrisca decidir sobre comportamento velho. Consolidar num botão só → simplicidade; manter três
→ permite, p.ex., expirar hipótese antes de marcar o perfil como STALE.

---

## Cluster C5 — Encolhimento empírico-Bayes, priors do campo e "extremidade estatística"

**Decisões que o compõem** (4 = 3 de F-4 + 1 de F-8):

- `PRIOR_K=30.0` (2.3 :30) — força do encolhimento; piso de amostra p/ o campo real substituir o prior (`tot_opp ≥ 30`).
- `_DEVIATION=0.10` (2.3 :32) — desvio do prior p/ chamar "tendência sustentada".
- `_DEFAULT_PRIORS` — 9 valores (vpip 0.24, pfr 0.18, threebet 0.08, fold3bet 0.55, cbet 0.55, foldcbet 0.45, steal 0.35, limp 0.08, limp_reraise 0.02) (2.3 :35-38).
- **[F-8 #4]** eixo **E2 — extremidade estatística**: quão fora do prior / qual limite do IC95 um stat precisa estar p/ contar como "extremo-de-bot". **[DECISÃO]**

**Recomendação.** *Sem recomendação de valor (SEM FONTE — "sem dataset citado").* Ponto de
processo: os `_DEFAULT_PRIORS` são **priors populacionais sem dataset de origem** — a decisão
mais importante do cluster é **ratificá-los como "população assumida"** ou **recalibrá-los
sobre o campo real capturado**. O eixo E2 do F-8 **depende** deste cluster: "extremo-de-bot"
é desvio vs esses priors, lido pelo **limite pessimista do IC** (mesmo espírito
detecção≠robustez) — não pode ser decidido antes de os priors estarem ratificados.

**Trade-off.** `PRIOR_K` alto → confia mais no prior, encolhe amostras pequenas com força
(conservador, estável); baixo → o campo real domina cedo (reativo, mais ruído). `_DEVIATION`
baixo → chama tendência fácil; alto → só desvios grandes. Priors mal calibrados contaminam
TODA a linha (encolhimento, tendência e o E2 do bot).

---

## Cluster C6 — Largura do IC como teto de confiabilidade

**Decisões que o compõem** (2, ambas 2.5 `counter_hypotheses`):

- `max_ci_width=0.25` (:43,48,53) — teto de largura do IC95 p/ não rebaixar a CANDIDATE (c-bet/foldcbet).
- `max_ci_width=0.30` (:58,63) — idem p/ contextos de denominador menor (fold3bet/steal).

**Recomendação.** *Sem recomendação de valor (SEM FONTE).* Processo: decidir se os dois tetos
(0.25 vs 0.30) são **intencionalmente distintos por denominador** (fold3bet/steal têm menos
amostra, logo IC naturalmente mais largo → teto mais frouxo) ou se devem convergir. A lógica
"denominador menor ⇒ teto maior" é plausível, mas **não está documentada como fonte**.

**Trade-off.** Teto estreito → só stats muito precisos sustentam a candidata (robusto, porém
rejeita muita coisa por imprecisão); teto largo → admite stats mais ruidosos como
"suficientemente precisos".

---

## Cluster C7 — Determinismo de linha / sizing no showdown (base dos eixos E3 e E4 do bot)

**Decisões que o compõem** (5 = 3 de F-4 + 2 de F-8):

- `DOMINANCE=0.60` (2.1.1 :30) — fração da categoria top p/ marcar contexto como "padrão" (`proven`).
- fronteiras `size_bucket` **1.2 / 3.0 / 8.0 / 20.0** (múltiplos de BB) (2.1.1 :66-73) — classe de sizing (min/small/std/big/huge).
- conjunto `_STRONG` (2.2 `villain_profile` :37-38) — corte VALUE_HEAVY vs OVERBLUFFER (pares 99+, AKs/o, AQs/o, AJs, KQs = mão "forte").
- **[F-8 #5]** eixo **E3 — determinismo**: concentração mínima do holding dominante (`by_line`/`by_sizing`) p/ contar como linha face-up. **[DECISÃO]**
- **[F-8 #6]** eixo **E4 — insensibilidade ao contexto**: dispersão MÁXIMA entre posições/sizings p/ contar como "ignora contexto". **[DECISÃO]**

**Recomendação.** *Sem recomendação de valor (SEM FONTE; composição do `_STRONG` "não
justificada").* Processo: E3 e E4 do F-8 **reusam** estas mesmas views de showdown —
`DOMINANCE` já é o corte de "concentração" existente e é o candidato natural a base do E3.
Decidir se E3 reusa `DOMINANCE=0.60` ou pede corte próprio; e definir a métrica de dispersão
do E4 (não existe hoje — é derivável das views `by_position`/`by_sizing`, mas o CORTE é novo).

**Trade-off.** `DOMINANCE` alto → só ranges muito face-up marcam "padrão" (poucos falsos
determinismos); baixo → marca padrão cedo, arrisca chamar variação normal de "robótico". As
fronteiras de sizing em BB (não fração de pote) são um proxy — mexer nelas reclassifica
big/huge/allin, que alimentam VALUE_HEAVY/OVERBLUFFER e, por tabela, E3.

---

## Cluster C8 — Pesos de confiabilidade e confiança (heurísticos, todos sem fonte)

**Decisões que o compõem** (6 = 5 de F-4 + 1 de F-8):

- `_EVID_BASE` 0.80 / 0.40 / 0.15 (2.4 :24) — pesos de confiabilidade por nível de evidência.
- `_VALIDITY_FACTOR` 1.0 / 0.7 / 0.4 (2.4 :25) — fator de recência FRESH/UNKNOWN/STALE.
- pesos `0.5 / 0.3 / 0.2` (2.4 :53) — composição do score de confiabilidade (base/tight/vol).
- extras `afv/4`, `0.6`, `0.5` (2.4 :130,132,134) — confiança extra das tags de agressão.
- conf `0.6` / `0.4` (2.4 :214,221) — confiança fixa de BIG_SIZING_STRONG / BOT_SUSPECT.
- **[F-8 #9]** piso de **confiança composta** p/ subir de HIPÓTESE a sugestão ASSIGNED. **[DECISÃO]**

**Recomendação.** *Sem recomendação de valor (SEM FONTE — "pesos heurísticos").* Processo:
este é o cluster mais "arbitrário" por natureza (pesos de combinação). O invariante do F-8 é
relevante aqui — **confiança reportada = composição TRANSPARENTE** (mínimo ou lista dos
`_reliability` dos eixos), **nunca** um score global oculto. Recomenda-se ratificar os pesos
**como heurística declarada** e garantir que o piso de confiança composta (#9) seja aplicado
**sobre a composição transparente**, não sobre um agregado novo.

**Trade-off.** Pesos que privilegiam evidência/recência → confiança mais honesta porém mais
baixa (muita coisa fica HIPÓTESE). Piso de confiança composta alto → só sugere `BOT_SUSPECT`
quando muito seguro; baixo → sugere mais, com mais chance de falso-positivo.

---

## Cluster C9 — Arquitetura do `BOT_SUSPECT`: single-sinal → multi-sinal

**Decisões que o compõem** (4 cortes de arquitetura; núcleo da proposta F-8):

- **[F-8 #1]** **N** — nº mínimo de **eixos independentes concordantes** p/ ASSIGNED (vs HIPÓTESE). **[DECISÃO]**
- **[F-8 #2 / F-4]** corte do **`limp_reraise`** hoje **hardcoded `0.15`** (ponto) em `villain_intel` (:169) — F-4 marca "literal inline, sem comentário de racional" (**SEM FONTE**). É o eixo E1. **[DECISÃO]**
- **[F-8 #3]** contagem absoluta de limp-reraise em `bot_exploit`: `LRR_MIN_OPP=3`, `LRR_BOT_PCT=35.0`, `LRR_STRONG_OPP=6`, `LRR_SUGGEST_MADE=2`, `LRR_STRONG_MADE=3`. **[DECISÃO]**
- **[F-8 #10]** papel do `club_is_bot` (E5) — eixo pleno (conta p/ N) ou só desempate/corroborador? **[DECISÃO]**

**Recomendação.** **[FONTE: F-8]** A proposta recomenda, no nível de **desenho** (não de
valor): trocar o gatilho de **sinal único** (`limp_reraise`) por **corroboração entre
FAMÍLIAS independentes** (E1 tell de ação, E2 extremidade estatística → C5, E3 determinismo de
showdown → C7, E4 insensibilidade ao contexto → C7, E5 contexto de clube); abaixo de N →
permanece HIPÓTESE; **veto por contradição** (`contradictions()` rebaixa ASSIGNED→HIPÓTESE);
`club_is_bot` como **corroborador/desempate**, nunca eixo que sozinho assina. Os VALORES (N e
os cortes) permanecem **[DECISÃO]** — a proposta é explícita em não chutar nenhum. **Invariante
mantido:** tag manual continua AUTORIDADE; a detecção automática é SUGESTÃO; nada arma.

**Trade-off.** N alto (ex.: exigir muitos eixos) → quase nunca ASSINA (robusto contra
falso-positivo, mas o rótulo vira raro e lento); N baixo → volta a ser frágil como hoje.
Dar peso pleno ao `club_is_bot` → clube-de-botes arrasta o rótulo (pode ser desejável no
PPPoker, perigoso fora dele); usá-lo só como desempate → mais conservador. Observação: a
homologação de 23/11 indica que limp-reraise é raríssimo em humano, o que já reduz (mas não
elimina) o risco de pendurar peso no E1.

---

## Cluster C10 — Fronteira de confirmação em sombra (F-7) — informativo, NÃO é limiar pendente

**Decisões que o compõem** (1 fronteira já resolvida por desenho + 1 ratificação de nome):

- `rate > 0` (2.5 :175,272) — fronteira de confirmação do F-7: taxa de divergência observada
  **> 0 confirma; 0 rejeita**. F-4: **DOCUMENTADO** — decisão deliberada de **NÃO** ter limiar
  numérico novo; a fronteira 0 é o critério **por desenho**.
- **[DECISÃO — Camille, não Eduardo]** nome/semântica do estado novo
  `UNCONFIRMED_NO_SHADOW_SCENES` (pré-condição OK mas 0 cenas aplicáveis → `rate=None`,
  não-committal), distinto de `UNVERIFIABLE_IN_SHADOW`.

**Recomendação.** **[FONTE: F-7]** Nada a decidir como número: a fronteira `rate>0` é o
critério por desenho (a pré-condição `READY_FOR_SHADOW_TEST` já embute IC pessimista + gates
de evidência/recência). Incluído aqui apenas para fechar a cobertura e sinalizar que a
ratificação pendente é de **nomenclatura de estado** (revisão da Camille na implementação),
não de valor do Eduardo.

**Trade-off.** Não se aplica (critério binário por desenho). A única escolha aberta é colapsar
`UNCONFIRMED_NO_SHADOW_SCENES` em outro estado ou mantê-lo como estado próprio — decisão de
clareza de relatório, sem efeito de EV.

---

## Apêndice — itens de F-4 que NÃO exigem decisão do Eduardo

| item | arquivo:linha | por que não é decisão |
|---|---|---|
| `_Z=1.96` | 2.3 :31 | **DERIVADO** — quantil da normal padrão p/ IC 95%. Não é escolha. |
| `confidence = min(1, opp/MIN_FREQ_EV)` | 2.3 :86 | DERIVADO de `MIN_FREQ_EV` (C3); sem número novo. |
| `max_samples=50` | 2.1 :90 | Parâmetro de **RETENÇÃO** (buffer circular), não gate de decisão. |
| `sigs[:10]` | 2.4 :258 | Corte de **EXIBIÇÃO** (top_signals), não gate de decisão. |

(As constantes da fórmula de Wilson, o clamp `phat∈[0,1]` e os fixtures do validador V4 já
foram excluídos da contagem em F-4 — não são limiares de decisão de produção.)

---

## Resumo / contagem

| cluster | tema | decisões | fonte p/ recomendação |
|---|---|---:|---|
| C1 | Detecção × robustez (cbet/foldcbet/fold3bet/steal) | 10 (5 pares) | F-5 (só o desenho; valores SEM FONTE) |
| C2 | Classificação de perfil (range-width, agressão) | 4 | — (SEM FONTE) |
| C3 | Pisos de amostra / níveis de evidência (inclui 3/8 do runbook) | 9 (8 F-4 + 1 F-8) | papel documentado; valores SEM FONTE |
| C4 | Recência / expiração ("90 dias") | 4 (3 F-4 + 1 F-8) | — (SEM FONTE) |
| C5 | Encolhimento, priors do campo, extremidade (E2) | 4 (3 F-4 + 1 F-8) | — (priors SEM dataset) |
| C6 | Largura do IC como teto | 2 | — (SEM FONTE) |
| C7 | Determinismo de showdown/sizing (E3, E4) | 5 (3 F-4 + 2 F-8) | — (SEM FONTE) |
| C8 | Pesos de confiabilidade/confiança (E9) | 6 (5 F-4 + 1 F-8) | — (heurísticos) |
| C9 | Arquitetura `BOT_SUSPECT` single→multi (E1, N, club) | 4 | F-8 (desenho; valores SEM FONTE) |
| C10 | Fronteira de confirmação F-7 (`rate>0`) | 1 + 1 nome | F-7 (já decidido por desenho) |
| **—** | **Apêndice (não exige decisão)** | **4** | derivado/retenção/exibição |
| **TOTAL** | — | **44 F-4 + 10 F-8** (0.15 compartilhado) | — |

### Leitura para o Eduardo (fatos, sem proposta de valor)

1. **A grande maioria dos clusters é SEM FONTE de VALOR.** Só C1 (via F-5), C9 (via F-8) e
   C10 (via F-7) têm racional de **desenho** documentado — e mesmo nesses, os NÚMEROS seguem
   SEM FONTE. A recomendação, onde não há fonte, é sempre de **processo** (ratificar como
   convenção assumida, consolidar números repetidos, ou recalibrar sobre o campo).
2. **Dois números viajam entre clusters** e merecem decisão única: o **"90 dias"** (C4, três
   papéis) e o **`50 = MIN_FREQ_EV`** (C3, três usos + candidato a piso do bot). Decidir "um
   botão ou vários" nesses dois resolve vários itens de uma vez.
3. **C5 é pré-requisito de C9.** O eixo E2 (extremidade-de-bot) só pode ser calibrado depois
   de os priors do campo (C5) estarem ratificados/recalibrados.
4. **Os pisos 3/8 do runbook saem de C3** (`MIN_HIPOTESE`/`MIN_EVIDENCIA` do agregador de
   showdown) — são o degrau de **cenas de showdown**, distinto do degrau 15/50 de
   **frequência de ação**. A 1ª validação de sombra (doc irmão) lê o showdown por 3/8.

<!-- Co-Authored-By: Claude Opus 4.8 <noreply@anthropic.com> -->
