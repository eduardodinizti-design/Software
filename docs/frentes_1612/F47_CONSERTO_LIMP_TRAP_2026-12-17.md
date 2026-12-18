# F47 — Conserto do limp-trap na raiz (ingestor HRC + pack candidato)

**Frente:** F47 · programa *Melhoria do Pré-Flop*, Fase 1 · **CONSERTO** (worktree própria).
**Natureza:** patch do ingestor + pack CANDIDATO local + A/B + testes. Zero merge, zero push, zero
toque no pack vivo, zero clique/arme.
**Data:** 2026-12-17 · **Worktree:** `_wt_f47` · **Branch:** `frente/f47-conserto-limp-trap`
**Insumo:** F45 (`git show frente/f45-confronto-aa-sb:docs/frentes_1612/F45_CONFRONTO_AA_SB_2026-12-17.md`,
commit `720ef55`) — limp-trap PROVADO.

---

## 0. Resumo executivo

1. **Limp-trap CONSERTADO na raiz (ingestor).** O SB first-in agora é um nó CANÔNICO
   (`open_raise:SB`) montado de `limp.sb` por RECONCILIAÇÃO: `call`→**`limp`** (completar o blind),
   `fold`→fold **REAL**. O resíduo do `rfi.SB` nunca mais vira fold mascarado; se não reconciliar,
   **IngestError barulhento** (testado nos dois sentidos).
2. **Auditoria (parte 2): o padrão resíduo→fold é ESTRUTURALMENTE SB-exclusivo.** `BB` nunca é
   first-in (não aparece em `rfi`); o único bloco de limp first-in do schema HRC é `limp.sb`. Guarda
   no ingestor dispara erro se um HRC futuro trouxer `limp.<outra_posição>`.
3. **Pack CANDIDATO local** (nunca o vivo): **21** nós `open_raise:SB` HRC-promovidos substituídos
   pelos corrigidos; **21** `sb_first_in` irmãos removidos (absorvidos — uma cópia canônica só). A/B
   por nó: o fold de cada premium vira **exatamente** a freq de limp.
4. **Consumo: execução JÁ suporta `limp`/`complete`** (`action_coordinator._ACTION_MAP['limp']='CALL'`;
   `suprema_act._FAM_CALL={'call','limp','overlimp','complete'}`). **Zero edição em `preflop_advisor.py`**
   — o advisor já monta o mix pelas ações do nó e recomenda `limp`. Verificado end-to-end.
5. 🚨 **DESCOBERTA CRÍTICA (bug SEPARADO, pack-wide): desalinhamento de ORDEM de mãos.** Os nós
   HRC-promovidos estão gravados em `hi.HANDS` (`AA,KK,QQ,…`), mas o pack vivo indexa TODO nó pela sua
   ordem global (`AA,AKs,AQs,…`). O advisor lê **a mão errada** em todo nó HRC (menos AA, índice 0).
   Ex. vivo: **KK SB 30bb icm → `all_in` 0.806** (deveria limpar 94%). Raiz: `promover_ranges` copia
   sem reindexar. Afeta TODOS os nós HRC (não só SB, não só o limp-trap) e provavelmente as frentes
   F44/F46. O candidato reindexa os 21 nós SB para a ordem do pack, então o conserto do limp chega
   corretamente ao vivo PARA ESSES 21; o resto exige frente dedicada (ver §6).

**Pack vivo NÃO foi tocado** (só-leitura; candidato escrito em caminho LOCAL do worktree). Confirmado em §7.

---

## 1. Parte 1 — INGESTOR (`hrc_ingest.py`): o conserto

### 1.1 Mecanismo (recap F45) e a correção

O HRC guarda a estratégia de SB first-in em DOIS lugares: `rfi.SB` = `{raise, shove}` (soma < 1 de
propósito) e `limp.sb` = `{fold, call, raise, allin}`, onde **`call` = limpar/completar** e `fold` =
fold REAL. O código antigo montava `open_raise:SB` só de `rfi.SB` e o `_derive_fold` enfiava a massa
que falta (= o limp) no `fold` → "AA folda 88%" era "AA **limpa** 88%".

**Prova de que `limp.sb` é a decomposição canônica (corpus inteiro, 44 arquivos):**
- `rfi.SB.raise == limp.sb.raise` e `rfi.SB.shove == limp.sb.allin` — diferença **0.000000** por classe;
- `soma(limp.sb) == 1` a ≤ 1e-4.

### 1.2 O que mudou (`hrc_ingest.py`)

- **`ACTION_MAP`** ganha `'limp':'limp'` e `'complete':'limp'` (ação própria; `'call'` segue `'call'`
  para `vs_open`/`vs_3bet` — o remap `call→limp` é SÓ no contexto SB-first-in).
- **`_sb_first_in_node()`** (novo): monta o `open_raise:SB` CANÔNICO de `limp.sb`
  (`raise`, `allin→all_in`, **`call→limp`**, `fold` REAL) e **cruza-checa** contra `rfi.SB`:
  `raise==limp.raise`, `shove==limp.allin`, `soma≈1` por classe. Divergência além de `_RECON_TOL`
  (1e-3) → **`IngestError`** (falha barulhenta; nunca fold silencioso).
- **`_rfi_nodes()`**: **pula o SB** (canônico via a função acima) e ganha a **guarda anti-limp-trap** —
  se QUALQUER posição de `rfi` tiver um `limp.<pos>` paralelo (hoje nenhuma além de `sb`), levanta
  `LIMP_TRAP_NOVA_POSICAO` em vez de mascarar limp como fold.
- **`_limp_nodes()`**: a spec `('sb','sb_first_in',…)` foi **removida** — absorvida no `open_raise:SB`
  canônico (uma cópia só). `vs_limp`/`vs_iso`/`vs_limp_jam` (facing) ficam intactas.

### 1.3 Antes × depois (um nó, fonte bruta `hrc_preitm_iguais_icm_30`)

| mão | ANTES (`open_raise:SB.fold`) | DEPOIS (`limp`) | DEPOIS (`fold` real) |
|---|---:|---:|---:|
| AA | **0.8801** | 0.8801 | 0.0000 |
| KK | 0.9433 | 0.9433 | 0.0000 |
| QQ | 0.9962 | 0.9962 | 0.0000 |
| 72o | 1.0000 | 0.0000 | **1.0000** (fold real preservado) |
| J4o | 0.8785 | 0.8785 | 0.0000 (+ all_in 0.1215) |

---

## 2. Parte 2 — Auditoria: o padrão resíduo→fold é SB-exclusivo

**Veredito: estruturalmente SB-exclusivo.** Prova sobre os 44 arquivos:

- **`BB` NUNCA aparece em `rfi`** — o BB não abre first-in (se chega até ele é walk/check). Logo o SB
  é a ÚNICA posição que é (a) first-in em `rfi` E (b) tem bloco de limp first-in (`limp.sb`).
- O único bloco de limp first-in do schema é `limp.sb`. Os outros sub-blocos de `limp`
  (`bbVsLimp`/`sbVsIso`/`bbVsLimpJam`) são decisões FACING (vs_limp/vs_iso/vs_limp_jam), com fold
  próprio — não há resíduo de first-in para mascarar.
- Para toda posição não-SB, a soma de `rfi` fecha e o `_derive_fold` dá fold REAL (ex.: UTG…BTN de AA
  somam 1.0 → fold 0). O resíduo grande que algumas posições têm é fold legítimo (o lixo que a posição
  folda), **não** limp.
- **Contaminação medida:** os 44 arquivos têm massa de limp no `limp.sb` (41–163 classes/arquivo) que o
  caminho antigo jogava no fold. No pack VIVO isso se materializou em **21** nós `open_raise:SB`
  HRC-promovidos contaminados (dos 76 `open_raise:SB` validados; os outros 55 são AUTORAIS do Eduardo,
  `origin=None`, **não contaminados** — AA fold=0, alguns já com `limp`).

Guarda de futuro: `LIMP_TRAP_NOVA_POSICAO` (teste `test_new_limp_position_raises`) garante que, se um HRC
futuro trouxer `limp.<pos>` para outra posição, o ingestor PARA barulhento em vez de recontaminar.

---

## 3. Parte 3 — Pack CANDIDATO + A/B por nó

**Caminho LOCAL (nunca o vivo):** `_wt_f47/candidate/nvt-ranges-validados.candidate.json` (regenerável por
`build_candidate_f47.py`). O vivo `../nvt-ranges-validados.json` é lido e nunca escrito.

**Método:** casa por **ID exato** (`hrc_…:open_raise:SB:_:{spread}`) — só os 21 nós HRC-promovidos casam;
os 55 autorais do Eduardo ficam **intocados** (b01/b02: validado = autoridade). Substitui freq/ações pelo
corrigido (com `limp`), **reindexa `hi.HANDS`→ordem do pack** (ver §5) e remove os 21 `sb_first_in` irmãos.
(10 `sb_first_in` de famílias autorais ficam — não toco família que não conserto; seguem mortos.)

**Contagem:** 21 `open_raise:SB` substituídos · 21 `sb_first_in` removidos · vivo 9552 → candidato 9531 nós.

**Blast radius real (lido na ORDEM CORRETA do nó):** **19/21** nós mislabelam AA/KK/QQ; **21/21**
mislabelam o topo premium (incluindo JJ). *(A "17/76" da F45 foi medida com o índice do pack — já
distorcida pelo bug de ordem do §5; a leitura por nome-de-mão dá o número acima.)*

### 3.1 A/B por nó — `fold` (antes) → `limp` (depois), por mão premium

Em cada célula: freq de **fold ANTES** → freq de **limp DEPOIS** (idênticas: o fold era limp). Fold real
dos premiums vai a ~0; o lixo (72o) segue fold=1.

| # | fonte | stk | modo | spread | AA fold->limp | KK fold->limp | QQ fold->limp | JJ fold->limp |
|--:|---|--:|---|---|---|---|---|---|
| 1 | preitm_iguais_icm_40 | 40 | icm | iguais | 0.63->0.63 | 0.89->0.89 | 0.87->0.87 | 1.00->1.00 |
| 2 | bubble_curtos_fim_icm | 35 | icm | curtos_fim | 0.00->0.00 | 0.33->0.33 | 0.41->0.41 | 0.32->0.32 |
| 3 | ft_curtos_fim_icm | 35 | icm | curtos_fim | 0.00->0.00 | 0.00->0.00 | 0.29->0.29 | 0.23->0.23 |
| 4 | preitm_curtos_fim_icm | 35 | icm | curtos_fim | 0.00->0.00 | 0.12->0.12 | 0.41->0.41 | 0.13->0.13 |
| 5 | preitm_iguais_icm_30 | 30 | icm | iguais | 0.88->0.88 | 0.94->0.94 | 1.00->1.00 | 1.00->1.00 |
| 6 | preitm_iguais_icm | 25 | icm | iguais | 0.16->0.16 | 0.95->0.95 | 0.86->0.86 | 0.97->0.97 |
| 7 | preitm_iguais_icm_20 | 20 | icm | iguais | 0.00->0.00 | 0.84->0.84 | 0.38->0.38 | 0.20->0.20 |
| 8 | bubble_curtos_ini_icm | 15 | icm | curtos_ini | 0.00->0.00 | 0.20->0.20 | 0.92->0.92 | 0.95->0.95 |
| 9 | ft_curtos_ini_icm | 15 | icm | curtos_ini | 0.31->0.31 | 0.60->0.60 | 0.59->0.59 | 0.91->0.91 |
| 10 | preitm_curtos_ini_icm | 15 | icm | curtos_ini | 0.00->0.00 | 0.75->0.75 | 0.87->0.87 | 1.00->1.00 |
| 11 | pkoearly_100 | 100 | pko_icm | _ | 0.55->0.55 | 0.63->0.63 | 0.98->0.98 | 0.52->0.52 |
| 12 | pkomid_100 | 100 | pko_icm | _ | 0.56->0.56 | 0.67->0.67 | 0.97->0.97 | 0.61->0.61 |
| 13 | bubble_curtos_fim_pko | 35 | pko_icm | curtos_fim | 0.00->0.00 | 0.29->0.29 | 0.82->0.82 | 0.40->0.40 |
| 14 | ft_curtos_fim_pko | 35 | pko_icm | curtos_fim | 0.00->0.00 | 0.03->0.03 | 0.40->0.40 | 0.63->0.63 |
| 15 | preitm_curtos_fim_pko | 35 | pko_icm | curtos_fim | 0.00->0.00 | 0.13->0.13 | 0.33->0.33 | 0.62->0.62 |
| 16 | pkoearly_25 | 25 | pko_icm | _ | 0.00->0.00 | 0.00->0.00 | 0.00->0.00 | 0.76->0.76 |
| 17 | pkomid_25 | 25 | pko_icm | _ | 0.00->0.00 | 0.00->0.00 | 0.00->0.00 | 0.85->0.85 |
| 18 | preitm_iguais_pko | 25 | pko_icm | iguais | 0.00->0.00 | 0.84->0.84 | 0.74->0.74 | 0.81->0.81 |
| 19 | bubble_curtos_ini_pko | 15 | pko_icm | curtos_ini | 0.00->0.00 | 0.31->0.31 | 0.11->0.11 | 0.55->0.55 |
| 20 | ft_curtos_ini_pko | 15 | pko_icm | curtos_ini | 0.00->0.00 | 0.15->0.15 | 0.99->0.99 | 0.77->0.77 |
| 21 | preitm_curtos_ini_pko | 15 | pko_icm | curtos_ini | 0.19->0.19 | 0.69->0.69 | 0.24->0.24 | 0.54->0.54 |

A/B completo (todas as mãos, JSON): `_wt_f47/candidate/AB_sb_first_in_f47.json` (rastreado no git).

> O conteúdo re-promovido do candidato **ainda passa pela régua** antes de valer (política: validado =
> autoridade do Eduardo). O candidato é insumo de adjudicação, não aplicação.

---

## 4. Parte 4 — Consumo (`preflop_advisor.py`) e execução

- **Zero edição em `preflop_advisor.py`.** O `advise()` já monta o `mix` pelas `node['actions']` e
  `recommended = max(freq)`. Com o nó carregando `limp`, o first-in do SB recomenda `limp`
  naturalmente. **advise_first_in NÃO foi alterado** (ver §6 — coordenação com F46).
- **Execução suporta `limp`/`complete` (verificado):**
  - `action_coordinator.py:23` — `_ACTION_MAP['limp'] = 'CALL'`; `limp` **não** está em `_SIZING`
    → clique ÚNICO no botão CALL (= completar o blind).
  - `suprema_act.py:26` — `_FAM_CALL = {'call','limp','overlimp','complete'}` → família CALL.
  - `commit_authority.py` — `sb_complete`/complete pequeno é carve-out autorizado (pagar blind/limp
    nunca é o "crime").
  - **Veredito: SIM, a costura suporta completar/call do blind. Nenhum concern de execução.**
- **`sb_first_in` morto:** absorvido. Antes só existia em `hrc_ingest.py` (nenhum consumidor); o ingestor
  não o emite mais e o candidato remove os irmãos → **uma cópia canônica só** (`open_raise:SB`).

### 4.1 Prova end-to-end (candidato carregado no advisor) — SB 30bb icm first-in

| mão | VIVO (hoje: contaminado **+** bug de ordem) | CANDIDATO (corrigido) |
|---|---|---|
| AA | `recommended=None`, mix `[]` (AA marcada `outOfRange`) | **`limp` 0.88** (raise 0.12) |
| KK | **`all_in` 0.806** (fold 0.194) — jam any-two-ish | **`limp` 0.943** (raise 0.057) |
| QQ | `recommended=None`, mix `[]` | **`limp` 0.996** |
| 72o | `fold` (raise 0.101, all_in 0.012, fold 0.887 — scrambled) | **`fold` 1.0** (fold real) |

---

## 5. 🚨 Descoberta CRÍTICA (bug SEPARADO): desalinhamento de ORDEM de mãos

**Fato.** `self.hands = pack['hands']` (`preflop_advisor.py:398`) indexa **todo** nó
(`i = self.hands.index(hand)`, `:756`). No pack vivo:
- `pack['hands']` (ordem global, autoral) = `AA, AKs, AQs, AJs, ATs, …`
- nós HRC-promovidos gravados em `hi.HANDS` = `AA, KK, QQ, JJ, TT, …`

São ordens DIFERENTES. Prova por ground-truth (nó `hrc_preitm_iguais_icm_30`, raw HRC): a freq do nó
bate com o bruto **só** no índice `hi.HANDS` (9/10 mãos; 72o é fold real). Logo o advisor, que usa a
ordem do pack, lê a **mão errada** em todo nó HRC — exceto AA (índice 0 nas duas ordens).

**Impacto medido (vivo):** `KK SB 30bb icm → all_in 0.806` (deveria limpar 94%); `AA/QQ → sem
recomendação` (AA ainda marcada `outOfRange` por índice `hi`). Não é só o SB nem só o limp-trap:
atinge **todo nó HRC-promovido** (open_raise/vs_open/vs_3bet/vs_limp, todas as posições).

**Raiz:** `promover_ranges.promote()` copia os nós do estudo (ordem `hi.HANDS`) para o pack validado
(ordem autoral) **sem reindexar**. Superfície do conserto pack-wide = `promover_ranges.py` (+
re-promoção de TUDO), **fora do escopo F47** (que é o limp-trap). 

**O que F47 fez a respeito:** o candidato **reindexa os 21 nós SB** `hi.HANDS`→ordem-do-pack, então o
conserto do limp chega CORRETO ao vivo para esses 21 (prova §4.1). Os demais nós HRC seguem
desalinhados até a frente dedicada. **Recomendação:** abrir frente `promover_ranges` (reindex no
promote + re-promoção + A/B pack-wide); provavelmente explica parte do "3bet-jam any-two" das F44/F46
(nós HRC lidos fora de ordem). **Não toquei `promover_ranges.py`** nesta frente (um passo por vez).

---

## 6. Superfície, merge e coordenação (regra 9)

- **Superfície F47 (dono único):** `hrc_ingest.py` + arquivos NOVOS (`build_candidate_f47.py`,
  `test_hrc_ingest_f47.py`, `candidate/AB_sb_first_in_f47.json`, este doc) + `.gitignore`.
- **`preflop_advisor.py`: NÃO TOCADO por F47.** F33 e F46 são donas de `preflop_advisor.py`
  (ambas o editam). Como F47 não edita o advisor, **não há colisão** com F33 nem F46.
  - *advise_first_in:* **zero edição** (era o ponto de coordenação com F46 — resolvido: não mexo).
- **Dependência de merge:** o dispatch manda **mergear depois da F33**. Como a superfície F47
  (`hrc_ingest.py`) é **disjunta** da F33 (`preflop_advisor.py`/`test_preflop_advisor.py`), o merge é
  limpo em qualquer ordem; honro o dispatch (rebase/merge após F33). `promover_ranges.py` **não** foi
  alterado (o bug de ordem do §5 é frente separada — aí sim colidiria com uma futura dona de promoção).
- **Interação SB curto (<20bb) × F46:** em `advise_first_in`, stacks `< SHOVE_ZONE_MAX_BB (20)` consultam
  `open_shove` ANTES de `open_raise`. Para os nós SB de 15bb (itens 8,9,10,19,20,21 do A/B), se existir
  `open_shove:SB` (Nash sombra), o limp do `open_raise:SB` pode ser preemptado — **roteamento da zona de
  shove é superfície da F46**. F47 **não** mexe nisso; sinalizado para F46. Os nós de 20–100bb
  (maioria do blast radius) consultam `open_raise` primeiro → o limp aflora direto.

---

## 7. Testes, compilação e confirmação do pack vivo

- **`test_hrc_ingest_f47.py` — 10/10 OK:** ACTION_MAP tem limp/complete; SB carrega `limp` (AA limpa
  88%, fold 0); fold real preservado (72o=1); nenhum `sb_first_in` emitido; origem reconciliada;
  **3 falhas barulhentas** (`SB_RECON_RAISE_DIVERGE`, `SB_RFI_SEM_LIMP_BLOCK`, `LIMP_TRAP_NOVA_POSICAO`);
  regressão (corpus inteiro ingere sem erro, 44 nós SB com limp); **consumo end-to-end** (advise_first_in
  AA SB 30bb icm → `limp`).
- **`test_hrc_ingest.py` (pré-existente) — 15/15 OK** (sem regressão).
- **`py_compile` OK:** `hrc_ingest.py`, `build_candidate_f47.py`, `test_hrc_ingest_f47.py`.
- ✅ **PACK VIVO NÃO FOI TOCADO.** `../nvt-ranges-validados.json` é lido e nunca escrito; o candidato é
  escrito em `_wt_f47/candidate/…candidate.json` (assert no builder garante caminho ≠ vivo). Nenhum
  merge, push, aplicação na linha viva ou arme.

---

## 8. Dependências para fechar (fora do repo / adjudicação)

1. **Régua/adjudicação do Eduardo** sobre o candidato (política: validado = autoridade do dono) — os 21
   nós SB re-promovidos (AA/KK/QQ/JJ limpando) só valem após a régua.
2. **Frente separada `promover_ranges`** para o bug de ordem do §5 (reindex no promote + re-promoção
   pack-wide + A/B) — bloqueia o conserto do limp (e todo HRC) de chegar ao vivo além dos 21 nós SB.
3. **Coordenação F46** sobre o roteamento SB curto (<20bb) × `open_shove` (§6).

---

*Arquivos: `hrc_ingest.py` (patch) · `build_candidate_f47.py` (builder+A/B) · `test_hrc_ingest_f47.py` ·
`candidate/nvt-ranges-validados.candidate.json` (LOCAL, gitignored) · `candidate/AB_sb_first_in_f47.json`.*
