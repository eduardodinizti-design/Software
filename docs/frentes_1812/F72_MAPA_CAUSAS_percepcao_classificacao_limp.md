# F72 — Mapa de causas: PERCEPÇÃO × CLASSIFICAÇÃO de limp (CENSO, sem conserto)

Branch: `frente/f72-percepcao-classificacao-limp` (off 7cc2345). Read-only sobre
corpus (`logs/suprema_raw/`) + sessões 17–18/12. NADA tocado em produção/pack/linha viva.
Pack usado nas sondas = o VIVO: `nvt-ranges-eduardo.json` + `nvt-ranges-validados.json`
(58 MB, 18/12 12:24) + `nvt-ranges-deep.json`, carregados como o agente carrega
(`assistir_suprema.load_advisor`).

Origem: **87o SB vs limp UTG ia RAISE** (relato ao vivo do Eduardo; fora do log).
Hipótese do Eduardo: *o limp pode não estar sendo identificado*. 87o é o ponto de
entrada, não o escopo.

---

## VEREDITO EM UMA LINHA

As duas causas se **separam limpo**:

- **CLASSIFICAÇÃO (correta p/ o 87o):** quando o limp É percebido, **lixo NUNCA sobe
  para raise/all-in** — 87o folda em TODA célula (169 mãos × SB/BB/BTN/CO × 10–40bb ×
  chip_ev/icm/pko/pko_icm). Logo a classificação NÃO é a causa do raise do 87o.
- **PERCEPÇÃO (única rota para o raise):** o raise do 87o só aparece quando o limp é
  **derrubado** — aí o SB cai em `first_in`/blind-war e a range larga de open do SB
  (~91%) **raisa 87o a 20bb / JAMA a 25bb**. É um defeito de PERCEPÇÃO, não de range.
- **MAS**: no corpus de 17–18/12, a reconstrução de limp se mostrou **sólida** (~38
  spots de pote limpado puro, **0 misses sistemáticos**). O raise do 87o é compatível
  com um miss **transiente/por frame** (flicker/`chips_round` stale/frame `state_none`),
  não com um bug de lógica no detector de limp. As fragilidades arquiteturais que
  PERMITEM o miss transiente estão nomeadas abaixo.

Há ainda uma **lacuna de classificação secundária** (não é a causa do 87o): lixo PURO
**COMPLETA (limp)** no SB vs limp em vez de foldar, quando a recomendação-base herdada
já era passiva (contradiz a doutrina F33 "lixo puro → fold").

---

## 1. PERCEPÇÃO — onde a sequência de ações é reconstruída

### 1.1 Cadeia de código (os pontos exatos)
1. **`suprema_state.SupremaTable.to_table_state`** (`suprema_state.py:490-546`) — monta
   `bets=[{seat, bet_bb}]` iterando sobre **`active_seats()`** (`:532`), com
   `bet_bb = chips_round/bb` (fallback `chips`) (`:544-546`).
   - `active_seats()` (`:445-453`) = assentos **não sit-out e `role != ROLE_FOLD(40)`**.
   - Posição ancorada em blinds verdadeiros (role 82/93) → `_positions_from_blinds`,
     senão `assign_positions(dealer)` (`:522-524`).
2. **`strategy.scenarios.from_table_state` → `classify`** (`strategy/scenarios.py:155,63`)
   — classificador ÚNICO. `_is_voluntary_limp` (`:48-60`) conta limp quando
   `|bet − bb| ≤ max(0.05, 0.1·bb)` e a posição não é o post forçado do BB/SB. Pote só
   com limps (sem raiser) → **`scenario='limped'`**.
3. **`infer_live_spot`** (`preflop_advisor.py:367-403`) — ADAPTADOR. **`'limped'` →
   `spot='first_in'`** (`:380-383`), passando `limpers=c['n_limpers']`.
4. A rota de iso/limp-behind no `advise_from_reading` recomputa o nº de limpers por uma
   **SEGUNDA fonte**, `sizing.count_limpers(table_state)` (`preflop_advisor.py:1901`),
   e NÃO usa `spot['limpers']` da classify.

### 1.2 Como o 87o vira RAISE (prova mecânica)
Sonda A/B (hero SB, chip_ev), limp percebido × não-percebido:

| stack | COM limp (87o) | SEM limp = first_in (87o) | nó do raise/jam SEM limp |
|------:|:--------------:|:-------------------------:|:--|
| 15bb  | fold | fold | — |
| 20bb  | **fold** | **raise** | `chip_ev\|mid\|20\|open_raise\|SB\|\|-` (validated) |
| 25bb  | **fold** | **all_in** | `chip_ev\|mid\|25\|open_raise\|SB\|\|-` (validated) |
| 30bb  | fold | fold | — |
| 40bb  | fold | fold | — |

→ Derrubar o limp roteia o SB para o **nó validado de open do SB** (range de blind-war
~91%), que raisa 87o a 20bb e jama a 25bb. **É exatamente o raise que o Eduardo viu.**
Com o limp percebido, 87o folda em todos os stacks. (ATo/K7s idem: só sobem de ação
quando o limp some.)

### 1.3 Prevalência de misses no corpus (replay do MESMO cérebro vivo)
Sonda de replay (`SupremaRouter`/`SupremaTable` + `to_table_state`, idêntico ao vivo;
read-only). Em cada decisão pré-flop do hero compara **limpers-verdade** (`chips_round`
cru por assento) × **limpers-percebidos** (`count_limpers` + `scenario=='limped'`):

| log | spots de limp puro (hero) | perceived_ok | miss genuíno | state_none |
|---|---:|---:|---:|---:|
| 18/12 c0 | 11 | 11 | 0 | 32 |
| 17/12 c0+c1 | 21 | 19 | **0** (2 "misses" = artefato da sonda¹) | 24 |

¹ Os 2 flags do 17/12 eram `limp_then_iso` e `pending` (SB raisou sobre limp / hero já
tinha aberto) — limp estava percebido (`perc=1`); não são pote-limpado-puro. **Zero
drops reais.**

**Leitura:** o detector de limp (`_is_voluntary_limp`/`count_limpers`) está correto e,
na sessão, segurou. O miss do 87o é **por frame** (não reproduz no replay deduplicado),
habilitado pelas fragilidades 1.4. `state_none` (32 + 24) = frames de hero-preflop onde
`to_table_state` abstém (cards/posição ilegíveis) — abstenção segura, não misroute.

### 1.4 Fragilidades que PERMITEM o miss transiente (causa-raiz arquitetural)
- **R1 — colapso `'limped'→'first_in'` sem guarda** (`preflop_advisor.py:380-383`): um
  limp derrubado vira um `first_in` LEGÍTIMO (SB abre), não uma abstenção. Não existe
  "eu esperava um limp aqui". **Não há rota nativa `vs_limp` para o SB** — o único nó
  `vs_limp` do pack é BB-vs-SB-complete (`:1747-1757`); SB vs limp sempre passa por
  `first_in`+aproximação de iso. Logo, a ausência de 1 limp é indistinguível de um pote
  genuinamente não aberto.
- **R2 — duas fontes de verdade para "nº de limpers"**: `classify.n_limpers`
  (`scenarios.py`) × `sizing.count_limpers` (`sizing.py:72-82`). Divergência conhecida:
  `count_limpers` **exclui SB e BB** (`positions.get(seat) not in ('BB','SB')`), então
  um **SB-complete** (limp do SB) é limp para a `classify` mas 0 para `count_limpers`.
  O bloco de iso (`:1901`) decide por `count_limpers` → num pote onde o único "limp" é o
  complete do SB, a rota de iso/limp-behind nem dispara.
- **R3 — `_SpotGate STABLE_FRAMES=1`** (`assistir_suprema.py`): decide na 1ª leitura
  válida. Um drop de limp de 1 frame JÁ é decidível → clica/recomenda no frame ruim.
- **R4 — `chips_round` por `active`**: `to_table_state` lê `bets` de `active_seats`
  (role≠40). Um frame onde o role do limper é lido como fold, ou `chips_round` ainda não
  postou/zerou, apaga o limp dos `bets` sem qualquer erro.

### 1.5 Consistência do pote (item b do brief) — sinal EXISTE mas NÃO fecha o misread
- Instrumento presente: `_derived_preflop_pot` (`suprema_state.py`) = Σ`chips_round` dos
  **`_hand_seats`** + antes; `_derived_pot_used` compara vs o oficial quando chega e
  loga `[POT-VALID] ... delta ... divergencias=N` (`:304-312`), com "oficial governa".
- **Furo estrutural:** o pote deriva de **`_hand_seats`**, a classificação de limp
  deriva de **`active`+`bets`** — **conjuntos de assentos DIFERENTES**. Um limp pode ser
  derrubado da ROTA de decisão (sumiu de `active`) com o pote **ainda exato** (seguiu em
  `_hand_seats`). Ou seja, **divergência de pote ≥1bb NÃO é proxy confiável de limp
  derrubado**, e um limp derrubado pode ocorrer com pote 100% certo.
- No corpus os deltas `[POT-VALID]` foram dominados por (i) pote oficial chegando com
  chips acumulados/multiway (grandes `+delta`) e (ii) ruído de ante/arredondamento
  (`±200` chips) — **nenhum diagnóstico de limp derrubado**, coerente com R1.5 e com a
  percepção ter segurado.

---

## 2. CLASSIFICAÇÃO — onde `_iso_worthy`/`_is_iso_hand` classifica

### 2.1 Cadeia de código
- `_is_iso_hand` (`preflop_advisor.py:151-177`) = VALOR (iso-worthy): 66+, Ax suited
  (wheel+A9s+), KQs/KJs/QJs/JTs, AKo/AQo/AJo/ATo/KQo.
- `_is_playable_speculative` (`:180-204`) = especulativa jogável: 22-55, suited ace,
  suited king, suited conn/gapper 54s+. **Offsuit sem par = lixo puro (fold).**
- `_iso_worthy` (`:1132-1201`) = régua larga por nó de open da posição (usada no CAP).
- Roteamento vs-limp em `advise_from_reading` (`:1901-1997`): 3 ramos pela régua
  `_is_iso_hand` → ISO-RAISE / LIMP-BEHIND(complete) / FOLD-lixo; deep gated por
  `_deep_iso` (`:1907`, exige stack≥20 e hero∈{BTN,CO,SB}).

### 2.2 Censo da classe (hero vs 1 limp UTG; recomendação por classe)
169 mãos; iso=27 combos, spec=35, trash=107. Trecho representativo (tabela completa no
anexo da sonda `f72_class_census.py`):

```
chip_ev SB 20bb | iso:{raise=27}        | spec:{call=35}           | trash:{fold=107}
chip_ev SB 25bb | iso:{raise=27}        | spec:{call16 limp19}     | trash:{fold62 limp45}
chip_ev BB 40bb | iso:{raise=27}        | spec:{call=35}           | trash:{check65 fold42}
chip_ev BTN 10bb| iso:{all_in=27}       | spec:{all_in34 fold1}    | trash:{fold=107}
icm     SB 30bb | iso:{raise=27}        | spec:{limp=35}           | trash:{fold18 limp89}
pko     BTN 20bb| iso:{raise=27}        | spec:{call33 fold2}      | trash:{fold=107}
pko_icm CO 25bb | iso:{raise=27}        | spec:{call18 fold17}     | trash:{fold=107}
```

**Achado-chave (confirma que classificação ≠ causa do 87o):** em **TODAS** as 96 células
(4 modos × 4 pos × 6 stacks), a classe **trash NUNCA recebe raise nem all-in**. O lixo só
recebe fold / check(BB grátis) / limp(complete). Agressão de lixo sobre limp é impossível
**desde que o limp seja percebido**. A subclasse especulativa (87o cairia aqui se fosse
suited; sendo 87**o** é lixo) se comporta certo: curto (<~20bb) JAMA/complete conforme
`JAM_OVER_LIMP`, deep COMPLETA (limp-behind), nunca folda jogável à toa.

### 2.3 Lacuna de classificação secundária (p/ adjudicação — NÃO é o 87o)
**Lixo PURO COMPLETA (limp) no SB em vez de foldar.** A regra `ISO_VS_LIMP_FOLD_LIXO_PURO`
(`:1929`, `:1959`) só dispara quando a recomendação-BASE herdada era `raise`/`all_in`
(gates `:1922` e `:1940`). Quando o nó emprestado já devolve passiva (`limp`/`call`), o
lixo **passa direto** e completa. Prova (SB, modo icm):

```
92o (iso=F spec=F -> doutrina: FOLD)  SB icm 30bb -> limp ; 40bb -> limp
J3o (iso=F spec=F)                    SB icm 30bb -> limp ; 40bb -> limp
Q4o (iso=F spec=F)                    SB icm 30bb -> limp ; 40bb -> limp
K2o (iso=F spec=F)                    SB icm 30bb -> FOLD (base era raise->reclass) ; 40bb -> limp
```

Contagem: SB icm 30–40bb ≈ **89 combos de lixo completando** por célula (vs 18 foldando);
chip_ev SB 25bb = 45 lixo completando. É SB-complete por 0,5bb (barato, OOP, multiway) —
menos nocivo que raisar, mas **contradiz a doutrina F33** e incha a range de continuação
do SB com lixo offsuit. Inconsistência: idêntica mão folda ou completa conforme o
humor do nó emprestado (raise vs limp), não conforme a mão.

---

## 3. Conserto de ROTA/código × buraco de RANGE (sourcing) — para adjudicação

| # | Causa | Tipo | Onde |
|---|---|---|---|
| R1 | `'limped'→first_in` sem guarda "esperava limp"; sem rota `vs_limp` nativa p/ SB | **rota/código** | `preflop_advisor.py:380-383`, `:1745-1813` |
| R2 | Duas fontes de nº-de-limpers (classify × `count_limpers`); `count_limpers` exclui SB-complete | **rota/código** | `preflop_advisor.py:1901` × `sizing.py:72-82` |
| R3 | `_SpotGate STABLE_FRAMES=1` decide no 1º frame (drop transiente é acionável) | **rota/código** | `assistir_suprema.py` |
| R4 | `bets` por `active`/`role`; frame com role/`chips_round` ruim apaga o limp | **rota/código (percepção)** | `suprema_state.py:532-546, 445-453` |
| R5 | Pote derivado de `_hand_seats` ≠ limp de `active`+`bets` → delta de pote não detecta limp derrubado | **rota/código** | `suprema_state.py:478-486` × `:532-546` |
| C1 | Lixo puro COMPLETA no SB (regra fold-lixo só cobre base raise/all_in) | **rota/código** (doutrina F33 já decidida; falta só gating) | `preflop_advisor.py:1922, 1940, 1929/1959` |

**Nenhum buraco de RANGE/sourcing identificado nesta frente** — o pack tem os nós
necessários (open do SB validado, vs_limp 25bb, iso por posição). As seis causas são de
rota/código/percepção. A classificação de VALOR×ESPECULATIVA×LIXO está correta; o que
falha é (i) a PERCEPÇÃO entregar o limp ao classificador de forma estável e (ii) um
gating incompleto da regra de fold-lixo no ramo passivo do SB-complete.

## Reprodutibilidade
Sondas read-only em `scratchpad` (não versionadas): `f72_class_census.py` (censo de
classificação, 96 células), `f72_perc_probe.py` (replay de percepção vs verdade-crua).
Pack vivo + logs do `_repo_software/logs/suprema_raw/`. Nenhuma tocou produção.
