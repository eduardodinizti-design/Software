# Plano de Sombra — C-BET OOP (c-bet fora de posição no flop)

**Data:** 2026-12-14 · **Autorização:** Camille/Eduardo 14/12 (TRAVA 2a) · **Status:** EM SOMBRA, nada armado · **Branch:** `shadow/cbet-oop-sidecar` (de `fix/p0-1`)

## 1. O que é

Sidecar de **log em sombra** do c-bet OOP: observa spots reais em que o Henrique faz (ou não)
c-bet fora de posição no flop e **registra a decisão do motor**, para a Camille medir a
frequência realizada antes de qualquer tomada de decisão. **Impacto zero** na decisão viva.

Gêmeo do `cbet_ip_shadow`, no **padrão do squeeze** (`squeeze_shadow`), endurecido FAIL-CLOSED.

> **É c-bet, não donk.** O hero aqui é o **agressor pré-flop** apostando o flop OOP — c-bet
> legítimo. O donk (defensor OOP apostando sem iniciativa) é rejeitado pela detecção
> (`aggressor != 'hero'` → não loga). A LEI "sem donk bet" é preservada.

## 2. Detecção do spot (`is_cbet_oop_spot`)

Loga **somente** quando todas valem:
- **flop** — board com 3 cartas;
- **iniciativa do hero** — `aggressor == 'hero'`;
- **fora de posição** — `_hero_in_position(positions) is False` (exige OOP *definido*; `None`
  indeterminado **não** loga);
- **sem aposta na frente** — `to_call_bb ∈ {0, 0.0, None}`.

## 3. O que é registrado (`build_record`)

Campos por registro (`logs/shadow/cbet_oop.jsonl`): `ts`, `kind='cbet_oop_shadow'`, `mode`,
`stage`, `hero_cards`, `board`, `hero_pos`, `street`, `aggressor`, `recommended`, `policy`,
`policy_kind`, `sampled_action`, `seed`, `board_texture` (`wet/paired/dry`), `hand_class`
(classe de mão feita), `overlays` (caveats + base do sizing), `status`.

> **Política DEGENERADA, nomeada honestamente.** O motor pós-flop é **heurístico e
> determinístico**: devolve um `recommended`, **não** uma distribuição (`mix`). A "política"
> é uma **massa pontual** — `policy=[{action: recommended, frequency: 1.0}]`,
> `policy_kind='point_mass'`, `sampled_action == recommended`. **Não inventamos mistura** que
> o motor não tem. A `seed` é registrada só para paridade de formato com o squeeze.

> **Nós v2 NÃO se aplicam aqui.** Os nós "par baixo+draw" e "OESD" são decisão da Camille
> **só para o c-bet IP**. No OOP agrupamos por **textura** e por **classe de mão feita**.

**ABSTAIN do motor** (`recommended=None`) **não é logado** — não há decisão de c-bet a registrar.

## 4. Garantias (TRAVA)

- **Impacto zero / invariância.** O hook fica no fim de `advise_postflop`, depois do resultado
  pronto; só **lê**, nunca muta. Prova: `test_cbet_oop_shadow.py::InvarianceTests` — a decisão
  viva é byte-idêntica com e sem a chamada do sidecar; regressão `test_postflop_advisor.py`
  verde.
- **FAIL-CLOSED.** `log_decision` nunca levanta e nunca altera `result`. Em qualquer exceção,
  grava um registro `{event:'hook_exception'}` — **engolida E contada**, exposta no auditor
  (`coverage.hook_exceptions`). Guard de pytest (`PYTEST_CURRENT_TEST`) impede que fixtures
  poluam o log de homologação; `try/except` de defesa em profundidade no próprio hook.
- **Kill-switch.** `NVT_CBET_OOP_SHADOW` (LIGADO por padrão; desliga em `0/off/false/no/nao/disable`).

## 5. Prova para homologação

```
python cbet_oop_shadow_audit.py              # replay READ-ONLY sobre os spots reais
python -m pytest test_cbet_oop_shadow.py -q  # detecção, fail-closed, kill-switch, INVARIÂNCIA, auditoria
```

O auditor reporta a **frequência realizada de c-bet** (bet×check) GERAL, por TEXTURA e por
CLASSE DE MÃO, mais o contador de exceções do hook.

## 6. Entrega

`cbet_oop_shadow.py` · `cbet_oop_shadow_audit.py` · `test_cbet_oop_shadow.py` ·
hook em `postflop_advisor.py` (guardado + fail-closed). Aguarda homologação da Camille.
