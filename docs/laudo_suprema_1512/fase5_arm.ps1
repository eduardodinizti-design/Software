# FASE 5 — ARME cronometrado (rodar no INSTANTE em que o hero tem um spot de raise/all-in chegando)
# Eduardo presente, 1 TELA aberta no Suprema. Este script: limpa Henriques, grava o MARCO de baseline,
# cria a flag de armado e sobe o cockpit armado. Depois disto, rode fase5_watch.sh (Monitor) na hora.
#
# REGRA PERMANENTE: so mate Henrique.exe cujo CommandLine seja do agente Suprema (provado abaixo).
$ErrorActionPreference = 'Stop'
Set-Location 'C:\Meus Projetos\Aplicativos\_repo_software'

# 1) limpa SO o(s) Henrique do agente Suprema (prova pela CommandLine) — nunca o cliente SupremaPoker
Get-CimInstance Win32_Process -Filter "Name='Henrique.exe'" |
  Where-Object { $_.CommandLine -match 'suprema' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Milliseconds 500

# 2) MARCO de baseline: so click_shots criados DEPOIS deste arquivo contam como clique novo
$marker = 'logs\.fase5_arm_marker'
New-Item -ItemType Directory -Force -Path 'logs' | Out-Null
Set-Content -Path $marker -Value ((Get-Date -Format o)) -Encoding utf8   # grava/atualiza mtime = agora

# 3) flag de armado (arme LOGADO) + sobe o cockpit armado (agente nasce com --armed)
$flag = Join-Path $env:LOCALAPPDATA 'NvtTracker\suprema_armed.flag'
New-Item -ItemType Directory -Force -Path (Split-Path $flag) | Out-Null
Set-Content -Path $flag -Value ("ARMED FASE5 " + (Get-Date -Format o)) -Encoding utf8
$p = Start-Process -FilePath 'dist\Henrique\Henrique.exe' -ArgumentList 'suprema' -PassThru -WorkingDirectory ((Get-Location).Path)

Write-Output ("ARMED_FASE5 marker=" + $marker + " flag=OK wizard_pid=" + $p.Id + " ts=" + (Get-Date -Format o))
Write-Output "AGORA rode fase5_watch.sh no Monitor. Backup manual: Ctrl+Alt+D no cockpit desarma."
