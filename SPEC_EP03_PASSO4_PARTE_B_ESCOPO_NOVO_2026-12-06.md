# SPEC — Passo 4 (E-P0-3) · PARTE B — escopo novo (Suprema/protobuf)

**Data:** 2026-12-06 · **Natureza:** especificação (documento) — **nenhum código de produção**.
**Base:** `418106db13a457d604da75ea2fb94842b3d66298`. **Branch:** `next/ep03-passo4` (aditivo sobre `d9af64b`).
**Continuação de** `SPEC_EP03_PASSO4_EQUIDADE_DEFAULTS_2026-12-06.md` (os fatos §1–§3 de lá: citações
reconfirmadas + inventário dos 9 gates + o traço do caminho OCR). **Não repito os fatos aqui; cito-os.**

## 0. Decisões do Eduardo (06/12) que fixam este escopo
1. **Reescopo:** o Passo 4 cobre **somente Suprema (`suprema_state.py`) e protobuf (`protobuf_state.py`)**.
   O operador **OCR sai** do Passo 4 e vira item próprio (auditoria dedicada, ordem futura).
2. **Packs validados = range confiável** (sentido da D-C8): no OCR os branches de equidade **não** são
   lab-only — a equidade vem de ranges reais dos packs, com proveniência de nó. A D-C8 (lab-only +
   defaults endurecidos) vale **só onde `equity` é `None`**: Suprema e protobuf.
3. **Pendente (não bloqueia):** OCR armado/clicando vs exploratório — afeta só a PRIORIDADE do item OCR
   futuro, não este desenho. Registrado como fato em aberto (§3).

---

## 1. Mecanismo de marcação lab-only — RESTRITO à ausência de range

### 1.1 Achado que viabiliza o reescopo (chaveamento por ausência de range, não por branch)
Lendo os 9 gates na base (`SPEC ... §1.2`), **todo uso de `equity` já é guardado** por `if equity is not
None:` ou por `(equity is None or equity >= …)`. Ou seja, o caminho **sem range** (`equity=None`) **já
desvia** de toda decisão por equidade e cai nos defaults — sem que os branches precisem mudar. Logo o
chaveamento pedido ("na AUSÊNCIA de range, não no branch") **já é a estrutura do código**. Lista dos guards
(base `418106d`): `:541` (penalidade multiway), `:594-597` (piso cheap), `:654-656` e `:659-660` (strong),
`:724-728` (value-raise TPTK), `:778-782` (bluffcatch top pair), `:806-810` (marginal), `:910-914` (draw),
`:932-934` (chop), `:937-938` (ar). **Nenhum** decide sem `equity`.

### 1.2 O mecanismo proposto (docs + observabilidade — NÃO muda decisão)
A marcação lab-only é feita **sem tocar a lógica dos branches** (que seguem decidindo quando há
`villain_range` real — OCR/lab). Três partes, todas aditivas:
- **(a) Documentação no código:** bloco de docstring/comentário no `postflop_advisor.py` marcando que os
  branches de equidade (lista de §1.1) são **decisórios SOMENTE com `villain_range`** (OCR/lab) e **inertes
  sob Suprema/protobuf**, onde `equity` é sempre `None` (prova: `suprema_state.py:616-620` e
  `protobuf_state.py:291-295` não passam `villain_range`). Sem mudar código executável.
- **(b) Observabilidade:** um caveat aditivo registrando, quando a decisão é tomada com `equity is None`,
  que ela veio de um **default sem range** e não da camada quantitativa (nome proposto
  `DECISION_NO_RANGE_DEFAULT_POLICY` — **[A CONFIRMAR] AC-B1**, Eduardo fixa o nome/convenção). Não altera
  `recommended`; só torna explícito no log/sombra qual política decidiu. (Hoje já há sinais parciais:
  `EXPLOIT_DEPENDS_ON_VILLAIN` `:789`, `MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE` `:830`.)
- **(c) Política escrita:** §2 abaixo é o registro oficial dos defaults sem range (a "política explícita"
  que a D-C8 pede).

### 1.3 Separação verificada → PARAR **não** acionado
O mecanismo **não toca** o caminho com range: quando `villain_range` é fornecido (OCR/lab), `equity` é
float e os branches decidem **exatamente como hoje** (byte-idêntico). A separação é a premissa do reescopo e
está satisfeita — a condição de parar ("mecanismo por ausência-de-range não implementável sem tocar o
caminho com range") **não** ocorre.

---

## 2. Política sem range (Suprema/protobuf) — os 9 gates, default e porquê

Para cada gate: o comportamento REAL com `equity=None` (lido na base) é a política proposta. **Nenhuma
mudança de valor/comportamento é inferida.** Onde há candidato a mudança, vira **item de decisão listado**
(Eduardo decide; proponho manter o atual).

| # | Gate (linha) | Default sem range (REAL, base 418106d) | Avaliação | Item de decisão? |
|---|---|---|---|---|
| 1 | multiway `:541-543` | penalidade só se `equity` presente → **inerte** sem range | conservador por vacuidade | não |
| 2 | piso cheap `:594-597` | `(equity is None …)`=True → **call** só se `pot_odds≤_CHEAP_POT_ODDS` e `_cheap_floor_defensible` | conservador (só barato, draws/air fora) | não |
| 3 | strong dominado `:654-656` | fold por dominação **nunca dispara** → strong **não folda** a range (value-raise se `not board_beats_us`, senão segue) | aceita: sem range não há como aferir dominação; foldar strong às cegas é pior | **D-P4-A** |
| 4 | piso value-raise `:659-660`,`:724-728` | piso de equity não restringe → value-raise por categoria+board+SPR | aceita (não há equity p/ gatear) | não |
| 5 | bluffcatch top pair `:778-782` | `villain_line=='passive_turned_aggressive'`→**fold** `POOL_UNDERBLUFF_FOLD_TOP_PAIR` `:784-786`; soft→`TOP_PAIR_DEFENDE_BARRIL`; senão **MDF call** `BLUFFCATCH_DEFEND_TO_MDF` `:788-790` | defende ao MDF (com exceção de linha) — intencional | **D-P4-B** |
| 6 | bluffcatch marginal `:806-832` | underpair multiway/big-bet→**fold** (anti-spew `:800-804`); soft_field + 2º/3º par→MDF/hero-runout call `:822-828`; senão **fold** `MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE` `:830-831` | anti-spew intacto (leak −50k protegido) | não |
| 7 | draw `:910-924` | `_draw_equity` (regra 2-e-4, SEM range) → call/fold por odds diretas/implied `:915-924` | padrão (draw por pot odds) | não |
| 8 | chop travado `:932-934` | só chop **royal** (`_board_is_nuts_chop`) paga; chop travado **não-royal** não é reconhecido → **fold** | limitação: sem range não detecta chop não-royal | **D-P4-C** |
| 9 | ar com equity `:937-938` | nunca paga sem equity → **ar folda** | conservador | não |

**Itens de decisão (proponho MANTER o atual; Eduardo decide — nada muda por inferência):**
- **D-P4-A** — strong "dominado por range" fica **desligado** sem range (strong nunca folda a dominação).
  Manter (atual) ou introduzir uma heurística de dominação sem range? *Proposta: manter* (heurística sem
  range seria estratégia nova, fora do escopo).
- **D-P4-B** — top pair default = **defende ao MDF** (com exceção `passive_turned_aggressive`). Manter ou
  endurecer vs linhas específicas? *Proposta: manter* (é a política do guia cap.14 + campo mole).
- **D-P4-C** — chop travado **não-royal** não é detectado sem range → folda. Manter a limitação ou endurecer
  com detecção de chop por BOARD (sem range)? *Proposta: manter* (detecção board-only é lógica nova; não
  invento). Registrado como leak-candidate conhecido.

---

## 3. Item OCR — registrado, SEM desenho (sai do Passo 4)
Caminho (fatos da Parte A §3): `operar_mesa.py:963` (`tracker=aggr_tracker`) → `table_advisor.py:463`
`_postflop_in_context` → `preflop_context.py:151` `villain_postflop_range` (combos reais dos packs em
HU+single_raised+stack/posições/nó) → `postflop_advisor.py:538` `equity` real → os gates decidem **com
equidade dos packs validados**.
- **Decisão 2 do Eduardo:** packs validados = range confiável → **no OCR os branches NÃO são lab-only**;
  seguem decidindo com equidade (comportamento preservado).
- **Fato em aberto (não bloqueia):** o operador OCR está **armado/clicando** ou **exploratório**? Vários
  ramos de `advise_table` marcam `exploratory=True`; o `execution_allowed`/gate de clique decide se a
  decisão por equidade CHEGA a executar. Afeta só a **prioridade** do item OCR futuro.
- **Nada é desenhado para o OCR aqui** (ordem futura própria).

---

## 4. Plano de testes (escopo novo)
- **(a) Suprema/protobuf sem range → gates de equidade NÃO decidem:** construir `state` pelos construtores
  e chamar `advise_postflop` **sem** `villain_range` (como `suprema_state`/`protobuf_state` fazem). Asserts:
  caveats de equidade **AUSENTES** (`BLUFFCATCH_EQUITY_DRIVEN` `:779`, `STRONG_CATEGORY_BUT_DOMINATED_BY_RANGE`
  `:656`, `MARGINAL_EQUITY_DRIVEN`, `WEAK_BUT_EQUITY_OK` `:938`); caveats de default **PRESENTES** (ex.:
  `BLUFFCATCH_DEFEND_TO_MDF`, `MARGINAL_BLUFFCATCH_FOLD_DEFAULT_EXPLOITABLE`). Um caso por linha de default
  da tabela §2.
- **(b) COM range real (lab/OCR) → comportamento COM equidade INALTERADO:** chamar `advise_postflop` **com**
  `villain_range` (como `test_postflop_advisor.py` já faz) e provar que `recommended` é **idêntico à base**
  para seeds fixos (prova relativa) — a marcação lab-only (docs + caveat de observabilidade) **não** mexe na
  decisão com range. É a prova da separação (§1.3).
- **(c) Regressão pós-flop + O-6:** a suíte `test_postflop_*` verde (ela EXERCITA os branches COM
  `villain_range` → não pode ser quebrada). Critério (ii) O-6: evidência isolada + prova relativa base vs
  branch, mesmo ambiente. Preservação P1 `test_commit_authority_fase0.py`, P2/P4
  `test_preflop_fallback_hand_aware.py`, P3/P0.3 `test_preflop_cold3bet_deep.py`. Skip com motivo, nunca
  silenciado.

---

## 5. Pontos abertos `[A CONFIRMAR]` (nada inventado)
- **AC-B1:** nome/convenção do caveat de observabilidade `DECISION_NO_RANGE_DEFAULT_POLICY` (§1.2b) — Eduardo fixa.
- **AC-B2:** D-P4-A / D-P4-B / D-P4-C — manter o atual (proposta) ou revisar? Decisão item a item.
- **AC-B3:** a marcação lab-only em código é só docstring+caveat (§1.2) ou o Eduardo quer um marcador
  explícito por branch (comentário/constante)? (Não muda decisão em nenhum caso.)
- **AC-B4:** prioridade do item OCR (depende do fato em aberto §3, armado vs exploratório) — ordem futura.

---

## 6. Limites
Documento apenas; nenhum código de produção. Commit aditivo em `next/ep03-passo4` (de `d9af64b`), push só
nela, sem merge/deploy, Stable intocado. **PARAR não acionado** (§1.3): o mecanismo por ausência-de-range é
implementável sem tocar o caminho com range. Próximo: revisão da Camille → autorização do Eduardo → diff.
