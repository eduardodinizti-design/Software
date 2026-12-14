# Relatório de extração — S0 base do guia NVT

Data: 2026-12-14 · Branch: `next/guia-base-s0-1213` · Worktree: `C:\NVT_NEXT\wt-guia-base`

Transcrição FIEL de 2 PDFs para dado estruturado. Impacto em decisão = ZERO (apenas dado;
nenhum código de cérebro/advisor/operar tocado).

## Fontes

| Arquivo | Conteúdo |
|---|---|
| `guia-posflop-completo-nvt.pdf` | 116 páginas, 18 capítulos, 1.973 exemplos declarados |
| `guia-multiway-nvt.pdf` | 7 páginas, heurístico, sem exemplos numerados |

## Saídas (em `guia_base/`)

- `exemplos_posflop.jsonl` — 1.973 registros (um JSON por linha).
- `tabelas_solver.json` — tabelas de solver/teoria dos caps. 1, 2, 6, 15 e 16.
- `regras_multiway.json` — guia multiway inteiro, estruturado.
- `RELATORIO_EXTRACAO.md` — este arquivo.
- `tools/*.py` — scripts de extração (parse_posflop, build_tabelas, build_multiway) + exploração.

## Método

O texto dos PDFs é **camada digital limpa** (não é digitalização/scan). `pdftotext -layout`
embaralha células que quebram em várias linhas (a coluna "Você tem" e as jogadas mistas flutuam
e colidem entre linhas vizinhas), então o **modo `-layout` serviu só de conferência**. A extração
de verdade foi feita com **PyMuPDF (fitz), por coordenadas**:

1. Cada página vira palavras `(x, y, texto)`. O fitz decodifica certo os acentos (ã = U+00E3) e os
   naipes `♠♥♦♦♣`; o que aparecia quebrado antes era só o encoding do terminal, não o dado.
2. As palavras são agrupadas em linhas físicas por `y` (tolerância 3 px).
3. **Colunas detectadas pela linha de cabeçalho** de cada sub-tabela (`# … Jogada/Solver/Leitura`).
   Como as colunas são alinhadas à esquerda, cada palavra é ancorada à coluna `i` se
   `x < (x_da_coluna_seguinte − 4px)`. Isso resolve tanto colunas estreitas (`#`/`Board`) quanto
   largas (`Situação`→`Board`), onde o ponto-médio erraria.
4. Um exemplo começa quando a coluna `#` traz o inteiro igual ao próximo número esperado
   (numeração reiniciada por capítulo). Linhas sem número na coluna `#` são continuações (wrap)
   e são anexadas por coluna. Banners/títulos/prosa **começam à esquerda e caem na coluna `#`**,
   logo são descartados por essa mesma regra (não poluem o último registro da sub-tabela).
5. Proveniência (SOLVER/HEURÍSTICA) e a "Situação:" de cada sub-tabela vêm dos banners do próprio
   guia, lidos linha a linha.

### Esquema de cada registro

```
{cap, num, situacao, board:[cartas]|null, classe|null, mao, jogada, frequencia|null,
 motivo, proveniencia:"SOLVER"|"HEURISTICA", incerto:bool}
```

- Cartas no formato `A♠`,`7♦` (naipe minúsculo em ASCII não se aplica; mantido o glifo Unicode).
- Mix do solver (uma jogada em várias linhas) → `jogada` com as ações separadas por ` | `
  (ex.: `Aposta 50% (69%) | Aposta 70% (16%)`) e `frequencia` = `69% | 16%`.

## Cobertura por capítulo (declarado × índice do PDF × extraído)

| Cap | Índice PDF | Declarado S0 | Extraído | % | Status |
|----:|----:|----:|----:|----:|:--|
| 1 | teoria | teoria | 0 | — | OK (só tabelas) |
| 2 | 120 | 120 | 120 | 100% | OK |
| 3 | 108 | 108 | 108 | 100% | OK |
| 4 | 105 | 105 | 105 | 100% | OK |
| 5 | 108 | 108 | 108 | 100% | OK |
| 6 | 140 | 140 | 140 | 100% | OK |
| 7 | 130 | 130 | 130 | 100% | OK |
| 8 | 108 | 108 | 108 | 100% | OK |
| 9 | 116 | 116 | 116 | 100% | OK |
| 10 | 106 | 106 | 106 | 100% | OK |
| 11 | 108 | 108 | 108 | 100% | OK |
| 12 | 106 | 106 | 106 | 100% | OK |
| 13 | 108 | 108 | 108 | 100% | OK |
| 14 | 122 | 122 | 122 | 100% | OK |
| 15 | 122 | 122 | 122 | 100% | OK |
| 16 | 126 | 126 | 126 | 100% | OK |
| 17 | 135 | 135 | 135 | 100% | OK |
| 18 | 105 | 105 | 105 | 100% | OK |
| **Total** | **1.973** | **1.973** | **1.973** | **100%** | **OK** |

**Nenhum capítulo divergiu.** O índice impresso do PDF, as metas declaradas da S0 e a contagem
extraída batem em todos os 18 capítulos. (A leitura do índice via `-layout` *parecia* divergente
porque as contagens aparecem deslocadas uma linha; lidas por coordenada, batem exatamente.)

### Verificação de numeração
- Numeração **contígua e sem buracos nem duplicatas** em todos os capítulos (checado
  programaticamente: `1..N` por capítulo).
- **Proveniência:** 448 SOLVER + 1.525 HEURÍSTICA = 1.973. Bate **exatamente** com a declaração
  do guia ("São 448 exemplos" de solver / "os outros 1.525 exemplos"). Essa é uma verificação
  independente das contagens por capítulo e confirma que o rótulo SOLVER/HEURÍSTICA ficou correto.

## Registros `incerto`

**Nenhum (0 / 1.973 = 0,00%). Taxa de registros limpos = 100%.**

Motivo: o PDF tem camada de texto digital íntegra (não é scan), e a extração por coordenadas
reconstrói as células sem ambiguidade. As três verificações cruzadas independentes (contagem por
capítulo = índice; numeração contígua; total de proveniência 448/1.525) fecham todas. Não houve
linha ilegível que exigisse "melhor leitura fiel". O campo `incerto` existe no esquema e seria
marcado se surgisse ambiguidade; aqui ficou `false` em todos.

## Nulos fiéis à fonte (não são falha)

| Campo | Nulos | Explicação |
|---|---:|---|
| `board` | 108 | Exemplos **pré-flop** dos caps. 15 (72) e 16 (36): a tabela não tem coluna de board. |
| `classe` | 108 | Mesmos pré-flop: não há coluna "Você tem" (a mão vem em notação de range: `AKo`, `77`). |
| `frequencia` | 1.903 | Só os 70 exemplos de **estratégia mista** do solver trazem frequência entre parênteses; jogada pura → null. |
| `situacao`,`mao`,`jogada`,`motivo` | 0 | Presentes em todos os 1.973. |

Os 108 nulos de board/classe são exatamente os 108 exemplos pré-flop (cap15 1–72, cap16 1–36),
como manda a fonte.

## Correções estruturais aplicadas (ancoradas em coordenadas / conferidas no `-layout`)

1. **Colunas por sub-tabela, não fixas.** O guia usa vários layouts de cabeçalho:
   `# Board Mão Você tem Jogada Por quê` (cap2 solver), `# Stack Situação Board Mão Você tem
   Jogada Por quê` (maioria heurística, cap7 turn, cap17, cap18), e `# Stack Situação Mão Solver
   Leitura` (pré-flop caps 15/16). Cada sub-tabela tem suas âncoras lidas do próprio cabeçalho.
2. **Mão colada à classe.** Tokens como `K♠4♠top`, `A♣Q♣A-high`, `K♠K♣overpair` (cartas + início
   da classe sem espaço) foram separados por regex de cartas; o resto foi devolvido à `classe`.
3. **Board com turn/river.** Em caps de turn/river o board vem em cartas separadas na mesma coluna
   (`Q♠T♥3♥` + `J♦`); todas as cartas da coluna foram coletadas (3 a 5 cartas).
4. **Jogadas mistas vs. size quebrado.** `Aposta 50% (69%)` / `Aposta 70% (16%)` é mix (duas ações);
   `Aposta 33–` / `50%` é um size só que quebrou de linha. Re-segmentei a coluna jogada por **verbo
   de ação** (Aposta/Check/Call/Fold/Raise/All-in/Isola/Limp/Squeeze/…), evitando falso-mix.
5. **Sangria de banner no último registro.** Banners/títulos/prosa entre sub-tabelas (ex.: a frase
   do próximo bloco "jogar contra o squeeze") vazavam para o registro anterior. Corrigido com a
   regra "continuação nunca tem token na coluna `#`".
6. **Situação.** Onde há coluna `Situação`, a situação é por linha (Stack + Situação). Onde não há
   (cap2, tabelas solver pós-flop), usa-se o banner `Situação:` da sub-tabela (removido o sufixo
   `exemplos N–M` que vinha na mesma linha física).

## `tabelas_solver.json` — o que foi transcrito

- **Cap 1:** matemática de cada size (9 linhas), SPR por stack (3), classes de mão (7).
- **Cap 2:** c-bet BTN 40bb por textura (6) e por classe (17); 25bb por textura + resposta do BB
  ao size de 33% (6 + média); nota de 100bb (heurística).
- **Cap 6:** BB vs c-bet 35% por textura (6); BB por classe vs c-bet 35% e vs 55% (16 classes).
- **Cap 15:** squeeze — frequência/construção nos 5 spots × 4 stacks (20 linhas), construção por
  stack, jogar contra o squeeze, prescrição de size no jogo real.
- **Cap 16:** blind war — 4 nós (SB abre / BB vs limp / SB vs isolamento / BB vs raise) × 25/40/100bb,
  + sizes da árvore.

Valores lidos por coordenada e conferidos; quando `-layout` e coordenada discordavam (tabela de
classe do cap2, tabela de textura do multiway), **a coordenada é a autoridade** e foi validada pela
soma/semântica das linhas.

## `regras_multiway.json` — o que foi transcrito

6 princípios · 5 regras de bolso · composição de ranges pré por papel (3) · tendências por textura
(6) · situações A–E · resumo por papel flop/turn/river (4) · tabela de sizes (4) · ajustes de torneio
(stack curto/ICM/PKO/overcall) · erros comuns. Proveniência = HEURÍSTICA (o guia declara que não há
solver 3-way).

**Divergência reportada:** a S0 previa "7 erros comuns"; o guia imprime **6**. Transcrevi fielmente
os 6 (ver `nota_erros` no JSON). Não inventei um sétimo.

## Resumo

- 1.973 / 1.973 exemplos (100%), contíguos, 0 duplicata, 0 buraco.
- 100% limpos, 0 incerto.
- Proveniência 448 SOLVER / 1.525 HEURÍSTICA = bate com o guia.
- 0 divergência de capítulo contra o índice.
- Únicos nulos = colunas que a fonte realmente não tem (108 pré-flop sem board/classe; frequência só
  nos 70 mixes).

## Conferência dos 16 incertos da Camille

A extração anterior (Camille) marcou 16 registros como `incerto`; a nossa saiu com 0. Conferência
NOMINAL desses 16 contra a nossa base (`exemplos_posflop.jsonl`), checando board/mão/classe/jogada/
motivo: campo preenchido onde a fonte tem a coluna, mão/classe não fundidas, board completo, jogada
e motivo plausíveis para o board.

**Descoberta importante:** os **16 são todos pós-flop** e têm board completo na nossa base — inclusive
os de cap15/16. Em cap15, só os exemplos 1–72 são pré-flop; 73–122 são a sub-tabela "pós-flop em pote
de squeeze (heurística)". Em cap16, 1–36 são pré-flop; 37–126 são "pós-flop no blind war". **11 dos 16
flagged caem justamente nessas faixas pós-flop** (cap15 #73,#74,#77,#81,#89,#95,#96,#101,#104; cap16
#61), e na nossa base saíram com board/mão/classe corretamente preenchidos — não são o trecho de nulos
fiéis do pré-flop.

| cap#num | Resultado na nossa base | Observação |
|---|:--|:--|
| cap5 #38 | OK | board A♥A♦T♦ · 9♠9♥ · "par de mão baixo" · Check-fold · motivo coerente |
| cap8 #31 | OK | board 7♥7♣5♦ · A♠J♠ · "A-high + 2 overcards" · Check · coerente |
| cap9 #62 | OK | board 8♥2♥2♣K♣ (turn) · A♦9♣ · "A-high + 1 overcard" · Check · coerente |
| cap11 #22 | OK | board A♥A♦8♦J♣Q♠ (river) · Q♦7♦ · "segundo par" · Aposta 33% · coerente¹ |
| cap15 #73 | OK | pós-flop: K♣T♣2♠ · A♠Q♥ · "A-high + gutshot" · "Aposta 25% e paga all-in" (SPR ~1,2) |
| cap15 #74 | OK | pós-flop: 9♥9♣5♥ · A♠A♦ · "overpair alto" · "Aposta 25% e all-in no turn" |
| cap15 #77 | OK | pós-flop: T♦6♦2♥ · Q♠Q♣ · "overpair alto" · plano de all-in |
| cap15 #81 | OK | pós-flop: A♥5♦2♦ · A♣K♦ · "top pair, kicker bom + backdoor de flush" |
| cap15 #89 | OK | pós-flop: A♥9♠3♣ · A♦3♦ · "dois pares" · coerente |
| cap15 #95 | OK | pós-flop: 7♠4♥4♦ · Q♥Q♦ · "overpair alto" (SPR ~1,5) |
| cap15 #96 | OK | pós-flop: A♥9♣6♥ · K♥Q♥ · "K-high + flush draw de nuts" |
| cap15 #101 | OK | pós-flop: A♠7♣3♦ · A♥T♥ · "top pair, kicker médio" · Call |
| cap15 #104 | OK | pós-flop: K♦2♠2♥ · K♠K♣ · "full house" · coerente |
| cap16 #61 | OK | pós-flop: 7♦5♣4♦ · 7♠4♣ · "dois pares" · Aposta 66% · coerente |
| cap17 #77 | OK | board Q♣4♠4♦5♣8♣ (river) · T♣4♣ · "flush" · Aposta 100% · coerente |
| cap18 #4 | OK | board A♦9♣2♥ · 6♥6♦ · "par de mão baixo" · Fold · coerente |

**Resultado: 16/16 OK na nossa base. Nenhuma divergência real.** Todos têm board completo, mão e
classe íntegras (não fundidas), jogada com verbo e motivo plausível. As jogadas compostas de low-SPR
("Aposta 25% e all-in no turn", "Aposta 25% e paga all-in") são transcrição fiel do plano de rua que
o guia imprime nesses spots de squeeze, não truncamento.

¹ Único detalhe cosmético: o motivo do cap11 #22 traz "bet- check-bet" — a palavra "bet-check-bet"
quebrou de linha e foi unida com um espaço. Conteúdo íntegro e legível; não é divergência de dado.
