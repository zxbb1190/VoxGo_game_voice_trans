"""Read the effective scheduler state back from Windows in a disposable process."""
import os
from pathlib import Path
import subprocess
import sys
import textwrap
import unittest


@unittest.skipUnless(os.name == "nt", "requires the Windows scheduler")
class WindowsPriorityTests(unittest.TestCase):
    def test_game_friendly_process_and_thread_priorities_take_effect(self):
        program = textwrap.dedent("""
            import ctypes
            from ctypes import wintypes
            from voxgo.runtime.priority import (
                BELOW_NORMAL_PRIORITY_CLASS, THREAD_PRIORITY_BELOW_NORMAL, THREAD_PRIORITY_LOWEST,
                apply_game_friendly_process_priority, apply_game_friendly_thread_priority,
            )
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel.GetCurrentProcess.restype = kernel.GetCurrentThread.restype = wintypes.HANDLE
            kernel.GetPriorityClass.argtypes = kernel.GetThreadPriority.argtypes = (wintypes.HANDLE,)
            kernel.GetPriorityClass.restype = wintypes.DWORD
            kernel.GetThreadPriority.restype = ctypes.c_int
            assert apply_game_friendly_process_priority()
            assert kernel.GetPriorityClass(kernel.GetCurrentProcess()) == BELOW_NORMAL_PRIORITY_CLASS
            for lowest, expected in ((False, THREAD_PRIORITY_BELOW_NORMAL), (True, THREAD_PRIORITY_LOWEST)):
                assert apply_game_friendly_thread_priority("test-worker", lowest=lowest)
                assert kernel.GetThreadPriority(kernel.GetCurrentThread()) == expected
        """)
        result = subprocess.run([sys.executable, "-B", "-c", program], capture_output=True,
                                cwd=Path(__file__).resolve().parents[1], timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
