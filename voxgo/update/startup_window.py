"""Native progress window using only the launcher's private Windows runtime."""
from contextlib import ExitStack
import ctypes
from pathlib import Path
import sys
import threading
import time

from voxgo.update.patches import load_json


_LABELS = {
    "start": ("正在启动…", "Starting…", "起動中…", "시작 중…", "Запуск…"),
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


def _progress(stage, percent, now):
    """Return the label and the filled portion of the track, in percent."""
    if stage in ("start", "restore"):
        # Unknown duration. Slide a short segment back and forth without implying a percentage.
        left = abs(now % 2 - 1) * 72
        return "", left, left + 28
    value = 100 if stage == "done" else min(99, max(0, percent))
    return f"{value}%", 0, value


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

    def _animate(self, gui, window, draw):
        previous = None
        done_until = 0
        while gui.IsWindow(window):
            gui.PumpWaitingMessages()
            closed = self.closed.is_set()
            stage, percent = self.state
            if closed and stage != "done":
                return
            label = _LABELS[stage][self.language]
            frame = label, *_progress(stage, percent, time.monotonic())
            if frame != previous:
                draw(*frame)
                if previous is None or frame[:2] != previous[:2]:
                    gui.SetWindowText(window, " · ".join(filter(None, ("VoxGo", *frame[:2]))))
                if previous is None:
                    gui.ShowWindow(window, 4)  # SW_SHOWNOACTIVATE
                gui.InvalidateRect(window, None, False)
                gui.UpdateWindow(window)
                previous = frame
                if stage == "done":
                    # Readiness can arrive before the first paint of the completed bar.
                    done_until = time.monotonic() + 0.55
            if closed:
                if time.monotonic() >= done_until:
                    return
                time.sleep(0.02)
            else:
                self.closed.wait(0.02)

    def _run(self):
        import win32api
        import win32con as wc
        import win32gui as gui

        user = ctypes.windll.user32
        if hasattr(user, "SetThreadDpiAwarenessContext"):
            user.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # Per-monitor aware v2
        dpi = user.GetDpiForSystem() if hasattr(user, "GetDpiForSystem") else 96

        def px(size):
            return round(size * dpi / 96)

        width, height = px(432), px(148)
        left, top, right, bottom = win32api.GetMonitorInfo(win32api.MonitorFromPoint((0, 0)))["Work"]
        x, y = (left + right - width) // 2, (top + bottom - height) // 2
        module = win32api.GetModuleHandle(None)
        with ExitStack() as resources:
            # A single buffered surface keeps the label, percentage and bar in the same frame.
            screen = gui.GetDC(0)
            try:
                dc = gui.CreateCompatibleDC(screen)
                resources.callback(gui.DeleteDC, dc)
                bitmap = gui.CreateCompatibleBitmap(screen, width, height)
                resources.callback(gui.DeleteObject, bitmap)
                resources.callback(gui.SelectObject, dc, gui.SelectObject(dc, bitmap))
            finally:
                gui.ReleaseDC(0, screen)

            def paint(hwnd, message, wparam, lparam):
                target, ps = gui.BeginPaint(hwnd)
                try:
                    gui.BitBlt(target, 0, 0, width, height, dc, 0, 0, wc.SRCCOPY)
                finally:
                    gui.EndPaint(hwnd, ps)
                return 0

            cls = gui.WNDCLASS()
            cls.hInstance = module
            cls.lpszClassName = "VoxGoStartup"
            cls.hCursor = gui.LoadCursor(0, wc.IDC_ARROW)
            cls.lpfnWndProc = {wc.WM_PAINT: paint}
            if getattr(sys, "frozen", False):
                icon = gui.LoadImage(module, 1, wc.IMAGE_ICON, px(40), px(40), wc.LR_SHARED)
            else:
                path = Path(__file__).resolve().parents[2] / "assets/voxgo.ico"
                icon = gui.LoadImage(0, str(path), wc.IMAGE_ICON, px(40), px(40), wc.LR_LOADFROMFILE)
                resources.callback(gui.DestroyIcon, icon)
            cls.hIcon = icon
            atom = gui.RegisterClass(cls)
            resources.callback(gui.UnregisterClass, cls.lpszClassName, module)
            window = gui.CreateWindowEx(wc.WS_EX_APPWINDOW, atom, "VoxGo", wc.WS_POPUP,
                                        x, y, width, height, 0, 0, module, None)
            resources.callback(lambda: gui.IsWindow(window) and gui.DestroyWindow(window))
            outline = gui.CreateRoundRectRgn(0, 0, width + 1, height + 1, px(22), px(22))
            gui.SetWindowRgn(window, outline, False)

            def font(face, size, weight):
                spec = gui.LOGFONT()
                spec.lfFaceName, spec.lfHeight, spec.lfWeight = face, -px(size), weight
                spec.lfQuality = wc.CLEARTYPE_QUALITY
                handle = gui.CreateFontIndirect(spec)
                resources.callback(gui.DeleteObject, handle)
                return handle

            brand = font("Segoe UI", 23, 600)
            number = font("Segoe UI", 19, 600)
            body = font(("Microsoft YaHei UI", "Segoe UI", "Yu Gothic UI", "Malgun Gothic",
                         "Segoe UI")[self.language], 16, 400)
            gui.SetBkMode(dc, wc.TRANSPARENT)
            rgb = win32api.RGB
            green, background = rgb(0, 255, 0), rgb(32, 36, 42)

            def rounded(bounds, diameter, color):
                l, t, r, b = bounds
                region = gui.CreateRoundRectRgn(l, t, r + 1, b + 1, diameter, diameter)
                brush = gui.CreateSolidBrush(color)
                try:
                    gui.FillRgn(dc, region, brush)
                finally:
                    gui.DeleteObject(brush)
                    gui.DeleteObject(region)

            def text(value, face, color, rect, align=wc.DT_LEFT):
                old = gui.SelectObject(dc, face)
                try:
                    gui.SetTextColor(dc, color)
                    flags = wc.DT_VCENTER | wc.DT_SINGLELINE | wc.DT_NOPREFIX | wc.DT_END_ELLIPSIS
                    gui.DrawText(dc, value, -1, tuple(map(px, rect)), flags | align)
                finally:
                    gui.SelectObject(dc, old)

            # Keep the brand and border fixed. Only the lower two rows change.
            rounded((0, 0, width, height), px(22), green)
            rounded((1, 1, width - 1, height - 1), px(22) - 2, background)
            clip = gui.CreateRoundRectRgn(px(24), px(18), px(64) + 1, px(58) + 1, px(20), px(20))
            select_clip = ctypes.windll.gdi32.SelectClipRgn
            select_clip.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
            try:
                select_clip(int(dc), int(clip))
                gui.DrawIconEx(dc, px(24), px(18), icon, px(40), px(40), 0, 0, wc.DI_NORMAL)
            finally:
                select_clip(int(dc), None)
                gui.DeleteObject(clip)
            text("VoxGo", brand, rgb(244, 247, 251), (75, 16, 260, 58))
            for i, h in enumerate((4, 9, 16, 8, 24, 14, 6, 18, 10, 5)):
                x = px(351 + i * 6)
                rounded((x, px(38 - h / 2), x + px(3), px(38 + h / 2)), px(3), green)
            brush = gui.CreateSolidBrush(background)
            resources.callback(gui.DeleteObject, brush)

            def draw(label, value, start, end):
                gui.FillRect(dc, (px(16), px(64), px(416), px(130)), brush)
                text(label, body, rgb(183, 196, 216), (24, 73, 340 if value else 408, 101))
                if value:
                    text(value, number, green, (344, 73, 408, 101), wc.DT_RIGHT)
                l, r, t, b = px(24), px(408), px(113), px(120)
                rounded((l, t, r, b), b - t, rgb(61, 70, 81))
                if end > start:
                    rounded((l + round((r - l) * start / 100), t,
                             l + round((r - l) * end / 100), b), b - t, green)

            self._animate(gui, window, draw)
