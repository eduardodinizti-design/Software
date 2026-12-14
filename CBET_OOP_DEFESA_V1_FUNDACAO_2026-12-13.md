# C-bet fora de posição + Defesa do BB do Henrique — Fundação v1 (2026-12-13)
## + COMPLEMENTO homologado pela Camille (13/12)

Motor da **c-bet OOP (PARTE A)** e da **defesa do BB vs c-bet (PARTE B)** construído como
**módulo de frequência EM SOMBRA e STANDALONE**, espelhando os motores de squeeze v3 e 3bet v1.
**Impacto em decisão = ZERO**: nada aqui está fiado no cérebro vivo (`preflop_advisor`,
`operar_mesa`, `table_advisor`, `postflop_*`, `sizing`, `tag_live`, `*_exploit`). É a fundação
auditável; a integração em sombra e o auditor de replay são passos posteriores, sob
homologação — lei do projeto: "nunca armar até green".

Branch: `next/cbet-oop-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-oop-v1`, de `origin/main`).

## Homologação Camille 13/12 (incorporada como complemento — não recomeça a v1)
1. **Freq de c-bet OOP por textura** = freq IP do solver (cap.2) × 0,8 ("OOP aposta menos",
   cap.3) — SUBSTITUIU a quantização palavra→número. Fonte IP: `wt-guia-base/guia_base/
   tabelas_solver.json :: cap2_cbet_em_posicao/40bb_cbet_BTN_por_textura` (c-bet% = 1−check%).
   `source='construcao'` (solver IP × 0,8).
2. **Defesa vs 55% pela razão de tetos de MDF**: RATIFICADA como construção (mantida).
3. **Ramo A3 (turn/river da PARTE A)**: FORA — família turn/river; `turn_after_cbet_called`
   virou STUB que DELEGA ao módulo `turn_river` (não modela aqui). nit/maníaco na PARTE A em
   base: aceito na v1.
4. **(transversal i)** Magnitudes CONTÍNUAS do overlay/ICM = placeholder NEUTRO (efeito zero)
   + **LOG** (`overlay_log`, magnitude `PENDENTE-S0`). Regras DETERMINÍSTICAS seguem (amigo sem
   x/raise de exploit; blefe de c-bet OOP OFF vs station/fish). "MDF é TETO" mantido.
5. **(transversal ii)** K/Q-alto 38/17/44 = 0,99 fica VERBATIM (sampler normaliza).
6. **(transversal iii)** UNKNOWN = eixo do BLEFE como station (blefe OOP / x-raise de blefe OFF),
   eixo do VALOR base — não é unknown=station inteiro.

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `cbet_oop_policy.py` | PARTE A: §1 (MDF/SPR), §A (tabela por textura = solver IP×0,8, papéis das classes, ajustes por stack), ramos A1/A2, A3 delegado, contrato `decide_cbet_oop` | `test_cbet_oop_policy.py` — 21 |
| `bb_defense_policy.py` | PARTE B: §B (defesa solver vs 35%, construída vs 55%, sizes, composição do raise), ramos B1/B2, contrato `decide_bb_defense` | `test_bb_defense_policy.py` — 15 |
| `cbet_oop_overlay.py` | Overlay HUD/tags (as duas pontas) + ICM — contínuos NEUTRO+log; determinísticos ativos | `test_cbet_oop_overlay.py` — 17 |
| **Total** | | **53 verdes** |

## Doutrina
Política = **distribuição** de ações por (textura × classe/size × stack × perfil), nunca
veredito puro. O motor **amostra** e **registra** `{distribution, action, seed, …}` para
auditoria de frequência no replay. Amostrador determinístico por semente (`sample_action`,
genérico sobre as chaves do dict). REGRA-MÃE da PARTE A: **OOP aposta MENOS e MELHOR; protege
o check com força.**

## Mapa §1 / PARTE A / PARTE B / overlay → código

### §1 Matemática / MDF / SPR (cap.1, cap.14) — `cbet_oop_policy`
- `MDF_TABLE` (números EXATOS da spec): vs 33% → equity 20% / MDF 75%; vs 55–66% → 28% / 60%;
  vs 75% → 30% / 57%. `mdf(bet_pct)` e `equity_to_continue(bet_pct)` interpolam/clampam.
  `source='guia'`.
- `effective_defense(bet_pct, field_bluffs_little)`: **MDF é TETO, não meta** (cap.14) — vs
  field que blefa pouco em size grande defende-se MENOS que o MDF (encolhimento = construção).
- `spr_role(spr, is_top_pair)`: SPR ≤6 → TP bom vai ao fim (`value_to_showdown`); ≥10 → TP é
  `catcher`; entre → `mixed`. Âncoras 4/14 = `guia`; fronteiras = construção.

### PARTE A — C-bet OOP — `cbet_oop_policy`
- `TEXTURE_CBET`: por textura (A/K/Q seco; alto c/ draws; J/T-alto; baixo; pareado alto;
  pareado baixo; monótono) → freq. agregada de c-bet + size (%pote). O **size** é da spec; a
  **freq** = freq IP do solver (cap.2, `tabelas_solver.json`) × 0,8 (`OOP_CBET_FACTOR`) —
  homolog. Camille (decisão 1). `source='construcao'` (solver IP × 0,8). Guarda `ip_freq_cap2`
  e `cap2_src` por textura para auditoria.
- `TEXTURE_ROLES` / `class_role(texture, hand_class)`: quais CLASSES apostam / checam (e o
  subtipo do check: x/call, x/fold, x/raise). Isto é publicado pela spec → `construcao`.
- `adjust_role_for_stack(role, class, stack)`: 25bb (TP fraco já é valor/aposta; combo draw
  aposta; x/raise → all-in) e 100bb (TP fraco e overpair médio → x/call; blefe OOP de aposta
  → check). A spec dá a DIREÇÃO → `construcao`.
- `cbet_distribution` / `decide_cbet_oop`: distribuição {check, bet} + overlay do caller + ICM.
- **Ramo A1** `face_raise_after_cbet`: enfrentar raise da c-bet (2P+/combo continuam; TP bom
  só em board com draw; resto folda; curto paga all-in). `construcao`.
- **Ramo A2** `turn_check_vs_float`: vs float, o check de turn inclui TP bom/overpair (x/call
  planejado); o ar que checou folda. `construcao`.
- **Ramo A3** `turn_after_cbet_called`: **DELEGADO** à família turn/river (homolog. Camille,
  decisão 3) — STUB que chama o módulo `turn_river` se existir, senão devolve marcador de
  delegação. NÃO modelado aqui (evita duplicar turn/river).

### PARTE B — Defesa do BB vs c-bet — `bb_defense_policy`
- `DEFENSE_35` (SOLVER 40bb, nosso raise 4×): Call/Raise/Fold por textura. Mantidos
  **VERBATIM** como publicados (A-alto 33/13/54 · K/Q-alto 38/17/44 · J/T-alto 42/19/39 ·
  baixo 44/21/35 · pareado 16/22/62 · monótono 47/22/31). `source='solver'`.
- `raise_mult(cbet_pct)`: 4× (35%) → 3,3× (55%). `guia`.
- `defense_55(texture)` [CONSTRUÇÃO]: encolhe a defesa do solve-35 na razão dos tetos de MDF
  (55 vs 35) mantendo a proporção call:raise do solve. A spec só deu o size e o share de
  sequência+ (91–100%, `STRAIGHT_PLUS_RAISE_55=0.955`, `guia`). **PENDENTE** a dist por textura.
- `raise_composition(texture, class)`: valor (set/2P/sequência) sempre; draws fortes
  (combo draw / FD+par) só em texturas baixas/monótonas/J-T; pareado = raise FINO de valor.
  `construcao`.
- **Ramo B1** `turn_after_call`: x/call de novo com TP/draws; x/raise de turn FORTE; vs 2º
  barril grande o TP fraco é catcher e decide pelo `price_ok` (cap.14). `construcao`.
- **Ramo B2** `after_checkraise_called` + `jam_build_size_pct(spr)`: barrela valor construindo
  o jam pelo SPR; blefe de x/raise só continua se o turn trouxer equity. `construcao`.

### Overlay HUD/tags + ICM — `cbet_oop_overlay` (homolog. Camille, transversal i/iii)
As magnitudes CONTÍNUAS NÃO têm número: placeholder **NEUTRO** (efeito zero na distribuição)
+ **LOG** (`overlay_log`, cada efeito com `mode='continuo'` e `magnitude='PENDENTE-S0'`). As
regras DETERMINÍSTICAS (`mode='deterministico'`) seguem ativas.
- PARTE A `apply_aggressor_overlay`: **DETERMIN.** blefe de c-bet OOP OFF vs station/fish/unknown
  (`BLUFF_OFF_PROFILES`). **CONTÍNUO→neutro+log** valor fino vs station. amigo/bot/nit/maníaco = base.
- PARTE B `apply_defender_overlay`: **DETERMIN.** amigo/NVT = SEM x/raise de exploit (raise→call;
  Suprema=anticolisão). **CONTÍNUO→neutro+log**: station (widen_call + bluff_xraise_down),
  nit (shrink_defense + value_xraise_wider), maníaco (wide_catcher + value_xraise_down), **unknown**
  (só bluff_xraise_down — eixo do blefe=station; valor base). bot/reg = base.
- ICM: `apply_icm_aggressor` (direção blefe-primeiro) e `apply_icm_defender` (direção folda o
  MIOLO de catcher primeiro) — ambos **neutro+log** (magnitude PENDENTE-S0).
- **A DIREÇÃO de cada ajuste é lei (logada); as MAGNITUDES contínuas são PENDENTE-S0 (efeito 0).**

## Proveniência (§9)
- `source='guia'`: MDF/equity do §1; sizes do raise (4×/3,3×); sequência+ raise 91–100%.
- `source='solver'`: a tabela de defesa vs 35% (cap.6, 40bb), por textura — mantida verbatim.
- `source='construcao'`: freq de c-bet OOP por textura (= **solver IP cap.2 × 0,8**, homolog.
  Camille — substitui a antiga `heuristica`), papéis das classes (PARTE A), ajustes por stack,
  defesa vs 55% por textura, composição combo-a-combo do raise, ramos A1/A2 e B1/B2.
- `source='delegado'`: ramo A3 (família turn/river, não modelado aqui).
- **Magnitudes contínuas do overlay/ICM**: NÃO têm `source` de número — são NEUTRAS (efeito 0) +
  `overlay_log` com `PENDENTE-S0`.
- **NÃO inventamos** frequência que a spec não deu (ver Pendências).

## Divergências / PENDENTE após a homologação
1. ~~Freq numérica de c-bet por textura~~ **RESOLVIDO (decisão 1)**: agora = solver IP cap.2 ×
   0,8. Resta confirmar o **mapa textura PARTE A → textura cap.2** (A/K/Q seco = média A-alto +
   K/Q-alto; alto c/ draws = K/Q-alto) — escolha de construção.
2. **Defesa vs c-bet 55% por textura** (`defense_55`): RATIFICADA como construção (razão de
   tetos de MDF). PENDENTE a dist por textura do solve, se/quando houver.
3. ~~K/Q-alto 0,99~~ **RATIFICADO (transversal ii)**: fica VERBATIM; o sampler normaliza.
4. **Classes de mão**: fronteiras "TP bom/fraco" e "overpair alto (QQ+)/médio" = construção.
5. **Ajustes por stack**: bandas ≤30bb e ≥80bb (a spec fala 25/100bb). Confirmar os cortes.
6. ~~Magnitudes do overlay / rampa de ICM~~ **RESOLVIDO (transversal i)**: contínuas = NEUTRO
   (efeito 0) + LOG `PENDENTE-S0`. Falta a **calibração S0/S3** das magnitudes-alvo.
7. **nit/maníaco na PARTE A** (c-bet OOP): base na v1 — ACEITO (decisão 3). Pendente se há
   ajuste de c-bet OOP vs nit/maníaco caller numa v2.
8. **A3 delegado**: o módulo `turn_river` ainda não existe nesta árvore; o stub devolve o
   marcador de delegação. Ligar quando a família turn/river publicar `after_cbet_called`.

## O que falta (roadmap)
- **Calibração S0/S3**: preencher as magnitudes contínuas do overlay/ICM (hoje neutras + log).
- **Base combo-a-combo**: composição por combo quando a base do guia (116 pág / corpus) for
  ingerida; confirmar o mapa textura PARTE A → cap.2 (pend. 1).
- **Dist de defesa vs 55% por textura** (pend. 2): número do solve por textura, se houver.
- **Família turn/river**: o A3 (turn/river da PARTE A) vive lá; ligar o stub ao `turn_river`.
- **Integração em sombra**: ligar `decide_cbet_oop`/`decide_bb_defense` ao replay sem tocar a
  decisão viva (sidecar de log; o `overlay_log` já alimenta o auditor).
- **Auditor de replay**: conferir a frequência observada por (textura × classe × perfil)
  contra a distribuição-alvo.
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum
  entre squeeze / 3bet / c-bet (hoje duplicadas de propósito — dívida técnica declarada).

## Perguntas para a Camille
1. **Mapa textura PARTE A → cap.2** (pend. 1): confirma A/K/Q seco = média(A-alto, K/Q-alto) e
   alto-c/-draws = K/Q-alto, ou queres outro casamento (ex.: A/K/Q seco = só A-alto)?
2. **Calibração S0/S3** (pend. 6): quais magnitudes-alvo para station/nit/maníaco/ICM, ou
   deixo como input calibrável até medir ≥100 mãos por perfil?
3. **Defesa vs c-bet 55% por textura** (pend. 2): manter a razão de MDF, ou há tabela do solve?
