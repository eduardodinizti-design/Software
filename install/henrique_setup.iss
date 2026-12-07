; ============================================================================
;  NVT Henrique — Instalador (Inno Setup 6)  —  Wizard em PORTUGUES
;  Agente de poker MTT da Suprema. Congelado com PyInstaller (dispensa Python).
;
;  Compilar:  "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" install\henrique_setup.iss
;             (ou rode  install\build_installer.ps1  que faz freeze + compilacao)
;  Pre-requisito: o freeze precisa existir em  dist\Henrique\Henrique.exe
;                 (gere com:  python -m PyInstaller --noconfirm --clean install\henrique.spec)
;
;  REGRAS DA CASA honradas aqui:
;   - NADA ARMADO por padrao: o instalador NAO cria suprema_armed.flag nem define
;     NVT_STOP_LOSS. O launcher sobe em modo OBSERVACAO (DRY). Armar e' decisao do
;     Eduardo na maquina dele (checkbox "Armar" no Wizard).
;   - ZERO credenciais embutidas.
;   - Portabilidade: alem de {app}, as ranges e a arte vao para o caminho FIXO que o
;     codigo espera (C:\Meus Projetos\Aplicativos\...). Ver INSTALADOR_NOTAS.md.
; ============================================================================

#define AppName "NVT Henrique"
#define AppVer "2026.12.07"
#define AppPublisher "NVT Poker Team"
#define TipSha "be2f252"
; Pasta FIXA que o codigo-fonte espera (assistir_suprema.py, iniciar_suprema.py):
#define FixedDataDir "C:\Meus Projetos\Aplicativos"
; Raiz do repo (pasta-mae de install\) e saida do freeze:
#define RepoRoot AddBackslash(SourcePath) + ".."
#define DistDir  RepoRoot + "\dist\Henrique"
; STAGING dos ranges: build_installer.ps1 copia os 3 packs vivos p/ esta pasta ANTES de compilar.
; O .iss os EMBARCA daqui (sem `external`), para que cheguem a um PC limpo. (dist\ e' gitignored.)
#define StageRanges RepoRoot + "\dist\staging_ranges"

[Setup]
AppId={{B3F2A7C1-NVT-HENRIQUE-SUPREMA-0001}
AppName={#AppName}
AppVersion={#AppVer}
AppVerName={#AppName} {#AppVer} ({#TipSha})
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\NVT\Henrique
DefaultGroupName=NVT Henrique
DisableProgramGroupPage=yes
OutputDir={#RepoRoot}\dist
OutputBaseFilename=NVT-Henrique-2026-12-07-{#TipSha}-setup
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
ArchitecturesAllowed=x64compatible
MinVersion=10.0
PrivilegesRequired=admin
UninstallDisplayIcon={app}\Henrique.exe
SetupIconFile={#FixedDataDir}\NVT-Mesas-src\assets\nvt.ico
DisableWelcomePage=no

[Languages]
Name: "pt"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Messages]
pt.WelcomeLabel2=Este assistente vai instalar o %n%n    - NVT Henrique [name/ver] (agente da Suprema, ja CONGELADO: nao precisa de Python)%n    - Os ranges do Henrique (validados + deep + Eduardo)%n    - A arte e os atalhos (Painel e Agente)%n%nNADA e' armado por padrao: o Henrique sobe em modo OBSERVACAO (le, mostra o plano e salva as maos, mas NAO clica). Voce liga o modo de jogar depois, no proprio Wizard.%n%nRecomendado: feche a Suprema antes de continuar.
pt.FinishedHeadingLabel=Instalacao concluida — primeiros passos
pt.FinishedLabel=O NVT Henrique foi instalado. Leia os PRIMEIROS PASSOS na proxima tela e depois abra o Painel pelo atalho na Area de Trabalho.

[Tasks]
Name: "desktopicon"; Description: "Criar atalhos na Area de Trabalho (Painel e Agente)"; GroupDescription: "Atalhos:"
Name: "fixedranges"; Description: "Instalar os ranges tambem em C:\Meus Projetos\Aplicativos (OBRIGATORIO p/ o Henrique decidir o pre-flop)"; GroupDescription: "Dados:"; Flags: checkedonce

[Dirs]
Name: "{app}\logs"; Flags: uninsneveruninstall
Name: "{#FixedDataDir}"; Flags: uninsneveruninstall
Name: "{#FixedDataDir}\NVT-Mesas-src\assets"; Flags: uninsneveruninstall

[Files]
; ---- App congelado (PyInstaller onedir) ----------------------------------------------
Source: "{#DistDir}\Henrique.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#DistDir}\_internal\*"; DestDir: "{app}\_internal"; Flags: ignoreversion recursesubdirs createallsubdirs
; Qualquer arquivo solto na raiz do dist (ex. .bat de atalho), sem sobrescrever o exe:
Source: "{#DistDir}\*"; DestDir: "{app}"; Excludes: "Henrique.exe,_internal\*"; Flags: ignoreversion skipifsourcedoesntexist

; ---- RANGES: EMBARCADOS no setup (lidos do STAGING no build) -------------------------
; Os 3 packs vivos sao EMBUTIDOS no setup.exe (SEM `external`), entao chegam a um PC LIMPO.
; build_installer.ps1 popula {#StageRanges} a partir dos packs vivos antes de compilar o .iss;
; se o staging faltar, o ISCC FALHA no build (erro alto), nunca instala vazio em silencio.
; Destino 1 = {app} (p/ app_paths.find_data dos modulos PPPoker):
Source: "{#StageRanges}\nvt-ranges-validados.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageRanges}\nvt-ranges-deep.json";      DestDir: "{app}"; Flags: ignoreversion
Source: "{#StageRanges}\nvt-ranges-eduardo.json";   DestDir: "{app}"; Flags: ignoreversion

; Destino 2 = caminho FIXO que assistir_suprema.load_advisor() carrega HARDCODED (OBRIGATORIO):
Source: "{#StageRanges}\nvt-ranges-validados.json"; DestDir: "{#FixedDataDir}"; Tasks: fixedranges; Flags: ignoreversion
Source: "{#StageRanges}\nvt-ranges-deep.json";      DestDir: "{#FixedDataDir}"; Tasks: fixedranges; Flags: ignoreversion
Source: "{#StageRanges}\nvt-ranges-eduardo.json";   DestDir: "{#FixedDataDir}"; Tasks: fixedranges; Flags: ignoreversion

; ---- ARTE no caminho FIXO que iniciar_suprema.py espera (LOGO_PNG / ICON_ICO) ---------
Source: "{#FixedDataDir}\Logótipo NVT Poker Team transparente.png"; DestDir: "{#FixedDataDir}"; Flags: ignoreversion external skipifsourcedoesntexist
Source: "{#FixedDataDir}\NVT-Mesas-src\assets\nvt.ico"; DestDir: "{#FixedDataDir}\NVT-Mesas-src\assets"; Flags: ignoreversion external skipifsourcedoesntexist
; Icone tambem em {app}\assets (o Wizard acha via NVT_TRACKER_ROOT abaixo):
Source: "{#FixedDataDir}\NVT-Mesas-src\assets\nvt.ico"; DestDir: "{app}\assets"; Flags: ignoreversion external skipifsourcedoesntexist

; ---- Primeiros passos (mostrado na pagina final) -------------------------------------
Source: "{#RepoRoot}\install\primeiros_passos.txt"; DestDir: "{app}"; Flags: ignoreversion isreadme

[Icons]
; Menu Iniciar
Name: "{group}\NVT Henrique — Painel"; Filename: "{app}\Henrique.exe"; Parameters: "painel"; WorkingDir: "{app}"; IconFilename: "{app}\assets\nvt.ico"; Comment: "Painel de gestao (grade, desempenho, controle)"
Name: "{group}\NVT Henrique — Agente (Suprema)"; Filename: "{app}\Henrique.exe"; Parameters: "suprema"; WorkingDir: "{app}"; IconFilename: "{app}\assets\nvt.ico"; Comment: "Sobe o agente da Suprema em modo OBSERVACAO (DRY)"
Name: "{group}\Desinstalar NVT Henrique"; Filename: "{uninstallexe}"
; Area de Trabalho (local do usuario; ver caveat OneDrive nas notas)
Name: "{userdesktop}\NVT Henrique — Painel"; Filename: "{app}\Henrique.exe"; Parameters: "painel"; WorkingDir: "{app}"; IconFilename: "{app}\assets\nvt.ico"; Tasks: desktopicon
Name: "{userdesktop}\NVT Henrique — Agente"; Filename: "{app}\Henrique.exe"; Parameters: "suprema"; WorkingDir: "{app}"; IconFilename: "{app}\assets\nvt.ico"; Tasks: desktopicon

[Registry]
; NVT_TRACKER_ROOT -> {app}\assets faz o Wizard achar o nvt.ico sem depender do NvtVoz.
; NAO definimos NVT_STOP_LOSS (nada armado por padrao). Escopo de USUARIO (sem segredos).
Root: HKCU; Subkey: "Environment"; ValueType: string; ValueName: "NVT_TRACKER_ROOT"; ValueData: "{app}\assets"; Flags: preservestringtype uninsdeletevalue

[Run]
Filename: "{app}\Henrique.exe"; Parameters: "painel"; Description: "Abrir o Painel do NVT Henrique agora"; Flags: nowait postinstall skipifsilent

[Code]
// Checagem de pre-requisito que o .exe NAO embute: Tesseract-OCR (anti-sit-out le o botao
// "Estou de volta" por OCR). Frida/OpenCV/Pillow JA vao congelados no .exe (collect-all).
function TesseractInstalado(): Boolean;
begin
  Result := FileExists(ExpandConstant('{commonpf}\Tesseract-OCR\tesseract.exe'))
         or FileExists(ExpandConstant('{commonpf32}\Tesseract-OCR\tesseract.exe'))
         or FileExists(ExpandConstant('{localappdata}\Programs\Tesseract-OCR\tesseract.exe'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if not TesseractInstalado() then
      MsgBox('ATENCAO: Tesseract-OCR nao foi encontrado.' + #13#10 + #13#10 +
             'O Henrique joga e salva as maos sem ele, mas o ANTI-SIT-OUT (clicar ' +
             '"Estou de volta" sozinho) precisa do Tesseract.' + #13#10 + #13#10 +
             'Instale depois de: https://github.com/UB-Mannheim/tesseract/wiki ' +
             '(pasta padrao C:\Program Files\Tesseract-OCR).',
             mbInformation, MB_OK);
  end;
end;
