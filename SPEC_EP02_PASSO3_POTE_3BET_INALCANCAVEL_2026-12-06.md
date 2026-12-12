# SPEC — Passo 3 (E-P0-2): pote 3bet inalcançável no vivo

**Data:** 2026-12-06 · **Natureza:** especificação (documento) — **nenhum código de produção**.
**Base:** `418106db13a457d604da75ea2fb94842b3d66298` (tip de `next/rp01-passo2`).
**Decisão que rege (não rediscutir):** **D-C7** — ligar `pot_type='three_bet'` a partir do histórico de ação
pré-flop, **sem reescrever a estratégia do branch**; apagar o branch está descartado. Só tornar alcançável.
**Fluxo:** spec → revisão Camille → autorização Eduardo → diff → implementação.

> **ACHADO BLOQUEANTE-PARCIAL (ler primeiro, §2.3):** nenhum dos dois construtores retém hoje uma
> **contagem de raises pré-flop**; ambos guardam só o ÚLTIMO agressor + a MAIOR aposta pré-flop. Os
> trackers OBSERVAM cada raise quadro-a-quadro (é assim que acham o agressor), então a derivação do
> 3bet é viável **no caminho VIVO cross-frame** (Suprema e PPPoker ao vivo). No caminho de **1 snapshot
> / offline / entrada no pós-flop** (replays, capturas), os raises pré-flop não são observados → o 3bet
> NÃO é derivável ali → `pot_type` fica `None` (comportamento atual, seguro). A premissa da D-C7 ("o
> estado já tem o histórico") é **verdadeira no vivo, falsa no single-snapshot**. Não paro: o caminho
> que importa p/ jogar observa cross-frame e o caso degradado preserva o comportamento atual. Mas isto
> é o ponto de decisão nº1 — ver [A CONFIRMAR] AC-1.

---

## 1. Citações reconfirmadas na base `418106d`

### 1.1 O branch morto
- `postflop_advisor.py:206-285` — `def _advise_three_bet_pot(info, strength, bclass, caveats, *, pot, to_call, hero_stack, spr, street, equity=None)`. Docstring (`:208`): "Heurística pós-flop para 3bet pot **HEADS-UP** (antes abstinha)". É HU por construção.
- Constantes do branch: `_STRONG` (`:31-32`), `_MARGINAL = ('second_pair','third_pair','low_pair','underpair')` (`:33`), `SPR_COMMIT_3BET = 4.0` (`:102`).
- Comportamentos que distinguem o branch:
  - `low_spr = spr is None or spr <= SPR_COMMIT_3BET` (`:224`) — **SPR ausente conta como baixo**.
  - monstro DOMINADO por range fornecido folda (`:234-237`, só se `equity` dado).
  - `top_pair` low-SPR → **call** `TOP_PAIR_COMMITS_LOW_SPR` (`:250-251`); deep → **fold** `TOP_PAIR_DEEP_3BET_POLARIZED_FOLD` (`:253-254`).
  - `_MARGINAL` → fold `MARGINAL_FOLD_VS_3BET_RANGE` (`:256-258`).
  - **draw sem implied**: `:259-265`, caveat `DRAW_DIRECT_ODDS_NO_IMPLIED_3BET` (`:264`). **Divergência da auditoria registrada:** a ordem cita `:258-265`; na base `418106d` a linha `:258` é o `return info` do ramo `_MARGINAL`, e o ramo de draw é `:259-265` (caveat em `:264`). Off-by-one.
  - to_call==0: strong→bet (`:269-273`), draw→semi-blefe (`:274-278`), top_pair→bet (`:279-282`), resto→check (`:283-284`).

### 1.2 Quem consome `pot_type` no advisor
- Kwarg da função principal: `postflop_advisor.py:404` (`... aggressor=None, villain_range=None, pot_type=None, ...`).
- `spr = round(hero_stack / pot, 2) if ... and pot else None` (`:443`).
- **Dispatch do branch:** `:509` `if pot_type == 'three_bet':` → computa `_eq3` vs range fornecido (`:513-514`) → `return _advise_three_bet_pot(...)` (`:515-516`). **É um return ANTES do Monte Carlo principal e de toda a maquinaria de c-bet/barril** (comentário `:507-508`).
- `:522` `if pot_type == 'multiway':` (penalidade de equity + bloqueio de blefe); `n_opp` default `2 if pot_type=='multiway' else 1` (`:520`).
- Gates que preservam o fluxo normal SÓ fora de 3bet/multiway: `pot_type in (None,'single_raised','unknown')` em `:1018, :1053, :1065, :1238, :1258, :1271` (c-bet range, bet-check-bet, barris, etc.).

### 1.3 Os dois construtores de estado (produzem só 'multiway'/None)
- `suprema_state.py:509` — `pot_type = 'multiway' if len(in_hand) > 2 else None`.
- `protobuf_state.py:251` — `pot_type = 'multiway' if len(players) > 2 else None`.
- Ambos PASSAM `pot_type` adiante automaticamente: `suprema_state.py:532` (na montagem do `state`) e `:618` (`advise_postflop(..., pot_type=state.get('pot_type'), ...)`); `protobuf_state.py:255` e `:293` (mesmo `advise_postflop(..., pot_type=state.get('pot_type'), ...)`).
- **Consequência:** a mudança vive SÓ na derivação dos construtores. O advisor já consome `pot_type` e o dispatch `:509` já existe — **zero mudança no advisor**.
- `'single_raised'`/`'unknown'` NÃO são produzidos por nenhum construtor vivo (só por `homologate_srp.py`, `postflop_homologation.py`, `leak_audit.py`, `hand_history.py` — testes/auditoria). Fora de escopo introduzi-los.

---

## 2. Mapa do histórico pré-flop e ONDE a derivação deve viver

### 2.1 Suprema (`suprema_state.py`, stateful/streaming)
- Loop de ingestão `:309-319`: a cada frame, se um jogador tem `chips_round` (aposta da rua) acima do BB **e acima do maior já visto** (`self._pf_max_bet`), atualiza `self._pf_max_bet` e `self.preflop_aggressor_seat = seat` (só no pré, `not self.board`).
- `self._pf_max_bet` (maior aposta pré-flop, fichas) e `self.preflop_aggressor_seat` (ÚLTIMO raiser) são o que sobrevive ao pós-flop. `chips_round` **reseta por rua** → no pós-flop a sequência de apostas pré-flop já NÃO está no `bets`.
- **NÃO existe** contador de raises nem log de ação pré-flop. Há a OBSERVAÇÃO cross-frame (o loop vê cada novo topo de aposta).

### 2.2 Protobuf / PPPoker (`protobuf_state.py`, tracker cross-frame + fallback 1-snapshot)
- `_InitiativeTracker` (`:28-77`): `observe()` (`:46-71`) acumula, por mesa e por mão (sig = cartas do hero + dealer), o `agg_uid` e o `max_bet_bb` do jogador com `act==7` (raise) e aposta > 1bb (`:60-70`). Também guarda só o ÚLTIMO raiser + a maior aposta; **sem contador de raises**.
- Fallback de 1 snapshot (`:242-246`): sem série cross-frame, usa `act==7` do hero do frame → aggressor; senão None. Caminho offline/replay (`advise_from_protobuf`, capturas) é **stateless** e assume essa limitação (villain_line já é None ali por isso, `:248-252`).

### 2.3 Os dois precisam da derivação? ONDE ela vive?
- **Sim, os dois** — Suprema e PPPoker são caminhos vivos SEPARADOS, cada um com seu construtor.
- **Onde:** na **construção do estado** (dentro de cada construtor), ao lado da derivação de `aggressor`/`pot_type` que já existe (`suprema_state.py:507-509`; `protobuf_state.py:232-251`). **Justificativa:** é o ÚNICO ponto com a observação cross-frame do pré-flop; o advisor é compartilhado e stateless quanto ao histórico — recebe só o `pot_type` final. Derivar na entrada do advisor é inviável (a informação pré-flop não chega lá).
- **Premissa D-C7 (crítico):** "o estado já tem o histórico" vale como "o pipeline de construção OBSERVA a ação pré-flop cross-frame" — verdadeiro no vivo. **Falso** no single-snapshot/offline (não observou os raises). Ver AC-1.

---

## 3. Regra de derivação (classifica o pote; NÃO decide estratégia)

**A derivação só ROTULA o pote. O branch decide como já decide.** Nenhum sizing, limiar ou estratégia nova.

### 3.1 Sinal necessário: CONTAGEM de raises pré-flop observados
Adicionar aos loops de observação que JÁ existem um contador de **raises pré-flop distintos** (cada novo topo de aposta `act==7`/`chips_round` acima do BB e acima do topo anterior = +1 raise):
- Suprema: incrementar junto de `:317-319` (quando `_cr > _pf_max_bet`).
- Protobuf: incrementar junto de `:68-70` (quando `bet_bb > max_bet_bb`).
Semântica: `raises==0` limpado/sem raise; `raises==1` open (single-raised); `raises==2` 3bet; `raises>=3` 4bet+.

> **Por que contagem e NÃO tamanho:** classificar por TAMANHO da maior aposta (ex.: ">=7bb ⇒ 3bet")
> exigiria um **limiar novo**, proibido por esta ordem. Contar raises observados é derivação do
> histórico, não estratégia nem limiar. (A auditoria original falava "o estado já tem o histórico";
> o histórico observável é a SEQUÊNCIA de raises, não um número de raises pré-computado — ver AC-1.)

### 3.2 Regra de classificação (com PRECEDÊNCIA explícita)
Ordem de decisão em cada construtor (substitui a linha única `pot_type = 'multiway' if ... else None`):
1. **Multiway vence:** `len(in_hand) > 2` → `pot_type = 'multiway'`. (O branch é HU-only, `:208`; um 3bet 3-way NÃO pode ir pro branch HU.)
2. **3bet HU:** senão, se **heads-up** (`len(in_hand) == 2`) e `raises_preflop >= 2` → `pot_type = 'three_bet'`.
3. **Resto inalterado:** senão `None` (single-raised HU, limpado, e — crítico — o caso NÃO-observado).

### 3.3 Casos de borda
- **Pote 4bet (raises>=3) HU:** cai em `'three_bet'` pela regra `>=2` (reusa o branch de SPR-baixo, o mais próximo). O branch não distingue 3bet de 4bet; sizings/caveats dizem "3bet pot". **[A CONFIRMAR] AC-2.**
- **3bet MULTIWAY (>2 na mão + raises>=2):** `'multiway'` (precedência do item 1). Preservado, não vai pro branch HU.
- **Heads-up:** `'three_bet'` só quando HU. Fora disso nunca.
- **Pré-flop não observado (1 snapshot/offline/entrou no pós):** `raises` fica 0/1 → `None`/`'multiway'` → **comportamento ATUAL preservado**. `'three_bet'` só é afirmado quando os raises foram GENUINAMENTE observados. **[A CONFIRMAR] AC-1.**
- **O que NÃO muda:** single-raised HU (`raises==1`) → `None`; limpado (`raises==0`) → `None`; multiway → `'multiway'`. Idêntico a hoje.

---

## 4. Análise de impacto da ativação (ligar um branch hoje morto)

Hoje todo pote 3bet HU é tratado como `None` (single-raised) → passa por Monte Carlo + maquinaria de
c-bet/barril. Depois da ativação, o 3bet HU faz **return antecipado em `:509-516`** → heurística
tier+SPR do branch. Mudanças VIVAS (exemplos de spot):

- **(I) Top pair deep (SPR>4) passa a FOLDAR vs barril** (`:253-254`), onde antes defendia via c-bet/equity. **É o maior swing** e o alvo declarado do E-P0-2 (intencional).
- **(II) Top pair / forte em SPR baixo COMETE** (call/raise, `:247-251`) — commit por SPR passa a rodar (não rodava).
- **(III) Draws recebem só odds DIRETAS** (sem implied, `:259-265`) → mais folds de draw em 3bet pot.
- **(IV) Monstro / strong → comete/raise** (`:238-248, :269-278`).
- **(V) Sem Monte Carlo principal:** 3bet pot pula a equity principal e a penalidade multiway — decisão por tier/SPR (exceto `_eq3` vs range fornecido).

### 4.1 Achados da spec — comportamento que parece INSEGURO de ativar como está (REPORTAR, não corrigir)
- **AF-1 — SPR ausente ⇒ comete.** `low_spr = spr is None or spr <= 4.0` (`:224`). Se `hero_stack` ou `pot` faltar, `spr=None` (`:443`) → `low_spr=True` → top pair/forte **COMETEM** (`:247-251`). Num 3bet pot, commit por leitura incompleta de stack/pote é arriscado. **Reportado como achado; não corrijo nesta spec** (correção mexeria no branch = fora da D-C7).
- **AF-2 — Sem equity no vivo.** A trava "monstro dominado folda" (`:234-237`) SÓ dispara com `villain_range` fornecido. No vivo, `villain_range` costuma ser `None` → `_eq3=None` → o branch é tier/SPR PURO, sem equity. Decisões de 3bet pot ficam sem o piso de equity que o fluxo normal tinha. **Reportado.**
- **AF-3 — Fold duro de top pair deep.** `:253-254` folda top pair deep sem considerar bluff-catch/bloqueadores/posição. Intencional (problema declarado), mas é um swing grande e unidirecional. **Reportado como impacto, não como bug.**
- **AF-4 — 4bet reusa o branch de 3bet** (AC-2): SPR de 4bet é ainda menor; o rótulo/sizings do branch assumem 3bet. Pode ou não encaixar. **Reportado.**

> Nenhum destes é corrigido aqui: a D-C7 proíbe reescrever a estratégia do branch. São achados p/ a
> decisão da Camille/Eduardo: ativar como está, ou condicionar a ativação (ex.: só quando SPR presente).

---

## 5. Plano de testes (plano v2, "pronto quando")

### 5.1 (a) Caminho vivo — estado com histórico de 3bet → `pot_type='three_bet'` → branch executa
- **T-A1 (Suprema):** alimentar `SupremaTable` com uma sequência de frames pré-flop que contenha open + 3bet HU (2 raises observados), depois flop → o `state` construído tem `pot_type=='three_bet'`; `advise_postflop` roteia pro branch (ex.: top pair deep → `recommended=='fold'` com caveat `TOP_PAIR_DEEP_3BET_POLARIZED_FOLD`, ou top pair SPR-baixo → `call`/`TOP_PAIR_COMMITS_LOW_SPR`).
- **T-A2 (Protobuf):** idem via `_InitiativeTracker.observe` em múltiplos frames (open + 3bet) → `build_table_state` dá `pot_type=='three_bet'` → branch executa.
- **T-A3 (negativos/precedência):** single-raise HU → `None`; 3bet 3-way → `'multiway'` (não vai pro branch); pré-flop NÃO observado (1 snapshot) → `None` (preserva atual).
- **[A CONFIRMAR] AC-3:** quais helpers de construção de frame usar (existe padrão nos testes de `suprema_state`/`protobuf_state`? confirmar na implementação).

### 5.2 (b) Regressão pós-flop — sem mudança fora de pote 3bet
- A suíte do pós-flop existente verde; decisões em pote single-raised HU (`None`) e multiway inalteradas (o novo rótulo só aparece em 3bet HU observado).

### 5.3 (c) Critério de regressão (ii) — decisão vigente O-6 (sem máquina limpa)
- Evidência ISOLADA dos arquivos tocados (os dois construtores + o teste novo) + **prova relativa** base `418106d` vs tip da branch (suíte completa nos dois, mesmo ambiente): as falhas pré-existentes/ambientais inalteradas e **nenhuma falha nova** fora delas.
- **Preservação:** P1 `test_commit_authority_fase0.py`, P2/P4 `test_preflop_fallback_hand_aware.py`, P3/P0.3 `test_preflop_cold3bet_deep.py`, e a suíte do pós-flop existente. Skip registrado se faltar pack, nunca silenciado.

---

## 6. Pontos abertos `[A CONFIRMAR]` (nada inventado)
- **AC-1 (nº1) — cobertura do single-snapshot/offline:** a derivação por contagem só funciona com a ação pré-flop OBSERVADA cross-frame. No caminho de 1 snapshot/offline/entrada no pós, `pot_type` fica `None` (atual). Aceitar essa fronteira (espelha villain_line stateless) ou exigir mais? Se "o histórico" deveria estar PERSISTIDO no estado e não está, a premissa da D-C7 é falsa nesse caminho → **decisão da Camille/Eduardo**.
- **AC-2 — 4bet:** `raises>=2` ⇒ `'three_bet'` (cobre 4bet) ou tratar 4bet à parte / deixar `None`?
- **AC-3 — regra exata do incremento de raise:** o que conta como raise distinto (post de blind não conta; limp-reraise; all-in curto que não cobre o min-raise; re-leitura do MESMO raise em 2 frames não pode contar 2). Precisa do shape real dos frames.
- **AC-4 — introduzir `'single_raised'`?** hoje single-raised HU é `None`. Manter `None` (sem mudança) ou passar a rotular `'single_raised'`? (Não necessário p/ o E-P0-2; os gates já aceitam `None`.)
- **AC-5 — condicionar ativação a SPR presente?** por causa de AF-1 (SPR ausente ⇒ comete). Decisão de risco; qualquer gate aqui é mudança de ativação, a combinar com Camille/Eduardo (não é estratégia do branch).
- **AC-6 — SPR_COMMIT_3BET=4.0 e `_STRONG`/`_MARGINAL`:** herdados do branch, NÃO revisados aqui (D-C7). Só citados.

---

## 7. Limites desta entrega
Documento apenas; nenhum código de produção. Branch `next/ep02-passo3` (de `418106d`), push só nela,
sem merge/deploy, Stable intocado. **Parar e reportar** acionado PARCIALMENTE (AC-1): a premissa da
D-C7 é verdadeira no caminho vivo cross-frame e falsa no single-snapshot/offline — reportado como
achado nº1, sem improvisar derivação por tamanho (limiar proibido). Próximo: revisão da Camille →
autorização da spec pelo Eduardo → ordem de diff → implementação.
