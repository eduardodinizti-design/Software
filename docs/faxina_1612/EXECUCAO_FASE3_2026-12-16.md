# FAXINA — RELATÓRIO DE EXECUÇÃO (Fase 3) — 2026-12-16

**Autoridade:** mapa canônico aprovado pelo Eduardo, commit `60af670` (decisões **B1** cockpit=FONTE /
**A** consolidar NVT_NEXT / **C** atalho único "Henrique"). Portão de citação observado em cada movimento.

## 1. Consolidação (A) — feita e provada, zero perda
- `_repo_software` e `C:\NVT_NEXT\Henrique-Next` eram **dois clones separados** do mesmo `Software.git`.
- Trouxe **todas as 103 branches** do Henrique-Next para `_repo_software` em `refs/remotes/nvtnext/*`
  (fetch aditivo, sem colisão). **Prova commit-a-commit: OK=103, FALTA=0.** As 41 branches locais do
  `_repo_software` ficaram intactas; HEAD inalterado.
- **Decisão transparente:** consolidei as branches como refs (todos os tips no repo único). **Não
  re-materializei** os ~16 working-copies de worktree — isso re-incharia o repo (já grande) contra o
  objetivo da faxina. Qualquer worktree de dev nasce sob a raiz única por 1 comando, a partir das branches
  preservadas. Sinalizado, não decidido calado.

## 2. Quarentena (mover, nunca deletar) — 14 itens, todos OK
Destino `_repo_software\_quarentena\` (blobs grandes git-ignored; `LEDGER.md` e `specs\_ROTULO.md`
rastreados). Detalhe por item em `_quarentena/LEDGER.md`. Resumo: `dist/` (build errado + `.bak`),
`dist_cockpit/` (Wizard), `dist_bot/`, `build*/`, cópia `Software-326fbfeb…`, `_ranges_backup…`,
`_recuperacao`, `Aplicativos\logs` (vazio), **clone `C:\NVT_NEXT`** (após preservar), e os 3 specs
(`henrique.spec`, `nvt_unificado.spec`, `NVTBot.spec`) rotulados "não são o build do cockpit".

## 3. Varredura de ponteiros
- **Ranges canônicos** permanecem em `C:\Meus Projetos\Aplicativos\nvt-ranges-*.json` (5; caminho fixo que o
  código lê). Só as **cópias** saíram.
- **`--dump-raw`**: na FONTE já cai em `_repo_software\logs\suprema_raw` (`REPO=dirname(__file__)`); o bug do
  dump dentro do `_internal\` era exclusivo do exe congelado. B1=fonte ⇒ **sem mudança de código**.
- **`install/build.ps1`** (vivo) apontava para o `henrique.spec` movido → recebeu **cabeçalho OBSOLETO**
  (comentário; sem mudar comportamento) indicando B1=fonte e a nova localização.
- **Atalho "Henrique"** (OneDrive/Área de Trabalho) → `pythonw iniciar_henrique.py --dashboard`. Reconferido.
- **Flags** `%LOCALAPPDATA%\NvtTracker` intocadas.

## 4. Provas de integridade
- **Compilação do caminho canônico (fonte), sem GUI:** `py_compile` de `iniciar_henrique.py`,
  `painel_cockpit.py`, `iniciar_multi.py`, `nvtbot_main.py`, `suprema_agente.py` → **OK (5/5)**.
- **git**: branch `fix/p0-1-arvore-referencia-nao-executavel`; **remoto alcançável** (`ls-remote` OK).
  Commits da faxina rastreiam só: `.gitignore`, `install/build.ps1`, `_quarentena/LEDGER.md`,
  `_quarentena/specs/_ROTULO.md`, docs. (Arquivos não-rastreados pré-existentes — xpoker, planos antigos —
  **não** foram tocados.)

## 5. Declaração de conformidade com as REGRAS
- Regra 1 — **nenhum processo foi encerrado** para esta faxina.
- "mover, nunca deletar" — **nada deletado**; tudo em `_quarentena/` (recuperável) ou preservado em refs.
- Regra 3 — **nenhuma GUI aberta**; prova por compilação.
- Regra 4 — **agente não armado nem tocado**; caminho canônico (lançador/cockpit) nasce DRY.
- Regra 6 — **nenhuma mudança de comportamento de código** (só comentário em `build.ps1`, `.gitignore`,
  e movimentação de arquivos; compilação verde).
- Regra 7 — portão de citação a cada movimento (autoridade `60af670` + prova de preservação).

## 6. Worktrees `agent-*` — REMOVIDOS (ordem do Eduardo, soberania/regra 8)
O hold da regra 7 foi levantado por **ordem explícita do Eduardo** (a atribuição que faltava). Executado pelo
método dele: `git worktree remove --force`, um a um, pelo git. **Prova: 13/13 removidos, 0 resistiram;
branches locais 41→41 (idêntico); árvore principal sem mudança em rastreados; nenhum processo encerrado.**
8 tinham branch (ficam); 5 eram DETACHED — SHAs registrados no `_quarentena/LEDGER.md` p/ recuperação.

## 7. Pendente
- **Prova de subida** (destravada pela faxina): o **Eduardo** abre pelo atalho "Henrique"; eu fotografo o
  `painel_cockpit` nascido **PAUSED/DRY**; a Camille verifica. Medição armada vem depois dela.
