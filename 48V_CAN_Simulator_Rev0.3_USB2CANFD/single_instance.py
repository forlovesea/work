"""Per-program, per-session OS lock; released automatically on process exit."""
import os
import sys
import tempfile
from contextlib import contextmanager

@contextmanager
def instance_lock(role):
    if role not in ('rectifier', 'battery'):
        raise ValueError('Unknown application role')
    if sys.platform == 'win32':
        import ctypes
        from ctypes import wintypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        create = kernel.CreateMutexW
        create.argtypes = (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)
        create.restype = wintypes.HANDLE
        close = kernel.CloseHandle
        close.argtypes = (wintypes.HANDLE,)
        close.restype = wintypes.BOOL
        ctypes.set_last_error(0)
        handle = create(None, False, 'Local\\48V_CAN_Simulator_' + role)
        error = ctypes.get_last_error()
        if not handle:
            raise ctypes.WinError(error)
        try:
            yield error != 183  # ERROR_ALREADY_EXISTS
        finally:
            close(handle)
    else:
        import fcntl
        path = os.path.join(tempfile.gettempdir(), f'48v_can_{os.getuid()}_{role}.lock')
        fd = os.open(path, os.O_CREAT | os.O_RDWR | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                yield False
            else:
                yield True
        finally:
            os.close(fd)
        # Keep the lock file: unlinking it could allow a second inode to be locked.

def run_single(role, app):
    import tkinter as tk
    from tkinter import messagebox
    title = {'rectifier': '정류기', 'battery': '배터리'}[role]
    from contextlib import ExitStack
    with ExitStack() as stack:
        try:
            acquired = stack.enter_context(instance_lock(role))
        except OSError as exc:
            acquired = False
            message = f'중복 실행 방지 확인 실패: {exc}\n안전을 위해 실행을 중단합니다.'
        else:
            message = f'{title} 프로그램이 이미 실행 중입니다.\n기존 프로그램을 사용해 주세요.'
        root = tk.Tk()
        if not acquired:
            root.withdraw()
            try:
                messagebox.showwarning('프로그램 실행 제한', message, parent=root)
            finally:
                root.destroy()
            return
        app(root).run()
