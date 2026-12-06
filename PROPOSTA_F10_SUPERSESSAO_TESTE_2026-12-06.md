# PROPOSTA — Supersessão do teste pré-existente pelo F-10(A)

**Data:** 2026-12-06
**Branch:** `next/fase2-correcao-validation-2x-impl` @ `43071f4`
**Alvo:** `test_pipeline_2x_validation.py::TestValidacao26::test_veredito_sem_falhas_criticas`
**Natureza:** PROPOSTA (Stage 1 — padrão Muse). O diff abaixo NÃO foi aplicado nem commitado.
Aguarda OK da Camille + autorização de pouso. O teste permanece intocado.
**Autorização de fundo:** Eduardo autorizou F-10 = opção A (18:18) e autorizou atualizar o
teste pré-existente que codificava o bug — mas o pouso só ocorre após o OK da Camille.

---

## (a) Diff exato proposto

```diff
diff --git a/test_pipeline_2x_validation.py b/test_pipeline_2x_validation.py
--- a/test_pipeline_2x_validation.py
+++ b/test_pipeline_2x_validation.py
@@ -112,7 +112,7 @@
 
     def test_veredito_sem_falhas_criticas(self):
         self.assertEqual(self.report["failures"], [])
-        self.assertEqual(self.report["verdict"], "VALIDATED_WITH_LIMITATIONS")
+        self.assertEqual(self.report["verdict"], "VALIDATED")
         self.assertTrue(self.report["limitations"])
 
     def test_isolamento_runtime(self):
```

Uma única linha muda (a asserção do veredito). As outras duas asserções do método são
MANTIDAS de propósito:
- `self.assertEqual(self.report["failures"], [])` — segue provando ausência de FAIL.
- `self.assertTrue(self.report["limitations"])` — segue provando que os caveats estruturais
  continuam REPORTADOS em `limitations` (ponto central do F-10(A): o veredito deixa de ser
  rebaixado pelos caveats de rodapé, mas os caveats permanecem visíveis).

Verificação (read-only, sem tocar o arquivo): `git apply --check` do diff acima vs `43071f4`
= OK. `hash-object` do teste antes e depois da verificação = `fcc5afc...` (inalterado).

---

## (b) Justificativa

O teste `test_veredito_sem_falhas_criticas`, na forma pré-F-10, afirma que um pipeline LIMPO
(nenhuma checagem FAIL; `report["failures"] == []`) produz `verdict == "VALIDATED_WITH_LIMITATIONS"`.
Isso É LITERALMENTE o bug que o F-10 descreve e corrige: como a lista `limitations` é sempre
não-vazia (4 caveats estruturais honestos — `field_stats` não segmentado por plataforma,
segmentações indisponíveis, sizing proxy em múltiplos de BB, showdown ≠ range completo), o
critério antigo `elif failures or limitations` tornava o veredito `VALIDATED` **inalcançável
por construção**. O teste, portanto, fixava o comportamento bugado como se fosse esperado.

Com o F-10 opção A (já aceito e já pousado em produção no commit `ef5cadb`, byte-exato ao patch
aprovado), o veredito passa a derivar das CHECAGENS — FAIL por severidade + checagens com
status `LIMITATION` — e não da lista `limitations` informativa. Para o fixture limpo deste
teste (sem FAIL e sem checagem de status `LIMITATION`), o veredito correto agora é `VALIDATED`,
com os caveats estruturais ainda presentes em `report["limitations"]`.

Logo, a falha deste teste no O-6 (base `f89b25b`: 11 passed → tip `43071f4`: 15 passed, 1
failed) **não é regressão de produto**: é consequência DIRETA e ESPERADA da correção F-10(A)
já aceita. A atualização proposta apenas realinha a asserção ao comportamento corrigido,
mantendo a intenção original do teste ("sem falhas críticas") e preservando a prova de que os
caveats seguem reportados.

Evidência de que a asserção corrigida passa: a mensagem de falha do O-6 no tip foi exatamente
`AssertionError: 'VALIDATED' != 'VALIDATED_WITH_LIMITATIONS'` — ou seja, o relatório do fixture
já produz `verdict == "VALIDATED"` e `report["limitations"]` continua não-vazia.

---

## (c) Estado e próximos passos (HOLD)

- **Stage 1 (este doc):** proposta produzida. Teste NÃO alterado, NÃO commitado. Produção
  (`ef5cadb`) e testes novos (`43071f4`) intocados.
- **AGUARDA:** OK da Camille sobre este diff + autorização de pouso (padrão Muse).
- **Stage 2 (após OK):** aplicar o ajuste do teste em commit SEPARADO rotulado (supersessão
  F-10), rodar O-6 (esperado ZERO falhas na validation-2x) e reportar o SHA final para fechar
  o `wt-impl-val`.

Regras duras honradas: nenhuma mudança de limiar, decisão ou EV; supersessão restrita à
asserção que o F-10(A) corrige; Stable intocável; sem merge.
