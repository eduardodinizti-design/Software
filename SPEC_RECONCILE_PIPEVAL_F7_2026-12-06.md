# SPEC — Reconciliação `pipeline_validator` ↔ interface nova do F-7 (2.6 × 2.5)

- **Data:** 2026-12-06
- **Branch/base:** `next/fase2-pipeval-f7-diff` @ `c33a25d` (worktree `wt-pipeval`) — lar do `pipeline_validator` aceito (`39e887f`) + `counter_hypotheses` ANTIGO (`c3e091d`).
- **Escopo:** SÓ DOCS. `DIFF_RECONCILE_PIPEVAL_F7_2026-12-06.patch` é entregável, **NÃO aplicado**. Produção byte-idêntica (`git diff *.py` vazio). Impl pré-autorizada **pós-revisão da Camille** (fluxo F-10).
- **Decisão do Eduardo:** opção (a) — **adaptar o `pipeline_validator` à interface nova do F-7** (não reverter o F-7).

---

## 1. O conflito (reproduzido)

O F-7 (`counter_hypotheses` `b4ec8a5`, de `3318f0c`) mudou a assinatura:
`shadow_compare(self, hyp, observed)` onde `observed` é um **DICT** (agregado por-vilão com
`observations`: lista de amostras com `line`/`position`). Antes, `observed`/`scenarios` era
uma **LISTA** de `{"id","context"}`.

O `pipeline_validator.py` aceito (`39e887f`) chama `shadow_compare` em **três** pontos
(checks V4 e V5), passando a LISTA antiga. Sob o F-7:
`obs = (observed or {}).get("observations")` → **`AttributeError: 'list' object has no
attribute 'get'`** em `counter_hypotheses.py:227`.

**Repro confirmado:** `test_pipeline_2x_validation.py` — baseline (counter ANTIGO) **11
passed**; sobrepondo o F-7 (`3318f0c:counter_hypotheses.py`, blob `b4ec8a5`) → **11 errors**,
todos `AttributeError` em `:227`.

## 2. A adaptação (SÓ o pipeline; F-7 intocado; nenhum limiar/valor novo)

Casa o contrato EXATO do F-7 (`observed = {"observations": [{"line":…, "position":…}, …]}`),
construindo cenas de showdown sintéticas cujos predicados de gatilho já existem no F-7:

- **V4 (`:147-155`) — gates + confirmação/rejeição.** `h_robusto` (READY) precisa CONFIRMAR:
  passa `observed` com uma cena que **dispara** o gatilho de EXCESSIVE_CBET
  (`applies_when=("preflop:raises","flop:")`, `trigger=("flop:bets",)`):
  `{"observations":[{"line":"preflop:raises->60 | flop:bets 100","position":"BTN"}]}` →
  `applicable=1, triggered=1, rate=1.0` → **CONFIRMED**. `h_fraco` (CANDIDATE, edge não
  robusto) recebe o mesmo `observed`, mas `measure` **rejeita pela pré-condição** (status ≠
  READY) → **REJECTED**. `gate_ok` sustenta (INSUFFICIENT_DATA / CONFIRMED / REJECTED).
- **V5 (`:165-173`) — contextos incompatíveis não misturam.** A cena incompatível (antes
  `context="turn_vs_cbet"`) vira uma **linha observada que não casa o gatilho** de
  EXCESSIVE_CBET: `{"observations":[{"line":"turn:bets 50","position":"BB"}]}` (ação só de
  turn, sem c-bet de flop do PFR) → fica **fora do denominador** (`applicable==0`). Ver §4.

`run_pipeline` **não** chama `shadow_compare` (só `formulate`) — nenhuma mudança nele.

## 3. Verificação

- **Scratch (F-7 counter + pipeval adaptado):** `test_pipeline_2x_validation.py` → **11
  passed** (de volta ao verde; igual ao baseline pré-F-7).
- **Provas do patch (vs `39e887f`):** `git apply --check` (simples) **OK**; `git apply
  --cached --check` **OK**; `py_compile` do pós-patch (cópia temp, descartada) **OK**.
- **Produção byte-idêntica:** após revert, `pipeline_validator.py` == `39e887f`,
  `counter_hypotheses.py` == `c3e091d`; `git diff *.py` vazio.
- **Nota sobre o run amplo:** rodando `test_counter_hypotheses.py` (ANTIGO, deste worktree)
  junto com o F-7 de produção aparecem 4 falhas — **esperadas e fora de escopo**: este
  worktree carrega o test file ANTIGO; na consolidação (Trilha B) entra o test file NOVO
  (T-F7-1..7) do branch F-7. O alvo desta reconciliação é o `pipeline_validator` /
  validation-2x, que está verde.

## 4. PONTO PARA CAMILLE (escolha semântica em V5)

O V5 antigo afirmava: contexto incompatível ⇒ `applicable==0` **E** `status=="REJECTED"`.
Sob o F-7 + a **decisão-1 ratificada** (`applicable==0` com pré-condição OK é
**não-committal** = `UNCONFIRMED_NO_SHADOW_SCENES`, **não** refuta), a cena incompatível
**não** produz REJECTED. Adotei a leitura FIEL ao intento original ("cena que não pertence é
EXCLUÍDA, não confirma"):

```
incompat_ok = cmp["applicable"] == 0 and probe["status"] == "UNCONFIRMED_NO_SHADOW_SCENES"
```

**A ratificar:** (a) manter esta leitura (V5 cobre "incompatível → não-committal", e o path
REJECTED já é coberto por V4/`h_fraco` + por `taxa 0`); **ou** (b) re-apontar V5 para um
sub-check de **divergência nula** (cenas aplicáveis mas sem gatilho → `rate==0` → REJECTED),
mantendo um path de rejeição explícito no V5. Não inventei qual — é decisão de design.

## 5. Nota de resolução

- **Fecha** o conflito de interface que o F-7 criou no `pipeline_validator`, sem tocar o F-7
  e sem limiar/valor novo.
- **Isolamento de sombra preservado:** a adaptação só monta dados de showdown sintéticos
  (dict `observations`); não importa/executa o caminho de decisão; V7/`_isolation_scan`
  inalterados.
- **HOLD:** a implementação (aplicar este patch à produção) pousa só após aprovação da
  Camille + a Trilha B retoma com o `pipeline_validator` reconciliado.
