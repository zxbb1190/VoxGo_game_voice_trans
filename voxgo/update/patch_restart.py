"""Hand a staged patch to the existing signed-update launcher after the app exits."""
import os
from pathlib import Path
import subprocess
import tempfile
import time

from voxgo.update.patch_client import _patch_root, patch_enabled, pending_version
from voxgo.update.patches import safe_path


# Starting the launcher while the running lock is held would only activate the
# existing window. Acquire the exact process handle before acknowledging readiness.
_RESTART = r"""
$ErrorActionPreference = 'Stop'
$app = [Diagnostics.Process]::GetProcessById([int]$env:VOXGO_EXIT_PID)
$null = $app.Handle
$start = [Diagnostics.ProcessStartInfo]::new()
$start.FileName = $env:VOXGO_RESTART_EXE
$start.WorkingDirectory = [IO.Path]::GetDirectoryName($start.FileName)
$start.UseShellExecute = $false
[IO.File]::WriteAllText($env:VOXGO_RESTART_READY, 'ready')
if ($app.WaitForExit(120000)) {
    [Diagnostics.Process]::Start($start) | Out-Null
}
"""


def _wait_and_restart(launcher, pid):
    shell = Path(os.environ.get('SystemRoot', r'C:\Windows')) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
    with tempfile.TemporaryDirectory(prefix='voxgo-restart-') as temp:
        ready = Path(temp) / 'ready'
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1', VOXGO_EXIT_PID=str(pid),
                   VOXGO_RESTART_EXE=str(launcher), VOXGO_RESTART_READY=str(ready))
        helper = subprocess.Popen(
            [str(shell), '-NoProfile', '-NonInteractive', '-Command', _RESTART],
            cwd=launcher.parent, env=env, close_fds=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        deadline = time.monotonic() + 10
        while helper.poll() is None:
            if ready.is_file() and ready.stat().st_size:
                return helper
            if time.monotonic() >= deadline:
                helper.kill()
                helper.wait()
                break
            time.sleep(.05)
        raise RuntimeError('VoxGo restart helper failed to start')


def launch_patch_restart(expected_version):
    root = _patch_root()
    if root is None or not patch_enabled(root):
        raise RuntimeError('Enable automatic updates to install this patch')
    launcher = safe_path(root, 'VoxGo.exe')
    if not launcher.is_file() or pending_version(root) != expected_version:
        raise RuntimeError('Update no longer available')
    return _wait_and_restart(launcher, os.getpid())
