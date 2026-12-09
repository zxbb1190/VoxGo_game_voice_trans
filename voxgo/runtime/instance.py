"""One interactive VoxGo per Windows session, including older portable launchers."""
import ctypes
from ctypes import wintypes
import os


ACTIVATE = r"Local\VoxGo.Desktop.Activate"
_handle = None


def signal(name):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenEventW.restype = wintypes.HANDLE
    handle = kernel.OpenEventW(0x0002, False, name)  # EVENT_MODIFY_STATE
    if not handle:
        return False
    try:
        return bool(kernel.SetEvent(wintypes.HANDLE(handle)))
    finally:
        kernel.CloseHandle(wintypes.HANDLE(handle))


def claim_desktop():
    """Creation and duplicate detection are atomic. Windows frees the handle on exit."""
    global _handle
    if os.name != "nt" or _handle is not None:
        return True
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateEventW.restype = wintypes.HANDLE
    handle = kernel.CreateEventW(None, False, False, ACTIVATE)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        kernel.SetEvent(wintypes.HANDLE(handle))
        kernel.CloseHandle(wintypes.HANDLE(handle))
        return False
    _handle = handle
    return True


def watch_activation(app, restore):
    if _handle is None:
        return
    from PyQt5.QtCore import QWinEventNotifier
    notifier = QWinEventNotifier(_handle, app)
    notifier.activated.connect(restore)
    app.voxgo_activation = notifier
    started = os.environ.pop("VOXGO_STARTED_EVENT", "")
    if started:
        signal(started)
