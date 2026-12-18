# F46 — Guarda anti-degenerado (worktree, trava de execução)

**Frente:** F46 · programa *Melhoria do Pré-Flop*, Fase 1 (régua H/S/C).
**Natureza:** PATCH em worktree, GATED (nada arma, nada mergeia, nada toca na linha viva nem no pack).
**Data:** 2026-12-17 · **Worktree:** `_wt_f46` · **Branch:** `frente/f46-guarda-anti-degenerado`
**Base (prova):** F44 (`frente/f44-degen-alcancabilidade`, doc `F44_DEGEN_ALCANCABILIDADE_2026-12-17.md`).

---

## VEREDITO (1 linha)

> A degeneração é detectada no `preflop_advisor` (propriedade da MIX, no lookup) e marca o nó servido com
> `degenerate_jam=True` **sem alterar o nó**; o `suprema_act` transforma esse flag em **ABSTAIN (fallback SEM
> CLIQUE)** até a adjudicação da régua. Calibrada, a guarda **pega 46 dos 49 nós da F44** (15/20/25bb) e
> **PRESERVA 3 por design** (SB `open_shove` 8/10/12bb ≈ Nash push/fold). Testes verdes nos dois sentidos.

---

## 1. Critério de "degenerado" (com a armadilha evitada)

Um nó é **degenerado** quando a ação agressiva `all_in` tem frequência `>= 0.99` em **TODAS as 169 classes**
(fold=0 em tudo) — ou seja, **jam ANY-TWO**, incluindo o lixo absoluto (72o/32o). Mas o critério de frequência
**sozinho não basta**: um **push/fold curto LEGÍTIMO do Nash** também jama quase any-two em stacks baixos
(ex.: SB open-jam 8-12bb ≈ Nash — F44 §4). Bloquear esses seria quebrar jogo correto.

Por isso o critério **combina** a degeneração da mix com um **GATE DE STACK** onde o jam-ATC é *provadamente*
spew, e só dispara num nó **autoritativo servido direto**. Condições (TODAS):

1. **Spot de shove** — `spot ∈ NASH_SHADOW_SPOTS` (`open_shove`, `vs_open_shove`, `3bet_shove`). Cobre os 49
   (44 `3bet_shove` + 5 `open_shove`).
2. **Recomendação `all_in`** (a mix recomenda jam).
3. **Degeneração estrita** — `freq['all_in']` tem 169 entradas, **todas `>= DEGENERATE_JAM_FREQ (0.99)`**.
4. **Autoritativo direto** — `validated=True` no contrato do `advise` (nó validado servido SEM
   borrow / sombra Nash / ref-de-spread). Sombras Nash largas (validated=False) seguem o próprio fluxo
   (floor ICM), **não** entram na guarda.
5. **GATE DE STACK** — `bucket > DEGENERATE_JAM_MIN_BB`, com **`DEGENERATE_JAM_MIN_BB = PUSHFOLD_MAX_BB = 12`**
   (fronteira canônica já existente da zona de push/fold puro). Pega 15/20/25bb; **preserva ≤ 12bb**.

### 1.1 Limiar — justificativa empírica (scan read-only do pack vivo)

- **Frequência `== 169/169`** (não `~168`): o scan de `nvt-ranges-validados.json` mostra separação limpa —
  **EXATAMENTE 49** nós batem `all_in>=0.99 em 169/169`; o nó não-degenerado mais largo fica em **168/169**
  (um nó de **12bb**, `icm|bubble|12|3bet_shove|BB|CO|-`). Exigir **todas as 169** isola os 49 **sem margem de
  falso-positivo**. (Teste `test_jam_largo_mas_nao_169_NAO_marcado` trava essa borda.)
- **Gate `> 12bb`**: dos 49, por bucket — `25bb×26`, `20bb×10`, `15bb×10`, `12bb×1`, `10bb×1`, `8bb×1`. Os
  três `≤12bb` são **todos `SB open_shove` blind-vs-blind** — que a própria F44 §4 classifica como **≈Nash**
  (dano baixo; o 15bb "já é largo demais"). Logo `> 12bb` pega os **46 provadamente-spew** (incl. a batalha de
  blinds 15bb vivo-provada) e **poupa os 3 legítimos**. Usar `PUSHFOLD_MAX_BB` como fronteira é o anchor
  canônico do repo (`<=12bb` = regime de push/fold puro).

> **O que o critério NÃO faz:** não olha id (dois formatos de id no pack — `|` e `:`); gateia pelo **bucket de
> runtime** (`bucket_stack`), robusto. O nó `open_shove|BTN|15` de id atípico snapa para bucket 15 em runtime →
> **é pego** (verificado).

### 1.2 Cobertura dos 49 (prova via `advise()` sobre o pack VIVO, read-only)

Rodando `advise(hero_cards=72o, …)` para cada um dos 49 nós degenerados, com o contexto exato de cada nó:

| | nº | detalhe |
|---|---:|---|
| **FLAGGED** (`degenerate_jam=True`) | **46** | `15bb×10`, `20bb×10`, `25bb×26`; todos `served=True` (o nó degenerado É o servido — casa a alcançabilidade da F44) |
| **SPARED** (por design) | **3** | `icm|bubble|{8,10,12}|open_shove|SB||-` — SB blind-vs-blind ≈ Nash |

Inclui o leak **vivo-provado** (`pko|mid|15|3bet_shove|BB|SB|-`, o 74o que CLICOU) → agora `degenerate_jam=True`.

---

## 2. A guarda (impede o CLIQUE, não altera o nó)

- **Detecção** (`preflop_advisor.advise`, logo antes do `return` final do contrato ADVICE): quando as 5
  condições batem, seta **`base['degenerate_jam'] = True`** e anexa o caveat
  `DEGENERATE_JAM_ANY_TWO_169_<bb>bb_BLOCKED_ATE_REGUA`. **Não** mexe em `recommended` (segue `all_in`), **não**
  mexe na mix, **não** toca o nó/pack. O nó continua íntegro para a régua.
- **Execução** (`suprema_act.plan_action`, hunk no topo, antes do dispatch de `fam`): se
  `advice.get('degenerate_jam')` → **`return ABSTAIN` com `reason='DEGENERADO_JAM_ANY_TWO_BLOQUEADO'`**. Nunca
  clica — nem all-in, nem rebaixa. Fallback SEM clique até a adjudicação.

O flag sobrevive ponta-a-ponta: no fluxo vivo o gate de 3bet-jam (`preflop_advisor.py:1360`) faz
`result = _jam` (o dict do `advise`), e o `open_shove` idem via `advise_first_in` — o top-level
`degenerate_jam` não é removido pelas mutações posteriores (`caveats`/`sizing`).

---

## 3. Superfície declarada (regra 9) e dependências de merge

| Superfície | Arquivo | Natureza da edição |
|---|---|---|
| **Detecção** | `preflop_advisor.py` | 2 constantes novas (`DEGENERATE_JAM_FREQ`, `DEGENERATE_JAM_MIN_BB`) + 1 bloco no fim de `advise()` |
| **Guarda** | `suprema_act.py` | 1 hunk no topo de `plan_action` (antes do dispatch `fam`) |

- **Rebase/ordem sobre a F33:** a detecção **vive no advisor** → **REBASEIA sobre a F33 e mergeia DEPOIS dela**
  (regra 9). Declarado.
- **Reuso do contrato F41/F43 (hunk DISJUNTO):** a guarda reusa o padrão `→ ABSTAIN` que a F41/F43 criaram no
  `suprema_act`, mas num **hunk distinto e anterior** ao dispatch de `fam`, e keya num **flag próprio
  (`degenerate_jam`)**, nunca em `sizing.blocked`. **Não colide** com a F41 (dentro de `fam==RAISE`,
  `four_bet`) nem com a F43 (dentro de `fam==ALL_IN`, `sizing.blocked`). As três coexistem; se F41/F43/F46
  forem para a mesma `suprema_act`, os hunks são disjuntos (topo × RAISE × ALL_IN).
- **⚠️ Colisão potencial com a F47 (declarada):** a **F47 também toca `preflop_advisor.py`** (`advise_first_in`,
  conserto do limp-trap). **F46 NÃO edita `advise_first_in`** — edita o fim de `advise()` (bloco antes do
  `return` do contrato ADVICE) e o cabeçalho de constantes. As regiões são **disjuntas** no arquivo, mas **a
  superfície-arquivo é a mesma** → **pela regra 9, a ordem de merge precisa ser coordenada** (quem entrar
  depois rebaseia). Não há sobreposição de linhas hoje; registro aqui para a coordenação decidir a ordem
  (sugestão: F33 → {F41, F43, F47, F46} rebaseando cada um sobre o anterior na superfície que compartilham).

---

## 4. Testes (`test_f46_guarda_anti_degenerado.py` — 13, nos dois sentidos + regressão)

**Detecção (advisor):**
- degenerado 15bb `3bet_shove` BB vs SB (o caso vivo) → `degenerate_jam=True`, `recommended` intacto (`all_in`);
- degenerado 25bb e `open_shove` 15bb → marcados;
- **sentido oposto:** push/fold curto 10bb e 12bb (any-two) → **NÃO** marcados (jamam);
- jam 168/169 (folda 1 classe) → **NÃO** marcado (critério estrito 169/169);
- degenerado porém `validated=False` → **NÃO** marcado (só nó autoritativo direto).

**Guarda (execução):**
- `degenerate_jam=True` + botão All-in legal → **ABSTAIN** (não clica);
- all_in legítimo (sem flag) → **ALL_IN** (clica); flag ausente/False e fold comum → intocados (regressão).

**Ponta-a-ponta:** `advise()` do nó degenerado → `plan_action` = ABSTAIN; `advise()` do curto 10bb →
`plan_action` = ALL_IN.

```
13 passed (test_f46). py_compile OK (preflop_advisor.py, suprema_act.py, test_f46).
Regressão verde: test_suprema_act (21), test_preflop_advisor (75), test_sizing (9),
  test_suprema_act_jam, test_shove_zone_coverage (7), test_nash_shadow (12),
  test_vs3bet_premium_short_jam (101), test_preflop_live_coverage (7), test_squeeze_sizing.
```

---

## 5. Fronteiras respeitadas

- **Nada arma, nada mergeia, nada toca na linha viva.** Patch GATED na worktree `_wt_f46`.
- **Nenhum nó / tabela / pack alterado** — a guarda só MARCA e IMPEDE O CLIQUE; o conteúdo degenerado segue
  íntegro para a adjudicação da régua (Eduardo).
- Superfície declarada; dependências de merge (F33, e colisão-de-arquivo com F47) declaradas em §3.
