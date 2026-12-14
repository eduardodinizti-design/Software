# Sidecar de sombra do 3BET — 2026-12-14 (TRAVA 2a, Camille)

Padrão do SQUEEZE (`shadow/squeeze-sidecar`), com o endurecimento da Camille. Tudo em
SOMBRA, impacto ZERO na decisão viva; nada armado.

## O que faz
Em todo spot REAL de 3bet (hero enfrentando um 3bet — `spot=='vs_3bet'`), registra a
POLÍTICA (`mix`), a AÇÃO AMOSTRADA sob semente reproduzível, a semente, e os OVERLAYS
aplicados, em `logs/shadow/3bet.jsonl`. `recommended`/`mix`/`sizing` nunca são tocados.

## Arquivos
| Arquivo | Papel |
|---|---|
| `three_bet_shadow.py` | sidecar puro; FAIL-CLOSED **contado** (contador de módulo + registro de erro persistido) |
| `three_bet_shadow_audit.py` | replay realizada×política, separado por `allin` (vs 3bet-shove × vs min-3bet) + contagem de erros |
| `test_three_bet_shadow.py` | 12 testes: detecção, registro, kill-switch, **invariância**, **fail-closed contado**, auditoria |
| `preflop_advisor.py` | hook único em `advise_from_reading`, guarded `PYTEST_CURRENT_TEST`, best-effort fail-closed |

## Endurecimento (sobre o squeeze)
- **Flag própria**: `NVT_3BET_SHADOW` (default ON; kill-switch desliga).
- **Hook FAIL-CLOSED contado**: exceção engolida **e contada** (`error_count()` em processo +
  registro `kind='3bet_shadow_error'` persistido no log; o audit conta `errors_persisted`).
  Jamais propaga.
- **Prova de impacto zero = REPLAY DE INVARIÂNCIA** (`InvarianceTests`): sobre spots
  representativos, a decisão viva (`recommended`/`mix`/`sizing`) é byte-idêntica com e sem o
  sidecar (deepcopy antes × depois de `log_decision`).

## Homologação
Rodar sessão viva (sombra ON) → `python three_bet_shadow_audit.py` → relatório
(realizada×política, L1, por allin, erros fail-closed) p/ a Camille.
