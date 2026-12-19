"""Windows clipboard privacy flags, plus session / suspend notifications."""
import ctypes
import sys
from ctypes import wintypes


def private_clipboard(text, owner):
    if sys.platform != "win32":
        return False
    user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
    user.OpenClipboard.argtypes = [wintypes.HWND]
    user.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user.SetClipboardData.restype = wintypes.HANDLE
    user.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    kernel.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalLock.restype = ctypes.c_void_p
    kernel.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel.GlobalFree.argtypes = [wintypes.HGLOBAL]
    if not user.OpenClipboard(wintypes.HWND(owner)):
        raise OSError("Буфер обмена занят другой программой. Попробуйте ещё раз.")
    try:
        if not user.EmptyClipboard():
            raise OSError("Не удалось очистить буфер обмена.")
        items = [(13, (text + "\0").encode("utf-16-le"))]
        for name in ("CanIncludeInClipboardHistory", "CanUploadToCloudClipboard"):
            items.append((user.RegisterClipboardFormatW(name), b"\x00" * 4))
        for kind, data in items:
            handle = kernel.GlobalAlloc(0x0002, len(data))
            if not handle:
                raise OSError("Не удалось выделить память для буфера обмена.")
            ptr = kernel.GlobalLock(handle)
            if not ptr:
                kernel.GlobalFree(handle)
                raise OSError("Не удалось записать в буфер обмена.")
            ctypes.memmove(ptr, data, len(data))
            kernel.GlobalUnlock(handle)
            if not user.SetClipboardData(kind, handle):
                kernel.GlobalFree(handle)
                user.EmptyClipboard()
                raise OSError("Не удалось установить защищённый буфер обмена.")
        return True
    finally:
        user.CloseClipboard()


def clipboard_sequence():
    return ctypes.windll.user32.GetClipboardSequenceNumber() if sys.platform == "win32" else 0


def register_session_notifications(hwnd):
    if sys.platform == "win32":
        ctypes.windll.wtsapi32.WTSRegisterSessionNotification(wintypes.HWND(hwnd), 0)


def unregister_session_notifications(hwnd):
    if sys.platform == "win32":
        ctypes.windll.wtsapi32.WTSUnRegisterSessionNotification(wintypes.HWND(hwnd))
