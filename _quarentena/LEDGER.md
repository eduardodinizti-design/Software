# QUARENTENA — FAXINA FASE 3 — 2026-12-16

**Autoridade (portão de citação):** mapa canônico aprovado pelo Eduardo, commit `60af670`
(decisões B1 cockpit=FONTE / A consolidar / C atalho único). **Regra:** mover, **nunca deletar** —
tudo aqui é recuperável. **Nenhum processo foi encerrado** para fazer estes moves (regra 1).

**Prova de preservação (consolidação A):** antes de mover o clone `C:\NVT_NEXT`, as **103 branches**
do `Henrique-Next` foram trazidas para `refs/remotes/nvtnext/*` em `_repo_software`
(verificação commit-a-commit: **OK=103, FALTA=0**). Nada de histórico se perde.

## Movimentos (todos OK)
| item | de → para (sob `_quarentena/`) | motivo |
|---|---|---|
| `dist/` | `builds/dist` | build errado 16/12 (nvt_unificado armado) + `Henrique.bak-20261215` |
| `dist_cockpit/` | `builds/dist_cockpit` | build do **Wizard** (henrique.spec) — não é o cockpit |
| `dist_bot/` | `builds/dist_bot` | build legado NVTBot |
| `build/` `build_cockpit/` `build_bot/` | `builds/` | intermediários PyInstaller (regeneráveis) |
| `Software-326fbfeb…b3a/` | `copias/` | cópia extra do repo Software |
| `_ranges_backup_2026-12-07_preQ/` | `backups/` | backup de ranges (duplicatas do pack fonte) |
| `_recuperacao/` | `backups/` | recuperação antiga |
| `Aplicativos\logs/` (vazio) | `backups/logs` | logs órfãos |
| `C:\NVT_NEXT/` (clone + wt-*) | `nvt_next/` | clone redundante do mesmo `Software.git`; branches preservadas |
| `NVTBot.spec` | `specs/NVTBot.spec` | legado (git-ignored) |
| `nvt_unificado.spec` | `specs/nvt_unificado.spec` | sobe ARMADO no bare; **não é o build do cockpit** |
| `install/henrique.spec` | `specs/henrique.spec` | builda o **Wizard**, não o cockpit |

## Ponteiros varridos
- **Packs/ranges canônicos**: permanecem em `C:\Meus Projetos\Aplicativos\nvt-ranges-*.json` (5 arquivos,
  caminho ABSOLUTO fixo que o código lê). Só saíram as **cópias** (`_ranges_backup`, e as de `NVT_NEXT`).
- **`--dump-raw`**: na FONTE resolve por `REPO=dirname(__file__)` → `_repo_software\logs\suprema_raw`
  (o problema do dump cair dentro do `_internal\` era só do exe congelado; B1=fonte já está correto).
- **`install/build.ps1`** (vivo) referenciava `install\henrique.spec` (movido): recebeu **cabeçalho
  OBSOLETO** (comentário, sem mudar comportamento) apontando B1=fonte e a nova localização do spec.
- **Atalho "Henrique"** (OneDrive) → `pythonw iniciar_henrique.py --dashboard` (lançador B1). Reconferido.
- **Flags** em `%LOCALAPPDATA%\NvtTracker` — intocadas.

## PENDENTE (hold de segurança — ver relatório)
- `.claude/worktrees/agent-*` (13 worktrees, ~3,4 GB) são worktrees do **repo VIVO** desta sessão.
  Removê-los à força agora pode quebrar o git da sessão em curso. As branches que eles apontam já estão
  preservadas em `refs/heads`. Proposta: `git worktree remove --force` (preserva as branches) — aguarda OK.
