# C-bet fora de posição + Defesa do BB do Henrique — Fundação v1 (2026-12-13)

Motor da **c-bet OOP (PARTE A)** e da **defesa do BB vs c-bet (PARTE B)** construído como
**módulo de frequência EM SOMBRA e STANDALONE**, espelhando os motores de squeeze v3 e 3bet v1.
**Impacto em decisão = ZERO**: nada aqui está fiado no cérebro vivo (`preflop_advisor`,
`operar_mesa`, `table_advisor`, `postflop_*`, `sizing`, `tag_live`, `*_exploit`). É a fundação
auditável; a integração em sombra e o auditor de replay são passos posteriores, sob
homologação — lei do projeto: "nunca armar até green".

Branch: `next/cbet-oop-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-oop-v1`, de `origin/main`).

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `cbet_oop_policy.py` | PARTE A: §1 (MDF/SPR), §A (tabela por textura, papéis das classes, ajustes por stack), ramos A1/A2/A3, contrato `decide_cbet_oop` | `test_cbet_oop_policy.py` — 21 |
| `bb_defense_policy.py` | PARTE B: §B (defesa solver vs 35%, construída vs 55%, sizes, composição do raise), ramos B1/B2, contrato `decide_bb_defense` | `test_bb_defense_policy.py` — 15 |
| `cbet_oop_overlay.py` | Overlay HUD/tags (as duas pontas) + ICM | `test_cbet_oop_overlay.py` — 14 |
| **Total** | | **50 verdes** |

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
  **freq numérica** é `heuristica` (quantização das palavras "alta/média/baixa", PENDENTE).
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
- **Ramo A3** `turn_after_cbet_called`: barrela valor+draws com equity; meio = x/call ou
  x/fold pela textura. **River = cap.13/14 = PENDENTE** (não modelado).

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

### Overlay HUD/tags + ICM — `cbet_oop_overlay`
- PARTE A `apply_aggressor_overlay`: station/fish → blefe OOP morre + valor fino aposta mais;
  amigo → base (sem exploit); nit/maniac na ponta A = base (não publicado, PENDENTE).
- PARTE B `apply_defender_overlay`: **station** (defesa alarga no call + x/raise de blefe cai),
  **nit** (defesa encolhe/fold sobe + x/raise de valor mais largo), **maníaco** (catcher largo +
  x/raise um degrau abaixo + blefe some), **amigo** (sem x/raise de exploit; Suprema =
  anticolisão), **bot/reg/unknown** (base, perto do solve).
- ICM: `apply_icm_aggressor` (blefe sai primeiro, mult 2×); `apply_icm_defender` (encolhe pelo
  MIOLO de catcher — corta o CALL primeiro; o valor/raise só cai acima de discount 0,5 — S3).
- **A DIREÇÃO de cada ajuste é publicada (lei); as MAGNITUDES são construção S0/S3 PENDENTE.**

## Proveniência (§9)
- `source='guia'`: MDF/equity do §1; sizes do raise (4×/3,3×); sequência+ raise 91–100%.
- `source='solver'`: a tabela de defesa vs 35% (cap.6, 40bb), por textura — mantida verbatim.
- `source='construcao'`: papéis das classes (PARTE A), ajustes por stack, defesa vs 55% por
  textura, composição combo-a-combo do raise, ramos A1/A2/A3 e B1/B2, magnitudes do overlay/ICM.
- `source='heuristica'`: a freq numérica de c-bet por textura (PARTE A), obtida ao quantizar as
  palavras "freq. alta/média/baixa" da spec (cap.3).
- **NÃO inventamos** frequência que a spec não deu (ver Pendências).

## Divergências que tive de decidir (registradas para a Camille)
1. **Freq numérica de c-bet por textura** (`TEXTURE_CBET.bet_freq`): a spec dá palavras
   ("alta/média/baixa") + o SIZE em %. Quantizei para números (ex.: A/K/Q seco 0,85; baixo
   0,25; monótono 0,12) como ponto de partida — **marcado `heuristica` e PENDENTE**. O overlay
   de perfil é o verdadeiro controle; os sizes vêm direto da spec.
2. **Defesa vs c-bet 55% por textura** (`defense_55`): a spec só dá o size (3,3×) e que a
   sequência+ sobe a 91–100%. Modelei encolhendo o solve-35 pela razão dos tetos de MDF,
   mantendo a proporção call:raise. **Marcado `construcao`/PENDENTE.**
3. **K/Q-alto 38/17/44 = 0,99**: mantive o número do solve VERBATIM (não "corrigi" para somar
   1); o sampler normaliza. Confirmar se é arredondamento ou se falta ~1% em algum ramo.
4. **Classes de mão**: usei um vocabulário de classes (overpair alto/médio, TP bom/fraco, 2º
   par, set, 2P, combo draw, nut FD, draw seco, ar/ar-backdoor, flush feito, A do naipe) para
   mapear a tabela. A fronteira exata entre "TP bom" e "TP fraco" e entre "overpair alto (QQ+)"
   e "médio" é construção.
5. **Ajustes por stack**: a spec fala de 25bb e 100bb; apliquei as bandas em ≤30bb e ≥80bb.
   Confirmar os cortes.
6. **Magnitudes do overlay** (station/nit/maníaco/amigo) e **rampa de ICM**: só a DIREÇÃO é
   lei; os números (ex.: maníaco fold→call 0,22; station raise-cut 0,50; ICM corta o call
   primeiro) são construção S0/S3 PENDENTE.
7. **nit/maníaco na PARTE A** (c-bet OOP): a spec só detalha esses perfis na defesa (PARTE B);
   na ponta de agressão deixei base. Pendente se há ajuste de c-bet OOP vs nit/maníaco caller.

## O que falta (roadmap)
- **Base combo-a-combo**: substituir a freq heurística (pend. 1) e a composição por combo pelas
  frequências publicadas quando a base do guia (116 pág / corpus) for ingerida.
- **Dist de defesa vs 55% por textura** (pend. 2): número do solve por textura para o size 55%.
- **River da PARTE A (A3)**: cap.13/14 — não modelado; é o próximo bloco.
- **Integração em sombra**: ligar `decide_cbet_oop`/`decide_bb_defense` ao replay sem tocar a
  decisão viva (sidecar de log).
- **Auditor de replay**: conferir a frequência observada por (textura × classe × perfil)
  contra a distribuição-alvo.
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum
  entre squeeze / 3bet / c-bet (hoje duplicadas de propósito — dívida técnica declarada).

## Perguntas para a Camille
1. **Freq numérica de c-bet por textura** (pend. 1): confirma os pontos quantizados (A/K/Q seco
   ~0,85; alto-draws/J-T ~0,55; baixo ~0,25; pareado alto ~0,80; pareado baixo ~0,40; monótono
   ~0,12), ou tens a freq publicada por textura do guia?
2. **Defesa vs c-bet 55% por textura** (pend. 2): tens a tabela Call/Raise/Fold do solve para o
   size 55% (como a de 35%), ou o encolhimento proporcional pela razão de MDF é aceitável como
   construção até ingerir?
3. **Magnitudes do overlay e rampa de ICM** (pend. 6): as direções estão certas (station alarga
   o call; nit encolhe mas x/raise largo; maníaco catcher largo; ICM folda o miolo de catcher
   primeiro) — quais magnitudes-alvo queres para a S0/S3 (ou deixo como input calibrável)?
