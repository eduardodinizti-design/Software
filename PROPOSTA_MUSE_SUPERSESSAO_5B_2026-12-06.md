# PROPOSTA — Supersessão do pin de fronteira do Híbrido Muse pelo 5B

**Data:** 2026-12-06
**Branch:** `next/passo5b-impl` (sobre o endurecimento `11258ec` + 5B produção `324e30c`)
**Natureza:** CROSS-WORKSTREAM (5B → Híbrido Muse). **Proposta — NÃO aplicada.**
**Condição do Eduardo:** respec/aposentadoria autorizado **CONDICIONADO a apresentar à
Camille o teste exato + justificativa ANTES de pousar.** Este doc É essa apresentação.

---

## 1. O que muda e por quê

O 5B (candidato A, produção `324e30c`) troca o comparador do dispatch da commit-band vs_3bet
de `SHOVE_ZONE_MAX_BB < _stk` para `SHOVE_ZONE_MAX_BB <= _stk` (`preflop_advisor.py:1496`). Com
isso, em **20,0bb exato**, quando o call-off ABSTÉM (sem range), a banda passa a disparar.

O teste `test_preflop_hibrido_muse.py::test_e2e_fronteira_20bb_exato_inalterado` pinava a
fronteira ANTIGA ("3-A NÃO dispara em 20,0; só 20<stack<=25"). Com o 5B esse pin fica
**factualmente incorreto** e o teste falha de forma **determinística** (a banda agora dispara em
20,0). A falha é ESPERADA e correta — não é regressão; é o pin velho sendo superado.

O pin canônico e determinístico do 20,0 passou a ser **`test_passo5b_20bb.py`** (15/15 verde,
com guarda anti-sombra), que não injeta `to_call/pot` e exercita o ramo de abstenção do call-off
diretamente.

## 2. Comportamento REAL medido (Next + 5B, setup `_vs3bet` do Muse, pko_icm/bubble)

| stack | TT | JJ | AA | banda (`COLD_3BET_COMMIT_BAND_21_25`) |
|---|---|---|---|---|
| 19,8 | all_in | all_in | all_in | não dispara |
| **19,9** | all_in | all_in | all_in | **não dispara** (guarda do outro lado) |
| **20,0** | **fold** | **fold** | **call** | **dispara** (núcleo call-off; não-núcleo folda) |
| 20,1 | fold | fold | call | dispara |
| 21,0 | fold | fold | call | dispara |

→ Em 20,0 o candidato A é fiel: núcleo (AA) flata/call-off; não-núcleo (TT/JJ) folda pela banda;
e 19,9 (abaixo do piso) preserva push/fold sem banda.

## 3. Diff EXATO proposto (a validar/pousar só após OK da Camille + Eduardo)

```diff
 @_e2e
-def test_e2e_fronteira_20bb_exato_inalterado():
-    # 20bb EXATO: 3-A NÃO dispara (só 20<stack<=25). Comportamento preservado.
-    r = _adv().advise_from_reading(_vs3bet(20.0), CARDS['TT'], mode='pko_icm', stage='bubble')
-    assert 'COLD_3BET_COMMIT_BAND_21_25' not in (r.get('caveats') or [])
+def test_e2e_fronteira_20bb_exato_na_banda_5b():
+    # SUPERSEDIDO PELO 5B (candidato A, aprovado pelo Eduardo 2026-12-06): em 20,0bb exato a
+    # commit-band DISPARA quando o call-off abstém (comparador <= inclusivo no piso). ANTES este
+    # teste pinava a fronteira antiga (banda só em 20<stack<=25; 20,0 NÃO disparava). O pin
+    # canônico determinístico do 20,0 passou a ser test_passo5b_20bb.py.
+    r = _adv().advise_from_reading(_vs3bet(20.0), CARDS['TT'], mode='pko_icm', stage='bubble')
+    assert 'COLD_3BET_COMMIT_BAND_21_25' in (r.get('caveats') or [])   # banda dispara em 20,0 (5B)
+    assert r.get('recommended') == 'fold'                              # TT não-núcleo folda pela banda
+    # guarda do OUTRO lado da fronteira: 19,9 (abaixo do piso) NÃO dispara a banda
+    r199 = _adv().advise_from_reading(_vs3bet(19.9), CARDS['TT'], mode='pko_icm', stage='bubble')
+    assert 'COLD_3BET_COMMIT_BAND_21_25' not in (r199.get('caveats') or [])
```

Alternativa (se a Camille preferir): **aposentar** o teste (removê-lo), já que `test_passo5b_20bb.py`
cobre o 20,0 de forma determinística e pack-independente. A proposta acima (atualizar em vez de
remover) preserva a cobertura e2e via `advise_from_reading` no formato real.

## 4. Nota de docstring do módulo (débito a reconciliar)

O docstring do módulo (`test_preflop_hibrido_muse.py:12`) ainda descreve o Item 3-A como
"só 20<stack<=25; ... 20bb exato intacto." Ao pousar o diff, atualizar essa linha para refletir
o piso inclusivo do 5B. (Fora do escopo desta proposta até a autorização.)

## 5. Status

- **NÃO aplicado.** O teste do Muse permanece como está nesta branch (falha esperada no O-6 do 5B).
- Aguarda **revisão da Camille** (teste exato acima) + **autorização do Eduardo** para pousar.
- Os demais testes do Muse (21/22/25bb — `test_e2e_banda_21_25_*`) permanecem inalterados e verdes.
