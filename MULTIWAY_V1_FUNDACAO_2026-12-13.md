# Potes Multiway do Henrique — Fundação v1 (2026-12-13)

Motor de **potes multiway** (3+ jogadores no flop) construído como **módulo de frequência EM
SOMBRA e STANDALONE**, espelhando os motores `squeeze_policy.py` (squeeze v3) e
`threebet_policy.py` (3bet v1). **Impacto em decisão = ZERO**: nada aqui está fiado no cérebro
vivo (`preflop_advisor`, `operar_mesa`, `table_advisor`, `*_exploit`, `postflop_*`, `sizing`,
`tag_live`). É a fundação auditável; a integração no advisor (em sombra) e o auditor de replay
(§9) são passos posteriores, sob homologação — lei do projeto: "nunca armar até green".

Branch: `next/multiway-v1-1213` (worktree `C:\NVT_NEXT\wt-multiway-v1`, de `origin/main`).

## Homologação Camille (13/12) — ajustes incorporados (COMPLEMENTO, vale integral)
- **Bloco 1 — faixas do opener médio/baixo CONFIRMADAS**: 15-30% (médio) e 10-25% (baixo)
  ficam como **construção dentro da faixa do guia** ("check muito"). `OPENER_CBET_FREQ_SOURCE`
  documenta a proveniência por textura (alto/seco=heuristica; demais=construcao).
- **Bloco 2 — monotonicidade dos splits de defesa (INVARIANTE)**: os splits ficam construção,
  mas sob invariante — classe mais forte / posição melhor continuam (não foldam) ≥ classe mais
  fraca / posição pior. `continuation_freq(classe, posição)` = produto de dois fatores ordenados;
  `_defense_split(facing_bet=True)` o usa. Teste dedicado: `test_continuation_freq_monotonicidade`
  (+ `test_defense_split_respeita_monotonicidade_enfrentando_aposta`).
- **Bloco 3 — UNKNOWN de DOIS EIXOS (casa CANÔNICA — Lei do Field do Cash portada)**: no eixo do
  BLEFE, desconhecido = station (blefe puro OFF); no eixo do VALOR, desconhecido = base (joga
  normal). **NÃO é unknown=station inteiro.** Esta é a **regra geral** — as outras famílias
  (squeeze/3bet) estão adotando a MESMA. Em `apply_field_overlay`: `has_unknown and combo_is_bluff`
  zera a agressão (determinístico) e marca `meta['unknown_bluff_axis_off']`; valor é no-op.
- **Transversal (i) — magnitudes CONTÍNUAS neutralizadas (PENDENTE-S0 + LOG)**: o boost do nit
  (0,15), a fração fold→call do maníaco (0,5) e a rampa de ICM **NÃO ganham número**: efeito
  APLICADO = ZERO, número PRETENDIDO guardado só no LOG (`meta['pending_s0']` / `apply_icm_discount(log=...)`),
  status `PENDENTE-S0`. As **regras DETERMINÍSTICAS seguem valendo** (station zera agressão de
  blefe; 2 stations → semiblefe vira valor; friend sem exploit; monstro no meio aperta; unknown
  eixo-blefe OFF). Testes de magnitude atualizados para neutro + regra dura.
- **Transversal (ii)**: sem solver aqui — a regra do 0,99 não se aplica; tudo segue
  heurística/construção.

## Doutrina (por que tudo é HEURÍSTICA, nunca solver)
O **Guia Multiway NVT é HEURÍSTICO**: não existe solver 3-way. As frequências foram construídas
dos **solves HU + ranges HRC + cap.18**. Portanto as frequências são **FAIXAS**, e NADA aqui é
`source='solver'`. Cada número é:
- `source='heuristica'` — veio do guia/cap.18 (uma regra ou uma faixa; usamos o **ponto médio**).
- `source='construcao'` — papel/faixa/split derivado por nós **dentro das faixas** do guia.

Onde o guia **não dá número**, o ponto fica **PENDENTE** e documentado — **não inventamos fora
das faixas**. Política = **distribuição** de ações por (papel × rua × textura × classe × perfil),
nunca veredito puro. O motor **amostra** a distribuição e **registra** `{distribution, action,
seed, meta, errors}` para auditoria de frequência no replay. Amostrador determinístico por
semente (`sample_action`).

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `multiway_policy.py` | §0 matemática, §1 as 5 regras, §2 perfis de range HRC, §3 distribuições por papel/rua, §4 ramos, §5 sizes, §6 situações A-E, §7 torneio, §8 overlay HUD/tags + ICM, §9 erros proibidos + contrato `decide_multiway` + primitivas + homologação Camille (monotonicidade, unknown 2-eixos, magnitudes neutras) | `test_multiway_policy.py` — 50 |
| **Total** | | **50 verdes** |

## Mapa §0–§9 → código
- **§0 Matemática (o fold conjunto governa)** → `joint_fold` (produto dos folds),
  `bluff_breakeven` (s/(s+1) do size), `pure_bluff_viable` (blefe puro só se produto dos folds
  ≥ breakeven — com 2+ vilões quase nunca fecha), `multiway_spr`/`inflated_flop_pot` (pote ~50%
  maior no flop → SPR cai → `commit_early` a ~25bb). `source='heuristica'`.
- **§1 As 5 regras de bolso (predicados/guardas)** → `bet_has_reason` (1: só com motivo),
  `bluff_allowed` (2: semiblefe sim, blefe não), `middle_tightens` (3: o meio aperta),
  `top_pair_is_not_nuts` (4), `sandwich_continue` (5). `source='heuristica'`.
- **§2 Quem chega com o quê (HRC)** → `in_role_range` (opener forte/alto; cold caller CAPADO
  sem AA/KK/AK: 22-JJ/broadways suited/conectores; BB o mais largo) + `caller_has_nuts_potential`
  (sets em board médio). `source='construcao'`.
- **§3 Distribuições por papel/rua** → `opener_distribution` (c-bet 40-55% alto/seco, ~15-30%
  médio; turn 2ª barrela só TP boa+/overpair/2P+/draw forte; river valor 2P+), `caller_ip_distribution`
  (ataca 33-50% quando checam; river valor fino quando checado), `caller_middle_distribution`
  (o mais apertado), `bb_distribution` (check 85-95%; donk 33% só baixo conectado com mão forte).
  `role_distribution` despacha. `source='heuristica'` (freqs) + `'construcao'` (splits de defesa).
- **§4 Os ramos** → `vs_bb_donk` (donk só por nuts → raise só topo, call TP, ar folda; NÃO se
  ataca como missed c-bet), `sandwich_class` (regra 5), `vs_checkraise_mw` (check-raise MW =
  FORTE: TP folda, 2P+/combo com preço continua, blefe nunca), `turn_after_two_calls` (encolhe
  pro valor forte/draw combinado; o meio desiste), `overcall_vs_allin` (overcall pelos ranges,
  nunca por impulso de bounty). `source='heuristica'`.
- **§5 Sizes** → `recommend_size` (proteção/fino 25-33%, valor+draws 50-75%, semiblefe 50-66%,
  river valor 66-100%) + botão do slider dentro da faixa (LEI "sizes pós-flop = slider").
  `source='heuristica'`.
- **§6 Situações-tipo A-E** → `SITUACOES` + `situation_profile` (A: EP no meio, BTN beneficiado;
  B: dois ranges fortes, EP aposta menos; C: valor = 2P+, MP folda mais; D: CO c-bet pequena
  45-55% alto/seco, BB ganha check-raise baixo; E: limpado, TP=valor, 33-50%). `source='heuristica'`.
- **§7 Torneio** → `tournament_short_commit` (SPR 2-3: TP/overpair aposta e vai, draw fraco
  decide no flop), `icm_prefers_check_call` (o meio sofre a pressão do chip leader),
  `pko_overcall_guard` (bounty divide com cobridor maior → nunca pagar só pelo bounty).
  `source='heuristica'`.
- **§8 Overlay HUD/tags + ICM** → `apply_field_overlay` (perfis dos vilões no pote):
  station → blefe puro morre/valor engrossa (`value_thicken`); 1 station mata o
  semiblefe-de-blefe, 2 stations o semiblefe vira valor puro (`semibluff_becomes_value`);
  maníaco → blefe morto/valor defende mais largo (`value_defends_wider`); nit no meio →
  fold extra vs continua=monstro; amigo+Suprema → anticolisão (sobrepõe tudo).
  `apply_icm_discount` (encolhe a agressão, blefe primeiro, massa vira check). `source=
  'heuristica'` (cores/regras) + `'construcao'` (magnitudes bounded e rampa de ICM).
- **§9 Erros proibidos + contrato** → `err_*` + `forbidden_errors` (c-bet automática de HU, TP
  kicker fraco 3 ruas, call no sanduíche com 2º par/gutshot, blefe de river vs dois, ignorar os
  sets do cold caller em board médio, donk "pra ver"). `decide_multiway` (distribuição → overlay
  → ICM → auditoria → sorteio → log). `source='heuristica'`.

## Borda conservadora no field do Eduardo (station)
Lei do Eduardo: o field do Eduardo é recheado de **stations**. A spec manda usar a **borda
conservadora** das faixas (menos blefe, valor mais grosso). O modelo implementa isso em duas
camadas que se reforçam:
1. **§0 explica o porquê**: com station o produto dos folds desaba → `pure_bluff_viable` quase
   nunca devolve `True` para 2+ vilões → o blefe puro é matematicamente morto.
2. **§8 aplica no overlay**: `apply_field_overlay` com `PROFILE_STATION` **zera a agressão de
   blefe** e marca `value_thicken` (size up pela borda alta de §5); com **dois stations** até o
   semiblefe vira valor puro (`semibluff_becomes_value`).

Nas faixas de freq (OPENER_CBET_FREQ etc.) usamos o **ponto médio** do guia como base; a borda
conservadora é obtida pelo overlay/ICM por cima, não recortando a faixa-base (que é a referência
auditável). Isso mantém a base fiel ao guia e a adaptação ao field explícita e reversível.

## Proveniência (§doutrina)
- `source='heuristica'`: tudo o que veio do guia/cap.18 — a matemática §0, as 5 regras §1, as
  freqs §3 (ponto médio das faixas publicadas: c-bet 40-55%, caller stab 33-50%, BB check
  85-95% / donk 33%, D 45-55%, E 33-50%), os sizes §5, as regras dos ramos §4, as situações §6,
  as regras de torneio §7, as cores/regras do overlay §8 e os erros §9.
- `source='construcao'`: os perfis de range §2 (HRC não publica combo-a-combo), os splits de
  defesa (`_defense_split`), as magnitudes bounded do overlay (ex.: boost do nit = 0,15; metade
  do fold→call do maníaco) e a rampa de ICM.
- **NUNCA `source='solver'`** — não existe solver 3-way.

## Divergências/escolhas — estado após homologação Camille (13/12)
1. **Freqs de textura médio/baixo do opener** — **RESOLVIDO (bloco 1)**: CONFIRMADO 15-30% /
   10-25% como construção dentro da faixa do guia.
2. **Splits de defesa** — **RESOLVIDO (bloco 2)**: ficam construção SOB INVARIANTE DE
   MONOTONICIDADE (`continuation_freq`), com teste que verifica o invariante.
3. **Magnitudes contínuas do overlay** (boost do nit 0,15; maníaco 50% fold→call) — **NEUTRO,
   PENDENTE-S0 (bloco i)**: efeito aplicado = 0, número pretendido só no LOG.
4. **Rampa de ICM "blefe primeiro"** — **NEUTRO, PENDENTE-S0 (bloco i)**: `apply_icm_discount`
   não altera a dist; corte pretendido só no LOG.
5. **Classe de mão discreta** (`HAND_*`): o guia fala em "TP boa", "draw forte 8+ outs", "2P+" —
   discretizei em 6 classes. A fronteira exata ("TP boa" vs "TP kicker fraco") fica a cargo do
   classificador de mão a montante; aqui recebo a classe pronta. **PENDENTE (a montante).**
6. **`unknown`** — **RESOLVIDO (bloco 3)**: unknown de DOIS EIXOS (blefe=station, valor=base).
   Casa canônica da regra.

### PENDENTE restante (pós-homologação)
- **S0 — número das 3 magnitudes contínuas** (nit boost, maníaco fold→call, rampa de ICM):
  hoje NEUTRAS+logadas; a S0 homologa os números e liga o efeito.
- **Classificador de mão/textura multiway a montante** (pendência 5): mapear (hole, board) →
  `HAND_*`/`TEX_*` consistente com o guia.
- **Base combo-a-combo** (116 pág / corpus): trocar faixas-médias por freq por combo.

## O que falta (roadmap)
- **Base combo-a-combo**: trocar as faixas-médias por frequências por combo quando a base do guia
  (116 pág / corpus 1826 ex) for ingerida — resolve as pendências 1-2.
- **Classificador de mão multiway**: a montante, mapear (hole, board) → `HAND_*` e textura →
  `TEX_*` de forma consistente com o guia (hoje é input).
- **Integração no advisor em sombra**: ligar `decide_multiway`/`forbidden_errors` ao replay sem
  tocar a decisão viva (sidecar de log), conforme §9.
- **Auditor de replay (§9)**: ferramenta que roda a sombra sobre as mãos multiway e confere a
  frequência observada por (papel × textura × perfil) contra a distribuição-alvo, e conta os
  stats do guia (fold to c-bet MW, donk%, raise MW% ≥100 mãos).
- **Refatorar as primitivas** (`sample_action`, `_normalize`, overlay, ICM) para um
  `freq_policy.py` comum entre squeeze/3bet/multiway (hoje duplicadas de propósito — dívida
  técnica declarada).
- **Costura com o pré-flop**: o `3bet_shove` já EXCLUI multiway — ele é a versão pré-flop desta
  mesma lei. Confirmar que a fronteira pré→pós não deixa buraco (pote 3-way que vira SRP multiway).

## Perguntas para a Camille — RESPONDIDAS na homologação 13/12
1. Freqs de textura médio/baixo do opener → **CONFIRMADO** 15-30% / 10-25% (construção, bloco 1).
2. Splits de defesa por classe → **ficam construção sob INVARIANTE DE MONOTONICIDADE** (bloco 2);
   o número fino por combo entra com a base combo-a-combo.
3. `unknown` no field do Eduardo → **DOIS EIXOS** (bloco 3): blefe=station, valor=base (casa
   canônica da regra; demais famílias adotam igual).

### Aberto p/ a S0 (não bloqueia a fundação)
- Homologar os números das 3 magnitudes contínuas hoje NEUTRAS+logadas (nit boost, maníaco
  fold→call, rampa de ICM) e ligar o efeito.
