# Plano de Sombra — C-BET IP (c-bet em posição no flop)

**Data:** 2026-12-14 · **Autorização:** Camille/Eduardo 14/12 (TRAVA 2a) · **Status:** EM SOMBRA, nada armado · **Branch:** `shadow/cbet-ip-sidecar` (de `fix/p0-1`)

## 1. O que é

Sidecar de **log em sombra** do c-bet IP: observa spots reais em que o Henrique faz (ou não)
c-bet em posição no flop e **registra a decisão do motor**, para a Camille medir a frequência
realizada antes de qualquer tomada de decisão. **Impacto zero** na decisão viva.

No **padrão do squeeze** (`squeeze_shadow`), adaptado ao pós-flop e endurecido FAIL-CLOSED.

## 2. Detecção do spot (`is_cbet_ip_spot`)

Loga **somente** quando todas valem:
- **flop** — board com 3 cartas;
- **iniciativa do hero** — `aggressor == 'hero'`;
- **em posição** — `_hero_in_position(positions) is True`;
- **sem aposta na frente** — `to_call_bb ∈ {0, 0.0, None}`.

## 3. O que é registrado (`build_record`)

Campos por registro (`logs/shadow/cbet_ip.jsonl`): `ts`, `kind='cbet_ip_shadow'`, `mode`,
`stage`, `hero_cards`, `board`, `hero_pos`, `street`, `aggressor`, `recommended`, `policy`,
`policy_kind`, `sampled_action`, `seed`, `board_texture` (`wet/paired/dry`), **`v2_node`**,
`overlays` (caveats + base do sizing), `status`.

> **Política DEGENERADA, nomeada honestamente.** O motor pós-flop é **heurístico e
> determinístico**: devolve um `recommended`, **não** uma distribuição (`mix`). A "política"
> é uma **massa pontual** — `policy=[{action: recommended, frequency: 1.0}]`,
> `policy_kind='point_mass'`, `sampled_action == recommended`. **Não inventamos mistura** que
> o motor não tem. A `seed` é registrada só para paridade de formato com o squeeze.

## 4. Nós v2 (decisão da Camille) — EM SOMBRA e SEPARADOS

`classify_v2_node(hero, board)` → um de:
- **`par_baixo_mais_draw`** — `made == 'low_pair'` **e** alguma gaveta
  (`oesd`/`gutshot`/`flush_draw`/`combo`);
- **`oesd`** — `oesd` **sem par feito** (`made ∈ {air, overcards, high_card}`);
- **`base`** — nenhum dos dois.

O auditor reporta cada nó **separadamente** (as frequências diferem — a Camille decidiu que
não se devem fundir). Isto é **só medição em sombra**: **não** há refator de classe global nem
alteração de decisão. Se a homologação concluir que o motor precisa desses nós próprios, essa é
uma mudança de decisão **separada**, a ser autorizada à parte — este sidecar apenas fornece a
evidência.

**ABSTAIN do motor** (`recommended=None`) **não é logado** — não há decisão de c-bet a registrar.

## 5. Garantias (TRAVA)

- **Impacto zero / invariância.** Hook no fim de `advise_postflop`, depois do resultado pronto;
  só **lê**, nunca muta. Prova: `test_cbet_ip_shadow.py::InvarianceTests` — decisão viva
  byte-idêntica com e sem o sidecar; regressão `test_postflop_advisor.py` verde.
- **FAIL-CLOSED.** `log_decision` nunca levanta e nunca altera `result`. Em qualquer exceção,
  grava `{event:'hook_exception'}` — **engolida E contada**, exposta no auditor
  (`coverage.hook_exceptions`). Guard de pytest (`PYTEST_CURRENT_TEST`) + `try/except` de
  defesa em profundidade no hook.
- **Kill-switch.** `NVT_CBET_IP_SHADOW` (LIGADO por padrão; desliga em `0/off/false/no/nao/disable`).

## 6. Prova para homologação

```
python cbet_ip_shadow_audit.py              # replay READ-ONLY sobre os spots reais
python -m pytest test_cbet_ip_shadow.py -q  # detecção, nós v2, fail-closed, kill-switch, INVARIÂNCIA, auditoria
```

O auditor reporta a **frequência realizada de c-bet** (bet×check) GERAL, por TEXTURA e pelos
**nós v2 separados**, mais o contador de exceções do hook.

## 7. Entrega

`cbet_ip_shadow.py` · `cbet_ip_shadow_audit.py` · `test_cbet_ip_shadow.py` ·
hook em `postflop_advisor.py` (guardado + fail-closed). Aguarda homologação da Camille.
