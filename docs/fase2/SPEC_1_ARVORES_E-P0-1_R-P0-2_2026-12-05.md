# SPEC 1 — E-P0-1 + R-P0-2 (árvores): referência CONSULTIVA, nunca executável

- **Data:** 2026-12-05
- **Plano de referência:** `PLANO_CORRECAO_P0_ESTRATEGIA_RANGES_2026-12-05_v2.md` (§3 E-P0-1 + R-P0-2, §9 Spec 1, D-C6)
- **Base:** tip `7e52a29` · **Correção alegada localizada:** `80a58f2` (branch `fix/p0-1-arvore-referencia-nao-executavel`, repo Stable)
- **Natureza:** ESPECIFICAÇÃO para revisão da Camille. **Nada implementado.** Sem push/merge/deploy. Sem tocar P4/`_is_premium_cards`/carve-out/anti-colisão/Henrique 2.0.
- **Comportamento estratégico:** já aprovado — **D-C6: "árvores nunca executáveis; material de estudo".**
- **Caminho do fluxo:** fluxo completo. Esta spec → revisão da Camille → autorização expressa do Eduardo → implementação → regressão de checkout limpo → evidência. (Gates §6.)

---

## 1. Problema (do plano, §3 E-P0-1 + R-P0-2)
A consulta à árvore roda **antes** do roteamento normal (`preflop_advisor.py:1273-1275`, antes de `infer_live_spot` em `:1279` — portanto antes do branch `threebet_cold` (P0.3) e do call-off/fallback (P4)). A resposta da árvore carrega `node_id` (`:875`), `status='ADVICE'`, `validated=False`, `execution_allowed=False` (`:876-877`), mas **nenhuma flag** `fallback`/`deep_guard`/`multiway_approx` — logo `reference_authority` (`decision_contract.py:97-99`) é verdadeira e `commit_authorized()` retorna `True`. Um `four_bet`/`all_in` da árvore não precisa de autoridade (o gate só rebaixa `call`). Agravante: `TreeBook.lookup` (`preflop_tree_book.py:150-155`) escolhe a árvore mais próxima por distância logarítmica **sem teto**.

Reproduzindo o `decode()` exato, as executáveis são **5, não 1** (`research_only=False`):
`CO_vs_SB_3bet_50`, `CO_vs_SB_3bet_80`, `SB_vs_CO_4bet_50`, `SB_vs_CO_4bet_80`, `SB_vs_CO_4bet_200`.
As SB flatam **JJ/TT vs 4bet** (spot `vs_4bet_or_more`, sem branch próprio no fallback). A `CO_vs_SB_3bet_200` é study-only por uma única mão (AA) — tratada em R-P0-5.

## 2. Abordagem — adotar `80a58f2` por equivalência + fechar lacunas
O mecanismo de `80a58f2` satisfaz D-C6 e a abordagem do §3 ("flag de origem distinta que `reference_authority` exclua" **e** "teto de distância no `TreeBook.lookup`"). A especificação o **adota por equivalência** e acrescenta o que falta para o "pronto quando" completo. **Não** afrouxa o limiar de arrependimento 0,02; **não** apaga as árvores (seguem material de estudo); **não** toca P4.

## 3. Diff esperado
### 3.1 Núcleo = o diff de `80a58f2` (dois arquivos)

**`decision_contract.py`** — exclui a árvore de referência da autoridade executável:
```diff
     has_node = bool(advice.get('node_id'))
     is_postflop = advice.get('phase') == 'postflop'
+    # P0-1: uma ÁRVORE DE REFERÊNCIA (solve/estudo offline) é CONSULTIVA
+    # (origin=CONTEXTUAL_TREE_REFERENCE, validated=False, execution_allowed=False) mas TEM
+    # node_id, então ganhava REFERENCE só por has_node e virava EXECUTÁVEL. A árvore NUNCA é
+    # autoridade de commit; premium segue por SAFETY_PREMIUM (P4 intacta).
+    is_reference_tree = advice.get('origin') == 'CONTEXTUAL_TREE_REFERENCE'
     ...
     reference_authority = (advice.get('status') == 'ADVICE' and has_node
                            and not is_fallback and not is_premium and not is_postflop
-                           and not advice.get('multiway_approx'))
+                           and not advice.get('multiway_approx') and not is_reference_tree)
     ...
+        elif is_reference_tree:
+            blockers.append('REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL')
         elif not is_calloff:
             blockers.append('SEM_AUTORIDADE_VALIDADA')
```

**`preflop_tree_book.py`** — teto de distância contextual no `lookup`:
```diff
+# P0-1: TETO de distância contextual. ln(3)=~1.0986 admite até ~3x de profundidade —
+# cobre a referência bucketizada validada (500bb->200bb = ln(2.5)=0.92) e REJEITA
+# aproximações absurdas (devolve None -> o advise segue o fluxo normal, sem inventar referência).
+MAX_CONTEXT_DISTANCE=math.log(3.0)
     ...
-        node=min(choices,key=lambda x:(x[0],x[1]['id']))[1]
+        best=min(choices,key=lambda x:(x[0],x[1]['id']))
+        if best[0]>MAX_CONTEXT_DISTANCE:return None  # aproximação longe demais -> fluxo normal
+        node=best[1]
```

### 3.2 Ampliação de testes (lacuna a fechar vs `80a58f2`)
`80a58f2` testa só **CO vs SB 3bet 50bb**. A spec exige cobrir, em `test_p0_1_arvore_nao_executavel.py` (estendido) ou arquivo novo:
- **as 5 árvores executáveis** (`CO_vs_SB_3bet_50/80`, `SB_vs_CO_4bet_50/80/200`): cada uma com `origin=CONTEXTUAL_TREE_REFERENCE`, `execution_allowed=False`, `decision_contract.evaluate` **não** retorna `REFERENCE`, `commit_authorized()` **não** retorna `True` por caminho de árvore;
- **`vs_4bet_or_more`** (JJ/TT flatados pelas SB_vs_CO_4bet): mesma invariante;
- **teto de distância**: spot fora de `ln(3)` → `lookup` devolve `None` → fluxo normal; e um caso dentro (500→200) ainda casa;
- **regressão P4**: TT/JJ deep vs 3bet sem nó → fold; AA/KK/QQ/AK preservados; **19 casos P4 + 42 casos P0.3** passam.

## 4. Matriz de comportamento antes/depois
| Entrada | Antes | Depois |
|---|---|---|
| Árvore executável (ex. 22-99 em CO vs SB 3bet 50bb) | `REFERENCE`/`execution_allowed` → **commita CALL** | blocker `REFERENCIA_ARVORE_CONSULTIVA_NAO_EXECUTAVEL` → **não executa** → fluxo normal (P0.3/P4) |
| Mão premium (AA/KK) na mesma linha | commita | **commita igual** (via `SAFETY_PREMIUM`, independe da árvore) |
| Spot fundo demais (ex. 1000bb vs solve 200bb) | casava nó mais próximo | `lookup` → `None` → fluxo normal |
| 500bb → 200bb (ln2.5) | casava | **casa igual** (dentro do teto) |
| Nó validado real | inalterado | **inalterado** |

## 5. Pronto quando (§3 E-P0-1)
(a) testes (pack-free onde possível) provam que o conselho de árvore — nas 5 executáveis, em `vs_3bet` e `vs_4bet_or_more` — nunca recebe autoridade executável; (b) teste de teto de distância; (c) regressão P4 preservada (19 P4 + 42 P0.3); (d) **regressão completa de checkout limpo + hash do commit + saída bruta anexada**, com as 5 falhas pré-existentes (ticket `957af5a`) inalteradas e **sem skip silencioso na evidência** (gates §6.2 e §5); (e) evidência anexada.

## 6. Riscos e limites
- Mudança de **engenharia do contrato**, sem comportamento estratégico novo além de D-C6 (já decidido).
- **Over-block:** nenhum — premium segue por `SAFETY_PREMIUM`; não-premium volta ao fluxo validado/P4.
- `ln(3)` é limiar de **cobertura**, não de estratégia; a fronteira study-only das árvores continua decidida pelo `decode()` (R-P0-5 trata `CO_vs_SB_3bet_200`).
- Depende da flag `origin='CONTEXTUAL_TREE_REFERENCE'` estar presente na resposta da árvore (verificado no diff do `80a58f2`; re-verificar no tip ao implementar).

## 7. Veredito de equivalência de `80a58f2` (read-only)
- ✅ (a) árvore sem autoridade executável — via `is_reference_tree`. ✅ (b) teto `ln(3)`. ✅ (c) P4 (premium por `SAFETY_PREMIUM`).
- ⚠️ **Lacuna 1:** teste cobre só CO vs SB 50bb; faltam as outras 4 executáveis + `vs_4bet_or_more` (§3.2).
- ⚠️ **Lacuna 2:** `262 passed` é alegação do commit, não o pacote de checkout limpo + hash + saída bruta (gate §6.2).
- ⚠️ **Lacuna 3:** vive no Stable, não no Next — local de implementação/verificação é decisão do Eduardo (P-1 fala em "enviar ao remoto"; gate §6.6 proíbe push — conflito a resolver).

## 8. Decisões que dependem do Eduardo (não resolvidas aqui)
1. **Local:** portar `80a58f2` para o **Next** e verificar lá, ou usar a branch `fix/...` do Stable como working branch? (P-1 × gate §6.6.)
2. **Caminho:** confirmar "**por equivalência**" (adotar `80a58f2` + fechar as 3 lacunas) em vez de "do zero".

## 9. Dependências (§3, §9)
- Revisão do híbrido concluída (D-C13 / P-2) — gate da **ordem** da Fase 1.
- Localização de `80a58f2` — **resolvida** (encontrado no Stable).
- Revisão desta spec pela Camille + autorização expressa do Eduardo (gate §6.1) — **pendentes**.
