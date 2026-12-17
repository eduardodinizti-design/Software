# F24 — ICM/PKO pós-flop (SPEC, só papel)

**Data:** 2026-12-16 · **Jogador:** Henrique · **Dono:** Eduardo · **Auditora:** Camille
**Frente:** F24 — desenho (spec) da aplicação PÓS-FLOP do ICM/PKO. **Worktree:** `_wt_f24` ·
branch `frente/f24-icm-pko-posflop-spec` (base no baseline integrado `7bd530e`).
**Escopo (Regra 9):** **papel apenas.** Leitura read-only do código + ESTE doc. **NENHUM CÓDIGO**,
nenhuma GUI, nenhum arme. A fiação em sombra abre como **frente própria** (padrão F18) depois daqui.

> **Honestidade de sourcing.** Todo número abaixo é **citado da fonte** (arquivo:linha, doc de frente,
> ou a skill `poker-icm-mtt`) ou marcado **PENDENTE / não-verificado**. Nenhum número é fabricado.
> Onde a base real não confirma um dado (ex.: o corpus de "285 KOs"), está dito explicitamente.

---

## 0. Ground truth — o que o pós-flop faz com ICM/PKO hoje (lido do código)

1. **`postflop_advisor._advise_postflop_impl(..., mode='chip_ev', ...)`** (`postflop_advisor.py:412`)
   **recebe** o `mode` (chip_ev / icm / pko / pko_icm), mas **não o usa** para decidir. A única coisa
   que o `mode` faz pós-flop é **carimbar um caveat**:
   ```
   472  if mode != 'chip_ev':
   473      caveats.append('ICM_PKO_NOT_APPLIED_POSTFLOP')
   ```
   A decisão (made/draws/textura/equity-vs-range/pot-odds/tiers) é **chip-EV pura**. Toda saída
   pós-flop carrega `execution_allowed=False` (`:478`) — o pós-flop é exploratório; o clique vivo só
   vem pelo carve-out de autoridade (`commit_authority.py`), fora desta frente.

2. **A auto-detecção de estágio JÁ CHEGA no pós-flop** (`suprema_icm_stage.py`): a fiação viva
   (`assistir_suprema` → `advise_from_suprema`) resolve `(mode, stage)` da `table.mtt` viva
   (`players_left`/`places_paid`/`avg_stack`) + stack do herói e **já troca `chip_ev→icm` / `→pko`**
   antes de chamar o advisor. Ou seja: **quando o Henrique está na bolha, o pós-flop JÁ recebe
   `mode='icm'`/`'pko_icm'` e `stage='bubble'/'ft'` — e só carimba o caveat.** O sinal existe; falta o
   consumo.

3. **O pré-flop JÁ aplica ICM/PKO** no call-off (template a portar):
   `preflop_advisor.advise_call_off` (`:1839`) →
   `req_icm = req_eff + rp + ex_delta ; action = 'call' if eq >= req_icm else 'fold'` (`:1916-1917`),
   com `rp = icm_rp.risk_premium(mode, stage, hero_stack, villain_stack, to_call_bb, table_stacks)`
   (`:1906`) e `risk_advantage` (`:1909`). O bounty entra como overlay que **baixa `req_eff`**
   (caveats `PKO_BOUNTY_OVERLAY_*`, `:1928-1930`).

4. **O engine de referência ICM está pronto e calibrado** (`icm_rp.py`), e é **agnóstico de rua** — ele
   recebe stacks/estágio/pote, não sabe se é pré ou pós-flop. As peças já existem:
   - `risk_premium(mode, stage, hero_stack, villain_stack, to_call_bb, field_fraction, table_stacks)`
     → RP efetivo, bounded `[0, RP_CAP=0.30]` (`icm_rp.py:99`).
   - `risk_advantage(stage, hero, villain)` → par de RP + vantagem (quem pressiona) (`:121`).
   - `bounty_power(bounty_bb, hero_stack, villain_stack, pot_bb, to_call_bb)` → fração de pote extra
     do bounty, **só quando o hero COBRE** (`:134`).
   - `required_equity_icm(pot_odds, rp, bounty_pot_fraction)` → equity mínima com ICM + desconto de
     bounty (`:157`).

   **Conclusão do inventário:** o pós-flop é **greenfield de consumo, não de modelo** — o modelo RP já
   existe e já é alimentado com `(mode, stage)` vivos; o que falta é um **seam que leia `icm_rp` no
   pós-flop** sobre o nó de call-off/stack-off.

---

## 1. Em que NÓS o risk-premium MORDE no pós-flop

Fundamento teórico (skill `poker-icm-mtt`, resumo dos materiais Reg Life): *"[o RP] afeta tudo: RFI,
resteal, 3bet, flat, 4bet, defesa do BB e o **pós-flop (menos c-bet, sizes menores, menos
check-raise)**."* Logo o pós-flop ICM tem **dois regimes**, e a mordida é muito desigual entre eles.

### 1.A — Nó de MÁXIMA mordida: CALL-OFF / STACK-OFF pós-flop por all-in (prioridade 1)

É onde o chip EV ≠ $ EV de forma dura: pagar (ou empurrar) com o stack em risco **real** de bustar.
Fundamentado: o modelo RP é exatamente "equity extra além das pot odds para PAGAR um all-in"
(`icm_rp.py:8`), e a skill cita o call de all-in subindo de RP 1,2% (início) a 12,5% (bolha).

Nós concretos onde morde (todos pós-flop, com variância máxima):
- **Call de jam no turn/river** sob ICM: `pot_odds + RP` em vez de só `pot_odds`. Mais tardio que o
  pré-flop, com MAIS fichas comprometidas → o mesmo RP% pesa mais em fichas.
- **Stack-off do próprio hero** (o hero considera `all_in`/overbet-jam): há um path de jam pós-flop
  hoje — river bluff overbet com nut-blocker (`postflop_advisor.py:1514`) e o commit por valor. O RP
  **encolhe o range de valor que comita** e **mata o jam de blefe** (fold equity não compensa a
  variância ICM).
- **Check-raise all-in / raise de commit** (c-bet-raise, check-raise): a skill diz "menos
  check-raise" sob ICM. O nó de re-raise que vira stack-off é alta mordida.

Gate de quando ligar (reusa o que já é vivo):
- `mode ∈ {icm, pko_icm}` **e** `stage ∈ {bubble, ft}` (ou `field_fraction ≤ 0.25`) — a alta-pressão
  que o `suprema_icm_stage` já rotula. Fora disso, RP ~2-3,5% (leve): aplica-se mas a mordida é pequena.
- O nó tem de ser **commit real**: `to_call ≳ fração grande do stack` (stack-off) ou `recommended ∈
  {all_in, bet-que-comita}`. **Em pote raso (SPR alto) o RP quase não morde** — a mordida é função de
  quanto do stack entra em risco (é o `coverage_factor`/`to_call_bb/hero_stack` do modelo). Isto evita
  carimbar RP em todo flop.

### 1.B — Nó de mordida SUAVE: construção de pote pós-flop (prioridade 2, DIRIGE-advice no máximo)

Fora do stack-off, o ICM **inclina frequências/sizes**, não vira/não-vira binário:
- **Menos c-bet de blefe** e **sizes menores** (menos fichas na variância). Hoje a c-bet é chip-EV.
- **Menos check-raise / menos float caro.**
- **Overfold do bluff-catcher** marginal cresce sob ICM (pagar com a 2ª/3ª melhor mão custa mais $).

**Cerca de projeto para 1.B:** esses são efeitos de FREQUÊNCIA, difíceis de validar byte-a-byte e de
alto risco de "confiante-errado". **Recomendação:** 1.B fica **PENDENTE/papel** nesta fase; a sombra
abre **só no nó 1.A** (call-off/stack-off), que é mensurável (um limiar de equity vs um número) e é
onde o $ EV diverge mais do chip EV. 1.B só depois que 1.A estiver homologado e houver medição.

| Nó | Rua | Mordida | Fonte | Fase |
|----|-----|---------|-------|------|
| Call de all-in (bluff-catch/showdown) | turn/river | **ALTA** | `icm_rp` + skill (call-off 1,2%→12,5% bolha) | **1.A — sombra 1ª** |
| Stack-off do hero (jam/overbet-commit) | flop→river | **ALTA** | skill ("menos variância"), path `:1514` | **1.A — sombra 1ª** |
| Check-raise/raise que vira commit | flop/turn | ALTA | skill ("menos check-raise") | 1.A |
| C-bet de blefe / size | flop/turn | SUAVE (freq/size) | skill ("menos c-bet, sizes menores") | 1.B — PENDENTE |
| Overfold de bluff-catcher marginal | turn/river | MÉDIA | skill + F22 §1.1 (OF-1) | 1.B — PENDENTE |

---

## 2. Como o BOUNTY entra no call-off pós-flop

O mecanismo PKO **já existe e é agnóstico de rua** — é um desconto na equity exigida, não um bônus de
fichas. Só precisa ser chamado no nó pós-flop.

**Regra do modelo (`icm_rp.bounty_power`, `:134`):** o bounty **só se realiza quando o HERO COBRE o
vilão** — vencer ELIMINA e leva a cabeça. Vilão cobre o hero → bounty = 0 (pagar não elimina ninguém).
O retorno é a **fração de pote extra**: `pot_fraction = bounty_bb / (pot_bb + to_call_bb)`.

**Aplicação pós-flop (idêntica ao pré, só muda o pote):**
```
pot_odds_pos   = to_call / (pot + to_call)              # pote PÓS-FLOP (já inflado pelas ruas)
bp             = icm_rp.bounty_power(bounty_bb, hero_stack, villain_stack, pot, to_call)
req_icm        = required_equity_icm(pot_odds_pos, rp, bounty_pot_fraction=bp['pot_fraction'])
# == pot_odds_pos·(1 − bounty_pot_fraction) + rp   (icm_rp.py:163)
call  se  equity_estimada ≥ req_icm   senão fold
```
Diferenças do pré para o pós (todas a favor do pós ser MAIS sensível ao bounty):
1. **O pote pós-flop é maior** (inflou no flop/turn) → para o MESMO `bounty_bb`, o `pot_fraction`
   **cai** (o bounty vira fração menor de um pote grande). O desconto do bounty **pesa mais no river
   raso** (pote pequeno) e **menos no stack-off inflado**. É consistente e sai de graça da fórmula.
2. **No stack-off o hero que COBRE realiza o bounty ao vencer** → o PKO pode deixar o `req_icm`
   **abaixo** das pot-odds chip-EV (RP negativo líquido): "vilão curto coberto + cabeça gorda + a gente
   cobre ⇒ alargar o call pra CAÇAR" — exatamente o cenário do Eduardo já modelado em
   `suprema_bounty.hunt`/`bounty_targets` (seleciona o alvo `juicy = coberto + curto + cabeça real`).
3. **Dupla contagem evitada:** o bounty entra como **desconto de pot-odds**, NUNCA somado ao RP
   (`required_equity_icm` docstring, `:157`) — o mesmo cuidado do pré se mantém.

**Fonte do `bounty_bb` (gargalo herdado do pré, não resolvido por esta frente):**
- O valor por cabeça é lido do estado vivo: `suprema_state` grava `bounty_raw` por assento e
  `bounty_base = 2×min(reward)` de um KO visto (`suprema_state.py:263-274, 387-393`).
- A conversão cru→BB depende de `BOUNTY_CHIP_SCALE`, calibrado por `suprema_bounty.scale_from_state`
  (base do kodata + stack inicial). **Sem calibração → `note='SEM_CALIBRACAO'`, não estima
  (`suprema_bounty.py:24, 52-59`).** O OCR de pill de bounty **abstém sem ROI calibrada**
  (`table_reading/bounty.py:82-99`). ⇒ **PENDENTE herdado:** o overlay PKO pós-flop só morde quando o
  `bounty_bb` estiver calibrado; sem isso, degrada para ICM puro (sem desconto). Isso é **cerca, não
  bug**: nunca chutar bounty.

---

## 3. Que MEDIÇÃO prova antes de qualquer sombra (métrica de homologação ANTES da sombra)

Padrão F14/F18: a sombra só abre com **prova de invariância byte-a-byte** e **divergência enumerada**.
Defino a métrica ANTES, para não medir pra justificar depois.

### 3.1 Invariância (gate de merge, padrão F14) — OBRIGATÓRIO
- **Prova:** decisão viva **byte-a-byte idêntica** com o hook de sombra ICM-pós LIGADO vs
  DESLIGADO vs AUSENTE, sobre o corpus de frames pós-flop. O sidecar **anexa** campo `icm_shadow`/
  caveat e **NUNCA** muta `recommended`/plano/`execution_allowed`. Critério de aprovação: **100%
  idêntico** (como F19: 2.404/2.404). Kill-switch próprio respeitado; log próprio.

### 3.2 Divergência (enumerada antes de mergear) — a métrica que PROVA valor
Mede-se **onde a decisão chip-EV viva diverge da decisão ICM/PKO sombra**, só no nó 1.A:
- **Denominador:** nº de nós pós-flop de **call-off/stack-off** (commit real) sob `mode∈{icm,pko_icm}`
  no corpus. Chamo este número de `N_calloff_pos`. **É o primeiro número a produzir — hoje
  DESCONHECIDO/não-medido.**
- **Divergência ICM:** nº de nós onde `equity` fica **entre** `req_chipEV` e `req_icm` (= o call que o
  chip-EV faria e o ICM transforma em fold). Reportar como contagem + % de `N_calloff_pos`.
- **Divergência PKO:** nº de nós onde o desconto de bounty **re-abre** um call que o ICM fecharia
  (RP líquido negativo) — os alvos `juicy` cobertos+curtos.
- **Enumerar cada divergência** (frame, board, stacks, rp, bounty_fraction, req_chipEV→req_icm,
  decisão viva vs sombra) **antes** do merge — nunca um agregado cego.

### 3.3 Métrica de HOMOLOGAÇÃO (definida agora)
A frente de sombra entrega o pacote §7 só quando, sobre o corpus:
1. **Invariância = 100%** (OFF = SHADOW = SHADOW-sintético), senão REPROVA automática.
2. **`N_calloff_pos` > 0 e enumerado** — se for 0, a frente reporta "sem nó pós-flop sob ICM no corpus;
   divergência estrutural, não medida" (honesto, como a F22 fez), e a sombra fica em espera por captura.
3. **Divergência enumerada** (ICM e PKO separadas), cada caso rastreável ao frame.
4. **Carve-outs declarados:** SPR alto / pote raso (RP ~0) não entram; `mode=chip_ev` não entra;
   `bounty_bb` não calibrado degrada para ICM puro; `stage` leve (mid) aplica RP leve e é sinalizado.

### 3.4 O dado "285 KOs reais" — VERIFICAÇÃO HONESTA (achado de correção)
A ordem de ataque (F22/homologação) cita **"285 KOs reais"** como base do PKO. **Não localizei esse
corpus de 285 KOs nesta worktree `7bd530e`.** O que EXISTE de fato:
- **Captura viva de KO:** `suprema_state` lê `seat.ko` (contador) e `seat.bounty`/`bounty_raw` por
  assento, e deriva `bounty_base` de um KO visto (`:263-274, 387-393`).
- **Registro por torneio:** `session_summary` / `suprema_results` gravam `kos` por torneio nas linhas
  de carreira (`session_summary.py:98,141`; `suprema_results.py:164,234`), lidos pelo OCR do pop-up de
  classificação (`abate|elimina|cabeca`, `suprema_results.py:234`).
- **Mas:** `grep` por registros `"kos": N>0` em `*.json`/`*.jsonl` da árvore **não achou dataset
  agregado**; nenhum arquivo/doc contém "285" num contexto de KO.

⇒ **Marcação honesta:** o **mecanismo** de contar KOs é FUNDAMENTADO (código vivo acima); o **número
285** é **PENDENTE/não-verificado nesta árvore** — provavelmente vive na instalação do Eduardo
(histórico de carreira/registro acumulado), fora do repo. A medição §3.2 **não deve assumir 285**; deve
**contar** `N_calloff_pos` e os KOs pós-flop a partir do corpus/captura real, e reportar o que achar.

---

## 4. FUNDAMENTADO × PENDENTE (consolidado)

**FUNDAMENTADO na base (citado):**
- Modelo RP de referência pronto e calibrado, agnóstico de rua: `icm_rp.py`
  (`risk_premium`/`risk_advantage`/`bounty_power`/`required_equity_icm`). Calibração vs skill
  `poker-icm-mtt` (field 75%→2,2% … bolha→13,5%).
- Teoria de que o ICM **afeta o pós-flop** (menos c-bet/sizes menores/menos check-raise; call-off
  aperta): skill `poker-icm-mtt`.
- `(mode, stage)` ICM/PKO **já chegam vivos no pós-flop** via `suprema_icm_stage` → o pós-flop só não
  consome (`postflop_advisor.py:472-473`, caveat `ICM_PKO_NOT_APPLIED_POSTFLOP`).
- Template de consumo pronto no pré: `preflop_advisor.advise_call_off:1906-1917` (RP + bounty overlay).
- Mecânica de bounty pós-flop sai inteira do `bounty_power`/`required_equity_icm` + seleção de alvo
  `suprema_bounty.bounty_targets/hunt` (coberto+curto+cabeça). Captura viva de `seat.ko`/`bounty_raw`.
- Cobertura pós-flop ICM/PKO = **ZERO hoje** (F22 §1 #3, §2.3): greenfield confirmado.

**PENDENTE / não-verificado:**
- **`N_calloff_pos`** (nº de nós pós-flop de call-off sob ICM no corpus) — **não medido**; é o 1º número
  a produzir na frente de sombra.
- **Corpus "285 KOs reais"** — **não localizado nesta árvore**; mecanismo existe, número não verificado
  (§3.4). Não assumir.
- **`bounty_bb` calibrado** — `BOUNTY_CHIP_SCALE=None` por padrão; OCR de bounty abstém sem ROI. Sem
  calibração, o overlay PKO degrada para ICM puro (herdado do pré, não resolvido aqui).
- **Divergência pós-flop ICM/PKO** — não-medida (o engine não computa pós-flop). Sem sidecar, sem sombra.
- **Nó 1.B (freq/size)** — efeitos de frequência não validáveis byte-a-byte nesta fase; fica em papel.
- **Frames reais pós-flop sob ICM** — o único dump real (F22 §3) tem 11 decisões pós-flop e os packs HU
  não engajaram em MTT profundo/multiway; medição de pacote em frame real é anedótica. Captura de
  frames pós-flop na bolha/FT = pendente.

---

## 5. Como a SOMBRA abriria depois (frente própria, padrão F18)

**Não nesta frente.** Recomendação de encaminhamento:

1. **Dono único do seam pós-flop** (o mesmo seam de F18:
   `suprema_agente.py::_make_advice_hook._hook`, gated em `if _board:`), para não colidir com os
   sidecars já ligados (`postflop_antispew`, `rangebet_shadow`, `of1_shadow_live`).
2. **Sidecar novo `postflop_icm_shadow.attach_shadow(...)`** (nome a confirmar): lê o advice pós-flop
   já pronto + `(mode, stage, hero_stack, villain_stack, pot, to_call, bounty_bb, table_stacks)` do
   frame, chama `icm_rp.risk_premium` + `bounty_power` + `required_equity_icm`, e **anexa**
   `icm_shadow = {rp, risk_advantage, bounty_pot_fraction, req_chipEV, req_icm, shadow_action,
   diverges: bool}`. **Nunca** muta `recommended`/plano/`execution_allowed`. Kill-switch próprio
   (ex. `NVT_POSFLOP_ICM_SHADOW`, default shadow) + respeita o kill-switch global.
3. **Escopo da sombra:** só o nó 1.A (call-off/stack-off, commit real); carve-outs do §3.3.
4. **Entrega:** prova de invariância byte-a-byte (§3.1) + `N_calloff_pos` + divergência enumerada
   (§3.2) + pacote §7 (divergência, carve-outs, kill-switch, invariância). **Nada arma; o pacote volta
   pro Eduardo.** Armar (DIRIGE-advice → carve-out de clique) é sempre gesto do Eduardo, fora da sombra.

> Este doc é **spec/papel** — não implementa nada, não toca o caminho vivo. A fiação em sombra do nó
> 1.A abre como frente própria a partir daqui.
