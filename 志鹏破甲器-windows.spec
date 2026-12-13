# -*- mode: python ; coding: utf-8 -*-
# 志鹏破甲器 · Windows 打包配置
#
# 同一份脚本编出两个 exe：
#   志鹏破甲器.exe      图形界面（无控制台窗口）
#   志鹏破甲器-cli.exe  命令行（--status / --inject / --restore / 自检）
#
# 用法（Windows）：
#   python -m PyInstaller --noconfirm --clean 志鹏破甲器-windows.spec

APP_NAME = '志鹏破甲器'

a = Analysis(
    ['src/main.py'],
    pathex=['src'],
    binaries=[],
    datas=[
        ('src/payloads', 'payloads'),
        ('src/assets', 'assets'),
        ('src/clients.json', '.'),
        ('src/library_seed.json', '.'),
    ],
    hiddenimports=[
        'pojia_engine', 'pojia_ui', 'pojia_workbench', 'pojia_workspace',
        'pojia_library', 'workbench_test', 'wbp', 'uitest', 'tkpump',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

gui = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/icon.ico'],
)

cli = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name=APP_NAME + '-cli',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['assets/icon.ico'],
)

coll = COLLECT(
    gui,
    cli,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name=APP_NAME,
)
