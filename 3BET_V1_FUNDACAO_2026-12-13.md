# Sistema de 3bet do Henrique — Fundação v1 (2026-12-13)

Motor de 3bet construído como **módulo de frequência EM SOMBRA e STANDALONE**, espelhando o
motor de squeeze v3. **Impacto em decisão = ZERO**: nada aqui está fiado no cérebro vivo
(`preflop_advisor`, `operar_mesa`, `table_advisor`, etc.). É a fundação auditável; a
integração no advisor (em sombra) e o auditor de replay (§8) são passos posteriores, sob
homologação — lei do projeto: "nunca armar até green".

Branch: `next/3bet-v1-1213` (worktree `C:\NVT_NEXT\wt-3bet-v1`, de `origin/main`).

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `threebet_policy.py` | §1 matemática, §2 sizing, §3 construção da 3bet, primitivas (sampler/overlay/ICM), contrato `decide_3bet` | `test_threebet_policy.py` — 26 |
| `threebet_defense.py` | §4 enfrentar 3bet, §5 enfrentar 4bet, overlay §7 de defesa | `test_threebet_defense.py` — 17 |
| `threebet_postflop.py` | §6 pós-flop em pote de 3bet (heurística) | `test_threebet_postflop.py` — 12 |
| **Total** | | **55 verdes** |

## Doutrina
Política = **distribuição** de ações por (spot × stack × combo × perfil), nunca veredito puro.
O motor **amostra** a distribuição e **registra** `{distribution, action, seed, stat/tag}` para
auditoria de frequência no replay. Amostrador determinístico por semente (`sample_action`).

## Mapa §1–§8 → código
- **§1.1 Breakeven** → `BREAKEVEN_BLUFF` (33/50/66/75/100 % pote → fold/equity, `source='guia'`)
  + `THREEBET_BLUFF_BREAKEVEN` (puro ~65-70%; com equity ~55%; liga/desliga o blefe por perfil).
  Funções `fold_needed`, `equity_to_call` (interpolam).
- **§1.2 Lei do comprometimento** → `commitment_is_jam(size_bb, eff_stack_bb, cap=0.40)`. Teto
  ~40% do stack efetivo: sized que passa disso vira jam-ou-fold ANTES. Toda decisão de size e o
  `decide_3bet` (colapso sized→all_in) passam por aqui.
- **§1.3 SPR** → `spr_3bet(stack_bb)` (pote ~20bb; SPR ~1,25 a 40bb, ~3 a 100bb, jam ≤25bb).
- **§2 Sizing** → `threebet_size` (3× IP / 4× OOP) e `fourbet_size` (2,2-2,5× IP / 2,5-3× OOP),
  ambos pela lei 1.2. `source='guia'`.
- **§3 Construção da 3bet** → `interpolate_composition` (jam vs sized por posição×stack),
  `bluff_mass`/`OPENER_BLUFF_GATE`, `combo_role_3bet` (value/bluff/call/None). `source='construcao'`.
- **§4 Enfrentar 3bet** → `role_vs_3bet` / `facing_3bet`. `source='construcao'` (AA mix = `'guia'`).
- **§5 Enfrentar 4bet** → `role_vs_4bet` / `facing_4bet`.
- **§6 Pós-flop** → `aggressor_flop` / `caller_flop` (`source='heuristica'`).
- **§7 Overlay de perfil** → `apply_field_overlay` (construção) + ramos de perfil em
  `role_vs_3bet`/`facing_4bet`. Perfis alinhados a `hud_exploit.classify_villain`
  (fish/nit/lag/reg) + rótulos da spec: `bot_overfolder` (EXPANDE blefe — exploit nº1),
  `station`/`fish` (blefe=0), `nit` (blefe ok, valor afina), `maniac` (defesa alarga),
  `reg` (base), `friend` (sem 3bet, sobrepõe tudo).
- **§8 Contrato + ICM** → `decide_3bet` (distribuição → overlay → lei 1.2 → sorteio → log);
  `apply_icm_discount` (encolhe o share, **blefe sai primeiro** via rampa dupla).

## Proveniência (§9)
- `source='guia'`: breakeven §1.1, sizes §2, frequências publicadas (AA 4bet ~60-70%/call;
  QQ/AK jam ~50-60% vs 4bet; blefe deep OOP 10-20%). Usamos o ponto médio das faixas.
- `source='construcao'`: papéis value/bluff/call por banda (§3-§5) e composição jam/sized.
- `source='heuristica'`: todo o §6.
- **NÃO inventamos** frequência que a spec não deu (ver Pendências).

## Divergências que tive de decidir (registradas para a Camille)
1. **Splits jam/sized a 40bb** (`_JAM_SIZED`, banda 35-60): a spec dá só a faixa de ≤35bb
   (jam 70-85%). Para 40bb usei IP 30/70 e OOP 50/50 como **construção** (IP prefere sized;
   OOP metade do valor jama). **Marcado PENDENTE.**
2. **Freq-base do blefe** (`BLUFF_BASE_FREQ=0.15`): a spec só publica massa de blefe para
   deep OOP (10-20%). Usei 0,15 como âncora **em todas as bandas**, com o overlay de perfil
   como verdadeiro controle (overfolder→máximo; station→0). **Marcado PENDENTE.**
3. **Range exato de ≤20bb**: a spec diz "3bet = all-in" mas não enumera o range. Usei um
   núcleo premium (55+/AJo+/ATs+/KQs/AQ) por construção.
4. **Recorte de ~1/3 do VALOR por opener** (§3 "vs UTG encolhe"): apliquei o gate ao BLEFE
   (0 vs UTG), mas **não recortei combos de valor** (a spec não diz QUAIS caem). Pendente.
5. **Rampa de ICM "blefe primeiro"**: modelei blefe caindo em `discount≤0,5` e valor só acima
   — modelo de construção, não número da spec.
6. **`unknown` = base** (não station) na construção de 3bet — diverge do squeeze (lá
   unknown=station); aqui o blefe base já é baixo, então tratar como reg é conservador.
7. **Preço do call de valor-médio vs 4bet** (§5): não há número; exposto como input `price_ok`
   (default fold), com override por perfil maníaco.

## O que falta (roadmap)
- **Base combo-a-combo do guia**: substituir as faixas-médias por frequências publicadas por
  combo quando a base do guia (116 pág / corpus) for ingerida — resolve as pendências 1-4.
- **Integração no advisor em sombra**: ligar `decide_3bet`/`facing_*` ao replay sem tocar a
  decisão viva (sidecar de log), conforme §8.
- **Auditor de replay (§8)**: ferramenta que roda a sombra sobre as mãos e confere a
  frequência observada por (spot × stack × perfil) contra a distribuição-alvo.
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum
  entre squeeze e 3bet (hoje duplicadas de propósito — dívida técnica declarada).

## Perguntas para a Camille
1. **Splits jam/sized a 40bb** (pendência 1): confirma IP ≈30/70 e OOP ≈50/50, ou tens os
   números do guia por combo (ex.: 99-JJ jama X% OOP, QQ+ sized Y%)?
2. **Freq-base do blefe fora de deep OOP** (pendência 2): a âncora 0,15 vale para 20-60bb e
   para IP, ou a massa de blefe muda por banda/posição no guia?
3. **Recorte de valor por opener** (pendência 4): vs UTG, além do blefe sumir, QUAIS combos de
   valor saem do range de 3bet (ex.: AJs/KQs/AQo), ou é só o blefe que cai?
