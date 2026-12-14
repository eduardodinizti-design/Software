# C-bet em POSIÇÃO (BTN×BB) do Henrique — Fundação v1 (2026-12-13)

Motor de **c-bet em posição** construído como **módulo de frequência EM SOMBRA e STANDALONE**,
espelhando os motores de squeeze v3 e de 3bet. **Impacto em decisão = ZERO**: nada aqui está
fiado no cérebro vivo (`preflop_advisor`, `operar_mesa`, `table_advisor`, `postflop_*`,
`sizing`, `tag_live`, `*_exploit`). É a fundação auditável; a integração no advisor (em sombra)
e o auditor de replay (§8) são passos posteriores, sob homologação — lei do projeto: "nunca
armar até green".

Branch: `next/cbet-ip-v1-1213` (worktree `C:\NVT_NEXT\wt-cbet-ip-v1`, de `origin/main`).

## Arquivos
| Arquivo | Papel | Testes |
|---|---|---|
| `cbet_ip_policy.py` | §1 matemática/SPR, §2 regra-mãe (classe+textura), §3 ajustes por stack, §4 enfrentar check-raise, §5 enfrentar donk, §7 overlay de perfil, §8 ICM, primitivas, contrato `decide_cbet` | `test_cbet_ip_policy.py` — 39 |
| `cbet_ip_turnriver.py` | §6 turn/river (heurística): 2º/3º barril, check-raise no turn | `test_cbet_ip_turnriver.py` — 15 |
| **Total** | | **54 verdes** |

## Doutrina
Política = **distribuição** de ações por (textura × classe × SPR × perfil), nunca veredito puro.
O motor **amostra** a distribuição e **registra** `{distribution, action, seed}` para auditoria
de frequência POR TEXTURA no replay. Amostrador determinístico por semente (`sample_action`),
convergência verificada ~30k ±0,02. Ação pura só onde o solve é puro.

## Mapa §1–§8 → código
- **§1 Matemática/SPR** → `SPR_SINGLE_RAISED` (25→~4, 40→~6,5, 100→~14) + `spr_single_raised`;
  `CBET_BLUFF_BREAKEVEN` (33%→25% fold, 66%→40%) + `cbet_bluff_breakeven`. `source='guia'`.
  O plano de ruas nasce do SPR (TP sozinho a 100bb vira bluff catcher).
- **§2 Regra-mãe (SOLVER 40bb)** → `CLASS_TABLE_40` (15 classes, check/35%/55%) e
  `TEXTURE_TABLE_40` (6 texturas). **Transcrição LITERAL** do solve. `source='solver'`.
  Funções `class_distribution` / `texture_distribution` (normalizam as linhas que não somam 1,0).
  Papéis em `class_role` (value/draw/middle) e `class_is_bluff`.
- **§3 Ajustes por stack** → `CLASS_TABLE`/`TEXTURE_TABLE` por 25/40/100 derivadas da base 40 por
  transforms documentados: 25bb `_transform_25` (big→small, "quase sempre 33%", `construcao`);
  100bb `_transform_100` (meio→check, dois sizes 33%/75%, `heuristica`). `SIZE_PCT_BY_STACK`
  (33/55/75) + `size_pct`. `BB_RESPONSE_TO_33_AT_25` (call 39 / raise 4 / fold 57, `solver`).
  `source_for_stack` marca a proveniência por ponta.
- **§4 Enfrentar check-raise** → `BB_CHECKRAISE_FREQ` (13-22%, `solver`), `BB_XR_SIZE_MULT`
  (4× vs 35%, 3,3× vs 55%, `solver`), `role_vs_checkraise` / `facing_checkraise`,
  `VALUE_XR_CONTINUE` (jam/call pelo stack; a 25bb só call-off). `source='construcao'`.
- **§5 Enfrentar donk** → `role_vs_donk` / `facing_donk` (raise topo+combo draw, call TP bom+
  draws, ar folda). `source='construcao'` (papel da spec; fatias de mistura são construção).
- **§6 Turn/River** → `cbet_ip_turnriver.py`: `turn_second_barrel`, `river_bet`,
  `turn_checkraise_response` (TP bluff catcher pelo preço, 2P+ continua). `source='heuristica'`.
- **§7 Overlay de perfil** → `apply_profile_overlay` (station corta blefe de ar; nit expande
  blefe em seco/alto; maniac reduz blefe + meio checa; reg/bot/friend/unknown = base) + ramos de
  perfil em `role_vs_checkraise` (station aperta pro fold; maniac amplia call).
- **§8 Contrato + ICM** → `decide_cbet` (distribuição → overlay §7 → ICM §8 → sorteio → log);
  `apply_icm_discount` (encolhe a c-bet, **blefe sai primeiro** via rampa dupla).

## Proveniência (§9)
- `source='solver'`: regra-mãe 40bb (classe/textura), resposta do BB a 33% a 25bb, freq/sizes
  do check-raise do BB (cap.6).
- `source='guia'`: SPR por stack e breakeven por size (cap.1).
- `source='construcao'`: transforms de 25bb, papéis §4/§5, composição jam/call do valor.
- `source='heuristica'`: transform de 100bb e TODO o §6 (turn/river), conforme a spec declara.
- **NÃO inventamos** frequência que a spec não deu (ver Divergências/Pendências).

## Divergências que tive de decidir (registradas para a Camille)
1. **Regra de combinação CLASSE × TEXTURA** (§2): a spec dá os DOIS eixos (dist por classe e
   dist por textura) mas NÃO a regra de como combiná-los num único número. Em `decide_cbet` usei
   **mistura 50/50** quando a textura é dada — **construção, PENDENTE**.
2. **Transform de 25bb** (`BIG_TO_SMALL_25=0.80`): a spec dá o AGREGADO (~77% c-bet, quase sempre
   33%) mas NÃO a tabela por classe a 25bb. Movi 80% do `big` para `small` (preservando a c-bet
   total da classe); **não forcei o agregado 77% por classe** p/ não inventar. **PENDENTE.**
3. **Transform de 100bb** (`MID_TO_CHECK_100=0.30`): a spec diz "o meio vai muito mais pro check"
   e "dois sizes 33%/75%", sem número. Movi 30% da aposta do MEIO para check e troquei o size do
   `big` de 55%→75%. **Heurística, PENDENTE.**
4. **Fatias de mistura de §4/§5**: `VALUE_XR_CONTINUE` (jam/call 0/100 a 25bb; 35/65 a 40;
   50/50 a 100) e os 85/15 do donk são **construção** (a spec dá o papel, não a frequência).
5. **Equity de bluff-catch do TP no check-raise do turn** (`TP_BLUFFCATCH_EQUITY=0.30`): a spec
   (cap.14, sem solve) diz "decide pelo preço"; usei 30% como equity grossa do TP vs o range de
   check-raise. **Heurística, PENDENTE.**
6. **Classes de BLEFE** (`BLUFF_CLASSES` = a_high/two_overcards/air/gutshot): a spec diz "blefe
   bom tem overcard ou backdoor" — mapeei por classe de mão, não por backdoor explícito (o feltro
   não nos dá backdoor de forma confiável ainda). Construção.
7. **`friend` = base (sem delta de exploit)**: a spec diz "sem c-bet de exploit; Suprema =
   anticolisão". Implementei friend como distribuição-BASE (nenhuma expansão/corte de blefe). A
   anticolisão FORTE (give-up/pot-control total vs o amigo) NÃO foi fiada aqui — **PENDENTE**.
8. **`unknown` = base** (não station): aqui a c-bet-base já é definida pelo solve; tratar como
   base é conservador (não expandir blefe sem dado), diferente do squeeze (lá unknown=station).

## O que falta (roadmap)
- **Base por combo/board do guia**: substituir os transforms de 25/100bb e as misturas de §4/§5
  por frequências publicadas quando a base do guia (116 pág / corpus) for ingerida — resolve as
  pendências 1-5.
- **Regra classe×textura**: trocar a mistura 50/50 pela regra real do solve (provável: a textura
  define o range, a classe define a ação dentro dele).
- **"Valor mais grosso/mais fino" (station) e "valor afina" (nit)**: são a nível de RANGE (quais
  combos entram), não de frequência — ficam PENDENTE até a camada de range.
- **Anticolisão do friend na Suprema**: fiar o give-up/pot-control (pendência 7).
- **Integração no advisor em sombra** + **auditor de replay (§8)**: rodar a sombra sobre as mãos
  e conferir a frequência observada por (textura × classe × perfil) contra a distribuição-alvo,
  sem tocar a decisão viva (sidecar de log).
- **Refatorar as primitivas** (`sample_action`, overlay, ICM) para um `freq_policy.py` comum
  entre squeeze / 3bet / c-bet IP (hoje duplicadas de propósito — dívida técnica declarada).

## Perguntas para a Camille
1. **Combinação classe × textura** (pendência 1): a textura DEFINE o range e a classe a ação
   dentro dele (eixos independentes que se multiplicam), ou a regra-mãe por classe JÁ é
   condicionada à textura no solve? Hoje misturo 50/50 — confirma ou me passa a regra?
2. **Tabela por classe a 25bb e a 100bb** (pendências 2 e 3): tens os números do solve por classe
   nessas pontas, ou a construção (25: big→small ~80%; 100: meio→check ~30% + big=75%) serve como
   âncora até a ingestão do guia?
3. **Equity de bluff-catch do TP vs check-raise no turn** (pendência 5): 30% é razoável como
   corte de preço, ou o cap.14 dá um número/limiar por textura que eu deva usar?

---

## COMPLEMENTO — Homologação Camille (2026-12-14)

A Camille homologou a fundação com ajustes, incorporados como COMPLEMENTO (vale integral, sem
recomeço), um commit por bloco. Testes: **67 verdes** (52 policy + 15 turn/river).

### Decisão 1 — classe × textura MINERADA da base (resolve a pendência 1)
Minerados os 120 exemplos do cap.2 do guia (`wt-guia-base/guia_base/exemplos_posflop.jsonl`,
leitura cross-worktree). `CBET_CELL_EMPIRICAL`: **56 de 90 células** classe×textura com cobertura
= frequência empírica média (`source='guia_empirico'`, `n` por célula). As **34 sem cobertura**
usam a mistura 50/50 das marginais (fallback RATIFICADO). `decide_cbet` registra `cell_source`
e `cell_n`.

### Decisão 2 — 25bb por classe empírico (resolve a pendência 2)
`CBET_25_EMPIRICAL`: **12 de 15 classes** com cobertura nos exemplos de 25bb substituem a coluna
25bb da tabela-mãe pelo empírico. As **3 sem cobertura** (two_pair, flush_draw, mid_pair_draw)
mantêm o transform big→small como fallback. `stack25_source()` expõe a proveniência.

### Decisão 3 — 100bb
- Size grande **75% a 100bb = RATIFICADO**.
- `MID_TO_CHECK_100` (meio→check 30%) = **placeholder construção, PENDENTE-lab** (mantido/marcado).
- Equity do TP como bluff-catcher vs check-raise de turn = **PENDENTE-lab, sem número ratificado**:
  `TP_BLUFFCATCH_EQUITY=None`; `turn_checkraise_response` devolve `role='bluffcatch_pending'` +
  distribuição NEUTRA 50/50 + flag `pending`; só decide pelo preço com HIPÓTESE explícita de equity.

### Transversal
- **(i) Magnitudes contínuas = placeholder NEUTRO (efeito zero) + LOG, PENDENTE-S0**:
  `NIT_BLUFF_EXPAND=0.0`, `MANIAC_MID_TO_CHECK=0.0`, `ICM_RAMP_ACTIVE=False`. O overlay/ICM
  devolve a distribuição inalterada mas LOGA o efeito pretendido (`intended`/`intended_cut`,
  `pending='S0'`) para o S0/auditor calibrar. As **regras DETERMINÍSTICAS seguem**: station corta
  blefe de ar; friend = base; station aperta vs check-raise; maniac amplia call vs check-raise.
- **(ii) Linha de solver que soma 0,99 fica VERBATIM**; o amostrador/`_normalize` normaliza no uso.
- **(iii) UNKNOWN (Lei do Field do Cash portada)**: eixo do BLEFE = station (c-bet de blefe OFF vs
  desconhecido, determinístico); eixo do VALOR = base. `unknown` saiu de `_BASE_PROFILES`.

### Pendências restantes (pós-homologação)
- **PENDENTE-lab**: equity do TP vs check-raise de turn (decisão 3); `MID_TO_CHECK_100` a 100bb.
- **PENDENTE-S0**: magnitudes contínuas de overlay/ICM (nit expand, maniac cut/mid, rampa de ICM)
  — hoje neutras + logadas, aguardam calibração pelo banco/S0.
- **PENDENTE (range, não frequência)**: "valor mais grosso/fino" (station) e "valor afina" (nit).
- **PENDENTE**: anticolisão FORTE do friend na Suprema (give-up/pot-control) — hoje friend=base.
- **Células/classes de baixa cobertura** (n=1, ex.: straight_plus×paired, set/straight a 25bb):
  empíricas porém ruidosas — marcadas com `n` para o auditor ponderar; recalibrar com mais base.
