# F26 — Botão "Abrir Suprema" no cockpit — ENTREGA

**Data:** 2026-12-17 · **Frente:** F26 · **Branch:** `frente/f26-botao-abrir-suprema` (base `01764f5`)
**Autoria:** Camille · **Dono:** Eduardo · **Jogador:** Henrique

> **Cerca (declarada no despacho):** dono único do **botão + endpoint**; **não toca o resto da grade**.
> Só o atalho cockpit→app. **Recuperação automática pós-queda = FUTURO, fora do escopo.**

## O que entrega
- **Botão** "🟢 Abrir Suprema" no **topo da Grade do Dia** (`painel_cockpit.html`, 1º card da seção
  `#s-grade`) + mensagem de status. Handler próprio (IIFE), `SERVER`-gated como os irmãos (em `file://`
  dá alerta honesto, não fica mudo).
- **Endpoint** `POST /api/suprema/open` (`painel_cockpit.py`, 1 rota ao lado de `/api/launcher/gui`) →
  `suprema_app_launch.open_suprema()`.
- **Módulo novo** `suprema_app_launch.py` (isolado, para não cruzar a superfície da grade):
  - `resolve_suprema_exe()` — **nunca inventa caminho**; ordem: override `NVT_SUPREMA_EXE` → registro do
    Windows (App Paths / Uninstall `InstallLocation` com DisplayName ~ "Suprema") → caminho comum
    `C:\Program Files (x86)\SupremaPoker\SupremaPoker.exe`.
  - `open_suprema()` — se **já aberto** (psutil), **não reabre**; senão resolve e abre via `os.startfile`.
    **Best-effort, nunca lança**; `launcher`/`running`/`resolver` injetáveis.
- **Recon (read-only) do alvo nesta máquina:** processo rodando em
  `C:\Program Files (x86)\SupremaPoker\SupremaPoker.exe`; registrado como `SupremaPoker 1.1.0`
  (InstallLocation idem); atalhos no Menu Iniciar e Public Desktop. Resolução robusta por todas as fontes.

## Prova
- `test_suprema_app_launch.py`: ordem de resolução, pula fonte vazia/que explode, não-encontrado honesto,
  **já-aberto NÃO reabre**, abre quando não está rodando, falha do launcher não derruba. **`launcher`
  injetado em TODOS os testes → o app NUNCA é aberto de verdade.**
- `py_compile` do `painel_cockpit.py` OK; suíte do servidor do cockpit + F26 = **35 passed**.
- **Eu não abri o app** (regra 3): só implementei o botão que o Eduardo clica.

## Fora do escopo (futuro, registrado)
Recuperação automática pós-queda (reabrir sozinho quando o cliente cai) — **não** foi feito; é frente
futura. Este botão é só o atalho manual cockpit→app.
