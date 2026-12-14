# Sidecar de sombra do BLIND WAR (BB×SB) — 2026-12-14 (TRAVA 2a, Camille)

Padrão do SQUEEZE, endurecido. SOMBRA, impacto ZERO; nada armado.

## O que faz
Em batalhas de blind BB×SB (hero no BB), registra a POLÍTICA (`mix`), a ação amostrada sob
semente, a semente e os overlays, em `logs/shadow/blindwar.jsonl`. Dois sub-casos:

| subtype | gatilho | o que registra |
|---|---|---|
| `bb_vs_sb_limp` | SB completou o limp (~1bb) | política + **banda de iso 3–4× indexada por stack** ao lado do size atual (complemento 2) |
| `bb_vs_sb_raise` | SB RAISOU (>1.1bb) | política do **NÓ PRÓPRIO solver "BB vs raise do SB"** (complemento 1, EXPORTADO) + `motor_mix_generico` ao lado |

`recommended`/`mix`/`sizing` nunca tocados. Quando o spot é da família mas o motor não opina,
grava `kind='abstention'` (mapa de cobertura) — ver abaixo.

## Complementos da Camille — EM SOMBRA (não armados)
- **(2) Banda de iso 3–4× indexada por stack** — `iso_band(stack)`: 25/40bb → 3,0–3,5× ;
  100bb → 3,5–4,0× ; interpola entre 40 e 100. Logada em `iso_band_shadow` AO LADO do
  `size_atual_bb` do motor. É só o que o iso TERIA; **não arma size**.
- **(1) Nó próprio "BB vs raise do SB"** — **EXPORTADO** (Camille 14/12). Fonte VERBATIM:
  `cap16_blind_war/solver_preflop_SB_vs_BB_pct_das_maos`, linha "BB contra o raise do SB",
  proveniência SOLVER (chip EV). Colunas = stack efetivo **25 / 40 / 100 bb** (bucket mais
  próximo). O nó **substitui** a defesa genérica NESSE sub-caso; a genérica do motor fica em
  `motor_mix_generico` para medir divergência. Tabela (`—` = ação **OMITIDA** naquele stack,
  NULO, nunca inventada nem redistribuída):

  | ação | 25bb | 40bb | 100bb |
  |---|---|---|---|
  | Fold | 3% | — | 28% |
  | Call | 84% | 87% | 60% |
  | 3bet | 7% | 13% | 12% |
  | All-in | 6% | — | — |

  Se o stack for desconhecido (sem coluna p/ bucketizar), cai na defesa genérica com
  `node_source.status='STACK_DESCONHECIDO'` — sem inventar coluna.

## Abstenção = MAPA DE COBERTURA (complemento Camille 14/12)
Quando o spot É da família BB×SB mas o motor NÃO tem opinião acionável (`status≠ADVICE`,
`recommended=None`, `mix` vazio), o sidecar grava `kind='abstention'` com o **motivo**, o
subtype, stack e cartas — e, no `bb_vs_sb_raise`, o `node_referencia` solver (o solver cobre
mesmo onde o motor cala). Fora da família: **silêncio** (não floodar). O auditor conta as
abstenções por motivo/subtype **separadas** da estatística política×realizada (não a poluem).

## Arquivos
| Arquivo | Papel |
|---|---|
| `blindwar_shadow.py` | sidecar puro; FAIL-CLOSED **contado**; `classify_blindwar`, `iso_band` |
| `blindwar_shadow_audit.py` | realizada×política por subtype + cobertura (iso-band, nó próprio) + **mapa de abstenções** + erros |
| `test_blindwar_shadow.py` | 22 testes: detecção, iso-band, **nó próprio verbatim** (25/40/100, `—`=nulo), **abstenção**, **invariância**, **fail-closed contado**, auditoria |
| `preflop_advisor.py` | hook único em `advise_from_reading`, guarded `PYTEST_CURRENT_TEST` |

## Endurecimento
- **Flag própria**: `NVT_BLINDWAR_SHADOW` (default ON).
- **FAIL-CLOSED contado**: `error_count()` + registro `kind='blindwar_shadow_error'` no log;
  o audit conta `errors_persisted`. Nunca propaga.
- **REPLAY DE INVARIÂNCIA**: decisão viva (`recommended`/`mix`/`sizing`) byte-idêntica com e
  sem o sidecar, nos dois sub-casos.

## Homologação
Sessão viva (sombra ON) → `python blindwar_shadow_audit.py` → relatório p/ a Camille.
