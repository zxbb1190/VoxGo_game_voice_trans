"""Native progress window using only the launcher's private Windows runtime."""
import ctypes
import threading

from voxgo.update.patches import load_json


_LABELS = {
    "start": ("正在启动 VoxGo…", "Starting VoxGo…", "VoxGo を起動中…", "VoxGo 시작 중…", "Запуск VoxGo…"),
    "verify": ("正在更新 · 校验文件", "Updating · Checking files", "更新中 · ファイルの確認", "업데이트 중 · 파일 확인", "Обновление · Проверка файлов"),
    "prepare": ("正在更新 · 准备文件", "Updating · Preparing files", "更新中 · ファイルの準備", "업데이트 중 · 파일 준비", "Обновление · Подготовка файлов"),
    "apply": ("正在更新 · 安装补丁", "Updating · Installing patch", "更新中 · パッチの適用", "업데이트 중 · 패치 설치", "Обновление · Установка исправления"),
    "trial": ("正在更新 · 启动新版本", "Updating · Starting new version", "更新中 · 新しいバージョンを起動", "업데이트 중 · 새 버전 시작", "Обновление · Запуск новой версии"),
    "restore": ("正在恢复上一版本…", "Restoring previous version…", "以前のバージョンを復元中…", "이전 버전 복원 중…", "Восстановление предыдущей версии…"),
    "done": ("更新完成", "Update complete", "更新完了", "업데이트 완료", "Обновление завершено"),
}


def _language(root):
    try:
        language = load_json(root / "user_settings.json")["app"]["language"]
        return {"zh-CN": 0, "ja-JP": 2, "ko-KR": 3, "ru-RU": 4}.get(language, 1)
    except (OSError, KeyError, ValueError, TypeError):
        primary = ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3ff
        return {4: 0, 17: 2, 18: 3, 25: 4}.get(primary, 1)


class StartupWindow:
    def __init__(self, root):
        self.language = _language(root)
        self.state = ("start", 0)
        self.closed = threading.Event()
        self.thread = threading.Thread(target=self._run, name="startup-window", daemon=True)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.closed.set()
        self.thread.join(timeout=1)

    def report(self, stage, percent):
        self.state = stage, percent

    def _run(self):
        import win32api
        import win32con as wc
        import win32gui as gui

        gui.InitCommonControls()
        left, top, right, bottom = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0)))["Work"]
        x, y = (left + right - 420) // 2, (top + bottom - 138) // 2
        window = gui.CreateWindowEx(wc.WS_EX_APPWINDOW, "STATIC", "VoxGo",
                                    wc.WS_POPUP | wc.WS_CAPTION | wc.WS_BORDER,
                                    x, y, 420, 138, 0, 0, 0, None)
        try:
            style = wc.WS_CHILD | wc.WS_VISIBLE
            label = gui.CreateWindowEx(0, "STATIC", "", style | wc.SS_CENTER | wc.SS_CENTERIMAGE,
                                       10, 8, 394, 48, window, 0, 0, None)
            font = gui.GetStockObject(17)  # DEFAULT_GUI_FONT
            gui.SendMessage(label, wc.WM_SETFONT, font, True)
            bar = gui.CreateWindowEx(0, "msctls_progress32", "", style | 8,  # PBS_MARQUEE
                                     26, 65, 362, 12, window, 0, 0, None)
            previous = None
            while not self.closed.is_set() and gui.IsWindow(window):
                stage, percent = self.state
                if previous != (stage, percent):
                    gui.SetWindowText(label, _LABELS[stage][self.language])
                    if previous is None or previous[0] != stage:
                        marquee = stage == "start"
                        gui.SetWindowLong(bar, wc.GWL_STYLE, style | (8 if marquee else 0))
                        gui.SendMessage(bar, wc.WM_USER + 10, int(marquee), 28)  # PBM_SETMARQUEE
                    if stage != "start":
                        gui.SendMessage(bar, wc.WM_USER + 2, percent, 0)  # PBM_SETPOS
                    if previous is None:
                        gui.ShowWindow(window, wc.SW_SHOWNORMAL)
                    previous = stage, percent
                gui.PumpWaitingMessages()
                self.closed.wait(0.03)
        finally:
            if gui.IsWindow(window):
                gui.DestroyWindow(window)
