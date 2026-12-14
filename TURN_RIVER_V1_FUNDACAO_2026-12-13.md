# Linhas de Turn e River do Henrique — Fundação v1 (2026-12-13)

Motor das **linhas pós-flop de turn e river** construído como **módulo de frequência EM SOMBRA
e STANDALONE**, espelhando os motores de squeeze v3 e 3bet v1. **Impacto em decisão = ZERO**:
nada aqui está fiado no cérebro vivo (`preflop_advisor`, `operar_mesa`, `table_advisor`,
`*_exploit.py`, `postflop_*`, `sizing.py`, `tag_live.py`). É a fundação auditável; a integração
no advisor (em sombra) e o auditor de replay são passos posteriores, sob homologação — lei do
projeto: **"nunca armar até green"**.

Branch: `next/turn-river-v1-1213` (worktree `C:\NVT_NEXT\wt-turn-river-v1`, de `origin/main`).

Proveniência da spec: **Guia NVT caps. 7–14**. A estrutura das linhas vem do guia; os exploits
marcados **[S0]** são HIPÓTESES (leaks genéricos), só armam com a população do Eduardo
confirmando.

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `turn_river_lines.py` | §0 mat/preço/MDF/saúde + §1 float + §2 bet vs missed c-bet + §3 probe + §4 delayed (ITEM1); §5 bet-check-bet + §6 três barris + §7 river/WWSF + §8 bluff catcher (ITEM2); overlay §9 + ICM §10 + [S0] + contrato `decide_line` (ITEM3). Primitivas próprias (sampler/normalize/interp). | `test_turn_river_lines.py` — **48** |
| **Total** | | **48 verdes** |

## Doutrina
Política = **distribuição** de ações por LINHA (spot × textura × classe de mão × perfil), nunca
veredito puro. O motor **amostra** a distribuição e **registra** `{distribution, action, seed,
line, source, profile}` para auditoria de frequência no replay. Amostrador determinístico por
semente (`sample_action`), ordem canônica fixa `LINE_ACTIONS` = `(fold, check, call, bet_small,
bet_big, raise, all_in)` — `bet_small` = 33–50% do pote, `bet_big` = 66–100%.

Classes de mão (consistentes entre §§): `air`, `draw`, `marginal` (catcher fraco),
`thin_value`, `value`, `strong` (2P+/set+).

## Mapa §0–§10 → código
- **§0 Matemática/Referências** (cap.1+13+14) → `equity_to_call(bet%)` = `b/(1+2b)` (reproduz as
  âncoras da spec: 33→0,20; 66→0,28; 75→0,30), `mdf(bet%)` = `1/(1+b)` (vs 75% = 0,571 = a
  "defesa teórica 57%"), `HEALTH_RANGES` (WWSF 46–50 / WTSD 27–31 / W$SD 50–55),
  `wwsf_pressure(line)`. `source='guia'`.
- **Limite da árvore (desconto)** → `apply_tree_limit_discount(dist, factor)`: remove `factor`
  da massa de aposta e devolve ao `check`. `TREE_LIMIT_DISCOUNT=0.5`. `source='construcao'`
  (PENDENTE calibrar). Aplicado em `probe_turn` e `delayed_cbet_turn`.
- **§1 Float** (cap.7) → `float_flop` (IP board alto/seco+backdoor/overcard = padrão; OOP só vs
  quem desiste no turn) + ramos `float_turn_check` (ele checa → apostamos 33–50%),
  `float_turn_barrel` (ar folda, par/draw continua), `float_turn_check_raise` (`heuristica` —
  "forte, sem solve": padrão fold). `source='construcao'`.
- **§2 Bet vs missed c-bet** (cap.8) → `bet_vs_missed_cbet` (range largo 33–50% vs o check do
  agressor) + `bet_vs_missed_response` (paga → valor fino/desiste; aumenta → 2P+/combo draw).
- **§3 Probe** (cap.9) → `probe_turn(good_turn=, apply_discount=)` (valor fino/draws/blefes em
  turns bons; desconto da árvore) + `probe_response`.
- **§4 Delayed c-bet** (cap.10) → `delayed_cbet_turn(apply_discount=)` (linha do range MÉDIO;
  desconto da árvore — o solve infla pra ~100%) + `delayed_cbet_response`.
- **§5 Bet-check-bet** (cap.11) → `bet_check_bet_turn` (mão média CONTROLA = check no turn) +
  `bet_check_bet_river` (checou atrás → valor fino; apostou → check, defesa via `bluff_catch`).
- **§6 Três barris** (cap.12) → `tp_barrel_role(spr)` (`guia`: ≤4 jam / ≤7 dois grandes / ≥13
  catcher / 7–13 marginal), `three_barrel_value`, `three_barrel_bluff` (**NUNCA vs pagador** +
  precisa bloqueador/equity), `three_barrel_vs_raise`.
- **§7 River/WWSF** (cap.13) → `river_value` (sizes 66–100% `guia`; valor fino onde o check dele
  mostrou teto) + `river_bluff` (só sem showdown + bloqueador do draw falhado; **mesma escada do
  valor** — blefe em size que o valor não usa é legível).
- **§8 Bluff catcher** (cap.14, 5 regras) → `catcher_priority` (regra 2 ordenação + regra 3
  bloqueadores), `strong_hand_goes_passive` (regra 1), `bluff_catch` (regra 4 MDF é TETO → field
  que blefa pouco folda MAIS; regra 5 **nunca aumenta**, `raise=0`; ramo raise de river encolhe
  pro topo + bloqueador perfeito).
- **§9 Overlay HUD/tags** → `apply_line_overlay` (linhas value/bluff) + `apply_catch_overlay`
  (defesa). DOUTRINA das tags (aplica já, autoridade): **station** mata blefe de barril/river +
  catcher LARGO; **nit** catcher encolhe + §§1–3 expandem; **maníaco** valor acelera + catcher
  largo; **friend** SEM exploit. **Bot** = MEDIDO → no-op até `population_confirmed`.
- **§10 ICM** → `apply_icm_turn_river`: blefe de river SAI primeiro (rampa `2*discount`), catcher
  encolhe (call→fold), valor se mantém. `source='construcao'` (a rampa é modelo).
- **Contrato** → `decide_line(line, dist, line_kind=…)`: overlay → ICM → sorteio → log.

## Proveniência (§9 da doutrina)
- `source='guia'`: equity/MDF/saúde (§0), SPR dos três barris (§6), sizes de river 66–100% (§7).
- `source='construcao'`: a estrutura da linha (quando apostar/pagar/foldar) vem do guia, mas a
  FREQUÊNCIA exata não é publicada; devolvemos o papel da classe de mão + fatias construídas.
  É a maior parte do módulo (float, bet vs missed, probe, delayed, bet-check-bet, blefe de
  barril, river bluff, ordenação de catcher, overlays, ICM).
- `source='heuristica'`: ramo sem solve declarado pela própria spec — `float_turn_check_raise`
  ("forte, sem solve").
Registro por linha em `LINE_SOURCE`.

## Limite herdado da árvore (desconto) — DECLARADO
Solves de 40bb **não têm raise no turn** → o solve empurra a frequência de barril / probe /
delayed c-bet pra ~100% (INFLADA). Aplicamos o desconto (`apply_tree_limit_discount`, metade da
massa de aposta → check) onde a spec manda: **§4 delayed** (explicitamente "é linha do range
médio, não de tudo") e **§3 probe**. O fator 0,5 é ponto médio de julgamento → **PENDENTE**
calibrar com dado de população (ver perguntas à Camille).

## Hipóteses [S0] — OFF até população confirmar
Os [S0] são leaks GENÉRICOS do field, **não-fato**. `S0_HYPOTHESES` lista as 9, todas **default
OFF**; `s0_armed(flag, confirmed)` só devolve True com a flag confirmada pela população. Enquanto
OFF, a adaptação que depende da hipótese é **no-op** (ex.: perfil `bot` = no-op até
`population_confirmed`).

| Flag [S0] | § | Hipótese (leak genérico) |
|---|---|---|
| `float_imprime_cbet_alto_turn_baixo` | §1 | flop c-bet alto + turn c-bet baixo → float imprime |
| `fold_to_bet_apos_missed_cbet` | §2 | agressor que checou folda demais à nossa aposta |
| `checkraise_agressor_raro` | §2 | check-raise do agressor após missed c-bet é raro/forte |
| `fold_to_turn_probe` | §3 | quem checou atrás folda demais ao probe |
| `wtsd_gt35_zero_blefe_grande` | §6 | WTSD > 35% → zero blefe grande (valor mais grosso e fino) |
| `river_bet_apos_bet_bet_valor` | §8 | aposta de river após bet-bet é valor-pesada |
| `wsd_de_quem_aposta_river` | §8 | W$SD de quem aposta o river mede se é só valor |
| `bot_river_grande_so_valor` | §9 | bot que aposta river grande só de valor → catcher encolhe extremo |
| `bot_desiste_turn_float_probe_expande` | §9 | bot que desiste no turn → float/probe expandem |

## O que falta (próximos passos, sob ordem)
1. **Fiação em sombra** no cérebro vivo (ler estado de turn/river → consultar `decide_line` →
   **só logar**, nunca decidir). Hoje STANDALONE.
2. **Auditor de replay** por linha × perfil (fold to float/probe, barrel%, river bet%, W$SD
   ≥100 mãos) — as stats que §9 pede para ligar os [S0].
3. **Calibração** das magnitudes `construcao`/PENDENTE com dado real: fator do desconto da
   árvore (0,5), fatias de `_CATCH_CALL`, os `*0.5` dos overlays, rampa do ICM.
4. **Enumeração de combos por classe de mão** (hoje recebemos a classe pronta; falta o mapa
   board × hole → `air/draw/marginal/thin_value/value/strong`). Vive noutro módulo (textura).
5. **Refatorar primitivas** (`sample_action`/`_normalize`/`_interp`) para um `freq_policy.py`
   comum com squeeze/3bet — dívida técnica declarada.

## Perguntas para a Camille
1. **Desconto do limite da árvore**: o fator 0,5 (metade da massa de aposta inflada migra pro
   check em probe/delayed) é um chute de ponto médio. Existe número do guia/solve de stack maior
   (60/100bb, que TÊM raise no turn) para ancorar quanto o solve de 40bb infla?
2. **"Catcher LARGO" vs station** (§9): a spec diz catcher LARGO contra station, mas um calling
   station que raramente aposta tende a ter range de aposta de VALOR → intuição pediria catcher
   mais estreito. Confirmas que é LARGO porque o station que APOSTA o faz com lixo/draws (range
   de bet largo e fraco), e não o contrário? Modelei LARGO conforme o texto.
3. **Ordenação de bluff-catch** (§8 regra 2): fixei a prioridade `strong > value(TP) >
   thin_value > marginal(2º par) > draw > air`, com +1 por bloqueador de valor. Os cortes de
   call por tier (`_CATCH_CALL`: 1,00/0,90/0,70/0,45/0,15) são construção. Tens as frequências de
   defesa por tier (ou o mapa de quais combos entram no "topo da ordenação") para fechar isso?
