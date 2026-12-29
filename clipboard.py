"""Read and write the Windows clipboard (text, HTML and RTF) using only ctypes."""
import ctypes
import time
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = wintypes.HANDLE
user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
user32.SetClipboardData.restype = wintypes.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wintypes.UINT]
user32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
user32.RegisterClipboardFormatW.restype = wintypes.UINT
user32.GetClipboardSequenceNumber.restype = wintypes.DWORD
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.argtypes = [wintypes.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]

CF_UNICODETEXT = 13
CF_HDROP = 15
GMEM_MOVEABLE = 0x0002

_register = user32.RegisterClipboardFormatW
CF_HTML = _register("HTML Format")
CF_RTF = _register("Rich Text Format")
CF_OURS = _register("CopyNotes Internal")  # marks what we wrote ourselves

# Password managers set these to ask clipboard tools not to record a copy.
CF_EXCLUDE = _register("ExcludeClipboardContentFromMonitorProcessing")
CF_IGNORE = _register("Clipboard Viewer Ignore")
CF_HISTORY = _register("CanIncludeInClipboardHistory")


@dataclass
class Clip:
    text: str
    html: bytes | None = None
    rtf: bytes | None = None

    @property
    def formatted(self) -> bool:
        return bool(self.html or self.rtf)


class ClipboardBusy(Exception):
    """Another program is holding the clipboard open."""


def sequence() -> int:
    """A number Windows changes every time the clipboard changes."""
    return user32.GetClipboardSequenceNumber()


def _available(fmt: int) -> bool:
    return bool(user32.IsClipboardFormatAvailable(fmt))


def _open(hwnd: int) -> None:
    for _ in range(10):
        if user32.OpenClipboard(hwnd):
            return
        time.sleep(0.01)
    raise ClipboardBusy


def _get(fmt: int) -> bytes | None:
    if not _available(fmt):
        return None
    handle = user32.GetClipboardData(fmt)
    pointer = kernel32.GlobalLock(handle) if handle else None
    if not pointer:
        return None
    try:
        return ctypes.string_at(pointer, kernel32.GlobalSize(handle))
    finally:
        kernel32.GlobalUnlock(handle)


def _put(fmt: int, data: bytes) -> None:
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    pointer = kernel32.GlobalLock(handle) if handle else None
    if not pointer:
        raise MemoryError("Could not allocate clipboard memory")
    ctypes.memmove(pointer, data, len(data))
    kernel32.GlobalUnlock(handle)
    if not user32.SetClipboardData(fmt, handle):
        kernel32.GlobalFree(handle)
        raise ctypes.WinError(ctypes.get_last_error())


def read(hwnd: int) -> Clip | None:
    """Return the copied text, or None if there is nothing we should save."""
    _open(hwnd)
    try:
        if _available(CF_OURS) or _available(CF_HDROP):
            return None
        if _available(CF_EXCLUDE) or _available(CF_IGNORE):
            return None
        history = _get(CF_HISTORY)
        if history is not None and not any(history[:4]):
            return None
        raw = _get(CF_UNICODETEXT)
        if not raw:
            return None
        text = raw[: len(raw) // 2 * 2].decode("utf-16-le", "replace").split("\0", 1)[0]
        if not text.strip():
            return None
        html, rtf = _get(CF_HTML), _get(CF_RTF)
        return Clip(
            text,
            html.rstrip(b"\0") if html else None,
            rtf.rstrip(b"\0") if rtf else None,
        )
    finally:
        user32.CloseClipboard()


def write(hwnd: int, clip: Clip, formatting: bool) -> None:
    """Put a clip on the clipboard, with or without its formatting."""
    _open(hwnd)
    try:
        user32.EmptyClipboard()
        _put(CF_OURS, b"1")
        if formatting and clip.html:
            _put(CF_HTML, clip.html + b"\0")
        if formatting and clip.rtf:
            _put(CF_RTF, clip.rtf + b"\0")
        _put(CF_UNICODETEXT, (clip.text + "\0").encode("utf-16-le", "replace"))
    finally:
        user32.CloseClipboard()


def is_ours() -> bool:
    return _available(CF_OURS)
