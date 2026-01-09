# -*- mode: python ; coding: utf-8 -*-


a = Analysis(
    ['keyboard_monitor_multi.py'],
    pathex=[],
    binaries=[],
    datas=[('multi_keyboard_config.json', '.'), ('hotkey_helper_safe.py', '.')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Shortcut',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

# Helper (console) executable for hotkey capturing
a_helper = Analysis(
    ['hotkey_helper_safe.py'],
    pathex=[],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=2,
)
pyz_helper = PYZ(a_helper.pure)
exe_helper = EXE(
    pyz_helper,
    a_helper.scripts,
    [],
    exclude_binaries=True,
    name='hotkey_helper_safe',
    debug=False,
    bootloader_ignore_signals=False,
    strip=True,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
coll = COLLECT(
    exe,
    exe_helper,
    a.binaries,
    a.datas,
    a_helper.binaries,
    a_helper.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='Shortcut',
)
app = BUNDLE(
    coll,
    name='Shortcut.app',
    icon=None,
    bundle_identifier='com.shortcut.app',
)
