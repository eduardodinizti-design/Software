# QUARENTENA — 25 testes vermelhos PRÉ-EXISTENTES (catálogo-evidência do gate do rebuild, 2026-12-11)

**Propósito:** condição da Opção 1 da gate da Camille. Este catálogo **substitui o "suíte inteira verde"** como evidência antes do build único: nomeia os 25 reds (teste · classe · superfície · categoria · encaminhamento) e prova que **nenhum é regressão das Frentes 4–7** nem toca a superfície deste build (RC-1: despacho / recursos / bundle / cockpit). Commitado e pushed ANTES do build.

## Evidência (medições reproduzíveis)
| Medição | Resultado |
|---|---|
| Suíte inteira, tip atual `2df2243` | **25 failed, 3603 passed, 21 skipped** (519s) |
| Item 0 (teste stale `test_iniciar_multi`) | corrigido e verde (`2df2243`) — **não** está entre os 25 |
| Arquivos de produção tocados hoje × módulos dos 25 reds | **0 em comum** (diff) |
| Os 8 módulos vermelhos **sozinhos** no baseline `7ff736a` (antes de hoje) | 12 failed / 58 passed |
| Os mesmos 8 **sozinhos** no tip atual `2df2243` | **12 failed / 58 passed — idêntico** |

**Conclusões:** (a) **zero regressões** das Frentes 4–7 — isolado é byte-idêntico antes/depois; (b) os 25 são **duas populações pré-existentes** — **12 GENUÍNOS** (falham até sozinhos) e **13 de ISOLAMENTO** (passam sozinhos, só caem na suíte cheia = `sys.path.insert` sombra-Stable, first-import-wins); (c) **nenhum** toca a superfície do build.

## Os 25 nomeados

### Categoria A — GENUÍNOS (12): falham mesmo no grupo isolado → percepção/calibração
| # | Teste | Classe | Superfície | Encaminhamento |
|---|---|---|---|---|
| 1 | `test_no_partner_no_shadow` | — | anti-colisão DUO (sombra) `test_anticolisao_wiring` | Frente Qualidade-Percepção (pós-rebuild) |
| 2 | `test_hook_none_is_backward_compatible` | — | anti-colisão DUO | Qualidade-Percepção |
| 3 | `test_partner_detected_attaches_shadow_without_changing_recommended` | — | anti-colisão DUO | Qualidade-Percepção |
| 4 | `test_barra_real_detecta_action_bar_confiante` | — | roteamento por visão (action-bar) `test_suprema_vision_routing` | Qualidade-Percepção |
| 5 | `test_TILING_barra_na_coluna_direita_roteia_para_a_direita` | — | vision routing (tiling) | Qualidade-Percepção |
| 6 | `test_TILING_barra_na_coluna_esquerda_roteia_para_a_esquerda` | — | vision routing (tiling) | Qualidade-Percepção |
| 7 | `test_route_fold_call_somam_o_offset_do_roi` | — | vision routing (offset ROI) | Qualidade-Percepção |
| 8 | `test_route_so_fold_e_call_nao_raise_nem_check` | — | vision routing | Qualidade-Percepção |
| 9 | `test_sem_pko_nao_alarga` | — | bounty auto-arm (PKO) `test_bounty_autoarm` | Qualidade-Percepção |
| 10 | `test_bounty_alarga_call_do_shove` | — | bounty auto-arm (PKO) | Qualidade-Percepção |
| 11 | `test_taxas_coerentes` | `ReadinessTests` | prontidão de sessão `test_session_readiness` | Qualidade-Percepção |
| 12 | `test_processou_decisoes_reais` | `ReadinessTests` | prontidão de sessão | Qualidade-Percepção |

### Categoria B — ISOLAMENTO (13): passam sozinhos, caem só na suíte cheia → infra de teste (sombra-Stable)
| # | Teste | Classe | Superfície | Encaminhamento |
|---|---|---|---|---|
| 13 | `test_wall_ms_counts_only_real_calls` | `OCRWallTests` | instrumentação OCR `test_stage_instrumentation` | Frente R1/R3 isolamento (pós-rebuild) |
| 14 | `test_relogio_capturado_nos_spots_e_orca_o_budget` | `TurnoDadoReal` | Bloco0 rescan `test_bloco0_rescan_battery` | R1/R3 isolamento |
| 15 | `test_confirmed_ace_remains_accepted` | `AceAspectTests` | confirmação de rank OCR `test_rank_confirmation` | R1/R3 isolamento |
| 16 | `test_one_blank_does_not_enable_smaller_retry` | `AceAspectTests` | rank OCR | R1/R3 isolamento |
| 17 | `test_blank_ace_retry_conflict_abstains` | `AceAspectTests` | rank OCR | R1/R3 isolamento |
| 18 | `test_blank_and_conflict_does_not_enable_smaller_retry` | `AceAspectTests` | rank OCR | R1/R3 isolamento |
| 19 | `test_distorted_ace_requires_undistorted_agreement` | `AceAspectTests` | rank OCR | R1/R3 isolamento |
| 20 | `test_blank_ace_can_use_four_smaller_undistorted_votes` | `AceAspectTests` | rank OCR | R1/R3 isolamento |
| 21 | `test_retry_error_abstains` | `RankConfirmationTests` | rank OCR | R1/R3 isolamento |
| 22 | `test_blank_variants_require_four_fresh_confirmations` | `RankConfirmationTests` | rank OCR | R1/R3 isolamento |
| 23 | `test_full_agreement_has_no_extra_ocr` | `RankConfirmationTests` | rank OCR | R1/R3 isolamento |
| 24 | `test_conflicting_seven_nine_cannot_be_overridden` | `RankConfirmationTests` | rank OCR | R1/R3 isolamento |
| 25 | `test_sem_calibracao_nao_chuta` | — | calibração bounty `test_suprema_bounty` (assert `0.55 is None`) | R1/R3 isolamento |

## Encaminhamento (condições da Opção 1)
- **Nenhum dos 25 bloqueia o build** — todos pré-existentes, fora da superfície RC-1 (despacho/recursos/bundle/cockpit), que está verde e com dois testes de guarda (`test_frozen_spawn_anti_class`, `test_bundle_completo`).
- **Categoria A (12)** → pendência nomeada da auditoria: **Frente de Qualidade de Percepção**, priorizada DEPOIS da prova do rebuild.
- **Categoria B (13)** → **Frente R1/R3 (isolamento)** pequena, PÓS-rebuild (infra de teste não muda na véspera do build — spec em `nvt-isolamento-testes-preflop`).
- **Sequência do gate segue:** build → completude pós-build (`NVT_BUNDLE_POSTBUILD=1`) → regerar instalado → provas no artefato instalado → verificação da Camille → palavra de arme do Eduardo.

### Como reproduzir
```
# suíte inteira (tip atual): 25 failed
python -m pytest -q -p no:cacheprovider
# os 12 genuínos (grupo isolado): 12 failed / 58 passed
python -m pytest -q -p no:cacheprovider test_stage_instrumentation.py test_anticolisao_wiring.py \
  test_bloco0_rescan_battery.py test_suprema_vision_routing.py test_rank_confirmation.py \
  test_session_readiness.py test_bounty_autoarm.py test_suprema_bounty.py
```
