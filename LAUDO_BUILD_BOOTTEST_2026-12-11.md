# LAUDO — Rebuild oficial + boot-test (FASE 2) · 2026-12-11

**Branch:** `next/fix-henrique2.0-1012` · **Commit de código do estado buildado:** `cb43a51`
(inclui Bloco 0 + Bloco 1 + cockpit portado `321c9af` + deleção do Painel Tkinter `a3bc0b5` +
FIX-5 item 1 `5f0df62` + FIX-5 item 2 `cb43a51`).

## Rebuild oficial
- Comando: `C:\NVT_NEXT\.venv-next\Scripts\python.exe -m PyInstaller --noconfirm --clean nvt_unificado.spec`
- PyInstaller **6.22.3** · spec com **`console=False`** (OFICIAL, Eduardo 10/12).
- Resultado: **Build complete, exit 0**. Artefato: `dist\Henrique\Henrique.exe`
  - tamanho **21.024.063 bytes** · mtime **2026-12-11 09:38:40** · sha256 `daaf7d4b1dce809f6bf2…`
  - `dist\Henrique\_internal\` gerado (COLLECT OK).

## Boot-test #1 (artefato oficial, captura anexada)
- **Duplo-clique / launch sem argumento** (`Henrique.exe`, pid 15568).
- ✅ **Cockpit abre em janela nativa** título **"NVT Henrique"** (1440×920), **SEM console/CMD**
  (confirma `console=False` no artefato oficial — a regressão 28/11 era do painel Tkinter DELETADO).
- ✅ **DRY / zero agente:** snapshot de processos pós-boot = **1×** `Henrique.exe` (o cockpit) +
  helpers `msedgewebview2` (engine do pywebview, esperado). **Nenhum** `suprema-agente`, `operar`,
  `iniciar`, `python` agente ou `frida`. Status do cockpit: **"Offline"**. Os clientes abertos
  (SupremaPoker pid 2492, PPPoker pid 10876) ficaram **intocados** — o cockpit não anexou hook nem clicou.
- ✅ **Encerramento limpo:** `CloseMainWindow()` fechou o cockpit (0× `Henrique.exe` restante).
- Evidência: **`BOOTTEST_OFICIAL_2026-12-11.png`** (render idêntico ao `COCKPIT_APROVADO_RENDER_2026-12-10.png`;
  ao fundo o JACKPOT da Suprema aberta, provando que o cockpit coexiste sem tocá-la).

## Pendências da verificação da build (FASE 3 — exigem passo com cliente vivo)
Os dois clientes JÁ ESTÃO ABERTOS hoje (Suprema 2492 + PPPoker 10876), então #2 e #3 são executáveis:
- **#2** `Henrique.exe multi` em DRY → capturar as linhas de comando spawnadas (Suprema s/ `--armed`,
  PPPoker s/ `--armar`). Estático já provado: em `iniciar_multi.py:85-86/96-97` os flags de arme são
  guardados por `if args.armar` — DRY não os adiciona. Falta a captura viva do cmdline do filho.
- **#3** 2ª instância com hook ocupado → **saída limpa código 3** (`nvtbot_main.py:74-79`), sem popup.
- **#4** (alerta) não-bloqueante.

> **#2/#3 sobem agentes (DRY) e anexam hook Frida nos clientes VIVOS do Eduardo** → executar na janela
> coordenada da sessão (FASE 4), com o Eduardo presente. O **arme** segue sendo palavra do Eduardo, no
> cockpit, com o stop-loss dele — nada arma antes disso.
