# -*- mode: python ; coding: utf-8 -*-
a = Analysis(['entry.py'], pathex=['.'], binaries=[], datas=[], hiddenimports=['toml','colorama'], hookspath=[], hooksconfig={}, runtime_hooks=[], excludes=[], noarchive=False)
pyz = PYZ(a.pure)
gui = EXE(pyz, a.scripts, [], exclude_binaries=True, name='Montagez', debug=False, strip=False, upx=False, console=False)
worker = EXE(pyz, a.scripts, [], exclude_binaries=True, name='MontagezWorker', debug=False, strip=False, upx=False, console=True)
coll = COLLECT(gui, worker, a.binaries, a.datas, strip=False, upx=False, name='Montagez')
