# NOTA DE RESOLUÇÃO — DIFF do Passo 4 (E-P0-3)

**Data:** 2026-12-06 · **Base:** `418106db13a457d604da75ea2fb94842b3d66298` · **Branch:** `next/ep03-passo4`.
**Patch:** `DIFF_EP03_PASSO4_2026-12-06.patch` (NÃO aplicado — produção byte-idêntica à base).
**Decisões autorizadas:** D-P4-A/B/C = **MANTER** (nenhum default muda); AC-B1 caveat =
`DECISION_NO_RANGE_DEFAULT_POLICY`; AC-B3 = **docstring + caveat apenas** (sem marcador por branch).

## 1. O que o patch faz (2 hunks, só `postflop_advisor.py`)
Função-núcleo real = **`_advise_postflop_impl`** (o `advise_postflop` público em `:384` é wrapper).
- **Hunk 1 (docstring da política):** parágrafo no docstring de `_advise_postflop_impl` (após a linha
  "Sem range, cai no comportamento da Fase 1.") declarando que os ramos de equidade são decisórios
  **só com `villain_range`** (OCR/lab, range dos packs validados) e **inertes sob Suprema/protobuf**
  (`equity=None`), onde a decisão vem dos defaults; a proveniência é marcada no caveat. **Nenhum código
  executável.**
- **Hunk 2 (ponto de emissão):** um `else:` no bloco `if equity is not None:` (logo após
  `info['equity'] = round(equity, 4)`), com um comentário de política e **uma** instrução:
  `caveats.append('DECISION_NO_RANGE_DEFAULT_POLICY')`.

**Nenhum default muda:** o patch não altera nenhuma condição/recomendação/sizing; só acrescenta o docstring
e o append do caveat no ramo `equity is None`.

## 2. Ponto EXATO de emissão — uma vez por decisão, SEM duplicar
- **Local:** o `else` do `if equity is not None:` em `_advise_postflop_impl` (contexto do hunk 2 do patch:
  imediatamente após `info['equity'] = round(equity, 4)`, antes da linha em branco que precede
  `# ---- Enfrentando uma aposta ----`). Base `418106d`: o `if` fica em `:552` e o `info['equity']` em `:558`.
- **Por que uma vez por decisão:** o append incide na lista `caveats` **uma única vez**. Todo `return info`
  subsequente do caminho principal compõe a lista como `caveats + [...]` (ou `info.update(..., caveats=caveats)`),
  preservando e **não duplicando** o marcador. Rebinds de `caveats` após o ponto são todos do tipo
  `caveats = caveats + [...]` (ex.: `:551` profile, `:1208`/`:1216`/`:1227` strong, `:1242` `_cv` da c-bet
  de range) → preservam o item. O **único** `caveats = list(BASE_CAVEATS)` (init fresco, `:454`) está
  **ANTES** do ponto de emissão → não apaga o marcador.
- **Por que nunca no caminho COM range:** o append está no `else` de `equity is not None`; quando há
  `villain_range` (OCR/lab) `equity` é float → o `else` não executa → o marcador **não** é emitido e a
  decisão com equidade fica **byte-idêntica**. (Separação do reescopo satisfeita.)

### 2.1 Fronteira de cobertura (desvio sinalizado — NÃO resolver aqui)
Returns ANTES do ponto de emissão (não recebem o marcador):
- **Abstenções** `:421-438` (`NO_BOARD`, `UNREADABLE_CARDS`, `HERO_BOARD_CARD_CONFLICT`, `POT_UNKNOWN`,
  `TO_CALL_UNKNOWN`) — **corretamente** fora: são ABSTAIN, não decisões.
- **Dispatch de pote 3bet** `:515` (`return _advise_three_bet_pot(...)`) — caminho SEPARADO, com sua própria
  lista de caveats (`:218`), que NÃO passa pelo ponto de emissão. Em Suprema/protobuf esse branch é
  **live-dormant** (depende de `pot_type=='three_bet'`, inalcançável hoje — é o Passo 3). Logo, nas decisões
  vivas atuais de Suprema/protobuf, TODO conselho passa pelo caminho principal e recebe o marcador. **Desvio
  registrado:** se/quando o Passo 3 ligar o pote 3bet, o branch 3bet não emitirá este caveat sem um ponto
  próprio — item para a fase de implementação do Passo 3/4 avaliar, fora do escopo deste diff.

## 3. Testes de caveat existentes que PODEM ser afetados (só listar — implementação trata)
Varredura em `test_*.py`. **Afirmações de pertencimento** (`assertIn` / `assertNotIn` / `any(... in ...)` /
`startswith`) são **imunes** a um caveat novo — incluem toda a suíte `test_postflop_advisor.py`,
`test_postflop_adjustments.py` (0 `villain_range` → todas as chamadas são sem-range e GANHAM o marcador, mas
só usam pertencimento), `test_postflop_counterexamples.py`, `test_postflop_freq_agressor.py`,
`test_multiway_guard.py`, `test_nash_shadow.py`, etc.

**Afirmações de IGUALDADE EXATA de `caveats`** (as únicas que quebrariam se o dict ganhasse o marcador) —
todas verificadas como usando **advice SINTÉTICO** (dict fabricado no teste), não saída real de
`advise_postflop` sem range → **não impactadas**. Listadas para re-confirmação na implementação:
- `test_postflop_cheap_defense.py:68` — `base['caveats'] == ['X', 'CHEAP_CALL_SHADOW']`; `base` é dict
  fabricado (`:63-64`, `'caveats': ['X']`) p/ testar `attach_cheap_defense_shadow`. Não chama o advisor.
- `test_anticolisao_wiring.py:123` (`== ['X']`) e `:150` (`== ['X','DUO_AVOID_SHADOW']`) — advice injetado.
- `test_nvt_policy.py:44` — `adv['caveats'] == ['BASE']` — advice injetado.

Conclusão da varredura: **nenhum teste existente afirma lista exata de caveats sobre uma decisão real
sem-range** → o patch não quebra a suíte por este caveat. (Mesmo assim, a fase de implementação deve rodar a
suíte completa e confirmar — O-6.)

## 4. Provas executadas
- `git apply --check --cached DIFF_EP03_PASSO4_2026-12-06.patch` → **OK** (index/LF).
- `git apply --check DIFF_EP03_PASSO4_2026-12-06.patch` → **OK** (checkout/worktree).
- Aplicação temporária + `python -c "py_compile ... doraise=True"` → **py_compile OK**; `grep -c` do caveat
  no arquivo aplicado = 2 (1 menção no docstring + 1 emissão) → **revertido**.
- `git status` de `postflop_advisor.py` após reverter = **vazio** → produção **byte-idêntica à base**
  (patch NÃO aplicado).

## 5. Limites
Documento + patch (não aplicado); nenhuma mudança de produção. Commit de docs em `next/ep03-passo4`, push só
nela, sem merge/deploy, Stable intocado. Próximo: revisão da Camille → autorização do Eduardo → aplicação do
patch (fase de implementação) com a suíte completa + O-6.
