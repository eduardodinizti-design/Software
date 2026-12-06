# SPEC — Correção Fase 2, Módulo 2.5 (`counter_hypotheses.py`)

- **Data:** 2026-12-06
- **Módulo:** 2.5 — `counter_hypotheses.py` (sombra / offline)
- **Base:** `1f8f96d` (branch `next/fase2-correcao-counter-hypotheses`, worktree `wt-f2-ch`)
- **Escopo:** SÓ DOCS. Produção byte-idêntica; o `.patch` é entregável, **NÃO é aplicado** nesta entrega.
- **Achados cobertos:** F-7 (critério de divergência vazio) + F-5 (papel do alvo `0.65` e seu vínculo com o `0.70` de detecção do 2.4).
- **Invariante:** o módulo é sombra — nunca importa/executa o caminho de decisão (`preflop_advisor`, `postflop_advisor`, `commit_authority`, `decision_contract`); `test_isolamento` garante isso.

---

## 1. Achado F-7 — o critério de "divergência comportamental" é vazio

### 1.1. O defeito, provado no código de `1f8f96d`

- `shadow_compare` (`counter_hypotheses.py:187-189`):
  ```python
  base, cand = hyp["baseline"], hyp["counter_strategy"]
  d = base != cand
  differ += 1 if d else 0
  ```
  `baseline` e `counter_strategy` são atribuídos em `_build` (`:116`) direto de
  `spec["baseline"]` / `spec["candidate"]` — **rótulos-texto FIXOS por vulnerabilidade**
  (ex.: `"desistir/call passivo vs c-bet"` × `"flutuar/check-raise vs c-bet"`). São
  **distintos por construção** para toda entrada de `_VULN_SPEC` e **não variam** por
  cenário, vilão ou observação.
- Consequência: `base != cand` é **tautologia** (sempre `True`) → `differ == applicable`
  sempre que há cenário de contexto compatível.
- `measure` (`:202-203`): `CONFIRMED` sse `applicable >= 1 and differ >= 1`. Como
  `differ` acompanha `applicable`, a confirmação depende apenas de **existir ≥1 cenário
  de contexto compatível** — o gate-IC vira a única barreira real; a "divergência" não
  acrescenta nada.
- `sc["observed"]` (`:192`) é **armazenado mas nunca usado** na decisão `d`, e **nenhum
  chamador o popula** (os cenários nos testes são `{"id":…, "context":…}`).

**Portanto:** hoje "confirmar em sombra" = "o rótulo-texto da candidata difere do da
linha-base" (sempre) **E** "há ≥1 cenário compatível". Não há comparação de ação real.

### 1.2. Desenho DECIDIDO (Camille, 2026-12-06 19:22)

Divergência comportamental = comparar a **ação recomendada** da linha-base × da candidata
sobre os **MESMOS cenários**, **cenário a cenário** (+ faixa de sizing se o módulo a
produzir), agregada numa **taxa de divergência**, reusando as **portas estatísticas
existentes** (IC95 de Wilson + gates de evidência) agora como **pré-condição**. O
**rótulo-texto do `_VULN_SPEC` nunca é o critério**.

O SPEC do desenho deve declarar explicitamente:

1. **O conjunto de cenas.** As cenas sobre as quais baseline e candidata são comparadas,
   com a **linha observada do vilão** por cena (o fato que torna a comparação não-trivial).
2. **O que exatamente se compara.** A ação recomendada da baseline × da candidata **por
   cena** (+ banda de sizing se produzida), não o rótulo-texto.
3. **Como agrega.** `taxa_divergência = (nº de cenas em que as ações diferem) / (nº de
   cenas aplicáveis)`.
4. **O que "confirmar" passa a significar.** Portas estatísticas (IC pessimista cruza o
   alvo + gates de evidência/recência) como **pré-condição** E `taxa_divergência > 0`
   sobre cenas aplicáveis. O ">0 estrito" vem direto do plano de teste (§1.4) e **não
   introduz limiar novo**.

### 1.3. CONDIÇÃO DE PARADA — o desenho decidido **não é implementável** em `1f8f96d` sem decisão

Para a comparação (2) ser não-tautológica, a **ação recomendada precisa VARIAR por cena**.
No código de `1f8f96d` isso não é derivável sem cruzar uma das barreiras proibidas:

- **(b) executar estratégia / tocar decisão.** O módulo guarda **apenas rótulos
  constantes** (`baseline`, `counter_strategy`); não há função `cena → ação`. Produzir uma
  ação que varie por cena exigiria executar uma estratégia contra cada cena — **proibido**
  e **arquiteturalmente bloqueado** (isolamento de sombra, garantido por `test_isolamento`).
- **(c) schema de cenário que não existe e não pode ser adicionado sem decisão.** A
  alternativa a executar estratégia é **armazenar, por cena**, o que baseline/candidata
  FARIAM — ou popular `sc["observed"]` com a linha do vilão e adicionar um **gatilho por
  vulnerabilidade** (ex.: EXCESSIVE_CBET → vilão deu c-bet no flop; OVERFOLD_VS_3BET →
  vilão foldou vs 3-bet) mais a **semântica de casamento** da linha observada. Nada disso
  existe: o argumento `scenarios` de `shadow_compare` não carrega ação por cena, `observed`
  nunca é alimentado, e o corpus (agregador de showdowns) guarda **ações do VILÃO**, não as
  respostas hero baseline/candidata. Definir a forma do schema, sua **fonte de dados** e o
  casamento gatilho↔linha é **decisão de design ainda não tomada** — fora do meu mandato
  (não invento critério/schema).

**Resultado: F-7 PARA na implementação.** O desenho está decidido e aqui documentado; a
**documentação** (este SPEC + o comentário docs-only no `.patch`) está fechada, mas a
**correção de produção não é especificável como diff** sem a decisão de design abaixo.

### 1.4. Plano de teste (LISTADO — não implementado)

Aplicável assim que o gap de §1.3 for decidido:

- **T-F7-1 (divergência ZERO quando candidata = baseline):** cenas em que a ação
  recomendada da candidata coincide com a da baseline ⇒ `taxa_divergência == 0` ⇒ **não
  confirma** (mesmo com gate-IC liberado).
- **T-F7-2 (divergência > 0 quando a candidata muda a ação numa cena):** ao menos uma cena
  aplicável em que a candidata recomenda ação distinta da baseline ⇒ `taxa_divergência > 0`
  ⇒ com gate-IC liberado, **confirma**.
- **T-F7-3 (gate como pré-condição):** gate-IC NÃO liberado ⇒ **não confirma**, qualquer
  que seja a taxa de divergência.
- **T-F7-4 (contexto incompatível):** cena de contexto diferente ⇒ **não aplicável**, não
  entra no denominador da taxa.
- **T-F7-5 (isolamento preservado):** o cálculo não importa/executa o caminho de decisão
  (reusa `assert_shadow_isolated`).

---

## 2. Achado F-5 — papel do alvo `0.65` e seu vínculo com o `0.70` de detecção (2.4)

### 2.1. O achado

`_VULN_SPEC[...]["target"]` (ex.: `EXCESSIVE_CBET.target = 0.65`) e o limiar de **detecção**
de `villain_intel` (2.4) `_CBET_EXCESSIVE = 0.70` são **papéis distintos** e eram lidos como
se fossem o mesmo número desalinhado:

- **`0.70` (2.4, detecção):** ponto-estimativa que **levanta** a vulnerabilidade
  EXCESSIVE_CBET.
- **`0.65` (2.5, robustez):** alvo de **robustez** — o **limite PESSIMISTA do IC95** do stat
  deve cruzá-lo (`_gate`, `counter_hypotheses.py:158-162`) para a hipótese virar acionável.

Ou seja: detecta no ponto `0.70`, exige robustez no IC inferior `0.65`. Dois papéis, não o
mesmo número.

### 2.2. Correção (SÓ DOC — nenhum número muda)

Comentário reconciliador acima de `_VULN_SPEC` (`:28`), explicitando os dois papéis e que
**alinhar os números é F-4 / decisão do Eduardo**, não esta entrega. É o item fechável do
2.5.

### 2.3. Plano de teste (LISTADO)

- **T-F5-1 (documental):** o comentário acima de `_VULN_SPEC` não altera nenhum valor; a
  suíte existente permanece verde (comportamento inalterado). Verificação: `py_compile` +
  suíte do módulo.

---

## 3. Entregáveis e verificação

- `SPEC_FASE2_CORRECAO_COUNTER_HYPOTHESES_2026-12-06.md` (este arquivo).
- `DIFF_FASE2_COUNTER_HYPOTHESES_2026-12-06.patch` — byte-exato vs `1f8f96d`, contendo
  **apenas comentários docs-only**: (a) o comentário F-5 acima de `_VULN_SPEC`; (b) um
  comentário F-7 dentro de `shadow_compare` que registra o desenho decidido e o gap de
  §1.3, apontando para este SPEC. **Zero mudança de comportamento** (ambos são comentários);
  o `.patch` **não é aplicado** — produção byte-idêntica.
- Provas exigidas: `git apply --check` (simples) **e** `git apply --cached --check`, mais
  `py_compile` do estado pós-patch em **cópia temporária** (nunca deixado aplicado).

## 4. Nota de resolução

- **F-5:** FECHADO em documentação (comentário reconciliador; nenhum número alterado). O
  alinhamento numérico permanece como F-4 / decisão do Eduardo.
- **F-7:** desenho DECIDIDO e documentado; **PARA na implementação** — a correção de
  produção não é especificável como diff sem a decisão de design de §1.3. O que falta,
  exatamente:
  1. **Forma do schema de cena** que carregue, por cena, a **linha observada do vilão** (ou
     a ação recomendada por cena de baseline/candidata).
  2. **Fonte de dados** dessa cena (quem popula `sc["observed"]` — corpus de showdowns do
     agregador? outro produtor? — e com qual contrato `shadow_compare` passa a recebê-las).
  3. **Gatilho por vulnerabilidade** + semântica de casamento linha-observada↔gatilho (ex.:
     EXCESSIVE_CBET ↔ "vilão deu c-bet no flop"), definindo quando baseline e candidata
     **coincidem** (sem divergência) versus **divergem**.
  Nenhum desses três pode ser fixado sem decisão de design — por isso é sinalizado para
  Camille/Eduardo e **não inventado** aqui.

---

## 5. D-F7 (Camille, 2026-12-06 17:38) — resolução dos 3 itens e especificabilidade

As três lacunas de §1.3 foram **decididas** (D-F7-1/2/3). Esta seção fixa o desenho sob
essas decisões e declara, por vulnerabilidade, se o diff de produção do F-7 passa a ser
especificável sem cruzar a barreira de sombra, ou se resta **INMENSURÁVEL**. (O diff de
produção do F-7 **não** é produzido aqui — é a ordem complementar, após revisão da Camille.)

### 5.1. As decisões, ancoradas no código de `1f8f96d`

- **D-F7-1 (cena):** cena = saída de `villain_intel.interpret(player, platform)`
  (`villain_intel.py:230`) combinada com a **linha observada** na taxonomia JÁ existente do
  agregador — `showdown_aggregator` expõe `by_line` (chave = string de `observer_showdowns.
  line_of`, ex.: `'preflop:raises->60 | flop:bets 100 | turn:checks'`), `by_sizing` e
  `by_position` (`showdown_aggregator.py:143-145`). **Nenhum schema novo** — reusa buckets
  existentes; `sc["observed"]` passa a ser a vista `by_line`/`by_sizing` da cena.
- **D-F7-2 (fonte):** fonte = **só saídas gravadas do pipeline, offline** (observer →
  agregador → intel). Nada ao vivo, nada executando estratégia. O agregador só vê mãos de
  **showdown** — `observer_showdowns` emite entrada apenas para jogador com cartas
  **reveladas** (`shown`, `observer_showdowns.py:129-133`). Isso respeita o isolamento de
  sombra (nenhum import/execução do caminho de decisão).
- **D-F7-3 (gatilho):** gatilho = **predicado sobre buckets já existentes** (`by_line` /
  `by_sizing` / `by_position`). O que não for expressível por esses buckets é declarado
  **INMENSURÁVEL** (não medido). **Condição de parada** se exigir limiar inexistente — não
  se inventa. (Aqui o critério de confirmação é `taxa_divergência > 0`, estrito, vindo do
  plano de teste §1.4 — **não introduz limiar novo**; logo a condição de parada NÃO
  dispara.)

### 5.2. O mecanismo PASSA a ser especificável (sem cruzar a barreira de sombra)

Sob D-F7-1/2/3 a "ação recomendada por cena" deixa de exigir execução de estratégia: a
candidata só **diverge** da linha-base numa cena quando o **gatilho** (a linha explorada do
vilão) está presente nessa cena — um **fato observado** nos buckets, não uma simulação. Onde
o gatilho é ausente, baseline e candidata **coincidem** (sem divergência). Então:

- **cena** = chave de `by_line` (opcionalmente cruzada com `by_sizing`/`by_position`) com
  contagem de amostras, restrita ao `context` da hipótese;
- **compara-se** presença/ausência do gatilho por cena (predicado sobre os buckets) — nunca
  o rótulo-texto;
- **agrega** `taxa_divergência = cenas_com_gatilho / cenas_aplicáveis`;
- **confirmar** = portas estatísticas (IC pessimista cruza o alvo + gates de evidência/
  recência, §2.1) como **pré-condição** E `taxa_divergência > 0`.

Isso é offline, sobre saídas gravadas, sem schema novo e sem limiar novo → **especificável**.

### 5.3. Matriz de expressibilidade por vulnerabilidade (gatilho sobre buckets de showdown)

| Vulnerabilidade | Gatilho | Expressível em `by_line`/`by_sizing`? | Veredito |
|---|---|---|---|
| **EXCESSIVE_CBET** | vilão (PFR) dá c-bet no flop | SIM — `line_of` carrega `preflop:raises->X \| flop:bets Y` | **ESPECIFICÁVEL** |
| **CALLS_TOO_MUCH** | vilão paga aposta no flop (station) | PARCIAL — `flop:calls X` aparece; "ser vs c-bet" (agressor = oponente) não vem da linha do próprio vilão | **PARCIAL** (declarar limitação) |
| **WIDE_STEAL** | vilão abre/rouba de CO/BTN/SB | PARCIAL — só steals que **foram a showdown**; a FREQUÊNCIA de steal (a maioria vence no pré) não está em showdown | **PARCIAL** (parte INMENSURÁVEL) |
| **OVERFOLD_VS_CBET** | vilão **folda** vs c-bet | NÃO — fold encerra a mão antes do showdown; nunca entra em `by_line` | **INMENSURÁVEL** |
| **OVERFOLD_VS_3BET** | vilão **folda** vs 3-bet | NÃO — idem (fold pré-flop, sem showdown) | **INMENSURÁVEL** |

Observação-raiz: o stat de **detecção** (`foldcbet`, `fold3bet`) é agregado do engine sobre
**todas** as mãos; mas as **cenas de divergência** vêm do agregador de **showdown** — e
folds não produzem showdown. Logo as vulns de fold são detectáveis (levantam hipótese) mas
**não têm cena de divergência observável** nos buckets existentes.

### 5.4. Consequência para "confirmar" nas vulns INMENSURÁVEIS (ponto de decisão da ordem complementar)

Sob o desenho novo, `confirmar = pré-condição E taxa_divergência > 0`. Para uma vuln
INMENSURÁVEL não há cena de divergência observável → `taxa_divergência` é **indefinida** →
**não pode ser CONFIRMADA pela via de divergência em sombra** (hoje ela confirma
vaciamente). O tratamento correto (a **ratificar na ordem complementar**, não decidido aqui):
essas vulns permanecem **hipóteses gateadas pela estatística**, com status explícito do tipo
`UNVERIFIABLE_IN_SHADOW` / `INMENSURÁVEL`, **sem** promoção a CONFIRMED pela divergência.
Isso é uma **mudança de comportamento** (remove a confirmação vazia) — por isso vai no diff
de produção da ordem complementar, com seu próprio plano de teste.

### 5.5. Veredito de especificabilidade (Parte B)

- **Mecanismo do F-7:** **ESPECIFICÁVEL** sob D-F7-1/2/3, sem cruzar a barreira de sombra e
  sem inventar limiar (cena/gatilho sobre buckets existentes; `taxa>0` estrito).
- **Cobertura por vulnerabilidade:** ESPECIFICÁVEL para **EXCESSIVE_CBET**; **PARCIAL** para
  CALLS_TOO_MUCH e WIDE_STEAL (declarar limitação da parte não observável); **INMENSURÁVEL**
  para OVERFOLD_VS_CBET e OVERFOLD_VS_3BET (fold não vai a showdown).
- **Condição de parada:** **NÃO disparou** — nenhum limiar inexistente foi exigido; o
  INMENSURÁVEL é exatamente o desfecho previsto por D-F7-3, declarado, não inventado.
- **Pendente p/ ordem complementar (não decidido aqui):** o status/tratamento de confirmação
  das vulns INMENSURÁVEIS (§5.4) e a semântica exata do predicado de gatilho por cena
  (incl. cruzamento com `by_sizing`) — a ratificar pela Camille antes do diff de produção.
