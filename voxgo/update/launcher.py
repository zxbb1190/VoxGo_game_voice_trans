"""Independent Windows entry point. Its private runtime is updated only by full releases."""
from contextlib import contextmanager
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from voxgo.update.patch_client import file_lock
from voxgo.update.patch_install import launch_updated
from voxgo.update.patches import APP, WORK, load_json, safe_path
from voxgo.runtime.instance import ACTIVATE, signal
from voxgo.update.startup_window import StartupWindow


@contextmanager
def run_handle(locks, exclusive=False):
    # The child inherits this open handle. Windows releases it even on a crash.
    import _winapi
    from ctypes import wintypes
    create_file = ctypes.WinDLL('kernel32', use_last_error=True).CreateFileW
    create_file.argtypes = (wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                            wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE)
    create_file.restype = wintypes.HANDLE
    handle = create_file(str(locks / 'running'), _winapi.GENERIC_READ, 0 if exclusive else 1,
                         None, 3, 0x80, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield handle
    finally:
        _winapi.CloseHandle(handle)


def app_running(locks):
    try:
        with run_handle(locks, exclusive=True):
            return False
    except OSError as exc:
        if exc.winerror == 32:
            return True
        raise


def spawn(root, locks, args, env):
    info = subprocess.STARTUPINFO()
    with run_handle(locks) as handle:
        os.set_handle_inheritable(handle, True)
        info.lpAttributeList = {'handle_list': [handle]}
        return subprocess.Popen([str(root / APP), *args], env=env, startupinfo=info,
                                close_fds=True)


def patch_enabled(root):
    for path in (root / 'user_settings.json', root / 'config.json', root / '_internal/config.json'):
        if path.is_file():
            try:
                settings = load_json(path).get('update', {})
                if 'enabled' in settings:
                    return settings['enabled'] is True
            except (OSError, ValueError, TypeError, AttributeError):
                return False
    return True


def _launch(root, args, progress, started):
    locks = root / '_updater'
    env = os.environ.copy()
    env['PYINSTALLER_RESET_ENVIRONMENT'] = '1'
    env['VOXGO_LAUNCHER_PID'] = str(os.getpid())
    env['VOXGO_STARTED_EVENT'] = started
    env.pop('VOXGO_TRIAL_TOKEN', None)
    env.pop('VOXGO_TRIAL_REVISION', None)
    ctypes.windll.kernel32.SetDllDirectoryW(None)

    def trial(revision):
        token = uuid.uuid4().hex
        ready_path = safe_path(root, WORK + '/ready-' + token)
        child = spawn(root, locks, args, dict(env, VOXGO_TRIAL_TOKEN=token,
                                              VOXGO_TRIAL_REVISION=str(revision)))
        try:
            deadline = time.monotonic() + 90
            while time.monotonic() < deadline:
                if ready_path.exists():
                    return child
                if child.poll() is not None:
                    return None
                time.sleep(.1)
            child.terminate()
            child.wait()
            return None
        finally:
            ready_path.unlink(missing_ok=True)

    with file_lock(locks / 'startup.lock', wait=True, existing=True):
        work = root / WORK
        trial_child = None
        # CLI invocations such as --help do not reach the UI health handshake.
        recover = (work / 'transaction').exists()
        wants_patch = (work / 'pending').exists() and not {'-h', '--help'}.intersection(args)
        running = app_running(locks)
        if running and not {'-h', '--help'}.intersection(args):
            signal(ACTIVATE)
            return None
        if not running and (recover or (wants_patch and patch_enabled(root))):
            trial_child = launch_updated(root, trial, progress)
        if trial_child:
            return trial_child
        progress('start', 0)
        return spawn(root, locks, args, env)


def run(root, args):
    import win32api
    import win32event
    if {'-h', '--help'}.intersection(args):
        return _launch(root, args, lambda *args: None, '').wait()

    # A second click during verification must not queue behind startup.lock.
    guard = win32event.CreateMutex(None, False, r'Local\VoxGo.Launcher')
    duplicate = win32api.GetLastError() == 183
    try:
        if signal(ACTIVATE) or duplicate:
            return 0
        name = 'Local\\VoxGo.Started.' + uuid.uuid4().hex
        started = win32event.CreateEvent(None, True, False, name)
        with StartupWindow(root) as window:
            child = _launch(root, args, window.report, name)
            if child is None:
                return 0
            # Older builds can still start after a rollback without signalling.
            deadline = time.monotonic() + 12
            while child.poll() is None and time.monotonic() < deadline:
                if win32event.WaitForSingleObject(started, 50) == win32event.WAIT_OBJECT_0:
                    break
    finally:
        guard.Close()
    # Preserve the existing lifetime and exit code for CLI/benchmark callers.
    return child.wait() if args else 0


def main():
    try:
        return run(Path(sys.executable).resolve().parent, sys.argv[1:])
    except Exception as exc:
        ctypes.windll.user32.MessageBoxW(None, str(exc), 'VoxGo – 启动失败 / Startup failed', 0x10)
        return 1


if __name__ == '__main__':
    sys.exit(main())

