# NOTA DE RESOLUÇÃO DE DESENHO — Passo 3 (E-P0-2), diff byte-exato

**Data:** 2026-12-06 · **Base:** `418106db13a457d604da75ea2fb94842b3d66298`.
**Patch:** `DIFF_EP02_PASSO3_2026-12-06.patch` (NÃO aplicado — produção byte-idêntica à base).
**Spec de origem:** `SPEC_EP02_PASSO3_POTE_3BET_INALCANCAVEL_2026-12-06.md` (D-C7).
**Autorização:** pacote de decisões Camille/Eduardo (AC-1, AC-2, AC-4, AC-5; AC-3 resolvido aqui).
**Natureza:** SÓ diff + nota. Não aplicar, não implementar.

---

## 1. Validação do patch
- `python -m py_compile suprema_state.py protobuf_state.py postflop_advisor.py` → **OK** (resultado hipotético compila).
- `git apply --check DIFF_EP02_PASSO3_2026-12-06.patch` → **OK (plain)** e **OK (--cached)**. Patch em LF puro (0 linhas com CR), casa com os blobs LF da base (autocrlf=true no working tree).
- `git diff --stat 418106d -- <os 3 arquivos>` = **vazio** → produção byte-idêntica à base. Commit só de docs (o `.patch` + esta nota).
- Stat do patch: `suprema_state.py` +15/−1, `protobuf_state.py` +19/−2, `postflop_advisor.py` +7/−0.

## 2. Pontos de inserção exatos (linhas da base `418106d`)

### 2.1 `suprema_state.py` (construtor Suprema, stateful)
- **Init do contador** — em `_reset_hand`, logo após `self._pf_max_bet = 0.0` (base :170): `+ self._pf_raise_count = 0`. Espelha o ciclo de vida de `_pf_max_bet` (zera por mão).
- **Incremento** — no loop de ingestão, dentro do `if` do novo topo pré-flop (base :317-319), após `self.preflop_aggressor_seat = seat`: `+ self._pf_raise_count = getattr(self, '_pf_raise_count', 0) + 1`. Dispara exatamente quando a condição `_cr > BB and _cr > _pf_max_bet` é verdadeira.
- **Derivação** — substitui a linha única `pot_type = 'multiway' if len(in_hand) > 2 else None` (base :509) pelo bloco de precedência (multiway → HU+raises≥2='three_bet' → None).

### 2.2 `protobuf_state.py` (construtor PPPoker, tracker cross-frame)
- **Campo no tracker** — `_InitiativeTracker._reset` (base :44): acrescenta `'raise_count': 0` ao dict de estado da mão.
- **Incremento** — em `observe`, no `if` do novo topo (base :68-70), após `st['agg_uid'] = p.get('uid')`: `+ st['raise_count'] += 1`.
- **Acessor novo** — método `preflop_raises(self, table_key=None)` inserido após `observe` (antes de `reset`): devolve `st['raise_count']` (0 se mão desconhecida). Contrato de `observe` **inalterado** (ainda devolve `agg_uid`) — nenhum chamador existente afetado.
- **Derivação** — substitui `pot_type = 'multiway' if len(players) > 2 else None` (base :251) pelo bloco de precedência, usando `_INITIATIVE.preflop_raises(table_key)` (`table_key` e `players` já em escopo ali, usados em :232).

### 2.3 `postflop_advisor.py` (advisor — ver DESVIO em §4)
- **Normalização AC-5** — bloco inserido imediatamente ANTES do comentário "Tipos de pote fora da cobertura" (base :507), portanto antes do dispatch `:509`:
  ```python
  if pot_type == 'three_bet' and spr is None:
      pot_type = None
  ```
  `spr` já está computado (base :443) e em escopo. O dispatch `:509` em si fica **inalterado**.

## 3. Decisões aplicadas
- **AC-1 (fronteira offline aceita):** sem observação cross-frame dos raises, `raise_count` fica 0/1 → a derivação devolve `None` (ou `'multiway'`). `'three_bet'` só é afirmado com os raises GENUINAMENTE observados. Nenhuma persistência nova de histórico — preserva o atual no single-snapshot/offline.
- **AC-2 (4bet incluído):** a regra é `raises >= 2`, que cobre 3bet (==2) e 4bet+ (>=3). Sem ramo próprio p/ 4bet (reusa o ramo 3bet, como decidido).
- **AC-4 (não introduzir `'single_raised'`):** single-raised HU (`raises==1`) e limpado (`raises==0`) continuam `None`. Nenhum rótulo novo além de `'three_bet'`.
- **AC-5 (portão por SPR presente):** implementado como normalização `'three_bet'→None` quando `spr is None` — ver §4 (DESVIO do ponto de inserção literal).

## 4. AC-3 RESOLVIDO (semântica do incremento)
A regra é **"novo topo de aposta pré-flop"**, idêntica nos dois construtores:
- **Blind não conta:** Suprema exige `_cr > BB`; protobuf exige `act==7` (bet/raise; posts de blind são act 8/9/10) **e** `bet_bb > 1.0`. O post de BB (=1bb) não dispara.
- **Re-leitura do MESMO raise não conta 2×:** a condição exige exceder ESTRITAMENTE o topo anterior (`_cr > _pf_max_bet` / `bet_bb > max_bet_bb`). Reobservar o mesmo valor em outro frame não incrementa.
- **All-in curto que não excede o topo atual NÃO é raise novo:** `_cr <= topo` → não incrementa (é call/short, não re-raise).
- **Semântica resultante:** `0`=limpado, `1`=open, `2`=3bet, `>=3`=4bet+.
- **Verificação do shape real:** a condição de incremento reusa a MESMA condição que já deriva `preflop_aggressor_seat`/`_pf_max_bet` (Suprema :317) e `agg_uid`/`max_bet_bb` (protobuf :68) na base — ou seja, o shape dos frames que alimenta o contador é exatamente o já exercido/validado em produção para a iniciativa. **Nenhuma surpresa no shape que quebre a semântica — não foi preciso PARAR.**

## 5. DESVIO sinalizado (nunca absorvido em silêncio) — AC-5

**A AC-5, como redigida literalmente** ("o dispatch `:509` só roteia quando `spr is not None`; com `spr=None` a mão segue o fluxo normal de hoje, byte-idêntico; é a única mudança no advisor"), **NÃO é byte-idêntica se implementada como um gate `and spr is not None` apenas no `:509`.** Motivo provado no código da base:
- Os gates a jusante que liberam c-bet-range / bet-check-bet / barris exigem `pot_type in (None, 'single_raised', 'unknown')` — base `:1018, :1053, :1065, :1238, :1258, :1271`. `'three_bet'` **não** pertence a esse conjunto.
- Hoje um pote 3bet HU chega rotulado `None` (ramo morto) → PASSA por esses gates (fluxo normal completo).
- Com um gate só no `:509`, quando `spr=None` o pote ficaria rotulado `'three_bet'`, pularia o ramo, e então **FALHARIA** todos aqueles gates → c-bet/barril SUPRIMIDOS → **comportamento diferente de hoje** (não byte-idêntico).

**Resolução fiel ao INTENTO da AC-5** (o "byte-idêntico quando spr=None"): rebaixar `'three_bet'→None` ANTES do `:509`. Assim, com `spr=None`, TODO o restante (incl. os gates `pot_type in (None,...)`) vê `None` — **exatamente o fluxo de hoje**. É igualmente "uma única mudança no advisor" (um bloco pequeno), apenas num ponto de inserção diferente do literal. Este desvio de PONTO DE INSERÇÃO (não de intento) está sinalizado aqui para a Camille ratificar: a redação literal ("gate no :509") produziria o oposto do objetivo declarado.

## 6. Testes existentes a tratar na implementação (não alterados aqui)
Afirmam sobre `pot_type` / o ramo 3bet / os construtores (24 arquivos tocam os símbolos; os diretamente relevantes):
- `test_suprema_state.py`, `test_protobuf_state.py` — construtores: receberão os testes de caminho vivo T-A1/T-A2 (frames open+3bet → `pot_type=='three_bet'`) e os negativos T-A3 (single-raise→None; 3-way→multiway; não-observado→None).
- `test_postflop_advisor.py`, `test_postflop_barrel.py`, `test_postflop_homologation.py`, `test_hand_history.py` — já passam `pot_type` explícito (incl. `'single_raised'`/`'three_bet'` em homologação). A implementação deve rodá-los para a prova relativa O-6 e confirmar que o ramo com `spr` presente e sem `spr` se comporta como esta nota prevê.
- `test_pppoker_replay.py`, `test_pppoker_postflop_wiring.py` — caminho protobuf: confirmar que o single-snapshot continua `None` (AC-1).

## 7. Regressão (critério (ii) / O-6) — para a fase de implementação
Evidência isolada dos 3 arquivos + prova relativa base `418106d` vs tip (suíte completa nos dois, mesmo ambiente; nenhuma falha nova fora das pré-existentes/ambientais). Preservação: `test_commit_authority_fase0.py` (P1), `test_preflop_fallback_hand_aware.py` (P4), `test_preflop_cold3bet_deep.py` (P0.3), suíte pós-flop. Skip registrado se faltar pack, nunca silenciado.

## 8. Sequenciamento (registro, não resolver agora)
Este diff toca `postflop_advisor.py` (bloco AC-5) e os dois construtores. Os diffs 5A/5B tocam `preflop_advisor.py` contra a MESMA base `418106d`; são arquivos distintos deste diff — sem sobreposição de arquivo com o Passo 3. A ordem de implementação entre frentes é decisão de ordem futura.
