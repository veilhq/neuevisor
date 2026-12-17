"""Put text on the system clipboard through the Win32 API; the sandboxed page cannot reach it itself."""

import sys

MAX_CHARS = 4000
CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002


def _win32_copy(text: str) -> bool:
    import ctypes
    from ctypes import wintypes
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    data = (text + "\0").encode("utf-16-le")
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        return False
    ptr = kernel32.GlobalLock(handle)
    ctypes.memmove(ptr, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.OpenClipboard(None):
        return False
    try:
        user32.EmptyClipboard()
        return bool(user32.SetClipboardData(CF_UNICODETEXT, handle))
    finally:
        user32.CloseClipboard()


def copy_text(text) -> bool:
    """True when the text reached the clipboard; false for non-text, oversize text or a non-Windows host."""
    if not isinstance(text, str) or not text or len(text) > MAX_CHARS or sys.platform != "win32":
        return False
    try:
        return _win32_copy(text)
    except OSError:
        return False
