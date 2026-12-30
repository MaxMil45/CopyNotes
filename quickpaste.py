"""Windows global shortcut, monitor positioning and guarded paste delivery."""
import ctypes as c
import threading
import tkinter as tk
from ctypes import wintypes as w
from queue import SimpleQueue

user = c.WinDLL("user32", use_last_error=True)
user.GetForegroundWindow.restype = w.HWND
user.SetForegroundWindow.argtypes = [w.HWND]
user.GetAncestor.argtypes = [w.HWND, w.UINT]
user.GetAncestor.restype = w.HWND
user.RegisterHotKey.argtypes = [w.HWND, c.c_int, w.UINT, w.UINT]
user.UnregisterHotKey.argtypes = [w.HWND, c.c_int]
user.MonitorFromPoint.argtypes = [w.POINT, w.DWORD]
user.MonitorFromPoint.restype = w.HANDLE
user.GetMonitorInfoW.argtypes = [w.HANDLE, c.c_void_p]
user.GetAsyncKeyState.restype = c.c_short

user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD, c.c_int, c.c_int,
                                 c.c_int, c.c_int, w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
user.CreateWindowExW.restype = w.HWND
user.DestroyWindow.argtypes = [w.HWND]
user.AddClipboardFormatListener.argtypes = [w.HWND]
user.RemoveClipboardFormatListener.argtypes = [w.HWND]
user.PostMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
user.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, w.WPARAM, w.LPARAM]
user.GetMessageW.argtypes = [c.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
user.DispatchMessageW.argtypes = [c.POINTER(w.MSG)]
user.DispatchMessageW.restype = c.c_ssize_t

HOTKEY = 0x434e
WM_CLOSE, WM_QUIT, WM_HOTKEY, WM_CLIPBOARDUPDATE = 0x10, 0x12, 0x312, 0x31D
WM_SET_HOTKEY = 0x8001  # our own message: turn the shortcut on or off


def handle(window):
    return user.GetAncestor(window.winfo_id(), 2)  # GA_ROOT


class Listener:
    """Sleeps until Windows reports a copy or the shortcut, so idle use is zero.

    A thread blocks in GetMessage. It wakes Tk by posting WM_CLOSE to a hidden
    window, whose close handler reads the queue. Posting never blocks, so the two
    threads cannot deadlock, and no timer is needed on either side.
    """

    def __init__(self, root, on_copy, on_hotkey):
        self.on_copy, self.on_hotkey = on_copy, on_hotkey
        self.events = SimpleQueue()
        self.enabled = False   # is the shortcut registered?
        self.watching = False  # is Windows sending clipboard updates?
        self.wake = tk.Toplevel(root)
        self.wake.title("CopyNotes event receiver")
        self.wake.withdraw()
        self.wake.protocol("WM_DELETE_WINDOW", self.dispatch)
        self.wake.update_idletasks()
        self.wake_hwnd = int(self.wake.wm_frame(), 16)
        self.reply = threading.Event()
        self.thread = threading.Thread(target=self.listen, daemon=True)
        self.thread.start()
        self.reply.wait()

    def listen(self):
        # HWND_MESSAGE (-3): an invisible window that only receives messages.
        hwnd = user.CreateWindowExW(0, "STATIC", None, 0, 0, 0, 0, 0, -3, None, None, None)
        self.watching = bool(hwnd and user.AddClipboardFormatListener(hwnd))
        msg = w.MSG()
        user.PeekMessageW(c.byref(msg), None, 0, 0, 0)  # creates the thread's queue
        self.reply.set()
        while user.GetMessageW(c.byref(msg), None, 0, 0) > 0:
            if msg.message == WM_CLIPBOARDUPDATE:
                self.send(None)
            elif msg.message == WM_HOTKEY:
                self.send(user.GetForegroundWindow() or 0)
            elif msg.message == WM_SET_HOTKEY:
                if msg.wParam and not self.enabled:
                    # MOD_NOREPEAT | MOD_CONTROL | MOD_SHIFT
                    self.enabled = bool(user.RegisterHotKey(None, HOTKEY, 0x4006, ord("V")))
                elif self.enabled and not msg.wParam:
                    if user.UnregisterHotKey(None, HOTKEY):
                        self.enabled = False
                self.reply.set()
            else:
                user.DispatchMessageW(c.byref(msg))
        if self.enabled:
            user.UnregisterHotKey(None, HOTKEY)
            self.enabled = False
        user.RemoveClipboardFormatListener(hwnd)
        user.DestroyWindow(hwnd)

    def send(self, event):
        self.events.put(event)
        user.PostMessageW(self.wake_hwnd, WM_CLOSE, 0, 0)

    def dispatch(self):
        while not self.events.empty():
            event = self.events.get()
            if event is None:
                self.on_copy()
            else:
                self.on_hotkey(event)

    def enable(self, enabled):
        self.reply.clear()
        user.PostThreadMessageW(self.thread.native_id, WM_SET_HOTKEY, int(enabled), 0)
        self.reply.wait(2)
        return self.enabled

    def close(self):
        user.PostThreadMessageW(self.thread.native_id, WM_QUIT, 0, 0)
        self.thread.join(timeout=1)


class Monitor(c.Structure):
    _fields_ = [("size", w.DWORD), ("bounds", w.RECT), ("work", w.RECT), ("flags", w.DWORD)]


def position(win):
    point = w.POINT()
    user.GetCursorPos(c.byref(point))
    info = Monitor(c.sizeof(Monitor))
    if user.GetMonitorInfoW(user.MonitorFromPoint(point, 2), c.byref(info)):
        r = info.work
        x = max(r.left, min(point.x + 12, r.right - win.winfo_reqwidth()))
        y = max(r.top, min(point.y + 12, r.bottom - win.winfo_reqheight()))
        win.geometry(f"+{x}+{y}")


class Key(c.Structure):
    _fields_ = [("vk", w.WORD), ("scan", w.WORD), ("flags", w.DWORD),
                ("time", w.DWORD), ("extra", c.c_size_t)]


class Payload(c.Union):
    # INPUT's largest union member is MOUSEINPUT.
    _fields_ = [("key", Key), ("mouse", c.c_byte * (32 if c.sizeof(c.c_void_p) == 8 else 24))]


class Input(c.Structure):
    _fields_ = [("kind", w.DWORD), ("data", Payload)]


def modifiers_down():
    return any(user.GetAsyncKeyState(k) & 0x8000 for k in (16, 17, 18, 91, 92, 86, 13))


def paste(target):
    events = (Input * 4)(*(Input(1, Payload(key=Key(key, 0, flag)))
                           for key, flag in [(17, 0), (86, 0), (86, 2), (17, 2)]))
    if not target or user.GetForegroundWindow() != target:
        return False
    return user.SendInput(4, events, c.sizeof(Input)) == 4
