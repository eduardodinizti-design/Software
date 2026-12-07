# smoke_test.ps1 - valida a BUILD CONGELADA do NVT Henrique numa pasta LIMPA (sem Python, sem
# instalar nada), em MODO OBSERVACAO. Nao precisa da Suprema aberta (prova boot + imports + ranges).
#
# Uso:  powershell -ExecutionPolicy Bypass -File install\smoke_test.ps1
#       (opcional)  -Dist <caminho p/ dist\Henrique>   -Keep  (nao apaga o sandbox)
param(
    [string]$Dist = "",
    [switch]$Keep
)
$ErrorActionPreference = 'Continue'
$repo = Split-Path -Parent $PSScriptRoot
if (-not $Dist) { $Dist = Join-Path $repo 'dist\Henrique' }
$exe = Join-Path $Dist 'Henrique.exe'

function Line($s) { Write-Host $s; $script:report += ($s + "`r`n") }
$script:report = ""
Line "================ SMOKE TEST - NVT Henrique (build congelada) ================"
Line ("Data        : " + (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'))
Line ("Dist        : $Dist")
if (-not (Test-Path $exe)) { Line "FALHA: Henrique.exe nao existe. Rode o freeze primeiro."; $script:report | Out-File -Encoding utf8 (Join-Path $PSScriptRoot 'smoke\ULTIMO_SMOKE.log'); exit 1 }
Line ("Henrique.exe: " + [math]::Round((Get-Item $exe).Length/1MB,2) + " MB")
Line ("Dist total  : " + [math]::Round((Get-ChildItem $Dist -Recurse | Measure-Object Length -Sum).Sum/1MB,1) + " MB")

# ---- pasta LIMPA (simula instalacao num PC novo; CWD independente, testa o P-2) -------
$sandbox = Join-Path $env:TEMP ("nvt_smoke_" + (Get-Date -Format 'yyyyMMdd_HHmmss'))
$appdir = Join-Path $sandbox 'app'
New-Item -ItemType Directory -Force -Path $appdir | Out-Null
Line ("Sandbox     : $sandbox")
Line ">>> Copiando a build para a pasta limpa..."
Copy-Item -Recurse -Force "$Dist\*" $appdir
$sexe = Join-Path $appdir 'Henrique.exe'

# ranges no caminho FIXO (o que o instalador garante) - necessario p/ assistir_suprema decidir
$fixed = 'C:\Meus Projetos\Aplicativos'
$ranges = @('nvt-ranges-validados.json','nvt-ranges-deep.json','nvt-ranges-eduardo.json')
$rngOK = $true
foreach ($r in $ranges) { if (-not (Test-Path (Join-Path $fixed $r))) { $rngOK = $false; Line "AVISO: range ausente no caminho fixo: $r" } }
# espelha as ranges em {app} tambem (o instalador faz isso p/ o find_data)
foreach ($r in $ranges) { $s = Join-Path $fixed $r; if (Test-Path $s) { Copy-Item -Force $s $appdir } }
Line ("Ranges fixo : " + $(if ($rngOK) {"OK (validados+deep+eduardo em $fixed)"} else {"INCOMPLETO"}))

function Test-Gui($name, $argline) {
    Line ""
    Line "---- $name : Henrique.exe $argline ----"
    $env:NVT_SUPREMA_GUI = "1"   # evita qualquer tentativa de re-exec
    try {
        $p = Start-Process -FilePath $sexe -ArgumentList $argline -WorkingDirectory $sandbox -PassThru
    } catch { Line ("FALHA ao iniciar: " + $_.Exception.Message); return $false }
    Start-Sleep -Seconds 8
    $alive = $false
    try { $alive = -not $p.HasExited } catch {}
    if ($alive) {
        Line "PASS: processo VIVO apos 8s (janela aberta; boot+imports OK, sem crash)."
        # fecha o processo e eventuais filhos
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$($p.Id)" -ErrorAction SilentlyContinue | ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
        Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
        return $true
    } else {
        $code = try { $p.ExitCode } catch { "?" }
        Line "FALHA: processo SAIU sozinho (ExitCode=$code) - provavel crash de import/boot."
        return $false
    }
}

# T1 - Painel (abre a janela de gestao; nao precisa de ranges nem Suprema)
$t1 = Test-Gui "T1 Painel" "painel"
# T2 - Launcher da Suprema em OBSERVACAO (sem Suprema aberta: sobe o Wizard, nao anexa, nao clica)
$t2 = Test-Gui "T2 Agente/Launcher (observacao)" "suprema"

# T3 - cerebro + ranges, OFFLINE (selftest do observador; prova load_advisor no caminho fixo).
# Roda pela FONTE (o agente congelado so decide com cliente vivo); os MESMOS modulos estao no .exe.
Line ""
Line "---- T3 Cerebro+ranges OFFLINE: assistir_suprema --selftest (fonte; CWD=sandbox) ----"
Push-Location $sandbox
$py = (Get-Command python -ErrorAction SilentlyContinue).Source
$t3 = $false
if ($py) {
    $out = & $py -I (Join-Path $repo 'assistir_suprema.py') --selftest 2>&1 | Out-String
    $code = $LASTEXITCODE
    Line ("exit=$code")
    Line (($out -split "`n" | Select-Object -Last 12) -join "`n")
    $t3 = ($code -eq 0)
} else {
    Line "SKIP: python nao esta no PATH desta maquina (so afeta o T3; o .exe nao precisa)."
}
Pop-Location

Line ""
Line "================ RESUMO ================"
Line ("T1 Painel (congelado)             : " + $(if ($t1) {"VERDE"} else {"VERMELHO"}))
Line ("T2 Launcher observacao (congelado): " + $(if ($t2) {"VERDE"} else {"VERMELHO"}))
Line ("T3 Cerebro+ranges offline (fonte) : " + $(if ($t3) {"VERDE"} else {"VERMELHO/SKIP"}))
$verde = $t1 -and $t2
Line ("VEREDITO BUILD CONGELADA          : " + $(if ($verde) {"VERDE (boot+observacao OK)"} else {"NAO-VERDE"}))

if (-not $Keep) { Remove-Item -Recurse -Force $sandbox -ErrorAction SilentlyContinue }
New-Item -ItemType Directory -Force -Path (Join-Path $PSScriptRoot 'smoke') | Out-Null
$logpath = Join-Path $PSScriptRoot ('smoke\smoke_' + (Get-Date -Format 'yyyy-MM-dd_HHmmss') + '.log')
$script:report | Out-File -Encoding utf8 $logpath
Copy-Item -Force $logpath (Join-Path $PSScriptRoot 'smoke\ULTIMO_SMOKE.log')
Line ("Log salvo em: $logpath")
if ($verde) { exit 0 } else { exit 1 }
