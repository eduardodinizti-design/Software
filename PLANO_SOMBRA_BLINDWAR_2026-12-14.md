# Sidecar de sombra do BLIND WAR (BB×SB) — 2026-12-14 (TRAVA 2a, Camille)

Padrão do SQUEEZE, endurecido. SOMBRA, impacto ZERO; nada armado.

## O que faz
Em batalhas de blind BB×SB (hero no BB), registra a POLÍTICA (`mix`), a ação amostrada sob
semente, a semente e os overlays, em `logs/shadow/blindwar.jsonl`. Dois sub-casos:

| subtype | gatilho | o que registra |
|---|---|---|
| `bb_vs_sb_limp` | SB completou o limp (~1bb) | política + **banda de iso 3–4× indexada por stack** ao lado do size atual (complemento 2) |
| `bb_vs_sb_raise` | SB RAISOU (>1.1bb) | política da defesa genérica BB×open + **pendência do 4º nó** (complemento 1) |

`recommended`/`mix`/`sizing` nunca tocados.

## Complementos da Camille — EM SOMBRA (não armados)
- **(2) Banda de iso 3–4× indexada por stack** — `iso_band(stack)`: 25/40bb → 3,0–3,5× ;
  100bb → 3,5–4,0× ; interpola entre 40 e 100. Logada em `iso_band_shadow` AO LADO do
  `size_atual_bb` do motor. É só o que o iso TERIA; **não arma size**.
- **(1) 4ª tabela solver "BB vs raise do SB"** — DECISÃO da Camille ainda **NÃO exportada**.
  O sidecar NÃO inventa a distribuição desse nó (LEI: nunca inventar range). Loga a defesa
  GENÉRICA BB×open que o motor usa hoje e marca `pending_own_node = PENDING_EXPORT`. Quando
  a 4ª tabela for exportada, o nó próprio entra e o sidecar passa a logá-lo. **PENDÊNCIA
  NOMEADA**, não suavizada.

## Arquivos
| Arquivo | Papel |
|---|---|
| `blindwar_shadow.py` | sidecar puro; FAIL-CLOSED **contado**; `classify_blindwar`, `iso_band` |
| `blindwar_shadow_audit.py` | realizada×política por subtype + cobertura dos 2 complementos + erros |
| `test_blindwar_shadow.py` | 13 testes: detecção, iso-band, pendência, **invariância**, **fail-closed contado**, auditoria |
| `preflop_advisor.py` | hook único em `advise_from_reading`, guarded `PYTEST_CURRENT_TEST` |

## Endurecimento
- **Flag própria**: `NVT_BLINDWAR_SHADOW` (default ON).
- **FAIL-CLOSED contado**: `error_count()` + registro `kind='blindwar_shadow_error'` no log;
  o audit conta `errors_persisted`. Nunca propaga.
- **REPLAY DE INVARIÂNCIA**: decisão viva (`recommended`/`mix`/`sizing`) byte-idêntica com e
  sem o sidecar, nos dois sub-casos.

## Homologação
Sessão viva (sombra ON) → `python blindwar_shadow_audit.py` → relatório p/ a Camille.
