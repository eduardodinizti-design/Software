# SPEC — ESTRATÉGIA-BASE DA FASE 7, ORGANIZADA POR DECISÃO (D-F7-1…11)

**Data:** 6 Dez 2026 · Documento de trabalho (SÓ DOCS; nenhum `.py` alterado).
**Para:** sessão de decisões do Eduardo.
**Fonte autoritativa:** `RESUMO_DECISOES_FASE7_2026-12-06.md` (neste mesmo
worktree), preparado pela Camille. O resumo, por sua vez, deriva do
`PLANO_FASE7_ESTRATEGIA_BASE_2026-12-05.md` (§9 lista as decisões), que **não
está neste repo** — é citado como fonte externa, nunca transcrito.

> **Fase 7 ≠ F-7 da Fase 2.** Aqui "Fase 7" = estratégia-base do Henrique.
> Não confundir com o `F-7` (differ de `counter_hypotheses`) da Fase 2.

## Como ler esta spec

Cada decisão aparece em um de três estados:

- **PREENCHIDA** — há recomendação fundamentada no RESUMO; entra com a
  recomendação e o fundamento citado, pronta para ratificação.
  São **4**: D-F7-4, D-F7-5, D-F7-8, D-F7-9.
- **SLOT DE DECISÃO** — o RESUMO diz "sem recomendação — decisão aberta";
  entram as opções reais e os trade-offs, sem empurrar escolha.
  São **6**: D-F7-1, D-F7-2, D-F7-3, D-F7-6, D-F7-7, D-F7-10.
- **NÃO AUTORIZADA** — D-F7-11 (ICM/PKO), escopo do passo 5; ver destaque.
  É **1**.

Regra desta spec: **nada inventado.** Nenhum solver, flop, limiar, valor de
stack, métrica ou escolha aparece aqui que já não esteja no RESUMO. Onde o
RESUMO não traz valor, a spec deixa o slot vazio para a decisão.

---

## ⚠️ DESTAQUE — D-F7-11 (ICM/PKO) — NÃO AUTORIZADA

A decisão mais sensível da lista, por isso vem primeiro:

- **ICM/PKO NÃO está autorizado hoje.** A **Proposta 2** (aperto ICM/PKO do
  núcleo) segue **não autorizada** — e a D-F7-11 **não é** a Proposta 2.
- A D-F7-11 pergunta outra coisa: autorizar o **passo 5 da Fase 7**
  (estratégia ICM/PKO — bolha/ITM/mesa final, risk premium, bounty) como
  **escopo novo e próprio**, com especificação própria, quando chegar a vez
  dele (depois dos passos 3 e 4).
- **Mesmo autorizando o escopo, nenhuma implementação começa:** cada item
  continua exigindo especificação revisada pela Camille + autorização
  expressa do Eduardo, item a item (gates do §8 do plano).
- Aprovar o plano da Fase 7 **não** autoriza o passo 5 (§3.3 e §10): a
  autorização é expressa e separada.
- **Status nesta spec:** `NÃO AUTORIZADA`. Fica congelada até decisão
  expressa do Eduardo. Os passos 1–4 andam sem ela; o passo 6 (benchmark) e a
  homologação completa (passo 7) ficam esperando esta decisão **e** a D-F7-7.
- **Dependências:** trava o passo 5 e, pela cadeia, o fechamento completo da
  fase. Sem ela, a Fase 7 fecha só até o pós-flop.
- Origem: plano Fase 7, §9 (D-F7-11), §3.3, §6 (passo 5) e §10.

---

## Mapa de dependências (o que cada decisão trava)

| # | Decisão | Estado | Se ficar pendente, trava |
|---|---------|--------|--------------------------|
| D-F7-1 | Solver / referências | SLOT | Passo 2 (e, por tabela, passos 3–5) |
| D-F7-2 | Parâmetros da metodologia | SLOT | Passo 2 |
| D-F7-3 | Composição do benchmark | SLOT | Passo 6 (benchmark/validação) |
| D-F7-4 | Cobertura 50/60/80bb | PREENCHIDA | Células 50/60/80 no passo 3 |
| D-F7-5 | eduardo como base do reg_life (D-C3) | PREENCHIDA | Nada imediato |
| D-F7-6 | Fonte de referência pós-flop | SLOT | Referência do passo 4 |
| D-F7-7 | Fonte de referência PKO / bounty | SLOT | Passo 5 (junto com D-F7-11) |
| D-F7-8 | Priorização passos 3 → 4 → 5 | PREENCHIDA | Nada trava; define só a ordem do esforço |
| D-F7-9 | Quem roda os solves e onde | PREENCHIDA | Passo 2 (proveniência/reprodutibilidade) |
| D-F7-10 | Limiares do "comprovado" | SLOT | Passo 6 e homologação (passo 7) |
| D-F7-11 | **Autorizar passo 5 (ICM/PKO)** | **NÃO AUTORIZADA** | **Passo 5 e, pela cadeia, a homologação completa** |

**Contexto que alivia a pressa (RESUMO):** a Fase 7 só começa depois do
encerramento dos P0s (plano, §0 e §8, gate 3). Nenhuma das 11 decisões
bloqueia o trabalho de hoje (Passos 3–5 do plano de correção). Decidir hoje
destrava o futuro; não decidir hoje não para nada hoje.

---

## As decisões, uma a uma

### D-F7-1 — Qual solver / quais referências — SLOT DE DECISÃO
- **O que está em jogo:** escolher o software de solver e as soluções que
  serão a "verdade técnica" contra a qual toda a estratégia-base será medida.
  É a decisão que dá autoridade a todas as outras: ranges, benchmark e
  homologação comparam contra essa referência.
- **Opções do plano:** HRC · GTO Wizard · TexasSolver · ou outro (versões a
  definir).
- **Fatos já provados que pesam na escolha:**
  - os packs atuais vieram do **HRC** (a re-exportação dos nós truncados a
    partir do HRC já foi aprovada na D-C1);
  - o pack **eduardo** é **transcrição de prints do GTO Wizard**, não export
    de solver — pelo §7.3, transcrição pode ser registrada como referência
    *como transcrição*, nunca como se fosse solve.
- **Recomendação:** sem recomendação — decisão aberta. O plano não escolhe o
  solver, e nenhuma decisão registrada escolhe.
- **Se não decidir hoje:** o passo 2 (registro de referências e metodologia)
  não existe; sem passo 2, os passos 3–5 não têm contra o que construir.
- Origem: plano Fase 7, §9 e §4, passo 2.
- **Decisão do Eduardo:** _______________________

### D-F7-2 — Parâmetros da metodologia — SLOT DE DECISÃO
- **O que está em jogo:** fixar as regras do jogo dos solves: stacks,
  formatos, posições, rake, modelo ICM, limiares de convergência/acurácia,
  limiar de regret e número de iterações. Sem isso, dois solves do mesmo spot
  podem dar respostas diferentes e ninguém consegue auditar qual vale.
- **Opções do plano:** o plano **exige que os parâmetros sejam registrados**
  (solver, versão, parâmetros, premissas, proveniência, data, condições de
  validade), mas **não propõe valores** — os valores são a decisão.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** trava o passo 2 junto com a D-F7-1; solve sem
  parâmetro registrado não entra no registro de referências (§7.2).
- Origem: plano Fase 7, §9 e §4, passo 2.
- **Decisão do Eduardo:** _______________________

### D-F7-3 — Composição do benchmark — SLOT DE DECISÃO
- **O que está em jogo:** definir quais situações formam a bateria permanente
  de testes estratégicos — o instrumento que dirá "a base está boa" com
  números (EV, regret, frequência de ações, erros graves, cobertura,
  consistência), em vez de opinião.
- **Opções do plano:** o plano define as **métricas** (§4, passo 5) e exige
  mãos representativas escolhidas por cobrirem spots e fronteiras, não por
  conveniência (§3.4) — mas **quais situações e quantas é decisão** do Eduardo.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** trava o passo 6 (benchmark e validação
  independente). Não trava os passos 1–5.
- Origem: plano Fase 7, §9 e §4, passo 5.
- **Decisão do Eduardo:** _______________________

### D-F7-4 — Cobertura 50/60/80bb — PREENCHIDA
- **O que está em jogo:** três tamanhos de stack (50, 60 e 80bb) não têm
  nenhum nó nativo em nenhum pack grande — hoje o Henrique joga esses stacks
  sem referência própria. Precisa decidir o destino dessas células da matriz
  de cobertura (lacuna herdada de R-P1-7).
- **Opções do plano:** (1) resolver novos nós (gera estratégia nova, depende
  do solver do passo 2); (2) manter o empréstimo do bucket mais próximo;
  (3) documentar como lacuna.
- **Recomendação (fundamentada no plano):** **documentar como lacuna aceita
  com motivo registrado** até existir referência do passo 2.
  - Fundamento: o plano **proíbe preencher lacuna por intuição** ("o que não
    tem referência vira lacuna registrada", §4, passo 3; "sem inventar
    dados", §7.3) e **aceita "lacuna aceita com motivo"** como desfecho válido
    de uma célula (§4, passo 3). O empréstimo sem medição não é validado por
    nada no plano.
- **Se não decidir hoje:** as células 50/60/80 ficam sem destino no passo 3
  (reconstrução do pré-flop) e o critério de cobertura do §1.2(a) não fecha
  para esses stacks.
- Origem: plano Fase 7, §9, §2.3 e §3.1.
- **Decisão do Eduardo (ratificar / ajustar):** _______________________

### D-F7-5 — D-C3: eduardo como base do reg_life — PREENCHIDA
- **O que está em jogo:** o pack **eduardo** (transcrição do GTO Wizard,
  24 Nov) passaria a ser a base da qual o reg_life é derivado, no lugar do
  shadow. Troca a referência de RFI/blind-war do Henrique.
- **Opções:** substituir a base pelo eduardo, ou manter o reg_life derivado
  do shadow.
- **Recomendação (fundamentada):** **não decidir ainda — comparar antes.**
  - Fundamento: é a posição já registrada na própria **D-C3** do plano v2:
    "Não decidir ainda — comparar cobertura e proveniência antes. O reg_life
    segue derivado do shadow, com a divergência registrada." A comparação
    pode sair do inventário do passo 1 da Fase 7.
- **Se não decidir hoje:** **nada trava.** O reg_life segue derivado do
  shadow e a divergência segue registrada (pendência P-8 do plano v2: "nada
  imediato").
- Origem: plano Fase 7, §9; plano v2, D-C3 e P-8.
- **Decisão do Eduardo (ratificar adiamento / decidir agora):** _____________

### D-F7-6 — Fonte de referência pós-flop — SLOT DE DECISÃO
- **O que está em jogo:** escolher de onde vem a verdade técnica do pós-flop
  (qual solver, quais flops, para SRP, potes 3-bet e potes 4-bet). Hoje os
  arquivos pós-flop são material de treino/shadow **sem EV** — não sustentam
  decisão ao vivo.
- **Opções do plano:** o plano **não nomeia** um solver pós-flop; a decisão é
  qual solver + quais flops + quais tipos de pote entram no registro de
  referências.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** o passo 4 (estratégia pós-flop) fica sem
  referência para construir e medir. Os passos 1–3 não dependem dela.
- Origem: plano Fase 7, §9 e §3.2.
- **Decisão do Eduardo:** _______________________

### D-F7-7 — Fonte de referência PKO / bounty — SLOT DE DECISÃO
- **O que está em jogo:** definir uma fonte válida para estratégia de bounty
  em PKO. Os arquivos atuais `pko/` são **não aptos para decisão**: o
  `context` contradiz o `summary` no próprio arquivo, descrevem ações que não
  existem nas mãos, faltam 12 de 27 páginas e nenhum declara spot/stack.
- **Opções do plano:** o plano **não nomeia** uma fonte substituta; exige que
  uma fonte válida seja definida (§3.3 e passo 2 do §4).
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** o passo 5 fica sem referência de bounty — trava
  junto com a D-F7-11 (as duas são pré-condição do passo 5).
- Origem: plano Fase 7, §9, §3.3 e §6 (passo 5).
- **Decisão do Eduardo:** _______________________

### D-F7-8 — Priorização entre os passos 3, 4 e 5 — PREENCHIDA
- **O que está em jogo:** confirmar a ordem de esforço da construção:
  pré-flop primeiro, pós-flop depois, ICM/PKO por último — ou trocar a
  prioridade.
- **Opções do plano:** confirmar a ordem proposta, ou definir outra.
- **Recomendação (fundamentada no plano):** confirmar **pré-flop → pós-flop →
  ICM/PKO**.
  - Fundamento: é a ordem que o próprio plano fixa duas vezes (§4, passo 3:
    "pré-flop primeiro, pós-flop depois, ICM/PKO por último"; §6: o passo 4
    depende do passo 3, e o passo 5 depende dos passos 3 e 4) — ou seja, a
    ordem também é **dependência técnica**, não só preferência.
- **Se não decidir hoje:** nada trava tecnicamente; só fica indefinido onde o
  esforço vai primeiro quando a Fase 7 começar.
- Origem: plano Fase 7, §9, §4 (passo 3) e §6.
- **Decisão do Eduardo (ratificar / reordenar):** _______________________

### D-F7-9 — Quem roda os solves e onde — PREENCHIDA
- **O que está em jogo:** definir quem executa os solves/re-exportações, em
  que máquina/solver eles rodam, e como os resultados são versionados e
  armazenados. Sem isso, resultado de solve não tem proveniência nem
  reprodutibilidade — foi assim que os packs atuais viraram problema.
- **Opções do plano:** Eduardo roda, ou Claude roda (o plano v2 deixou a mesma
  pergunta aberta na D-C1: "Quem roda a re-exportação (Eduardo/Claude)?").
- **Recomendação (fundamentada no fluxo já estabelecido):** **Claude executa,
  Camille verifica (por hash e contagens, como na re-exportação da D-C1), e
  Eduardo aprova.**
  - Fundamento: é o fluxo de equipe já em uso nos Passos 1 e 2 (Claude
    implementa, Camille verifica, Eduardo aprova cada item).
  - **A preencher na decisão:** onde o solver roda (máquina) e como os
    resultados são versionados — o RESUMO aponta que esses dois pontos
    precisam ser **nomeados na decisão**; a spec não os inventa.
- **Se não decidir hoje:** trava o passo 2 junto com D-F7-1/D-F7-2 — sem
  executor e sem local definidos, não há geração com proveniência.
- Origem: plano Fase 7, §9 e §4, passo 2; plano v2, D-C1.
- **Decisão do Eduardo (ratificar fluxo + nomear máquina/versionamento):**
  _______________________

### D-F7-10 — Limiares do que conta como "comprovado" — SLOT DE DECISÃO
- **O que está em jogo:** fixar **antes de medir** os valores de EV, regret,
  cobertura e consistência que contam como "aprovado" na homologação. Se o
  limiar for escolhido depois de ver o resultado, a homologação vira
  julgamento a posteriori — o plano proíbe isso (§4, passo 5: limiares
  pré-registrados).
- **Opções do plano:** o plano **exige limiares pré-registrados**, mas **não
  propõe valores**.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** trava o passo 6 e a homologação (passo 7), cujo
  critério de qualidade (§1.2(c)) é "métricas dentro dos limiares
  pré-registrados". Não trava os passos 1–5.
- Origem: plano Fase 7, §9, §1.2(c) e §4, passo 5.
- **Decisão do Eduardo:** _______________________

### D-F7-11 — Autorizar o passo 5 (ICM/PKO) como escopo novo — NÃO AUTORIZADA
- Ver o **destaque especial** no início deste documento. Em uma linha:
  autorizar o desenvolvimento de estratégia ICM/PKO como escopo próprio da
  Fase 7 (distinto da Proposta 2, que segue não autorizada), ou o passo 5 não
  avança.
- **Status:** `NÃO AUTORIZADA` — escopo do passo 5; decisão expressa e
  separada, por desenho do próprio plano (§3.3 e §10: aprovar o plano da
  Fase 7 **não** autoriza o passo 5).
- **Recomendação:** sem recomendação — decisão aberta, expressa e separada.
- **Se não decidir hoje:** passo 5 congelado; passos 1–4 andam; passo 6 e a
  homologação completa ficam esperando esta decisão (e a D-F7-7).
- Origem: plano Fase 7, §9, §3.3, §6 (passo 5) e §10.
- **Decisão expressa do Eduardo (autorizar escopo / manter não autorizado):**
  _______________________

---

## Resumo do resumo — o que mais bloqueia (do RESUMO)

1. **D-F7-1 + D-F7-2 + D-F7-9** (solver, parâmetros, quem roda): juntas
   travam o **passo 2** — e sem passo 2 nenhum passo de construção (3, 4, 5)
   tem referência. Maior gargalo em conjunto.
2. **D-F7-11 + D-F7-7** (autorização ICM/PKO + fonte PKO): travam o **passo 5**
   e, pela cadeia, o fechamento completo da fase (passos 6 e 7).
3. **D-F7-3 + D-F7-10** (benchmark e limiares): travam o **passo 6** e a
   homologação, mas só importam quando os passos 3–5 estiverem prontos.
4. **D-F7-6** trava a referência do passo 4; **D-F7-4** trava o destino dos
   stacks 50/60/80 no passo 3.
5. **D-F7-5** não trava nada (recomendação: deixar para depois da comparação)
   e **D-F7-8** tem recomendação direta do plano (confirmar a ordem).

Nenhuma destas decisões bloqueia o trabalho atual dos P0s (Passos 3–5 do
plano de correção), que segue o seu próprio fluxo de especificação, revisão e
autorização.
