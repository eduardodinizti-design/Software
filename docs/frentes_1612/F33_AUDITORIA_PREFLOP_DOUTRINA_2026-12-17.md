# F33 — Auditoria dos ranges pré-flop contra a DOUTRINA do Eduardo (2026-12-17)

**Autora:** Camille (agente dedicado F33) · **Branch:** `frente/f33-audit-preflop` · **worktree:** `_wt_f33`
**Régua:** doutrina (skills `poker-preflop-mtt` / `poker-icm-mtt` + memória), **não** as tabelas atuais.
**Cercas respeitadas:** nada arma · nenhuma GUI lançada · nenhum push/merge · **correção de range NÃO
pousou no caminho vivo** — é patch PROPOSTO / variante-sombra, provado offline. Pousar = prova (abaixo) +
**palavra do Eduardo**.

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
> (`test_nash_curto_shove_largo_intacto`) **afirma** que `Q2o BB 12bb vs SB-limp` **continua `all_in`** — i.e.,
> o teste atual garante o shove de trash sobre limp no curto. Corrigir a doutrina **muda a expectativa deste
> teste** (e dos que protegem o Nash curto largo). É mudança de decisão viva → portão do Eduardo.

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

## 3. Correção PROPOSTA por família (NÃO aplicada no vivo)

### Iso-vs-limp (a) — **estender o cap de valor ao regime curto/shove**
Hoje o cap de iso só demota quando `recommended=='raise'` (deep). **Proposta:** quando o contexto é
`first_in` COM limper (caveat `LIMPERS_PRESENT_OPEN_AS_ISO_APPROX` / `count_limpers>0`) e a recomendação é
`all_in`/`raise`:
- mão **iso-worthy** (`_is_iso_hand`: pares 66+, Ax suited wheel+A9s+, suited broadways KQs/KJs/QJs/JTs,
  broadways offsuit AKo/AQo/AJo/ATo/KQo) → **MANTÉM** a agressão (iso-raise deep / **iso-shove** curto —
  preserva JJ/99/AQo/A5s/KQs shovando por valor sobre limp);
- **o resto (lixo/especulativa)** → **DEMOTE**: posição tardia (SB/BTN/CO) **completa / limpa-behind**;
  cedo/meio **folda**. (= `limp_behind_or_fold` da doutrina/sombra.)

Ponto cirúrgico sugerido: espelhar o bloco deep (`preflop_advisor.py:1716-1728`) para o caso `all_in` do curto,
OU remover a guarda `=='raise'` do cap em `:1734` fazendo-o cobrir `all_in` quando há limper.
**Decisão de tuning para o Eduardo:** lixo puro em BTN/CO sobre um limp de 1bb → `call` (completa) **ou**
`fold`? A proposta atual completa (barato, fecha quase a ação); o Eduardo decide o corte complete×fold.

### Push-fold premium (c) — **mix raise a 15-20bb**
**Proposta (separada, não incluída no replay de range):** na faixa ~15-20bb, para premium em `first_in` sem
limper, oferecer/preferir **open-raise** (mix), não shove automático. Exige fix de ordenação em
`advise_first_in` + prova própria. **Pendente de desenho e da palavra do Eduardo** (é a doutrina dele sobre o
mix 15bb; o shove não é −EV, mas abre mão da linha de raise).

---

## 4. TESTE — replay offline antes × depois (prova)

Script: **`research/f33_replay_preflop_doutrina.py`** (saída completa: `docs/frentes_1612/F33_replay_saida_2026-12-17.txt`).
Importa o advisor VIVO (packs reais `nvt-ranges-validados.json` + `nvt-ranges-deep.json`); a correção é um
**pós-processador PURO** (variante-sombra), **não** toca o advisor.

### Âncoras
| mão | pos | stack | antes | depois | veredito |
|---|---|---|---|---|---|
| 96o | SB | 15.8bb vs HJ+CO | `all_in` | **`call`** (completa/limpa-behind) | corrige o erro |
| JJ | SB | 6.6bb | `all_in` | `all_in` | mantém (correto) |
| JJ | BTN | 15.7bb | `all_in` | `all_in` | iso-fix não toca; é a pendência (c) |

### Bateria iso-vs-limp — 368 situações (23 mãos × 4 cenários × 4 stacks 6/8/12/15bb)
| rec | ANTES | DEPOIS | delta |
|---|---|---|---|
| all_in | 266 | 112 | **−154** |
| call | 0 | 154 | **+154** |
| fold | 88 | 88 | 0 |
| limp | 14 | 14 | 0 |

- **154/368 decisões alteradas** — todas lixo/especulativa saindo de `all_in` para `call` (completa/limpa-behind).
- **0 regressões**: nenhuma mão iso-worthy (JJ/AQo/A5s/KQs/99/AJo/KQo) perdeu a agressão.
- Mãos mais tocadas: KJo, 33, A7o, KTo (16 cenários cada), 86s, 96s, 96o, J5o, T6o, 85s, Q5o, K4o, 74o, 93o, 52o, T4o.

### Varredura push-fold (seção [3] do replay)
AA/KK/JJ/AKs/AKo/TT em BTN/CO a 10/15/18bb → **`all_in` em 100%** (confirma a divergência (c) a 15-18bb).

---

## 5. O que precisa da palavra do Eduardo para pousar

1. **Autorizar a correção iso-vs-limp** (estender o cap de valor ao `all_in` curto): trash/especulativa
   **não shova para punir limp** — completa/limpa-behind (tardio) ou folda. É **mudança de decisão viva**.
2. **Definir o corte complete × fold** do lixo puro em BTN/CO sobre limp de 1bb (a proposta completa).
3. **Decidir a família push-fold (c)**: premium a 15-20bb entra no **mix com raise** (doutrina do 15bb) ou
   mantém shove? Se sim, é um **segundo fix** (ordenação em `advise_first_in`), com a sua própria prova.
4. Ciente de que a correção **muda expectativas de teste** (`test_padrao_vs_limpers.py:167`
   `test_nash_curto_shove_largo_intacto` e os guardas do Nash curto largo).

**Nada disso foi aplicado.** Entregável = auditoria + prova offline (replay antes×depois rodando). O caminho
vivo está intocado.
