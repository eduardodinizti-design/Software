# HENRIQUE AI — Relatório FINAL Fase 1 / P0 (fechamento com evidências)
**Data:** 05/12/2026 · **Branch:** `review/p0-fase1` · **Deploy:** ❌ NÃO realizado

> Disciplina: reproduzir ANTES de mudar · corrigir a REGRA · não inventar frequência/size · não armar/deployar. Core: `advise_postflop` · `advise_from_reading`+`infer_live_spot`. Gates: `decision_contract.evaluate` (PPPoker) · `commit_authority.commit_authorized` (Suprema).

---

## 1. Bugs corrigidos (resumo)
- **P0.1 dois-pares-fantasma** (`postflop_eval.py::counterfeit_two_pair`): par de bolso < par do board vira contrafeito → anti-spew (call barato/fold caro). Guards legítimos preservados.
- **P0.2 threshold anti-overbet** (`postflop_advisor.py`): `_OVERBET_POT_ODDS` 0.55→**0.44** (top pair folda overbet gigante). `_HERO_CALL_MAX_POT_ODDS` **mantido 0.63** (hero-call runout de blefe, decisão 24/11 — tentativa de baixar foi revertida no P0.6). `_BIG_BET=0.40` intacto.
- **P0.3/P0.4 desastre do TT + PKO=vanilla** (`preflop_advisor.py`, `threebet_cold` DEEP): tight hand-aware — núcleo {AA,KK,QQ,AKs,AKo} continua; resto (TT/JJ/AQ) FOLDA. Cobre cold-3bet/4bet/multiway. Idêntico nos 3 modos.
- **P0.5 piso de preço-barato** (`postflop_advisor.py:594` `CHEAP_POT_ODDS_FLOOR_CALL`): armado no cérebro, confirmado em laboratório (ver §7).
- **Proposta 4 (Opção A)** (`preflop_advisor.py::_never_abstain_fallback`): fallback hand-aware — fecha o resíduo da classe do TT no caminho `vs_3bet` sem nó (premium não-núcleo TT/JJ não flata mais reraise grande deep). NÃO toca `_is_premium_cards`/`commit_authority`; só rebaixa p/ fold.

---

## 2. Regressão total P0.6 — PASS / FAIL / SKIP (requisitos #1, #2)
Comando: `python -m pytest -q` (suíte inteira, 8m22s).

Linha final verbatim da evidência (`evidencias_fase1/regressao_total_final.txt`):
`================= 5 failed, 3570 passed in 492.09s (0:08:12) ==================`

| Métrica | Valor |
|---|---|
| **PASS** | **3570** |
| **FAIL** | **5** (todas pré-existentes — §5) |
| **SKIP** | **0** (grep confirmou zero `skipped`/`xfail`/`deselected` na saída — máquina com OCR/fixtures/pywin32/schemas presentes) |

**Observação sobre SKIP:** nenhum teste foi ignorado. As marcações `skipUnless`/`skipif` da suíte (OCR, captura real, Windows-native, packs de range) **não dispararam** porque as dependências existem nesta máquina. Nada omitido.

**Saída real anexada:** `evidencias_fase1/regressao_total_final.txt` (saída `pytest -ra` completa, versionada).

**Esclarecimento da divergência 3.569 × 3.570 (requisito #2):** os dois números vêm de momentos diferentes da execução, não de contagens conflitantes do mesmo estado:
- **1ª regressão total** (ANTES da Proposta 4 e ANTES do fix do `hero_call`): **3550 passed / 6 failed** (as 6 incluíam `test_postflop_hero_call` — regressão transitória do P0.2).
- **+19** testes do novo `test_preflop_fallback_hand_aware.py` → 3550 + 19 = **3.569** (este é o número intermediário citado).
- **+1** quando o `test_postflop_hero_call` saiu de FAIL→PASS (reversão de `_HERO_CALL_MAX` para 0.63) → **3.570 passed / 5 failed**.

Ou seja: **3.569 = estado SEM o fix do `hero_call`; 3.570 = estado final COM o fix** (o número correto e autoritativo é **3.570**). A diferença de 1 é exatamente o `test_postflop_hero_call` corrigido.

---

## 3. Testes críticos executados COM os packs (requisito #3)
`pytest -rs` (mostraria qualquer SKIP) sobre os arquivos críticos → **194 passed, 0 skipped**:
- `test_preflop_cold3bet_deep.py` — **42 passed** (P0.3/P0.4; packs presentes, NÃO skipado).
- `test_preflop_fallback_hand_aware.py` — **19 passed** (Proposta 4; inclui caminho completo cérebro→`commit_authorized` da Suprema; NÃO skipado).
- `test_postflop_antispew.py` (P0.1), `test_postflop_advisor.py`+`test_postflop_adjustments.py`+`test_postflop_hero_call.py` (P0.2), `test_postflop_cheap_defense.py` (P0.5) — todos passed.

**Prova do caminho completo até a Suprema:** `test_preflop_fallback_hand_aware::test_e2e_*` e `test_preflop_cold3bet_deep` verificam, via `commit_authority.commit_authorized`, que TT/JJ em `vs_3bet` sem nó → `fold` (nenhuma ação inadequada executa) e que o núcleo {AA,KK,QQ,AK} mantém `call` autorizado.

---

## 4. Preservação P0.1–P0.5 (requisito #4)
Confirmada pelos 194 verdes do §3 + a regressão total:
- P0.1: `PocketUnderpairBoardPareado`/`AdviseFlip` verdes.
- P0.2: `test_postflop_advisor`/`adjustments`/`hero_call` verdes (overbet folda; hero-call runout preservado).
- P0.3/P0.4: `test_preflop_cold3bet_deep` 42 verdes (núcleo continua, TT/JJ/AQ foldam).
- P0.5: `test_postflop_cheap_defense` verde (piso arma call barato; leak −50k intacto).
- Proposta 4 NÃO alterou nenhum desses (delta único = TT/JJ vs reraise grande deep no fallback).

---

## 5. Falhas PRÉ-EXISTENTES — reproduzidas no baseline (requisito #5)
**Comprovado:** revertendo os 3 fontes (`postflop_eval.py`, `postflop_advisor.py`, `preflop_advisor.py`) ao commit baseline **69cecef (03/12)** — ou seja, SEM nenhum fix P0/P4 — as **mesmas 5** falham igual:
- `test_anticolisao_wiring.py::test_hook_none_is_backward_compatible` (AttributeError)
- `test_anticolisao_wiring.py::test_partner_detected_attaches_shadow_without_changing_recommended` (AttributeError)
- `test_anticolisao_wiring.py::test_no_partner_no_shadow` (AttributeError)
- `test_bounty_autoarm.py::test_bounty_alarga_call_do_shove` (AssertionError)
- `test_bounty_autoarm.py::test_sem_pko_nao_alarga` (AssertionError)

→ **Não são causadas pelo P0/P4.** São features em desenvolvimento no backlog (wiring do shadow de colisão do duo; alargamento de call por bounty). **Fora do escopo da Fase 1 P0; não corrigidas.** Rastreadas no ticket separado `TICKET_FALHAS_PREEXISTENTES_2026-12-05.md`.

**Evidência anexada (requisito #3):** `evidencias_fase1/baseline_03-12_5_falhas.txt` — saída real do procedimento (checkout `69cecef` dos 3 fontes → `pytest` → restauração), carimbando os SHAs do baseline e do HEAD. Erros exatos: anticolisão = `AttributeError: 'NoneType' object has no attribute 'advise_from_reading'` (`suprema_state.py:757`); bounty = `AssertionError` (caveat `BOUNTY_ALARGA_CALL_SHOVE` ausente / `'call' != 'fold'`).

---

## 6. Arquivos envolvidos (requisito #6)
Manifesto AUTORITATIVO = `git diff --stat 69cecef HEAD` (9 arquivos .py, 488 inserções / 45 remoções):

| Arquivo .py | Bug | Tipo | Δ (git stat) |
|---|---|---|---|
| `postflop_eval.py` | P0.1 | fonte | +14/−? (14 linhas) |
| `postflop_advisor.py` | P0.2 (+reversão `_HERO_CALL_MAX`) | fonte | 135 linhas |
| `preflop_advisor.py` | P0.3/P0.4 (`threebet_cold`) + Proposta 4 (`_never_abstain_fallback`) | fonte | 47 linhas |
| `test_postflop_antispew.py` | P0.1 | teste | +46 |
| `test_postflop_advisor.py` | P0.2 | teste | +56 |
| `test_postflop_adjustments.py` | P0.2 | teste | +7 |
| `test_postflop_cheap_defense.py` | P0.5 | teste | 20 linhas |
| `test_preflop_cold3bet_deep.py` | P0.3/P0.4 | teste NOVO | +96 |
| `test_preflop_fallback_hand_aware.py` | Proposta 4 | teste NOVO | +112 |

**Esclarecimento (requisito #4):** `test_postflop_hero_call.py` **NÃO foi modificado** (não aparece no `git diff`). Ele é o teste que **capturou** a regressão transitória do P0.2 (`_HERO_CALL_MAX`); a correção foi no **código** (`postflop_advisor.py`, reversão para 0.63), não no teste. Ele passou a verde sem edição → é o **teste validador** do runout de blefe, não um arquivo alterado.

**Evidências versionadas:** `evidencias_fase1/regressao_total_final.txt` (saída real da regressão P0.6) · `evidencias_fase1/baseline_03-12_5_falhas.txt` (reprodução das 5 falhas no baseline).

**Documentação:**
- `RELATORIO_P0_FASE1_HENRIQUE_2026-12-05.md` (este) · `PROPOSTAS_TECNICAS_P0_ABERTAS_2026-12-05.md` (propostas 1–4; só a 4 autorizada/implementada) · `TICKET_FALHAS_PREEXISTENTES_2026-12-05.md` · `AUDITORIA_HENRIQUE_POSFLOP_2026-12-04.md` · `BLUEPRINT_TECNICO_HENRIQUE_AI_1.0.md` · `ESPECIFICACAO_TECNICA_V1_HENRIQUE_MTT_POSTFLOP.md`

**⚠️ Fora do repo:** packs `nvt-ranges-*.json` (pasta pai, não versionados).

---

## 7. Limitação do P0.5 (validação sem deploy)
- **Confirmado SEM deploy (lab):** regra na fonte, armada, testes verdes. ✅
- **Produtos da FONTE** (Suprema/PPPoker/X-Poker via `iniciar_*.py`) importam `advise_postflop` em runtime (`suprema_state.py:685`) → vivo no próximo restart, sem build. **Confirmar em mesa real = execução real → aguarda autorização.**
- **Artefato congelado `dist/Henrique`** (PyInstaller 28/nov): só incorpora com rebuild = deploy → aguarda autorização.

---

## 8. Commit final e estado da branch (requisito #7)
- Branch: **`review/p0-fase1`** (rastreia `origin/review/p0-fase1`).
- Commits da Fase 1 (em `review/p0-fase1`):
  - `015d811` — P0.1–P0.5 (9 arquivos fonte+teste).
  - `88af749` — Proposta 4 (fallback hand-aware + teste).
  - `19c3da7` — docs do fechamento (relatório + propostas).
  - `957af5a` — ticket das falhas pré-existentes.
  - **(+ commit de revisão Muse — este, com correções dos itens 1–7 + evidências; SHA final informado na entrega.)**
- A branch contém também **backlog acumulado de sessões anteriores NÃO commitado** no working tree — **separado** dos fixes P0 (não incluído em nenhum commit acima).
- **Nenhum merge. Nenhum deploy.** Gates (`decision_contract`, `commit_authority`, `_is_premium_cards`) e `execution_allowed`/`validated=False` intactos.

> ⚠️ **A aprovação dos fixes P0 NÃO equivale a aprovar todo o conteúdo acumulado na branch.** Os commits acima isolam P0+P4+docs; o backlog permanece fora deles.

---

## 9. Comportamento esperado — cenários críticos
| Cenário | Agora |
|---|---|
| 55 em 8-8-4 | call(barato)/fold(caro), nunca raise |
| Top pair vs overbet gigante (sem draw morto) | folda |
| Top pair, campo mole, draw morreu, overbet moderado | herói paga (preservado) |
| TT em cold-3bet OOP deep (todos os modos) | **FOLDA** |
| Núcleo {AA,KK,QQ,AK} cold-3bet deep | flat / call-off vs shove |
| **TT/JJ em vs_3bet sem nó, deep (fallback)** | **FOLDA** (resíduo fechado) |
| Preço muito barato (par, ≤0,15) | paga (pot-odds) |
| Underpair vs all-in | fold (leak −50k intacto) |

---

## 10. RECOMENDAÇÃO OBJETIVA
**✅ Fase 1 — APROVADA COM RESSALVAS.**

Os 5 fixes P0 + a Proposta 4 estão implementados, testados e **sem regressão própria** (3570 passam, 0 skipped; o residual da classe do TT foi fechado). O mérito técnico do P0 **não tem bloqueio**.

**O que ainda impede o ENCERRAMENTO COM DEPLOY (ressalvas, não defeitos do P0):**
1. **P0.5 confirmado só em laboratório** — a validação viva exige execução real (restart da fonte + sessão, ou rebuild do artefato congelado) → **depende da tua autorização de execução/deploy**.
2. **5 falhas pré-existentes** (anticolisão/bounty) permanecem vermelhas na suíte — **fora do escopo P0**, mas são ruído no branch; recomendo tratá-las num ticket separado antes de considerar o branch 100% verde.
3. **Decisão de deploy pendente** (tua autorização expressa).

**Nenhum item acima é um defeito introduzido pelo P0.** Para encerrar a Fase 1 *com deploy*, falta apenas tua autorização (e, se exigir confirmação viva do P0.5, uma sessão de execução real autorizada).
