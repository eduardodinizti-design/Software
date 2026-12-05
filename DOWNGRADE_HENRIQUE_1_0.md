# Procedimento de DOWNGRADE para o Henrique 1.0 MTT

Rollback do Henrique 2.0 (ambiente Next) de volta ao **1.0 funcional** (Stable). Formalizado
e TESTADO na reconstrução do Stable v2 (Fase 2). **Em teste nada operacional é tocado.**

## Contexto
- **1.0 = o Stable atual**, que permanece **intacto**: fonte em
  `C:\Meus Projetos\Aplicativos\_repo_software` (atalho `Desktop\Henrique.lnk` →
  `pythonw iniciar_henrique.py --gui`) + exe congelado no backup (`frozen\Henrique\Henrique.exe`).
- **2.0 = o ambiente Next** isolado em `C:\NVT_NEXT\Henrique-Next` (`NVT_ROLE=next`, venv
  `C:\NVT_NEXT\.venv-next` com NumPy 2.2.6). O Next **nunca** escreve no Stable.
- Backups verificados (G-0): `C:\NVT_BACKUP_STABLE\A` e `…\Desktop\NVT_BACKUP_STABLE\B`
  (5929 SHA-256, íntegros) + cópia em OneDrive (upload pendente de sync).

## Caminho 1 — rollback trivial (o 1.0 já está vivo)
Como o Stable não foi modificado, "voltar ao 1.0" é simplesmente **parar de usar o Next e
rodar o Stable**:
1. Fechar qualquer processo do Next.
2. Abrir `Desktop\Henrique.lnk` (ou rodar `pythonw iniciar_henrique.py --gui` em
   `_repo_software`). O 1.0 roda da fonte intocada, com o NumPy global (2.5.4).
Nenhuma restauração é necessária neste caminho.

## Caminho 2 — restauração do 1.0 a partir do backup (recuperação)
Para quando o Stable vivo precise ser recriado (dano/perda). Usa restauração-por-cópia
byte-fiel + verificação SHA-256.

### Script
`downgrade_henrique_1_0.ps1` (neste repo). Parâmetros: `-Source` (backup, default A),
`-Target` (default **isolado** `C:\NVT_NEXT\_recovery_1_0_test`), `-Parts`
(default `source_live, frozen`), `-ConfirmOverwriteStable` (exigido p/ sobrescrever o Stable vivo).

```powershell
# TESTE (isolado — não altera nada operacional):
powershell -ExecutionPolicy Bypass -File downgrade_henrique_1_0.ps1

# ROLLBACK REAL (sobrescreve o Stable vivo) — só com confirmação explícita:
powershell -ExecutionPolicy Bypass -File downgrade_henrique_1_0.ps1 `
    -Target "C:\Meus Projetos\Aplicativos\_repo_software" -ConfirmOverwriteStable
```

### Proteções do script
- Restaura para diretório **isolado** por padrão; **recusa** o Stable vivo sem
  `-ConfirmOverwriteStable`.
- `robocopy /E` (sem `/MIR`) — não apaga nada fora do que copia.
- Só LÊ o backup; verifica cada arquivo restaurado contra o `MANIFEST.sha256`.

### Evidência do teste (05/12/2026, isolado)
```
destino : C:\NVT_NEXT\_recovery_1_0_test   (modo TESTE)
partes  : source_live, frozen   | cópia 2,5s
VERIFICACAO: restaurados OK=5915  DIVERGENTES=0
Stable vivo intacto? True   | Next intacto? True
smoke: py_compile iniciar_henrique.py OK  (1.0 restaurado é válido)
DOWNGRADE 1.0 => OK
```
(diretório de teste de ~1 GB removido após a prova.)

## NumPy no downgrade
- 1.0 roda no **interpretador global** (NumPy 2.5.4) — inalterado.
- 2.0/Next roda na **venv** `.venv-next` (NumPy **2.2.6** pinado, sombra do global).
- Downgrade = usar o global; nenhuma mexida em pip global é necessária.

## Checklist de rollback
- [ ] Fechar processos do Next.
- [ ] (Caminho 1) rodar `Desktop\Henrique.lnk` → 1.0 no ar.
- [ ] (Caminho 2, só se o Stable estiver danificado) rodar o script com
      `-ConfirmOverwriteStable -Target <Stable>`, depois validar `iniciar_henrique.py`.
- [ ] Confirmar que o Next permanece isolado (não precisa ser removido para o 1.0 rodar).
