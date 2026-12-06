# SPEC — Fase 2 / Correção do módulo 2.6 (validation-2x)

**Data:** 2026-12-06
**Módulo:** `pipeline_validator.py` (2.6 — VALIDAÇÃO INTEGRADA da linha 2.x, SOMBRA/OFFLINE)
**Branch:** `next/fase2-correcao-validation-2x`
**Base:** `f89b25b` (tip cumulativo da linha 2.x)
**Natureza:** SÓ DOCS. Produção BYTE-IDÊNTICA. O `.patch` NÃO é aplicado; a
implementação é ordem SEPARADA depois. Módulo é SOMBRA: zero decisão, zero EV.
**Implementação de referência:** `fase2/correcoes-sombra` `3c40893` (F-9 validador + F-10
já escritos lá). Este módulo É o tip cumulativo, então o diff `f89b25b -> 3c40893` mapeia
direto sobre `pipeline_validator.py` (confirmado: ambos os hunks aplicam limpos vs `f89b25b`,
`git apply --check` PLAIN e `--cached` OK, `py_compile` do pós-patch OK, revert byte-idêntico
hash `1fe9068`).

---

## Escopo

Correção restrita a dois defeitos de ROBUSTEZ/LÓGICA DE VEREDITO do próprio validador.
NÃO toca nenhum módulo da linha (observer/aggregator/profile/stats/intel/hypotheses), NÃO
muda limiares estatísticos, NÃO toca decisão/EV, NÃO inventa critério de validação. As
checagens V1–V8, suas severidades (`_SEV`) e os gates permanecem idênticos.

---

## Achado F-9 — `validate()` com jogador FORA do store levanta exceção (borda, validador)

### Defeito
`PipelineValidator.validate(..., player=<ausente>)` não trata o jogador inexistente. O
pipeline em si (`run_pipeline` → `engine.model` / `intel.interpret`) tolera jogador ausente
(retorna amostra 0 — comprovado pela própria suíte de falha `FANTASMA` em V8). Mas a
checagem **V1_integridade** acessa o store cru:

```
samples = store["players"][player]["samples"]   # linha 90
```

Para um jogador que não é chave de `store["players"]`, isso levanta **`KeyError`** no meio
da validação — a chamada `validate()` estoura em vez de produzir um relatório. Em seguida,
`book.profile(player, platform)` retorna `None` (confirmado em `villain_profile.py:190-193`),
de modo que `.to_dict()` (linha 87) levantaria **`AttributeError`** — ou seja, há dois pontos
de quebra para a mesma borda.

### Correção (referência, implementada no `.patch`)
Curto-circuito LIMPO no topo de `validate()`, antes de `run_pipeline`: se o jogador não está
em `store["players"]`, registra a checagem **V1_integridade** como `FAIL` (severidade HIGH,
preservada) e retorna um `_report(...)` normal. Resultado:

- **Entrada válida (jogador presente):** caminho idêntico ao anterior — byte-idêntico em
  comportamento, nenhuma checagem nova é inserida, nenhuma renumeração.
- **Entrada de borda (jogador ausente):** veredito limpo `NOT_VALIDATED` (V1 é HIGH) em vez de
  exceção não tratada. Sem `KeyError`/`AttributeError`.

O curto-circuito também blinda `store` não-`dict` (`store.get(...)` guardado por
`isinstance`), sem alterar o caminho feliz.

---

## Achado F-10 — veredito `VALIDATED` inalcançável por construção

### Defeito
Em `_report(...)`, o critério de rebaixamento era:

```
elif failures or limitations:
    verdict = "VALIDATED_WITH_LIMITATIONS"
else:
    verdict = "VALIDATED"
```

A lista `limitations` é **sempre não-vazia**: são 4 caveats ESTRUTURAIS e informativos
sempre presentes (linhas 187–192: `field_stats` não segmentado por plataforma; segmentações
indisponíveis; sizing proxy em múltiplos de BB; showdown ≠ range completo). Logo
`failures or limitations` é sempre verdadeiro quando não há FAIL CRITICAL/HIGH, e o ramo
`else` (→ `VALIDATED`) **nunca executa**. O veredito mais alto é inalcançável por construção —
mesmo um pipeline 100% íntegro jamais atinge `VALIDATED`.

### Correção — DUAS alternativas (a escolha é da revisão/autorização, não do autor)

**Alternativa A — "tornar `VALIDATED` alcançável" (REFERÊNCIA; é a que o `.patch` implementa):**
o veredito passa a vir das **CHECAGENS** — FAIL (por severidade) somado às checagens com
status `LIMITATION` — e NÃO da lista `limitations` informativa:

```
limitation_checks = [c for c in self.checks if c["status"] == "LIMITATION"]
...
elif failures or limitation_checks:
    verdict = "VALIDATED_WITH_LIMITATIONS"
else:
    verdict = "VALIDATED"
```

Os 4 caveats estruturais continuam reportados em `limitations` (honestidade preservada), mas
não rebaixam sozinhos o veredito. `VALIDATED` passa a ser alcançável quando nenhuma checagem
FALHA nem é `LIMITATION`. Semântica: "limitação" = uma checagem marcada `LIMITATION` pelo
próprio `_add(..., limitation=True)`, não um caveat de rodapé.

**Alternativa B — "renomear o veredito" (DECISÃO EM ABERTO, NÃO implementada):**
assumir que a presença perpétua de caveats estruturais é um fato do domínio e, nesse caso, o
veredito-teto correto nunca é "sem limitações". Opções sob esta linha: (i) renomear
`VALIDATED` → p.ex. `VALIDATED_WITH_KNOWN_CAVEATS` e manter só dois níveis efetivos; ou
(ii) manter três nomes mas documentar que `VALIDATED` representa "sem FAIL e sem LIMITATION de
checagem" — o que converge para a Alternativa A. A escolha entre A e B (e, dentro de B, entre
i/ii) é **decisão de design** reservada à revisão/autorização; o `.patch` NÃO a antecipa — ele
entrega apenas a Alternativa A (referência).

---

## Plano de testes (LISTADO)

Sombra, offline. A executar APENAS na ordem de implementação separada (aqui só especificados):

- **T-F9-1 (jogador ausente não dá KeyError):** chamar `PipelineValidator().validate(store=<store
  sem o jogador>, field=..., exploit_db=..., player="AUSENTE", platform=...)`. Esperado: NÃO
  levanta `KeyError` nem `AttributeError`; retorna dict de relatório com checagem
  `V1_integridade` = `FAIL` e `verdict == "NOT_VALIDATED"` (V1 é HIGH).
- **T-F9-2 (caminho feliz inalterado):** chamar `validate(...)` com jogador PRESENTE e dados
  íntegros. Esperado: comportamento idêntico ao pré-correção (mesmas checagens, mesma ordem,
  mesmo conteúdo) — nenhuma regressão introduzida pelo curto-circuito.
- **T-F10-1 (VALIDATED alcançável):** construir um relatório em que todas as checagens são
  `PASS` (nenhum `FAIL`, nenhum `LIMITATION`). Esperado: `verdict == "VALIDATED"`. (Pré-correção:
  impossível — sempre `VALIDATED_WITH_LIMITATIONS` por causa dos caveats de rodapé.)
- **T-F10-2 (caveats não rebaixam sozinhos):** relatório todo `PASS` com a lista `limitations`
  não-vazia (os 4 caveats estruturais). Esperado: `verdict == "VALIDATED"` e os caveats ainda
  presentes em `report["limitations"]`.
- **T-F10-3 (LIMITATION de checagem ainda rebaixa):** relatório com ao menos uma checagem de
  status `LIMITATION` e nenhum `FAIL` CRITICAL/HIGH. Esperado:
  `verdict == "VALIDATED_WITH_LIMITATIONS"`.

---

## Provas (executadas nesta entrega)

- `git apply --check` PLAIN vs `f89b25b`: OK.
- `git apply --cached --check` vs `f89b25b`: OK.
- `py_compile` do arquivo pós-patch (cópia temporária no worktree, aplicada e revertida): OK.
- Revert byte-idêntico: `hash-object` antes = depois = `1fe906833b2532ffcef023ed49db3c6177b29e02`.
  Produção permanece BYTE-IDÊNTICA (patch NÃO aplicado).

---

## Regras duras honradas

Sem mudança de limiar, sem tocar decisão/EV, sem inventar critério. Stable intocável. Sem
merge. Commit SÓ docs em `next/fase2-correcao-validation-2x`.
