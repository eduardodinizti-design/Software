# F36 — O AGENTE ARMADO NÃO CLICOU NO ADD-ON (causa-raiz + correção na raiz)

**Data:** 2026-12-17 · **Frente:** `frente/f36-addon-nao-clicou` · **Worktree:** `_wt_f36`
**Autor:** agente dedicado F36 (Camille auditora, Eduardo dono)
**Superfície (regra 9):** `suprema_addon.py` (detector), `reentry_watcher.py` (máquina de estados), caminho de captura que alimenta o add-on. **NÃO** toquei `suprema_agente.py` (F34) nem `status_overlay.py` (F35) — contratos declarados abaixo.
**Cercas:** nada arma (agente nasce PAUSED/DRY); prova viva = PRÓXIMO add-on, sob a palavra do Eduardo. Aqui: correção construída + **provada OFFLINE**.

---

## GABARITO (print do Eduardo = verdade)
Pop-up **centrada** "ADD ON", botão **LARANJA** "Comprar", add-on **25 → +300.000 fichas**. Alvo do clique = **só** "Comprar", nunca "Cancelar".

## CAUSA-RAIZ EM 4 LINHAS
1. **Assinatura errada (percepção):** o detector `suprema_addon.detect_addon` procurava um **DRAWER VERMELHO à direita** (UI antiga 24/11) — `suprema_addon.py:_red_button` + faixa `x>=0.74`. O modal real de hoje é **CENTRADO e LARANJA "Comprar"** → o detector **nunca casava o add-on real** e, pior, **FALSO-POSITIVAVA no lobby** (ver §a).
2. **Crash de captura (robustez):** `cv2.cvtColor` estourava `!_src.empty()` **119×** hoje (`suprema_c0.log`, = 119 `[REENTRY] captura/detecção falhou`) — o crash nascia **dentro** de `build_suprema_estado → detect_addon_tiles` (recorte de tile vazio), derrubando a detecção **no intervalo**, que é justamente quando a pop-up de add-on nasce.
3. **Pixel frágil sem âncora de protocolo:** a decisão de "tem oferta?" dependia **só** de pixels/OCR; o **protocolo da Suprema já expõe a oferta** (`mttaddonbreak`), ignorado até agora.
4. **Sem máquina de estados do episódio:** não havia confirmação por stack, nem registro de **FALHA** quando o período fechava sem compra (silêncio), nem rota de **reabrir** quando a janela estava minimizada.

---

## AS 3 PERGUNTAS (arquivo:linha)

### (a) A percepção ENXERGA a pop-up?
**NÃO — e ainda dava falso-positivo.** Comparação da assinatura × modal real:
- `suprema_addon.detect_addon` (antes): OCR da faixa direita `x>=0.74` + **blob VERMELHO** no rodapé (`_red_button`, `suprema_addon.py:100`), assinatura textual `addon_text_signature` (`suprema_addon.py:75`) = keyword **OU** `ratio "X/Y" + custo "NN,NN"`. O modal real é **laranja "Comprar"** no **centro** → **não casa**.
- `addon_runner.detect_addon_popup` (`addon_runner.py:66`): procura botão **VERDE** "Confirmar" + "Fichas PP" (modal do **PPPoker**) → também não casa o "ADD ON/Comprar" laranja da Suprema.
- **Prova do FP (hoje 21:18):** `logs/addon_shots/addon_20261217_211817_CLICOU.png` — a caixa de debug lê `confirm=(0.907,0.702) n_cols=2 col=0 raw="na union 2 ion oe 879,85 ... x tudo (1) ..."`. **Não há modal de add-on no frame**: o detector disparou no **tile do lobby** (col 0), casando o botão vermelho **"✕ TUDO (1)"** + o saldo **"879,85"** (custo) + um ratio de torneio, e "clicou" num ponto aleatório do lobby. Isto é o oposto de enxergar o add-on.
- **Crash derruba em vez de degradar:** `detect_addon`/`detect_addon_tiles` chamavam `cvtColor` sem checar `!_src.empty()` → exceção que o laço registra como `captura/detecção falhou` e pula o tick (119× hoje).

### (b) A rotina está LIGADA no loop ARMADO ou só no papel?
**LIGADA.** `suprema_agente.py:1172-1189` sobe `reentry_watcher.watch_suprema_reentry` em **thread daemon** (fiação F34, não toquei). Já clicou ao vivo em 03-04/12 (`logs/addon_shots/addon_2026120{3,4}_*_CLICOU.png`; `[ADDON] >>> CLIQUE add-on executado`). Por que **hoje não disparou**:
- **Frame vazio no intervalo** → `cvtColor !_src.empty()` → detecção pausada (119×).
- **Assinatura não casa** o modal laranja centrado (§a) → mesmo com frame bom, não havia detecção verdadeira; o que houve foi **FP no lobby** (não é o add-on).
- O gate `rebuy_pko_only` (`reentry_policy.py:139`) é do **REBUY**, não do add-on — add-on **não** é barrado por formato. Confirmado: a política de add-on (`_policy_addon`, `reentry_policy.py:124`) é **FAZER sempre** (default +EV).

### (c) Há POLÍTICA de compra?
**SIM, e correta:** `reentry_policy.ReentryConfig.addon_enabled=True` (`reentry_policy.py:48`) e `_policy_addon` → "add-on ofertado -> FAZER". **Não** está barrada por formato/torneio. O problema nunca foi a política — foi **percepção + robustez + falta de máquina de estados**.

---

## SINAL ROBUSTO DO PROTOCOLO (a descoberta que muda o jogo)
O stream de rede da Suprema **já anuncia a oferta** (varredura de `logs/suprema_raw/suprema_c0_2026-12-17.jsonl`):

| Campo (net) | Valor hoje | Significado |
|---|---|---|
| `mttaddonbreak` | **0 (2041×) / 1 (442×)** | **1 = janela de add-on ABERTA agora.** Hoje abriu (442 ticks) — o protocolo sabia; só o pixel não. |
| `mtt_addon` | `1` | torneio **oferece** add-on (antecipação). |
| `mtt_customer_addon` | `300000` | fichas do add-on = **+300.000** (casa o gabarito). |
| `add_on_break_time` | `"5"` | duração da janela (5 min). |
| `addon` / `addons` | contador | **sobe ao comprar** → confirmação forte. |
| `autoAddon` | `0`/`1` | auto-add-on do servidor (quando 0, o clique é necessário). |

`suprema_state.py:323` já mapeia `('addon','addons')`, mas **não** `mttaddonbreak`/`mtt_addon`/`mtt_customer_addon`. → **Contrato F34** (abaixo). **`mttaddonbreak` é o gatilho autoritativo** da oferta; o pixel passa a servir só para **localizar o botão "Comprar"** e como fallback. Isso, por construção, **mata o FP do lobby** (fora do break, `mttaddonbreak=0` → nenhum pixel dispara clique).

---

## A MÁQUINA DE ESTADOS (5 pontos da spec — implementada)
`reentry_watcher.AddonEpisode` + o laço de `watch_suprema_reentry`:

1. **Vigia dedicada e contínua, FORA do loop de mão:** o watcher já é thread própria; agora **crash-proof** (frame vazio → degrada, nunca derruba: `suprema_addon._frame_ok` em `detect_addon`/`detect_addon_tiles`) e **dirigida pelo protocolo** mesmo **sem captura** (minimizada): `_net_addon_adk` lê `mttaddonbreak` via `state_fn` e alimenta o episódio.
2. **Pop-up aberta → ler → Comprar 1× → confirmar pelo stack:** `AddonEpisode` abre o episódio na borda de `mttaddonbreak`, clica **uma vez** (latch) e **confirma** por `addons` (contador sobe) **ou** por salto de stack (`_confirmed`).
3. **Minimizada (perdeu a 1ª aparição) → reabrir:** `AddonEpisode.needs_reopen` sinaliza quando a janela está aberta no protocolo mas o pixel não acha o "Comprar"; o laço loga o pedido de restaurar/alargar a mesa **dentro do período** (reabrir físico = capability declarada; o clicador `confirm_addon_click` já alarga janela estreita).
4. **Período encerrado sem compra → FALHA no log E no banner:** borda `mttaddonbreak 1→0` sem compra confirmada → `[REENTRY][ADDON-FALHA] ...` **e** callback `on_alert(msg)` (**contrato F35**, nunca silêncio).
5. **Relógio só como antecipação:** `addon_window_near` (net) **adensa a vigília** (poll mais curto); **jamais** dispara a compra — a compra nasce da **leitura** da oferta.

**Idempotência (F34, vale em dobro — dois cliques = cobrança DOBRADA):** **DUAS camadas.**
1. **Por-processo (latch em memória):** latch `AddonEpisode._attempted` por episódio; `should_click` exige `not attempted`; o latch fecha **só se o clique realmente ocorreu** (botão achado) — se minimizada, não latcha e re-tenta no período. Reset do latch só em **episódio novo** (novo `mttaddonbreak`/`tournament_id`).
2. **Entre-processos (claim F34 real, add. 18/12):** ANTES do clique de "Comprar", `watch_suprema_reentry` consulta `exec_claim.claim(room, tournament_id, "addon", to_call=addons_count)` — a **mesma chave `(room, hand_id, street, to_call)`** da F34. Dois agentes na MESMA conta/torneio compartilham a `room` → colidem no claim → **só um compra**; o 2º loga `claim de 'Comprar' colidido ... abstém` e fecha o latch. Clique que falhou (botão sumiu) **libera** o claim (`exec_claim.release`) para re-tentar no próximo tick. **Import GUARDADO:** nesta branch (base anterior ao merge da F34) `exec_claim` não existe → `_exec_claim=None` → vale só a camada (1); **ao pousar sobre a linha com F34, o claim entre-processos liga sozinho**, sem editar `suprema_agente.py` (só importamos o módulo). `claimer`/`claimdir`/`room` são parâmetros injetáveis (teste e fiação).

---

## CONTRATOS COM OUTRAS FRENTES
- **F34 (`suprema_agente.py:1145` `_reentry_state_fn`):** para o sinal robusto funcionar ponta-a-ponta, o `state_fn` deve expor (além do que já expõe): `addon_break` (bool, de `mttaddonbreak`), `addon_enabled` (de `mtt_addon`), `addons_count` (de `addons`), opcional `addon_window_near`. Requer `suprema_state.py` parsear `mttaddonbreak`/`mtt_addon` em `self.mtt`. **Consumo já implementado** no meu lado (`build_suprema_estado`); sem o contrato, o watcher **degrada para o fallback por pixel** (comportamento legado + crash-proof). Opcional `room` (string da conta-mesa) no `state_fn` dá a chave de `room` do claim; sem ela, cai em `"suprema"`. A **idempotência entre-processos** usa o **próprio `exec_claim.py` da F34** (import guardado em `reentry_watcher`, ativa ao pousar sobre a F34) — **não** edito `suprema_agente.py`; o latch local `AddonEpisode._attempted` segue como a camada por-processo.
- **F35 (`status_overlay.py`):** **não editei.** A falha de add-on é emitida por (1) **linha de log padronizada** `[REENTRY][ADDON-FALHA] ...` e (2) **callback `on_alert`** (novo parâmetro de `watch_suprema_reentry`, default `None`). O banner da F35 consome qualquer um dos dois; a fiação do `on_alert`→overlay é gesto da F34/F35 (passar `on_alert=overlay.note` ou similar).

---

## PROVA OFFLINE (regra 3 — sem GUI, sem clique real)
`test_f36_addon_state_machine.py` (**16 testes** — 12 originais + 4 do claim F34) + regressão:
- crash-proof: `detect_addon`/`detect_addon_tiles`/`detect_addon_comprar` com frame vazio/recorte degenerado **não estouram**;
- episódio: confirma por contador, confirma por stack, **falha→log+banner** ao fechar sem compra, latch idempotente (não reabre no mesmo torneio), minimizada→reabrir;
- integração: net dirige o episódio **sem captura** e loga falha; **net gate vence o FP do pixel** (lobby); `mttaddonbreak=1` + pixel clicável → **compra 1×**.
- **claim entre-processos (add. 18/12):** claim concedido → compra 1× e crava a chave `(room, tournament_id, "addon", addons_count)`; claim colidido → **abstém, sem dupla compra**; clique falho → claim **liberado** p/ retry; **sem claimer** (branch sem `exec_claim`) → comportamento legado por latch.
- **Resultado (caminho F36, serial):** `test_f36_addon_state_machine` **16 passed**; suíte da superfície (`+ test_reentry_watcher + test_suprema_addon + test_suprema_addon_tiles + test_reentry_policy`) **63 passed**; dependentes isolados `test_addon_runner` **4 passed**, `test_suprema_e2e_wiring` **2 passed**. `py_compile` OK.
- **Nota de ambiente:** `test_suprema_agente.py` faz `sys.path.insert(0, _repo_software)` (linha 4) e testa os módulos da **linha viva**, lendo o diretório **real** de claims (`logs/locks/claims`). Com claims **stale de jogo vivo hoje** (10:47–11:04), ele fica flaky/ordem-dependente (`test_armed_clica_uma_vez`/`test_click_desacoplado` abstêm por "F34 claim"). **Reproduzível na árvore LIMPA (sem meu patch)** → **pré-existente, fora da superfície F36** (F34). Não toco os claims (estado de processo vivo, regra 7).

## O EPISÓDIO DE HOJE (timestamps)
- ~21:2x — oferta de add-on apareceu (gabarito/print do Eduardo): "ADD ON", "Comprar" laranja, +300.000. Protocolo: `mttaddonbreak=1` (442 ticks hoje), `mtt_customer_addon=300000`.
- Log **não** registrou `[ADDON] ... detectado` verdadeiro; registrou **119× `captura/detecção falhou` (cvtColor !_src.empty)**.
- 21:18:17 — **FP**: `addon_20261217_211817_CLICOU.png` disparou no **lobby** (não no add-on). Stack **não** cresceu (Camille) → o add-on **não** foi comprado.

## ARQUIVOS TOCADOS
- `suprema_addon.py` — `_frame_ok`/`_not_detected`; guardas anti-crash em `detect_addon`/`detect_addon_tiles`; novo `detect_addon_comprar` (modal centrado laranja "Comprar", nunca "Cancelar"); `detect_addon` tenta o modal novo antes do drawer legado.
- `reentry_watcher.py` — `build_suprema_estado` consome o sinal de protocolo (net autoritativo sobre pixel) **+ `room`**; classe `AddonEpisode` (máquina de estados); `_net_addon_adk`; `watch_suprema_reentry` ganha `on_alert`, dirige o episódio (confirma/falha/reabre/antecipa) e latcha a compra. **Add. 18/12:** import guardado de `exec_claim` (F34) + `_addon_claim`/`_addon_release`; `watch_suprema_reentry` ganha `claimer`/`claimdir`/`room`; o clique de "Comprar" passa por um **claim entre-processos** antes de executar (anti-dupla real, não só latch).
- `test_f36_addon_state_machine.py` — novo (16 testes; +4 do claim F34 em 18/12).
