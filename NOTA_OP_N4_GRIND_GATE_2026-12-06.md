# NOTA DE RESOLUÇÃO — OP N4 (gate `should_stop` pré-registro)

**Data:** 2026-12-06 · **Branch:** `next/op-n4-diff` @ base `5c43d7a` · **Entrega:** SÓ DOCS.

## O que foi entregue
- `SPEC_OP_N4_GRIND_GATE_2026-12-06.md` — desenho do gate PRÉ-REGISTRO, pontos de plugagem,
  pendência do stop-loss, deprecation do `due_to_register`, plano de testes listado.
- `DIFF_OP_N4_GRIND_GATE_2026-12-06.patch` — patch byte-exato vs `5c43d7a` (NÃO aplicado).
- Esta nota.

## Decisão de desenho (resumo)
- Freio **EXTRA**, **opt-in** via `planner`/`ledger` em `tick_from_path`/`watch_grade`. Sem planner →
  **DORMANT** (produção inalterada/byte-idêntica).
- Afeta **só o registro** (via normal + fase REGISTRAR do time-chip). **ENTRAR** de torneio já
  inscrito **não é bloqueado** (não compromete dinheiro novo) — decisão explícita (D-N4-ENTER).
- Avaliado **só quando `eff_armed`** → `execution_allowed()` vence e "nem chega aqui" se barrou.
- `spent_bb` = `RegistrationLedger.committed()` (conf+pend), **sem conversão de moeda** (unidade é
  responsabilidade do chamador; nada inventado).
- **Falha FECHADO** em erro (precaução; espelha `_gate_open`) — decisão explícita (D-N4-FAILCLOSED).

## Pendências declaradas (não fingidas)
1. **STOP-LOSS pendente:** sem feed de `pnl_bb`, passa `pnl_bb=0.0` fixo → ramo stop-loss nunca
   dispara. Armar = ordem futura (cabear `session_summary`/`torneios*.jsonl`).
2. **Produção DORMANT:** `iniciar_henrique` não injeta planner/ledger (sem fonte de `daily_budget`
   na unidade do ledger, sem instância de ledger no loop, sem feed de pnl). Mecanismo wired; armar
   na produção = ordem futura.

## Provas
- `git apply --check` plain → OK; `--check --cached` → OK.
- py_compile pós-patch (TEMP de `5c43d7a` + patch) → OK (TEMP descartada).
- `git diff 5c43d7a -- grade_runner.py grind_planner.py` → 0 (produção intocada).
- Sanidade: 67 testes (grade_runner/timechip/grind_planner/grade_do_dia) passaram com o patch na
  árvore antes do revert.

## Próximo passo
Revisão da Camille do diff → implementação pré-autorizada (fluxo F-10): aplicar o patch + escrever
os 8 testes listados na §5 da spec.
