# F33 — Auditoria dos ranges pré-flop contra a DOUTRINA do Eduardo (2026-12-17)

**Autora:** Camille (agente dedicado F33) · **Branch:** `frente/f33-audit-preflop` · **worktree:** `_wt_f33`
**Régua:** doutrina (skills `poker-preflop-mtt` / `poker-icm-mtt` + memória), **não** as tabelas atuais.
**Cercas respeitadas:** nada arma · nenhuma GUI lançada · **nenhum push/merge para o caminho vivo real**.

> **STATUS (atualizado 17/12): Eduardo APROVOU as 6 decisões.** A correção iso-vs-limp foi **POUSADA no
> `preflop_advisor.py` do worktree `_wt_f33`** (passo único, commitado só nesta branch) com a regra de 3 ramos,
> testes verdes e prova offline antes×depois. **NÃO foi feito merge para o vivo real** — o corte no caminho
> vivo é passo *gated* posterior (depende da F38 "desligar-seguro" + palavra final do Eduardo). A decisão (3)
> — push-fold premium 15-20bb no mix com raise — é **fix SEPARADO**, ainda NÃO implementado (prova própria).

> **Método (correção crítica do Eduardo, incorporada):** a auditoria julga a **RECOMENDAÇÃO / PLANO** do bot
> (`gto_recommended` / `CÉREBRO` / `bot_action` = o que ele IA fazer), **não** o `result_state`/clique. Um
> `fold` no log pode ser intervenção manual do Eduardo (ele monitora e intervém antes/depois do clique). O erro
> é detectável na recomendação — não precisa o bot clicar para o erro ter existido.
>
> **Duplicatas (F34):** as linhas do `decisoes.jsonl` estão duplicadas (bug F34, universal). Isso é EXECUÇÃO,
> não decisão. Cada spot foi contado **uma vez** nesta auditoria de range.

---

## 1. Spots-âncora capturados (read-only) — spot EXATO + recomendação

Mesa `14625_51804752_15` (torneio PKO, mid, LONGE_CHIP_EV). Fontes: `logs/shadow/decisoes.jsonl`
(ts em UTC), `logs/suprema_c0.log` (hora local), coverage-sombra `[tag_preflop:coverage]`.

### (a) 96o no SB vs limps — **a âncora do erro**
| campo | valor |
|---|---|
| `decisoes.jsonl` | f110 · **SB · 15.8bb · to_call=0.5 · spot=`open_shove` · rec=`all_in` · bot=`all_in` · auth=REFERENCE** · node=`pko\|mid\|12\|open_shove\|SB\|\|-` |
| `suprema_c0.log` (21:05:07) | `pos=SB hero=['9s','6c'] pot=4.3bb to_call=0.5bb` **CÉREBRO=all_in PLANO=all_in** → CLIQUE `all_in` 21:05:13 |
| coverage-sombra | `spot=first_in · klass=abertura_ou_iso · hand=96o · hero_pos=SB · live_recommended=all_in · shadow_rule=NO_TAG_FALLBACK_LEGADO · shadow_to=limp_behind_or_fold` |

**Leitura.** A MESMA mão tem duas rotulagens: `decisoes` grava o spot FINAL `open_shove` (porque
`advise_first_in` reescreve `result['spot']`); a coverage-sombra grava o spot INFERIDO `first_in /
abertura_ou_iso`. O `pot=4.3bb` com `to_call=0.5bb` prova **limpers na frente** (0.5 SB + 1.0 BB + ~2×1.0 limp
+ antes ≈ 4.3bb) — é o **SB vs ~2 limps** que o Eduardo descreveu. **Recomendação do bot = `all_in`**: isolar
/ shovar **trash 96o** sobre os limpers a 15.8bb. O `fold` final, se houve, foi intervenção do Eduardo — o
erro é a recomendação. **A própria sombra já sabe a resposta certa: `shadow_to=limp_behind_or_fold`**, mas
`would_modulate=false` (sombra nunca toca o vivo).

### (b) JJ no SB 6.6bb — push curto (CONTROLE: correto)
| campo | valor |
|---|---|
| `decisoes.jsonl` | f102 (20:50) · **SB · 6.625bb · open_shove · rec=`all_in` · auth=SAFETY_PREMIUM** · node=`pko\|mid\|8\|open_shove\|SB\|\|-` |

**Veredito: CORRETO pela doutrina.** 6.6bb é push/fold puro; premium (JJ) shova, nunca folda.

### (c) JJ no BTN 15.7bb — "premium = raise" (o que o Eduardo lembrava)
| campo | valor |
|---|---|
| `decisoes.jsonl` | f111 (21:06) · **BTN · 15.7bb · to_call=1.0 · open_shove · rec=`all_in` · auth=SAFETY_PREMIUM** · node=`pko\|mid\|12\|open_shove\|BTN\|\|-` |
| coverage-sombra | `spot=first_in · klass=abertura_ou_iso · hand=JJ · hero_pos=BTN · live_recommended=all_in · shadow_to=iso_raise` |

**Reconciliação.** NÃO é a mesma mão do JJ SB 6.6bb — são **dois JJ distintos** no mesmo torneio/mesa
(`...752_15`): f102 SB 6.6bb às **20:50** e f111 BTN 15.7bb às **21:06** (spots separados por ~16 min; stacks
diferentes). O "JJ BTN 15.7bb premium=raise" do Eduardo é **este f111**. Pela doutrina, 15bb é **estratégia
MISTA raise +
shove** e o **premium prefere RAISE** (mantém a linha de valor/realização); o bot **shovou**. A própria
coverage-sombra concorda: `shadow_to=iso_raise`.

---

## 2. Auditoria das rotinas — divergências DOUTRINA × tabela/roteamento (arquivo:linha)

### Família iso-vs-limp (`first_in` / `abertura_ou_iso`) — **DIVERGÊNCIA PRINCIPAL**

**Doutrina:** ISO vs LIMP = VALOR. Especulativa/lixo **completa / limpa-behind**, não isola; **trash NÃO
shova para "punir" limp** (field limpa muito valor → sem fold-equity; shovar 96o em 2 callers é flip/atrás).

**Como o vivo produz a recomendação errada (trilha do 96o SB 15.8bb vs limps):**

1. `preflop_advisor.py:294-297` — `infer_live_spot`: cenário `limped` **colapsa** em `spot='first_in'`
   (mesma rota de pote não-aberto). Os limpers viram só um contador.
2. `preflop_advisor.py:1548,1615-1616` — hero ≠ BB → `result = self.advise_first_in(...)` (o ramo BB-vs-limp
   com `_is_iso_hand` **não** cobre SB/BTN/CO).
3. `preflop_advisor.py:937-938` — `advise_first_in`: `short = stack < SHOVE_ZONE_MAX_BB (20)` →
   **`order = ('open_shove','open_raise')`**. 15.8bb < 20 → consulta `open_shove` primeiro. A range Nash de
   open-shove do SB a ~12bb é larguíssima (≈69-85%) e **inclui 96o** → `recommended='all_in'`.
4. `preflop_advisor.py:1704-1705` — marca a caveat `LIMPERS_PRESENT_OPEN_AS_ISO_APPROX` (reconhece que há
   limper), mas…
5. `preflop_advisor.py:1710-1711` — `_deep_iso` exige **`stack >= SHOVE_ZONE_MAX_BB`**; 15.8bb < 20 → o
   bloco deep de iso/limp-behind (`_is_iso_hand`, linhas 1716-1728) **é pulado**.
6. **`preflop_advisor.py:1734`** — o **CAP do iso** (demota lixo fora da régua para `fold`) tem a guarda
   **`result.get('recommended') == 'raise'`**. O 96o está em **`all_in`**, não `raise` → **o cap NÃO dispara**.
   O shove de trash sobre limpers **escapa por completo**. ⟵ **ESTA É A RAIZ.**
7. `preflop_advisor.py:1748` — o UPGRADE do passivo só pega `limp/call/check` → também não toca o `all_in`.

**Resumo:** no regime CURTO (<20bb) **com limpers**, a tabela de open-shove (desenhada para pote NÃO-aberto,
com fold-equity sobre as blinds) é aplicada **direto sobre os limpers**, e o único cap de valor
(`_iso_worthy`, linha 1734) só existe para `raise`. Resultado: **trash/especulativa shova para "punir" o
limp** — exatamente o que a doutrina proíbe. A régua `_is_iso_hand` (`preflop_advisor.py:92-118`) classifica
96o corretamente como **não-iso** e a sombra `tag_preflop_shadow.py:164` devolve `shadow_to=limp_behind_or_fold`
— **a resposta certa já está computada, mas em sombra (`would_modulate=false`)**.

> **A divergência está CODIFICADA em teste.** `test_padrao_vs_limpers.py:167-176`
> (`test_nash_curto_shove_largo_intacto`) **afirma** que `Q2o BB 12bb vs SB-limp` **continua `all_in`**. Esse é
> o **blind-war HU (BB vs SB-limp)**, `count_limpers==0` → caminho `vs_limp`, **doutrina DIFERENTE** (HU, há
> fold-equity: o shove largo Nash é correto). A correção iso-vs-limp abaixo é **escopada ao multiway**
> (`first_in` + limper NÃO-blind = SB/BTN/CO vs limpers), então **esse teste continua verde sem ajuste** (ver §4).

### Família push-fold / open-shove por profundidade (spots (b) e (c))

**Doutrina:** 10bb puro = all-in/fold; **15bb = MISTA open-raise + open-shove**, com o **premium preferindo
RAISE** (polariza o shove nas marginais). 

**Vivo:** `advise_first_in` (`preflop_advisor.py:937-938`) usa `order=('open_shove','open_raise')` para **todo**
stack < `SHOVE_ZONE_MAX_BB=20`. Logo **premium a 15-18bb SEMPRE shova** antes de tentar raise. Varredura (seção
[3] do replay): **AA/KK/JJ/AKs/AKo/TT em BTN/CO a 10/15/18bb → `all_in` em 100% dos casos**. A 10bb é correto; a
**15-18bb o premium deveria entrar no mix de RAISE** (é o f111 do JJ BTN). Divergência real, **separada** da
iso-vs-limp — exige o seu próprio fix de ordenação/mistura por profundidade e a sua própria prova.

- JJ SB 6.6bb (b) = **correto** (push puro).
- JJ BTN 15.7bb (c) = **diverge** (shove onde a doutrina quer mix com raise).

### Varredura das demais famílias (sanidade, hoje no log)
Pela coverage-sombra de hoje (60 spots) e pelas regras lidas:
- `vs_open` / `call_off` (`vs_open_shove`): decisões coerentes no log (74o BB all_in a stack curto = defesa de
  blind correta; 73o CO fold vs shove; 96o CO fold). **Sem violação gritante** observada hoje.
- `threebet_cold` (squeeze): no curto, jam/fold tight-safe núcleo {AA,KK,QQ,AKs,AKo} (`preflop_advisor.py:1627`)
  — alinhado à doutrina de squeeze só-valor no short. Sem violação hoje.
- `open_raise` deep: amostras de hoje coerentes (KQ/KJ/pares/Ax abrindo por posição).
- **Pendência de varredura mais funda** (não bloqueante): confirmar com solver as larguras de open-shove por
  posição vs a tabela de referência (a memória já aponta que os *calls de quem não fecha a ação* saem largos
  demais no trainer — ex.: BTN vs CO). Fora do escopo-âncora de hoje; registrado para follow-up.

---

## 3. Correção POUSADA no worktree (iso-vs-limp) — regra de 3 ramos aprovada pelo Eduardo

Implementada em `preflop_advisor.py` do worktree `_wt_f33` (commit nesta branch; **sem merge para o vivo real**).
Diff: +58 −24 linhas, 4 pontos.

**Novo classificador** `_is_playable_speculative(hero_cards)` (`preflop_advisor.py`, após `_is_iso_hand`):
ESPECULATIVA COM JOGABILIDADE = pares 22-55, suited connectors / 1-2 gappers (54s+), suited aces, suited kings.
O resto (offsuit sem par, suited desconexo baixo) = **lixo puro**.

**Regra de 3 ramos** (quando `first_in` COM limper NÃO-blind e a recomendação viria `all_in`/`raise`):
1. **iso-worthy** (`_is_iso_hand`) → **iso-raise (deep) / iso-shove (curto)** — agressão de VALOR mantida.
2. **especulativa jogável** (`_is_playable_speculative`) → **`call`** (completa / limpa-behind).
3. **lixo puro** → **`fold`**.

Pontos tocados:
- **Bloco deep** (`:1716-1730`): o ramo `else` que demotava tudo para `call` agora **separa** jogável→`call`
  × lixo→`fold`.
- **Cap curto/fallback** (`:1731-...`): a guarda `=='raise'` virou **`in ('raise','all_in')`** + gate
  `not _is_iso_hand` + split jogável→`call` / lixo→`fold`. **É aqui que o shove de trash (96o) deixa de
  escapar.**
- **Upgrade do passivo** (`:...`): o gate passou de `_iso_worthy` (range larga) para **`_is_iso_hand`**
  (só VALOR sobe para agressão; a especulativa-jogável que vem passiva FICA complete).

**Escopo:** só o **multiway iso-vs-limp** (`first_in` + limper não-blind = SB/BTN/CO vs limpers). O **blind-war
HU** (BB vs SB-limp, `count_limpers==0`, nó `vs_limp`) fica **intocado** por desenho (doutrina HU diferente —
há fold-equity; o shove largo Nash segue correto). Por isso toda a suíte passa sem ajuste de teste.

### Push-fold premium (c) — **POUSADO no PASSO 2** (commit distinto)
A divergência (premium shova a 15-20bb onde a doutrina quer mix com raise) foi corrigida como **segundo fix**,
com prova própria e **commit distinto** — ver seção 6.

---

## 4. TESTE — prova offline antes × depois + suíte verde

Scripts (committados, packs reais `nvt-ranges-validados.json` + `nvt-ranges-deep.json`):
- `research/f33_replay_preflop_doutrina.py` — replay self-contained (saída: `docs/frentes_1612/F33_replay_saida_2026-12-17.txt`).
- `research/f33_ab_probe.py` — **A/B autoritativo via `git stash`** (ANTES = `preflop_advisor.py` sem a
  correção; DEPOIS = com). É a medida exata de `advise_from_reading`.

### Âncoras (A/B autoritativo)
| mão | pos | stack | ANTES (pré-fix) | DEPOIS (corrigido) | veredito |
|---|---|---|---|---|---|
| **96o** | SB | 15.8bb vs HJ+CO | `all_in` | **`fold`** (lixo puro) | **corrige o erro** |
| JJ | SB | 6.6bb | `all_in` | `all_in` | mantém (correto) |
| JJ | BTN | 15.7bb | `all_in` | `all_in` | fora do escopo; é a pendência (c) |

> **Resposta à pergunta do Eduardo — o 96o-âncora vira FOLD ou complete?** → **FOLD** (é offsuit 3-gapper = lixo
> puro; não tem jogabilidade para completar). Só a especulativa-jogável (ex.: 33, 86s, 96s) completa.

### Bateria iso-vs-limp — 368 situações (23 mãos × 4 cenários × 4 stacks 6/8/12/15bb), A/B autoritativo
| rec | ANTES | DEPOIS | delta |
|---|---|---|---|
| all_in | 266 | 112 | **−154** |
| fold | 88 | 192 | **+104** (lixo puro) |
| call | 0 | 50 | **+50** (especulativa jogável) |
| limp | 14 | 14 | 0 |

- **154 shoves de lixo/especulativa eliminados**: 104 viram `fold` (lixo puro), 50 viram `call` (jogável).
- **0 regressões**: nenhuma iso-worthy (JJ/99/AQo/A5s/KQs/AJo/KQo) perdeu a agressão (seguem iso-raise/shove).
- 96o, KJo, A7o, KTo, K4o, Q5o, J5o, T6o, T4o, 93o, 74o, 52o → **FOLD**. 33, 86s, 96s, 85s → **CALL** (completa).

### Suíte pré-flop — VERDE (sem ajuste de teste)
- `test_padrao_vs_limpers.py`: **153 passed** (inclui `test_nash_curto_shove_largo_intacto` e os guardas do
  Nash curto largo — intactos, pois são HU blind-war, fora do escopo).
- Lote `test_preflop_iso_size_e2e / opens_regressao / shove_zone_coverage / live_coverage / advisor / scenarios /
  squeeze_sizing / roteamento`: **130 passed**.
- Lote `test_preflop_effective_stack / fallback_hand_aware / commit_size / context / coverage / trees /
  never_fold_free / sb_complete / vs3bet_premium_short_jam / open_size_regressao / cold3bet_deep / hibrido_muse`:
  **283 passed**.
- **Total: 566 passed, 0 failed, 0 ajustes.**

### Varredura push-fold (seção [3] do replay)
AA/KK/JJ/AKs/AKo/TT em BTN a 10/15/18bb (pré-passo-2) → `all_in` em 100% (confirmava a divergência (c)).

---

## 6. PASSO 2 — push-fold premium 15-20bb: MIX raise+shove (commit distinto)

**Diagnóstico da raiz.** `advise_first_in` forçava `order=('open_shove','open_raise')` para TODO stack `<20bb`
→ o premium (TT+/AK) tentava shove primeiro e nunca chegava ao open-raise. Além disso, a **guarda da zona de
shove** (`blocked_borrow`, `preflop_advisor.py`) impedia o `open_raise` de emprestar range em QUALQUER stack
`<20bb` (anti mini-raise). Sondagem dos packs reais: **não existe nó de `open_raise` nativo em 13-24bb** — o
único open-raise mora em 25bb; o `open_shove` resolve validado a ≤13bb e emprestado do bucket 12 acima disso.

**Doutrina (poker-preflop-mtt).** 10bb = push/fold **puro**; **15bb = MISTA** raise+shove, o premium **PREFERE
RAISE** (mantém a linha de raise/realização e paga resteal; o shove não é −EV, por isso é *refino*).

**Correção pousada (só no worktree `_wt_f33\preflop_advisor.py`), 3 edições cirúrgicas:**
1. Constante `MIXED_RAISE_MIN_BB = 15` — fronteira entre push/fold puro (`<15bb`) e faixa MISTA (15-20bb).
2. Guarda `blocked_borrow`: **carve-out** só para `open_raise` em `[15, 20)` — pode emprestar o nó de 25bb
   (a 15bb dá open de **~2.0bb**, size SÃO; **não é** mini-raise). Abaixo de 15bb a guarda segue firme;
   `vs_open`/`vs_limp` seguem bloqueados em toda a zona de shove.
3. `advise_first_in`: na faixa 15-20bb, **se a mão é premium (`_hand_tier=='premium'` = TT+/AK)**, ordem passa a
   `('open_raise','open_shove')` (abre); a **marginal** e o **push/fold puro (`<15bb`)** seguem `shove`-first
   **intactos** (ordem legada). Só first-in SEM limper (o caminho com limper reconverte raise→iso-shove, passo 1).

### A/B autoritativo (via `git stash`) — `research/f33_p2_pushfold_probe.py`
Premium = AA/KK/JJ/AKs/AKo/TT; 60 = 6 mãos × 5 posições (BTN/CO/HJ/LJ/UTG) × 2 modos (pko/chip_ev).

| stack | PREMIUM ANTES | PREMIUM DEPOIS | regime |
|---|---|---|---|
| 10/12/13bb | `all_in` 60 | `all_in` 60 | push/fold **puro** (inalterado, validado) |
| 15/16bb | `all_in` 60 | `all_in` 31 · **`raise` 29** | **MISTA** (premium passa a abrir) |
| 18bb | `all_in` 60 | `all_in` 1 · **`raise` 59** | mista (quase tudo raise) |
| 20bb | `raise` 59 · `all_in` 1 | `raise` 59 · `all_in` 1 | inalterado (20bb já era raise-first) |

- **Controle (não-premium AQo/99/KQs/A5s/72o): IDÊNTICO antes×depois em TODO stack 10-20bb** → zero regressão ao
  shove largo Nash das marginais.
- Size do raise emprestado a 15bb = **2.0bb** (open padrão, não mini-raise). Abertura em 15-18bb vem `validated=False`
  (emprestada do 25bb, flagged) — honesto, igual ao que o sistema já fazia a 20bb.

### Suíte pré-flop — VERDE (2 testes de guarda AJUSTADOS à nova doutrina)
`test_preflop_advisor.py` **77 passed**. Os guardas `ShoveZoneGuardTests` que afirmavam "nenhum open_raise
emprestado `<20bb`" foram **refinados** para a doutrina: a guarda segue **abaixo de 15bb** (ABSTÉM, nunca
mini-raise) e a faixa 15-20bb permite o open emprestado de 25bb (size são). Espírito anti mini-raise preservado.

---

## 7. Estado e portão — o que falta para o corte no vivo REAL

As duas correções (iso-vs-limp **passo 1** + push-fold premium 15-20bb **passo 2**) estão **pousadas e provadas no
worktree** (commits distintos, suíte verde). **NÃO** houve merge para o caminho vivo real. Falta, como passo *gated*:
1. **Palavra final do Eduardo** para o merge ao vivo (ele aprovou as REGRAS; o corte no vivo depende também de ⬇).
2. **F38 "desligar-seguro"** resolvida (Ctrl+Alt+D não pode fechar a Suprema) antes de qualquer coisa tocar o
   caminho vivo armado.

Entregue nesta branch: auditoria + correção iso-vs-limp (passo 1) + push-fold premium mix 15-20bb (passo 2),
pousados no worktree, cada um com prova offline própria (A/B + suíte verde).
