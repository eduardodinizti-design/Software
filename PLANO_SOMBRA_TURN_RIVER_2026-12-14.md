# Sombra TURN/RIVER (barris) — 2026-12-14 (TRAVA 2a, Camille)

Sidecar de log em sombra das decisões de **turn (2º barril)** e **river (3º barril)**, no
padrão do squeeze. **IMPACTO ZERO** na decisão viva; nada armado.

## Arquivos
| Arquivo | Papel |
|---|---|
| `turn_river_shadow.py` | sidecar puro: detecta turn/river, registra a decisão de barril, fail-closed contado |
| `turn_river_shadow_audit.py` | replay: política pontual por street/textura, taxa de barril, overlays, exceções engolidas |
| `test_turn_river_shadow.py` | 16 testes — inclui a **prova de invariância** |
| `postflop_advisor.py` | hook único no fim de `advise_postflop`, guarded (`PYTEST_CURRENT_TEST`), fail-closed |

## Padrão do squeeze + endurecimento
- **Flag própria**: `NVT_TURNRIVER_SHADOW` (default ON; kill-switch desliga).
- **Hook fail-closed**: `log_decision` engole QUALQUER exceção, **conta** (`exception_count()`) e
  devolve None; o hook ainda o envolve em try/except (defesa em profundidade). A exceção
  **jamais propaga** à decisão viva. O auditor **expõe** o contador (`swallowed_exceptions`).
- **Guard de pytest**: o hook não grava sob teste (fixtures não poluem o log de homologação).
- **Log**: `logs/shadow/turn_river.jsonl` (gitignored). Distribuição/ação/seed/overlays, como no squeeze.

## DEGENERAÇÃO NOMEADA — o pós-flop não tem `mix`
O motor pós-flop (`advise_postflop`) é **heurístico** e produz **massa pontual**: um único
`recommended`, não uma distribuição mista como o pré-flop. A sombra NÃO inventa distribuição:
registra `policy=[{action: recommended, frequency: 1.0}]` com **`policy_degenerate=True`** e
`sampled_action == recommended`. O auditor mede a **política pontual** (o que o motor faz nos
barris, por street/textura) e **nomeia** a degeneração. A calibração de frequência (o que o
barril DEVERIA ser) vem depois, contra a base S0 / a referência do guia (coluna 2 do L1).

## Detecção
- Street **TURN** (4 cartas) ou **RIVER** (5). `barrel_level` = 2 (turn) / 3 (river).
- `is_barrel` = `recommended ∈ {bet, raise}` E `aggressor == 'hero'` (aposta com iniciativa).
- Registra street, textura, made/category, recommended, overlays (caveats de override/ARM).

## Prova de IMPACTO ZERO (invariância)
`test_engine_identical_with_and_without_sidecar`: roda `advise_postflop` sobre spots de turn e
river (a) com o sidecar neutralizado, (b) com o sidecar REAL escrevendo, (c) com o sidecar
EXPLODINDO — e assevera que o resultado é **byte-idêntico** nos três. Mais
`test_log_does_not_mutate_result` (o `result` sai idêntico). Regressão: `test_postflop_advisor.py`
**82 passed**.

## Homologação Camille
Rodar sessão viva (sombra ON) → popular `logs/shadow/turn_river.jsonl` →
`python turn_river_shadow_audit.py` → relatório (política de barril por street/textura +
exceções engolidas = 0 esperado). Nada é armado até a homologação.
