# MAPA — Caminho do ADD-ON na Suprema (FIX-5) · SÓ LEITURA

**Bloco 2 / Entrega 3** · 2026-12-10 · branch `next/fix-henrique2.0-1012` · **SÓ DOCS, nada alterado/rodado/armado.**
Objetivo da Camille: *o próximo torneio com add-on vira discriminação, não descoberta.* Este mapa amarra os 3 eixos (detecção × política × clique) a `arquivo:linha`.

## Achado-chave
O add-on da Suprema **NÃO é descoberta — já está TODO cabeado** no vigia unificado. `suprema_agente.py:1021` sobe `reentry_watcher.watch_suprema_reentry` numa thread; o laço captura a janela → roda a PERCEPÇÃO (detectores de imagem) → alimenta o NÚCLEO PURO de POLÍTICA (`reentry_policy`) → se decide FAZER **e** está RUNNING, chama o EXECUTOR de clique. As 3 hipóteses do backlog estão todas em estado **EXISTE**, não "ausente". O que resta é **fragilidade de detecção** (falso-positivo "15/16") e **validação viva do clique** (memória 02/12 "falta validar clique").

Há **dois** caminhos de add-on no repo:
- **Suprema** (foco do FIX-5): `suprema_addon.py` — por VISÃO.
- **PPPoker** (legado/BINGO): `addon_runner.py` — também por visão, porém mais **estrito** (serve de modelo robusto).

---

## 1) DETECÇÃO — onde o momento do add-on é detectado
**Fonte = VISÃO pura (OCR + cor).** Não há sinal de rede/protobuf para a *oferta* de add-on; o estado vivo só injeta stack/fase/formato para o REBUY, nunca para detectar o add-on.

- `suprema_addon.py:103` `detect_addon(frame)` — OCR da faixa direita (26% da largura, `xr = int(fw*0.74)`, `:112-113`) procurando:
  - (a) keyword do drawer `_KW` (`suprema_addon.py:69`: "entradas","add-on","addon","re-entrada","adicional","opcional") — **SINAL CONFIÁVEL**;
  - (b) OU o padrão numérico "X/Y" via `_RATIO_RE` — **SINAL FRÁGIL**.
- Confirmação por blob **vermelho** circular no rodapé: `_red_button()` `:83`; `detected = sig AND btn` (`:119`).
- Multi-mesa: `suprema_addon.py:123` `detect_addon_tiles()` (o watcher usa esta).

### 🔴 FALSO-POSITIVO "15/16" (âncora exata)
- `suprema_addon.py:20` → `_RATIO_RE = re.compile(r"\d[.\d]*\s*/\s*\d[.\d]*")`
- `suprema_addon.py:115` → `sig = any(k in txt for k in _KW) or bool(_RATIO_RE.search(txt))`

O "15/16" (contagem de mesas/entradas/registro no painel) casa com o regex `X/Y` → `sig=True` **sem** drawer de add-on. É o mesmo tipo de confusão de [[nvt-addon-falso-positivo-ratio-0212]]. Mitigação parcial atual: `detected` ainda exige o blob vermelho (`:116/:119`), então "15/16" sozinho não dispara — **mas** junto de qualquer elemento vermelho na faixa (botão fechar, notificação) vira `detected` falso. **O regex é a porta aberta.**

**Referência robusta (PPPoker):** `addon_runner.py:66` `detect_addon_popup()` exige OCR "add-on" + "fichas pp" + botão verde "Confirmar" (3 condições, `:75-87`) → **não usa ratio**, imune ao "15/16".

---

## 2) POLÍTICA — onde se decide SE aceita
**Núcleo in-tournament (gate real da oferta):** `reentry_policy.py`.
- `reentry_policy.py:124` `_policy_addon()` → retorna FAZER sempre que `addon_enabled` (default True, `:48`). **Essencialmente INCONDICIONAL**: add-on **não** tem gate de stack/fase/ICM/bankroll (ao contrário do rebuy). Justificativa no doc: +EV, play money.
- `addon_max_cost` (`:49`) é **informativo** aqui — teto de custo só é aplicado no clique (e, na Suprema, **não** está cabeado — ver §3).
- **Add-on separado do rebuy? SIM:** `_policy_addon`:124 vs `_policy_rebuy`:129. O rebuy é pesadamente gateado (stack `rebuy_trigger_bb`:154, fase `:163`, formato `:139`, período `:157`, máx 1 auto/torneio `:134`, voltar ≥50bb `:148`); o add-on **não herda nada disso**.
- Dedup/edge-trigger (ambos): `reentry_policy.py:113` `_rising`, `:168` `update`, precedência **ADD-ON > REBUY** em `:185`.
- CLI: `suprema_agente.py:589` `--no-addon-auto` → `addon_enabled`; montada `:1023-1026`, passada ao watcher.

### ⚠️ Achado a sinalizar — gate de SELEÇÃO agrupa add-on com rebuy
`session_config.py:119-125`: `elif modality in ('rebuy','addon'):` → se `rebuy_pko_only` (default True, `:34`) adiciona `REBUY_ONLY_IN_PKO`. **Um evento de add-on NÃO-PKO pode ser bloqueado na seleção** por herança indevida da regra de rebuy. É decisão de design do FIX-5 (separar ou não).

`grind_planner.py:9` declara "sem re-entry/rebuy/add-on/seleção-substituta (todos [POL], fora daqui)" → **não decide add-on** (não mexer aqui).

---

## 3) CLIQUE — onde o clique do add-on sai
**Suprema:** `suprema_addon.py:213` `confirm_addon_click(hwnd, C, det, armed, ...)`.
- Mesmo padrão do rebuy (achar botão por VISÃO → clicar), porém por **fração do botão**, **não** via `route_click_screen`/`preclick` (esses são exclusivos do fold/call da action-bar, `suprema_action_vision.py:230/285` — não tocam add-on).
- Passos: se `clipped` e armado, **alarga** a janela e re-detecta (`:222-234`); ancora a fração no tile certo via `C.frac_to_screen_room` (multi) ou `C.frac_to_screen` (1 mesa) `:241-243`; clica por `_click_arbitrated()` `:149` → `C._click_sendinput` sob `click_lock` (árbitro de cursor). Salva **prova** do ponto em `logs/addon_shots` via `_save_addon_evidence()` `:171` (cruz vermelha — feito p/ fechar "add-on clicou mas não fez", 02/12). **Sem teto de custo** na Suprema (lacuna vs. PPPoker).
- Rebuy análogo: `suprema_rebuy.py:53` `click_recompra()` — mesmo modelo (frac_to_screen + click_lock + _click_sendinput).

**Roteamento:** `reentry_watcher.py:57` `_execute()` → ADDON chama `ADD.confirm_addon_click` (`:65`), REBUY chama `RB.click_recompra` (`:63`). Gate de execução: `reentry_watcher.py:142` `control.execution_allowed()` (RUNNING clica; PAUSED/DRY só loga "faria ADDON/REBUY").

**Referência (PPPoker):** `addon_runner.py:98` `confirm_addon()` REUSA `registrar_armado._click_step` (`registrar_armado.py:180`, clique gated + revalidado), acha "Confirmar" por máscara-verde a cada revalidação, verifier = modal fechou (`:114-127`), com `max_cost_pp` (`:111`) barrando Duplo/Triplo.

**Wiring:** `suprema_agente.py:1021-1033` (unificado, default); `:1047-1058` (`--addon` legado solo via `ADD.watch_and_addon`, `suprema_addon.py:260`).

---

## MAPA FIX-5 (eixo → âncora → estado → o que falta)

| Eixo | Âncora `arquivo:linha` | Estado | O que falta |
|------|------------------------|--------|-------------|
| Detecção (Suprema) | `suprema_addon.py:103` `detect_addon`; `:123` `detect_addon_tiles` | EXISTE (visão: OCR+blob vermelho) | Endurecer; o sinal frágil é o ratio |
| ↳ Falso-positivo "15/16" | `suprema_addon.py:20` (`_RATIO_RE`) + `:115` (`sig = … or _RATIO_RE.search`) | 🔴 BUG VIVO | Exigir keyword "Entradas"/"add-on" **+** blob vermelho antes de aceitar ratio; ou só aceitar ratio **dentro** do contexto do drawer (nunca "X/Y" solto) |
| Detecção (PPPoker, ref.) | `addon_runner.py:66` `detect_addon_popup` | EXISTE, estrito (3 condições) | Modelo a espelhar (sem ratio) |
| Política in-game | `reentry_policy.py:124` `_policy_addon`; cfg `:44-49` | EXISTE, sempre-FAZER (só flag `addon_enabled`) | Decidir se precisa gate (stack/fase/ICM) ou segue incondicional; cabear teto de custo na Suprema |
| Política seleção | `session_config.py:119-125` (addon junto de rebuy em `REBUY_ONLY_IN_PKO`) | EXISTE mas SUSPEITO | Separar add-on do rebuy no gate PKO-only |
| Política grind | `grind_planner.py:9` | FORA DE ESCOPO (declarado) | — |
| Clique (Suprema) | `suprema_addon.py:213` `confirm_addon_click`; roteado `reentry_watcher.py:57-66`; gate `:142` | EXISTE e CABEADO (frac_to_screen + click_lock + sendinput; **não** usa route_click_screen) | Validar AO VIVO (memória "falta validar clique"); conferir `logs/addon_shots`; teto de custo |
| Clique (PPPoker, ref.) | `addon_runner.py:98` → `registrar_armado.py:180` `_click_step` | EXISTE, revalidado + teto | Caminho gated+revalidado a considerar portar |
| Wiring agente | `suprema_agente.py:1021-1033` (unificado); `:1047-1058` (`--addon` legado) | ATIVO (unificado default) | — |

## Prioridades reais (para o gate decidir)
1. **Matar o falso-positivo do ratio** em `suprema_addon.py:20`/`:115` (porta aberta).
2. **Revisar o agrupamento addon↔rebuy** no gate de seleção `session_config.py:119-125`.
3. **Validação viva do clique** já implementado (`suprema_addon.py:213`) + eventual **teto de custo** (hoje só no PPPoker).

*Relaciona: [[nvt-addon-falso-positivo-ratio-0212]] · [[nvt-suprema-addon]] · [[nvt-rotina-addon-torneio]] · [[nvt-suprema-rebuy]]. Memória: "falta validar clique" (02/12).*
