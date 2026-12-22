#!/usr/bin/env python3
"""
AGY TechDict - Antigravity-Only Right-Docked Drawer & Selection Bridge.
Strictly scoped to Antigravity windows (never triggers or lingers in other apps).
"""

import argparse
import ctypes
from ctypes import wintypes
import json
import math
import os
import queue
import re
import threading
import time
import tkinter as tk
import urllib.parse
import urllib.request
import webbrowser

try:
    import winreg
except Exception:
    winreg = None

try:
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32
winmm = ctypes.windll.winmm
try:
    dwmapi = ctypes.windll.dwmapi
except Exception:
    dwmapi = None

CF_UNICODETEXT = 13
GMEM_MOVEABLE = 0x0002
WM_HOTKEY = 0x0312
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WH_MOUSE_LL = 14
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
KEYEVENTF_KEYUP = 0x0002
VK_CONTROL = 0x11
VK_MENU = 0x12
VK_SHIFT = 0x10
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_B = 0x42
VK_C = 0x43
VK_F9 = 0x78
SYNCHRONIZE = 0x00100000
PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
WAIT_OBJECT_0 = 0x00000000
DWMWA_EXTENDED_FRAME_BOUNDS = 9

user32.GetClipboardSequenceNumber.restype = ctypes.c_uint
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetForegroundWindow.argtypes = [wintypes.HWND]
user32.SetForegroundWindow.restype = wintypes.BOOL
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowRect.restype = wintypes.BOOL
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
user32.GetWindowThreadProcessId.restype = wintypes.DWORD
try:
    user32.GetDpiForWindow.argtypes = [wintypes.HWND]
    user32.GetDpiForWindow.restype = wintypes.UINT
except Exception:
    pass
user32.OpenClipboard.argtypes = [wintypes.HWND]
user32.OpenClipboard.restype = wintypes.BOOL
user32.EmptyClipboard.restype = wintypes.BOOL
user32.GetClipboardData.argtypes = [wintypes.UINT]
user32.GetClipboardData.restype = ctypes.c_void_p
user32.SetClipboardData.argtypes = [wintypes.UINT, ctypes.c_void_p]
user32.SetClipboardData.restype = ctypes.c_void_p
user32.CloseClipboard.restype = wintypes.BOOL
kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = ctypes.c_void_p
kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
kernel32.GlobalUnlock.restype = wintypes.BOOL
kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
kernel32.OpenProcess.restype = wintypes.HANDLE
kernel32.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
kernel32.WaitForSingleObject.restype = wintypes.DWORD
kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
kernel32.QueryFullProcessImageNameW.argtypes = [
    wintypes.HANDLE,
    wintypes.DWORD,
    wintypes.LPWSTR,
    ctypes.POINTER(wintypes.DWORD),
]
kernel32.QueryFullProcessImageNameW.restype = wintypes.BOOL
user32.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT]
user32.RegisterHotKey.restype = wintypes.BOOL
user32.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
user32.GetMessageW.restype = wintypes.BOOL
winmm.mciSendStringW.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.UINT, wintypes.HWND]
winmm.mciSendStringW.restype = wintypes.UINT

if dwmapi is not None:
    dwmapi.DwmGetWindowAttribute.argtypes = [
        wintypes.HWND,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
    ]
    dwmapi.DwmGetWindowAttribute.restype = ctypes.c_long


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [
        ("pt", wintypes.POINT),
        ("mouseData", wintypes.DWORD),
        ("flags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.c_size_t),
    ]


HOOKPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wintypes.HINSTANCE, wintypes.DWORD]
user32.SetWindowsHookExW.restype = ctypes.c_void_p
user32.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user32.CallNextHookEx.restype = ctypes.c_ssize_t
user32.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]


def detect_windows_theme() -> str:
    if winreg is None:
        return "light"
    try:
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        winreg.CloseKey(key)
        return "light" if int(val) == 1 else "dark"
    except Exception:
        return "light"


def is_key_down(vk: int) -> bool:
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def wait_modifiers_released(timeout_s: float = 0.16):
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if not (is_key_down(VK_MENU) or is_key_down(VK_CONTROL) or is_key_down(VK_SHIFT)):
            break
        time.sleep(0.008)


def get_window_scale(hwnd) -> float:
    """Return Windows DPI scaling factor (e.g. 1.0 for 96dpi, 1.5 for 144dpi, 2.0 for 192dpi)."""
    if hwnd:
        try:
            dpi = int(user32.GetDpiForWindow(hwnd))
            if 72 <= dpi <= 384:
                return dpi / 96.0
        except Exception:
            pass
    return 1.0


def get_window_bounds(hwnd):
    """Return exact visible (left, top, right, bottom, scale) of hwnd without Windows invisible shadow."""
    if not hwnd:
        return None
    scale = get_window_scale(hwnd)
    rect = wintypes.RECT()
    if dwmapi is not None:
        hr = dwmapi.DwmGetWindowAttribute(
            hwnd, DWMWA_EXTENDED_FRAME_BOUNDS, ctypes.byref(rect), ctypes.sizeof(rect)
        )
        if hr == 0 and rect.right > rect.left + 100 and rect.bottom > rect.top + 100:
            return (rect.left, rect.top, rect.right, rect.bottom, scale)
    if user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        if rect.right > rect.left + 100 and rect.bottom > rect.top + 100:
            return (rect.left, rect.top, rect.right, rect.bottom, scale)
    return None


def get_hwnd_pid(hwnd) -> int:
    if not hwnd:
        return 0
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def get_process_name_for_hwnd(hwnd) -> str:
    pid_val = get_hwnd_pid(hwnd)
    if not pid_val:
        return ""
    h = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid_val)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if kernel32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return os.path.basename(buf.value).lower()
    finally:
        kernel32.CloseHandle(h)
    return ""


def is_antigravity_hwnd(hwnd) -> bool:
    """Strictly check whether hwnd belongs to Antigravity.exe."""
    return "antigravity" in get_process_name_for_hwnd(hwnd)


def is_own_hwnd(hwnd) -> bool:
    """Check whether hwnd belongs to this helper process (drawer or pill)."""
    return bool(hwnd) and get_hwnd_pid(hwnd) == os.getpid()


def send_ctrl_shift_b(target_hwnd=None):
    if target_hwnd:
        try:
            user32.SetForegroundWindow(target_hwnd)
            time.sleep(0.04)
        except Exception:
            pass
    wait_modifiers_released(0.28)
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.02)
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_SHIFT, 0, 0, 0)
    user32.keybd_event(VK_B, 0, 0, 0)
    time.sleep(0.022)
    user32.keybd_event(VK_B, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def is_parent_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    h = kernel32.OpenProcess(SYNCHRONIZE, False, pid)
    if not h:
        return False
    try:
        return kernel32.WaitForSingleObject(h, 0) != WAIT_OBJECT_0
    finally:
        kernel32.CloseHandle(h)


def get_clipboard_text():
    for _ in range(4):
        if user32.OpenClipboard(None):
            try:
                h = user32.GetClipboardData(CF_UNICODETEXT)
                if not h:
                    return None
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    return None
                try:
                    return ctypes.wstring_at(ptr)
                finally:
                    kernel32.GlobalUnlock(h)
            finally:
                user32.CloseClipboard()
        time.sleep(0.015)
    return None


def set_clipboard_text(text: str):
    if text is None:
        return
    data = text.encode("utf-16-le") + b"\x00\x00"
    for _ in range(4):
        if user32.OpenClipboard(None):
            try:
                user32.EmptyClipboard()
                h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
                if not h:
                    return
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    return
                try:
                    ctypes.memmove(ptr, data, len(data))
                finally:
                    kernel32.GlobalUnlock(h)
                user32.SetClipboardData(CF_UNICODETEXT, h)
                return
            finally:
                user32.CloseClipboard()
        time.sleep(0.015)


def send_ctrl_c():
    wait_modifiers_released(0.16)
    user32.keybd_event(VK_MENU, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_SHIFT, 0, KEYEVENTF_KEYUP, 0)
    time.sleep(0.008)
    user32.keybd_event(VK_CONTROL, 0, 0, 0)
    user32.keybd_event(VK_C, 0, 0, 0)
    time.sleep(0.010)
    user32.keybd_event(VK_C, 0, KEYEVENTF_KEYUP, 0)
    user32.keybd_event(VK_CONTROL, 0, KEYEVENTF_KEYUP, 0)


def normalize_english_candidate(raw: str):
    if not raw:
        return None
    s = raw.strip()
    if not s or len(s) > 72 or "\n" in s or "\r" in s:
        return None
    if re.match(r"^https?://", s, re.I) or re.match(r"^[A-Za-z]:\\", s):
        return None
    if re.search(r"[{};=<>\\]", s):
        return None
    s = re.sub(r'^[\s"\'`“”‘’()[\]{}<>,.;:!?*#@/|—–-]+', "", s)
    s = re.sub(r"\(\)\s*$", "", s)
    s = re.sub(r'[\s"\'`“”‘’()[\]{}<>,.;:!?*#@/|—–-]+$', "", s)
    s = re.sub(r"\s+", " ", s).strip()
    if len(s) < 2 or len(s) > 60:
        return None
    if not re.search(r"[A-Za-z]", s):
        return None
    if re.search(r"[\u4e00-\u9fff]", s):
        return None
    if len(s.split(" ")) > 5:
        return None
    if not re.match(r"^[A-Za-z][A-Za-z0-9_./+\- ']*$", s):
        return None
    return s


def capture_selected_text():
    prev_text = get_clipboard_text()
    seq_before = user32.GetClipboardSequenceNumber()
    send_ctrl_c()
    captured = None
    deadline = time.time() + 0.18
    while time.time() < deadline:
        time.sleep(0.008)
        if user32.GetClipboardSequenceNumber() != seq_before:
            captured = get_clipboard_text()
            break
    if prev_text is not None and captured is not None:
        time.sleep(0.010)
        set_clipboard_text(prev_text)
    return normalize_english_candidate(captured or "")


class AudioPlayer:
    def __init__(self):
        self._lock = threading.Lock()
        self._alias = "agy_tech_dict_snd"

    def play_mp3(self, file_path: str):
        if not file_path or not os.path.exists(file_path):
            return

        def _worker():
            with self._lock:
                try:
                    winmm.mciSendStringW(f"close {self._alias}", None, 0, None)
                    safe_path = file_path.replace('"', "")
                    winmm.mciSendStringW(
                        f'open "{safe_path}" type mpegvideo alias {self._alias}', None, 0, None
                    )
                    winmm.mciSendStringW(f"play {self._alias}", None, 0, None)
                except Exception:
                    pass

        threading.Thread(target=_worker, daemon=True).start()


class BridgeClient:
    def __init__(self, port: int, token: str):
        self.base = f"http://127.0.0.1:{port}"
        self.token = token

    def _request(self, path: str, method="GET", body=None, timeout=8):
        data = None
        headers = {"x-dict-token": self.token}
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, headers=headers, method=method)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def health(self):
        return self._request("/api/health", timeout=2)

    def lookup(self, word: str, source="selection", fast=True):
        q = urllib.parse.urlencode({"word": word, "source": source, "fast": "1" if fast else "0"})
        return self._request(f"/api/lookup?{q}", timeout=4 if fast else 10)

    def enrich(self, word: str):
        q = urllib.parse.urlencode({"word": word})
        return self._request(f"/api/enrich?{q}", timeout=12)

    def audio(self, word: str, accent="us"):
        q = urllib.parse.urlencode({"word": word, "accent": accent})
        return self._request(f"/api/audio?{q}", timeout=4)

    def prefetch_audio(self, word: str):
        try:
            q = urllib.parse.urlencode({"word": word})
            self._request(f"/api/prefetch?{q}", timeout=1.5)
        except Exception:
            pass

    def toggle_vocab(self, entry: dict):
        return self._request("/api/vocab/toggle", method="POST", body=entry)

    def save_drawer_width(self, width: int):
        try:
            return self._request("/api/drawer-width", method="POST", body={"width": width})
        except Exception:
            return None


THEMES = {
    "light": {
        "bg": "#ffffff",
        "header": "#fafafa",
        "card": "#f6f8fa",
        "border": "#e5e7eb",
        "splitter": "#e5e7eb",
        "splitter_hover": "#93c5fd",
        "fg": "#111827",
        "fg2": "#374151",
        "muted": "#6b7280",
        "accent": "#2563eb",
        "accent_bg": "#eff6ff",
        "accent_border": "#bfdbfe",
        "accent_fg": "#1d4ed8",
        "uk_bg": "#eef2ff",
        "uk_fg": "#4338ca",
        "us_bg": "#e0f2fe",
        "us_fg": "#0369a1",
        "star_fg": "#d97706",
        "pill_bg": "#ffffff",
        "pill_hover": "#f3f4f6",
        "pill_border": "#d1d5db",
        "input_bg": "#f8fafc",
    },
    "dark": {
        "bg": "#14171c",
        "header": "#181c23",
        "card": "#1c2129",
        "border": "#2e3644",
        "splitter": "#2e3644",
        "splitter_hover": "#60a5fa",
        "fg": "#f3f4f6",
        "fg2": "#cbd5e1",
        "muted": "#94a3b8",
        "accent": "#60a5fa",
        "accent_bg": "#172947",
        "accent_border": "#274978",
        "accent_fg": "#93c5fd",
        "uk_bg": "#25244d",
        "uk_fg": "#c7d2fe",
        "us_bg": "#11334d",
        "us_fg": "#7dd3fc",
        "star_fg": "#fbbf24",
        "pill_bg": "#1e2430",
        "pill_hover": "#2a3345",
        "pill_border": "#3b475c",
        "input_bg": "#10141c",
    },
}


class SelectionSidePaneBridge:
    MIN_W = 320
    MAX_W = 860

    def __init__(self, args):
        self.args = args
        self.bridge = BridgeClient(args.port, args.token)
        self.audio = AudioPlayer()
        theme_key = detect_windows_theme() if args.theme == "auto" else args.theme
        self.theme = THEMES["dark"] if theme_key == "dark" else THEMES["light"]

        self.drawer_w = max(self.MIN_W, min(self.MAX_W, int(args.width or 420)))
        self.pinned = False
        self.interacting = False
        self.nav_stack = []

        self.events = queue.Queue()
        self.root = tk.Tk()
        self.root.withdraw()

        self.drawer_win = None
        self.drawer_rect = None  # (x1, y1, x2, y2)
        self.dock_bounds = None  # Host window (left, top, right, bottom)
        self.current_data = None
        self.wrap_labels = []

        self.badge_win = None
        self.badge_hide_after = None
        self.badge_rect = None
        self.last_host_hwnd = None
        self.lookup_gen = 0
        self._running = True

        self._start_monitors()
        self.root.after(40, self._process_events)
        self.root.after(350, self._check_foreground_scope)
        self.root.after(2000, self._check_parent)

    def _parse_hotkey(self, spec: str):
        s = (spec or "Alt+Q").strip().lower()
        if s == "alt+d":
            return MOD_ALT | MOD_NOREPEAT, ord("D")
        if s == "ctrl+alt+d":
            return MOD_CONTROL | MOD_ALT | MOD_NOREPEAT, ord("D")
        if s == "f9":
            return MOD_NOREPEAT, VK_F9
        return MOD_ALT | MOD_NOREPEAT, ord("Q")

    def _point_in_own_ui(self, x: int, y: int) -> bool:
        for rect in (self.drawer_rect, self.badge_rect):
            if rect:
                x1, y1, x2, y2 = rect
                if x1 - 6 <= x <= x2 + 6 and y1 - 6 <= y <= y2 + 6:
                    return True
        return False

    def _start_monitors(self):
        def _win32_loop():
            mods, vk = self._parse_hotkey(self.args.hotkey)
            user32.RegisterHotKey(None, 1, mods, vk)

            hook_id = None
            down_pos = [0, 0]
            last_up_time = [0.0]
            last_up_pos = [0, 0]

            def _mouse_proc(nCode, wParam, lParam):
                if nCode >= 0:
                    info = ctypes.cast(lParam, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    x, y = info.pt.x, info.pt.y
                    if wParam == WM_LBUTTONDOWN:
                        down_pos[0], down_pos[1] = x, y
                        if not self.interacting and not self._point_in_own_ui(x, y):
                            self.events.put(("dismiss_outside",))
                    elif wParam == WM_LBUTTONUP:
                        if not self.interacting and not self._point_in_own_ui(x, y):
                            if self.args.mode == "badge" and not (
                                is_key_down(VK_CONTROL)
                                or is_key_down(VK_MENU)
                                or is_key_down(VK_LWIN)
                                or is_key_down(VK_RWIN)
                            ):
                                dx = abs(x - down_pos[0])
                                dy = abs(y - down_pos[1])
                                dist = math.hypot(dx, dy)
                                now = time.time()
                                is_dbl = (
                                    now - last_up_time[0] < 0.42
                                    and math.hypot(x - last_up_pos[0], y - last_up_pos[1]) < 8
                                )
                                last_up_time[0] = now
                                last_up_pos[0], last_up_pos[1] = x, y
                                if (dist >= 8 and dy < 140) or is_dbl:
                                    mid_x = int((down_pos[0] + x) / 2) if dist >= 8 else x
                                    top_y = min(down_pos[1], y)
                                    self.events.put(("mouse_select", mid_x, top_y))
                return user32.CallNextHookEx(hook_id, nCode, wParam, lParam)

            mouse_cb = HOOKPROC(_mouse_proc)
            # Install lightweight mouse hook so click-outside dismiss and selection pill both work seamlessly
            hook_id = user32.SetWindowsHookExW(WH_MOUSE_LL, mouse_cb, None, 0)

            msg = wintypes.MSG()
            while self._running and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_HOTKEY and msg.wParam == 1:
                    self.events.put(("hotkey",))

            if hook_id:
                user32.UnhookWindowsHookEx(hook_id)
            user32.UnregisterHotKey(None, 1)

        threading.Thread(target=_win32_loop, daemon=True).start()

    def _check_foreground_scope(self):
        """Auto-hide drawer/pill whenever the user switches away from Antigravity to another app."""
        if self._running and (self.drawer_win or self.badge_win) and not self.interacting:
            fg = user32.GetForegroundWindow()
            if fg and not is_antigravity_hwnd(fg) and not is_own_hwnd(fg):
                self._hide_badge()
                self._hide_drawer()
        if self._running:
            self.root.after(350, self._check_foreground_scope)

    def _check_parent(self):
        if not is_parent_alive(self.args.parent_pid):
            self._running = False
            self.root.quit()
            return
        self.root.after(2000, self._check_parent)

    def _process_events(self):
        try:
            while True:
                ev = self.events.get_nowait()
                kind = ev[0]
                if kind == "dismiss_outside":
                    if not self.interacting:
                        self._hide_badge()
                        if not self.pinned:
                            self._hide_drawer()
                elif kind == "hotkey":
                    self._hide_badge()
                    self._handle_hotkey()
                elif kind == "mouse_select":
                    self._capture_and_show_badge(ev[1], ev[2])
                elif kind == "show_badge":
                    self._show_badge(ev[1], ev[2], ev[3])
                elif kind == "show_drawer":
                    self._show_drawer(ev[1], ev[2])
                elif kind == "show_loading":
                    gen, word, bounds = ev[1], ev[2], ev[3]
                    if gen == self.lookup_gen:
                        self._show_drawer(
                            {
                                "ok": True,
                                "word": word,
                                "display": word,
                                "summary": "正在检索在线词库与百科...",
                                "sources": ["实时检索中..."],
                                "enriching": True,
                            },
                            bounds,
                        )
                elif kind == "update_drawer":
                    gen, res, bounds = ev[1], ev[2], ev[3]
                    if gen == self.lookup_gen and self.drawer_win is not None:
                        self._show_drawer(res, bounds)
                elif kind == "hide_drawer":
                    self._hide_drawer()
        except queue.Empty:
            pass
        if self._running:
            self.root.after(40, self._process_events)

    def _run_progressive_lookup(self, word: str, source: str, host_bounds, clear_stack: bool = True, allow_skeleton: bool = True):
        self.lookup_gen += 1
        gen = self.lookup_gen
        if clear_stack:
            self.nav_stack.clear()

        finished = threading.Event()
        if allow_skeleton:
            def _skeleton_timer():
                if not finished.wait(0.14):
                    self.events.put(("show_loading", gen, word, host_bounds))

            threading.Thread(target=_skeleton_timer, daemon=True).start()

        def _worker():
            try:
                res = self.bridge.lookup(word, source=source, fast=True)
                finished.set()
                if not res or not res.get("ok"):
                    return
                if res.get("sidePaneVisible"):
                    return
                if gen != self.lookup_gen:
                    return
                self.events.put(("show_drawer", res, host_bounds))
                if res.get("enriching"):
                    try:
                        full = self.bridge.enrich(res.get("word") or word)
                        if full and full.get("ok") and not full.get("sidePaneVisible") and gen == self.lookup_gen:
                            self.events.put(("update_drawer", gen, full, host_bounds))
                    except Exception:
                        pass
            except Exception:
                finished.set()

        threading.Thread(target=_worker, daemon=True).start()

    def _handle_hotkey(self):
        fg_hwnd = user32.GetForegroundWindow()
        in_agy = is_antigravity_hwnd(fg_hwnd)
        in_own = is_own_hwnd(fg_hwnd)
        # Strictly ignore hotkey outside Antigravity (never interferes with other apps!)
        if not in_agy and not in_own:
            return
        if in_agy:
            self.last_host_hwnd = fg_hwnd
        host_hwnd = self.last_host_hwnd
        if not host_hwnd or not is_antigravity_hwnd(host_hwnd):
            return
        host_bounds = get_window_bounds(host_hwnd)
        drawer_open = self.drawer_win is not None

        def _worker():
            word = capture_selected_text()
            if not word:
                if drawer_open:
                    self.events.put(("hide_drawer",))
                    return
                if in_agy:
                    try:
                        h = self.bridge.health()
                        if h and h.get("sidePaneVisible"):
                            send_ctrl_shift_b(fg_hwnd)
                    except Exception:
                        pass
                return

            self._run_progressive_lookup(word, "hotkey", host_bounds, clear_stack=True, allow_skeleton=True)

        threading.Thread(target=_worker, daemon=True).start()

    def _capture_and_show_badge(self, x: int, y: int):
        fg_hwnd = user32.GetForegroundWindow()
        # Strictly scoped to Antigravity only: ignore mouse selections in all other Windows apps
        if not is_antigravity_hwnd(fg_hwnd):
            return
        self.last_host_hwnd = fg_hwnd

        def _worker():
            time.sleep(0.035)
            # Re-verify Antigravity is still foreground before reading selection
            if not is_antigravity_hwnd(user32.GetForegroundWindow()):
                return
            word = capture_selected_text()
            if not word:
                return
            self.events.put(("show_badge", word, x, y))
            # Speculatively prefetch UK/US audio the instant user highlights a word!
            self.bridge.prefetch_audio(word)

        threading.Thread(target=_worker, daemon=True).start()

    def _open_word_from_badge(self, word: str):
        self._hide_badge()
        host_bounds = get_window_bounds(self.last_host_hwnd)
        self._run_progressive_lookup(word, "pill", host_bounds, clear_stack=True, allow_skeleton=True)

    def _lookup_in_drawer(self, word: str, push_parent: bool = False):
        q = (word or "").strip()
        if not q:
            return
        if push_parent and self.current_data:
            self.nav_stack.append(self.current_data)
        bounds = self.dock_bounds
        self._run_progressive_lookup(q, "drawer", bounds, clear_stack=not push_parent, allow_skeleton=True)

    def _go_back(self):
        if not self.nav_stack:
            return
        parent_data = self.nav_stack.pop()
        self._show_drawer(parent_data, self.dock_bounds)

    def _play_accent(self, word: str, accent: str):
        def _worker():
            try:
                res = self.bridge.audio(word, accent)
                if res and res.get("ok") and res.get("filePath"):
                    self.audio.play_mp3(res["filePath"])
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True).start()

    def _hide_badge(self):
        if self.badge_hide_after:
            try:
                self.root.after_cancel(self.badge_hide_after)
            except Exception:
                pass
            self.badge_hide_after = None
        if self.badge_win:
            try:
                self.badge_win.destroy()
            except Exception:
                pass
            self.badge_win = None
        self.badge_rect = None

    def _hide_drawer(self):
        if self.drawer_win:
            try:
                self.drawer_win.destroy()
            except Exception:
                pass
            self.drawer_win = None
        self.drawer_rect = None
        self.wrap_labels = []
        self.interacting = False

    def _show_badge(self, word: str, x: int, y: int):
        self._hide_badge()
        t = self.theme
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=t["pill_border"])

        box = tk.Frame(win, bg=t["pill_bg"], padx=2, pady=2)
        box.pack(fill="both", expand=True, padx=1, pady=1)

        hk_text = self.args.hotkey or "Alt+Q"

        btn_lookup = tk.Frame(box, bg=t["pill_bg"], cursor="hand2", padx=10, pady=5)
        btn_lookup.pack(side="left")

        lbl_main = tk.Label(
            btn_lookup,
            text="查词",
            bg=t["pill_bg"],
            fg=t["fg"],
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        )
        lbl_main.pack(side="left")

        lbl_hk = tk.Label(
            btn_lookup,
            text=f" {hk_text}",
            bg=t["pill_bg"],
            fg=t["muted"],
            font=("Segoe UI", 9),
            cursor="hand2",
        )
        lbl_hk.pack(side="left", padx=(2, 0))

        tk.Frame(box, bg=t["border"], width=1, height=18).pack(side="left", pady=3)

        btn_speak = tk.Frame(box, bg=t["pill_bg"], cursor="hand2", padx=9, pady=5)
        btn_speak.pack(side="left")

        lbl_spk = tk.Label(
            btn_speak,
            text="发音",
            bg=t["pill_bg"],
            fg=t["accent"],
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
        )
        lbl_spk.pack(side="left")

        def _hover(frame, children, entering):
            bg = t["pill_hover"] if entering else t["pill_bg"]
            frame.configure(bg=bg)
            for c in children:
                c.configure(bg=bg)

        for w_item in (btn_lookup, lbl_main, lbl_hk):
            w_item.bind("<Enter>", lambda _e: _hover(btn_lookup, (lbl_main, lbl_hk), True))
            w_item.bind("<Leave>", lambda _e: _hover(btn_lookup, (lbl_main, lbl_hk), False))
            w_item.bind("<Button-1>", lambda _e: self._open_word_from_badge(word))

        for w_item in (btn_speak, lbl_spk):
            w_item.bind("<Enter>", lambda _e: _hover(btn_speak, (lbl_spk,), True))
            w_item.bind("<Leave>", lambda _e: _hover(btn_speak, (lbl_spk,), False))
            w_item.bind("<Button-1>", lambda _e: self._play_accent(word, "us"))

        win.update_idletasks()
        pw = win.winfo_reqwidth()
        ph = win.winfo_reqheight()
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()

        bx = min(max(10, x - pw // 2), sw - pw - 10)
        by = y - ph - 18
        if by < 10:
            by = min(sh - ph - 10, y + 48)

        win.geometry(f"{pw}x{ph}+{bx}+{by}")
        self.badge_win = win
        self.badge_rect = (bx, by, bx + pw, by + ph)
        self.badge_hide_after = self.root.after(6000, self._hide_badge)

    def _compute_dock_geometry(self, host_bounds):
        sw = self.root.winfo_screenwidth()
        sh = self.root.winfo_screenheight()
        if host_bounds:
            if len(host_bounds) >= 5:
                hl, ht, hr, hb, scale = host_bounds[:5]
            else:
                hl, ht, hr, hb = host_bounds[:4]
                scale = 1.0
            # DPI-exact titlebar clearance (48 logical px -> 48px @100%, 72px @150%, 96px @200%)
            titlebar_h = int(round(48 * scale))
            top = max(0, ht + titlebar_h)
            bottom = min(sh, hb - max(2, int(round(2 * scale))))
            right = min(sw, hr - 1)
            height = max(360, bottom - top)
            # Scale default width cleanly on High-DPI monitors (e.g. 520px @ 150% DPI)
            min_w = int(round(320 * scale))
            desired_w = max(min_w, int(round(self.drawer_w * scale)) if self.drawer_w <= 430 else self.drawer_w)
            width = min(desired_w, max(min_w, (hr - hl) - int(round(180 * scale))))
            left = max(0, right - width)
            return left, top, width, height
        width = self.drawer_w
        height = max(420, sh - 100)
        return sw - width, 64, width, height

    def _show_drawer(self, data: dict, host_bounds=None):
        """
        Render a sleek borderless right-edge docked panel aligned pixel-perfectly
        to Antigravity's right panel slot, reusing the live window when open to avoid flicker.
        """
        self._hide_badge()
        self.current_data = data
        self.dock_bounds = host_bounds
        self.wrap_labels = []
        t = self.theme

        px, py, w, h = self._compute_dock_geometry(host_bounds)

        reused = False
        if self.drawer_win is not None:
            try:
                if self.drawer_win.winfo_exists():
                    win = self.drawer_win
                    for child in win.winfo_children():
                        child.destroy()
                    reused = True
            except Exception:
                self._hide_drawer()

        if not reused:
            win = tk.Toplevel(self.root)
            win.overrideredirect(True)
            win.attributes("-topmost", True)
            win.configure(bg=t["bg"])
            win.bind("<Escape>", lambda _e: self._hide_drawer())
            win.bind("<Alt-Left>", lambda _e: self._go_back())

        # Left splitter edge (drag left/right to resize drawer width like native Antigravity splitter!)
        splitter = tk.Frame(win, bg=t["splitter"], width=5, cursor="sb_h_double_arrow")
        splitter.pack(side="left", fill="y")
        splitter.bind("<Enter>", lambda _e: splitter.configure(bg=t["splitter_hover"]))
        splitter.bind("<Leave>", lambda _e: splitter.configure(bg=t["splitter"]))

        # Main right panel container
        panel = tk.Frame(win, bg=t["bg"])
        panel.pack(side="left", fill="both", expand=True)
        panel.pack_propagate(False)

        # Subtle top border separating from Antigravity's titlebar
        tk.Frame(panel, bg=t["border"], height=1).pack(side="top", fill="x")

        # ===== 1. Native-style Top Header Bar =====
        header = tk.Frame(panel, bg=t["bg"], padx=14, pady=9)
        header.pack(side="top", fill="x")

        if self.nav_stack:
            parent_label = self.nav_stack[-1].get("display") or self.nav_stack[-1].get("word") or "上级"
            tk.Button(
                header,
                text=f"← {parent_label}",
                bg=t["accent_bg"],
                fg=t["accent_fg"],
                activebackground=t["accent"],
                activeforeground="#ffffff",
                relief="flat",
                bd=0,
                padx=9,
                pady=2,
                font=("Microsoft YaHei UI", 9, "bold"),
                cursor="hand2",
                command=self._go_back,
            ).pack(side="left")
        else:
            tk.Label(
                header,
                text="专业词典",
                bg=t["bg"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 10, "bold"),
            ).pack(side="left")

        tk.Button(
            header,
            text="✕",
            bg=t["bg"],
            fg=t["muted"],
            activebackground=t["card"],
            activeforeground=t["fg"],
            relief="flat",
            bd=0,
            padx=6,
            font=("Segoe UI", 10),
            cursor="hand2",
            command=self._hide_drawer,
        ).pack(side="right", padx=(4, 0))

        def _toggle_pin():
            self.pinned = not self.pinned
            pin_btn.configure(
                text="📌 已固定" if self.pinned else "📌",
                fg=t["accent"] if self.pinned else t["muted"],
            )

        pin_btn = tk.Button(
            header,
            text="📌 已固定" if self.pinned else "📌",
            bg=t["bg"],
            fg=t["accent"] if self.pinned else t["muted"],
            activebackground=t["card"],
            relief="flat",
            bd=0,
            padx=6,
            font=("Microsoft YaHei UI", 9),
            cursor="hand2",
            command=_toggle_pin,
        )
        pin_btn.pack(side="right", padx=(4, 0))

        saved_var = tk.BooleanVar(value=bool(data.get("saved")))

        def _toggle_star():
            try:
                res = self.bridge.toggle_vocab({
                    "word": data.get("word"),
                    "display": data.get("display"),
                    "summary": data.get("summary"),
                    "domain": data.get("domain"),
                    "uk": data.get("ukPhone"),
                    "us": data.get("usPhone"),
                })
                is_saved = bool(res.get("saved"))
                saved_var.set(is_saved)
                star_btn.configure(
                    text="★ 已收藏" if is_saved else "☆ 收藏",
                    fg=t["star_fg"] if is_saved else t["muted"],
                )
            except Exception:
                pass

        star_btn = tk.Button(
            header,
            text="★ 已收藏" if saved_var.get() else "☆ 收藏",
            bg=t["bg"],
            fg=t["star_fg"] if saved_var.get() else t["muted"],
            activebackground=t["card"],
            relief="flat",
            bd=0,
            padx=6,
            font=("Microsoft YaHei UI", 9),
            cursor="hand2",
            command=_toggle_star,
        )
        star_btn.pack(side="right")

        tk.Frame(panel, bg=t["border"], height=1).pack(side="top", fill="x")

        # ===== 2. Clean Soft-Bordered Search Input =====
        search_bar = tk.Frame(panel, bg=t["bg"], padx=14, pady=9)
        search_bar.pack(side="top", fill="x")

        search_var = tk.StringVar(value=data.get("display") or data.get("word") or "")
        input_border = tk.Frame(search_bar, bg=t["pill_border"], padx=1, pady=1)
        input_border.pack(side="left", fill="x", expand=True, padx=(0, 8))
        entry = tk.Entry(
            input_border,
            textvariable=search_var,
            bg=t["input_bg"],
            fg=t["fg"],
            insertbackground=t["fg"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=("Segoe UI", 10),
        )
        entry.pack(fill="x", expand=True, padx=7, pady=5)
        entry.bind("<Return>", lambda _e: self._lookup_in_drawer(search_var.get(), push_parent=False))

        tk.Button(
            search_bar,
            text="查询",
            bg=t["accent"],
            fg="#ffffff",
            activebackground="#1d4ed8",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=12,
            pady=4,
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            command=lambda: self._lookup_in_drawer(search_var.get(), push_parent=False),
        ).pack(side="right")

        # ===== 3. Minimal Source Footer (packed bottom BEFORE scroll body) =====
        footer = tk.Frame(panel, bg=t["header"], padx=14, pady=6)
        footer.pack(side="bottom", fill="x")
        tk.Frame(panel, bg=t["border"], height=1).pack(side="bottom", fill="x")

        src_text = " · ".join(data.get("sources") or ["本地词库"])
        if data.get("enriching"):
            src_text += " · 正在补全百科..."
        tk.Label(
            footer,
            text=src_text,
            bg=t["header"],
            fg=t["muted"],
            font=("Microsoft YaHei UI", 8),
            anchor="w",
        ).pack(side="left", fill="x", expand=True)

        # ===== 4. Scrollable Content Area =====
        body_wrap = tk.Frame(panel, bg=t["bg"])
        body_wrap.pack(side="top", fill="both", expand=True)

        canvas = tk.Canvas(body_wrap, bg=t["bg"], highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(body_wrap, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg=t["bg"], padx=15, pady=8)

        body_window = canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        def _add_wrap_label(parent, **kwargs):
            pad = kwargs.pop("_pad", 36)
            lbl = tk.Label(parent, **kwargs)
            self.wrap_labels.append((lbl, pad))
            return lbl

        init_wrap = max(240, w - 58)

        # Word Title & Full Name
        _add_wrap_label(
            body,
            text=data.get("display") or data.get("word"),
            bg=t["bg"],
            fg=t["fg"],
            font=("Segoe UI", 18, "bold"),
            anchor="w",
            justify="left",
            wraplength=init_wrap,
        ).pack(fill="x")

        if data.get("fullName"):
            _add_wrap_label(
                body,
                text=data["fullName"],
                bg=t["bg"],
                fg=t["muted"],
                font=("Consolas", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap,
            ).pack(fill="x", pady=(2, 4))

        # UK / US Audio Strip
        audio_row = tk.Frame(body, bg=t["bg"])
        audio_row.pack(fill="x", pady=(8, 12))

        uk_ipa = f" /{data['ukPhone']}/" if data.get("ukPhone") else ""
        us_ipa = f" /{data['usPhone']}/" if data.get("usPhone") else ""
        word_q = data.get("word") or ""

        tk.Button(
            audio_row,
            text=f"英式 UK{uk_ipa}  ▶",
            bg=t["uk_bg"],
            fg=t["uk_fg"],
            activebackground=t["accent"],
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=11,
            pady=6,
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            command=lambda: self._play_accent(word_q, "uk"),
        ).pack(side="left", padx=(0, 8))

        tk.Button(
            audio_row,
            text=f"美式 US{us_ipa}  ▶",
            bg=t["us_bg"],
            fg=t["us_fg"],
            activebackground=t["accent"],
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=11,
            pady=6,
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            command=lambda: self._play_accent(word_q, "us"),
        ).pack(side="left")

        # Highlighted Tech Glossary Card
        tech = data.get("techEntry")
        if tech:
            tech_border = tk.Frame(body, bg=t["accent_border"])
            tech_border.pack(fill="x", pady=(0, 10))
            tech_box = tk.Frame(tech_border, bg=t["accent_bg"], padx=12, pady=10)
            tech_box.pack(fill="both", expand=True, padx=1, pady=1)

            tk.Label(
                tech_box,
                text=tech.get("domain") or "专业技术术语",
                bg=t["accent_bg"],
                fg=t["accent_fg"],
                font=("Microsoft YaHei UI", 9, "bold"),
                anchor="w",
            ).pack(fill="x")

            _add_wrap_label(
                tech_box,
                text=tech.get("summary") or "",
                bg=t["accent_bg"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 11, "bold"),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 26,
                _pad=64,
            ).pack(fill="x", pady=(4, 4))

            details = tech.get("details") or []
            if details:
                _add_wrap_label(
                    tech_box,
                    text="\n".join(f"• {d}" for d in details),
                    bg=t["accent_bg"],
                    fg=t["fg2"],
                    font=("Microsoft YaHei UI", 9),
                    anchor="w",
                    justify="left",
                    wraplength=init_wrap - 26,
                    _pad=64,
                ).pack(fill="x")

        # Compound Identifier Composite Translation + Clickable Sub-Tokens
        comp = data.get("compoundTranslation")
        subs = data.get("subTokens") or []
        if comp or len(subs) > 1:
            comp_border = tk.Frame(body, bg=t["accent_border"])
            comp_border.pack(fill="x", pady=(0, 10))
            comp_box = tk.Frame(comp_border, bg=t["accent_bg"], padx=12, pady=10)
            comp_box.pack(fill="both", expand=True, padx=1, pady=1)

            tk.Label(
                comp_box,
                text="复合释义",
                bg=t["accent_bg"],
                fg=t["accent_fg"],
                font=("Microsoft YaHei UI", 9, "bold"),
                anchor="w",
            ).pack(fill="x")

            if comp and comp.get("combined"):
                _add_wrap_label(
                    comp_box,
                    text=comp["combined"],
                    bg=t["accent_bg"],
                    fg=t["fg"],
                    font=("Microsoft YaHei UI", 11, "bold"),
                    anchor="w",
                    justify="left",
                    wraplength=init_wrap - 26,
                    _pad=64,
                ).pack(fill="x", pady=(3, 6))

            chip_wrap = tk.Frame(comp_box, bg=t["accent_bg"])
            chip_wrap.pack(fill="x")
            for st in subs[:6]:
                tok = st.get("token") or ""
                gloss = (st.get("summary") or "")[:14]
                btn_lbl = f"{tok} · {gloss}" if gloss else tok
                tk.Button(
                    chip_wrap,
                    text=btn_lbl,
                    bg=t["bg"],
                    fg=t["fg"],
                    activebackground=t["accent"],
                    activeforeground="#ffffff",
                    relief="solid",
                    bd=1,
                    padx=8,
                    pady=3,
                    font=("Microsoft YaHei UI", 9),
                    cursor="hand2",
                    command=lambda w_tok=tok: self._lookup_in_drawer(w_tok, push_parent=True),
                ).pack(side="left", padx=(0, 6), pady=2)

        # GitHub Open-Source Project Card (for emerging tools / AI frameworks / acronyms)
        gh = data.get("github")
        if gh and (gh.get("zhDescription") or gh.get("description")):
            gh_border = tk.Frame(body, bg=t["accent_border"])
            gh_border.pack(fill="x", pady=(0, 10))
            gh_card = tk.Frame(gh_border, bg=t["accent_bg"], padx=12, pady=10)
            gh_card.pack(fill="both", expand=True, padx=1, pady=1)

            gh_head = tk.Frame(gh_card, bg=t["accent_bg"])
            gh_head.pack(fill="x", pady=(0, 4))
            stars = int(gh.get("stars") or 0)
            star_str = f" ★ {stars / 1000:.1f}k" if stars >= 1000 else (f" ★ {stars}" if stars > 0 else "")
            lang_str = f" · {gh['language']}" if gh.get("language") else ""
            tk.Label(
                gh_head,
                text=f"开源项目 · {gh.get('fullName') or gh.get('name')}{star_str}{lang_str}",
                bg=t["accent_bg"],
                fg=t["accent_fg"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            if gh.get("url"):
                tk.Button(
                    gh_head,
                    text="GitHub ↗",
                    bg=t["accent_bg"],
                    fg=t["accent"],
                    activebackground=t["card"],
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 8, "bold"),
                    cursor="hand2",
                    command=lambda u=gh["url"]: webbrowser.open(u),
                ).pack(side="right")
            _add_wrap_label(
                gh_card,
                text=gh.get("zhDescription") or gh.get("description"),
                bg=t["accent_bg"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 10, "bold"),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 26,
                _pad=64,
            ).pack(fill="x", pady=(2, 3))
            if gh.get("description") and gh.get("zhDescription") and gh.get("description") != gh.get("zhDescription"):
                _add_wrap_label(
                    gh_card,
                    text=gh["description"],
                    bg=t["accent_bg"],
                    fg=t["fg2"],
                    font=("Segoe UI", 8),
                    anchor="w",
                    justify="left",
                    wraplength=init_wrap - 26,
                    _pad=64,
                ).pack(fill="x")

        # Wikipedia Encyclopedia Card (with Chinese translation + clickable full link)
        wiki = data.get("wiki")
        if wiki and (wiki.get("zhExtract") or wiki.get("extract")):
            wk_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            wk_card.pack(fill="x", pady=(0, 10))
            wk_head = tk.Frame(wk_card, bg=t["card"])
            wk_head.pack(fill="x", pady=(0, 4))
            tk.Label(
                wk_head,
                text=f"百科全书 · {wiki.get('title') or 'Wikipedia'}",
                bg=t["card"],
                fg=t["accent_fg"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(side="left")
            if wiki.get("url"):
                tk.Button(
                    wk_head,
                    text="Wiki ↗",
                    bg=t["card"],
                    fg=t["accent"],
                    activebackground=t["accent_bg"],
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 8, "bold"),
                    cursor="hand2",
                    command=lambda u=wiki["url"]: webbrowser.open(u),
                ).pack(side="right")
            if wiki.get("description"):
                _add_wrap_label(
                    wk_card,
                    text=wiki["description"],
                    bg=t["card"],
                    fg=t["muted"],
                    font=("Segoe UI", 8),
                    anchor="w",
                    justify="left",
                    wraplength=init_wrap - 24,
                    _pad=62,
                ).pack(fill="x", pady=(0, 3))
            _add_wrap_label(
                wk_card,
                text=wiki.get("zhExtract") or wiki.get("extract"),
                bg=t["card"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x")

        # Wikidata Academic / Entity Card (fallback for emerging papers & acronyms)
        wd = data.get("wikidata")
        if wd and (wd.get("zhDescription") or wd.get("label")):
            wd_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            wd_card.pack(fill="x", pady=(0, 10))
            wd_head = tk.Frame(wd_card, bg=t["card"])
            wd_head.pack(fill="x", pady=(0, 4))
            tk.Label(
                wd_head,
                text="学术 / 实体缩写",
                bg=t["card"],
                fg=t["accent_fg"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(side="left")
            if wd.get("url"):
                tk.Button(
                    wd_head,
                    text="Wikidata ↗",
                    bg=t["card"],
                    fg=t["accent"],
                    activebackground=t["accent_bg"],
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 8, "bold"),
                    cursor="hand2",
                    command=lambda u=wd["url"]: webbrowser.open(u),
                ).pack(side="right")
            _add_wrap_label(
                wd_card,
                text=wd.get("zhDescription") or wd.get("label"),
                bg=t["card"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 9, "bold"),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x", pady=(0, 2))
            if wd.get("label") and wd.get("label") != wd.get("zhDescription"):
                _add_wrap_label(
                    wd_card,
                    text=wd["label"],
                    bg=t["card"],
                    fg=t["muted"],
                    font=("Segoe UI", 8),
                    anchor="w",
                    justify="left",
                    wraplength=init_wrap - 24,
                    _pad=62,
                ).pack(fill="x")

        # MDN Web Docs Card
        mdn = data.get("mdn")
        if mdn and mdn.get("summary"):
            mdn_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            mdn_card.pack(fill="x", pady=(0, 10))
            mdn_head = tk.Frame(mdn_card, bg=t["card"])
            mdn_head.pack(fill="x", pady=(0, 4))
            tk.Label(
                mdn_head,
                text=f"MDN 文档 · {mdn.get('title') or ''}",
                bg=t["card"],
                fg=t["accent_fg"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(side="left")
            if mdn.get("url"):
                tk.Button(
                    mdn_head,
                    text="MDN ↗",
                    bg=t["card"],
                    fg=t["accent"],
                    activebackground=t["accent_bg"],
                    relief="flat",
                    bd=0,
                    font=("Segoe UI", 8, "bold"),
                    cursor="hand2",
                    command=lambda u=mdn["url"]: webbrowser.open(u),
                ).pack(side="right")
            _add_wrap_label(
                mdn_card,
                text=mdn["summary"],
                bg=t["card"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x")

        # Academic Domain Definitions
        domain_defs = data.get("domainDefs") or []
        if domain_defs:
            dom_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            dom_card.pack(fill="x", pady=(0, 10))
            tk.Label(
                dom_card,
                text="学科专业释义",
                bg=t["card"],
                fg=t["muted"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 4))
            dom_lines = [
                f"【{d['major']}】{'；'.join(d.get('meanings', [])[:4])}"
                for d in domain_defs[:6]
            ]
            _add_wrap_label(
                dom_card,
                text="\n".join(dom_lines),
                bg=t["card"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x")

        # Standard Chinese Definitions
        basic = data.get("basicDefs") or []
        if basic:
            bas_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            bas_card.pack(fill="x", pady=(0, 10))
            tk.Label(
                bas_card,
                text="通用中文释义",
                bg=t["card"],
                fg=t["muted"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 4))
            _add_wrap_label(
                bas_card,
                text="\n".join(basic),
                bg=t["card"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x")
        elif not tech and not comp and not domain_defs and not gh and not wiki and not wd and not mdn:
            _add_wrap_label(
                body,
                text=data.get("summary") or "暂无中文释义",
                bg=t["bg"],
                fg=t["fg"],
                font=("Microsoft YaHei UI", 10),
                anchor="w",
                justify="left",
                wraplength=init_wrap,
            ).pack(fill="x", pady=(0, 8))

        # Technical Phrases
        phrases = data.get("phrases") or []
        if phrases:
            ph_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            ph_card.pack(fill="x", pady=(0, 10))
            tk.Label(
                ph_card,
                text="常见词组搭配",
                bg=t["card"],
                fg=t["muted"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 4))
            ph_lines = [f"{p['en']} — {p['zh']}" for p in phrases[:5]]
            _add_wrap_label(
                ph_card,
                text="\n".join(ph_lines),
                bg=t["card"],
                fg=t["fg2"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x")

        # Bilingual Examples
        examples = data.get("examples") or []
        if examples:
            ex_card = tk.Frame(body, bg=t["card"], padx=12, pady=10)
            ex_card.pack(fill="x", pady=(0, 10))
            tk.Label(
                ex_card,
                text="双语例句",
                bg=t["card"],
                fg=t["muted"],
                font=("Microsoft YaHei UI", 8, "bold"),
                anchor="w",
            ).pack(fill="x", pady=(0, 4))
            ex_lines = [f"{e['en']}\n{e['zh']}" for e in examples[:3]]
            _add_wrap_label(
                ex_card,
                text="\n\n".join(ex_lines),
                bg=t["card"],
                fg=t["fg2"],
                font=("Microsoft YaHei UI", 9),
                anchor="w",
                justify="left",
                wraplength=init_wrap - 24,
                _pad=62,
            ).pack(fill="x")

        # Dynamic text re-wrapping when splitter resizes width
        def _on_canvas_configure(e):
            cw = max(220, e.width)
            canvas.itemconfig(body_window, width=cw)
            for lbl, pad in self.wrap_labels:
                try:
                    lbl.configure(wraplength=max(180, cw - pad))
                except Exception:
                    pass

        def _on_body_configure(_e):
            canvas.configure(scrollregion=canvas.bbox("all"))

        canvas.bind("<Configure>", _on_canvas_configure)
        body.bind("<Configure>", _on_body_configure)

        def _on_mousewheel(e):
            if canvas.winfo_exists():
                canvas.yview_scroll(int(-1 * (e.delta / 120)), "units")

        win.bind("<MouseWheel>", _on_mousewheel)

        # Left-edge splitter drag to resize drawer width seamlessly (anchored to right edge!)
        right_anchor = px + w
        rs = {"x0": 0, "w0": w}

        def _start_split(e):
            self.interacting = True
            rs["x0"] = e.x_root
            rs["w0"] = win.winfo_width()

        def _drag_split(e):
            # Dragging left increases width; dragging right decreases width
            nw = max(self.MIN_W, min(self.MAX_W, rs["w0"] + (rs["x0"] - e.x_root)))
            nx = max(0, right_anchor - nw)
            self.drawer_w = nw
            win.geometry(f"{nw}x{h}+{nx}+{py}")
            win.update_idletasks()
            self.drawer_rect = (nx, py, nx + nw, py + h)

        def _end_split(_e):
            self.interacting = False
            w_save = self.drawer_w
            threading.Thread(
                target=lambda: self.bridge.save_drawer_width(w_save),
                daemon=True,
            ).start()

        splitter.bind("<ButtonPress-1>", _start_split)
        splitter.bind("<B1-Motion>", _drag_split)
        splitter.bind("<ButtonRelease-1>", _end_split)

        win.geometry(f"{w}x{h}+{px}+{py}")
        win.update_idletasks()

        self.drawer_win = win
        self.drawer_rect = (px, py, px + w, py + h)

        if self.args.autoplay in ("uk", "us"):
            self._play_accent(word_q, self.args.autoplay)

    def run(self):
        self.root.mainloop()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--token", type=str, required=True)
    parser.add_argument("--mode", choices=["hotkey", "badge"], default="badge")
    parser.add_argument("--hotkey", default="Alt+Q")
    parser.add_argument("--theme", choices=["auto", "dark", "light"], default="auto")
    parser.add_argument("--autoplay", choices=["off", "uk", "us"], default="off")
    parser.add_argument("--width", type=int, default=390)
    parser.add_argument("--parent-pid", type=int, default=0)
    args = parser.parse_args()

    app = SelectionSidePaneBridge(args)
    app.run()


if __name__ == "__main__":
    main()
