# F73 — COLD CALL / MULTIWAY × CONSCIÊNCIA DE MODO × COBERTURA

**Tipo:** CENSO-ONLY (sem conserto — volta para adjudicação).
**Branch:** `frente/f73-coldcall-multiway-modo-cobertura` (off `7cc2345`).
**Fences:** offline, read-only sobre pack vivo + logs. Nada tocado em `preflop_advisor.py` nem no pack.
**Origem:** A5s BTN foldado vs open UTG + cold call MP, em KO, hero cobrindo a mesa.
**Doutrina do Eduardo (PKO-cobrindo):** mínimo call, squeeze cabível (suited aces baixos, suited
connectors, pares — flat mínimo, squeeze no mix).

Pack auditado: `C:\Meus Projetos\Aplicativos\nvt-ranges-validados.json` (vivo, 18/12 12:24, 9531 nós,
candidato F47/F48). Deep: `nvt-ranges-deep.json`. Advisor carregado via `PreflopAdvisor.from_files`
(o MESMO caminho que `operar_mesa` serve ao vivo).

---

## RESUMO EXECUTIVO — AS TRÊS LACUNAS

| Lacuna | Medida | Contagem |
|---|---|---|
| **(a) SPOTS SERVIDOS SEM NÓ COM CALLER** | nós nativos com cold-caller no pack | **0 de 9531** |
| | células sintéticas da classe servidas por borrow | **832 de 832 (100%)** |
| **(b) MODO INERTE** (call-off multiway, 169 mãos) | ação igual em chip_ev×icm×pko×pko_icm | **166 de 169** |
| **(c) COBERTURA CEGA** (call-off multiway, 169 mãos) | ação igual hero-cobrindo × hero-coberto | **169 de 169** |

**Veredito de 1 linha:** o pack **não tem um único nó** que represente um cold-caller; toda a classe é
servida por EMPRÉSTIMO de nó heads-up; e no ramo all-in multiway a decisão é um `frozenset` estático
({AA,KK,QQ,AKs,AKo}) que **ignora modo e cobertura por completo** — o código de bounty e risk-advantage
que resolveria isso existe, mas é **código morto** para `callers>0`.

---

## (a) QUAL NÓ/ROTA SERVE — CENSO DE ROTEAMENTO

### Fato de pack (decisivo)
Census dos 9531 nós (`scratchpad/census.py`):

- **0 nós** têm uma ação `call` em `table.actions` (tipos presentes: `post_ante/sb/bb`, `raise`,
  `all_in`, `limp`). O pack **não tem o verbo `call`** — é estruturalmente incapaz de representar um
  flat-caller.
- **Todos** os nós `vs_open` (2736), `vs_3bet` (2429), `vs_open_shove` (1440), `3bet_shove` (1842) têm
  `vs`-length **1** (um único vilão: o abridor). Nenhum nó multiway com caller.
- A chave de índice do advisor é
  `(mode, format, stage, players, bucket, spot, hero, tuple(vs), spread)` — **sem dimensão `callers`**.
  O cold-caller nunca entra na chave de lookup (`preflop_advisor.py:778`).
- Único "multiway-ish" no pack: `vs_iso` (31), `vs_limp`/`limp`/`limp_call` (batalha de blinds / iso
  sobre limp) — nenhum deles é "open + cold caller".

### Como a classe é servida (3 rotas de borrow)
`infer_live_spot` converte `open_with_callers` → `spot='vs_open', callers=N` (`:384-387`). O `callers`
viaja no dict mas **nunca** entra no lookup — só vira caveat/rebaixamento:

1. **DEEP (≥~26bb, não-all-in) → `vs_open` HU emprestado.** Marca
   `MULTIWAY_N_CALLERS_APPROX_VS_OPEN`, `validated=False`. Só o valor puro (freq≥0.9) é mantido como
   `SQUEEZE_VALOR_PURO`; o resto vira piso não-executável (`:1696-1744`).
2. **SHORT / ≤25bb (squeeze) → `3bet_shove` HU (Nash).** `SQUEEZE_VIA_3BET_SHOVE_%dC` (`:1534-1551`).
3. **ALL-IN overcall → `advise_call_off`, gate premium-only** `{AA,KK,QQ,AKs,AKo}` (`:2130-2145`,
   `MULTIWAY_COVER` em `:2093`). Qualquer outra mão ABSTÉM/FOLDA.

**Grade sintética** (13 mãos × BTN/CO/SB/BB × 15/25/40/100bb × 4 modos × 3 coberturas, 832 células):
**416 servidas por `vs_open` borrow + 416 por `3bet_shove` squeeze = 832/832 sem nó com caller.**

**Log vivo 17–18/12** (`logs/shadow/decisoes.jsonl`): `vs_open` UNVAL **54**, `threebet_cold` UNVAL
**36**, `call_off_vs_open_shove` **3**, `call_off_vs_3bet_shove` **2** — toda a aggro/multiway real é
servida **não-validada**. (Obs.: a `decisoes.jsonl` **não** persiste contagem de callers nem o caveat
MULTIWAY → spots de cold-call não são auditáveis post-hoc pelo log — buraco de observabilidade.)

---

## (b) MODO INERTE — a decisão muda entre chip_ev × icm × pko?

### Ramo ALL-IN MULTIWAY (call-off) — INERTE por construção
169 mãos, overcall de um open-shove 15bb, `stage=bubble`, `bounty_bb=8`:

- **166/169 mãos: ação IDÊNTICA** em chip_ev/icm/pko/pko_icm. (As 3 que variam são artefato de
  bucket efetivo na borda, não lógica de modo.)
- Causa: o gate `if int(callers)>0: ... if hand not in MULTIWAY_COVER: return abstain` (`:2130`)
  retorna **antes** de qualquer cálculo de equity/bounty/RP. O modo nunca é lido.

### Ramo DEEP flat (`vs_open` borrow) — varia, mas INCOERENTE
40bb, efetivo fixo: **142/169 inerte**; as 27 que variam o fazem de forma incoerente — ex. (40bb BTN):

| mão | chip_ev | icm | pko | pko_icm |
|---|---|---|---|---|
| A5s | call | call | call | call | ← INERTE (origem) |
| A3s | call | three_bet | call | three_bet |
| 76s | call | fold | call | fold |
| 87s | call | fold | **three_bet** | fold |
| 55 | call | call | call | **fold** |
| KQo | three_bet | call | three_bet | fold |

A variação **não** é aperto ICM/alargamento PKO principiado — é o efeito de cada modo emprestar um nó
HU de **forma/stack diferente** (pko empresta 40bb deep; pko_icm empresta 25bb→40bb; icm tem nó
próprio), **nenhum ciente do caller/bounty**. "Modo varia" aqui é RUÍDO, não sinal.

### Ramo SHORT squeeze (`3bet_shove`) — majoritariamente inerte
15bb: **162/169 inerte**; 25bb: **153/169 inerte**. O que varia (ex. A5s/22/KQo: pko jama, icm/pko_icm
folda) vem da sensibilidade de bounty do próprio nó `3bet_shove`, não de lógica multiway.

---

## (c) COBERTURA CEGA — a decisão muda hero cobrindo × coberto?

### Teste controlado (efetivo FIXO, só a cobertura varia)
Overcall de open-shove 15bb; **hero cobre** (hero 60 vs shove 15) × **hero coberto** (hero 15 vs
overcaller 60); pko/pko_icm/icm, bubble, bounty=8. **169/169 mãos: cobrindo == coberto.** Zero
diferença. Mesmo onde a cobertura MAIS importa (PKO bubble: cobrir = pode eliminar + levar bounty + RP
menor; coberto = risco de eliminação + RP maior).

- Causa: o overlay de bounty exige `stack>=to_call` (= hero cobre, `:2160-2164`) e o
  `icm_rp.risk_advantage` (`:2184-2189`) — **ambos rodam só quando `callers==0`**. Para `callers>0` o
  gate retorna antes → esse código é **MORTO** no multiway.
- **Contraste que prova a capacidade existe:** o call-off HU (callers=0) É ciente de cobertura (overlay
  de bounty + risk_advantage). A máquina existe; o multiway a contorna.

### Ramos deep-flat e squeeze
Não recebem **nenhum** input de cobertura/bounty/stack-do-vilão → cegos por construção (não há sequer
um evento de risco ICM onde a cobertura entraria).

### Conclusão (c)
Cobertura é ignorada em **toda** a classe cold-call. As "355 células coverage-sensitive" da grade bruta
eram artefato de mudar o stack do vilão (muda o EFETIVO → re-roteia jam/flat/fold), **não** consciência
de cobertura. Com efetivo fixo, a cobertura é **100% cega**.

---

## (d) FAIXA DE CONTINUAÇÃO SERVIDA × ÂNCORA DE DOUTRINA (PKO-cobrindo)

Doutrina Eduardo: suited aces baixos / suited connectors / pares → **flat mínimo, squeeze no mix**.

| mão | DEEP 40bb PKO-cobrindo (servido) | ALL-IN overcall PKO-cobrindo (servido) | doutrina |
|---|---|---|---|
| A5s | call (flat), **unval**, sem squeeze no mix | **fold** | flat mín ✓ / squeeze ✗ |
| A3s | call/three_bet (incoerente por modo) | **fold** | — |
| 22 / 55 | call, mas **fold** em pko_icm | **fold** | flat mín parcial |
| 76s / 87s | call/fold/three_bet (incoerente) | **fold** | — |

- O **flat** aparece no deep, mas sempre **não-validado/não-executável** e **sem a opção de squeeze
  surfada** (o squeeze só existe como all-in curto no `3bet_shove`, nunca como squeeze-de-valor deep).
- PKO-cobrindo **não alarga nada** vs chip_ev no ramo flat (bounty ignorado).
- No ramo all-in, **todas** as mãos de doutrina FOLDAM (premium-only) — o oposto de "caçar bounty
  cobrindo com suited aces/pares". É exatamente o leak da origem (A5s foldado cobrindo em KO).

---

## MAPA FINAL: CONSERTO DE ROTA/CÓDIGO × BURACO DE RANGE (SOURCING)

### Conserto de ROTA/CÓDIGO (dentro desta superfície, pós-adjudicação)
1. **Call-off multiway descarta modo+cobertura+bounty** (`:2130`). A maquinaria HU (equity vs range,
   `required_equity`, overlay de bounty, `risk_advantage`) já existe; o gate premium-only estático a
   curto-circuita. Conserto = rodar o caminho de equity no multiway com exigência endurecida (2 ranges)
   em vez do `frozenset` cego. **Ressalva:** o premium-only foi a decisão ADJUDICADA da F51 (anti-spew
   Q3o) — revisitar é chamada de doutrina do Eduardo, não conserto unilateral.
2. **Incoerência de modo no deep-flat borrow** — cada modo empresta um nó HU de forma diferente,
   gerando decisões contraditórias (87s three_bet@pko vs fold@icm). Conserto de rota = fixar fonte
   consistente ou ao menos sinalizar a incoerência.
3. **Observabilidade**: `decisoes.jsonl` não grava `callers` nem o caveat MULTIWAY → spots de cold-call
   invisíveis ao auditor. Conserto barato de logging.

### Buraco de RANGE (SOURCING — solver/pack, FORA desta superfície e do pack vivo)
1. **Nenhum nó multiway nativo** (open + caller) em qualquer stack/modo — raiz de tudo. O pack nem tem
   o verbo `call`. Precisa de nós `open_with_callers`/multiway solvados e ingeridos. (A camada
   `_tree_consult`/`preflop_tree_book` existe como gancho OPT-IN para `open_with_callers`, mas sem
   árvore solvada carregada ela não serve nada ao vivo.)
2. **Nenhuma range de squeeze-de-valor DEEP** para PKO-cobrindo (suited aces/connectors/pares no mix) —
   o squeeze só existe como all-in curto. A doutrina do Eduardo (squeeze no mix, cobrindo) não tem
   fonte.
3. **`MULTIWAY_COVER` é premium-HU-only**; a doutrina PKO-cobrindo quer suited aces baixos + pares
   adicionados ao cobrir (caça de bounty). Qual range exatamente = decisão de sourcing/doutrina do
   Eduardo.

---

## ARTEFATOS (scratchpad, reproduzíveis)
- `census.py` — census de nós do pack (0 callers provado).
- `grid.py` / `grid_out.json` — grade de 832 células.
- `clean.py` — probes controlados (TEST1 deep-flat, TEST2 cobertura fixa, TEST3 squeeze).
- `quant.py` — 169 mãos call-off multiway (169/169 cego, 166/169 inerte, cover-set = frozenset).
- `quant2.py` — inércia de modo por rota (deep 142/169, short 162/169, mid 153/169).

*Sem conserto nesta frente. Mapa de causas volta para adjudicação (Camille + palavra do Eduardo).*
