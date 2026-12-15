# MANIFESTO DE BUILD — Henrique (Suprema/PPPoker) — 2026-12-15

**Operação:** FECHAR O GAP (levar os consertos de 15/12 ao artefato que roda).
**Versão do build:** `2026-12-15T17:35 / base 5bc6bb2`
**Branch:** `fix/p0-1-arvore-referencia-nao-executavel` — **Stable e main INTOCADOS, sem merge.**
**Spec:** `nvt_unificado.spec` → `dist/Henrique/Henrique.exe` (entry `nvtbot_main.py`).
**Artefato:** `Henrique.exe` 19,6 MB, 2026-12-15 17:35:07; `strategy_data/postflop_solver` empacotado (8 arquivos). Rebuild único `--clean --noconfirm`, exit 0.

## Commits carregados
| SHA | o que |
|---|---|
| `a72ce2b` | FIX pote=None (fallback pré-flop + validação contínua) |
| `07f5167` | Laudo homologação pós-flop |
| `4cf22a1` | P0 valor-passividade (low_connected: valor aposta; solver governa) |
| `6d7757e` | P1 bluff-catch vs bluffer conhecido (portão do vilão) |
| `5ca2eae` | régua scorecard: `check_raise` em `_FACING_ACTIONS` |
| `0bc3332` | semi-bluff check-raise vs foldável (5 condições homologadas) |
| `4f6b531` | cbet_oop (range-bet não pisa o check OOP) |
| `10b7928` | add-on: assinatura por keyword OU ratio+custo (anti-FP "15/16") |
| `887fca5` | **guarda fail-closed `advisor=None`** em `advise_from_suprema` (anti-crash) + fixture pytest |
| `fe9c2b1` | teste obsoleto low_connected ao contrato P0 (set aposta, air checa) |
| `2d51547` | base RC-2: raise por visão + banda feltro + tiling não-bloq + hero_size_line |
| `389f88b` | base: board_parcial + gap-de-leitor + think/exec 2-eixos |
| `b624939` | base: importação da grade online Suprema |
| `5bc6bb2` | base: DIAG-UID PPPoker READ-ONLY (hook de pesquisa) |

Tudo pós-flop/base = **SHADOW (`validated=False`)**. `validated` é rótulo de auditoria, não portão de execução; o portão real é `execution_allowed()` (armado/pausa).

## Bateria — VERDE HONESTO com exceções nomeadas
299 arquivos de teste (root), rodados **isolados arquivo-a-arquivo** (o `pytest.ini` documenta vazamento de estado global na suíte inteira). Verdes exceto:

- **DÍVIDA NOMEADA Nº 1 — `test_bounty_autoarm` (2 falhas):** caveat `BOUNTY_ALARGA_CALL_SHOVE` não dispara. **Pré-existente no commitado** (provado por stash, antes desta operação) = **estratégia**, não regressão. Tratar pós-build **com leitura da Camille ANTES de tocar**.
- **Benignos (sem ação):**
  - `test_bot_control` / `test_club_actions` / `test_club_switcher`: passam LIMPOS em isolamento (14/8/11); falharam só no lote por estado-de-disco compartilhado entre arquivos.
  - `test_padrao_vs_limpers`: timeout = suíte ICM parametrizada enorme, **tudo PASSED**, só lenta (verde com tempo).

Regressões novas da operação (todas verdes): `test_postflop_lowconn_value`, `test_postflop_bluffcatch_gate`, `test_postflop_semibluff_xr_gate`, `test_postflop_cbet_oop_rangebet`, `test_anticolisao_wiring` (pytest-nativo via fixture), `test_postflop_freq_agressor` (obsoleto corrigido). Prova de dois lados do add-on (`test_suprema_addon`, 6 passed) incluída.

## Gaps conhecidos (não-bloqueantes)
- `suprema_grade_online` **não está nos `hiddenimports`** do spec (import tardio) → no exe o botão "importar grade" degrada tolerante ("módulo indisponível"). Follow-up; não afeta o caminho de decisão armado.

## Escopo deixado FORA do build (decisão da auditoria FASE 1)
X-Poker (`xpoker_state`, `operar_xpoker`, `capturar_xpoker_*`, testes) — não é importado pela cadeia Suprema; docs/`.claude`/fixtures não-código. Permanecem não-rastreados.

## Invariantes (reafirmados)
think ≥3s; turn-gate estrito; `execution_allowed=False` nunca executa; **nada arma fora da FASE 5**. Regra permanente nova: nunca matar processo que não lancei; provar pela linha de comando antes de encerrar qualquer `python.exe`.

## Próximas fases (pendentes)
- **FASE 3** — instalar o pacote + prova NO ARTEFATO: boot pelo cockpit, screenshot da janela rendida, agente nasce PAUSED/DRY, log em disco.
- **FASE 4** — sessão DRY de fumaça, 1 tela, no build novo: leitura fecha (pote=None sumiu ou abstém nomeado), decisões registram, **0 cliques**, relatório por contagem.
- **FASE 5** — spot armado já autorizado (protocolo 15/12): só com Eduardo presente e jogando, 1 spot limpo raise/all-in, captura total, desarme provado logo após.
