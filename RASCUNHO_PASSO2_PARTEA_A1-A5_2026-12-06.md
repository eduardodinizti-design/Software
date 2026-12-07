# RASCUNHO — Passo 2 / Parte A (re-exportação dos packs): definições candidatas A-1…A-5

**Data:** 2026-12-06
**Branch:** `next/rp01-partea-rascunho` (de `5c43d7a`, tip da linhagem Passo 5 = 5C + supersessão do Muse)
**Natureza:** SÓ DOCS. Nenhuma linha de produção tocada (`preflop_advisor.py`, `hrc_ingest.py`, `promover_ranges.py` byte-idênticos à base). Este arquivo é um **rascunho de discussão**, não ordem de implementação e não spec autorizada.

> **AVISO DE AUTORIDADE.** Todas as 5 definições abaixo são **RASCUNHO PARA O EDUARDO**. Nenhum valor, limiar, executor, política de colisão, forma de hash ou critério de escopo aqui é decidido — é a candidata derivada do que os Passos 2 (R-P0-1) e 5C (R-P0-3/R-P0-5) já estabeleceram, apresentada com as opções abertas e seus trade-offs para o Eduardo ratificar. Conforme [[nvt-regra-master-sem-autonomia]] e [[nvt-autoridade-eduardo-decide]], nada aqui vira código até ele escolher.

---

## 0. Onde a Parte A se encaixa (contexto herdado, não-rascunho)

A Parte A é a **correção de dados** do defeito R-P0-1: 1.675 nós (17,5%) do pack `validados` e 72 nós do pack `deep` vieram **truncados** do HRC — mãos que deveriam ter frequência ficaram soma-0 (nem fold), com `outOfRange` == conjunto soma-0 (igualdade exata em 1.675/1.675 e 72/72). `totals` prova a perda (mediana 67,0 pontos de combos faltando no validados; 75,3 no deep) e **a maioria dos combos perdidos deveria dar CALL**. Todos os nós afetados têm `validated:true` → a flag não captura o defeito.

- **A Parte B (Passo 2) JÁ FECHOU** o *sintoma* em código: `OUT_OF_RANGE` → `ABSTAIN(ZERO_SUM_IN_EXISTING_NODE)`, de modo que o Henrique **age** (fallback por tier) em vez de fazer time-fold silencioso enquanto os packs estão quebrados. Branch `next/rp01-passo2` `418106d`. **A Parte B é a rede de segurança; a Parte A é o conserto da origem.**
- **O que já existe de proveniência (5C / R-P0-3 / R-P0-5):** manifesto B01 por `sha256` dos bytes exatos (`manifest()`, `_source_entry`), colisões B02 sem sombra silenciosa (`self.collisions`), `source_sha256` inerte ao lookup por nó, writer `_log_provenance` → `logs/proveniencia_ranges.jsonl`, e `log_provenance(known_gaps=...)` (passivo). Esses são os trilhos sobre os quais a verificação da re-exportação roda.
- **Fatos herdados que condicionam a Parte A** (todos já registrados em memória; aqui são premissa, não rascunho):
  - Reconstruir os nós a partir de `totals` é **impossível** → a re-exportação **tem de re-solvar/re-ler o HRC**, não interpolar.
  - Hashes crus locais hoje: `validados d78ad0b9…`, `deep 142090a9…`; o §2 esperava `cc2bc92a…`/`a0867955…`. O conteúdo bate 100% — a diferença é **representação/método de serialização** (reconciliação pendente da Camille).
  - Packs vivem FORA do repo, em caminho absoluto `C:\Meus Projetos\Aplicativos\nvt-ranges-{validados,deep}.json`.
  - Contagem de colisões de merge diverge: **400** no merge atual vs **437** na auditoria — **não reconciliada**.
  - A re-exportação é verificada por **hash + contagens (E1–E5)** — gates já previstos na spec externa (Eduardo/Camille).

---

## A-1 — O que a re-exportação VALIDA (invariante que ela garante)

**Definição candidata.** A re-exportação garante o **invariante de conservação de massa por classe**: para cada nó re-exportado e cada uma das 169 classes de mão, a soma de **todas** as frequências de ação (inclusive o `fold` derivado por complemento, `_derive_fold`) é `1,0` dentro de uma tolerância de arredondamento — **exceto** nas classes genuinamente fora de alcance. O corolário é a separação limpa entre dois conceitos que hoje estão fundidos: **`outOfRange` passa a significar apenas "o herói não pode segurar esta mão" (impossibilidade de cartas), nunca "a frequência foi truncada a 0"**. Nenhum slot soma-0 pode coexistir com uma classe que o solver considera alcançável.

**Opções / trade-offs (para decidir):**
- **(i) Invariante forte** — `soma == 1,0 ± ε` para toda classe não-`outOfRange`, e `outOfRange` definido independentemente pela origem (HRC/solver), não pela ausência de massa. Mais caro de verificar, mas elimina a causa-raiz (a fusão soma-0 ≡ `outOfRange`).
- **(ii) Invariante fraco** — apenas restaurar a massa perdida (os ~67 pontos de CALL faltando) e tolerar resíduo de arredondamento, sem redefinir `outOfRange`. Menos intrusivo, mas deixa viva a ambiguidade conceitual.
- **Tolerância ε [A DECIDIR]:** o item #5 do scan deu 474 vs 519 nós dependendo da faixa de resíduo ([99,9;99,99] = 516). **Eduardo precisa fixar a banda de tolerância** (ex.: `|soma−1| ≤ 1e-3`?) — sem ela não há critério binário de "nó conserta".

**Herda dos Passos 2/5C:** o conceito operacional de "soma-0 em nó existente" vem direto do Passo 2 (reason `ZERO_SUM_IN_EXISTING_NODE`) — a Parte A ataca a *causa* que a Parte B contornou. A noção de "verificado por contagens" (quantos nós deixam de violar o invariante) vem dos gates E1–E5.

> **RASCUNHO PARA O EDUARDO.** Qual invariante (forte **(i)** com redefinição de `outOfRange`, ou fraco **(ii)**), e qual a tolerância ε de soma por classe? Sem a sua escolha, "nó validado pela re-exportação" não tem critério binário.

---

## A-2 — Critério de NÓ VÁLIDO (o que entra no pack re-exportado)

**Definição candidata.** Um nó entra no pack re-exportado se e somente se: (a) satisfaz o invariante A-1; (b) carrega proveniência completa (`source_sha256`, `engineCommit`, `generatedAt`, `origin`); e (c) preserva **sem alteração** a chave de lookup (`_key_of`) e o status de validação que o nó já tinha em produção. Os 1.675 nós `validados` eram `validated:true` → a re-exportação **re-emite `validated:true` sem nova homologação**, porque é conserto de dado já homologado, não range nova (romperia a rotina do `promover_ranges.py`, onde `validated=True` só nasce do clique do operador). Os 72 nós `deep` permanecem `validated=False` (referência de estudo).

**Opções / trade-offs (para decidir):**
- **(i) Re-exportação cirúrgica** — re-exporta SÓ os 1.675 + 72 nós afetados e aplica-os sobre os packs existentes, mantendo os demais 7.877 nós (9.552−1.675) **byte-idênticos**. Menor diff, menor risco de regressão; exige provar que os não-afetados não mudaram.
- **(ii) Rebuild completo** — re-solva/re-exporta o pack inteiro do HRC. Proveniência mais limpa e uniforme; risco de mexer em nós hoje corretos (serialização, ordem, arredondamento) e de inflar a verificação.
- **Status de validação [A DECIDIR]:** re-emitir `validated:true` automaticamente (conserto) **vs** exigir re-homologação (clique) dos 1.675 — a 1ª mantém o Henrique armado; a 2ª é mais conservadora mas tira ranges de produção até o operador reconfirmar.

**Herda dos Passos 2/5C:** a política "`validated=True` só por homologação" vem de `promover_ranges.py`/`hrc_ingest.py` (todo nó nasce `validated=False`); o critério de proveniência por nó (`source_sha256`) vem do 5C; a precedência "validado vence referência" (B02) depende de o critério de validação ser preservado.

> **RASCUNHO PARA O EDUARDO.** Cirúrgico **(i)** ou rebuild completo **(ii)**? E os 1.675 nós re-exportados voltam `validated:true` automaticamente (conserto) ou exigem re-homologação?

---

## A-3 — Tratamento de COLISÕES (as 400 colisões)

**Definição candidata.** Hoje o merge resolve colisão de chave de forma determinística (nó validado vence referência; empate de mesmo nível → mantém o primeiro em `strict=False`, FATAL em `strict=True`) e **registra** cada descarte em `self.collisions` + `log_provenance(MERGE_COLLISION_SHADOWED)` com `sha256_winner`/`sha256_loser`. A candidata para a re-exportação é **substituição no lugar (replace-in-place)**: o nó re-exportado toma a **mesma chave** do nó truncado e o **remove da fonte**, de modo que a contagem de colisões deve **cair** (some o nó truncado), não crescer. Cada substituição é logada com `sha256` do nó truncado (perdedor) e do re-exportado (vencedor), ligando a correção à origem exata.

**Opções / trade-offs (para decidir):**
- **(i) Replace-in-place na fonte** — o pack re-exportado SUBSTITUI o nó truncado dentro do mesmo arquivo. Colisões diminuem; é o conserto "limpo". Exige reescrever o arquivo-fonte (não só mergear um 3º pack).
- **(ii) Merge como fonte adicional** — o pack re-exportado entra como nova fonte, primeira na ordem do manifesto (autoritária, vence por B02), sombreando o truncado. Não reescreve os arquivos originais; mas **infla** a contagem de colisões (velho + novo coexistem) e mantém dado quebrado no conjunto.
- **Pré-condição 400 vs 437 [A DECIDIR]:** a divergência entre o merge atual (400) e a auditoria (437) **tem de ser reconciliada antes**, senão não há baseline de colisões contra o qual medir a re-exportação. É fato herdado não resolvido, não limiar a inventar.

**Herda dos Passos 2/5C:** toda a maquinaria de colisão sem-sombra-silenciosa (B02, `self.collisions`, precedência validado-vence-referência) e o log `MERGE_COLLISION_SHADOWED` com sha256 vencedora/perdedora são do 5C — a Parte A apenas escolhe **como** as colisões se comportam ao re-exportar, e usa esses trilhos para auditar.

> **RASCUNHO PARA O EDUARDO.** Replace-in-place **(i)** (colisões caem) ou merge-como-fonte **(ii)** (colisões sobem, arquivos originais intactos)? E confirma que a reconciliação 400↔437 é pré-condição da Parte A.

---

## A-4 — Hashes / REGISTRO (manifesto, sha256, re-solve sob demanda)

**Definição candidata.** A re-exportação fixa o `sha256` esperado de cada pack re-exportado no manifesto B01 (`_source_entry`: `path + sha256 dos bytes + nodes + validated + engine_commit + generatedAt`) e preenche `engineCommit`/`generatedAt` de forma que **qualquer nó possa ser re-solvado sob demanda** a partir da origem HRC (R-P0-5). Para resolver a divergência de representação (`d78ad0b9…` local vs `cc2bc92a…` esperado — mesmo conteúdo, serialização diferente), a candidata adota **uma serialização canônica única** (ex.: `json.dumps` com `sort_keys=True`, separadores e formatação de float fixos) como a forma autoritária, de modo que o hash seja **reprodutível** entre máquinas/métodos.

**Opções / trade-offs (para decidir):**
- **(i) Hash de bytes sobre forma canônica** — define um exportador canônico único; o `sha256` dos bytes vira estável e reprodutível. Simples e já casa com B01, mas obriga a padronizar o serializador (é a raiz do `d78ad0b9` ≠ `cc2bc92a`).
- **(ii) Hash de conteúdo normalizado** — hash sobre uma forma normalizada do conjunto de nós (independente da serialização de disco). Robusto a diferenças de formatação, mas exige definir e manter a normalização, e desacopla do B01 de bytes.
- **Qual hash é autoritativo [A DECIDIR]:** o §2 esperava `cc2bc92a…`/`a0867955…`; o local dá `d78ad0b9…`/`142090a9…`. **Eduardo (com a reconciliação da Camille) precisa dizer qual representação é a canônica** — e, portanto, qual hash os gates E1–E5 devem bater.

**Herda dos Passos 2/5C:** o manifesto B01 (`manifest()`, `_source_entry`), o `source_sha256` por nó e a política R-P0-5 "registro + re-solve" vêm inteiros do 5C. A Parte A só acrescenta a **canonização** que torna o hash determinístico e a amarração `engineCommit`+`generatedAt`→re-solve.

> **RASCUNHO PARA O EDUARDO.** Hash de bytes sobre serialização canônica **(i)** ou hash de conteúdo normalizado **(ii)**? E qual das representações (`cc2bc92a…` esperada vs `d78ad0b9…` local) é a canônica que os gates E1–E5 devem exigir?

---

## A-5 — O que fica FORA (escopo não coberto pela re-exportação)

**Definição candidata.** A re-exportação conserta **dado truncado**, e nada além disso. Ficam explicitamente FORA do escopo:

1. **Reconstrução a partir de `totals`** — impossível; só re-solve/re-leitura do HRC conta (já herdado, não é opção).
2. **A rede de segurança da Parte B** — a conversão `OUT_OF_RANGE`→`ABSTAIN(ZERO_SUM_IN_EXISTING_NODE)` **permanece** como defesa independente; a Parte A não a remove nem a exige removida (defesa em profundidade).
3. **Nós genuinamente fora de alcance** — classes impossíveis por bloqueio de cartas continuam soma-0 **legitimamente** (é o outro lado do A-1).
4. **O buraco 20bb `pko`/`pko_icm` (0 nós)** — isso é célula de matriz **ausente**, não nó truncado; pertence ao Passo 5 (vs_4bet/20bb), não à re-exportação. A Parte A não cria nós onde nunca houve.
5. **Mudança de estratégia** — a re-exportação **restaura dados**, não re-tuna/re-solva estratégia; `evUnit`, modos, spots e a lógica de decisão ficam intactos.
6. **Deploy / Stable** — nada vai para produção Stable aqui; a entrega é dado re-exportado + verificação, sob branch, como todo o resto da linhagem.

**Opções / trade-offs (para decidir):**
- O principal ponto aberto é a **fronteira entre "truncado" e "ausente"**: se algum dos 1.675/72 nós, ao re-solvar, revelar-se na verdade uma **célula sem solução HRC** (não truncada, mas vazia na origem), ela cai para o escopo do Passo 5 (gap conhecido, `log_provenance` known_gap) em vez de ser "consertada" aqui. **Eduardo decide** se a Parte A pode reclassificar um nó de "truncado" para "gap conhecido" ou se isso exige passagem explícita de volta a ele.

**Herda dos Passos 2/5C:** a convivência com a rede de segurança vem do Passo 2; o tratamento de gap conhecido (`known_gaps`, `KNOWN_MATRIX_GAP_NO_NODE`) e a separação gap-ausente × nó-presente vêm do 5C (o buraco 20bb `pko`/`pko_icm` já é tratado lá como known_gap, não como truncamento).

> **RASCUNHO PARA O EDUARDO.** Confirma a lista de exclusões (1–6)? E, no ponto aberto: a Parte A pode reclassificar um nó "truncado" que se revele "gap sem solução HRC" para o escopo do Passo 5, ou toda reclassificação volta a você?

---

## Resumo das 5 candidatas (1 linha cada) + herança

| # | Candidata (1 linha) | Herda dos Passos 2/5C |
|---|---------------------|------------------------|
| **A-1** | Invariante de conservação de massa: soma de freq (c/ fold) = 1 por classe alcançável; `outOfRange` = impossibilidade de carta, nunca truncamento. | Causa-raiz do `ZERO_SUM_IN_EXISTING_NODE` (Passo 2); verificação por contagens (E1–E5). |
| **A-2** | Nó entra se cumpre A-1 + proveniência completa + preserva chave e status de validação; afetados `validados` re-emitidos (cirúrgico vs rebuild). | Política `validated=True` só por homologação (`promover_ranges`/`hrc_ingest`); `source_sha256` por nó (5C). |
| **A-3** | Colisões por replace-in-place (contagem CAI), cada substituição logada c/ sha256 vencedor/perdedor; reconciliar 400↔437 antes. | B02 sem-sombra-silenciosa, `self.collisions`, `MERGE_COLLISION_SHADOWED` (5C). |
| **A-4** | Serialização canônica única → `sha256` reprodutível no manifesto B01; `engineCommit`+`generatedAt` habilitam re-solve sob demanda (R-P0-5). | Manifesto B01 (`manifest`/`_source_entry`), `source_sha256`, R-P0-5 (5C). |
| **A-5** | Conserta só truncamento; ficam fora: reconstrução por `totals`, rede Parte B, out-of-range genuíno, buraco 20bb, mudança de estratégia, deploy Stable. | Convivência c/ Parte B (Passo 2); `known_gaps`/gap-ausente × nó-presente (5C). |

*Fim do rascunho. Nenhuma definição é decisão — todas aguardam ratificação do Eduardo.*
