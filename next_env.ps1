$env:NVT_ROLE='next'
Set-Location 'C:\NVT_NEXT\Henrique-Next'
# venv isolado do Next (NumPy 2.2.6 pinado, sombra do global; Stable 1.0 segue no global 2.5.4)
$venv = 'C:\NVT_NEXT\.venv-next\Scripts\Activate.ps1'
if (Test-Path $venv) { . $venv } else { Write-Host 'AVISO: venv .venv-next ausente — rode: python -m venv --system-site-packages C:\NVT_NEXT\.venv-next; .venv-next\Scripts\python -m pip install numpy==2.2.6' }
Write-Host 'Ambiente NEXT (Fase 2 Opponent Intelligence). Stable intocado. Captura real OFF (so sintetico). venv=.venv-next NumPy 2.2.6.'
