# Blind War do Henrique (SB×BB) — Fundação v1 (2026-12-13)

Motor de **blind war** (SB vs BB, folded to the blinds) construído como **módulo de frequência
EM SOMBRA e STANDALONE**, espelhando os motores de squeeze v3 e 3bet v1. **Impacto em decisão =
ZERO**: nada aqui está fiado no cérebro vivo (`preflop_advisor`, `operar_mesa`, `table_advisor`,
`*_exploit`, `postflop_*`, `sizing`, `tag_live`). É a fundação auditável; a integração no advisor
(em sombra) e o auditor de replay (§8) são passos posteriores, sob homologação — lei do projeto:
"nunca armar até green".

Branch: `next/blindwar-v1-1213` (worktree `C:\NVT_NEXT\wt-blindwar-v1`, de `origin/main`).

> **Homologação Camille (13/12)** incorporada como COMPLEMENTO (a fundação vale integral, não
> recomeça): (1) `value_mid` RATIFICADO = 88-JJ + AQ/AJs/KQs, com QQ+/AK (`RERAISE_CORE`) como
> núcleo de re-raise; (2) fatias de continuação §5 passam a HERDAR as proporções do solver vizinho
> (`continuation_base_from_solver`); (3) fronteira de comprometimento fixada ~28bb
> (`commitment_regime`); (i) magnitudes contínuas de overlay/ICM = NEUTRAS (efeito zero, PENDENTE-S0)
> + LOG do intent, regras determinísticas mantidas; (ii) linha 100bb do SB verbatim; (iii) UNKNOWN =
> Lei do Field (iso de blefe OFF, iso de valor base).

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `blindwar_policy.py` | §2/§3/§4 tabelas-mãe SOLVER + interpolação, §1 (iso size, lei dos 40%, fronteira ~28bb, breakeven), §5 ramos de continuação (derivados do solver), primitivas (sampler/migração/ICM), contrato `decide_solve` | `test_blindwar_policy.py` — 19 |
| `blindwar_overlay.py` | §7 overlay de perfil (HUD/tags, magnitudes neutras + intent), §8 ICM-bolha (blefe linear, valor PENDENTE-S0), contrato `decide_blindwar` | `test_blindwar_overlay.py` — 16 |
| `blindwar_postflop.py` | §6 pós-flop (pote limpado vs isolado, heurística) | `test_blindwar_postflop.py` — 13 |
| **Total** | | **48 verdes** |

## Doutrina
Política = **distribuição** de ações por (spot × stack × perfil × combo), nunca veredito puro.
O motor **amostra** a distribuição e **registra** `{distribution, action, seed, stat/tag}` para a
auditoria de frequência no replay. Amostrador determinístico por semente (`sample_action`), que
converge à distribuição-alvo (teste de ~30k ±0,02). Os três spots do blind war têm **espaços de
ação distintos** (SB abre / BB vs limp / SB vs iso), então o amostrador é genérico sobre `actions`.

## Matemática central (§1)
- **SB joga OOP com range largo**; o LIMP é central (ver flop custa 0,5bb). **SB folda só 10-12%**
  (`sb_fold_frequency`, do solve §2).
- **Lei do comprometimento (lei dos 40%)** → `commitment_is_jam(size, eff_stack, cap=0.40)`. A 25bb
  o SB tem **10% all-in direto + 12% limp-shove** (tabela §4): são decisões de **stack inteiro**.
  O iso do BB "nasce sabendo o preço" (`is_whole_stack_decision`, `iso_bluff_breakeven`).
- **Iso size 3-3,5× o limp** → `iso_size` (`ISO_MULT_MID=3,25`, `source='guia'`): grande p/ cobrar
  o range largo do SB, pequeno p/ foldar pro limp-raise sem queimar stack.

## Mapa §2–§8 → código
- **§2 SB abre** → `SB_OPEN_TABLE` (Fold/Limp/Raise/All-in por 25/40/100bb; `source='solver'`).
  Mais deep = mais limp-cêntrico; raise minoria; all-in só curto.
- **§3 BB vs limp** → `BB_VS_LIMP_TABLE` (Check/Isola/All-in). A 100bb iso 42%, a 25bb 33%.
- **§4 SB vs iso** → `SB_VS_ISO_TABLE` (Limp-fold/call/raise/shove). Limp-shove 12% a 25/40bb,
  0 a 100; limp-raise só a 100bb (10%).
- **§5 ramos que faltavam** → `bb_vs_limp_raise` / `bb_vs_limp_shove` (topo paga, iso de blefe
  folda, AA nunca folda), `sb_limp_call_capped`, `sb_raise_defense` (roteia à defesa BB×open com
  desconto "raise = topo"), `bb_check_behind` (→ pote limpado §6). `source='construcao'`.
- **§6 pós-flop** → `limped_sb_oop` / `limped_bb_ip` / `limped_vs_bet_and_call` (pote limpado),
  `isolated_bb_aggressor` (pote isolado, SPR ~4-6). `source='heuristica'`.
- **§7 overlay de perfil** → `apply_bb_iso_overlay` (perfil do SB sobre o iso do BB),
  `apply_sb_response_overlay` (perfil do BB sobre a resposta do SB).
- **§8 contrato + ICM** → `decide_blindwar` (solve → overlay → ICM → lei do comprometimento →
  sorteio → log); `apply_bubble_icm` (limp-shove e iso de blefe **encolhem primeiro**).

## Proveniência (§9)
- `source='solver'`: as três tabelas agregadas §2/§3/§4 (cap.16 chipEV 25/40/100bb). Transcritas
  fielmente — inclusive o 100bb do SB que soma 0,99 (o "—" = sem all-in); o amostrador normaliza,
  **não redistribuímos o 0,01** (seria invenção).
- `source='guia'`: iso size 3-3,5× (§1), lei dos 40%, breakeven do iso-blefe.
- `source='construcao'`: ramos de continuação §5 (agora DERIVADOS do solver vizinho).
- `source='heuristica'`: todo o §6.
- **NÃO inventamos** frequência combo-a-combo que a spec não deu (ver Pendências/PENDENTE).

## Homologação Camille (13/12) — decisões incorporadas
1. **`value_mid` RATIFICADO** = 88-JJ + AQ/AJs/KQs (`_VALUE_MID_BODY`), com QQ+/AK (`RERAISE_CORE`)
   como **núcleo de re-raise** dentro dele (`is_reraise_core`). `continuation_class` devolve
   `'premium'` p/ QQ+/AK (aumenta) e `'value_mid'` p/ o corpo (paga). **RESOLVIDO** (fronteira
   combo-a-combo fina ainda do cap.16, mas a composição está homologada).
2. **Fatias de continuação §5 DERIVADAS do solver**: `continuation_base_from_solver` herda as
   proporções de `SB_VS_ISO` vizinho (limp_fold→fold, limp_call→call, limp_raise+limp_shove→all_in);
   `bb_vs_limp_raise`/`shove` usam a base; o re-raise core remove o fold e mantém a razão call:all_in.
   Os números ad-hoc foram removidos. **RESOLVIDO** (derivado, não inventado).
3. **Fronteira de comprometimento ~28bb**: `COMMIT_STACK_BB=28`, `commitment_regime(stack)`; a lei
   dos 40% continua o mecanismo (`commitment_is_jam`/`is_whole_stack_decision`). **RESOLVIDO.**
4. **(i) Magnitudes contínuas NEUTRAS**: `ISO_WIDEN_STATION`/`ISO_SHRINK_NIT`/`TRAP_*_MANIAC` = 0,0
   e a rampa 2× do ICM removida (blefe/limp-shove encolhe LINEAR pelo discount; o VALOR fica intacto).
   Efeito zero + LOG do intent (`OVERLAY_INTENT`/`ICM_INTENT` no contrato). Regras determinísticas
   mantidas (bot zera iso wide/pune QQ+/AK; amigo sem exploit). **PENDENTE-S0** (só a magnitude).
5. **(iii) `unknown` = Lei do Field**: eixo do BLEFE = station (iso de blefe OFF vs desconhecido,
   combo não-valor); eixo do VALOR = base (premium/value_mid mantêm o iso). **RESOLVIDO.**

## Notas de desenho (mantidas)
- **(ii)** a linha 100bb do SB soma 0,99 (o "—" = sem all-in) — fica VERBATIM; o amostrador normaliza.
- `bb_check_behind`/`sb_raise_defense`/`sb_limp_call_capped` são **flags de roteamento**, não
  distribuições — a defesa BB×open e o pós-flop limpado vivem em outros módulos.

## PENDENTE restante
- **PENDENTE-S0 (magnitudes contínuas)**: quanto o iso alarga vs station / encolhe vs nit, o
  tamanho da armadilha vs maníaco, e o crossover em que o VALOR começa a encolher no ICM de bolha.
  Hoje = efeito zero + intent logado; aguardam número da Camille.
- **Base combo-a-combo do cap.16**: a fronteira fina de `value_mid` (quais combos exatos) e os
  pontos de continuação por combo, quando o guia for ingerido — refinam o que hoje é derivado.
- **Pós-flop §6 — ramo [S0]**: `limped_bb_ip(..., sb_checked=False)` devolve fold como PLACEHOLDER
  (fold-to-flop-bet em pote limpado).

## O que falta (roadmap)
- **Integração no advisor em sombra**: ligar `decide_blindwar` ao replay sem tocar a decisão viva
  (sidecar de log), conforme §8. As stats do §7 (SB limp%, limp-fold%, fold to iso, BB iso%; auto
  ≥100 mãos; tag manual = autoridade) ainda precisam ser fiadas ao HUD/field_stats.
- **Auditor de replay (§8)**: ferramenta que roda a sombra sobre as mãos e confere a frequência
  observada por (spot × stack × perfil) contra a distribuição-alvo.
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum entre
  squeeze, 3bet e blind war (hoje DUPLICADAS de propósito — dívida técnica declarada).

## Perguntas para a Camille (restantes)
1. **Magnitudes contínuas (PENDENTE-S0)**: tens número p/ o alargamento do iso vs station, o
   encolhimento vs nit, o tamanho da armadilha do SB vs maníaco, e o crossover do VALOR no ICM?
   Hoje estão neutros (efeito zero) com o intent logado.
2. **Base combo-a-combo**: a fronteira fina de `value_mid` (p.ex. 66-77 entram? AQo vs só AQs?) e
   os pontos de continuação por combo do cap.16, p/ substituir o que hoje é derivado do solver.
