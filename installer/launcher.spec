# Independent PYZ and DLL directory let the launcher recover a broken app runtime.
from pathlib import Path
root = Path(SPECPATH).parent
# Shared helpers use Qt and the model downloader only inside the child.
a = Analysis([str(root / 'voxgo/update/launcher.py')], pathex=[str(root)],
             excludes=['PyQt5', 'huggingface_hub'])
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='VoxGo',
          contents_directory='_updater', console=False, upx=False,
          icon=str(root / 'assets/voxgo.ico'))
coll = COLLECT(exe, a.binaries, a.datas, upx=False, name='VoxGoLauncher')
# Windows file sharing serializes launches across user sessions, including read-only installs.
for marker in ('startup.lock', 'running'):
    (Path(DISTPATH) / 'VoxGoLauncher' / '_updater' / marker).touch()

