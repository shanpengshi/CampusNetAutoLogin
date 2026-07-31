# -*- mode: python ; coding: utf-8 -*-

a = Analysis(
    ['campusnet_autologin.py'],
    pathex=[], binaries=[], datas=[('assets/campusnet.ico', 'assets')], hiddenimports=[], hookspath=[], hooksconfig={},
    runtime_hooks=[], excludes=['playwright', 'pystray', 'PIL', 'numpy'], noarchive=False, optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [], exclude_binaries=True, name='CampusNetAutoLogin',
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True, console=False,
    disable_windowed_traceback=False, icon='assets/campusnet.ico',
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=True, name='CampusNetAutoLogin')
