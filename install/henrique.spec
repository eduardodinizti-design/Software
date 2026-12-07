# -*- mode: python ; coding: utf-8 -*-
# henrique.spec — congela o NVT Henrique (Suprema + PPPoker) num app WINDOWED (sem console).
#
# Entry: nvtbot_main.py  (despachante: `Henrique.exe <sub>` -> iniciar_suprema / painel / ...).
# Saida: dist/Henrique/Henrique.exe + dist/Henrique/_internal/  (layout onedir do PyInstaller 6).
#
# PORTABILIDADE: o .exe NAO embute as ranges (nvt-ranges-*.json, ~52 MB) — quem as coloca no
# lugar e o INSTALADOR (henrique_setup.iss): tanto em `C:\Meus Projetos\Aplicativos\` (caminho
# FIXO que assistir_suprema.py espera) quanto em {app}\ (p/ o app_paths.find_data() dos modulos
# PPPoker). Ver INSTALADOR_NOTAS.md (mapa de caminhos absolutos).
#
# Build:  python -m PyInstaller --noconfirm --clean install\henrique.spec   (CWD = raiz do repo)

import os
from PyInstaller.utils.hooks import collect_all

HERE = os.path.abspath(os.getcwd())


def _first(paths):
    for p in paths:
        if p and os.path.exists(p):
            return p
    return None


# ICONE do app/atalhos (nvt.ico). Fonte de dev conhecida; cai p/ None se ausente (build segue).
ICON = _first([
    os.path.join(HERE, 'assets', 'nvt.ico'),
    r'C:\Meus Projetos\Aplicativos\NVT-Mesas-src\assets\nvt.ico',
])

# ---- DADOS a embutir (NAO inclui as ranges pesadas; o instalador as posiciona) -------------
datas = []
# Scripts Frida (il2cpp) do caminho PPPoker — emitir_seats / capturar_maos usam .js ao lado.
_jsdir = os.path.join(HERE, 'research', 'ppp_il2cpp')
if os.path.isdir(_jsdir):
    for _fn in os.listdir(_jsdir):
        if _fn.endswith('.js'):
            datas.append((os.path.join(_jsdir, _fn), os.path.join('research', 'ppp_il2cpp')))
# UI do cockpit + exemplo de grade (consumidos por find_data/relativo a base_dir).
for _rel in ('painel_cockpit.html', 'grade_do_dia.example.json'):
    _p = os.path.join(HERE, _rel)
    if os.path.exists(_p):
        datas.append((_p, '.'))
# Icone tambem embutido (p/ a janela do Wizard/painel achar via base_dir se preciso).
if ICON:
    datas.append((ICON, 'assets'))

binaries = []
hiddenimports = [
    # alvos do despachante nvtbot_main + cadeia de decisao da Suprema
    'iniciar_multi', 'iniciar_suprema', 'iniciar_bot', 'operar_mesa', 'painel',
    'suprema_agente', 'assistir_suprema', 'suprema_state', 'suprema_act',
    'suprema_net', 'suprema_hand_builder', 'protobuf_state',
    'preflop_advisor', 'postflop_advisor', 'session_summary', 'app_paths',
    # alvos PPPoker (research/ppp_il2cpp esta no pathex)
    'emitir_seats', 'capturar_maos', 'alerta_ft',
    # win32 + OCR
    'win32api', 'win32gui', 'win32con', 'win32process', 'win32ui',
    'pytesseract',
]

# bibliotecas nativas com dados/plugins que o PyInstaller nao pega sozinho
for _pkg in ('frida', 'cv2', 'tesserocr'):
    try:
        _d, _b, _h = collect_all(_pkg)
        datas += _d
        binaries += _b
        hiddenimports += _h
    except Exception:
        pass


a = Analysis(
    [os.path.join(HERE, 'nvtbot_main.py')],
    pathex=[HERE, os.path.join(HERE, 'research', 'ppp_il2cpp')],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[os.path.join(HERE, 'rthook_noconsole.py')],   # WINDOWED: stdout/stderr -> sink seguro
    excludes=['matplotlib', 'pytest', 'IPython'],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Henrique',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,          # WINDOWED: ZERO janela de CMD (LEI instalacao profissional)
    disable_windowed_traceback=False,
    icon=ICON,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name='Henrique',
)
