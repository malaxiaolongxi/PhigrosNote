# -*- mode: python ; coding: utf-8 -*-
import os

SPEC_DIR = SPECPATH
PAYLOAD_DIR = os.path.join(SPEC_DIR, 'payload_stage')
ICON_PATH = os.path.normpath(os.path.join(SPEC_DIR, '..', 'src', 'icon.ico'))

a = Analysis(
    [os.path.join(SPEC_DIR, 'setup.py')],
    pathex=[SPEC_DIR],
    binaries=[],
    datas=[(PAYLOAD_DIR, 'payload')],
    hiddenimports=['pygame._sdl2', 'pygame._sdl2.video'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['numpy', 'PIL', 'tkinter', 'unittest', 'pydoc', 'doctest', 'test'],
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
    name='PhigrosNote-Setup',
    icon=ICON_PATH,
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
