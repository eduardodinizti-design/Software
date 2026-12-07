# build_installer.ps1 - pipeline COMPLETO do instalador do NVT Henrique.
#   1) Congela o app com PyInstaller (install\henrique.spec) -> dist\Henrique\Henrique.exe
#   2) Compila o setup.exe com o Inno Setup (install\henrique_setup.iss), SE o ISCC existir.
#
# Uso (da raiz do repo _repo_software / worktree):
#   powershell -ExecutionPolicy Bypass -File install\build_installer.ps1
#
# Saidas:
#   dist\Henrique\                                      (app congelado - NAO versionar)
#   dist\NVT-Henrique-2026-12-07-be2f252-setup.exe      (setup - NAO versionar; copie p/ o Desktop)
$ErrorActionPreference = 'Stop'

# CWD = raiz do repo (o spec usa os.getcwd() como HERE)
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
Write-Host ">>> Repo: $repo"

# ---- 1) PyInstaller -------------------------------------------------------------------
python -c "import PyInstaller" 2>$null
if (-not $?) { Write-Host "PyInstaller ausente. pip install pyinstaller" -ForegroundColor Red; exit 1 }

foreach ($d in @('build\Henrique', 'dist\Henrique')) { if (Test-Path $d) { Remove-Item -Recurse -Force $d } }

Write-Host ">>> Congelando (PyInstaller)... pode levar alguns minutos."
python -m PyInstaller --noconfirm --clean --distpath dist --workpath build install\henrique.spec
if (-not (Test-Path 'dist\Henrique\Henrique.exe')) {
    Write-Host ">>> FALHOU: dist\Henrique\Henrique.exe nao foi gerado." -ForegroundColor Red; exit 1
}
$mb = [math]::Round((Get-ChildItem 'dist\Henrique' -Recurse | Measure-Object Length -Sum).Sum/1MB,1)
Write-Host ">>> OK: dist\Henrique\Henrique.exe ($mb MB congelados)."

# ---- 1b) STAGING dos ranges -----------------------------------------------------------
# Os 3 packs VIVOS sao copiados p/ dist\staging_ranges (gitignored). O .iss os EMBARCA daqui
# (sem `external`), para que cheguem a um PC LIMPO (o notebook do Eduardo). SEM esta copia o
# ISCC FALHA no build (nunca instala pasta de ranges vazia em silencio).
# ATENCAO (escopo): esta etapa so copia o ARQUIVO (mecanica). O CONTEUDO dos packs vivos
# segue PENDENTE de conserto de dado (AA-fold; decisao do Eduardo) - ver INSTALADOR_NOTAS.md sec.9.
$aplic = 'C:\Meus Projetos\Aplicativos'
$stage = 'dist\staging_ranges'
if (Test-Path $stage) { Remove-Item -Recurse -Force $stage }
New-Item -ItemType Directory -Force -Path $stage | Out-Null
$packs = @('nvt-ranges-validados.json', 'nvt-ranges-deep.json', 'nvt-ranges-eduardo.json')
foreach ($fn in $packs) {
    $src = Join-Path $aplic $fn
    if (-not (Test-Path $src)) {
        Write-Host ">>> FALHOU: pack vivo ausente: $src (necessario p/ embarcar no setup)." -ForegroundColor Red; exit 1
    }
    Copy-Item -Force $src (Join-Path $stage $fn)
    Write-Host ">>> staging range: $fn"
}
$smb = [math]::Round((Get-ChildItem $stage | Measure-Object Length -Sum).Sum/1MB,1)
Write-Host ">>> OK: ranges em staging ($smb MB) -> serao EMBUTIDOS no setup.exe."

# ---- 2) Inno Setup (se disponivel) ----------------------------------------------------
$iscc = @(
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1

if (-not $iscc) {
    Write-Host ""
    Write-Host ">>> Inno Setup (ISCC.exe) NAO encontrado - o freeze esta pronto, mas o setup.exe NAO foi gerado." -ForegroundColor Yellow
    Write-Host "    Instale o Inno Setup 6 (https://jrsoftware.org/isdl.php) e rode de novo," -ForegroundColor Yellow
    Write-Host "    ou compile a mao:  `"C:\Program Files (x86)\Inno Setup 6\ISCC.exe`" install\henrique_setup.iss" -ForegroundColor Yellow
    exit 2
}

Write-Host ">>> Compilando o setup com: $iscc"
& $iscc "install\henrique_setup.iss"
if ($LASTEXITCODE -ne 0) { Write-Host ">>> FALHOU: ISCC retornou $LASTEXITCODE" -ForegroundColor Red; exit 1 }

$setup = Get-ChildItem 'dist\NVT-Henrique-*-setup.exe' -ErrorAction SilentlyContinue | Select-Object -First 1
if ($setup) {
    Write-Host ""
    Write-Host ">>> PRONTO: $($setup.FullName)  ($([math]::Round($setup.Length/1MB,1)) MB)"
    Write-Host ">>> Copie esse setup.exe p/ o notebook e rode (instalacao guiada em portugues)."
} else {
    Write-Host ">>> ISCC rodou mas nao achei o setup.exe em dist\. Veja o log acima." -ForegroundColor Yellow
}
