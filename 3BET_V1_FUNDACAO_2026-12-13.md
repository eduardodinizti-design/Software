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
| `threebet_policy.py` | §1 matemática, §2 sizing, §3 construção da 3bet, primitivas (sampler/overlay/ICM), contrato `decide_3bet` | `test_threebet_policy.py` — 28 |
| `threebet_defense.py` | §4 enfrentar 3bet, §5 enfrentar 4bet, overlay §7 de defesa | `test_threebet_defense.py` — 17 |
| `threebet_postflop.py` | §6 pós-flop em pote de 3bet (heurística) | `test_threebet_postflop.py` — 12 |
| **Total** | | **57 verdes** (pós-homologação Camille 13/12) |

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

## Homologação Camille (13/12) — incorporada como complemento (não recomeço)
A fundação v1 foi **homologada com ajustes**, aplicados por commit:

**Decisões 3bet**
1. **Split a 40bb** — IP 30/70 **RATIFICADO**; OOP mudou de 50/50 para **60/40 (jam/sized)**:
   a classe jam (99-JJ/AKo/AQ/broadways suited ≈56 combos) supera a sized (QQ+/AKs/Axs parcial
   ≈32). → `_JAM_SIZED[OOP][40]`. **RESOLVIDO.**
2. **`BLUFF_BASE_FREQ=0.15`** confirmado como **placeholder PENDENTE-S0** (só onde nem a
   matemática do §1 nem o overlay pinam; o overlay é o controle real). Mantido e remarcado.
3. **Corte de valor vs UTG** — implementado EXATAMENTE: TT e AJs saem do valor linear deep
   (viram `call` por preço); AQ sai da classe jam a 40bb (vira `call`); blefe=0 (gate, já
   feito); **QQ+/AK intocados**. → `combo_role_3bet`. **RESOLVIDO.**

**Transversais (valem p/ todas as branches)**
- **(i) Magnitudes contínuas** de overlay/ICM **NÃO ganham número**: viraram **placeholder
  NEUTRO** (efeito comportamental zero), marcadas **PENDENTE-S0**, e o efeito que teriam é
  **LOGADO** (`overlay_effects` no registro; `bluff_expand_suppressed`, `icm_cut_suppressed`)
  para a S0 calibrar. As **regras determinísticas de tag seguem valendo** (station/fish→blefe
  0; friend/NVT→sem 3bet).
- **(ii) Linha de solver que soma 0,99** fica **VERBATIM**; `_normalize` reescala no sorteio —
  nunca se "corrige" o dado (nota no `sample_action`).
- **(iii) Lei do Field (unknown)**: no eixo do **BLEFE** unknown = station (blefe OFF vs
  desconhecido); no eixo do **VALOR** = base. Não é unknown=station inteiro. → `FIELD_UNKNOWN`
  em `_ZERO_BLUFF_FIELDS` (afeta só combos de blefe). **Substitui a antiga divergência 6.**

## Pendências remanescentes (pós-homologação)
- **PENDENTE-S0**: as magnitudes de overlay (quanto o overfolder expande) e a rampa de ICM —
  calibradas pela S0 a partir dos efeitos logados.
- **PENDENTE-S0**: `BLUFF_BASE_FREQ=0.15` (decisão 2).
- **Construção (ainda do guia)**: range exato de ≤20bb (núcleo premium 55+/AJo+/ATs+/KQs/AQ
  por construção); preço do call de valor-médio vs 4bet (§5, input `price_ok`, default fold +
  override maníaco).

## O que falta (roadmap)
- **Base combo-a-combo do guia**: substituir as faixas-médias por frequências publicadas por
  combo (116 pág / corpus) — refina a construção e alimenta a calibração S0.
- **Integração no advisor em sombra**: ligar `decide_3bet`/`facing_*` ao replay sem tocar a
  decisão viva (sidecar de log), conforme §8.
- **Auditor de replay (§8)**: roda a sombra sobre as mãos e confere a frequência observada por
  (spot × stack × perfil) contra a distribuição-alvo; consome `overlay_effects` para a S0.
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum
  entre squeeze e 3bet (hoje duplicadas de propósito — dívida técnica declarada).

## Perguntas para a Camille (abertas pós-homologação)
1. **Calibração S0**: qual a fonte/alvo para pinar as magnitudes hoje neutras (expansão do
   overfolder; rampa de ICM) e o `BLUFF_BASE_FREQ` — os efeitos logados bastam, ou vem do guia?
2. **Range de ≤20bb**: confirmas o núcleo premium (55+/AJo+/ATs+/KQs/AQ) ou há enumeração no guia?
3. **Preço do call de valor-médio vs 4bet (§5)**: há um limiar de equity/pote para o default,
   ou mantém como input externo (`price_ok`)?
