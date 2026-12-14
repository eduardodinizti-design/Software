# Blind War do Henrique (SB×BB) — Fundação v1 (2026-12-13)

Motor de **blind war** (SB vs BB, folded to the blinds) construído como **módulo de frequência
EM SOMBRA e STANDALONE**, espelhando os motores de squeeze v3 e 3bet v1. **Impacto em decisão =
ZERO**: nada aqui está fiado no cérebro vivo (`preflop_advisor`, `operar_mesa`, `table_advisor`,
`*_exploit`, `postflop_*`, `sizing`, `tag_live`). É a fundação auditável; a integração no advisor
(em sombra) e o auditor de replay (§8) são passos posteriores, sob homologação — lei do projeto:
"nunca armar até green".

Branch: `next/blindwar-v1-1213` (worktree `C:\NVT_NEXT\wt-blindwar-v1`, de `origin/main`).

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `blindwar_policy.py` | §2/§3/§4 tabelas-mãe SOLVER + interpolação, §1 (iso size, lei dos 40%, breakeven), §5 ramos de continuação, primitivas (sampler/migração/ICM), contrato `decide_solve` | `test_blindwar_policy.py` — 17 |
| `blindwar_overlay.py` | §7 overlay de perfil (HUD/tags), §8 ICM-bolha, contrato `decide_blindwar` | `test_blindwar_overlay.py` — 15 |
| `blindwar_postflop.py` | §6 pós-flop (pote limpado vs isolado, heurística) | `test_blindwar_postflop.py` — 13 |
| **Total** | | **45 verdes** |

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
- `source='construcao'`: ramos de continuação §5 e as magnitudes bounded do overlay §7.
- `source='heuristica'`: todo o §6.
- **NÃO inventamos** frequência combo-a-combo que a spec não deu (ver Pendências/PENDENTE).

## Divergências que tive de decidir (registradas para a Camille)
1. **`value_mid` do §5 (`_VALUE_MID`)**: a spec diz "pares médios+ e broadways fortes pagam" mas
   **não enumera**. Aproximei `88-JJ + AQ(s/o)/AJs/KQs` como **construção**. `premium` (QQ+/AK) é
   a enumeração explícita da spec (§7). **Marcado PENDENTE.**
2. **Fatias das continuações §5** (`bb_vs_limp_raise`/`bb_vs_limp_shove`): a spec dá só o
   comportamento (topo paga, blefe folda, AA nunca folda). Os splits (ex.: premium call 0,60 /
   all_in 0,40; value_mid call 0,60 / fold 0,40 vs limp-raise, call 0,70 vs limp-shove) são
   **construção** — honram a direção (priced-in paga mais largo), mas os números são meus.
   **Marcado PENDENTE.**
3. **Magnitudes do overlay §7** (`ISO_WIDEN_STATION=0,15`, `ISO_SHRINK_NIT=0,08`,
   `TRAP_FROM_FOLD_MANIAC=0,12`, `TRAP_TO_AGGRO_MANIAC=0,10`): as regras são duras (bot zera iso
   wide, station alarga, nit encolhe um degrau, maníaco arma); as **magnitudes** são S0/construção.
   **Marcado PENDENTE.**
4. **Rampa de ICM "encolhe primeiro"** (`apply_bubble_icm`): modelei o limp-shove/iso-de-blefe
   caindo com rampa 2× e o valor (premium) só acima de `discount>0,5` — modelo de construção, não
   número da spec.
5. **Regime de comprometimento por stack**: expus dois sinais — `is_whole_stack_decision` (o iso
   de ref comprometeria o efetivo, dispara só ultra-curto ~≤8bb) e `limp_shove_live` (o limp-shove
   existe na tabela §4, vivo a ≤~40bb). A spec ancora "25bb"; a **fronteira fina** é PENDENTE.
6. **`unknown` = base (solve)**: sem dado, não aplico overlay (o blefe/iso base já é o solve). Note
   que a spec diz "SB desconhecido" em alguns ramos ≈ station para o BB atacar; mantive conservador
   (base) e deixo o alargamento explícito só sob tag `station`.
7. **`bb_check_behind`/`sb_raise_defense`/`sb_limp_call_capped`**: são **flags de roteamento**, não
   distribuições — a defesa BB×open e o pós-flop limpado vivem em outros módulos; aqui só o desconto
   "raise do SB = topo" e o marcador "capado".

## O que falta (roadmap)
- **Base combo-a-combo do cap.16**: substituir `_VALUE_MID` e os splits de continuação (pendências
  1-2) pelas frequências publicadas por combo quando a base do guia for ingerida.
- **Integração no advisor em sombra**: ligar `decide_blindwar` ao replay sem tocar a decisão viva
  (sidecar de log), conforme §8. As stats do §7 (SB limp%, limp-fold%, fold to iso, BB iso%; auto
  ≥100 mãos; tag manual = autoridade) ainda precisam ser fiadas ao HUD/field_stats.
- **Auditor de replay (§8)**: ferramenta que roda a sombra sobre as mãos e confere a frequência
  observada por (spot × stack × perfil) contra a distribuição-alvo.
- **Pós-flop §6 — ramo [S0]**: `limped_bb_ip(..., sb_checked=False)` devolve fold como PLACEHOLDER;
  a frequência de fold-to-flop-bet em pote limpado é PENDENTE.
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum entre
  squeeze, 3bet e blind war (hoje DUPLICADAS de propósito — dívida técnica declarada).

## Perguntas para a Camille
1. **`value_mid` do §5** (pendência 1): "pares médios+ e broadways fortes" = exatamente quais
   combos (88+? 66+? AQo entra? KQs/KJs?)? Preciso da enumeração do cap.16 para tirar o PENDENTE.
2. **Fatias de continuação** (pendência 2): a 100bb vs limp-raise, o premium (QQ+/AK) mistura
   call/jam em que proporção, e o value_mid paga que % (hoje 0,60)? A 25bb vs limp-shove, o
   value_mid tem call-off de quanto (hoje 0,70)?
3. **Fronteira do regime de comprometimento** (pendência 5): "25bb = decisão de stack inteiro" é um
   corte duro em 25bb, ou uma rampa (ex.: a partir de 30-35bb o limp-shove já pesa)? E a magnitude
   do alargamento do iso vs station / encolhimento vs nit (pendência 3) tem número no guia?
