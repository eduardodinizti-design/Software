# SPEC — Correção Fase 2, módulo 2.4 `villain_intel.py` (2026-12-06)

**Branch:** `next/fase2-correcao-villain-intel` (tip `63732a8`)
**Escopo:** SÓ DOCS. Patch byte-exato acompanha (`DIFF_FASE2_VILLAIN_INTEL_2026-12-06.patch`), **NÃO aplicado** à árvore de produção.
**Natureza do módulo:** camada SOMBRA (zero decisão, zero EV; isolamento provado em F-1/F-2). Nenhum limiar/número é alterado por esta correção; implementação é ordem SEPARADA.

---

## Achado F-6 — `player_type` sem o gate de ações pós-flop

### Defeito
A dimensão `player_type` é derivada de VPIP **e** do AF (`afv`). A guarda atual libera a
classificação apenas com:

```python
if self._ev(vpip) and isinstance(afv, (int, float)):
    loose_passive = vpip["shrunk"] >= _LOOSE and afv < _AF_PASS
    add(True, "RECREATIONAL" if loose_passive else "REGULAR", "player_type", ["vpip", "af"], "geral")
```

`add(True, ...)` chama `_mk_tag` com `status="EVIDENCIA"` **incondicionalmente**. Já a dimensão
`aggression` — que também usa o AF — exige um piso de **≥ 20 ações pós-flop**
(`af.post_call + af.post_aggr >= 20`) antes de tratar o AF como evidência; abaixo disso ela rebaixa
para HIPOTESE. `player_type` não aplica esse piso. Resultado: com pouquíssimas ações pós-flop, o AF
é ruído, mas `player_type` carimba **EVIDENCIA** sobre esse AF ruidoso — um selo de evidência
indevido sobre uma classificação que depende de um número que a própria base do módulo considera
insuficiente.

### Correção desenhada
Aplicar a `player_type` **o mesmo piso que `aggression` já exige**, reusando a constante
**EXISTENTE** `_MIN_POSTFLOP_ACTIONS = 20` (número existente — a correção apenas dá nome ao `20`
literal que já estava na guarda de `aggression`; nenhum limiar novo, nenhum valor alterado):

- Acima do gate (`_post_actions >= _MIN_POSTFLOP_ACTIONS`): comportamento **idêntico** ao atual —
  `RECREATIONAL`/`REGULAR` com `EVIDENCIA`.
- Abaixo do gate: a classificação vira **HIPOTESE**
  (`{"tag": "RECREATIONAL/REGULAR", "dimension": "player_type", "status": "HIPOTESE",
  "reason": "poucas acoes pos-flop p/ AF"}`), espelhando exatamente o tratamento de `aggression`.
  `_mk_tag` **não** é chamado, logo não carimba EVIDENCIA sobre AF abaixo do piso.

O literal `20` da guarda de `aggression` também passa a referenciar `_MIN_POSTFLOP_ACTIONS` (mesmo
valor, nome explícito) para que a fonte do piso seja única e óbvia. `_post_actions` é extraído uma
vez (`af.post_call + af.post_aggr`) e reusado nas duas guardas — sem mudança de semântica.

---

## Achado F-5 (lado 2.4) — documentar o papel de `_CBET_EXCESSIVE = 0.70`

### Situação
`_CBET_EXCESSIVE = 0.70` na 2.4 é o limiar de **DETECÇÃO** (ponto-estimativa): a c-bet ENCOLHIDA
precisa atingir `0.70` para este módulo sequer **LEVANTAR** a vulnerabilidade `EXCESSIVE_CBET`
(ver `opportunities()`). A 2.5 (`counter_hypotheses`) usa um alvo de **ROBUSTEZ** separado:
`_VULN_SPEC["EXCESSIVE_CBET"]["target"] = 0.65`, que exige o **limite pessimista** do IC95 ≥ 0.65
para liberar o teste de sombra.

### Correção desenhada
Apenas **documentar** (comentário) que `0.70` (detecção, ponto) e `0.65` (robustez, IC inferior)
medem coisas diferentes e podem legitimamente divergir — não são o mesmo número. **Nenhum número
muda.** O alinhamento eventual dos dois é o achado **F-4**, que é **DECISÃO DO EDUARDO** e NÃO faz
parte desta correção.

---

## Plano de testes (LISTADO — não implementar nesta ordem)

Camada sombra; os testes abaixo exercitam `VillainIntel.classify`/`signals` com modelos sintéticos.

1. **F-6 abaixo do gate → HIPOTESE, sem EVIDENCIA.** Modelo com VPIP válido (`self._ev(vpip)` True) e
   `afv` numérico, porém `post_call + post_aggr < 20`. Esperado: nenhuma tag `player_type` com
   `status == "EVIDENCIA"`; existe exatamente uma entrada `player_type` em `hypotheses` com
   `status == "HIPOTESE"` e `reason == "poucas acoes pos-flop p/ AF"`.
2. **F-6 acima do gate → idêntico ao comportamento atual.** Mesmo modelo com
   `post_call + post_aggr >= 20`. Esperado: tag `player_type` `RECREATIONAL`/`REGULAR` com
   `EVIDENCIA`, byte-por-byte igual ao resultado pré-correção (incluindo `stats_used`/`context`);
   nenhuma entrada `player_type` em `hypotheses`.
3. **F-6 paridade com `aggression`.** Para o mesmo `_post_actions`, `player_type` e `aggression`
   concordam sobre ser EVIDENCIA vs HIPOTESE (ambas governadas pelo mesmo piso).
4. **F-6 fronteira do piso.** `_post_actions == 19` → HIPOTESE; `_post_actions == 20` → EVIDENCIA
   (piso é `>=`).
5. **F-5 invariância numérica.** Confirmar que `_CBET_EXCESSIVE == 0.70` e que a detecção de
   `EXCESSIVE_CBET` em `opportunities()` dispara exatamente no mesmo ponto de antes (comentário não
   altera comportamento).
6. **Regressão geral.** Suíte existente `test_villain_intel.py` permanece verde (dimensões
   `range_width`, `exploit`, `BOT_SUSPECT` etc. inalteradas).

---

## Prova (ver nota de resolução)

- `git apply --check` PLAIN e `--cached` do patch contra `63732a8`: **OK**.
- `py_compile` do arquivo pós-patch (em cópia temporária descartável): **OK**.
- Árvore de produção `villain_intel.py` permanece **byte-idêntica** (blob `79402565…`).

## Itens em aberto / decisão

- **F-4** (alinhar `0.70` da 2.4 com `0.65` da 2.5) é decisão do Eduardo — fora do escopo desta
  correção. Esta spec apenas documenta a distinção; não propõe alterar nenhum dos dois números.
