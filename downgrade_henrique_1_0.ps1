<#
  DOWNGRADE para HENRIQUE 1.0 MTT (rollback do 2.0/Next -> 1.0 Stable).

  O 1.0 é o Stable atual (fonte em _repo_software + exe congelado no backup A/B). Este
  script RESTAURA os artefatos do 1.0 a partir do backup verificado (restauração-por-cópia,
  byte-fiel) para um -Target, e CONFERE por SHA-256 contra o MANIFEST.

  SEGURANÇA (proteções obrigatórias desta fase):
   - Por padrão restaura para um diretório ISOLADO de recuperação (NÃO toca o Stable vivo).
   - RECUSA escrever sobre o Stable vivo (_repo_software) a menos que -ConfirmOverwriteStable.
   - robocopy /E sem /MIR (não apaga nada fora do que copia).
   - Só LÊ o backup; o Next não é tocado.

  Uso:
    # TESTE do procedimento (isolado, não altera nada operacional):
    powershell -ExecutionPolicy Bypass -File downgrade_henrique_1_0.ps1

    # ROLLBACK REAL (sobrescreve o Stable vivo) — exige confirmação explícita:
    powershell -ExecutionPolicy Bypass -File downgrade_henrique_1_0.ps1 `
        -Target "C:\Meus Projetos\Aplicativos\_repo_software" -ConfirmOverwriteStable
#>
param(
  [string]$Source = 'C:\NVT_BACKUP_STABLE\A',
  [string]$Target = 'C:\NVT_NEXT\_recovery_1_0_test',
  [string[]]$Parts = @('source_live', 'frozen'),
  [switch]$ConfirmOverwriteStable
)
$ErrorActionPreference = 'Stop'
function Falhar($m){ Write-Host "ERRO: $m" -ForegroundColor Red; exit 2 }

$STABLE = 'C:\Meus Projetos\Aplicativos\_repo_software'
if(-not (Test-Path -LiteralPath $Source)){ Falhar "backup de origem nao existe: $Source" }
if(-not (Test-Path -LiteralPath (Join-Path $Source 'MANIFEST.sha256'))){ Falhar "backup sem MANIFEST.sha256" }

$targetFull = [System.IO.Path]::GetFullPath($Target)
if($targetFull.TrimEnd('\') -ieq $STABLE.TrimEnd('\') -and -not $ConfirmOverwriteStable){
  Falhar "Target e o Stable VIVO ($STABLE). Rollback real exige -ConfirmOverwriteStable. (Teste usa alvo isolado.)"
}
Write-Host "=== DOWNGRADE -> HENRIQUE 1.0 ===" -ForegroundColor Cyan
Write-Host ("  origem (backup 1.0): {0}" -f $Source)
Write-Host ("  destino           : {0}" -f $targetFull)
Write-Host ("  partes            : {0}" -f ($Parts -join ', '))
Write-Host ("  modo              : {0}" -f $(if($ConfirmOverwriteStable){'ROLLBACK REAL (sobrescreve Stable)'}else{'TESTE (isolado)'}))

New-Item -ItemType Directory -Force -Path $targetFull | Out-Null
$t0 = Get-Date
foreach($part in $Parts){
  $src = Join-Path $Source $part
  if(-not (Test-Path -LiteralPath $src)){ Write-Host "  (parte ausente no backup, pulada): $part" -ForegroundColor Yellow; continue }
  & robocopy $src (Join-Path $targetFull $part) /E /COPY:DAT /DCOPY:DAT /R:2 /W:2 /NFL /NDL /NP /NJH | Out-Null
  if($LASTEXITCODE -ge 8){ Falhar "robocopy falhou em $part (exit $LASTEXITCODE)" }
}
Copy-Item -LiteralPath (Join-Path $Source 'MANIFEST.sha256') -Destination $targetFull -Force
$dt = ((Get-Date)-$t0).TotalSeconds
Write-Host ("  copia concluida em {0:N1}s" -f $dt) -ForegroundColor Green

# Verificacao SHA-256 das partes restauradas contra o MANIFEST
$man = Get-Content -LiteralPath (Join-Path $targetFull 'MANIFEST.sha256')
$ok=0; $bad=0; $skip=0
foreach($line in $man){
  if($line -match '^(\S+)\s+(\d+)\s+(.+)$'){
    $h=$matches[1]; $rel=$matches[3]
    $top = ($rel -split '[\\/]',2)[0]
    if($Parts -notcontains $top){ $skip++; continue }   # só confere as partes restauradas
    $fp = Join-Path $targetFull $rel
    if(Test-Path -LiteralPath $fp){
      if((Get-FileHash -LiteralPath $fp -Algorithm SHA256).Hash -eq $h){$ok++}else{$bad++}
    } else {$bad++}
  }
}
Write-Host "=== VERIFICACAO ===" -ForegroundColor Cyan
Write-Host ("  restaurados OK={0}  DIVERGENTES={1}  (fora do escopo, nao conferidos={2})" -f $ok,$bad,$skip)
Write-Host ("  Stable vivo intacto? {0}" -f (Test-Path "$STABLE\iniciar_henrique.py"))
Write-Host ("  Next intacto?        {0}" -f (Test-Path 'C:\NVT_NEXT\Henrique-Next\iniciar_henrique.py'))

if($bad -eq 0 -and $ok -gt 0){
  Write-Host "`n  DOWNGRADE 1.0 => OK (artefatos do 1.0 restaurados e verificados)" -ForegroundColor Green
  exit 0
} else {
  Write-Host "`n  DOWNGRADE 1.0 => FALHOU (verificacao)" -ForegroundColor Red
  exit 1
}
