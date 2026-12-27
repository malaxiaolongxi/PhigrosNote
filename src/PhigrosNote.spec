import glob

# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['D:/PhigrosNote/src/PhigrosNote.py'],
    pathex=[],
    binaries=[],
    datas=(
        [(f, 'Assets') for f in glob.glob('D:/PhigrosNote/Assets/*.png')]
        + [('D:/PhigrosNote/Assets/Audio', 'Assets/Audio'),
           ('D:/PhigrosNote/Assets/FX', 'Assets/FX'),
           ('D:/PhigrosNote/scripts/fonts/Saira-Variable.ttf', 'scripts/fonts')]
    ),
    hiddenimports=['pygame._sdl2', 'pygame._sdl2.video', 'PIL.Image', 'PIL.ImageDraw', 'PIL.ImageFont'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='PhigrosNote',
    icon='D:/PhigrosNote/src/icon.ico',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
