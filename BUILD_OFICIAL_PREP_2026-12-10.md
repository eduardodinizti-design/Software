# BUILD OFICIAL — pré-preparação (Henrique 2.0)

**Data:** 2026-12-10 · **Branch:** `next/fix-henrique2.0-1012` · **Último commit de código:** `f8ade87`
**Status:** spec AUDITADO, completo e buildável. **BUILD OFICIAL GERADA (`console=False`, Eduardo autorizou) + SMOKE OK.**

> **RESULTADO (2026-12-10 ~22:06):** `dist\Henrique\Henrique.exe` (21 MB) gerado com **`console=False`**; `alerta_ft.js` em `_internal/`; sem erro de build. **Smoke #1 PASSOU:** duplo-clique → o **cockpit pywebview ABRE sem console/CMD** (ficou vivo 12s, backend EdgeChromium ativo), **zero agente**, sem auto-replicação, auto-limpou. ⇒ a regressão 28/11 era do painel Tkinter ANTIGO; o cockpit novo renderiza em `console=False`. #5 (instalar.ps1 1 candidato) já provado; #2 (multi DRY) e #4 (alerta) exigem clientes vivos — mesma rota DRY já provada no fonte/artefato. **Sessão armada segue travada pela revisão do código fiado (Camille).**

## 1. Spec oficial = `nvt_unificado.spec` (git-ignored, config de build LOCAL)
- Entry **`nvtbot_main.py`**; name **`Henrique`**; `icon=nvt.ico`.
- **hiddenimports:** cockpit (`iniciar_henrique`, `painel_cockpit`, `webview`+winforms/edgechromium, `clr`), `rescan_executor`, `iniciar_multi`, `click_arbiter`, PPPoker (`operar_mesa`/`iniciar_bot`/…), Suprema (`suprema_agente`/`suprema_state`/`suprema_click`/`suprema_act`/…), cérebro comum, win32/pytesseract/psutil. `collect_all` de frida/cv2/tesserocr/numpy/PIL/webview.
- **Captura transitiva verificada (TOC do build de verificação):** `suprema_action_vision`, `suprema_evidence`, `suprema_lobby_guard`, `screen_count`, `screen_coords`, `action_coordinator`, `reader_cache`, `suprema_addon/bust/results/galeria/icm_stage` → **todos OK**, sem `missing module` no warn. (São import TARDIO no agente, puxados pela análise de `suprema_agente`.)
- **datas (todos conferidos no disco):** `research/ppp_il2cpp/{emitir_seats,capturar_maos,alerta_ft}.js` (alerta na **raiz**), `nvt-ranges-{validados,deep}.json` (raiz + `ranges/`), `logs/exploit_db.json`, `strategy_data/{ranges_reg_life_homologado.json,postflop_solver/,preflop_trees/,preflop_hrc/}`, logo + `nvt.ico`.

## 2. Comando oficial (rodar da raiz do repo)
```
cd C:\NVT_NEXT\Henrique-Next
C:\NVT_NEXT\.venv-next\Scripts\python.exe -m PyInstaller --noconfirm --clean nvt_unificado.spec
```
Saída: `dist\Henrique\Henrique.exe` + `dist\Henrique\_internal\`.

## 3. ✅ DECISÃO RESOLVIDA — `console=False` (Eduardo, 10/12) — `console` do EXE
- Hoje o spec tem **`console=True`** (usado na build de verificação; cockpit abriu OK). A nota do spec avisa: *"NÃO mexer sem validar o painel windowed — regressão 28/11: `console=False` tirou o painel"*.
- Mas aquela regressão era do **painel Tkinter antigo**. O boot agora é o **cockpit pywebview** (janela nativa, independente do console). A **LEI instalação profissional** quer **ZERO console CMD** (`console=False`).
- **Precisa de decisão Camille/Eduardo:** manter `console=True` (seguro/validado, mas abre CMD) OU `console=False` (profissional, mas NÃO testado com o cockpit). Recomendo: gerar a oficial em `console=False` e rodar o smoke de boot abaixo; se o cockpit abrir, fica profissional; se não, volta p/ `True` e a remoção do CMD fica para a entrega do Wizard/instalador.

## 4. Smoke pós-build (mesma checklist do Bloco 1, agora no artefato oficial)
1. ✅ duplo-clique `Henrique.exe` → **cockpit abre, DRY, zero agente, sem auto-replicação** (PASSOU; cockpit abriu sem CMD em `console=False`).
2. ⏸️ `Henrique.exe multi` → DRY nos dois lados (Suprema s/`--armed`, PPPoker s/`--auto-arm`) — **ADIADO (depende de cliente)**.
3. ⏸️ 2ª instância com hook ocupado → saída limpa **código 3**, sem pop-up — **ADIADO (depende de cliente)**.
4. ⏸️ `Henrique.exe alerta` com PPPoker aberto → sem exceção (fecha o item 4 do Bloco 1) — **ADIADO (PPPoker não estava aberto)**.
5. ✅ `install\instalar.ps1` com 1 candidato → sem erro de índice (já provado).
6. ✅ **`rescan_executor` DENTRO do artefato** — 2 vias: (a) `build/nvt_unificado/PYZ-00.toc` lista o módulo; (b) runtime — `pyi-archive_viewer -lrb dist\Henrique\Henrique.exe` (recursivo no PYZ embutido) lista `rescan_executor` como membro do `.exe`, junto de `suprema_agente`/`suprema_state`/`suprema_action_vision`.

### Regra de ratificação do `console=False` (ordem do Eduardo, 10/12)
Checklist COMPLETA = #1 + #2 + #3 + #4 + rescan_executor no artefato. **Passando em TUDO → desvio `console=False` RATIFICADO por evidência. Falhando QUALQUER item → reconstruir com `console=True`.**
Hoje: ✅#1, ✅#5, ✅rescan_executor; ⏸️#2/#3/#4 **adiados** por ordem do Eduardo (dependem de cliente vivo; Suprema estava aberta mas não anexei nada a ela, PPPoker fechado). ⇒ **ratificação PARCIAL** — o `console=False` só fica ratificado quando os 3 itens vivos passarem.

## 5. Notas
- `nvt_unificado.spec` é **git-ignored** (config local). Esta auditoria é o registro versionado; se a equipe quiser versionar o spec oficial, basta tirá-lo do `.gitignore` (decisão de vocês).
- Instalador Inno Setup (`next/instalador-0612`) embrulha `dist\Henrique\` — a build oficial é o insumo dele.

## 6. GATE (ordem)
1. **Revisão do código fiado pela Camille** (diffs `suprema_state.py`+`suprema_agente.py` em `f8ade87`).
2. Decisão do `console` (§3).
3. Gerar a oficial (§2) + smoke (§4).
4. **Só então** sessão armada, mesa única, pelo cockpit.

*Relaciona: `LAUDO_ENTREGA_CODIGO_BLOCO0_2026-12-10.md` · `LAUDO_ENTREGA_BUILD_BLOCO1_2026-12-10.md`.*
