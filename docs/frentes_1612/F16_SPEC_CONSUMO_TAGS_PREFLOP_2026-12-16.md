# F16 — SPEC DO CONSUMO DE TAGS/STATS NO PRÉ-FLOP (SÓ PAPEL)

**Frente:** F16 — spec de consumo de reads no pré-flop. **Worktree:** `_wt_f16` · branch `frente/f16-spec-consumo-preflop`.
**Dono:** Eduardo · **Auditora:** Camille. **Autorização:** Eduardo (relaiada).

**Natureza:** ESTE DOCUMENTO É SÓ PAPEL. **Nenhum código, nenhuma fiação, nenhuma flag.** Desenha como a **tag
MANUAL** (vocabulário canônico do F9) e o **profile de STATS** (pipeline do F14) PODEM modular a decisão
**pré-flop**, por CLASSE DE NÓ, como ajustes **range×frequência de magnitude LIMITADA (bounded)**, cada um
**FUNDAMENTADO** (guia / solver / ditado do Eduardo) **ou rotulado PENDENTE**. A construção futura segue o padrão
de invariância F9/F12/F14 (sombra primeiro, diff enumerado, fallback byte-a-byte). **Roda em paralelo aos merges;
não toca nenhuma superfície de merge** (`painel_cockpit`, `suprema_agente`, `tag_plan`, `grade_*`,
`iniciar_henrique`, etc.).

> **Fonte de verdade da leitura (ao que o desenho se ancora, SÓ LEITURA):**
> - **Tag manual (F9):** `tag_plan.py` — 6 chaves canônicas da LEI DAS CORES `bote, bom, amigo, fish, maníaco, nit`;
>   `PLANS` com `apply`/`apply_postflop` STRINGS DESCRITIVAS (nenhum dispatch hoje); `canonical()`/`lei_canonical()`.
>   Doc: `docs/frentes_1612/F9_VOCABULARIO_DECISAO_INVARIANCIA_2026-12-16.md`. **Achado F9: o ÚNICO consumidor de
>   `tag_plan` hoje é `tag_live` (sombra) — a tag manual NÃO alcança decisão nenhuma, pré ou pós.** Logo todo
>   consumo pré-flop de tag manual descrito aqui é **construção NOVA**.
> - **Stats (F14):** `villain_stats_shadow.py` (`load_db`/`apply`, modo `NVT_VILLAIN_STATS`), `hud_exploit.py`
>   (`classify_villain`→profile, `shove_calloff_delta`, `exploit_caveats`), `field_live.hud_from_seats` (gate
>   `MIN_HANDS=30`), base **Suprema-only** `suprema_field_db.json`. Hooks pré-flop que **já existem** (bounded):
>   `preflop_exploit.exploit_preflop` (vs_open + steal) e `hud_exploit.shove_calloff_delta` (call-off). Doc:
>   `docs/frentes_1612/F14_READS_VIVOS_PASSO2_2026-12-16.md`. Injeção pré-flop em `suprema_state.py` **só em
>   `armed`** (flag = Eduardo); shadow/off = idêntico ao legado.
> - **Solver / guia (F13):** `docs/frentes_1612/F13_SOURCING_SOLVER_OF2_OF3_2026-12-16.md` — packs de dados; a
>   lacuna squeeze 3-way foi ACEITA (TexasSolver é HU). Relevante aqui para fundamentar magnitude, não para armar.

---

## 0. Mapa dos nós pré-flop vivos (de onde vem o vocabulário de classe)

A roteamento vivo nasce em `preflop_advisor.infer_live_spot` + `advise_from_reading`. As 7 classes deste despacho
mapeiam assim para os `spot`s reais (SÓ LEITURA — nada muda):

| Classe de nó (despacho) | `spot` / caminho no código | Hook de read HOJE |
|---|---|---|
| **abertura** | `first_in` / `open_raise` (hero em `LATE`, pote não-limpado) | **STATS** (`exploit_preflop` steal) |
| **vs abertura (call/3bet)** | `vs_open` (inclui BB/SB defendendo HU) | **STATS** (`exploit_preflop` vs_open) |
| **vs 3bet** | `vs_3bet` / `threebet_cold` | — (nenhum) |
| **squeeze** | multiway 3bet c/ caller → hoje `abstain MULTIWAY_OR_4BET_NOT_COVERED` | — (nenhum) |
| **iso vs limp** | `_is_iso_hand` / `ISO_VS_LIMPERS` (pote limpado) | — (nenhum; steal-exploit é barrado em pote limpado por regra) |
| **defesa de blind** | HU: cai em `vs_open`; multiway: `multiway_bb_defense`; `sb_complete` | STATS **só na parte HU** (herda `vs_open`); multiway/SB = — |
| **call-off** | `advise_call_off` (`call_off_vs_3bet_shove` / `..._open_shove`) | **STATS** (`shove_calloff_delta` ±0.06) |

**Leitura honesta:** HOJE há hook de STATS em **3** classes (abertura-steal, vs_open, call-off), todas gatilhadas
**só em `armed`** (flag = Eduardo). **Tag manual: ZERO hooks em qualquer classe** (F9 provou). Tudo o mais é
desenho a construir (sombra→diff→flip), fundamentado OU PENDENTE abaixo.

---

## 1. SPEC POR CLASSE DE NÓ

Convenções da coluna **magnitude** (os dois tetos bounded que o pré-flop admite):
- **[R≥10%]** — desvio de **frequência sobre mão que o GTO JÁ mistura** (`MIN_MIX=0.10`): mista→100% ou mista→0%.
  **NUNCA abre/3beta/paga uma mão fora do range; NUNCA folda uma mão que o GTO joga 100%.** (teto estrutural de
  `preflop_exploit`).
- **[Tier+]** — **expande** o range sobre mãos que o GTO folda 100%, **capado por tier de mão jogável**
  (`_steal_worthy_aggressive`: par/suited sempre; offsuit só conector decente, dois altos de verdade, ou ace-x
  blocker — nunca lixo offsuit).
- **[Δeq ≤ ±0.06]** — ajuste da **equity exigida** no call-off, cap `0.06` (`shove_calloff_delta`), SEMPRE depois do
  risk-premium de ICM e clampado em `[0.02, 0.99]`.
- **[QQ+/AK]** — restrição dura de range de valor ditada (não é desvio de frequência, é teto de range).

### 1.1 `abertura` (first_in / open_raise, em posição de steal)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `nit` (blind) | fold→raise em mais mãos jogáveis (nit over-folda a blind) | **[Tier+]** | **Fundado** (guia preflop: nits over-foldam; espelha `STEAL_AGGRESSIVE_VS_NIT`). Tag manual acima de stats. |
| **tag manual** `fish`/`bote` (blind) | **aperta** o steal de ar puro offsuit (pagam/não desistem) | **[R≥10%]** (freq de blefe-steal mista→0%) | **Fundado** (guia: não roubar contra quem paga). Conservador. |
| **tag manual** `amigo` (único na blind) | não abrir por puro roubo contra o amigo | nenhuma expansão de blefe | **Fundado por ditado** (F9/`nvt_policy`: evitar confronto; sem colusão — base, nunca ceder pote). |
| **tag manual** `maníaco` (blind) | — | — | **PENDENTE** (`apply=None`; maníaco paga/3beta leve: roubar mais pode ser −EV. Eduardo define). |
| **stats** `nit` (cat, ≥100) | fold→raise mãos jogáveis que o GTO folda 100% | **[Tier+]** | **Fundado + JÁ WIRED** (`STEAL_AGGRESSIVE_VS_NIT`). |
| **stats** blinds "tight" (nit E nenhum loose) | fold→raise de mãos que o GTO abre misto | **[R≥10%]** | **Fundado + JÁ WIRED** (`STEAL_VS_TIGHT_BLINDS`). |
| **stats** `fish`/`station` (blind) | apertar blefe-steal | **[R≥10%]** | **PENDENTE wiring** (hoje `exploit_preflop` só ALARGA vs tight; não APERTA vs loose). Fundado por skill; sem hook. |

### 1.2 `vs abertura (call / 3bet)` (`vs_open`)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `amigo` é o opener | call/3bet → **FOLD 100%** | fold total (avoid) | **Fundado por DITADO** (F9/`nvt_policy`: amigo agressor inicial → fold tudo). **Precede todo exploit.** |
| **tag manual** `fish` opener | fold→call (isola o peixe); 3bet só de VALOR | **[R≥10%]** + valor=`QQ+/AK/AQs` | **Fundado** (espelha `FLAT_WIDE_VS_FISH` + `NO_3BET_BLUFF_VS_STATION`). |
| **tag manual** `nit` opener | aperta flat marginal; sem 3bet-blefe | **[R≥10%]** (call mista→fold) | **Fundado** (espelha `TIGHTEN_FLAT_VS_NIT`; range de open do nit é monstro). |
| **tag manual** `bote` opener | overfold marginais à linha face-up; 3bet/JAM só valor | **[R≥10%]** + `QQ+/AK` | **Fundado por ditado (homologar)** (`tag_plan` bote: range face-up/capado). Magnitude do JAM a homologar. |
| **tag manual** `maníaco` opener | call-down mais largo / não 3bet-blefar de volta | — | **PENDENTE** (`apply=None`; Eduardo define). |
| **stats** `station`/`fold3bet<30` | 3bet não-valor → call | **[R≥10%]** | **Fundado + JÁ WIRED** (`NO_3BET_BLUFF_VS_STATION`). |
| **stats** `fold3bet≥55` | fold/call → 3bet-blefe (só mão que o GTO 3beta ≥10%) | **[R≥10%]** | **Fundado + JÁ WIRED** (`THREEBET_BLUFF_VS_FOLD3BET`). Stat cru — vale mesmo <100 mãos? ver §3. |
| **stats** `nit` (cat, ≥100) | flat misto → fold | **[R≥10%]**, teto `CALL_MIXED_MAX=0.80` | **Fundado + JÁ WIRED** (`TIGHTEN_FLAT_VS_NIT`). |
| **stats** `fish` (cat, ≥100) | fold → call de mão que o GTO paga ≥10% | **[R≥10%]** | **Fundado + JÁ WIRED** (`FLAT_WIDE_VS_FISH`). |

### 1.3 `vs 3bet` (`vs_3bet` / `threebet_cold`)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `amigo` 3bettor | call/4bet → **FOLD** | fold total (avoid) | **Fundado por ditado** (amigo agressor → fold). **Precede exploit.** |
| **tag manual** `nit`/3bet-nit 3bettor | overfold nosso 4bet-blefe e call marginal | **[R≥10%]** | **Fundado** (skill: 3bet do nit = AA/KK). **PENDENTE wiring.** |
| **tag manual** `maníaco`/3bet-happy 3bettor | defender mais largo (call/4bet-blefe) | **[R≥10%]** | **Fundado por skill** mas `apply=None` → **PENDENTE** (Eduardo define a magnitude). |
| **stats** `3bet_nit`/`fold…` | overfold 4bet-blefe | **[R≥10%]** | **PENDENTE wiring** (`exploit_preflop` NÃO cobre `vs_3bet` hoje — só `vs_open`+steal). Fundado por skill; sem hook. |
| **stats** `3bet_happy` | 4bet-blefe/call mais largo | **[R≥10%]** | **PENDENTE wiring** (idem acima). |

> **Classe sem hook hoje** — é tudo desenho novo. Trava de regime: `vs_3bet` encosta em `vs_open_shove`/call-off
> quando o 3bet é um shove curto (rotear pelo efetivo — ver memória `nvt-vs3bet-shove-deteccao-prompt`); nesse caso
> vale a linha de **call-off** (§1.7), não a de `vs_3bet`.

### 1.4 `squeeze` (3bet multiway por cima de open + caller)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `amigo` no pote (opener/caller) | não squeezar por confronto; honesto/fold | avoid | **Fundado por ditado** (amigo). |
| **tag manual** `fish`/`station` caller | squeeze só de VALOR (pouca fold-equity; eles pagam) | **[R≥10%]** + `QQ+/AK` | **Fundado** (skill: sem fold-equity, squeeze = valor). |
| **tag manual** `nit` caller | squeeze-blefe mais largo (over-folda) OU fold marginal | **[R≥10%]** | **PENDENTE** (dois efeitos opostos por força; Eduardo define). |
| **stats** (perfis de opener+caller) | squeeze-blefe largo só se ambos over-foldam | **[R≥10%]** | **PENDENTE wiring + LACUNA de solver** (F13: multiway 3-way ACEITO como lacuna — TexasSolver é HU; seleção de vilão multiway devolve `None` hoje). |

> **Cobertura:** o squeeze multiway com caller cai em `abstain MULTIWAY_OR_4BET_NOT_COVERED` no roteamento atual, e
> a LEI "nunca abstém" promove pela teoria mais próxima. Modular read aqui exige antes **fechar a cobertura do nó** e
> aceitar a **LACUNA de solver multiway** carimbada no F13. **Tudo PENDENTE.**

### 1.5 `iso vs limp` (pote limpado, `_is_iso_hand` / `ISO_VS_LIMPERS`)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `bote` 🟡 limper | **iso-punish só `QQ+/AK`** (nada de iso largo contra bot) | **[QQ+/AK]** (teto de range duro) | **Fundado por DITADO — JÁ HOMOLOGADO** (despacho Eduardo: "vs limp de 🟡 bote, iso-punish só QQ+/AK"). Regra-âncora desta frente. |
| **tag manual** `fish`/`station` limper | iso mais largo p/ VALOR (isola o peixe IP) | **[R≥10%]** | **Fundado** (skill: isolar recreativo). |
| **tag manual** `amigo` limper | limp-behind / não isolar (evitar confronto) | avoid | **Fundado por ditado** (amigo). |
| **tag manual** `nit`/`maníaco` limper | — | — | **PENDENTE** (limp de nit = armadilha/fraqueza ambígua; maníaco `apply=None`). |
| **stats** (perfil do limper) | ajustar largura do iso pelo perfil | **[R≥10%]** | **PENDENTE wiring** (o steal-exploit é **barrado por regra em pote limpado** — Eduardo 27/11; o iso é régua tight própria). Fundado por skill; sem hook. |

### 1.6 `defesa de blind` (BB/SB enfrentando abertura)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `amigo` opener | não defender; **fold** (check só se de graça) | fold / check-grátis | **Fundado por ditado** (F9: "nem defende BB; check se de graça"). **Precede exploit.** Respeita a LEI "nunca foldar com CHECK". |
| **tag manual** `fish`/`maníaco` opener | defender mais largo (open fraco/largo) | **[R≥10%]** | **Fundado** (skill: defender mais vs range de open largo). |
| **tag manual** `nit` opener | defender menos (over-fold; range de open forte) | **[R≥10%]** | **Fundado** (skill). |
| **stats** (parte HU) | herda os 4 desvios de `vs_open` (§1.2) | **[R≥10%]** | **Fundado + JÁ WIRED** (defesa HU da blind roteia por `vs_open`). |
| **stats** multiway BB / SB-complete | — | — | **PENDENTE wiring** (`multiway_bb_defense` e `sb_complete` NÃO passam por `exploit_preflop`). |

> **Travas de segurança que PRECEDEM qualquer read aqui (não negociáveis):** "nunca foldar com CHECK"
> (`never_fold_free`), "SB-complete jamais foldar por poucos blinds", "nunca dar WALK a sit-out". Read nenhum pode
> transformar um check/complete grátis em fold.

### 1.7 `call-off` (pagar um shove, `advise_call_off`)

| read | modula o quê | magnitude | fundamento / PENDENTE |
|---|---|---|---|
| **tag manual** `amigo` shover | fold (evitar confronto) | fold (avoid) | **Fundado por ditado** (amigo). **Precede exploit.** |
| **tag manual** `nit`/`bote`-valor shover | exigir mais equity (foldar mais) | **[Δeq ≤ +0.06]** | **Fundado** (shove de nit/bote-capado = valor). **PENDENTE** mapear tag→delta (hoje o delta vem de stats, não de tag). |
| **tag manual** `maníaco`/lag shover | pagar mais largo (shova leve) | **[Δeq ≤ −0.06]** | **Fundado por skill**; `maníaco apply=None` → **PENDENTE** p/ tag (via stats `lag` já existe). |
| **stats** `aggressive`/`3bet_happy` | pagar mais largo (−Δeq) | **[Δeq ≤ −0.06]** | **Fundado + JÁ WIRED** (`shove_calloff_delta`). |
| **stats** `passive`/`nit`/`3bet_nit` | foldar mais (+Δeq) | **[Δeq ≤ +0.06]** | **Fundado + JÁ WIRED** (`shove_calloff_delta`). |

> **Âncora viva da precedência:** em `advise_call_off`, `req_icm = clamp(req_eff + rp + ex_delta, 0.02, 0.99)` — o
> **risk-premium de ICM (`rp`) entra ANTES** e o **exploit (`ex_delta`) é o delta bounded por cima**, já clampado.
> É a LEI de precedência §2.1 materializada: ICM restringe; o exploit mora dentro do que o ICM deixou.

---

## 2. LEIS DO DESENHO (obrigatórias — qualquer construção futura DEVE obedecê-las)

### 2.1 Precedência: trava de segurança → ICM (restrição) → exploit (dentro do que o ICM deixa)
1. **Trava de segurança primeiro** (absoluta, read NÃO vence): "nunca foldar com CHECK", "SB-complete nunca foldar
   barato", "nunca dar WALK a sit-out", guarda de commit/call-off, roteamento por stack efetivo, fail-closed quando
   incerto. Nenhum read promove uma ação proibida nem rebaixa uma trava.
2. **ICM como RESTRIÇÃO** (não como exploit): o risk-premium/risk-advantage é aplicado como piso da equity exigida
   **antes** de qualquer delta de read (ver `req_icm = req_eff + rp + ex_delta`). O read nunca afrouxa o ICM; ele só
   se move **dentro** do espaço que o ICM deixou.
3. **Exploit por último, bounded**: o ajuste de read é o último degrau e sempre limitado (`[R≥10%]`, `[Tier+]`,
   `[Δeq ≤ ±0.06]`, `[QQ+/AK]`). **Nunca reescreve a range nem desaprende** (base GTO = autoridade; exploit = delta).

### 2.2 Tag manual ACIMA de stats
A **tag manual tem precedência sobre o profile automático**. Quando há tag manual com plano, o desvio dela manda;
o profile de stats só modula **na ausência de tag manual contraditória** (ou refina dentro da mesma direção). Em
particular, os **ditados de `amigo`** (fold/avoid) e o de **`bote` no iso (QQ+/AK)** vencem qualquer leitura de
stat em sentido contrário. (Espelha a autoridade já declarada no F9: "a tag MANUAL manda; a automática acompanha".)

### 2.3 Dois limiares DISTINTOS e declarados
- **Limiar A — stats disponível: ≥ 30 mãos na base.** Gate `field_live.MIN_HANDS=30` (`hud_from_seats` filtra
  vilão com <30 mãos = ruído). Abaixo de 30 → **sem stat → profile vazio → comportamento de hoje** (fallback).
  É o portão para o profile **CHEGAR**.
- **Limiar B — classificação automática confiável: ≥ 100 mãos.** A categorização em `fish/nit/lag/reg`
  (`hud_exploit.classify_villain`) só é confiável com amostra ~100 mãos; abaixo disso o ajuste é **TENTATIVO e
  SEMPRE flagado** (`EXPLOIT_SAMPLE_UNKNOWN`). **Desvios dirigidos por CATEGORIA** (fish/nit/lag → range×freq) só
  armam com **≥100**; entre 30–99 ficam em sombra/flag. Desvios por **stat cru de alta confiança** (ex.: `fold3bet`
  muito alto/baixo) podem ser avaliados a partir de A, mas a decisão de armá-los a partir de 30 ou exigir 100
  **fica PENDENTE de palavra do Eduardo** (ponto de decisão §5).

Os dois limiares são **distintos e não se confundem**: A é "o dado existe"; B é "o rótulo é confiável para mover a
range". A base Suprema hoje (F14): 205 vilões com ≥30 mãos, **apenas 8 com ≥100** — ou seja, hoje quase todo desvio
por categoria cairia na faixa tentativa 30–99. Finding honesto: **cobertura de B é fina; cresce com o grind.**

---

## 3. CHECKLIST DE ARME POR CLASSE DE NÓ (§7)

Nada arma sem o Eduardo (flip do flag). Antes de propor o flip de **cada classe**, estes itens têm de estar VERDE.
"Verde" = provado em sombra, não afirmado.

**Portões comuns a TODA classe (pré-requisito antes do portão por classe):**
- [ ] **C0 — Fundamento rotulado**: cada desvio da classe é "Fundado" (guia/solver/ditado) — **nenhum PENDENTE arma**.
- [ ] **C1 — Sombra viva**: a classe roda em `NVT_VILLAIN_STATS=shadow`, logando cobertura + delta, sem tocar o vivo.
- [ ] **C2 — Diff enumerado**: toda decisão que muda (sem read × com read) listada no corpus (padrão F9/F12/F14).
- [ ] **C3 — Fallback byte-a-byte**: profile vazio / sem tag → decisão idêntica ao legado (prova de invariância).
- [ ] **C4 — Precedência provada**: trava de segurança e ICM intactos; read só se move dentro deles (§2.1).
- [ ] **C5 — Tag > stats provado**: ditado de tag (amigo/bote-iso) vence stat contrário (§2.2).
- [ ] **C6 — Limiares aplicados**: ≥30 p/ chegar, ≥100 p/ categoria; <100 fica tentativo/flagado (§2.3).
- [ ] **C7 — Magnitude bounded provada**: nenhum desvio abre/folda fora de `[R≥10%]`/`[Tier+]`/`[Δeq≤±0.06]`/`[QQ+/AK]`.
- [ ] **C8 — Homologação da Camille** sobre o diff, **depois** flip do flag = palavra do Eduardo.

**Portão por classe (o que falta além de C0–C8):**

| Classe | Estado do hook | O que falta p/ armar |
|---|---|---|
| **abertura** | STATS wired (steal) | Amostra ≥100 p/ `nit`-categoria (C6); desenhar+sombrear a parte de **tag manual** (zero hoje) e o "apertar vs fish" (PENDENTE wiring). |
| **vs abertura** | STATS wired (4 desvios) | Idem amostra; **tag manual** a construir; confirmar limiar de `fold3bet` cru (§2.3/§5). |
| **vs 3bet** | **Sem hook** | Construir hook (`exploit_preflop` não cobre); resolver roteamento vs shove curto; tudo em sombra. |
| **squeeze** | **Sem hook** | Fechar **cobertura do nó** (hoje abstain) + aceitar **LACUNA solver multiway** (F13); seleção de vilão multiway. |
| **iso vs limp** | **Sem hook** | Armar só o **ditado `bote`→QQ+/AK** primeiro (já homologado); o resto PENDENTE; respeitar barra de steal em pote limpado. |
| **defesa de blind** | STATS wired (só HU via vs_open) | Travas de segurança (§1.6) provadas intactas; multiway BB + SB-complete = sem hook (PENDENTE). |
| **call-off** | STATS wired (±0.06) | Amostra p/ confiança; **tag manual**→delta a mapear (PENDENTE); precedência ICM já materializada (§1.7). |

---

## 4. EXIGÊNCIAS DE INVARIÂNCIA DA CONSTRUÇÃO FUTURA (padrão F9/F12/F14)

Qualquer código que venha a consumir tag/stats no pré-flop DEVE, por construção:

1. **Sombra primeiro.** Nasce em SHADOW (`NVT_VILLAIN_STATS=shadow` / equivalente para tag). Em sombra, computa a
   decisão viva **sem read** (idêntica ao legado) **e** a decisão com read à parte, e LOGA cobertura + delta. **Nunca
   altera o vivo em sombra.** Arme é gesto do Eduardo (flip do flag), nunca por mim/flag/argumento/atalho (Regra 4).
2. **Diff enumerado.** Antes do flip, TODA decisão que muda (sem read × com read) é enumerada sobre o corpus real
   — padrão da prova do F9 (enumeração do mapeamento), F12 (anti-colisão) e F14 (A/B DRY, 6/6 mudanças listadas).
   Mudança não listada = prova incompleta = não arma.
3. **Fallback = comportamento de HOJE, byte a byte.** Sem tag manual **e** profile vazio (uid fora da base /
   `hands<30` / `confidence≠high` / multiway sem agressor) → `ex_delta=0.0` / sem desvio → **decisão idêntica ao
   legado, byte a byte** (invariante provado como no F14: 1.688/1.688 idênticas). Base ausente/inválida → `{}` →
   fallback. É a rede de segurança: na dúvida, a base GTO manda.
4. **Populações não se misturam** (F14 Passo 1): o pré-flop Suprema lê **só** `suprema_field_db.json` (uid Suprema);
   a base cash PPPoker (`exploit_db.json`) fica intocada e separada. Casar id-spaces que se sobrepõem = ler
   população errada.
5. **Precedência e magnitude por construção** (§2.1/§2.3): ICM entra como piso antes do read; o desvio é bounded e
   nunca reescreve a range. Testes de invariância reprovam qualquer desvio que (a) folde mão GTO-100%, (b) abra mão
   fora do range além de `[Tier+]`, (c) estoure `[Δeq≤±0.06]`, (d) afrouxe uma trava de segurança ou o ICM.
6. **Tag manual acima de stats por construção** (§2.2): teste que prova que, com ditado de tag presente (amigo/
   bote-iso), um stat contrário NÃO vence.
7. **Superfícies do F12 intocadas**: a instrumentação de chegada vive em log próprio (como o F14), **nunca** em
   `shadow_mode.make_record` / `_emit_shadow` do `suprema_agente`/`operar_mesa` (dono = F12). Dono único por
   superfície (Regra 9).
8. **Instrumentação de chegada reportada** (padrão F12/F14): taxa de profile não-vazio / tag presente que
   ALIMENTARIA a decisão, por classe de nó, no log de cobertura — para o Eduardo medir antes e depois do flip.

---

## 5. O QUE FICA PENDENTE DE DECISÃO DO EDUARDO

1. **Hooks de `maníaco` e `nit` (tag manual):** `apply=None` no `tag_plan` (F9) — sem enforce homologado. Todo
   desvio por essas duas tags fica PENDENTE até o Eduardo ditar o plano (há teoria no Cash, projeto separado — nada
   importado).
2. **Classes sem hook hoje — `vs 3bet`, `squeeze`, `iso vs limp` (parte stats), `defesa multiway/SB-complete`:** o
   desenho está fundado por skill, mas exige construção nova (sombra→diff→flip). Ordem de ataque = decisão do Eduardo.
3. **Squeeze multiway:** depende de **fechar a cobertura do nó** (hoje abstém) e conviver com a **LACUNA de solver
   multiway já ACEITA** (F13: TexasSolver é HU). Sem solver 3-way, a magnitude do squeeze-blefe fica por skill/ditado.
4. **Limiar do stat cru `fold3bet`:** armar o 3bet-blefe (`THREEBET_BLUFF_VS_FOLD3BET`) a partir de ≥30 mãos ou
   exigir ≥100? O stat é de alta confiança, mas a amostra fina da base hoje (8 vilões ≥100) torna isto material.
   **Decisão de limiar = Eduardo** (§2.3).
5. **Magnitude do JAM/overfold vs `bote` no `vs_open`** (`tag_plan` bote marca "homologar"): confirmar `QQ+/AK` como
   range de JAM e o grau de overfold marginal.
6. **Mapear tag manual → `Δeq` no call-off:** hoje o delta vem só de stats; dar a `amigo`/`nit`/`maníaco` (tag) um
   efeito no call-off exige o Eduardo fixar o delta (dentro do cap ±0.06).
7. **Flip por classe:** cada classe arma com um gesto do Eduardo, após homologação da Camille sobre o diff daquela
   classe. Nada arma em lote por padrão.

---

## 6. CERCA (prova de escopo)

- **Nenhum código, nenhuma fiação, nenhuma flag.** Entregável = **só este documento**.
- **Nenhuma superfície de merge tocada**: `painel_cockpit*`, `suprema_agente`, `tag_plan`, `tag_live`, `tag_colors`,
  `grade_*`, `iniciar_henrique`, `preflop_advisor`, `preflop_exploit`, `hud_exploit`, `villain_stats_shadow`,
  `suprema_state` — todos lidos **SÓ LEITURA**, intactos.
- Commit único na branch `frente/f16-spec-consumo-preflop`, prefixo `f16(spec): ...`. Sem push/merge/PR.
</content>
</invoke>
