# RELATÓRIO — Linha de base da DECISÃO do Henrique (2026-12-11) · TRILHO A

**De:** Claude · **Para:** Camille/Eduardo · **Natureza:** primeira entrega do projeto cuja métrica é **DECISÃO**, não infraestrutura. Cumpre o Trilho A da ordem da Camille.

## Método (pelo FONTE, offline, READ-ONLY)
- Ferramenta: `replay_suprema_raw.replay()` — reproduz a decisão VIVA exata (mesmo `SupremaRouter` + `make_on_state` + SpotGate + `decide_and_plan`) **sem Frida, sem SSL, sem clique**.
- Entrada: **3 sessões reais gravadas** — `fixtures/bloco0_session2/suprema_session2_net.jsonl`, `research/suprema_cocos/fixtures/raw_2026-11-21_sessao.jsonl`, `.../hands_2011.jsonl`.
- Volume: **277 eventos → 9 decisões** (6 pré-flop, 3 flop). **`erros_feed=0`, `erros_decide=0`** (nada quebrou no decode).
- Reprodução: `PYTHONPATH=<repo> python scratchpad/baseline_decisao.py <os 3 jsonl>` (driver em anexo).

## RESULTADO-CABEÇALHO (o mais importante)
**100% das 9 decisões vêm com a caveat `EXPLORATORY_NOT_FOR_EXECUTION`.** O próprio cérebro declara que **nenhuma** dessas decisões em mesa real está pronta para execução. As causas NÃO são de lógica (o cérebro decide, e com 0 abstenção) — são de **DADO e COBERTURA**. É exatamente aqui que está o "Henrique tem que jogar melhor": não é remendo de clique, é **o que o cérebro tem para pensar**.

## As 9 decisões (spot → ação)
| # | sessão | street | pos | mesa | hero | stack | ação | nota |
|---|--------|--------|-----|------|------|-------|------|------|
| 0 | bloco0 | preflop | BTN | 4-handed | K6o | ~16bb | **fold** | usa ref 9max (short-handed descoberto) |
| 1 | bloco0 | preflop | UTG+2 | 8-handed | T9o | ~20bb | fold | ok |
| 2 | raw1121 | preflop | UTG+2 | 8-handed | 63s | ~40bb | fold | ok |
| 3 | raw1121 | preflop | UTG+1 | 8-handed | T2o | ~32bb | fold | ok |
| 4 | hands2011 | preflop | BTN | 3-handed | KQo | ~27bb | raise | ok (open), mas usa ref 9max |
| 5 | hands2011 | flop | BTN | 2 opp | KQo (top pair) | — | bet 1/3 | c-bet valor/proteção |
| 6 | hands2011 | flop | BTN | 2 opp | KQo (top pair) | — | **fold** | vs overbet 17.9bb → bluffcatch fold |
| 7 | hands2011 | flop | BTN | 2 opp | KQo (top pair) | — | bet 1/3 | c-bet |
| 8 | hands2011 | preflop | HJ | 6-handed | J7o | ~6bb | fold | Nash shadow (bucket aproximado) |

**Abstenções: 0/9** — a lei "Henrique nunca abstém" sustenta-se no fonte.

## Problemas de DECISÃO, rankeados por impacto (extraídos das caveats reais)

### P-D1 — Referência pré-flop é SHORT-STACK ONLY → stacks médios bucketados/emprestados
Caveats em TODAS as decisões pré-flop: `NVT_REFERENCE_SHORT_STACK_ONLY`, `STACK_BUCKETED_40→40BB`, `STACK_BORROWED_12BB_TO_15BB_HEURISTIC`, `STACK_BUCKETED_19.7→20BB`. O Henrique joga 25–40bb com range **emprestada do short-stack**. É a maior fonte de decisão "não-para-execução".

### P-D2 — SEM ranges short-handed → mesa 3/4-handed usa referência 9max (tight demais)
`TABLE_4HANDED_USING_9MAX_REF` (dec 0), `TABLE_3HANDED_USING_9MAX_REF` (dec 4), `TABLE_6HANDED_USING_9MAX_REF` (dec 8). **Caso concreto suspeito:** dec 0 — **BTN 4-handed, K6o, 16bb → fold**. Short-handed o BTN é muito mais largo; com ref 9max o Henrique **folda demais em mesa curta**. Leak sistemático.

### P-D3 — ICM/PKO não aplicado (inputs de torneio não chegam ao cérebro)
`ICM_PKO_NEEDS_TOURNAMENT_INPUTS` (todo pré-flop) e `ICM_PKO_NOT_APPLIED_POSTFLOP` (todo flop). Em MTT/PKO o Henrique decide **sem ICM** — `players_left`, `places_paid`, `bounty` não são alimentados na decisão, mesmo o percepção existindo.

### P-D4 — Pós-flop é heurístico, sem solver e sem modelo de vilão
`POSTFLOP_HEURISTIC_NO_SOLVER`, `SINGLE_FRAME_NO_VILLAIN_MODEL`, `SPR_PROXY_HERO_STACK`. E o log de cobertura de vilão provou o buraco de plumbing: `villain_stats coverage matched=0/7, db_size=2658` — **o DB tem 2658 perfis mas casou 0 dos 7 assentos** (UIDs da mesa não batem com o DB). O "modelo de vilão" não chega à decisão.

### P-D5 — Agressor inferido, não lido
`AGGRESSOR_INFERRED_UTG+1`, `AGGRESSOR_INFERRED_LJ`. Quem abriu/apostou é **deduzido por heurística**, não lido do estado — fonte de erro de roteamento (vs_open vs vs_3bet etc).

## Trilho A passo 2 — `game_events=0` da Suprema (discriminação)
O replay decodificou **277 eventos reais (moveturn/prompt/gamestart/…) com `erros_decide=0`**. Ou seja: **o decoder FUNCIONA.** Logo o `game_events=0` do monitoramento vivo de hoje é **consistente com MESA OCIOSA** (sem mão sendo distribuída / Henrique não sentado em mão ativa), **não** um gap de decode. Confirmação final exige uma mesa em mão ativa ao vivo pelo fonte (depende do Eduardo estar numa mesa rodando).

## Lacuna EV × decisão (packs)
A comparação formal decisão×EV de referência fica **prejudicada na origem**: os packs de referência **não cobrem** a maioria desses spots no stack e tamanho-de-mesa reais (são short-stack / 9max). A "divergência" já está na própria **cobertura** (P-D1, P-D2). Comparação EV ponto-a-ponto só faz sentido depois que a cobertura existir.

## Recomendação (DECISÃO, para a Camille priorizar — nada de infra)
1. **P-D2 primeiro** (maior EV, menor custo): ranges **short-handed** (6/4/3-handed) — hoje mesa curta folda demais. Caso-teste pronto: dec 0 (K6o BTN 4-handed 16bb).
2. **P-D1**: estender a referência pré-flop para **stacks médios (25–40bb)** — fim do "emprestado do short-stack".
3. **P-D3**: **cabear os inputs de torneio** (players_left/places_paid/bounty) na decisão (percepção já existe; falta plumbing até o cérebro).
4. **P-D4**: cabear `villain_stats` até a decisão (hoje matched=0/7) — resolve o "sem modelo de vilão".
5. **P-D5**: ler o agressor do estado em vez de inferir.

## Anexos / reprodutibilidade
- Driver: `scratchpad/baseline_decisao.py` (+ `baseline_dump.json` com as 9 decisões completas).
- Sessões: os 3 `.jsonl` acima.
- Comando: `PYTHONPATH=C:/NVT_NEXT/Henrique-Next python scratchpad/baseline_decisao.py <3 jsonl>`
