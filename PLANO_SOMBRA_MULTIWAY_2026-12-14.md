# Sombra MULTIWAY (>2 ativos) — 2026-12-14 (TRAVA 2a, Camille)

Sidecar de log em sombra das decisões pós-flop em potes **multiway** (hero + ≥2 oponentes
ativos), onde a teoria é mais apertada que heads-up. **IMPACTO ZERO** na decisão viva.

## Arquivos
| Arquivo | Papel |
|---|---|
| `multiway_shadow.py` | sidecar puro: detecta multiway (n_opp≥2), registra a decisão, fail-closed contado |
| `multiway_shadow_audit.py` | replay: ação por nº de oponentes / street, taxa de agressão, overlays, exceções |
| `test_multiway_shadow.py` | 13 testes — inclui a **prova de invariância** |
| `postflop_advisor.py` | hook único no fim de `advise_postflop`, guarded, fail-closed |

## Padrão do squeeze + endurecimento
- **Flag própria**: `NVT_MULTIWAY_SHADOW` (default ON).
- **Hook fail-closed**: `log_decision` engole QUALQUER exceção, **conta** (`exception_count()`) e
  devolve None; o hook ainda o envolve em try/except (defesa em profundidade). Jamais propaga.
  O auditor **expõe** o contador (`swallowed_exceptions`).
- **Guard de pytest**: não grava sob teste.
- **Log**: `logs/shadow/multiway.jsonl` (gitignored).

## DEGENERAÇÃO NOMEADA — o pós-flop não tem `mix`
Igual ao turn/river: o motor é heurístico = **massa pontual** (um `recommended`). A sombra
registra `policy=[{action: recommended, frequency: 1.0}]` com **`policy_degenerate=True`** e
`sampled_action == recommended`. Não inventamos distribuição. A calibração de frequência vem
depois, contra a base S0 / `regras_multiway.json`.

## Detecção
- `n_opp = multiway_equity.count_opponents(table_state)` (nº de oponentes ativos — exclui
  foldados). Multiway = **n_opp ≥ 2** (3+ jogadores). O nº é computado no hook (não acopla o
  módulo a `postflop_advisor`) e passado ao sidecar.
- Registra n_opp / n_players, street, textura, made/category, recommended, overlays
  (caveats de penalidade multiway / anti-spew / range-bet).

## Prova de IMPACTO ZERO (invariância)
`test_engine_identical_with_and_without_sidecar`: `advise_postflop` sobre spots multiway (flop
e turn, 3-way) **byte-idêntico** com o sidecar neutralizado, real-escrevendo e EXPLODINDO.
Mais `test_log_does_not_mutate_result`. Regressão: `test_postflop_advisor.py` **82 passed**.

## Homologação Camille
Sessão viva (sombra ON) → `logs/shadow/multiway.jsonl` → `python multiway_shadow_audit.py` →
relatório (ação por nº de oponentes/street + exceções engolidas = 0 esperado). Nada é armado
até a homologação.
