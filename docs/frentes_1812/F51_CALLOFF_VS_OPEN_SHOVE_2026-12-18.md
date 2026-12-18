# F51 — Call-off vs Open-Shove: o range está PODRE

**DIAGNÓSTICO (seções 0–4) + CONSERTO (seção 5).** Worktree `_wt_f51`, branch
`frente/f51-calloff-vs-open-shove`, base `ec7a713`. Packs lidos (nunca escritos):
vivo `nvt-ranges-validados.json` (mtime 2026-12-07) · candidato reindexado F47+F48
`_wt_union/candidate/nvt-ranges-validados.union.json` (mtime 2026-12-18). Medição com
`python -I` fora do projeto. **Conserto implementado sob adjudicação do Eduardo (pacote
completo); sem merge, sem push — espera a leitura da Camille. Pack vivo e processos vivos
INTOCADOS.**

---

## (0) Veredito (~5 linhas)

O range de `call_off_vs_open_shove` está podre **porque o multiway é detectado e depois
jogado fora na síntese**. O call-off é sintetizado em `advise_call_off`
(`preflop_advisor.py:1839`): paga se `equity ≥ required_equity + RP − bounty`. Quando há um
**overcaller**, as fichas dele entram em `pot_bb` e **derrubam a pot odds** (`required_equity`
cai de **0,468 → 0,315**), enquanto a **equidade continua heads-up contra UM só range** (o do
shover) — o range do overcaller, que esmaga o lixo, **nunca entra na conta**. Resultado: com
overcaller o motor paga **80% das mãos (chip-EV) / 91% (PKO)** — incluindo Q3o, J2o, K2o, 32s —
quando o correto multiway é **~3–6% (só premium)**. O **insumo culpado** é a pot odds: o
`pot_bb` que alimenta `required_equity` (`preflop_equity.py:132`) **inclui o dead money do
overcaller**, afrouxando a exigência, num nó que modela um shover só. **Locus**: `advise_call_off`
não recebe `callers` e a guarda multiway que existe (`preflop_advisor.py:1522`) fica num ramo
que a síntese **nunca alcança** (retorna antes, linhas 1489/1519). Culpados secundários: o range
de shove do vilão é **emprestado do bucket de 15bb** (open_shove topa em 15bb) para um shove de
26bb — vilão largo demais, equidade do hero inflada; e, em PKO sem ICM, o **bounty afrouxa e o RP
não aperta** (RP=0 no modo `pko`). O candidato reindexado (F48) **é idêntico ao vivo nesta
classe** — a síntese sempre pega o nó `chip_ev|mid`, intocado pela reindexação: **o conserto não
está no pack, está na lógica**.

---

## (1) A síntese reconstruída — insumos × valor vivo na #54 × quem alarga

**Evidência-âncora #54** (confirmada no log `logs/shadow/decisoes.jsonl`, duas avaliações
2026-12-18T14:22:58Z e 14:23:00Z): `hero_cards=[3h,Qd]` (**Q3o**), `position=BB`,
`spot=call_off_vs_open_shove`, `gto_recommended=call`, `bot_action=call`. Contexto: BB 30,5bb vs
**open-shove 26,4bb + overcall**, PKO. (O schema do `decisoes.jsonl` não grava equity/pot/req; os
valores vivos abaixo foram **reconstruídos** chamando o próprio `advise_call_off` com a geometria
da #54 — pot HU vs pot com overcaller. Isto é reconstrução fiel do caminho, não leitura direta do
frame.)

Fórmula decisiva (`preflop_advisor.py:1916-1917`):
```
req_icm = clamp(req_eff + rp + ex_delta, 0.02..0.99)
action = 'call' if eq >= req_icm else 'fold'
```

| Insumo | Onde no código | Valor vivo reconstruído na #54 (shover CO, Q3o) | Alarga? |
|---|---|---|---|
| `eq` — equidade vs range de shove | `preflop_equity.py:143` `equity_vs_range` (1 range) | **0,33** (Q3o vs range de shove **15bb** emprestado) | — (mas inflada, ver abaixo) |
| `req` = `to_call/(pot+to_call)` | `preflop_equity.py:132` | HU: **0,468** · **com overcaller: 0,315** | **SIM — o maior** |
| overlay de bounty (PKO) | `preflop_advisor.py:1880-1884` → `req_eff` | req_eff cai p/ **0,428** (HU) / **0,296** (OC) | **SIM** |
| `rp` (risk premium ICM) | `preflop_advisor.py:1911` `_icm_risk_premium` | **0,0** (modo `pko` ⇒ RP=0; só `icm`/`pko_icm` dão RP) | não aperta (deveria) |
| `ex_delta` (exploit HUD) | `preflop_advisor.py:1915` | 0,0 (sem leitura 'high') | — |
| range do vilão (nó de shove) | `_shove_range_node` `preflop_advisor.py:1831` | nó **15bb** (open_shove não tem 20/25/30bb) | **SIM** (vilão largo→eq do hero ↑) |

**Veredito da #54 pela conta:** HU seria `eq 0,33 < req 0,468` ⇒ **fold** (são). Com o overcaller,
`req_eff` desaba para **0,296** (OC+PKO) ⇒ `0,33 ≥ 0,296` ⇒ **call**. **Quem alarga até o lixo é a
pot odds contaminada pelo dead money do overcaller** — ela sozinha move a exigência de 0,468 para
0,315 e vira Q3o (e ~120 outras mãos) de fold para call. O bounty e o bucket-15bb-emprestado
empurram na mesma direção; o RP (que deveria apertar) está zerado.

---

## (2) A CLASSE medida — 169 mãos, 4 contextos, vivo × candidato

Script `f51_medir_classe.py` (`python -I`). BB 30,5bb, shove 26,4bb, `to_call=25,4bb`,
`pot_HU=28,9bb`, `pot_OC=55,3bb` (overcaller cobre: +26,4bb de dead money), bounty 5bb (PKO).
Contagem em **labels** (de 169) e **% de combos** (de 1326). **Shover = CO** (representa um shove
de posição média/tardia como o da #54).

| Contexto | Vivo (labels) | Vivo (combo%) | Candidato (labels) | Q3o paga? |
|---|---|---|---|---|
| chip-EV · **SEM** overcaller (HU) | 26 | **13,1%** | 26 | não (fold) |
| chip-EV · **COM** overcaller | **147** | **80,1%** | 147 | **SIM** |
| PKO · **SEM** overcaller (HU) | 39 | 19,8% | 39 | não (fold) |
| PKO · **COM** overcaller | **159** | **91,0%** | 159 | **SIM** |

**Vivo == Candidato em todos os contextos** (a síntese sempre escolhe o nó `chip_ev|mid|15`, que a
reindexação F48 não alterou; só 11 nós `icm/bubble` diferem entre os packs e esses a síntese não
usa). **A classe não muda com a troca do pack — o defeito é a lógica.**

Lista de call do **chip-EV COM overcaller** (CO), 147 labels — o range podre em cru:
> AA, AKs..A2s, A5s, A4s, A3s, A2s, AKo, KK, KQs..K2s, AQo, KQo, QQ, QJs..Q2s, AJo, KJo, QJo, JJ,
> JTs..J2s, ATo, KTo, QTo, JTo, TT, T9s..T2s, A9o..T9o, 99, 98s..92s, A8o..T8o, 88, ..., **Q3o**,
> 33, 32s, A2o, **K2o**, Q2o, **J2o**, 22 — essencialmente **any-two**.

Lista de call do **chip-EV HU** (CO), 26 labels — razoável para um call-off HU:
> AA, AKs, AQs, AJs, ATs, A9s, A8s, A7s, AKo, KK, KQs, KJs, AQo, KQo, QQ, AJo, JJ, ATo, TT, A9o, 99,
> 88, 77, 66, 55, 44.

**Sensibilidade à posição do shover** (labels; confirma que a doença é a mesma em todo o eixo):

| Shover | chipev HU | chipev OC | pko HU | pko OC |
|---|---|---|---|---|
| UTG (tight) | 9 | **71** | 11 | **100** |
| CO (médio) | 26 | **147** | 39 | **159** |
| BTN (largo) | 29 | **153** | 44 | **164** |

Em todos, o overcaller **multiplica o range por 4–8×** (deveria **encolhê-lo**). PKO alarga ainda
mais sobre cada coluna HU.

---

## (3) Multiway — o nó tratou shove + overcall como UM shover só? **SIM (ignorado).**

Evidência no código, não anedota:

1. **A estrutura DETECTA o overcaller.** `infer_live_spot` → `preflop_advisor.py:300`:
   `return dict(spot='vs_open_shove', opener=opener, callers=c['n_callers'], allin=True)`. O número
   de callers existe.

2. **A síntese NÃO recebe callers.** A assinatura de `advise_call_off`
   (`preflop_advisor.py:1839-1842`) não tem parâmetro de callers/multiway. O call-site
   (`preflop_advisor.py:1447-1459`) passa só `villain_position=spot['opener']` e `villain_vs` — o
   overcaller **não é passado**.

3. **A equidade é heads-up contra UM range.** `preflop_advisor.py:1893-1894`: `combos =
   range_from_node(node, ...)` (um nó, o do shover) e `eq = equity_vs_range(hero_cards, combos,...)`.
   Nenhum segundo range entra. O hero calcula equidade como se fosse 1-contra-1.

4. **O overcaller entra SÓ como dead money que afrouxa.** `pot_bb` vem cru do `table_state`
   (`preflop_advisor.py:1451`/`1506`) e inclui as fichas do overcaller; `required_equity` o soma ao
   pote (`preflop_equity.py:132`, docstring: *"pot_bb é o pote já na mesa (inclui o shove do vilão)"*)
   → a exigência **cai**. O sinal está invertido: um overcaller deveria **subir** a equidade exigida
   (você enfrenta DOIS ranges, um deles forte por ter dado cold-call num jam), e aqui ele a **baixa**.

5. **A guarda multiway que EXISTE não é alcançada pela síntese.** O caveat/flag
   `MULTIWAY_%d_CALLERS_APPROX_VS_OPEN` (`preflop_advisor.py:1522-1529`) está no ramo do `result`
   genérico (nó validado do pack). A síntese do call-off **retorna antes** — `return co` em
   `preflop_advisor.py:1489` (ramo NO_VALIDATED_NODE) e `:1519` (ramo bounty) — então nunca chega a
   1522. O multiway é **detectado e descartado**.

6. **Confirmação externa (teoria do próprio projeto).** Skill `poker-preflop-mtt`: *"os calls de quem
   não fecha a ação saem largos demais no trainer (BTN vs CO: 23% no modelo, ~16% na referência),
   porque **o modelo não tem overcalls**. Corrigir isso é prioridade no solver."* O defeito é conhecido
   e está documentado.

---

## (4) Adjudicação da classe + locus da correção

### Range CORRETO (por Nash/preço/stack/ICM; skills `poker-icm-mtt`, `poker-preflop-mtt`)

**Contexto A — HU, BB vs open-shove ~26bb (sem overcaller).** Referência de call do BB vs shove:
~20bb ⇒ ~13% de call; a 26bb o shove é raro e mais forte ⇒ **mais tight**. Em chip-EV ≈ **12–14%
dos combos** (pares médios+, Ax forte, KQ/KJ, broadways suited). Em ICM/PKO perto da bolha, o RP
aperta mais ⇒ **~8–11%**. O motor entrega **13,1% (chip-EV HU)** e **19,8% (PKO HU)** — o chip-EV HU
está **no alvo**; o PKO HU já está **largo** (o bounty afrouxa sem o RP apertar). Q3o: **fold** nos
dois (correto).

**Contexto B — MULTIWAY, BB vs shove + overcall.** Contra DOIS ranges você precisa **bater os dois**,
e o overcaller tem range forte (deu cold-call num jam de 26bb). A equidade exigida **sobe** e o range
correto **encolhe drasticamente**: ≈ **premium only — QQ+/AK, no limite JJ+/AQs+** ⇒ **~3–6% dos
combos (~6–12 labels)**. O motor entrega **80,1% (chip-EV)** e **91,0% (PKO)** — um exagero de
**15–30×**. Q3o: **fold por larga margem** (eq ~0,33 vs exigência three-way bem acima de 0,50).

**Q3o como regressão:** hoje **paga** em multiway (chipev_OC e pko_OC); no range corrigido
**some** (fold) nos dois contextos multiway e segue fold no HU. ✔

### Locus da correção (arquivo:linha · insumo/fórmula/nó)

- **PRIMÁRIO — multiway não modelado (insumo = pot odds contaminada + range único).**
  `advise_call_off` (`preflop_advisor.py:1839`) + call-sites (`:1447-1459`, `:1502-1513`) +
  `required_equity` (`preflop_equity.py:132`). Correção: quando `spot['callers'] > 0` e **não há nó
  multiway validado**, a síntese **não pode auto-alargar** — deve ABSTER / cair na cobertura tight
  hand-aware (como já faz o commit-band em `:1467`), **nunca** tratar o dead money do overcaller como
  puro desconto de pot odds. Alternativa de modelagem: subir a exigência (segundo range / equidade
  multiway), não baixá-la. O `callers` precisa **chegar** a `advise_call_off`.
- **SECUNDÁRIO — range do vilão do bucket errado (nó).** `_shove_range_node`
  (`preflop_advisor.py:1831`); `open_shove` topa em **15bb** (buckets 5/8/10/12/15). Um shove de 26bb
  usa o range de 15bb (largo demais) ⇒ inflа a equidade do hero. Correção: marcar o call-off como
  **não-validado/abstém** quando o stack do shove está muito acima do bucket solved mais fundo de
  `open_shove`, ou acrescentar nós open_shove 20/25/30bb.
- **TERCIÁRIO — PKO sem ICM: afrouxa sem apertar (fórmula).** `_icm_risk_premium`
  (`preflop_advisor.py:338-352`) retorna **0 em modo `pko`** (só `icm`/`pko_icm` dão RP), enquanto o
  overlay de bounty (`:1880-1884`) sempre afrouxa. Num PKO perto da bolha, operar em `pko_icm` (RP
  aperta) corrige o viés de mão-única. Correção: garantir que o modo operante carregue ICM, ou não
  aplicar o overlay de bounty sem o RP correspondente.

**Insumo culpado (resposta direta):** a **pot odds** — o `pot_bb` passado a `required_equity`
**inclui o dead money do overcaller** num nó que mede equidade contra um shover só. É esse insumo que
abre o range até o lixo; os demais (bucket-15bb, bounty, RP=0) empurram junto.

---

## Incertezas (honestidade)

- Os valores vivos exatos da #54 (equity/pot/req do frame) **não estão no log** (`decisoes.jsonl` não
  grava esses campos); foram **reconstruídos** chamando `advise_call_off` com a geometria da #54. A
  direção e a ordem de grandeza são robustas; os decimais dependem da geometria exata (ante, stack do
  overcaller) assumida.
- A posição exata do shover na #54 não foi lida do frame; medi UTG/CO/BTN — a doença (overcaller
  multiplica o range 4–8×) é **invariante à posição**.
- Os ranges "corretos" (A: 8–14%; B: 3–6%) são adjudicação teórica por referência (skills), não saída
  de solver multiway — que o projeto admite não ter. São o alvo de calibração, não um número de solver.

---

## (5) CONSERTO — implementado (adjudicação do Eduardo, pacote completo)

**Superfície:** `advise_call_off` e seu caminho (`preflop_advisor.py`). **Sem merge, sem push.**
Pack vivo (mtime 2026-12-07) e processos vivos **intocados**. Suíte: **329 testes passam, 0
regressão** (`test_preflop_advisor` 114 incl. roteamento/commit-authority + 215 dos demais).

### Diff resumido (arquivo:linha · o que mudou)

1. **PRIMÁRIO — gate multiway premium-only** (`preflop_advisor.py`):
   - Novo atributo de classe `PreflopAdvisor.MULTIWAY_COVER = {AA,KK,QQ,AKs,AKo}` (`~:1845`).
   - `advise_call_off` ganhou o parâmetro `callers=0` (`~:1850`) e um **gate ANTES de qualquer
     cálculo de equity/bounty/RP** (`~:1877`): se `callers>0`, mão ∈ `MULTIWAY_COVER` → `call`
     (cover, `execution_allowed=False`); **qualquer outra → `ABSTAIN` `MULTIWAY_NO_NODE_PREMIUM_ONLY`**.
     O dead money do overcaller **nunca mais** alcança `required_equity`.
   - `callers` plumbado pelas duas call-sites: `~:1461` (ramo NO_VALIDATED_NODE) e `~:1516` (ramo
     bounty-widen) passam `callers=spot.get('callers') or 0` (vindo de `infer_live_spot:300`).
   - **Guarda `:1522` tornada alcançável/efetiva** (gêmeo do #54 para shove ≤15bb COM nó HU
     validado): no ramo `result`/callers (`~:1537`), um `vs_open_shove` que o nó HU mandava `call`
     vira **`fold`** se a mão não for premium (`validated=False`, `execution_allowed=False`,
     caveat `MULTIWAY_CALLOFF_PREMIUM_ONLY_NONPREMIUM_FOLD`). Premium segue call.
2. **SECUNDÁRIO — range do shover pelo tamanho REAL do shove** (`preflop_advisor.py`): verificado
   que a seleção **já** usa a profundidade do shove (`_decision_stack = min(hero, shove_size)` em
   `~:1311` → `bucket_stack` → `_shove_range_node`), não o stack cheio do hero. **Não há "teto de
   15bb" no código** — o teto é do PACK (nós `open_shove` existem só em 5/8/10/12/15bb). Adicionado
   o flag honesto `SHOVE_RANGE_BORROWED_FROM_%dBB_FOR_%dBB_WIDER_INFLATES_EQ` (`~:1954`) quando o
   nó de shove é mais raso que o bucket pedido (sinaliza a inflação de equidade). **A cura real
   (nós open_shove 20/25/30bb) é mudança de PACK — fora desta superfície e do pack vivo intocável.**
3. **TERCIÁRIO — `pko` puro aplica RP** (`preflop_advisor.py:_icm_risk_premium` `~:345`): `mode='pko'`
   deixou de retornar 0; passa a aplicar o prêmio de risco da fase com o alívio de bounty (`×0.6`,
   como `pko_icm`). O overlay de bounty não afrouxa mais sem contrapeso.

### Provas (antes → depois; shover CO; `f51_medir_classe.py`, `python -I`)

| Contexto | ANTES (labels / combo%) | DEPOIS (labels / combo%) |
|---|---|---|
| chip-EV **HU** (sem overcaller) | 26 / 13,1% | **26 / 13,1%** (inalterado ✓) |
| chip-EV **COM overcaller** | 147 / 80,1% | **5 / 2,6%** |
| PKO **HU** | 39 / 19,8% | 29 / 14,6% (RP do ponto 3 aperta) |
| PKO **COM overcaller** | 159 / 91,0% | **5 / 2,6%** |

Multiway (chip-EV e PKO) → exatamente **{AA, KK, QQ, AKs, AKo}** = 5 labels / **2,6% dos combos**
(= o conjunto premium adjudicado; faixa premium-only). Vale para **todo shover** (o gate é por mão,
independe da posição): UTG/CO/BTN OC → 5 em todos. Candidato reindexado = idêntico ao vivo (5).

**As 4 provas obrigatórias:**
- **Q3o, K2o, 32s → fold em TODO multiway** (chip-EV OC e PKO OC): ✔ (regressão da #54 fechada —
  Q3o abstém nas duas avaliações).
- **AA / KK / QQ / AKs / AKo → pagam (cover)** no multiway (chip-EV OC e PKO OC): ✔.
- **HU inalterado**: chip-EV HU estável em **26 labels / 13,1%** (`callers==0` não dispara o gate): ✔.
- **Largura multiway cai pra premium-only**: 80–91% → **2,6%** (~5 mãos): ✔.

### Incertezas honestas do conserto
- O **ponto 2 é, para a #54, praticamente um no-op de decisão** (HU estável): não há nó `open_shove`
  mais fundo que 15bb no pack para substituir o range emprestado; o conserto de código só **sinaliza**
  a inflação. Remover o teto de verdade exige acrescentar nós ao pack (mudança de pack, não autorizada
  nesta superfície).
- O **2,6%** sai exatamente do conjunto fixo {QQ,KK,AA,AKs,AKo} (5 mãos) adjudicado — levemente abaixo
  da faixa teórica "~3–6%" que eu havia estimado; está dentro do espírito premium-only e é a regra
  pedida ao pé da letra.
- **PKO HU mudou (19,8% → 14,6%)** por efeito do ponto 3 (RP agora aplicado no pko puro). Não era um
  alvo de estabilidade (o alvo estável é só o chip-EV HU); é o aperto de ICM pretendido.
