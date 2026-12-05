# **PLANO MESTRE REVISADO — FASE 2: OPPONENT INTELLIGENCE (v5)** 

**Projeto:** Henrique MTT **Data:** 5 de dezembro de 2026 (v5 — revisão pontual) **Autor:** Camille (revisão independente, crítica e colaborativa) **Natureza:** documento de planejamento e revisão — **somente planejamento e revisão** . Nenhum arquivo de código foi modificado para produzi-lo, nenhuma implementação foi criada, nenhum push, merge ou deploy. A execução é do Claude, somente após aprovação deste plano pelo Eduardo (e, quando indicado, pelo ChatGPT). **Base:** `ARQUITETURA_FASE2_OPPONENT_INTELLIGENCE_2026-12-05.md` (Camille, 5 Dez 2026, 655 linhas) — revisada criticamente aqui, **não** tratada como aprovada; `REVISAO_FINAL_FASE1_2026-12-05.md` (veredito APROVAR COM RESSALVAS @ `aa1d124` ); `REVISAO_ITEM1_CORRIGIDO_2026-12-05.md` ; `PLANO_HIBRIDO_CLAUDE_2026-12-05.md` ; Blueprint Henrique AI 1.0 (módulos 4, 5 e 6; fases 2, 3 e 4). **Repo:** `eduardodinizti-design/Software` (privado), branch `review/p0-fase1` , tip `aa1d124` (verificado nas revisões anteriores via conector GitHub; **neste ambiente o** **`gh` CLI não está autenticado — ver Apêndice C** ). 

## **Changelog — v5 (revisão pontual, 5 Dez 2026)** 

A v4 ( `PLANO_MESTRE_FASE2_REVISADO_2026-12-05_v4.md` , 800 linhas) permanece intacta; esta v5 altera **exclusivamente** os dois pontos abaixo, preservando todo o restante — todas as decisões, gates, etapas e regras já aprovadas. 

|**Correção**||
|---|---|
|**#**<br>**determinada**<br>**pelo Eduardo**|**Seção alterada (exata) e o que mudou**|
|1<br>**§6.1, item 1 —**<br>**alcance das**<br>**etapas**|**§6.1 item 1**— a referência às etapas 2.0–2.5 foi substituída por "durante toda a Fase 2 (etapas 2.0–2.6)",<br>para incluir também a validação da etapa 2.6. Nenhuma outra parte do item foi alterada.|
||**§6.1 item 4**— esclarecido que os fallbacks de perfil neutro (prior) e de<br>`PROFILE_UNAVAILABLE`descrevem|
|**§6.1, item 4 —**|exclusivamente um eventual modo armado futuro, não a Fase 2. Durante a Fase 2, qualquer falha de<br>i|
|2<br>**fallbacks de**<br>**perfil**|perfil ou de sombra afeta somente o processo de sombra e seus logs; a decisão real permanece<br>completamente independente, recebendo exclusivamente a saída-base, sem fallback de perfil e sem<br>`caveat`de perfil. Nenhuma outra seção alterada.|



**Parecer:** §10 — APROVAR COM RESSALVAS (mantido; ver §10). 

## **Changelog — v4 (revisão pontual, 5 Dez 2026)** 

A v3 ( `PLANO_MESTRE_FASE2_REVISADO_2026-12-05_v3.md` , 790 linhas) permanece intacta; esta v4 altera **exclusivamente** o ponto abaixo, preservando todo o restante — inclusive as decisões já corrigidas sobre o híbrido (item 1 NÃO IMPLEMENTAR, preservar a P4 original; itens 2 e 3-A manter, sujeitos à auditoria do diff; item 3-B NÃO AUTORIZADO), os gates e toda a estrutura da v3. 

|**Correção**||
|---|---|
|**#**<br>**determinada**|**Seção alterada (exata) e o que mudou**|
|**pelo Eduardo**||
||**§6.1 item 6**— reescrito para deixar explícito que a integração do perfil ao advisor é uma possibilidade|
|1<br>**Ambiguidade**<br>**residual no §6.1**<br>**(itens 6 e 8)**|arquitetural futura, condicionada a uma fase posterior e a autorização específica do Eduardo. Durante a<br>Fase 2, não haverá implementação nem conexão desse mecanismo ao caminho real de decisão; a única<br>execução com perfil será paralela, isolada e exclusivamente em sombra, conforme o item 8. Os limites<br>do mecanismo (sem novos caminhos contornando gates, sem alterar<br>`_is_premium_cards` /carve-out,|
||sem rótulo como entrada direta de decisão) foram preservados. Nenhuma outra seção alterada.|



**Parecer:** §10 — APROVAR COM RESSALVAS (mantido; ver §10). 

## **Changelog — v3 (revisão pontual, 5 Dez 2026)** 

A v2 ( `PLANO_MESTRE_FASE2_REVISADO_2026-12-05_v2.md` , 740 linhas) permanece intacta; esta v3 altera **somente** os pontos abaixo, preservando todo o restante — inclusive as decisões já corrigidas sobre o híbrido (item 1 NÃO IMPLEMENTAR, preservar a P4 original; itens 2 e 3-A manter, sujeitos à auditoria do diff; item 3-B NÃO AUTORIZADO). Nenhuma reestruturação do plano. 

|**#**<br>**Ajuste**<br>**determinado**<br>**pelo Eduardo**|**Seções alteradas (exatas) e o que mudou em cada uma**|
|---|---|
|1<br>**Sombra isolada**|**§6.1**— novo item 8: durante toda a Fase 2 o perfil só é calculado em caminho paralelo de sombra; a<br>decisão executada recebe exclusivamente a saída-base; nenhum parâmetro de perfil chega ao caminho<br>real do advisor; definição operacional de "caminho paralelo de sombra" (módulo/processo separado, sem<br>estado mutável compartilhado, saída de sombra apenas em logs de sombra, sem importação/chamada<br>pelo caminho real) e como isso é verificado (revisão de código + log de decisão + teste de injeção de erro);<br>relação com o G2 como contraparte preventiva. Nenhuma outra seção alterada por este ajuste.|
|2<br>**Dinheiro real**|**§0**(linha "O que este plano NÃO autoriza"),**§6.1 item 7**e**§8 D13**— os três passam a dizer a mesma coisa:<br>não haverá validação com dinheiro real durante a Fase 2, mesmo mediante autorização operacional;<br>qualquer teste desse tipo exigirá planejamento e autorização em fase posterior. A exceção implícita<br>anterior ("autorização expressa posterior" para validar com dinheiro real; D13 "ou autorizada em caso<br>específico") foi removida; não há exceção. O §6.1 item 7 distingue a proibição (validação como instrumento<br>de teste, na Fase 2) do armado escalonado (§6.2/D8), que é operação posterior ao go/no-go, não<br>validação.|
|3<br>**Evidências por**<br>**gate**|**§5.1**— introdução ajustada ("o pacote é o mesmo em estrutura") e nova subseção**§5.1.1**(regra de<br>aplicabilidade de E1–E6 por natureza da entrega: documental vs. código/dados vs. mista; quais itens são<br>exigidos, quais são N/A com justificativa registrada; E4 e E5 universais; sem enfraquecer as exigências das<br>etapas que tocam código ou dados vivos).**§2**(critérios de aceite da etapa 2.0 — nota de que a 2.0 é<br>documental e seu pacote segue a §5.1.1).**§3.8**(critérios de aceite da Etapa 0 — anotação de ordem e de<br>aplicabilidade por parte).**Apêndice B**— orientação de marcação de N/A com justificativa.|
|4<br>**Sequência da**<br>**Etapa 0**|**§3**— nova subseção**§3.0**(sequência obrigatória numerada: (1) inventariar sem modificar; (2) criar e<br>verificar as cópias do backup; (3) validar o Stable v1 (§3.10); (4) drill controlado (§3.7); (5) somente então as<br>alterações de isolamento Stable/Next, sempre com novo backup prévio).**§3.5**— nota de que o isolamento<br>só é executado no passo 5.**§3.8**— critérios de aceite anotados com a ordem. Preservada a nota de que a<br>2.0, sendo documental, pode correr em paralelo.|



**Parecer reapresentado:** §10 — APROVAR COM RESSALVAS (mesmo veredito da v1 e da v2, reapresentado após os ajustes; ver §10 para a justificativa atualizada). 

## **Changelog — v2 (revisão pontual, 5 Dez 2026)** 

A v1 ( `PLANO_MESTRE_FASE2_REVISADO_2026-12-05.md` , 663 linhas) permanece intacta; esta v2 altera **somente** os pontos abaixo, preservando todo o restante. 

|**#**<br>**Correção**<br>**determinada**<br>**pelo Eduardo**|**O que mudou nesta v2**|
|---|---|
|1<br>**Histórico de**<br>**autorizações**|Premissa P4 (§1.1) reescrita com a decisão vigente; varredura completa do documento corrigindo todas<br>as referências ao estado anterior de autorização (§0, §4.2, §5.1, §5.2, §7 N3, §8 D1, §9, §10, Apêndice C C2,<br>Apêndice D); incluída a nota "Histórico de autorizações" (§1.1) registrando que os toques em opções de<br>02:09 e 02:11 foram substituídos pela decisão mais recente.|
|2<br>**Segurança das**<br>**credenciais**|Nova subseção §3.9: distinção entre configurações operacionais e segredos; inventário de segredos<br>(nomes e finalidades apenas); segredos jamais em documentos versionados, logs, Manifesto ou cópias<br>desprotegidas; backup selado/criptografado com custódia da chave pelo Eduardo; recuperação por<br>entrada segura; rotação após suspeita de exposição; falha fechada se um segredo estiver ausente na<br>restauração. Ajustes consequentes em §3.1, §3.3, §3.7 e no Apêndice A.|
|3<br>**Correção do**<br>**gatilho G2**|G2 reescrito (§3.8): divergência sombra-vs-base é**dado**, não falha — não dispara incidente por si só. O<br>incidente passa a ser a influência indevida do perfil na decisão efetivamente executada ou outra violação<br>comprovada do isolamento da sombra, com detecção definida (comparação de logs de decisão, flags de<br>execução, auditoria de caveats) e resposta correspondente. Consistência ajustada em §3.8 (regra de<br>rollback imediato), §4.3 e §5.2; distinção explícita entre G2 (violação de isolamento) e G5 (divergência<br>como medição).|
|4<br>**Validação do**<br>**Stable v1**|Nova subseção §3.10: como comprovar que o backup corresponde à instalação realmente utilizada na<br>operação (confronto do hash do executável com o binário em uso, inventário com hashes de cada<br>artefato, versões de dependências e ambiente); verificação de que a restauração pode ser executada no<br>ambiente original e das dependências externas necessárias; checklist de validação e critérios de aceite da<br>Etapa 0 para este ponto (incorporados aos critérios de aceite do §3.8).|



**Parecer reapresentado:** §10 — APROVAR COM RESSALVAS (mesmo veredito da v1, reapresentado após as correções; ver §10 para a justificativa atualizada). [v3: ver o changelog da v3 acima e o §10.] 

## **0. Resumo executivo** 

**O que este documento faz:** revisa criticamente a arquitetura da Fase 2 entregue em 5 Dez 2026 (etapas 2.0–2.6), corrige o que estava vago ou errado, e incorpora como **premissa obrigatória e preliminar** o que o pedido original não continha: **backup, versionamento, isolamento e rollback** . A exigência do Eduardo e do ChatGPT é simples e é o eixo deste plano: se a nova versão não for validada, instabilizar, perder desempenho ou apresentar problema operacional, o Henrique volta integralmente à última versão estável, sem perder dados e sem comprometer a operação. 

**A descoberta mais importante desta revisão não é da Fase 2 — é da Fase 1, e ela muda o ponto de partida:** hoje existem **duas** candidatas a "versão estável", e nenhuma das duas é, sozinha, a definição completa (§1.2): 

- O **binário em operação** ( `dist/Henrique` , congelado em 28 Nov 2026) — é o que realmente joga, mas foi construído **antes** do P0 e da Proposta 4, e seu commit-fonte não está identificado nos documentos da Fase 1. 

- O **código aprovado** ( `aa1d124` , APROVAR COM RESSALVAS) — é o que as revisões certificaram, mas **nunca foi executado ao vivo** (P0.5 é lab-only; a suíte da Fase 1 rodou na working tree do autor, não num checkout limpo). 

Consequência direta: **não existe hoje um "Henrique Stable" definido e reproduzível.** A Etapa 0 deste plano (§3) existe para criá-lo — e nenhuma etapa da Fase 2 que toque o sistema vivo começa antes de ele existir. Um rollback só é real se o alvo do rollback for identificado, copiado, hasheado e restaurável por teste. Sem isso, "rollback" é uma promessa, não um procedimento. 

**O que muda em relação à arquitetura original (resumo das correções):** 

|**Área**|**Arquitetura original**|**Plano revisado**|
|---|---|---|
|Ponto de partida|Parte de<br>`aa1d124`como se<br>fosse o sistema vivo|Distingue binário vivo (28 Nov) de código aprovado (<br>`aa1d124` ); Etapa 0<br>reconcilia os dois antes de qualquer trabalho vivo|
|Backup/rollback|Ausente|Etapa 0 completa (§3): manifesto com hashes, backup de dados,<br>isolamento Stable/Next, rollback com drill real, gatilhos objetivos|
|Base de código da<br>Fase 2|Não definida (o documento é<br>anterior ao híbrido)|Recomendação: partir de<br>`aa1d124` ; o híbrido (itens 2 e 3-A) aterrissa<br>separadamente, após revisão de diff + regressão — decisão D1 do<br>Eduardo (§8)|
|Migração do<br>`exploit_db`legado|"Migração/validação para o<br>Store" (vago)|**Proibida a mistura**: taxas legadas sem (k, n) não entram em<br>`player_stats` ; vivem em tabela de referência separada, com força de<br>prior reduzida ou zero (§2, etapa 2.2)|
|Prior populacional v1|Dentro da 2.3, sem<br>delimitação|Prior v1 é um**bootstrap mínimo**; a inteligência populacional<br>completa é a Fase 3 do blueprint — a fronteira é explicitada (§2, etapa<br>2.3)|
|Critério de cobertura<br>(2.1)|≥95% "em sessão de teste<br>controlada"|Exige método de ground truth definido antes da medição — sem ele, o<br>número é inmedível (§2, etapa 2.1)|
|Revisão de termos das<br>plataformas|Risco listado (R9), sem entrega|Entrega obrigatória da 2.0: sem ela, a captura (2.1) não começa (§2,<br>etapa 2.0)|
|Go/no-go (2.6)|Critérios descritos, sem pré-<br>registro|Limiares**pré-registrados antes**de examinar os dados de sombra;<br>exposição mínima de sombra; arming escalonado (canário), não big<br>bang (§2, etapa 2.6; §6)|
|Evidências|Menção a checkout limpo no<br>quadro de riscos|Exigência de gate: toda evidência de teste vem de**checkout limpo do**<br>**commit versionado**(§5)|
|Governança|Não definida|Papéis, workflow em 4 passos, gates de duas assinaturas, nenhuma<br>etapa auto-avança (§4, §5)|



**Veredito proposto (justificativa completa no §10): APROVAR COM RESSALVAS.** O plano revisado é completo, honesto sobre o que não sabe, e as ressalvas são condições de execução — não defeitos do plano. A principal delas: a Etapa 0 precisa provar que o Stable é reconstruível; se não for, o plano deve ser emendado (rollback apenas por cópia de binário) e re-aprovado antes de a Fase 2 avançar para o trabalho vivo. **O que este plano NÃO autoriza:** escrever código, modificar o sistema vivo, fazer push, merge ou deploy, ligar qualquer ajuste de perfil em modo armado, ou validar com dinheiro real. Cada um desses atos exige autorização expressa posterior, no seu próprio gate — 

**exceto a validação com dinheiro real, que não é autorizada nesta fase por nenhuma autorização, nem operacional** : qualquer teste com dinheiro real exigirá planejamento e autorização em fase posterior (ver §6.1 item 7 e D13). 

## **1. Premissas e definições** 

### **1.1 Premissas que este plano assume (e o que acontece se uma falhar)** 

|**#**|**Premissa**|**Fonte**|**Se falhar**|
|---|---|---|---|
|P1|O código aprovado da Fase 1 é<br>`aa1d124`(APROVAR<br>COM RESSALVAS); o diff aprovado é<br>`69cecef` →HEAD; o<br>conteúdo acumulado da branch vs<br>`main` **não**está<br>aprovado|`REVISAO_FINAL_FASE1_2026-12-05.md`|A base da Fase 2<br>muda; re-planejar a<br>partir do commit que<br>for aprovado|
||||Se o binário vivo for<br>|
|P2|O binário em operação é<br>`dist/Henrique`de 28 Nov<br>2026, anterior ao P0 e à Proposta 4|Auditoria da Fase 1 (§8.4, risco 8)|outro, refazer o<br>inventário da Etapa 0<br>antes de qualquer<br>decisão|
||||O backup da Etapa 0 é<br>incompleto até|
||Ranges<br>`nvt-ranges-*.json`não são versionados e||capturá-los com hash;|
|P3|vivem em<br>`C:\Meus Projetos\Aplicativos\` ; são a<br>fonte de verdade da estratégia|Revisões da Fase 1|nenhum teste que<br>dependa deles é<br>reproduzível fora da<br>máquina do autor|
||**Decisão vigente (5 Dez 2026, 09:01 -03): item 1 (spot-**<br>**gating) NÃO IMPLEMENTAR**— preservar a proteção<br>P4 original;**itens 2 e 3-A: manter, sujeitos à auditoria**<br>**do diff**, implementados localmente pelo Claude e**não**|Decisão do Eduardo de 5 Dez 2026<br>(09:01 -03), que substitui os toques em|A base da Fase 2<br>(decisão D1, §8)|
|P4|versionados, revisados em diff ou pushados;**item 3-B:**<br>**NÃO AUTORIZADO**. O híbrido sobre<br>`88af749`<br>continua valendo como base/núcleo, mas a<br>aterrissagem do híbrido cobre**somente os itens 2 e 3-**<br>**A**. Ver a nota "Histórico de autorizações" abaixo.|opções anteriores;<br>`REVISAO_ITEM1_CORRIGIDO_2026-12-`<br>`05.md`|precisa ser re-decidida<br>se esta premissa<br>mudar|
||||Qualquer regressão<br>nova deve ser|
|P5|5 falhas pré-existentes (anticolisão + bounty) seguem<br>vermelhas, em ticket separado (commit<br>`957af5a` )|`REVISAO_FINAL_FASE1_2026-12-05.md`|distinguida delas; o<br>baseline de "verde" da<br>Fase 2 é 3570 passed /<br>5 failed, não 0 failed|
||||A Fase 2 não pode|
|P6|8 dos 9 riscos §8.4 da primeira auditoria seguem<br>abertos (item 6 fechado, item 4 parcial)|`REVISAO_FINAL_FASE1_2026-12-05.md`<br>§10|depender de nenhum<br>desses riscos estar<br>resolvido; o §7 deste<br>plano os carrega|
||A suíte da Fase 1 rodou na working tree do autor (com||Toda evidência da Fase<br>2 deve vir de checkout|
|P7|backlog não commitado), não num checkout limpo do<br>commit|`REVISAO_FINAL_FASE1_2026-12-05.md`<br>§9|limpo, ou declarar<br>explicitamente quando<br>não for o caso (§5)|



**Nota — Histórico de autorizações (correção da v2; trilha de auditoria).** A v1 deste plano registrava, na premissa P4 e nas referências correspondentes, que os itens 1 (gating, opção b), 2, 3-A e 3-B do híbrido haviam sido aprovados em 5 Dez 2026. Esse registro refletia os toques em opções daquele dia às 02:09 ("Aprovar 1, 2, 3-A e 3-B") e às 02:11 ("Implementar o gating (b)"). Em 5 Dez 2026, às 09:01 -03, o Eduardo comunicou a decisão mais recente, que **substitui** esses toques: **item 1 (spot-gating): NÃO IMPLEMENTAR, preservar a proteção P4 original; item 2: manter, sujeito à auditoria do diff; item 3-A: manter, sujeito à auditoria do diff; item 3-B: NÃO AUTORIZADO.** A v2 corrige todas as referências ao estado anterior (varredura completa do documento — ver changelog) e adota a decisão de 09:01 como a única vigente. O híbrido sobre `88af749` continua valendo como base/núcleo; o que muda é o escopo da aterrissagem: somente os itens 2 e 3-A. **Nenhuma implementação ou alteração sem autorização deve ser registrada como** 

**aprovada neste plano** — e qualquer decisão futura que altere este quadro deve ser registrada aqui, com data e contexto, sem apagar o histórico anterior. 

### **1.2 Definição de "Henrique Stable" — o ponto que o plano original não tinha** 

#### **Definição proposta (a ser confirmada pelo Eduardo — decisão D1):** 

**Henrique Stable** é o estado exato e reproduzível do sistema em operação, identificado por um **Manifesto de Backup** (Apêndice A) que lista, com hash SHA-256, cada artefato que compõe a versão: executável, código-fonte, dependências, configurações, ranges, packs e dados. Um estado só é "Stable" quando o manifesto existe, verifica (re-hash confere) e já passou por um **teste real de restauração** (§3.7). 

**O problema concreto que esta definição resolve:** hoje há dois estados, e nenhum deles satisfaz a definição sozinho. 

|**Estado**|**O que é**|**Status**|**O que falta para ser Stable**|
|---|---|---|---|
||||Commit-fonte**não identificado**nos documentos da Fase|
|**Binário vivo**|`dist/Henrique`em|É o que realmente executa|1; procedimento de rebuild**não documentado**;<br>i|
|**(28 Nov 2026)**|operação|decisões com dinheiro real|ranges/packs/configs em uso**não inventariados com**<br>**hash**|
|**Código**|Branch<br>`review/p0-`|Certificado por revisão|**Nunca executado ao vivo**; binário correspondente**não**|
|**aprovado**|<br><br>`fase1`ti<br>`aa1d124`|independente (APROVAR|**existe**(rebuild pendente); validação viva do P0.5|
|**(**<br>**`aa1d124` )**|, p<br>|COM RESSALVAS)|pendente de autorização|



#### **Recomendação deste plano (para decisão do Eduardo):** 

1. **Congelar o binário de 28 Nov como Stable v1 (rollback imediato).** Ele é o único estado cuja operação é um fato observado. A Etapa 0 o inventaria, copia e hashea — e o rollback, até segunda ordem, volta **para ele** . 

2. **Não promover** **`aa1d124` a Stable por decreto.** A promoção de `aa1d124` a Stable v2 exige: rebuild a partir de checkout limpo, suíte completa com os packs a partir desse checkout, e validação em sombra do binário reconstruído. Cada um desses passos é um gate próprio (§3.7, §9), e o deploy é autorização separada do Eduardo — **este plano não autoriza o deploy** . 

3. **Enquanto Stable v2 não existir, todo rollback volta ao binário de 28 Nov.** Isso deve estar escrito no procedimento, não implícito: o operador precisa saber para onde o botão de rollback leva. 

**Consequência para a Fase 2:** o trabalho de código da Fase 2 parte de `aa1d124` como base de branch (§9), mas o sistema vivo continua sendo o binário de 28 Nov até a decisão de deploy. A sombra da etapa 2.5 roda contra o binário que estiver operacional na ocasião — e o plano exige que o relatório de sombra declare explicitamente **qual binário** foi usado (hash do manifesto), para que o resultado não seja atribuído ao estado errado. 

### **1.3 Definições operacionais usadas neste plano** 

|**Termo**|**Significado neste plano**|
|---|---|
|**Stable**|O estado definido em §1.2, identificado por manifesto verificado e com restore testado|
|**Next**|O estado em desenvolvimento (código, binário, dados e configs da Fase 2), isolado do Stable (§3.5)|
|**Rollback**|O procedimento documentado e testado de retorno do sistema vivo ao Stable (§3.7) — inclui código, executável,<br>configurações**e**dados|
|**Checkout**<br>**limpo**|Clone ou<br>`git worktree`novo do commit exato, sem arquivos não commitados, sem backlog local; é a única<br>fonte aceita de evidência de teste (§5)|
|**Sombra**<br>**(shadow)**|Modo em que o sistema computa a decisão com o novo componente**e**a decisão base, registra cobertura e<br>divergência, e**não altera**a decisão executada|
|**Armado**<br>**(armed)**|Modo em que o novo componente influencia decisões reais; só existe após go/no-go do Eduardo (§6, §2 etapa<br>2.6)|
|**Gate de etapa**|Ponto de controle com pacote de evidências (§5); nenhuma etapa avança sem ele|
|**Evidência**|Artefato verificável (commit versionado, saída de teste de checkout limpo, log, hash); declaração do autor sem<br>artefato**não**é evidência|



## **2. Revisão crítica das etapas 2.0–2.6 da arquitetura original** 

**Método desta revisão:** cada etapa foi confrontada com (a) o código e as evidências citados na arquitetura original, (b) as revisões da Fase 1, (c) o blueprint (fases 2, 3 e 4; módulos 4, 5 e 6) e (d) as decisões do híbrido de 5 Dez 2026. O parecer por etapa usa três valores: **MANTER** (a etapa está correta como especificada), **AJUSTAR** (a direção está certa, mas há lacunas que precisam ser fechadas antes ou durante a implementação) e **REESCREVER** (a etapa, como especificada, não pode ser executada). Nenhuma etapa recebeu REESCREVER — a arquitetura está fundamentalmente correta; os problemas são de completude, mensurabilidade e sequenciamento, não de direção. 

#### **Síntese dos pareceres:** 

|**Etapa**|**Parecer**|**Motivo em uma frase**|
|---|---|---|
|2.0 Fundamentos e<br>contratos|**AJUSTAR**|Falta a revisão de termos por plataforma como entrega, falta a declaração de escopo<br>(quais plataformas primeiro) e falta a regra de consequência quando a proveniência<br>do<br>`exploit_db`é desconhecida|
|2.1 Captura e registro|**AJUSTAR**|O critério de cobertura (≥95%) é inmedível sem um método de ground truth<br>definido; faltam cobertura de atribuição de identidade e limiar de precisão do OCR|
|2.2 Identidade e<br>armazenamento|**AJUSTAR**|A "migração do legado para o Store" está vaga e, lida literalmente, lavaria taxas sem<br>denominador para dentro do novo banco; faltam amostra rotulada para medir o<br>casamento por nick e regra de fusão de identidades|
|2.3 Motor estatístico e<br>priors|**AJUSTAR**|O prior v1 precisa ser delimitado como bootstrap mínimo (a inteligência<br>populacional completa é a Fase 3); o intervalo de Wilson precisa usar o n efetivo sob<br>decaimento; faltam teste de decaimento e validação do prior|
|2.4 Perfis e<br>classificação|**MANTER com**<br>**ajustes**<br>**menores**|Correta; faltam a especificação de rótulos (limiares) como entrega pré-<br>implementação e uma regra de desatualização (staleness)|
|2.5 Integração em<br>sombra|**AJUSTAR**|Falta exigir isolamento de falhas e limite de tempo do cálculo de sombra, e a<br>decomposição da divergência por estatística como critério de aceite|
|2.6 Validação e go/no-<br>go|**AJUSTAR**|Falta o pré-registro dos limiares de go/no-go antes de examinar os dados, a<br>exposição mínima de sombra e o plano de arming escalonado (canário)|



### **2.0 — Fundamentos e contratos —** AJUSTAR 

**O que está certo:** a etapa existe (a arquitetura original já a criou como divergência justificada do pedido inicial) e seu conteúdo — inventário de fontes, esquema de evento v1, baseline de latência, contratos de camada e kill-switches, decisão de armazenamento, auditoria de proveniência — é o trabalho mais barato e o que mais evita retrabalho. Nada disso é retirado. 

#### **Lacunas e correções:** 

1. **Revisão de termos por plataforma não é entrega da 2.0 — e precisa ser.** O risco R9 (regras das plataformas) é classificado como severidade alta no §9 da arquitetura, mas o critério de aceite da 2.0 (§8) não inclui nenhuma entrega sobre termos. A captura (2.1) não pode começar sem saber o que é legitimamente observável em cada plataforma. **Correção:** a 2.0 entrega um **parecer de termos por plataforma** (Suprema, PPPoker, X-Poker, KKPoker): o que pode ser observado, o que pode ser armazenado, o que é proibido. Se uma plataforma proibir o banco de oponentes ou a observação automatizada, a captura nela é desligada por configuração — e essa decisão é do Eduardo (decisão D6, §8), não do implementador. Sem o parecer, a 2.1 não abre. 

2. **Escopo não declarado: quais plataformas e clubes primeiro.** A arquitetura trata as quatro plataformas como um conjunto, mas a captura, a identidade e os priors são por plataforma/clube. Tentar cobrir as quatro de uma vez na 2.1 é o mesmo erro de fatiar cedo. **Correção:** a 2.0 entrega uma **declaração de escopo** — plataforma piloto (recomendação: Suprema, por ser a que está em operação) e critério para adicionar as demais. O escopo é aprovado pelo Eduardo no gate da 2.0. 

3. **Regra de consequência para proveniência desconhecida.** A arquitetura admite que a auditoria do `exploit_db` pode terminar em "desconhecido, declarado" — mas não diz o que acontece nesse caso. Uma auditoria que termina em "desconhecido" sem consequência é um ritual, não um controle. **Correção:** se a proveniência não for estabelecida (período, plataforma, método de construção), o legado **não** é usado como prior nem migrado como estatística (§2, etapa 2.2). A auditoria deve terminar com uma das três classificações: **aprovado como fonte** (com as limitações registradas), **referência apenas** (consultável, sem influência em decisão) ou **quarentena** (não usado até validação). A classificação é proposta pelo Claude, verificada pela Camille e aprovada pelo Eduardo. 

4. **Baseline de latência sem contexto de medição.** A arquitetura exige o baseline (p50/p95/p99 do tick), mas não diz **onde** ele é medido. O tick de decisão roda na máquina do autor (Windows, com OCR e protobuf); medir o baseline no laboratório Linux ou numa máquina sem a carga viva produz um número que não representa a produção. **Correção:** o baseline é medido **na máquina de operação, sob carga viva** , com o procedimento de medição registrado (o que foi medido, por quanto tempo, em quantas mãos). O mesmo vale para o baseline do loop de captura (frames/s, atraso de observação) — a 2.0 mede os dois. 

5. **Política de versionamento de esquema ausente.** O esquema de evento v1 é uma entrega, mas não há regra para o v2 (compatibilidade retroativa, migração, suporte a versões antigas pelo profiler). **Correção:** a 2.0 entrega a política: o profiler declara 

as versões de esquema que suporta; eventos de versão nova não quebram a leitura de eventos antigos; qualquer mudança de esquema é versionada e registrada no manifesto (§3). 

6. **Retenção e exclusão de dados.** O risco R12 propõe retenção (eventos brutos 90 dias), mas não há procedimento de exclusão — nem para dados com identidade errada (um perfil atribuído ao jogador errado precisa ser apagável sem contaminar os agregados). **Correção:** a 2.0 entrega a **política de retenção e exclusão** : prazo, procedimento de exclusão por jogador (com recálculo dos agregados afetados, ou marcação de invalidez), e registro da exclusão em log de auditoria. O prazo de 90 dias é uma proposta a confirmar pelo Eduardo (decisão D11, §8). 

**Critérios de aceite revisados (2.0):** inventário de fontes documentado (formato, cobertura, período, proveniência, lacunas); esquema de evento v1 versionado **+ política de versionamento de esquema** ; baseline de latência registrado **com o procedimento e o ambiente de medição** (máquina de operação, carga viva); decisão de armazenamento registrada; auditoria de proveniência do `exploit_db` entregue **com classificação (aprovado / referência / quarentena)** ; **parecer de termos por plataforma** ; **declaração de escopo** (plataforma piloto e critério de expansão); **política de retenção e exclusão** . Sem qualquer um deles, a 2.0 não está pronta — e a 2.1 não abre. 

**Pacote de evidências da 2.0 (etapa documental — §5.1.1):** E1 é exigido como documentos versionados (commit SHA dos documentos); E4 e E5 são exigidos; **E2 e E3 são N/A com justificativa registrada** ("etapa documental, sem software executável — não há saída de teste nem regressão a apresentar"); E6 é N/A (a 2.0 não toca artefato do Stable nem cria artefato de dados/código). A verificação principal é a revisão da Camille (E4) sobre os artefatos listados acima, com as citações confrontadas com as fontes. 

### **2.1 — Captura e registro —** AJUSTAR 

**O que está certo:** observador por mesa (não por hero), eventos por ator, campo `hero_in_hand` de primeira classe, marca de completude, quarentena de corrompidos, métrica de cobertura. A direção é a correta e a mais importante da Fase 2 — o log de eventos com oportunidades é o ativo que a arquitetura corretamente identifica como a entrega de maior valor. 

#### **Lacunas e correções:** 

1. **O critério de cobertura é inmedível como está.** " ≥ 95% das mãos da mesa observadas com `completeness=complete` em sessão de teste controlada" pressupõe que se saiba quantas mãos a mesa de fato jogou. Sem uma fonte independente de ground truth (histórico de mãos da plataforma, contagem manual, ou registro do próprio torneio), o denominador não existe — e 95% de um denominador desconhecido não é um critério, é um desejo. **Correção:** a 2.1 só é aceita quando o **método de ground truth** estiver definido e executado (ex.: sessão controlada com o histórico oficial da plataforma como referência, ou dupla contagem manual em amostra). O relatório de cobertura deve declarar a fonte de ground truth e seu próprio erro estimado. Se não houver ground truth disponível para a plataforma piloto, o critério é rebaixado explicitamente para "cobertura relativa ao observador" e registrado como limitação — não como 95%. 

2. **Cobertura de mãos não é cobertura de atribuição.** Observar 95% das mãos não significa atribuir 95% das ações a identidades resolvidas. Uma ação observada mas não atribuída (nick não resolvido, OCR falhou no nameplate) não gera estatística. **Correção:** a 2.1 mede e reporta **duas** coberturas: cobertura de mãos e **cobertura de atribuição** (fração das ações com `player_id` resolvido por ID numérico vs. por nick vs. não resolvido). O critério de aceite inclui um piso para a atribuição por ID (valor a definir na especificação da 2.1 e aprovado no gate — sem piso, a 2.2 herda um problema invisível). 

3. **Sem limiar para a precisão do OCR.** A captura depende de OCR (nameplates, stacks) e o documento menciona erros, mas não fixa nenhum limiar. **Correção:** a 2.1 mede a taxa de erro do OCR em amostra rotulada (nameplate e stack) e a registra; se a taxa de erro de nameplate exceder o limiar definido na especificação (proposta: 5% — a confirmar no gate), a captura é marcada como não confiável para identidade e a 2.2 não pode usar nick como dica sem escore reforçado. 

4. **Impacto da captura no loop vivo não é medido.** "A captura nunca bloqueia a decisão" é uma regra de projeto, não uma medição. O observador roda na mesma máquina que o loop de decisão; contenção de CPU/memória pode atrasar o tick sem "bloqueá-lo". **Correção:** a 2.1 mede CPU e memória do observador na máquina de operação e o p95 do atraso que ele impõe ao tick; o critério de aceite inclui um teto (proposta: o observador não eleva o p95 do tick em mais de 10% do baseline da 2.0). 

5. **Multi-mesa não é decidida.** O documento não diz se o observador cobre uma ou várias mesas simultâneas. **Correção:** a especificação da 2.1 declara o número de mesas simultâneas suportadas (recomendação: uma mesa na Fase 2; multi-mesa é escopo futuro, a decidir pelo Eduardo se surgir). 

**Critérios de aceite revisados (2.1):** cobertura de mãos ≥ 95% **com ground truth declarado** (ou limitação declarada, se não houver); 100% das mãos com o hero fora registradas (verificado pelo mesmo ground truth); **cobertura de atribuição medida e acima do piso definido na especificação** ; 0 eventos corrompidos nos agregados (quarentena verificada por teste); captura nunca atrasa o tick além do teto (p95 medido); **taxa de erro do OCR medida e registrada** ; CPU/memória do observador na máquina de operação dentro do teto. 

### **2.2 — Identidade e armazenamento —** AJUSTAR 

**O que está certo:** chave `(plataforma, clube, id_numérico)` , nick como dica (nunca chave), `is_nvt` só por ID, migração com marca de proveniência, casamento por nick com escore e limiar, falso positivo < 2% em amostra rotulada. 

#### **Lacunas e correções — a mais importante desta revisão:** 

1. **A "migração do legado para o Store" precisa ser reescrita, não apenas ajustada.** Como está escrita ("migração/validação do `exploit_db` legado para o Store, com marca de proveniência"), ela pode ser lida como: as 8 taxas do legado passam a viver no novo 

Store. Isso seria **lavagem de dado não auditado** : as taxas legadas não têm (k, n), não têm período, não têm segmentação e marcam `confidence: 'high'` por decreto. Transferi-las para o Store — mesmo com uma marca de proveniência — mistura, no mesmo banco e no mesmo formato, números medidos com números herdados, e o encolhimento da 2.3 passaria a tratá-los como equivalentes. **Correção (regra dura deste plano):** as taxas legadas **não entram** na tabela `player_stats` . O legado vive numa tabela separada ( `legacy_reference` ), com formato próprio, claramente marcada, **nunca** consumida pelo profiler como (k, n). Seu único uso permitido é como **prior fraco** — e somente se a auditoria da 2.0 o classificou como "aprovado como fonte" ou "referência", com a força do prior reduzida (proposta: `m` reduzido à metade dos valores da §5.2 da arquitetura, ou prior com peso fixo baixo — a definir na especificação da 2.3 e aprovado no gate). Se a classificação for "quarentena", o legado não é usado para nada além de consulta manual. A migração, portanto, é uma **migração de referência com quarentena por padrão** , não uma importação de estatísticas. 

2. **A amostra rotulada para medir o casamento por nick não existe.** O critério "falso positivo < 2%" exige uma amostra rotulada (pares nick → ID confirmados). Ninguém a construiu. **Correção:** a 2.2 inclui como primeira entrega a **construção da amostra rotulada** (sessões com o mapa seat → ID confirmado pelo operador, com o procedimento de rotulagem registrado). Sem ela, o limiar de casamento não pode ser calibrado — e a 2.2 não pode ser aceita. 

3. **Fusão de identidades sem procedimento.** O mesmo jogador pode aparecer com nick diferente (troca de nick) ou com o mesmo ID numérico em dois clubes. O documento não define como duas identidades se fundem, quem autoriza a fusão, nem como a fusão é auditada. **Correção:** a 2.2 entrega o **procedimento de fusão** : fusão só por ID numérico confirmado (nunca por similaridade de nick); fusão registrada com autor, data, evidência e reversível (a fusão é um evento, não uma edição — o histórico anterior é preservado); fusões por nick exigem aprovação do Eduardo caso a caso. A semântica da chave é explicitada: o mesmo humano em dois clubes tem **dois perfis** (um por clube), por decisão deliberada — pools diferentes, perfis diferentes; a fusão entre clubes é proibida na Fase 2. 

4. **Backup do Store não está no aceite da 2.2.** O Store é o novo ativo de dados da Fase 2; sem backup e restore definidos, ele é tão frágil quanto o JSON que substitui. **Correção:** a 2.2 entrega o **procedimento de backup e restore do Store** (regras do §3.4 aplicadas ao SQLite: checkpoint de WAL + cópia, nunca cópia crua de WAL vivo; teste de restore do Store incluído no drill da Etapa 0 quando o Store passar a existir). 

**Critérios de aceite revisados (2.2):** 0 perfis criados a partir de nick sozinho sem escore; casamento por nick com falso positivo < 2% **medido na amostra rotulada construída nesta etapa** ; **legado migrado apenas como referência separada, com 0 registros legados na tabela** **`player_stats`** (verificado por contagem); `is_nvt` só por ID (teste: nick igual ao de um NVT **não** marca `is_nvt` ); procedimento de fusão documentado e testado; **procedimento de backup/restore do Store entregue e testado** . 

### **2.3 — Motor estatístico e priors —** AJUSTAR 

**O que está certo:** derivação de oportunidades como pré-requisito de qualquer estatística; encolhimento Beta-Binomial; Wilson 95%; portas de uso; decaimento exponencial com `lifetime` e `recent` lado a lado; a regra de ouro (explorar o intervalo, nunca o ponto). A metodologia é sólida e é o coração técnico da Fase 2. 

#### **Lacunas e correções:** 

1. **A fronteira com a Fase 3 precisa ser explicitada.** O blueprint coloca a inteligência populacional na **Fase 3** (estatísticas populacionais, comparação individual vs população, ajustes por posição/sizing/stack/formato) e a integração viva na **Fase 4** . A arquitetura original coloca o prior populacional v1 dentro da 2.3 — o que é necessário (o encolhimento precisa de `p0` ), mas, sem delimitação, a Fase 2 absorve silenciosamente o escopo da Fase 3. **Correção:** o prior v1 da 2.3 é um **bootstrap mínimo** — um valor de referência por segmento (plataforma → clube → global) com `n` , jogadores e período registrados, usado **somente** como `p0` do encolhimento. Ele **não** é a inteligência populacional: não há ajustes por posição/sizing/stack/formato derivados dele, não há comparação individual-vs-população como entrega de decisão, e a construção de priors segmentados por formato fica para a Fase 3. A delimitação é registrada no gate da 2.3. 

2. **Viés de seleção na fonte do prior v1.** O banco de mãos NVT é **centrado no hero** ( `hand_db.py` agrega por posição do hero + sequência de ações) — e a arquitetura original já flagra essa hipótese (§1.3), mas não carrega a consequência para a construção do prior. Um prior construído de mãos em que o hero participou é enviesado (o hero joga uma seleção de mãos, não o pool). **Correção:** o prior v1 só pode ser construído de **mãos totalmente observadas** (todos os atores, hero dentro ou fora). Se o banco NVT existente não fornecer isso, o prior v1 é um bootstrap do legado (com força reduzida, §2 etapa 2.2) e é **substituído** por um prior medido assim que a captura da 2.1 acumular amostra suficiente — com a substituição registrada e versionada. O prior v1 carrega a marca de sua fonte e de sua limitação. 

3. **Wilson sobre n bruto vs. n efetivo sob decaimento.** A arquitetura calcula o intervalo de Wilson sobre (k, n) brutos, mas o posterior usa contagens ponderadas por decaimento. Com decaimento, o n efetivo (soma dos pesos) é menor que o n bruto — e o intervalo sobre o n bruto **superestima a confiança** de dados antigos e decaídos. **Correção:** o intervalo de Wilson da 2.3 usa o **n efetivo** (soma dos pesos de decaimento), não o n bruto; o n bruto permanece no relatório para auditoria. A especificação da 2.3 registra a fórmula exata e o teste sintético a verifica. 

4. **Sem teste de decaimento e sem validação do prior.** A matriz de testes (§10 da arquitetura) cobre convergência e portas, mas não o decaimento (o estilo muda → `recent` acompanha, `lifetime` não) nem a validação do prior contra uma amostra retida. **Correção:** a 2.3 inclui teste de decaimento (mudança de estilo simulada; meia-vida verificada numericamente) e **validação do prior** (o prior é comparado com uma amostra retida do mesmo segmento; divergência além do limiar definido na especificação dispara revisão do 

prior, não uso silencioso). Adicionalmente, o prior é monitorado por deriva: se o pool observado se afastar do prior ao longo do tempo, o desvio é registrado como sinal (o prior não é atualizado silenciosamente). 

5. **Os valores de** **`m` são propostas iniciais, não constantes.** A tabela de `m` (§5.2 da arquitetura) é fundamentada, mas nenhum dos valores foi calibrado com dados reais — não poderia ter sido. **Correção:** os valores de `m` entram como **constantes configuráveis com justificativa registrada** , e a 2.3 entrega um procedimento de **recalibração** (após a primeira medição com dados reais, os `m` são revisados; qualquer mudança é versionada e registrada, nunca silenciosa). 

**Critérios de aceite revisados (2.3):** em dados sintéticos com taxa verdadeira conhecida, o posterior converge para a taxa verdadeira dentro do intervalo de Wilson em ≥ 95% dos casos ( **com o intervalo calculado sobre o n efetivo** ); portas de uso aplicadas (estatística abaixo da porta **não** influencia decisão — teste direto); prior populacional v1 com segmento, `n` , jogadores, período e **fonte/limitação registrados** (bootstrap mínimo, não Fase 3); **teste de decaimento** (mudança de estilo → `recent` acompanha); **validação do prior** contra amostra retida; valores de `m` registrados como configuráveis com justificativa. 

### **2.4 — Perfis e classificação —** MANTER com ajustes menores 

**O que está certo:** perfil com `usable` por estatística, intervalos, rótulos com evidência, `recent` vs `lifetime` , perfil neutro como padrão, regras de rotulagem. Nada na estrutura precisa mudar. 

#### **Ajustes menores:** 

1. **A especificação de rótulos é uma entrega pré-implementação.** A arquitetura lista a taxonomia (recreativo/regular/profissional/tight/loose/agressivo/passivo/station) mas não define os limiares de cada rótulo. Isso é correto para um documento de arquitetura — mas o plano exige que a **especificação de rótulos** (limiar por estatística, portas, evidência exigida) seja escrita e revisada pela Camille **antes** da implementação da 2.4, seguindo o workflow (§4). Sem ela, a 2.4 não abre. 

2. **Regra de desatualização (staleness).** O decaimento trata o peso, mas um perfil sem atualização há meses continua sendo servido como se fosse atual. **Correção:** o perfil carrega `last_seen` e uma marca de desatualização (proposta: sem observação há mais de 90 dias, o perfil é marcado `stale` e volta a ser tratado como prior com `usable: false` até nova observação — o valor é a confirmar na especificação da 2.4). 

3. **Conflito de rótulos.** Os rótulos são multi-valorados (um jogador pode ser `tight` e `agressivo` ao mesmo tempo); a especificação da 2.4 declara isso explicitamente, para que nenhum consumidor trate o rótulo como categoria única. 

**Critérios de aceite revisados (2.4):** jogador sem histórico recebe perfil neutro (sem rótulo, prior populacional); rótulo só com portas atendidas e evidência listada (teste: jogador com 20 mãos **não** recebe rótulo); `recent` vs `lifetime` divergentes geram sinal, não erro; **especificação de rótulos revisada antes da implementação** ; **marca de staleness** implementada e testada. 

### **2.5 — Integração em sombra —** AJUSTAR 

**O que está certo:** snapshot congelado por mão, advisor computa base + com perfil, harness de sombra generalizado (cobertura + delta por estatística), ajustes limitados implementados mas desligados, 0 decisões vivas alteradas. O padrão do `villain_stats_shadow.py` é corretamente tomado como modelo. 

#### **Lacunas e correções:** 

1. **Isolamento de falhas do cálculo de sombra não é exigido.** Em sombra, o código de ajuste executa (computa a segunda decisão). Um erro nesse caminho — exceção, loop, alocação — pode derrubar ou atrasar o tick vivo, mesmo sem alterar a decisão. O harness existente é "puro, best-effort", mas o critério de aceite da 2.5 não exige isso do novo caminho. **Correção:** o cálculo de sombra é **isolado por** **`try/except` com log e por limite de tempo** : qualquer exceção no caminho de sombra é registrada e descartada (a decisão base segue intacta); se o cálculo de sombra exceder o orçamento de tempo, ele é abandonado (não atrasa a decisão viva). O teste de isolamento de falhas é parte do aceite da 2.5 (injeção de erro no caminho de sombra → decisão base inalterada e erro logado). 

2. **Orçamento de 5 ms sem contexto de medição.** Como na 2.0, o p95 do snapshot deve ser medido **na máquina de operação, sob carga viva** — não no laboratório. **Correção:** o critério inclui o ambiente de medição. 

3. **Divergência sem decomposição é ininterpretável.** O critério de aceite pede a taxa de divergência, mas uma taxa global alta não diz qual estatística a provoca. **Correção:** a 2.5 registra a divergência **decomposta por estatística** (qual stat, em quantas mãos, em que direção) — é essa decomposição que a 2.6 usa para decidir. 

4. **Duração mínima da sombra não é definida.** A 2.5 pode ser "concluída" após uma sessão curta, e a 2.6 decidiria sobre quase nada. **Correção:** a 2.5 define a **exposição mínima de sombra** (proposta: ≥ 2.000 mãos observadas com cobertura de uid ≥ 80% e pelo menos 5 sessões — valores a confirmar na especificação da 2.5 e aprovados no gate); a 2.6 só pode decidir após a exposição mínima ser atingida. 

**Critérios de aceite revisados (2.5):** snapshot montado em ≤ 5 ms (p95) por mão, **medido na máquina de operação** ; cobertura de uid registrada por sessão; delta base-vs-perfil registrado **com decomposição por estatística** ; **0 decisões vivas alteradas** pelo perfil (verificado por log); **isolamento de falhas testado** (erro injetado no caminho de sombra → base intacta + log); ajustes limitados com teto verificado em teste; **exposição mínima de sombra atingida** (mãos/sessões/cobertura definidos na especificação). 

### **2.6 — Validação e go/no-go —** AJUSTAR 

**O que está certo:** replay offline, A/B contra baseline com a limitação declarada honestamente (o oponente não se adapta em replay), regressão completa preservando a Fase 1, decisão explícita do Eduardo sobre o armado. A honestidade metodológica do §10.3 da arquitetura é mantida integralmente. 

#### **Lacunas e correções:** 

1. **Os limiares de go/no-go precisam ser pré-registrados.** A arquitetura descreve o que será medido, mas não define com antecedência o que conta como "go". Decidir o limiar depois de ver os dados é racionalização post-hoc: qualquer resultado pode ser enquadrado como "bom o suficiente". **Correção:** antes de a sombra começar (no gate da 2.5), Claude/ChatGPT propõem e o Eduardo aprova os **limiares pré-registrados** de go/no-go (ex.: A/B em replay com chip EV ≥ baseline e intervalo de confiança sem perda relevante; divergência em sombra abaixo do teto; cobertura acima do piso; regressão verde; nenhum gatilho de rollback disparado). O relatório da 2.6 confronta os resultados com os limiares pré-registrados — e qualquer desvio dos limiares é registrado como tal, não reinterpretado. 

2. **Arming escalonado (canário), não big bang.** A arquitetura trata o armado como um flip único. Ligar ajustes em todas as mesas e plataformas ao mesmo tempo é o maior salto de risco do projeto. **Correção:** a 2.6 entrega um **plano de arming escalonado** : primeiro uma mesa/plataforma piloto, com observação e rollback imediato se qualquer gatilho disparar; expansão somente após período de observação sem incidentes (duração definida no plano de arming e aprovada pelo Eduardo). O arming é um ato de governo por estágio, não um único ato. 

3. **O drill de rollback precisa estar recente.** A 2.6 é o momento em que o risco de precisar do rollback é maior (o armado está próximo). **Correção:** o aceite da 2.6 exige que o **drill de rollback da Etapa 0 tenha sido executado (ou repetido) nos últimos 30 dias** e passado — um drill antigo não atesta a capacidade atual. 

4. **O relatório de go/no-go precisa declarar o que o A/B não prova.** A arquitetura já o faz (§10.3); o plano o eleva a critério de aceite: o relatório da 2.6 inclui a seção de limitações, sem a qual o relatório está incompleto. 

**Critérios de aceite revisados (2.6):** replay offline concluído; A/B contra baseline com resultado registrado (melhora, neutro ou piora — qualquer um é aceitável como **resultado** ); relatório de go/no-go entregue ao Eduardo **confrontando os resultados com os limiares pré-registrados** ; **exposição mínima de sombra atingida** ; **plano de arming escalonado** entregue; **drill de rollback executado nos últimos 30 dias e aprovado** ; regressão completa verde (5 falhas pré-existentes inalteradas); **nenhum flip para armado sem autorização expressa do Eduardo** ; relatório com seção de limitações. 

## **3. ETAPA PRELIMINAR — Backup, versionamento, isolamento e rollback (antes da 2.0)** 

**Posição na sequência:** esta é a **Etapa 0** . Ela acontece **antes** da 2.0 e é pré-requisito de todo o resto. Nenhuma etapa da Fase 2 que toque o sistema vivo, os dados vivos ou o código vivo começa antes de a Etapa 0 estar com seu gate aprovado. (A 2.0, sendo documental, pode começar em paralelo — mas a 2.1 não abre sem a Etapa 0.) 

**Objetivo em uma frase:** ao final da Etapa 0, existe um **Henrique Stable definido, copiado, hasheado e restaurável por teste** , e um procedimento de rollback **executado ao menos uma vez de verdade** — de modo que qualquer falha futura tenha um caminho de volta conhecido, medido e com tempo conhecido. 

**Princípio:** um backup que nunca foi restaurado é uma hipótese. Um rollback que nunca foi executado é uma esperança. A Etapa 0 transforma os dois em fatos. 

### **3.0 Sequência obrigatória da Etapa 0 — inventariar, copiar, validar, testar, só então isolar** 

A Etapa 0 executa seus passos **nesta ordem, sem inversão** . Nenhum passo começa antes de o passo anterior ter sua aceitação registrada. A ordem existe porque cada passo depende do anterior — e porque o passo 5 é o primeiro que modifica o sistema vivo. 

1. **Inventariar o ambiente sem modificá-lo (§3.1).** O inventário é somente leitura: nenhum arquivo é criado, modificado, movido ou excluído no sistema vivo; nenhuma configuração é alterada; nenhum processo é parado, reiniciado ou reconfigurado. Calcular hashes é leitura — e é tudo o que este passo faz. Ao final, existe um inventário completo com hashes (ou com os itens "não preservados" explicitamente marcados, §3.1). 

2. **Criar e verificar as cópias do backup (§3.3, §3.4).** O manifesto é criado a partir do inventário; as cópias são feitas em dois locais independentes e verificadas por re-hash (§3.4). Somente após este passo existe um ponto de retorno — e nenhum passo posterior acontece sem ele. 

3. **Validar o Stable v1 (§3.10).** A comprovação de que o backup corresponde à instalação realmente em operação (checklist de 9 itens). Qualquer falha marca o Stable v1 como "não validado": o inventário é corrigido e a validação é repetida — a Etapa 0 não avança para o drill com um Stable não validado. 

4. **Realizar o drill controlado (§3.7).** A execução real do procedimento de rollback, com os critérios de aprovação do §3.7 (hashes conferem, fumaça passa, tempo medido). Se o drill falhar, o procedimento é corrigido e o drill é repetido. Não há "aprovação condicional" de um rollback que não foi provado. 

5. **Somente então começam as alterações necessárias ao isolamento Stable/Next (§3.5).** A separação de diretório/branch/binário/banco/env/log só é implementada após inventário, backup, validação e drill aprovados — e **cada alteração de isolamento é precedida de um novo backup completo** (§3.4: backup completo antes de qualquer alteração no sistema vivo). Se 

o trabalho de isolamento for dividido em várias alterações, cada uma tem seu próprio backup prévio. O gate G-0 só é avaliado após o passo 5. 

**Nota — a 2.0 não é regida por esta sequência.** A 2.0, sendo documental, pode correr em paralelo com a Etapa 0 — ela não toca o sistema vivo (§3, introdução). A sequência acima rege apenas o trabalho que toca o sistema vivo; nenhuma etapa que toque o vivo (2.1 em diante) começa antes do gate G-0. 

### **3.1 Inventário do Stable (o que existe, onde está, em que estado)** 

A primeira entrega é um inventário completo do estado atual — sem ele, não se sabe o que preservar. O inventário é um documento versionado (no repositório, como doc), com: 

|**Categoria**|**Itens a inventariar**|**Estado conhecido hoje**|**A verificar na Etapa 0**|
|---|---|---|---|
|Executável|`dist/Henrique`(todos os arquivos<br>do diretório)|Congelado em 28 Nov 2026|Hash de cada arquivo; data de build;<br>procedimento de build (ver §3.3);<br>commit-fonte do build|
|Código-fonte|Branch<br>`review/p0-fase1`@<br>`aa1d124`<br>(aprovado); branch<br>`main`(estado?)|`aa1d124`verificado nas<br>revisões|Estado de<br>`main`vs<br>`review/p0-`<br>`fase1` ; commits após<br>`aa1d124`<br>(híbrido não versionado — registrar<br>como "não versionado", não como<br>"ausente")|
|Ranges|`nvt-ranges-*.json`em<br>`C:\Meus`<br>`Projetos\Aplicativos\`|Não versionados; fonte de<br>verdade da estratégia|Lista exata de arquivos, hashes, data<br>de modificação, qual pack está em<br>uso pelo binário vivo|
|Packs|Packs de ranges usados pelos testes<br>(P0.3 e outros)|Necessários para rodar a suíte<br>sem SKIP|Lista exata, hashes, localização|
|Configurações|Arquivos de config, variáveis de<br>ambiente, kill-switches em vigor<br>(<br>`NVT_POSFLOP_ARM` ,<br>`NVT_VILLAIN_STATS` , etc.)|Parcialmente conhecidos|Lista exata com valores atuais<br>(configurações operacionais); quais<br>são default e quais foram alterados;<br>segredos por nome e finalidade<br>apenas — ver §3.9|
|Dependências|Versão do Python, PyInstaller (ou<br>empacotador usado), bibliotecas|Não inventariadas|`pip freeze`(ou equivalente) da<br>máquina de operação; versões do<br>empacotador|
|Dados|`exploit_db.json`(~389k mãos),<br>banco de mãos NVT,<br>`logs/live_seats.json` ,<br>`live_seats_rich.json` , logs|Existência conhecida;<br>proveniência do<br>`exploit_db`<br>desconhecida|Localização exata, tamanho, hash,<br>formato, período coberto (quando<br>determinável)|
|Documentação|Relatórios de auditoria/revisão,<br>blueprint, planos|Em<br>`~/workspace/henrique/`|Índice dos documentos vigentes e<br>de suas versões|



**Regra:** todo item do inventário sem hash ou sem localização exata é marcado como **"não preservado"** — e a Etapa 0 só é aceita quando não houver itens "não preservados" nas categorias executável, código, ranges, packs e dados. 

### **3.2 Definição formal do Stable e versionamento por tag** 

1. **Stable v1 = o binário de 28 Nov 2026 como operado** (§1.2), identificado pelo manifesto (§3.3) e pela tag correspondente no repositório (ex.: `stable-2026-11-28-binario` — a tag marca o **manifesto** , não um commit, se o commit-fonte não for identificado; a tag carrega na mensagem a explicação). 

2. **Stable v2 =** **`aa1d124` reconstruído e validado** — somente após rebuild de checkout limpo + suíte completa + validação em sombra (§3.7). A promoção é um gate próprio, com autorização expressa do Eduardo (não é autorizada por este plano). 

3. **Toda versão Stable tem uma tag.** O versionamento de Stable usa tags git ( `stable-*` ) sobre o commit correspondente, ou sobre o commit do manifesto quando o commit-fonte não existir. A tag é a referência canônica: "voltar ao Stable" significa "voltar à tag `stable-*` vigente", nunca "voltar a um arquivo solto". 

4. **O manifesto de cada Stable é versionado no repositório** (como documento) e copiado junto com o backup. O manifesto vigente é identificado pela tag. 

### **3.3 Manifesto de Backup — identificação de commit, build, dependências, configurações, ranges e packs** 

O **Manifesto de Backup** (modelo no Apêndice A) é o documento que torna o Stable identificável. Ele contém, no mínimo: 

- **Código:** branch, commit SHA completo, tag, data, e a confirmação de que o checkout usado para o build foi limpo (sem arquivos não commitados). 

- **Build:** procedimento de build documentado passo a passo (comandos exatos, diretório, ferramenta de empacotamento e versão), hash SHA-256 de **cada arquivo** do diretório `dist/` , data/hora do build, máquina do build. 

- **Dependências:** `pip freeze` (ou equivalente) completo, versão do Python, versão do empacotador, versões de ferramentas de build. 

- **Configurações:** lista de arquivos de config com hashes, valores das variáveis de ambiente relevantes (kill-switches incluídos) e quais são default. **Exceto segredos** — tokens, senhas e chaves de API nunca entram no manifesto com valores; ver §3.9. 

- **Ranges e packs:** lista de cada `nvt-ranges-*.json` com hash SHA-256, data de modificação e origem; lista de packs com hash e localização; declaração de qual pack o binário vivo usa. 

- **Dados:** localização, tamanho e hash de `exploit_db.json` , do banco de mãos NVT e dos demais arquivos de dados; marca de proveniência quando conhecida. 

- **Verificação:** o manifesto só é válido quando a verificação por re-hash confere (todos os hashes batem com os arquivos). A verificação é registrada com data e responsável. 

**O problema do rebuild — tratado de frente:** o procedimento de build do `dist/Henrique` **não está documentado** em nenhum dos documentos da Fase 1 lidos para este plano. Isso é uma lacuna real: se o procedimento não existir ou não for reproduzível, o Stable **não é reconstruível** a partir do código — e o rollback passa a depender exclusivamente da cópia do binário. A Etapa 0 tem, portanto, duas saídas possíveis, e o plano exige que a saída real seja declarada: 

- **Saída A (desejada):** o procedimento de build é documentado e um **rebuild de teste** a partir do commit Stable produz um binário que passa na suíte completa (de checkout limpo) e é comportamentalmente equivalente ao binário vivo no teste de fumaça. O Stable é reconstruível. 

- **Saída B (degradada, mas honesta):** o rebuild não é reproduzível. Nesse caso o plano é **emendado** : o rollback passa a ser "restauração da cópia do binário + configs + dados", sem rebuild; a cópia do binário passa a ter **duas cópias independentes** (não uma); e a emenda é re-aprovada pelo Eduardo antes de a Fase 2 avançar. A Etapa 0 não é aceita como "completa" na Saída B sem essa emenda explícita. 

### **3.4 Backup consistente dos bancos de dados** 

**O que é copiado:** `exploit_db.json` , banco de mãos NVT (arquivos do `HandRecorder` / `hand_db` ), o futuro Store SQLite (quando existir, a partir da 2.2), logs de auditoria recentes, `logs/live_seats.json` e `live_seats_rich.json` (estado de referência, não dado vivo). 

#### **Regras de consistência:** 

1. **SQLite (Store futuro):** nunca copiar o arquivo cru com WAL vivo. O backup usa checkpoint de WAL + cópia, ou a API de backup do SQLite ( `VACUUM INTO` ou `sqlite3` backup). O procedimento é testado no drill (§3.7). 

2. **JSON (** **`exploit_db.json` e demais):** cópia com hash; o arquivo é lido na inicialização, então a cópia a quente é aceitável **se** o escritor estiver quiescido no momento (sem escrita concorrente). O procedimento registra se houve escrita concorrente. 

3. **Toda cópia é verificada por hash** imediatamente após a cópia (o hash da cópia deve igualar o hash da origem no momento da cópia). 

4. **O backup é atômico por conjunto:** um backup só é "completo" quando **todos** os itens do manifesto estão copiados e verificados. Backup parcial não conta como backup — é registrado como incompleto e refeito. 

5. **Cadência mínima:** backup completo antes de qualquer alteração no sistema vivo; backup completo antes de cada gate que toque o sistema vivo; e backup completo semanal durante a Fase 2 (ou a cada sessão de operação, o que for mais frequente — a cadência exata é fixada na especificação da Etapa 0 e aprovada no gate). 

6. **Localização:** no mínimo **duas cópias independentes** : uma na máquina de operação, em diretório isolado do diretório vivo; outra fora da máquina (local a decidir pelo Eduardo — decisão D5, §8; candidatos: HD externo, Google Drive — a conta já está conectada). As duas cópias têm o mesmo manifesto. Uma cópia só é válida se o re-hash confere. 

**Retenção:** manter as últimas 3 cópias completas de cada Stable + o manifesto de cada uma. Exclusão de cópias antigas é registrada (o que foi excluído, quando, por quem). 

### **3.5 Isolamento Stable / Next — sem estado mutável compartilhado** 

|**Dimensão**|**Stable**|**Next**|**Regra**|
|---|---|---|---|
|Diretório de|`Henrique-Stable/`(ou o diretório vivo|`Henrique-Next/`(árvore|Nenhum symlink, nenhum|
|trabalho|atual, renomeado/documentado)|separada)|caminho relativo cruzado|
|Branch git|`review/p0-fase1`@<br>`aa1d124`(ou a<br>tag Stable vigente)|Nova branch (ex.:<br>`fase2/opponent-intelligence` ,<br>a partir de<br>`aa1d124`— ver §9)|A branch Next nunca é a branch<br>Stable; merge para a base só no<br>gate|
|Executável|`dist/Henrique`(vivo)|`dist/Henrique-Next`(build<br>separado)|O build do Next**nunca**<br>sobrescreve o binário Stable|



|**Dimensão**|**Stable**|**Next**|**Regra**|
|---|---|---|---|
|Bancos de<br>dados|Arquivos de dados do Stable<br>(somente leitura para o Next)|Store novo, arquivos próprios|O Next**nunca escreve**nos<br>arquivos de dados do Stable; o<br>legado é lido por cópia, nunca in-<br>place|
|Configuração /<br>env|Env do Stable, congelado no<br>manifesto|Env próprio do Next|Variáveis de ambiente separadas;<br>o processo vivo nunca lê o env do<br>Next|
||||Logs separados; o drill de|
|Logs|`logs/stable/`|`logs/next/`|rollback verifica que nenhum log<br>do Next contamina a auditoria do|
||||Stable|
|Portas /<br>serviços locais|Os do Stable|Próprios (se houver)|Se algum serviço local usar porta,<br>o Next usa outra (a verificar se<br>aplicável — ver Apêndice C)|



**Regra de ouro do isolamento:** o Next pode ler o Stable (por cópia), mas nunca escreve nele. Qualquer escrita cruzada detectada é um incidente de isolamento — registrado, investigado, e o gate correspondente não avança até a causa ser eliminada. 

**Quando esta subseção é executada:** o isolamento só é implementado no **passo 5 da sequência obrigatória (§3.0)** , após inventário, backup, validação do Stable v1 e drill aprovado — e cada alteração de isolamento é precedida de um novo backup completo (§3.4). 

### **3.6 Prevenção de alterações incompatíveis nos dados da versão anterior** 

1. **O legado é imutável para o Next.** `exploit_db.json` e o banco de mãos NVT existentes são **entradas somente-leitura** . Nenhuma etapa da Fase 2 os modifica in-place. Qualquer derivação (prior, referência) é escrita em arquivos novos. 

2. **Versionamento de esquema.** Todo novo artefato de dados carrega `schema_version` : o Store SQLite (versão do esquema registrada no banco e no código), o JSONL de eventos (campo `schema_version` por evento, como já previsto na arquitetura). O profiler declara as versões que suporta. Mudança de esquema é versionada e registrada. 

3. **Migrações com down.** Qualquer migração de esquema do Store é um script explícito com `up` **e** `down` , testado nos dois sentidos antes de ser aplicado. A migração só é aplicada após backup completo (§3.4) e é registrada no manifesto. 

4. **Compatibilidade para frente (forward-compat).** Dados escritos pelo Next devem ser ignoráveis pelo Stable — e, pelo isolamento (§3.5), o Stable nunca lê dados do Next. Se essa separação for quebrada por qualquer motivo, o incidente é tratado como falha de isolamento. 

5. **Nenhuma migração destrutiva sem autorização.** Migração que apague, reescreva ou reinterprete dados do Stable exige autorização expressa do Eduardo no gate correspondente — e, na prática, a resposta padrão é "não": os dados do Stable são preservados, e o Next trabalha sobre cópias. 

### **3.7 Procedimento de rollback e teste REAL de restauração** 

#### **O procedimento de rollback (documentado passo a passo na Etapa 0):** 

1. **Parar** o processo vivo (Next) de forma controlada e registrar a parada. 

2. **Identificar o Stable vigente** pela tag e pelo manifesto (qual versão, qual hash). 

3. **Restaurar o executável:** copiar o binário do backup para o diretório vivo (ou apontar o lançador para a cópia de backup — o método exato é documentado na Etapa 0, conforme o modo de lançamento real). 

4. **Restaurar configurações e ranges:** copiar os arquivos do manifesto (verificar hashes após a cópia). **Segredos não são restaurados de cópia em texto claro:** são re-inseridos por entrada segura, pelo Eduardo, conforme o §3.9 — se um segredo estiver ausente, a restauração falha fechado (não há fallback para texto claro, valor default ou segredo vazio). 

5. **Restaurar dados:** restaurar o snapshot de dados do manifesto (bancos e arquivos de dados do Stable). **Dados escritos pelo Next durante a operação são descartados ou quarentenados — nunca fundidos silenciosamente de volta ao Stable.** A decisão sobre o destino dos dados do Next (descarte vs. quarentena para análise) é registrada no procedimento e aprovada pelo Eduardo. 

6. **Verificar:** re-hash de todos os artefatos restaurados contra o manifesto; suíte de fumaça (decisão sobre entrada fixa reproduz o comportamento do Stable); verificação de que os kill-switches estão nos valores do manifesto. 

7. **Registrar:** o rollback é registrado com data, motivo, responsável, tempo decorrido e resultado da verificação. O registro vai para o log de auditoria e para o relatório da etapa. 

#### **O teste real de restauração (drill) — obrigatório antes de qualquer substituição da versão operacional:** 

O drill é uma **execução real do procedimento** , não uma revisão do documento: parte-se de um estado Next (ou de um estado simulado como corrompido), executa-se o rollback, e verifica-se o resultado. 

- **Critérios de aprovação do drill:** todos os hashes restaurados conferem com o manifesto; a suíte de fumaça passa; o tempo total do rollback é medido e registrado (o plano exige que o tempo seja conhecido — um rollback sem tempo conhecido não pode ser prometido numa operação); nenhum dado do Stable foi perdido ou alterado (hash dos dados antes e depois do drill, excluindo os dados do Next que foram quarentenados/descartados por procedimento). 

- **Periodicidade:** o drill é executado na Etapa 0 (antes de qualquer substituição operacional) e **repetido** antes de cada substituição operacional subsequente (promoção a Stable v2, arming) — e, no mínimo, a cada 30 dias durante a Fase 2, se houver operação viva com o Next. 

**Falha no drill = Etapa 0 não aprovada.** Se o drill falhar, o procedimento é corrigido e o drill é repetido. Não há "aprovação condicional" de um rollback que não foi provado. 

### **3.8 Critérios objetivos de interrupção e retorno à versão anterior (gatilhos de rollback)** 

Os gatilhos são **objetivos e pré-definidos** — não dependem de interpretação no momento da crise. Qualquer um deles dispara a interrupção da evolução e o retorno ao Stable (ou, no mínimo, a suspensão imediata e a convocação do Eduardo). Os valores numéricos são propostos aqui e **aprovados pelo Eduardo no gate da Etapa 0** (decisão D12, §8) — o plano fixa os gatilhos, o Eduardo fixa os números. 

|**#**|**Gatilho**|**Medição**|**Ação**|
|---|---|---|---|
|G1|Qualquer gate de segurança da Fase 1 enfraquecido ou<br>contornado (<br>`decision_contract` ,<br>`commit_authority` ,<br>`_is_premium_cards` , fixes P0.1–P0.5, Proposta 4)|Revisão de diff + suíte de<br>gates|**Rollback imediato**+<br>revisão de incidente|
||**Influência indevida do perfil na decisão efetivamente**<br>**executada, ou outra violação comprovada do isolamento da**<br>**sombra**(ex.: o caminho de perfil executou em modo vivo; o|Comparação dos logs de<br>decisão (decisão executada<br>vs decisão-base||
|G2|snapshot foi injetado como entrada do advisor; o<br>`apply()`de<br>sombra foi chamado no caminho vivo; ou houve escrita cruzada<br>da sombra nos dados/logs do Stable). A divergência entre a<br>decisão-base e a decisão calculada em sombra**não**é este<br>gatilho — ela é dado a medir (ver nota abaixo).|.<br>recomputada sobre as<br>mesmas entradas) + flags<br>de execução + auditoria de<br>caveats (ver nota)|**Rollback imediato**+<br>revisão de incidente|
|G3|Crash do processo vivo atribuível ao código novo (qualquer<br>crash, ou taxa acima do baseline)|Log de operação|Suspensão imediata;<br>rollback se o crash se<br>repetir após a<br>suspensão|
|G4|Latência p95 do tick acima do orçamento (proposta: >20% acima<br>do baseline da 2.0, ou >5 ms de acréscimo do snapshot)|Medição na máquina de<br>operação|Suspensão do<br>componente (kill-switch<br>para<br>`off` ); rollback se<br>persistir sem o<br>componente|
|G5|Divergência em sombra acima do teto pré-registrado (proposta:<br>>10% das decisões divergem, ou divergência concentrada em<br>spots de alto valor)|Log de sombra,<br>decomposto por estatística|Congelar o arming;<br>investigar; rollback se a<br>divergência indicar<br>defeito|
|G6|Corrupção ou inconsistência de dados (Store falha no check de<br>integridade; eventos falham na validação de esquema acima do<br>limiar; taxa de erro de casamento de identidade >2%)|Checks de integridade +<br>logs|Quarentena dos dados<br>afetados; rollback da<br>camada de dados|
|G7|Regressão nova na suíte (qualquer falha além das 5 pré-<br>existentes conhecidas)|Suíte de checkout limpo|Nenhum avanço;<br>rollback se já<br>implantado|
||||Pausa e investigação; o<br>Eduardo decide (este é o|
|G8|Instabilidade ou perda de desempenho relatada pelo operador|Relato do operador|único gatilho subjetivo<br>— e é deliberado: o<br>operador vê o que os<br>números não veem)|
||||Rollback; sem|
|G9|**A qualquer momento, por decisão do Eduardo**|—|necessidade de<br>justificativa técnica|



**Regra:** o rollback por G1, G2 ou G9 não exige deliberação — é executado e comunicado. O G2, no sentido redefinido, mantém o rollback imediato: **confirmada** a influência indevida ou a violação do isolamento, executa-se e comunica-se, sem deliberação prévia — a investigação do _porquê_ acontece depois, na revisão do incidente. Os demais gatilhos exigem a avaliação do Eduardo em até 24 horas (ou imediatamente, se a operação estiver em curso). O tempo de decisão também é registrado. 

**Nota — G2 redefinido (correção da v2): divergência em sombra é dado, não falha.** A divergência entre a decisão-base e a decisão calculada em sombra é justamente uma das informações que a Fase 2 quer medir (cobertura, magnitude e decomposição por estatística — §2, etapas 2.5 e 2.6). Ela **não** dispara incidente por si só, por maior que seja: uma divergência alta pode significar que o perfil encontrou ajustes reais — ou que o perfil está errado — e só a análise decide qual dos dois. O que dispara o G2 é a **influência indevida** : o perfil ter afetado a decisão que foi efetivamente executada, ou o isolamento da sombra ter sido violado de outra forma comprovada. **Detecção:** (1) a decisão executada, registrada em log com seus caveats, é confrontada com a decisão-base recomputada sobre as mesmas entradas — qualquer diferença indica que o caminho de perfil tocou a execução; (2) as flags de execução são auditadas (o modo vigente de `NVT_OPPONENT_INTEL` , se o `apply()` de sombra foi chamado no caminho vivo, se o snapshot entrou como entrada do advisor); (3) qualquer escrita da sombra em dados ou logs do Stable é violação de isolamento (§3.5). **Distinção com o G5:** o G5 trata a divergência como **medição** (teto pré-registrado; acima do teto, congela-se o arming e investiga-se; rollback só se a investigação indicar defeito) — o G5 nunca é, por si só, "a sombra divergiu, logo rollback". O G2, ao contrário, é **violação comprovada** , não medição. 

**Critérios de aceite da Etapa 0 (gate):** inventário completo com hashes (0 itens "não preservados" nas categorias críticas); manifesto de backup criado e verificado por re-hash; procedimento de build documentado **e** rebuild de teste executado (Saída A) ou emenda declarada (Saída B, §3.3); duas cópias de backup verificadas; isolamento Stable/Next implementado e testado (nenhuma escrita cruzada); versionamento de esquema e regras de migração documentados; procedimento de rollback documentado; **drill de restauração executado e aprovado** (hashes conferem, fumaça passa, tempo medido); gatilhos de rollback com valores aprovados pelo Eduardo; **inventário de segredos criado e backup selado verificado (§3.9)** ; **validação do Stable v1 executada e aprovada (§3.10)** . Sem o drill aprovado, a Etapa 0 **não** está pronta — e nada que toque o sistema vivo avança. 

**Ordem e aplicabilidade destes critérios (§3.0 e §5.1.1):** os critérios acima são verificados **na ordem da sequência obrigatória** — inventário e manifesto (partes documentais; E2 e E3 são N/A com justificativa registrada) → cópias de backup verificadas → validação do Stable v1 (§3.10) → drill (parte de execução; a evidência é o relatório do drill com hashes, fumaça e tempo medido, mais a evidência de checkout limpo do rebuild, quando aplicável) → isolamento (§3.5, sempre precedido de novo backup completo). A evidência de cada parte segue a regra de aplicabilidade do §5.1.1; nenhum critério é dado como cumprido fora da sua posição na sequência. 

### **3.9 Segredos e credenciais — o backup que não pode vazar** 

**Distinção que o plano passa a exigir.** Nem tudo que é "configuração" pode ser tratado igual. A Etapa 0 distingue duas classes: 

|**Classe**|**Exemplos**|**Tratamento**|
|---|---|---|
|**Configurações**<br>**operacionais**|Kill-switches (<br>`NVT_POSFLOP_ARM` ,<br>`NVT_VILLAIN_STATS` ),<br>caminhos, timeouts, orçamentos de latência, flags de<br>funcionalidade, valores default|Versionadas no manifesto**com valores**(ou<br>hashes); copiadas em texto claro no backup<br>operacional; restauráveis por cópia (§3.3, §3.7<br>passo 4)|
|**Segredos**|Tokens de acesso, senhas, chaves de API, credenciais<br>de serviços externos, tokens de sessão|**Nunca**com valores em documento versionado,<br>log, Manifesto ou cópia desprotegida; tratados<br>nesta subseção|



#### **Regras (obrigatórias, não recomendações):** 

1. **Inventário de segredos — nomes e finalidades apenas.** A Etapa 0 entrega um inventário de segredos com, para cada um: nome, finalidade (para que serve), onde é usado (qual componente/serviço), custodiante (Eduardo) e data da última rotação. **Valores nunca são registrados** — nem no inventário, nem no manifesto, nem em evidências de gate. 

2. **O Manifesto referencia, nunca contém.** No Manifesto (§3.3), um segredo aparece apenas como referência: nome, finalidade e o identificador do backup selado onde está guardado (ou "a re-inserir por entrada segura"). O hash registrado é o hash do **contêiner selado** , nunca do valor do segredo. 

3. **Backup selado, separado do backup operacional.** Os segredos vivem num **contêiner criptografado** (arquivo selado), **separado** das cópias do backup operacional (§3.4). A chave de criptografia fica sob custódia exclusiva do Eduardo — não está no repositório, não está no backup, não está no manifesto, não está em nenhum documento do projeto. Sem a chave, o contêiner é opaco; com a chave, só o Eduardo (ou quem ele delegar explicitamente) abre. 

4. **Recuperação por entrada segura.** Na restauração (§3.7 passo 4), os segredos **não** são copiados de volta: são **re-inseridos por entrada segura** — digitados pelo Eduardo (ou por entrada segura delegada por ele) diretamente no sistema restaurado, nunca colados em chat, documento, log ou linha de comando registrada. O procedimento de rollback pausa nesse passo e só prossegue com o Eduardo presente (ou com a entrada segura dele). 

5. **Rotação após suspeita de exposição.** Se houver suspeita de que o contêiner selado, uma cópia de backup ou um log foi acessado por quem não devia (cópia perdida, log contaminado, acesso não autorizado), os segredos afetados são **rotacionados antes** do retorno à operação. A rotação é item do checklist de verificação pós-restauração (§3.7 passo 6) — não é opcional. 

6. **Falhar fechado.** Se um segredo estiver ausente na restauração (contêiner indisponível, chave indisponível, segredo não re-inserido), a restauração **falha fechado** : o sistema não inicia com fallback para texto claro, valor default, segredo vazio ou autenticação ignorada; a restauração é declarada incompleta, o incidente é registrado, e a operação permanece no estado anterior (ou parada) até o segredo ser re-inserido. Nenhum componente da Fase 2 pode "funcionar sem o segredo" por conveniência. 

7. **Logs nunca contêm segredos.** Nenhum log (operação, sombra, auditoria, teste) registra valor de segredo. Se uma linha de log contiver um segredo (ex.: exceção que imprime um token), o log é tratado como **contaminado** : é quarentenado, o segredo é rotacionado (regra 5) e o log é expurgado antes de ser arquivado ou anexado a qualquer evidência. 

8. **Evidências de gate são verificadas quanto a segredos.** Saídas de teste, screenshots e anexos do pacote de evidências (§5) não podem conter valores de segredos. A Camille rejeita qualquer pacote de evidências que contenha um valor de segredo — o pacote é refeito expurgado. 

**Critério de aceite da Etapa 0 para este ponto:** inventário de segredos completo (nomes e finalidades, 0 valores registrados); contêiner selado criado, criptografado e verificado (hash do contêiner registrado no manifesto); chave sob custódia do Eduardo (confirmado por ele, sem registrar a chave); procedimento de re-inserção por entrada segura documentado e testado no drill (§3.7); 0 segredos em documentos versionados, logs ou evidências (verificado por busca no pacote da Etapa 0). 

### **3.10 Validação do Stable v1 — o backup é a instalação em operação?** 

**O problema.** O inventário (§3.1) e o manifesto (§3.3) só valem se descreverem a instalação **realmente utilizada na operação** — não um build diferente, uma cópia desatualizada ou a árvore de trabalho do autor. O binário vivo de 28 Nov tem commit-fonte não identificado; por isso a Etapa 0 precisa **provar a correspondência** entre o backup e o sistema em operação, em vez de presumí-la. 

#### **Como a correspondência é comprovada (passo a passo):** 

1. **Identificar o processo em operação.** Registrar o processo vivo: caminho do executável lançado, PID, hora de início, linha de comando. O hash do executável é calculado sobre o **arquivo efetivamente lançado** — não sobre uma cópia em outro diretório. Se o processo mantiver o arquivo travado, o hash é obtido por cópia de sombra (volume shadow copy) ou após parada controlada documentada; o método usado é registrado. 

2. **Hash do executável em uso = hash do manifesto.** O SHA-256 do binário em operação deve ser **idêntico** ao registrado no manifesto do Stable v1. Qualquer divergência invalida o manifesto — e a Etapa 0 não fecha até a divergência ser explicada (binário diferente do inventariado, rebuild, substituição) e o manifesto corrigido. 

3. **Arquivos auxiliares, um a um.** Cada arquivo que o binário carrega na inicialização — demais arquivos de `dist/` , DLLs/bibliotecas, arquivos de dados lidos na partida — é hasheado com o **caminho resolvido pelo processo em execução** , não por suposição de caminho. O inventário registra caminho, hash e tamanho de cada um. 

4. **Ranges e packs efetivamente em uso.** Confirmar **quais** `nvt-ranges-*.json` e **qual** pack o binário vivo realmente carrega — pelo valor de configuração efetivo e, quando disponível, pela linha de log de inicialização — e hashear exatamente esses arquivos, com datas de modificação. Ranges/packs que existem no disco mas não são usados são registrados como "presentes, não em uso", não como parte do Stable. 

5. **Configurações e ambiente efetivos.** Capturar a configuração **efetiva** do processo em operação: arquivos de config lidos, variáveis de ambiente como vistas pelo processo, valores dos kill-switches em vigor. Valores operacionais são registrados; segredos, por nome e finalidade apenas (§3.9). 

6. **Dependências e ambiente.** Registrar: versão/build do sistema operacional da máquina de operação, versão do runtime (Python), versão do empacotador, versões das bibliotecas relevantes e versões dos clientes das plataformas instalados (Suprema, PPPoker, X- Poker, KKPoker) na máquina de operação. 

7. **Confronto com o repositório.** Verificar se o hash do binário em operação corresponde a algum build de commit conhecido. Se não corresponder a nenhum (o esperado para o binário de 28 Nov), registrar explicitamente "commit-fonte não identificado" e tratar a **cópia do binário como fonte de verdade** — o que empurra a Etapa 0 para a Saída B (§3.3) se o rebuild não for reproduzível. 

- **A restauração pode ser executada no ambiente original?** O drill (§3.7) deve responder com evidência, não com suposição: 

- **Ambiente original:** o drill é executado na máquina de operação (mesmo SO, mesmos caminhos ou mapeamento de caminhos documentado, mesmo runtime). Se a máquina original estiver indisponível, o drill declara o ambiente alternativo e lista **todas** as diferenças em relação ao original — e o gate avalia se a diferença invalida o teste. 

- **Dependências externas necessárias para restaurar:** sistema operacional (versão/build), runtime e empacotador (versões), clientes das plataformas (versões), acesso à rede (se necessário — e a quê), credenciais de serviços externos ( **nomes apenas** , re-inseridas por entrada segura, §3.9), e as cópias de backup (locais e verificação por re-hash). A lista é parte do procedimento de rollback documentado — uma restauração que depende de algo não listado é uma restauração não testada. 

#### **Checklist de validação do Stable v1 (cada item com passa/falha):** 

- Processo em operação identificado (caminho, PID, linha de comando) e método de hash registrado SHA-256 do executável em uso == SHA-256 do manifesto (sem divergência) Todos os arquivos auxiliares hasheados com caminhos resolvidos pelo processo Ranges e packs efetivamente em uso identificados (por config/log) e hasheados Configurações e ambiente efetivos capturados (segredos por nome apenas) 

Dependências e ambiente registrados (SO, runtime, empacotador, clientes das plataformas) 

Confronto com o repositório executado; commit-fonte identificado ou declarado "não identificado" 

- Drill de restauração executado no ambiente original (ou ambiente alternativo declarado com diferenças listadas) Dependências externas da restauração listadas e disponíveis no momento do drill 

**Critérios de aceite da Etapa 0 para este ponto:** todos os itens do checklist acima com "passa"; qualquer falha marca o Stable v1 como **"não validado"** e a Etapa 0 não fecha — o inventário é corrigido e a validação é repetida. Sem esta validação, o backup pode ser a cópia do sistema errado, e o rollback restauraria o sistema errado. 

## **4. Governança do projeto** 

### **4.1 Papéis e responsabilidades** 

|**Papel**|**Responsabilidades**|**Não faz**|
|---|---|---|
|**Eduardo**(decisor)|Decisões estratégicas; aprovação de escopo; autorização<br>de avanço de etapa, de ativação (arming), de deploy e<br>de rollback; decisão sobre as questões listadas no §8;<br>pode disparar rollback a qualquer momento (G9)|Não implementa; não revisa o próprio<br>trabalho de especificação; não é<br>substituído por nenhuma aprovação<br>automática|
|**ChatGPT**(coordenador<br>de arquitetura e<br>especificação)|Coordena a arquitetura e as especificações com o<br>Eduardo; define e aprova o comportamento estratégico<br>junto com o Eduardo; consolida especificações para<br>implementação|Não implementa código; não aprova<br>sozinho o avanço de etapa (a aprovação de<br>avanço é do Eduardo, com verificação da<br>Camille)|
|**Claude**<br>(implementador)|Diagnóstico técnico; planejamento de implementação;<br>reescrita de especificações com o diff esperado;<br>desenvolvimento**autorizado**; execução de testes<br>autorizados; apresentação de evidências|Não toca em código antes da revisão da<br>Camille; não se auto-aprova; não declara<br>uma etapa "pronta" — declara "conclusão<br>técnica", que é uma alegação a ser<br>verificada|
|**Camille**(revisora<br>independente / gate)|Revisão independente de arquitetura e de especificação<br>**antes**da implementação; auditoria de arquitetura;<br>validação de evidências; definição e verificação dos<br>critérios de aceite; parecer por etapa e por gate|Não implementa código; não aprova<br>avanço sozinha (a autorização é do<br>Eduardo); não valida evidência que não<br>pode verificar (declara "não verificado"<br>quando for o caso)|



### **4.2 Workflow vigente (4 passos — já acordado, reafirmado aqui como regra do plano)** 

1. **ChatGPT + Eduardo** definem e aprovam o comportamento estratégico. 

2. **Claude** reescreve a especificação e apresenta o diff esperado. 

3. **Camille** verifica se a nova especificação realmente resolve os problemas encontrados, **antes** de o Claude tocar no código. 

4. **Claude** implementa e roda os testes autorizados **somente após** a revisão da Camille. 

#### **Regras de governança que este plano acrescenta (ou explicita):** 

- **Ninguém revisa o próprio trabalho.** Quem escreve a especificação não a aprova; quem implementa não atesta os próprios testes (a evidência é verificada pela Camille a partir do artefato, não da declaração). 

- **A conclusão técnica do Claude nunca equivale à aprovação.** "Implementado e verde" é uma alegação; a etapa só avança com o pacote de evidências do §5 verificado pela Camille **e** a autorização expressa do Eduardo. 

- **Toda decisão do Eduardo é registrada** (o quê, quando, com que informação disponível). Decisões verbais ou por toque em opção são registradas no documento da etapa correspondente — como foi feito para o híbrido e para os itens 1, 2, 3-A e 3-B (ver a nota de histórico de autorizações no §1.1, que registra a decisão vigente e as anteriores substituídas). 

- **O plano é um documento vivo com controle de versão.** Mudanças neste plano (emendas, como a Saída B do §3.3) são registradas com data, motivo e aprovação do Eduardo. Nenhuma emenda silenciosa. 

- **Conflito entre papéis resolve-se a favor da segurança.** Se a revisão da Camille e a conclusão técnica do Claude divergirem, prevalece a posição mais conservadora até que a divergência seja resolvida com evidência — nunca com pressa. 

### **4.3 Matriz de decisão (quem decide o quê)** 

|**Decisão**|**Propone**|**Verifica**||**Aprova**|
|---|---|---|---|---|
|Escopo da Fase 2 e de<br>cada etapa|ChatGPT + Claude|Camille|Eduardo||



|**Decisão**|**Propone**|**Verifica**|**Aprova**|
|---|---|---|---|
|Especificação técnica de<br>uma etapa|Claude (coord.<br>ChatGPT)|Camille (antes da<br>implementação)|Eduardo (implícito no gate de avanço, se a<br>especificação mudar o escopo)|
|Avanço de uma etapa<br>para a próxima|Claude (declara<br>conclusão técnica)|Camille (pacote de<br>evidências, §5)|Eduardo (autorização expressa)|
|Arming (flip para<br>armado)|Claude (com o relatório<br>de go/no-go)|Camille (confronto com<br>limiares pré-registrados)|**Eduardo, exclusivamente**|
|Deploy / promoção a<br>Stable v2|Claude|Camille|**Eduardo, exclusivamente**|
|Rollback|Qualquer papel (ao<br>detectar um gatilho)|Camille (verificação pós-<br>rollback)|Eduardo (ou execução imediata por<br>G1/G2/G9, com comunicação imediata — G2<br>no sentido redefinido do §3.8)|
|Classificação de<br>proveniência do legado|Claude|Camille|Eduardo|
|Limiares de go/no-go e<br>de rollback|Claude/ChatGPT|Camille|Eduardo|
|Exclusão de dados /||||
|fusão de identidades<br>por nick|Claude|Camille|Eduardo (caso a caso, quando exigido)|



## **5. Controle de etapas — nenhuma etapa avança automaticamente** 

### **5.1 O gate de etapa (o que cada gate exige)** 

Toda etapa — da Etapa 0 à 2.6 — só é considerada concluída quando o seu **pacote de evidências** está completo e verificado. O pacote é o mesmo **em estrutura** para todas as etapas, mas cada elemento é aplicado **conforme a natureza da entrega** (§5.1.1), com o conteúdo específico de cada uma definido no seu critério de aceite (§2 e §3.8): 

|**#**|**Elemento do pacote**|**Exigência**|
|---|---|---|
|E1|**Diff versionado**|Branch + commit SHA completo; o diff é o que foi revisado — não a working tree|
|E2|**Evidência de teste de**<br>**checkout limpo**|Saída real de teste (PASS/FAIL/SKIP com contagens) executada a partir de checkout limpo do<br>commit E1; 0 skips sem explicação; a aritmética confere (PASS + FAIL + SKIP = coletados)|
|||Suíte completa com os packs a partir de checkout limpo; P0.1–P0.5 e Proposta 4 preservados; as|
|E3|**Regressão completa**|5 falhas pré-existentes inalteradas (qualquer falha nova é explicada e ticketada, ou a etapa não<br>avança)|
|E4|**Revisão escrita da**<br>**Camille**|Parecer por etapa (o que foi verificado, o que não foi, ressalvas) — a revisão é o documento do<br>gate, não um "ok" verbal|
|E5|**Autorização expressa**<br>**do Eduardo**|Registro da autorização (o quê, quando); sem ela, a etapa não avança, mesmo com E1–E4<br>completos|
|E6|**Manifesto atualizado**|Se a etapa tocou artefatos do Stable ou criou novos artefatos de dados/código, o manifesto (§3.3)<br>é atualizado e re-verificado|



#### **Regras do gate:** 

**A ausência de um elemento não é suprida pelos demais.** Sem E2, não há "aprovação condicional" — há "etapa não concluída". **Evidência de working tree não é evidência.** A lição da Fase 1 (§9 da revisão final) é regra aqui: saída de teste produzida numa working tree com arquivos não commitados é registrada como tal e **não** satisfaz E2/E3. 

- **Declaração sem artefato não é evidência.** "50 testes passando" sem o arquivo versionado e sem a saída é uma alegação — e é registrada como alegação, não como fato (é exatamente o estado atual dos itens 2/3-A: alegações a verificar, §9; o item 1 não será implementado e o item 3-B não está autorizado — ver §1.1). 

**O gate tem duas assinaturas:** verificação (Camille) + autorização (Eduardo). Uma sem a outra não abre a próxima etapa. 

- **O gate é registrado.** Cada gate gera um registro (etapa, data, pacote, parecer, autorização) arquivado junto aos documentos do projeto. 

### **5.1.1 Aplicabilidade de E1–E6 por natureza da entrega** 

E1–E6 não são exigidos de forma idêntica em todas as etapas: um diff de código ou uma regressão de software só são exigidos quando há código ou software a verificar. A regra é por **natureza da entrega** , não por etapa — e etapas mistas aplicam a regra **por entrega** , não por etapa inteira. 

|**Natureza da**<br>**entrega**|**Exemplos**|**E1 (diff**<br>**versionado)**|**E2 (teste de**<br>**checkout**<br>**limpo)**|**E3**<br>**(regressão**<br>**completa)**|**E4 (revisão da**<br>**Camille)**|**E5**<br>**(autorização**<br>**do Eduardo)**|**E6**<br>**(manifes**<br>**atualizad**|
|---|---|---|---|---|---|---|---|
|**Documental**<br>— a entrega é<br>um<br>documento,<br>especificação,<br>parecer ou<br>relatório|2.0 (inventário,<br>esquema,<br>parecer de<br>termos,<br>declaração de<br>escopo,<br>políticas);<br>especificação de<br>rótulos da 2.4<br>(antes da<br>implementação);<br>partes<br>documentais da<br>Etapa 0<br>(inventário,<br>manifesto,<br>procedimento de<br>rollback)|**Exigido**<br>**como**<br>**documento**<br>**versionado**<br>(commit<br>SHA do<br>documento)<br>— diff**de**<br>**código não**<br>**é exigido**|**N/A**— não<br>há software<br>a executar;<br>a<br>verificação<br>equivalente<br>é a E4<br>(revisão do<br>documento)<br>+ confronto<br>das citações<br>com as<br>fontes|**N/A**— não<br>há suíte a<br>rodar; a<br>regressão é<br>exigida no<br>gate da<br>etapa de<br>código que<br>implementar<br>o que o<br>documento<br>especifica|**Exigido —**<br>**verificação**<br>**principal.**A<br>Camille verifica os<br>artefatos<br>adequados à<br>etapa:<br>completude do<br>documento,<br>correção das<br>citações<br>(confrontadas<br>com os<br>arquivos/commits<br>citados),<br>consistência com<br>o plano e com as<br>fontes|**Exigido —**<br>**universal**|**N/A**, salvo<br>a etapa tiv<br>tocado<br>artefato do<br>Stable ou<br>criado nov<br>artefato de<br>dados/cód<br>(nesse cas<br>exigido)|
|**Código/dados**<br>— a entrega<br>altera código,<br>dados ou o<br>sistema vivo|2.1–2.6<br>(implementação);<br>partes de<br>execução da<br>Etapa 0 (rebuild<br>de teste, drill,<br>alterações de<br>isolamento)|**Exigido**— o<br>diff é o que<br>foi revisado,<br>não a<br>working<br>tree|**Exigido**—<br>saída real<br>de checkout<br>limpo, 0<br>skips sem<br>explicação,<br>aritmética<br>conferida|**Exigido**—<br>suíte<br>completa<br>com packs,<br>P0.1–P0.5 +<br>P4<br>preservados,<br>5 falhas<br>inalteradas|**Exigido**|**Exigido —**<br>**universal**|**Exigido**<br>quando a<br>etapa toco<br>artefato do<br>Stable ou<br>criou novo<br>artefato; c<br>contrário,<br>N/A com<br>justificativa|
|**Mista**— a<br>etapa tem<br>entregas dos<br>dois tipos|Etapa 0<br>(documental +<br>execução); 2.3<br>(especificação +<br>estimador); 2.5<br>(harness +<br>exposição)|O pacote do<br>gate é<br>**partido por**<br>**entrega**:<br>cada<br>entrega<br>mapeia para<br>seus itens;<br>itens não<br>pertinentes<br>a uma<br>entrega são<br>marcados<br>**N/A com**<br>**justificativa**<br>**registrada**<br>no registro<br>do gate|Idem|Idem|**Exigido**para<br>todas as entregas|**Exigido —**<br>**universal**|Por entreg<br>conforme<br>linha acim|



#### **Regras de aplicabilidade:** 

**N/A sem justificativa é elemento ausente.** Um item marcado N/A precisa da justificativa registrada no registro do gate ("E2 N/A — etapa documental, sem software executável"). N/A sem justificativa é tratado como pacote incompleto, e o gate não abre. **Nada aqui enfraquece as exigências das etapas que tocam código ou dados vivos.** Qualquer parte de qualquer etapa que altere código, dados ou o sistema vivo mantém E1–E3 e E6 como escritos na tabela do §5.1. A aplicabilidade só retira exigências sem pertinência — nunca exigências pertinentes. 

- **A Camille verifica os artefatos adequados àquela etapa.** Numa etapa documental, ela verifica o documento (conteúdo, citações, consistência) — não uma saída de teste que não existe. Numa etapa de código/dados, ela verifica o diff, a saída de teste e a regressão — não apenas o documento que os descreve. O parecer do gate (E4) declara explicitamente quais artefatos foram verificados e quais itens foram marcados N/A com qual justificativa. 

- **O caso principal é a 2.0.** A 2.0 é documental: seu pacote é E1 (documentos versionados), E4 e E5; E2 e E3 são N/A com justificativa; E6 é N/A (a 2.0 não toca artefato do Stable). Ver a nota nos critérios de aceite da 2.0 (§2). 

### **5.2 O que acontece quando um gate falha** 

- A etapa **não avança** ; o trabalho volta para correção, com a lista do que falta registrada pela Camille. 

- Se a falha for de segurança (G1, G2 — G2 no sentido redefinido do §3.8: influência indevida ou violação do isolamento) ou de integridade de dados (G6), dispara-se o gatilho de rollback correspondente (§3.8) — o gate falho não é apenas "adiado", é tratado como incidente. 

- Três falhas consecutivas no mesmo gate (ou a mesma falha reaparecendo após correção) disparam uma **revisão do plano** : a etapa é re-especificada (workflow §4.2) antes de nova tentativa. Repetir a mesma implementação esperando resultado diferente não é um método. 

### **5.3 Gates do plano (sequência)** 

|**Gate**|**Etapa que fecha**|**O que autoriza**|
|---|---|---|
|G-0|Etapa 0 (backup/rollback)|A existência de um Stable restaurável; abre a 2.1 (a 2.0 pode correr em paralelo)|
|G-<br>2.0|2.0 Fundamentos|O inventário, o esquema, o baseline, a classificação de proveniência, o parecer de<br>termos e o escopo; abre a 2.1 e a 2.2|
|G-<br>2.1|2.1 Captura|A captura como fonte confiável; abre a 2.3 (a 2.2 pode correr em paralelo com interface<br>congelada)|
|G-<br>2.2|2.2<br>Identidade/armazenamento|O Store e o registro como base confiável; abre a 2.3|
|G-<br>2.3|2.3 Motor estatístico|O estimador e o prior v1; abre a 2.4|
|G-<br>2.4|2.4 Perfis|Os perfis como artefato confiável; abre a 2.5|
|G-<br>2.5|2.5 Sombra|A sombra como instrumento de medição válido; abre a 2.6 (e fixa os limiares pré-<br>registrados de go/no-go)|
|G-<br>2.6|2.6 Validação|O relatório de go/no-go;**não**autoriza o armado — o armado é decisão separada do<br>Eduardo, com o plano de arming escalonado|
|G-S2|Promoção a Stable v2|O rebuild de<br>`aa1d124`como novo Stable (deploy) — gate separado, fora da Fase 2, com<br>autorização própria|



## **6. Segurança operacional** 

### **6.1 Regras que não mudam durante a Fase 2** 

1. **Nenhuma decisão real é alterada durante toda a Fase 2 (etapas 2.0–2.6).** A inteligência nova é observada e medida; não decide. A única decisão que o perfil pode influenciar em produção é a que o Eduardo autorizar no armado — e o armado não faz parte do aceite da Fase 2. 

2. **Nenhum gate de segurança da Fase 1 pode ser enfraquecido.** `decision_contract` , `commit_authority` , `_is_premium_cards` e os fixes P0.1–P0.5 e a Proposta 4 são intocáveis nesta fase. Qualquer conflito entre um ajuste de perfil e um fix da Fase 1 resolve-se **a favor do fix** . Qualquer diff que toque esses arquivos é, por definição, fora do escopo da Fase 2 e exige re-planejamento e nova autorização. 

3. **Kill-switches em todas as camadas, no padrão** **`off → shadow → armed` .** `NVT_OBSERVE` (captura), `NVT_OPPONENT_INTEL` (novo) e `NVT_VILLAIN_STATS` (legado, mantido). Todo acionamento de kill-switch — manual ou automático — **registra um evento de log** . 

Silêncio é proibido (lição dos riscos 2 e 3 da Fase 1). Aposentadoria do caminho legado ( `NVT_VILLAIN_STATS` ) é decisão do Eduardo, no gate da 2.6 ou depois — não é feita silenciosamente. 

4. **Falha de camada cai para o seguro, com log.** Falha de captura → perde-se no máximo a observação da mão. Falha de leitura do Store → snapshot vazio → base. Falha de perfil → perfil neutro (prior). Falha no advisor → estratégia base, com `caveat` registrado (ex.: `PROFILE_UNAVAILABLE` ). **Os fallbacks de perfil neutro e de** **`PROFILE_UNAVAILABLE` descrevem exclusivamente um eventual modo armado futuro — não a Fase 2.** Durante a Fase 2, qualquer falha de perfil ou de sombra afeta somente o processo de 

sombra e seus logs: a decisão real permanece completamente independente, recebendo exclusivamente a saída-base, sem fallback de perfil e sem `caveat` de perfil. Nenhuma falha de camada da Fase 2 pode produzir uma decisão pior que a base, nem uma decisão sem registro. 

5. **Snapshot congelado por mão.** O perfil não muda no meio da mão. Atualização entre mãos, a partir do log. Nenhum feedback em tempo real. 

6. **Ajuste exploratório é entrada, não override — possibilidade arquitetural futura, não mecanismo da Fase 2.** A integração do perfil ao advisor — o perfil entrando como parâmetro nas funções existentes do advisor, dentro de tetos definidos por constante — é uma possibilidade arquitetural de fase posterior, condicionada a planejamento próprio e a autorização específica do Eduardo. Durante a Fase 2, não haverá implementação nem conexão desse mecanismo ao caminho real de decisão: o perfil não entra no advisor de forma alguma. A única execução com perfil será paralela, isolada e exclusivamente em sombra, conforme o item 8. Quando e se essa integração vier a ser proposta, ela seguirá os mesmos limites aqui descritos: não cria novos caminhos de execução que contornem os gates, não altera `_is_premium_cards` nem o carve-out, e não usa rótulo como entrada direta de decisão (a decisão usa taxas com intervalo, nunca a palavra do rótulo). 

7. **Nenhuma validação com dinheiro real durante a Fase 2 — mesmo mediante autorização operacional.** A validação é sintético + replay + sombra. Dinheiro real como instrumento de teste **não** é uma opção nesta fase, por nenhuma autorização: qualquer teste desse tipo exigirá planejamento e autorização em fase posterior (ver D13). O armado escalonado (§6.2) não é validação — é operação posterior ao go/no-go, decidida separadamente (D8), e não é instrumento de teste da inteligência. 

8. **Sombra isolada: durante toda a Fase 2, o perfil só é calculado em caminho paralelo de sombra.** A decisão executada continua recebendo **exclusivamente a saída-base** do advisor. Nenhum parâmetro de perfil — taxa, intervalo, rótulo, snapshot ou ajuste — pode chegar ao caminho real do advisor, nem como entrada, nem como importação, nem como estado compartilhado. Operacionalmente, "caminho paralelo de sombra" significa: (a) o cálculo de perfil e de sombra vive em módulo/processo separado do caminho de decisão, sem estado mutável compartilhado com ele — nenhuma variável, cache, arquivo ou tabela escrita pelo caminho de sombra e lida pelo caminho de decisão; (b) a saída de sombra é escrita **apenas** em logs de sombra, separados dos logs de decisão (§3.5); (c) o caminho real do advisor **não importa nem chama** o módulo de perfil/sombra — a única comunicação é o log de sombra, de leitura posterior e fora do tick; (d) qualquer exceção ou atraso no caminho de sombra é descartado sem afetar a decisão viva (§2, 2.5). **Verificação:** revisão de código do caminho de decisão (nenhuma referência ao módulo de perfil/sombra) + confronto do log de decisão (as decisões executadas registradas contêm apenas entradas-base, sem caveats de perfil) + teste de injeção de erro no caminho de sombra (decisão-base inalterada, erro logado). **Relação com o G2:** esta regra é a contraparte preventiva do G2 (§3.8) — o G2 define o incidente (influência indevida comprovada ou violação do isolamento) e a resposta; esta regra define a construção que deve impedir que o incidente aconteça. Qualquer violação desta regra é, por definição, um incidente G2. (O item 6 descreve o mecanismo de integração para o modo armado futuro; durante a Fase 2 esse mecanismo não é ligado — o perfil não entra no advisor de forma alguma.) 

### **6.2 Arming escalonado (canário) — como o armado acontece, quando acontecer** 

O armado não é um flip único. Quando (e se) o Eduardo decidir armar, após o go/no-go da 2.6, a ativação segue o **plano de arming escalonado** entregue na 2.6: 

1. **Piloto:** uma mesa, uma plataforma (a piloto da 2.0), com observação contínua e rollback imediato se qualquer gatilho (§3.8) disparar. 

2. **Observação:** período definido no plano de arming (proposta: no mínimo 5 sessões sem incidentes) antes de qualquer expansão. 

3. **Expansão por estágio:** uma plataforma por vez, com o mesmo critério de observação. Cada expansão é autorizada pelo Eduardo. 

4. **Rollback imediato em qualquer estágio** se um gatilho disparar — o arming escalonado só funciona se o rollback for rápido, e o rollback só é rápido se o drill estiver recente (§3.7). 

### **6.3 O que a Fase 2 NÃO entrega em produção (reafirmado)** 

A Fase 2 termina em **sombra** . O modo `armed` para ajustes de perfil é uma decisão posterior, com critério próprio (limiares préregistrados, §2 etapa 2.6), e não faz parte do aceite da Fase 2. No blueprint, a integração viva é a **Fase 4** — a Fase 2 entrega a integração **pronta e validada em sombra** ; o flip para armado é um ato de governo, não de código. Prometer a Fase 4 dentro da Fase 2 seria prometer o veredito antes da evidência. 

## **7. Riscos — consolidados (arquitetura original + novos riscos deste plano)** 

Os riscos R1–R15 são os da arquitetura original (§9), mantidos e referenciados; os riscos N1–N7 são novos, introduzidos pela revisão (backup/rollback, sequenciamento e governança). A severidade é a da arquitetura original onde aplicável. 

|**#**|**Risco**|**Sev.**|**Mitigação (neste plano)**|
|---|---|---|---|
|R1|Identidade instável entre<br>plataformas/sessões|Alta|Chave<br>`(plataforma, clube, id)` ; nick como dica com escore;<br>casamento por nick nunca cria identidade sozinho; taxa de erro medida<br>em amostra rotulada (§2, 2.2)|



|**#**|**Risco**|**Sev.**|**Mitigação (neste plano)**|
|---|---|---|---|
|R2|Contaminação por captura parcial|Alta|Marca de completude;<br>`partial`não gera oportunidades afetadas;<br>`corrupted`em quarentena; cobertura por sessão (§2, 2.1)|
|R3|Overfitting a amostras pequenas|Alta|Encolhimento + Wilson sobre n efetivo + portas de uso; regra de ouro<br>do intervalo (§2, 2.3)|
|R4|Ajustes exploratórios pioram o EV|Alta|Sombra primeiro; A/B em replay com resultado registrado; teto de<br>ajuste; rollback por kill-switch; armado só com go/no-go (§6)|
|R5|Deriva de perfil|Média|Decaimento +<br>`recent`vs<br>`lifetime`+ marca de staleness (§2, 2.4)|
|R6|Latência|Média|Baseline na máquina de operação (2.0); orçamento de 5 ms p95; nada<br>de I/O no tick; fila limitada (§2, 2.5)|
|R7|Proveniência do<br>`exploit_db`<br>legado|Média|Auditoria na 2.0 com classificação (aprovado / referência / quarentena);<br>legado como referência separada, nunca em<br>`player_stats`(§2, 2.2)|
|R8|Anti-colisão NVT|Média|`is_nvt`só por ID numérico; protocolo do blueprint; teste específico|
|R9|Regras das plataformas e<br>integridade do jogo|Alta (não-<br>técnica)|**Parecer de termos por plataforma como entrega da 2.0**; captura<br>desligada por configuração onde for proibido (§2, 2.0; decisão D6)|
|R10|Confundir HUD com inteligência|Média|HUD fora do escopo da Fase 2 (decisão D9)|
|R11|Detecção de bots|Média|Não classificar bots na Fase 2 — no máximo registrar indicadores, sem<br>rótulo e sem ação|
|R12|Volume e crescimento de dados|Baixa|Retenção definida na 2.0 (proposta: eventos brutos 90 dias, agregados<br>permanentes); particionamento por mês; política de exclusão (§2, 2.0)|
|R13|Regressão silenciosa (SKIP sem<br>falhar)|Média|Testes pack-free; contagem de skips em toda execução;**evidências**<br>**somente de checkout limpo**(§5)|
|R14|Dependência do operador (mapa<br>seat→ID manual)|Média|Mapa manual marcado como fonte de baixa confiança; migração para<br>feed automático é pré-requisito do armado|
|R15|Interação com os riscos abertos<br>da Fase 1|Média|Novas camadas falham para o seguro**com log**; ajustes pós-flop em<br>bolha/FT conservadores até a Fase 5|
||**Stable não reconstruível**|||
|**N1**|**(procedimento de build**<br>**desconhecido ou não**<br>**reproduzível)**|**Alta**|Etapa 0 prova o rebuild (Saída A) ou declara a Saída B com emenda e<br>dupla cópia de binário (§3.3)|
|**N2**|**Rollback que nunca foi testado**|**Alta**|Drill real obrigatório na Etapa 0 e repetido antes de cada substituição<br>operacional (§3.7)|
||**Fase 2 construída sobre código**||Base da Fase 2 é<br>`aa1d124` ; os itens 2 e 3-A do híbrido aterrissam|
|**N3**|**não versionado nem revisado**<br>**(híbrido)**|**Alta**|separadamente após revisão de diff + regressão (decisão D1, §9). O item<br>1 não será implementado e o item 3-B não está autorizado (§1.1).|
|**N4**|**Contaminação do Stable por**<br>**escrita do Next (falha de**<br>**isolamento)**|**Alta**|Isolamento por diretório/branch/binário/banco/env/log; escrita cruzada<br>é incidente com gate bloqueado (§3.5)|
|**N5**|**Dados do Next fundidos de**<br>**volta ao Stable no rollback**|**Média**|Regra explícita: dados do Next são descartados ou quarentenados,<br>nunca fundidos silenciosamente (§3.7)|
|**N6**|**Go/no-go decidido após ver os**<br>**dados (racionalização post-hoc)**|**Média**|Limiares pré-registrados antes da sombra; relatório confronta resultado<br>com limiar (§2, 2.6)|
|**N7**|**Pressão por resultado visível**<br>**empurra o armado antes da**<br>**medição**|**Alta (não-**<br>**técnica)**|Gates de duas assinaturas; nenhuma etapa auto-avança; o armado é<br>decisão do Eduardo, não passo de código (§4, §5, §6)|



**O maior risco, na avaliação desta revisão:** continua sendo o de **sequência** (já apontado na arquitetura original, §11.4) — agora com uma forma concreta: a tentação de começar a captura e o perfilamento antes de existir um Stable restaurável, porque "o backup pode ser feito depois". Não pode. A Etapa 0 é o que torna todos os outros riscos gerenciáveis: sem rollback testado, cada risco acima é um risco sem saída. 

## **8. Decisões que dependem do Eduardo (lista explícita)** 

Nenhuma das decisões abaixo é tomada por este plano. O plano propõe, fundamenta e recomenda; o Eduardo decide — e a decisão é registrada com data e contexto. 

|**#**|**Decisão**|**Opções**|**Recomendação deste plano**|**Quando**|
|---|---|---|---|---|
|D1|**Definição de**<br>**Stable e base da**<br>**Fase 2**|(a) Fase 2 parte de<br>`aa1d124` ; os<br>itens 2 e 3-A do híbrido aterrissam<br>separadamente após revisão de diff<br>+ regressão; (b) aguardar os itens 2<br>e 3-A versionados e partir do tip<br>híbrido|**(a)**— a Fase 2 não pode<br>construir sobre código não<br>versionado e não revisado; o<br>atraso de (b) é o preço da<br>proveniência|Antes da Etapa 0 (a<br>Etapa 0 inventaria os<br>dois estados, mas a<br>branch da Fase 2<br>depende desta<br>decisão)|
|D2|**Promoção de**<br>**`aa1d124` a Stable**<br>**v2 (deploy)**|Autorizar o rebuild + validação em<br>sombra; ou manter o binário de 28<br>Nov como Stable|**Não decidir neste plano**— a<br>decisão é do gate G-S2, após o<br>rebuild e a validação; este plano<br>apenas prepara o caminho|Gate G-S2, após a<br>Etapa 0|
|D3|**Destino do**<br>**`exploit_db` legado**|(a) referência apenas; (b) prior fraco<br>(se a auditoria aprovar); (c)<br>quarentena|**(a) como padrão; (b) somente**<br>**se a auditoria da 2.0 classificar**<br>**como "aprovado como fonte"**|Gate da 2.0<br>(classificação de<br>proveniência)|
|D4|**Escopo:**<br>**plataforma piloto**<br>**e expansão**|Suprema primeiro; ou outra<br>plataforma; ou várias de uma vez|**Suprema primeiro**(é a que está<br>em operação; é onde a sombra<br>é mensurável)|Gate da 2.0 (declaração<br>de escopo)|
|D5|**Local da segunda**<br>**cópia de backup**|HD externo; Google Drive (conta<br>conectada); outro|A decidir pelo Eduardo (o plano<br>exige duas cópias; o local é<br>escolha dele)|Gate da Etapa 0|
|D6|**Termos das**<br>**plataformas**|Se uma plataforma proibir<br>observação/banco de oponentes:<br>desligar a captura nela; ou buscar<br>esclarecimento; ou não operar nela|**Desligar por configuração**<br>onde for proibido; não operar<br>em zona cinzenta sem parecer|Gate da 2.0 (parecer de<br>termos)|
|D7|**Limiares de go/no-**<br>**go (valores)**|Proposta do Claude/ChatGPT, a<br>aprovar|Os limiares são propostos na<br>especificação da 2.5 e<br>aprovados no gate da 2.5,**antes**<br>de a sombra começar|Gate da 2.5|
|D8|**Arming (e seu**<br>**escalonamento)**|Armar / não armar; piloto de uma<br>mesa; expansão por estágio|**Só após o go/no-go da 2.6**, e<br>escalonado (canário) — nunca<br>big bang|Após o gate da 2.6|
|D9|**HUD**|Dentro ou fora da Fase 2|**Fora**(decisão já tomada na<br>arquitetura original; confirmar)|Gate da 2.0|
|D10|**Classificação de**<br>**bots**|Registrar indicadores / classificar /<br>não tocar|**Não classificar na Fase 2**(no<br>máximo indicadores, sem rótulo<br>e sem ação)|Gate da 2.0|
|D11|**Retenção de**<br>**eventos brutos e**<br>**exclusão**|Proposta: 90 dias; outro prazo|**90 dias como proposta**, com<br>procedimento de exclusão por<br>jogador|Gate da 2.0|
|D12|**Valores dos**<br>**gatilhos de**<br>**rollback**|Propostas do §3.8 (ex.: divergência<br>>10%, latência +20%)|Os valores do §3.8 são<br>propostas; o Eduardo os<br>confirma ou ajusta|Gate da Etapa 0|
|D13|**Validação com**<br>**dinheiro real**|Não haverá validação com dinheiro<br>real durante a Fase 2 — mesmo<br>mediante autorização operacional|**Proibido nesta fase**— a<br>validação é sintético + replay +<br>sombra; qualquer teste com<br>dinheiro real exigirá<br>planejamento e autorização em<br>fase posterior (ver §6.1 item 7)|Se surgir a proposta, é<br>recusada nesta fase e<br>registrada para<br>planejamento<br>posterior|



**9. Sequência de execução** 

#### **Ordem (com dependências):** 

```
Etapa 0 (backup/rollback) ──────────────┐
                                        │ pré-requisito de tudo que toca o vivo
2.0 (fundamentos) ─────┐                │
   (pode correr em paralelo com a 0)    │
        ▼                               ▼
2.1 (captura) + 2.2 (identidade/armazenamento) — em paralelo, interface de eventos congelada na 2.0
        ▼
2.3 (motor estatístico + prior v1 bootstrap)
        ▼
2.4 (perfis e classificação — especificação de rótulos revisada ANTES da implementação)
        ▼
2.5 (integração em sombra — limiares de go/no-go pré-registrados no gate)
        ▼
2.6 (validação e go/no-go — relatório ao Eduardo; armado é decisão separada)
        │
        ├──► (se go) plano de arming escalonado (piloto → observação → expansão)
        └──► (se no-go) registro do motivo, correção e nova rodada — sem atalho
Em paralelo, fora da linha da Fase 2:
  Híbrido (itens 2 e 3-A): versionar → revisão de diff pela Camille → regressão
  com packs + apresentação dos 50 testes → merge na base da Fase 2 (somente após os gates próprios).
  Item 1: NÃO IMPLEMENTAR (proteção P4 preservada). Item 3-B: NÃO AUTORIZADO.
  Rebuild de aa1d124 → suíte de checkout limpo → validação em sombra → gate G-S2
  (promoção a Stable v2 — autorização separada do Eduardo).
```

#### **Regras de sequência:** 

Nenhuma etapa começa antes de a anterior ter seu gate aprovado (§5). 

- A 2.5 não começa antes de a 2.3 ter priors medidos — sem prior, o encolhimento não existe (já estabelecido na arquitetura original). A 2.1 não abre sem a Etapa 0 (gate G-0) e sem o parecer de termos da 2.0. 

- Os itens 2 e 3-A do híbrido não são pré-requisito da Fase 2, mas são pré-requisito da **base** sobre a qual a Fase 2 constrói se a decisão D1 for (b). Se D1 for (a) — recomendado —, os itens 2 e 3-A correm em paralelo e aterrissam quando estiverem prontos, sem bloquear a 2.0–2.2. 

Se qualquer gate falhar três vezes consecutivas, a etapa é re-especificada (§5.2) — não se repete a mesma tentativa. 

**Estimativas de esforço e calendário:** este plano **não** inventa prazos. A arquitetura original dá esforços relativos (2.0 baixo; 2.1 alto; 2.2 médio; 2.3 alto; 2.4 médio; 2.5 médio; 2.6 médio) — e o plano exige que Claude/ChatGPT apresentem estimativas de calendário por etapa no gate da 2.0, com base no inventário real. Prometer data antes do inventário seria prometer no escuro. 

## **10. Parecer independente — APROVAR COM RESSALVAS** 

**Parecer reapresentado na v3** (após os quatro ajustes pontuais determinados pelo Eduardo — ver changelog da v3): o veredito é o mesmo da v1 e da v2. Os ajustes não mudam nenhuma premissa estrutural: a sombra isolada (§6.1 item 8) explicita o que o plano já pressupunha (a Fase 2 termina em sombra, sem tocar a decisão executada) e dá a ele forma verificável; a proibição de validação com dinheiro real (§6.1 item 7, D13, §0) fecha uma exceção que o texto anterior deixava implícita; a aplicabilidade de E1–E6 por natureza da entrega (§5.1.1) corrige uma exigência desproporcional das etapas documentais sem enfraquecer nenhuma exigência das etapas de código/dados; e a sequência obrigatória da Etapa 0 (§3.0) explicita a ordem que o plano já impunha por dependência (nada que modifique o vivo antes do backup validado e do drill). As ressalvas abaixo permanecem exatamente as da v2 — nenhuma foi resolvida por estes ajustes, porque são condições de execução, não de redação. 

#### **Veredito proposto: APROVAR COM RESSALVAS o plano mestre revisado da Fase 2.** 

**Por que aprovar:** a arquitetura original já era tecnicamente sólida — quatro camadas, metodologia de confiança correta, sombra antes de armado, honestidade sobre as limitações do A/B. Esta revisão não encontrou defeito de direção em nenhuma etapa (nenhum REESCREVER no §2) e fechou as lacunas que a tornavam inexecutável como plano: a ausência total de backup/rollback, a indefinição do ponto de partida (binário vivo vs. código aprovado), a migração vaga do legado, a cobertura inmedível, a ausência de governança e de gates. Com as correções do §2 e a Etapa 0 do §3, o plano é executável, verificável e honesto sobre o que não sabe. As fronteiras com as Fases 3 e 4 do blueprint estão explicitadas, e a Fase 2 termina onde deve terminar: em sombra, com um relatório de go/no-go — não com um flip para armado. 

#### **Ressalvas (condições de execução — não defeitos do plano):** 

1. **A Etapa 0 precisa provar que o Stable é reconstruível (Saída A, §3.3).** O procedimento de build do `dist/Henrique` não está documentado e o commit-fonte do binário de 28 Nov não está identificado. Se o rebuild não for reproduzível, o plano deve ser **emendado** (rollback apenas por cópia de binário, com dupla cópia) e **re-aprovado** pelo Eduardo antes de a Fase 2 avançar para o trabalho vivo. A Etapa 0 não é "completa" na Saída B sem essa emenda explícita. 

2. **A decisão D1 (base da Fase 2) precisa ser confirmada antes da Etapa 0 terminar.** A recomendação é partir de `aa1d124` com os itens 2 e 3-A do híbrido aterrissando separadamente; se o Eduardo escolher aguardar o tip híbrido (itens 2 e 3-A versionados), o cronograma muda — e o plano é atualizado de acordo, não executado na versão errada. 

3. **Os números dos limiares (go/no-go e gatilhos de rollback) não estão neste plano.** O plano fixa os mecanismos (pré-registro, gatilhos, valores a aprovar nos gates) mas não os valores — porque os valores exigem o inventário e o baseline da 2.0/Etapa 0. Eles são aprovados nos gates da Etapa 0 (D12) e da 2.5 (D7). Até lá, são propostas, não compromissos. 

4. **A proveniência do** **`exploit_db` pode voltar como "desconhecida".** O plano trata esse caso (referência apenas, nunca estatística), mas isso reduz o prior v1 a um bootstrap — e a limitação deve ficar registrada no gate da 2.0, não descoberta depois. 

5. **Várias verificações factuais não puderam ser feitas neste ambiente** (Apêndice C): o estado vivo da branch via `gh` (não autenticado), o código local do Claude (itens 2/3-A e o resolvedor `_resolve_fallback_spot` ), o conteúdo de `villain_strategy.py` , o comportamento do loop de captura sem o hero, o baseline de latência e os termos das plataformas. O plano atribui cada uma delas a uma etapa com responsável e critério — mas o plano, por si só, não as verifica. 

**O que mudaria o veredito para REPROVAR:** se o Eduardo rejeitar as premissas estruturais do plano — a Etapa 0 como pré-requisito, o isolamento Stable/Next, os gates de duas assinaturas, ou a regra de que a conclusão técnica do Claude não equivale à aprovação. Sem essas premissas, o plano não é o plano — e uma Fase 2 sem rollback testado e sem gates é exatamente o padrão que deixou o exploit morto em produção e a evidência da Fase 1 presa à working tree do autor. 

**O que mudaria o veredito para APROVAR sem ressalvas:** a Etapa 0 concluída com Saída A (rebuild provado), a decisão D1 confirmada, e a primeira rodada de evidências de checkout limpo entregue. Isto é: as ressalvas se dissolvem com a execução da Etapa 0 — que é precisamente o motivo de ela existir. 

**Próximo passo (após a aprovação deste plano pelo Eduardo e pelo ChatGPT):** Claude apresenta a especificação da Etapa 0 (inventário + manifesto + procedimento de rollback + plano do drill) com o diff esperado — e a Camille a revisa antes de qualquer execução, seguindo o workflow do §4.2. Nada é implementado antes disso. 

## **Apêndice A — Modelo do Manifesto de Backup (campos mínimos)** 

```
manifesto:
  versao: 1
  stable_id: stable-2026-11-28-binario        # ou stable-aa1d124 (v2)
  tag: stable-2026-11-28-binario
  data: 2026-12-05
  responsavel: <nome>
  codigo:
    branch: review/p0-fase1
    commit: <sha completo ou "nao identificado — binario">
    checkout_limpo: true/false
  build:
    procedimento: <caminho do documento passo a passo>
    ferramenta: <ex.: PyInstaller x.y.z>
    data_hora: <iso>
    maquina: <identificacao>
    arquivos_dist:
      - caminho: dist/Henrique
        sha256: <hash>
        tamanho_bytes: <n>
      # ... um item por arquivo de dist/
  dependencias:
    python: <versao>
    pip_freeze: <caminho do arquivo ou hash>
    empacotador: <versao>
  configuracoes:
    - caminho: <arquivo>
      sha256: <hash>
    env:
      NVT_POSFLOP_ARM: <valor>
      NVT_VILLAIN_STATS: <valor>
      # ... demais vars relevantes (valores de configs operacionais apenas)
  segredos:
    # nomes e finalidades apenas — NUNCA valores (§3.9)
    - nome: <ex.: token do servico X>
      finalidade: <...>
      referencia: <backup selado / id da referencia>
      # hash registrado: hash do conteiner selado, nunca do valor do segredo
  ranges_packs:
    - caminho: C:\Meus Projetos\Aplicativos\nvt-ranges-<...>.json
      sha256: <hash>
      modificado_em: <iso>
    packs:
      - nome: <...>
        sha256: <hash>
```

```
        localizacao: <caminho>
  dados:
    - nome: exploit_db.json
      caminho: <...>
      sha256: <hash>
      tamanho_bytes: <n>
      proveniencia: <conhecida / desconhecida / referencia>
    - nome: banco_de_maos_nvt
      caminho: <...>
      sha256: <hash>
    # ... demais arquivos de dados
  copias_backup:
    - local: <caminho da copia 1 — maquina de operacao>
      verificado_em: <iso>
      re_hash_ok: true/false
    - local: <caminho da copia 2 — fora da maquina>
      verificado_em: <iso>
      re_hash_ok: true/false
  verificacao:
    re_hash_ok: true/false
    verificado_em: <iso>
    verificado_por: <nome>
  restore_drill:
    executado_em: <iso ou "nao executado">
    resultado: <aprovado / reprovado / nao executado>
    tempo_total: <duracao medida>
    observacoes: <...>
```

## **Apêndice B — Checklist do pacote de evidências por gate (modelo)** 

**Orientação de preenchimento (§5.1.1):** marcar N/A com justificativa registrada quando o item não for pertinente à natureza da entrega. E4 e E5 são universais — nunca N/A. N/A sem justificativa é pacote incompleto. 

- E1 — Diff versionado: branch + commit SHA (link ou referência) 

- E2 — Saída de teste de checkout limpo: arquivo anexado, PASS/FAIL/SKIP com contagens, aritmética conferida, 0 skips sem explicação 

- E3 — Regressão completa com packs (checkout limpo): P0.1–P0.5 + P4 preservados; 5 falhas pré-existentes inalteradas (ou novas falhas explicadas e ticketadas) 

- E4 — Revisão escrita da Camille: parecer, o que foi verificado, o que não foi, ressalvas 

- E5 — Autorização expressa do Eduardo: registro (o quê, quando) 

- E6 — Manifesto atualizado (quando aplicável) e re-verificado por re-hash 

## **Apêndice C — Itens a verificar / pendências por falta de acesso** 

Estes itens **não** foram verificados para este plano — não por omissão, mas por falta de acesso neste ambiente. Cada um tem um responsável e uma etapa atribuídos no plano; nenhum deles bloqueia a aprovação do plano, mas todos bloqueiam o gate da etapa correspondente se não forem resolvidos. 

|**#**|**Item**|**Por que não foi**<br>**verificado**|**Quem verifica /**<br>**quando**|
|---|---|---|---|
|C1|Estado vivo da branch<br>`review/p0-fase1`(tip, commits após<br>`aa1d124` )|`gh`CLI sem<br>autenticação neste<br>ambiente; sem clone<br>local|Camille/Claude, na<br>especificação da Etapa<br>0 (via conector GitHub)|
||Código local do Claude: itens 2 e 3-A e o resolvedor|||
||`_resolve_fallback_spot` ; arquivo<br>`test_preflop_hibrido_muse.py`|Árvore local Windows,|Claude versiona|
|C2|e os "50 passed". O item 1 foi revertido à proteção P4 completa<br>(nada a versionar) e o item 3-B não foi implementado e não está<br>autorizado.|não versionada, não<br>neste workspace|(branch/commit);<br>Camille revisa o diff|
|C3|Conteúdo de<br>`villain_strategy.py`|Não inspecionado nas<br>fontes lidas (a<br>arquitetura original<br>também o lista como a<br>verificar)|Claude, na 2.0<br>(inventário)|
|C4|O<br>`HandRecorder`grava ações de todos os atores ou só do hero? O<br>loop observa sem o hero?|Não verificável sem o<br>código vivo|Claude, na 2.0/2.1<br>(inventário + teste de|



|**#**|**Item**|**Por que não foi**<br>**verificado**|**Quem verifica /**<br>**quando**|
|---|---|---|---|
||||cobertura)|
|C5|O<br>`villain_stats_shadow.apply`está ligado em algum caminho<br>vivo?|Não verificável sem o<br>código vivo|Claude, na 2.0<br>(inventário)|
|C6|Procedimento de build do<br>`dist/Henrique`e commit-fonte do<br>binário de 28 Nov|Não documentado nas<br>fontes lidas|Claude, na Etapa 0<br>(Saída A ou B, §3.3)|
|C7|Baseline de latência do tick de decisão e do loop de captura|Não medido nas fontes<br>lidas|Claude, na 2.0 (medição<br>na máquina de<br>operação)|
|C8|Proveniência do<br>`exploit_db.json`(período, plataforma, método)|Desconhecida nas<br>fontes lidas|Claude, na 2.0<br>(auditoria; classificação<br>D3)|
|C9|Formato/cobertura do banco de mãos NVT e do Hand2Note; regras<br>de dedup|Não verificados nas<br>fontes lidas|Claude, na 2.0<br>(inventário)|
|C10|Termos de cada plataforma sobre observação e banco de<br>oponentes|Não verificados nas<br>fontes lidas|Claude/ChatGPT, na 2.0<br>(parecer de termos;<br>decisão D6)|
||Existência de módulos<br>`opponent*` /<br>`population*` /<br>`player*`|A listagem usada na<br>|Claude, na 2.0 (listagem|
|C11|(listagem completa)|arquitetura original veio<br>truncada|<br>completa)|
|C12|Portas/serviços locais usados pelo sistema (para o isolamento do<br>§3.5)|Não documentado nas<br>fontes lidas|Claude, na Etapa 0<br>(inventário)|
|C13|Os 50 testes do híbrido e a regressão total com packs|Não apresentados até 5<br>Dez 2026|Claude apresenta;<br>Camille confere (§9)|



## **Apêndice D — Fontes** 

- `ARQUITETURA_FASE2_OPPONENT_INTELLIGENCE_2026-12-05.md` (Camille, 655 linhas, 11 seções + 3 apêndices) — lida integralmente; 

- revisada criticamente neste documento, não tratada como aprovada. 

- `REVISAO_FINAL_FASE1_2026-12-05.md` — lida integralmente (veredito APROVAR COM RESSALVAS @ `aa1d124` ; 7/7 pendências; achado 

- de proveniência — suíte na working tree; riscos §8.4). 

- `REVISAO_ITEM1_CORRIGIDO_2026-12-05.md` — lida integralmente (item 1 APROVAR COM RESSALVAS, não implementar o gating — 

- opção (a); caminho `vs_open_shove` ; itens 2/3-A APROVAR sem auditoria de implementação; 3-B condicional na época da revisão — decisão vigente: NÃO AUTORIZADO, ver §1.1). 

- `PLANO_HIBRIDO_CLAUDE_2026-12-05.md` — lido integralmente (base `88af749` ; itens 1, 2, 3-A/3-B; testes pack-free; regressão esperada 

- 3570 + novos). 

- `Blueprint_Henrique_AI_1.0.pdf` ( `~/workspace/user/files/` ) — seções relevantes extraídas e lidas (módulos 4, 5 e 6; fases 2, 3 e 4): 

- Fase 2 = observação e perfilamento; Fase 3 = ranges e população; Fase 4 = motor adaptativo; Módulo 5 exige amostra, jogadores, período e confiabilidade por informação. 

- Decisões do Eduardo em 5 Dez 2026 (decisão vigente comunicada às 09:01 -03, que substitui os toques em opções de 02:09 "Aprovar 1, 2, 3-A e 3-B" e 02:11 "Implementar o gating (b)"): híbrido sobre `88af749` ; item 1 (spot-gating) NÃO IMPLEMENTAR — preservar a proteção P4 original; itens 2 e 3-A manter, sujeitos à auditoria do diff; item 3-B NÃO AUTORIZADO. A aterrissagem do híbrido cobre somente os itens 2 e 3-A. Nada versionado, nada implantado. 

- Estado do GitHub: **não verificado ao vivo neste ambiente** ( `gh` sem autenticação, sem clone local). Os SHAs citados ( `aa1d124aa93d1fe96b0f304dafe8d1cd63f6e623` , `88af749806381dce166a05e993b9fae8dd4e42cf` , 

- `69cecef37dd3ab5fb6137ac81222fa3c70ab24c0` ) são os verificados nas revisões anteriores via conector GitHub e reproduzidos aqui a 

- partir delas. 

_v3 — revisão pontual dos quatro ajustes determinados pelo Eduardo; a v1 e a v2 permanecem intactas. Nenhum código foi modificado para produzir este documento. Nenhum ambiente foi alterado, nenhum teste foi executado. Nenhum push, merge ou deploy. Nenhuma execução da Fase 2 está autorizada ainda. Próximo passo: avaliação final deste plano pelo Eduardo e pelo ChatGPT; após a aprovação, decisão separada sobre a especificação da Etapa 0 (revisada pela Camille antes de qualquer execução)._ 

