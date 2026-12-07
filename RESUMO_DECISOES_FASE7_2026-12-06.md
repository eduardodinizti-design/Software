# RESUMO DE DECISÕES — FASE 7 (ESTRATÉGIA-BASE DO HENRIQUE)

**Data:** 6 Dez 2026 · Preparado pela Camille para o Eduardo decidir rápido.
**Fonte única:** `PLANO_FASE7_ESTRATEGIA_BASE_2026-12-05.md` (§9 lista as
decisões; cada item abaixo cita a seção de origem). Contexto das decisões já
registradas: plano de correção v2 (D-C1 a D-C13).
**Como usar:** uma decisão por vez. Onde há recomendação, ela vem com a base
(o plano ou uma decisão já registrada). Onde não há base, está escrito
"sem recomendação — decisão aberta": é tua, sem empurrão.

> **Contexto que alivia a pressa:** a Fase 7 só começa depois do encerramento
> dos P0s (plano Fase 7, §0 e §8, gate 3). Nenhuma destas 11 decisões bloqueia
> o trabalho de hoje (Passos 3–5 do plano de correção). Decidir hoje destrava
> o futuro; não decidir hoje não para nada hoje — para a Fase 7 no ponto
> indicado em cada item.

## Quadro-rápido

| # | Decisão | Recomendação da Camille | Se ficar pendente, trava |
|---|---|---|---|
| D-F7-1 | Qual solver / quais referências | Sem recomendação — decisão aberta | Passo 2 da Fase 7 (e, por tabela, os passos 3–5) |
| D-F7-2 | Parâmetros da metodologia | Sem recomendação — decisão aberta | Passo 2 da Fase 7 |
| D-F7-3 | Composição do benchmark | Sem recomendação — decisão aberta | Passo 6 da Fase 7 (benchmark/validação) |
| D-F7-4 | Cobertura 50/60/80bb | Registrar como lacuna aceita com motivo (fundamentada no plano) | Fechamento das células 50/60/80 no passo 3 |
| D-F7-5 | eduardo como base do reg_life (D-C3) | **Não decidir ainda** — comparar antes (é a posição já registrada na D-C3) | Nada imediato |
| D-F7-6 | Fonte de referência pós-flop | Sem recomendação — decisão aberta | Referência do passo 4 da Fase 7 |
| D-F7-7 | Fonte de referência PKO / bounty | Sem recomendação — decisão aberta | Passo 5 da Fase 7 (junto com a D-F7-11) |
| D-F7-8 | Priorização passos 3 → 4 → 5 | Confirmar a ordem do plano: pré-flop → pós-flop → ICM/PKO | Nada trava; só define onde o esforço vai primeiro |
| D-F7-9 | Quem roda os solves e onde | Seguir o fluxo já estabelecido: Claude executa, Camille verifica, Eduardo aprova | Passo 2 da Fase 7 (proveniência/reprodutibilidade) |
| D-F7-10 | Limiares do que conta como "comprovado" | Sem recomendação — decisão aberta | Passo 6 e a homologação (passo 7) |
| D-F7-11 | **Autorizar o passo 5 (ICM/PKO) como escopo novo** | **Sem recomendação — decisão expressa e separada, tua** | **Passo 5 da Fase 7 e, pela cadeia, a homologação completa** |

---

## ⚠️ DESTAQUE ESPECIAL — D-F7-11 (ICM/PKO)

Esta é a decisão mais sensível da lista, então ela vem primeiro nos detalhes:

- **ICM/PKO NÃO está autorizado hoje.** A Proposta 2 (aperto ICM/PKO do
  núcleo) continua **não autorizada** — e esta decisão **não** é a Proposta 2.
- O que a D-F7-11 pergunta é outra coisa: autorizar o **passo 5 da Fase 7**
  (desenvolvimento de estratégia ICM/PKO: bolha/ITM/mesa final, risk premium,
  bounty) como **escopo novo e próprio**, com especificação própria, quando
  chegar a vez dele (depois dos passos 3 e 4).
- Mesmo autorizando o escopo, **nenhuma implementação começa**: cada item
  continua exigindo especificação revisada pela Camille + tua autorização
  expressa, item a item (gates do §8 do plano).
- Se não decidires hoje: o passo 5 fica congelado. Os passos 1–4 da Fase 7
  podem andar; mas o passo 6 (benchmark) depende dos passos 3, 4 **e 5**, e a
  homologação (passo 7) exige o critério completo do §1.2 — ou seja, sem esta
  decisão a Fase 7 não fecha por inteiro, fecha só até o pós-flop.
- Origem: plano Fase 7, §9 (D-F7-11), §3.3 (limite de escopo do bloco 3) e
  §6 (passo 5).

---

## As decisões, uma a uma

### D-F7-1 — Qual solver / quais referências
- **O que está em jogo:** escolher o software de solver e as soluções que
  serão a "verdade técnica" contra a qual toda a estratégia-base será medida.
  É a decisão que dá autoridade a todas as outras: ranges, benchmark e
  homologação comparam contra essa referência.
- **Opções do plano:** HRC, GTO Wizard, TexasSolver, ou outro (versões a
  definir). Fatos já provados que pesam na escolha: os packs atuais vieram do
  HRC (a re-exportação dos nós truncados a partir do HRC já foi aprovada na
  D-C1); o pack eduardo é **transcrição de prints do GTO Wizard**, não export
  de solver — pelo §7.3 do plano, transcrição pode ser registrada como
  referência *como transcrição*, nunca como se fosse solve.
- **Recomendação:** sem recomendação — decisão aberta. O plano não escolhe o
  solver, e nenhuma decisão registrada escolhe.
- **Se não decidir hoje:** o passo 2 da Fase 7 (registro de referências e
  metodologia) não existe; sem passo 2, os passos 3–5 não têm contra o que
  construir.
- Origem: plano Fase 7, §9 e §4, passo 2.

### D-F7-2 — Parâmetros da metodologia
- **O que está em jogo:** fixar as regras do jogo dos solves: stacks,
  formatos, posições, rake, modelo ICM, limiares de convergência/acurácia,
  limiar de regret e número de iterações. Sem isso, dois solves do mesmo spot
  podem dar respostas diferentes e ninguém consegue auditar qual vale.
- **Opções do plano:** o plano exige que os parâmetros sejam **registrados**
  (solver, versão, parâmetros, premissas, proveniência, data, condições de
  validade), mas não propõe valores — os valores são a decisão.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** trava o passo 2 junto com a D-F7-1; solve sem
  parâmetro registrado não entra no registro de referências (§7.2 do plano).
- Origem: plano Fase 7, §9 e §4, passo 2.

### D-F7-3 — Composição do benchmark
- **O que está em jogo:** definir quais situações formam a bateria permanente
  de testes estratégicos — é o instrumento que vai dizer "a base está boa"
  com números (EV, regret, frequência de ações, erros graves, cobertura,
  consistência), em vez de opinião.
- **Opções do plano:** o plano define as **métricas** (§4, passo 5) e exige
  mãos representativas escolhidas por cobrirem spots e fronteiras, não por
  conveniência (§3.4) — mas quais situações e quantas é decisão tua.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** trava o passo 6 da Fase 7 (benchmark e validação
  independente). Não trava os passos 1–5.
- Origem: plano Fase 7, §9 e §4, passo 5.

### D-F7-4 — Cobertura 50/60/80bb
- **O que está em jogo:** três tamanhos de stack (50, 60 e 80bb) não têm
  nenhum nó nativo em nenhum pack grande — hoje o Henrique joga esses stacks
  sem referência própria. Precisa decidir o destino dessas células da matriz
  de cobertura (lacuna herdada de R-P1-7).
- **Opções do plano:** (1) resolver novos nós (gera estratégia nova, depende
  do solver do passo 2); (2) manter o empréstimo do bucket mais próximo;
  (3) documentar como lacuna.
- **Recomendação (fundamentada no plano):** documentar como **lacuna aceita
  com motivo registrado** até existir referência do passo 2 — o plano proíbe
  preencher lacuna por intuição ("o que não tem referência vira lacuna
  registrada", §4, passo 3; "sem inventar dados", §7.3) e aceita "lacuna
  aceita com motivo" como desfecho válido de uma célula (§4, passo 3). O
  empréstimo sem medição não é validado por nada no plano.
- **Se não decidir hoje:** as células 50/60/80 ficam sem destino no passo 3
  (reconstrução do pré-flop) e o critério de cobertura do §1.2(a) não fecha
  para esses stacks.
- Origem: plano Fase 7, §9, §2.3 e §3.1.

### D-F7-5 — D-C3: eduardo como base do reg_life
- **O que está em jogo:** o pack eduardo (transcrição do GTO Wizard, 24 Nov)
  passaria a ser a base da qual o reg_life é derivado, no lugar do shadow.
  Troca a referência de RFI/blind-war do Henrique.
- **Opções:** substituir a base pelo eduardo, ou manter o reg_life derivado
  do shadow.
- **Recomendação (fundamentada):** **não decidir ainda.** É a posição já
  registrada na própria D-C3 do plano v2: "Não decidir ainda — comparar
  cobertura e proveniência antes. O reg_life segue derivado do shadow, com a
  divergência registrada." A comparação pode sair do inventário do passo 1
  da Fase 7.
- **Se não decidir hoje:** nada trava. O reg_life segue derivado do shadow e
  a divergência segue registrada (pendência P-8 do plano v2: "nada
  imediato").
- Origem: plano Fase 7, §9; plano v2, D-C3 e P-8.

### D-F7-6 — Fonte de referência pós-flop
- **O que está em jogo:** escolher de onde vem a verdade técnica do pós-flop
  (qual solver, quais flops, para SRP, potes 3-bet e potes 4-bet). Hoje os
  arquivos pós-flop são material de treino/shadow sem EV — não sustentam
  decisão ao vivo.
- **Opções do plano:** o plano não nomeia um solver pós-flop; a decisão é
  qual solver + quais flops + quais tipos de pote entram no registro de
  referências.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** o passo 4 da Fase 7 (estratégia pós-flop) fica sem
  referência para construir e medir. Os passos 1–3 não dependem dela.
- Origem: plano Fase 7, §9 e §3.2.

### D-F7-7 — Fonte de referência PKO / bounty
- **O que está em jogo:** definir uma fonte válida para estratégia de bounty
  em PKO. Os arquivos atuais `pko/` são **não aptos para decisão**: o
  `context` contradiz o `summary` no próprio arquivo, descrevem ações que
  não existem nas mãos, faltam 12 de 27 páginas e nenhum declara spot/stack.
- **Opções do plano:** o plano não nomeia uma fonte substituta; exige que uma
  fonte válida seja definida (§3.3 e passo 2 do §4).
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** o passo 5 da Fase 7 fica sem referência de bounty
  — trava junto com a D-F7-11 (as duas são pré-condição do passo 5).
- Origem: plano Fase 7, §9, §3.3 e §6 (passo 5).

### D-F7-8 — Priorização entre os passos 3, 4 e 5
- **O que está em jogo:** confirmar a ordem de esforço da construção:
  pré-flop primeiro, pós-flop depois, ICM/PKO por último — ou trocar a
  prioridade.
- **Opções do plano:** confirmar a ordem proposta, ou definir outra.
- **Recomendação (fundamentada no plano):** confirmar **pré-flop →
  pós-flop → ICM/PKO**. É a ordem que o próprio plano fixa duas vezes
  (§4, passo 3: "pré-flop primeiro, pós-flop depois, ICM/PKO por último";
  §6: o passo 4 depende do passo 3, e o passo 5 depende dos passos 3 e 4) —
  ou seja, a ordem também é dependência técnica, não só preferência.
- **Se não decidir hoje:** nada trava tecnicamente; só fica indefinido onde
  o esforço vai primeiro quando a Fase 7 começar.
- Origem: plano Fase 7, §9, §4 (passo 3) e §6.

### D-F7-9 — Quem roda os solves e onde
- **O que está em jogo:** definir quem executa os solves/re-exportações, em
  que máquina/solver eles rodam, e como os resultados são versionados e
  armazenados. Sem isso, resultado de solve não tem proveniência nem
  reprodutibilidade — foi assim que os packs atuais viraram problema.
- **Opções do plano:** Eduardo roda, ou Claude roda (o plano v2 deixou a
  mesma pergunta aberta na D-C1: "Quem roda a re-exportação
  (Eduardo/Claude)?").
- **Recomendação (fundamentada no fluxo já estabelecido):** Claude executa,
  Camille verifica (por hash e contagens, como na re-exportação da D-C1), e
  Eduardo aprova — é o fluxo de equipe já em uso nos Passos 1 e 2 (Claude
  implementa, Camille verifica, Eduardo aprova cada item). Onde o solver
  roda e o versionamento dos resultados precisam ser nomeados na decisão.
- **Se não decidir hoje:** trava o passo 2 junto com D-F7-1/D-F7-2 — sem
  executor e sem local definidos, não há geração com proveniência.
- Origem: plano Fase 7, §9 e §4, passo 2; plano v2, D-C1.

### D-F7-10 — Limiares do que conta como "comprovado"
- **O que está em jogo:** fixar **antes de medir** os valores de EV, regret,
  cobertura e consistência que contam como "aprovado" na homologação. Se o
  limiar for escolhido depois de ver o resultado, a homologação vira
  julgamento a posteriori — o plano proíbe isso (§4, passo 5: limiares
  pré-registrados).
- **Opções do plano:** o plano exige limiares pré-registrados, mas não propõe
  valores.
- **Recomendação:** sem recomendação — decisão aberta.
- **Se não decidir hoje:** trava o passo 6 e a homologação (passo 7), cujo
  critério de qualidade (§1.2(c)) é "métricas dentro dos limiares
  pré-registrados". Não trava os passos 1–5.
- Origem: plano Fase 7, §9, §1.2(c) e §4, passo 5.

### D-F7-11 — Autorizar o passo 5 (ICM/PKO) como escopo novo
- Ver o **destaque especial** no início deste documento. Em uma linha:
  autorizas o desenvolvimento de estratégia ICM/PKO como escopo próprio da
  Fase 7 (distinto da Proposta 2, que segue não autorizada), ou o passo 5
  não avança?
- **Recomendação:** sem recomendação — decisão aberta, expressa e separada,
  por desenho do próprio plano (§3.3 e §10: aprovar o plano da Fase 7 **não**
  autoriza o passo 5).
- **Se não decidir hoje:** passo 5 congelado; passos 1–4 andam; passo 6 e a
  homologação completa ficam esperando esta decisão (e a D-F7-7).
- Origem: plano Fase 7, §9, §3.3, §6 (passo 5) e §10.

---

## Resumo do resumo — o que mais bloqueia

1. **D-F7-1 + D-F7-2 + D-F7-9** (solver, parâmetros, quem roda): juntas
   travam o **passo 2** da Fase 7 — e sem passo 2 nenhum passo de construção
   (3, 4, 5) tem referência. São o maior gargalo em conjunto.
2. **D-F7-11 + D-F7-7** (autorização ICM/PKO + fonte PKO): travam o **passo
   5** e, pela cadeia de dependências, o fechamento completo da fase
   (passos 6 e 7).
3. **D-F7-3 + D-F7-10** (benchmark e limiares): travam o **passo 6** e a
   homologação, mas só importam quando os passos 3–5 estiverem prontos.
4. **D-F7-6** trava a referência do passo 4; **D-F7-4** trava o destino dos
   stacks 50/60/80 no passo 3.
5. **D-F7-5** não trava nada (recomendação: deixar para depois da
   comparação) e **D-F7-8** tem recomendação direta do plano (confirmar a
   ordem).

Nenhuma destas decisões bloqueia o trabalho atual dos P0s (Passos 3–5 do
plano de correção), que segue o seu próprio fluxo de especificação,
revisão e autorização.
