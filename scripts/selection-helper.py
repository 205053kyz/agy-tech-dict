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
import winsound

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
                    with open(file_path, "rb") as f:
                        head = f.read(12)
                    # Native Windows WAV playback when source audio is RIFF/WAVE
                    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WAVE":
                        winsound.PlaySound(file_path, winsound.SND_FILENAME | winsound.SND_ASYNC)
                        return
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

    def list_vocab(self):
        return self._request("/api/vocab", timeout=3)

    def toggle_vocab(self, entry: dict):
        return self._request("/api/vocab/toggle", method="POST", body=entry, timeout=3)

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
        self.drawer_view = "lookup"  # "lookup" | "vocab"
        self.vocab_items = []
        self.vocab_filter = ""
        self.wrap_labels = []
        self.selectable_texts = []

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
                    self._show_badge(ev[1], ev[2], ev[3], push_parent=bool(ev[4]) if len(ev) > 4 else False)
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
                    if gen == self.lookup_gen and self.drawer_win is not None and self.drawer_view == "lookup":
                        self._show_drawer(res, bounds)
                elif kind == "show_vocab":
                    items, bounds = ev[1], ev[2]
                    self.vocab_items = items
                    self._show_vocab_drawer(bounds)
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

    def _get_drawer_selection(self):
        """Read currently highlighted English candidate directly from any selectable card inside the drawer."""
        for txt in list(self.selectable_texts):
            try:
                if txt.winfo_exists() and txt.tag_ranges("sel"):
                    raw = txt.get("sel.first", "sel.last")
                    cand = normalize_english_candidate(raw)
                    if cand:
                        return cand
            except Exception:
                pass
        return None

    def _clear_drawer_selections(self, except_widget=None):
        for txt in list(self.selectable_texts):
            if txt is except_widget:
                continue
            try:
                if txt.winfo_exists():
                    txt.tag_remove("sel", "1.0", "end")
            except Exception:
                pass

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

        # Instant chain lookup if user highlighted an English term inside the dictionary drawer itself!
        if drawer_open and self.drawer_view == "lookup":
            inner_sel = self._get_drawer_selection()
            if inner_sel:
                self._clear_drawer_selections()
                self._lookup_in_drawer(inner_sel, push_parent=True)
                return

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

    def _open_vocab_view(self):
        bounds = self.dock_bounds

        def _worker():
            try:
                res = self.bridge.list_vocab()
                items = res.get("vocab") if isinstance(res, dict) else []
                self.events.put(("show_vocab", items or [], bounds))
            except Exception:
                self.events.put(("show_vocab", self.vocab_items or [], bounds))

        threading.Thread(target=_worker, daemon=True).start()

    def _return_to_lookup(self):
        if self.current_data:
            self._show_drawer(self.current_data, self.dock_bounds)
        else:
            self._hide_drawer()

    def _go_back(self):
        if self.drawer_view == "vocab":
            self._return_to_lookup()
            return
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
        self.selectable_texts = []
        self.interacting = False

    def _show_badge(self, word: str, x: int, y: int, push_parent: bool = False):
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
            text="连锁查词" if push_parent else "查词",
            bg=t["pill_bg"],
            fg=t["accent"] if push_parent else t["fg"],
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

        def _on_lookup_click(_e):
            if push_parent:
                self._hide_badge()
                self._clear_drawer_selections()
                self._lookup_in_drawer(word, push_parent=True)
            else:
                self._open_word_from_badge(word)

        for w_item in (btn_lookup, lbl_main, lbl_hk):
            w_item.bind("<Enter>", lambda _e: _hover(btn_lookup, (lbl_main, lbl_hk), True))
            w_item.bind("<Leave>", lambda _e: _hover(btn_lookup, (lbl_main, lbl_hk), False))
            w_item.bind("<Button-1>", _on_lookup_click)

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

    def _prepare_drawer_shell(self, host_bounds):
        """Reuse or create the docked right-edge drawer window and return (win, panel, splitter, px, py, w, h)."""
        self._hide_badge()
        self.dock_bounds = host_bounds
        self.wrap_labels = []
        self.selectable_texts = []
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
        return win, panel, splitter, px, py, w, h

    def _fit_selectable_texts(self):
        """Recompute exact wrapped displayline height for every read-only selectable Text widget."""
        for txt in list(self.selectable_texts):
            try:
                if not txt.winfo_exists():
                    continue
                if txt.winfo_width() < 40:
                    continue
                dl = txt.count("1.0", "end", "displaylines")
                lines = int(dl[0]) if isinstance(dl, tuple) else int(dl or 1)
                lines = max(1, lines)
                if int(txt.cget("height")) != lines:
                    txt.configure(height=lines)
            except Exception:
                pass

    def _bind_drawer_scroll_and_resize(self, win, canvas, body, body_window, splitter, px, py, w, h):
        """Attach bounded non-overscrolling mousewheel and right-anchored left-edge splitter resize."""
        def _sync_scrollregion(_e=None):
            if not canvas.winfo_exists() or not body.winfo_exists():
                return
            self._fit_selectable_texts()
            cw = max(220, canvas.winfo_width())
            ch = max(100, canvas.winfo_height())
            req_h = body.winfo_reqheight()
            canvas.configure(scrollregion=(0, 0, cw, max(ch, req_h)))
            if req_h <= ch:
                canvas.yview_moveto(0.0)

        def _on_canvas_configure(e):
            cw = max(220, e.width)
            canvas.itemconfig(body_window, width=cw)
            for lbl, pad in self.wrap_labels:
                try:
                    lbl.configure(wraplength=max(180, cw - pad))
                except Exception:
                    pass
            win.after_idle(_sync_scrollregion)

        canvas.bind("<Configure>", _on_canvas_configure)
        body.bind("<Configure>", _sync_scrollregion)

        def _on_mousewheel(e):
            if not canvas.winfo_exists() or not body.winfo_exists():
                return "break"
            view_h = canvas.winfo_height()
            content_h = body.winfo_reqheight()
            # Lock scroll completely when all content fits in viewport (prevents blank gap at top!)
            if content_h <= view_h + 2:
                canvas.yview_moveto(0.0)
                return "break"
            first, last = canvas.yview()
            step = int(-1 * (e.delta / 120))
            if step == 0:
                step = -1 if e.delta > 0 else 1
            if step < 0 and first <= 0.0:
                canvas.yview_moveto(0.0)
                return "break"
            if step > 0 and last >= 1.0:
                return "break"
            canvas.yview_scroll(step, "units")
            if canvas.yview()[0] < 0.0:
                canvas.yview_moveto(0.0)
            return "break"

        win.bind("<MouseWheel>", _on_mousewheel)
        for txt in list(self.selectable_texts):
            try:
                txt.bind("<MouseWheel>", _on_mousewheel)
            except Exception:
                pass

        # Left-edge splitter drag to resize drawer width seamlessly (anchored to right edge!)
        right_anchor = px + w
        rs = {"x0": 0, "w0": w}

        def _start_split(e):
            self.interacting = True
            rs["x0"] = e.x_root
            rs["w0"] = win.winfo_width()

        def _drag_split(e):
            nw = max(self.MIN_W, min(self.MAX_W, rs["w0"] + (rs["x0"] - e.x_root)))
            nx = max(0, right_anchor - nw)
            self.drawer_w = nw
            win.geometry(f"{nw}x{h}+{nx}+{py}")
            win.update_idletasks()
            self._fit_selectable_texts()
            self.drawer_rect = (nx, py, nx + nw, py + h)

        def _end_split(_e):
            self.interacting = False
            w_save = self.drawer_w
            _sync_scrollregion()
            threading.Thread(
                target=lambda: self.bridge.save_drawer_width(w_save),
                daemon=True,
            ).start()

        splitter.bind("<ButtonPress-1>", _start_split)
        splitter.bind("<B1-Motion>", _drag_split)
        splitter.bind("<ButtonRelease-1>", _end_split)

        win.geometry(f"{w}x{h}+{px}+{py}")
        win.update_idletasks()
        # Trigger exact post-layout height fit for all selectable Text widgets
        win.after(12, _sync_scrollregion)
        canvas.yview_moveto(0.0)

        self.drawer_win = win
        self.drawer_rect = (px, py, px + w, py + h)

    def _show_vocab_drawer(self, host_bounds=None):
        """Render the built-in Vocabulary Book (收藏夹) view inside the docked right drawer."""
        self.drawer_view = "vocab"
        t = self.theme
        win, panel, splitter, px, py, w, h = self._prepare_drawer_shell(host_bounds or self.dock_bounds)

        # ===== 1. Header Bar =====
        header = tk.Frame(panel, bg=t["bg"], padx=14, pady=9)
        header.pack(side="top", fill="x")

        if self.current_data:
            tk.Button(
                header,
                text="← 查词",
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
                command=self._return_to_lookup,
            ).pack(side="left", padx=(0, 8))

        tk.Label(
            header,
            text=f"★ 收藏本 ({len(self.vocab_items)})",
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

        tk.Frame(panel, bg=t["border"], height=1).pack(side="top", fill="x")

        # ===== 2. Filter Input Bar =====
        filter_bar = tk.Frame(panel, bg=t["bg"], padx=14, pady=9)
        filter_bar.pack(side="top", fill="x")

        filter_var = tk.StringVar(value=self.vocab_filter)
        input_border = tk.Frame(filter_bar, bg=t["pill_border"], padx=1, pady=1)
        input_border.pack(side="left", fill="x", expand=True)
        entry = tk.Entry(
            input_border,
            textvariable=filter_var,
            bg=t["input_bg"],
            fg=t["fg"],
            insertbackground=t["fg"],
            relief="flat",
            bd=0,
            highlightthickness=0,
            font=("Microsoft YaHei UI", 9),
        )
        entry.pack(fill="x", expand=True, padx=7, pady=5)

        def _apply_filter(_e=None):
            self.vocab_filter = filter_var.get().strip()
            self._show_vocab_drawer(self.dock_bounds)

        tk.Button(
            filter_bar,
            text="筛选",
            bg=t["accent"],
            fg="#ffffff",
            activebackground="#1d4ed8",
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=11,
            pady=4,
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            command=_apply_filter,
        ).pack(side="right", padx=(8, 0))
        entry.bind("<Return>", _apply_filter)

        # ===== 3. Scrollable Vocab List =====
        body_wrap = tk.Frame(panel, bg=t["bg"])
        body_wrap.pack(side="top", fill="both", expand=True)

        canvas = tk.Canvas(body_wrap, bg=t["bg"], highlightthickness=0, bd=0)
        scrollbar = tk.Scrollbar(body_wrap, orient="vertical", command=canvas.yview)
        body = tk.Frame(canvas, bg=t["bg"], padx=14, pady=6)
        body_window = canvas.create_window((0, 0), window=body, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        init_wrap = max(220, w - 76)
        q_low = self.vocab_filter.lower()
        filtered = [
            it for it in (self.vocab_items or [])
            if not q_low
            or q_low in str(it.get("word") or "").lower()
            or q_low in str(it.get("display") or "").lower()
            or q_low in str(it.get("summary") or "").lower()
            or q_low in str(it.get("domain") or "").lower()
        ]

        if not filtered:
            empty_msg = "没有匹配的收藏词汇" if q_low else "收藏本还是空的，查词时点右上角「☆ 收藏」即可加入"
            lbl = tk.Label(
                body,
                text=empty_msg,
                bg=t["card"],
                fg=t["muted"],
                font=("Microsoft YaHei UI", 9),
                padx=14,
                pady=18,
                anchor="w",
                justify="left",
                wraplength=init_wrap,
            )
            lbl.pack(fill="x", pady=6)
            self.wrap_labels.append((lbl, 68))
        else:
            for item in filtered[:150]:
                w_key = item.get("word") or ""
                w_disp = item.get("display") or w_key
                w_sum = item.get("summary") or ""
                w_dom = item.get("domain") or ""

                card = tk.Frame(body, bg=t["card"], padx=11, pady=9)
                card.pack(fill="x", pady=(0, 8))

                top_row = tk.Frame(card, bg=t["card"])
                top_row.pack(fill="x")

                word_btn = tk.Button(
                    top_row,
                    text=w_disp,
                    bg=t["card"],
                    fg=t["fg"],
                    activebackground=t["accent_bg"],
                    activeforeground=t["accent"],
                    relief="flat",
                    bd=0,
                    padx=0,
                    pady=0,
                    font=("Segoe UI", 11, "bold"),
                    cursor="hand2",
                    anchor="w",
                    command=lambda kw=w_key: self._lookup_in_drawer(kw, push_parent=False),
                )
                word_btn.pack(side="left")

                if w_dom:
                    tk.Label(
                        top_row,
                        text=w_dom,
                        bg=t["accent_bg"],
                        fg=t["accent_fg"],
                        font=("Microsoft YaHei UI", 8),
                        padx=6,
                        pady=1,
                    ).pack(side="left", padx=(8, 0))

                def _remove_item(entry_obj=item):
                    def _rm():
                        try:
                            res = self.bridge.toggle_vocab(entry_obj)
                            items = res.get("vocab") if isinstance(res, dict) else []
                            if self.current_data and str(self.current_data.get("word") or "").lower() == str(entry_obj.get("word") or "").lower():
                                self.current_data["saved"] = False
                            self.events.put(("show_vocab", items or [], self.dock_bounds))
                        except Exception:
                            pass

                    threading.Thread(target=_rm, daemon=True).start()

                tk.Button(
                    top_row,
                    text="✕",
                    bg=t["card"],
                    fg=t["muted"],
                    activebackground=t["bg"],
                    activeforeground=t["fg"],
                    relief="flat",
                    bd=0,
                    padx=5,
                    font=("Segoe UI", 9),
                    cursor="hand2",
                    command=_remove_item,
                ).pack(side="right")

                tk.Button(
                    top_row,
                    text="▶",
                    bg=t["us_bg"],
                    fg=t["us_fg"],
                    activebackground=t["accent"],
                    activeforeground="#ffffff",
                    relief="flat",
                    bd=0,
                    padx=7,
                    pady=1,
                    font=("Segoe UI", 8, "bold"),
                    cursor="hand2",
                    command=lambda kw=w_key: self._play_accent(kw, "us"),
                ).pack(side="right", padx=(0, 6))

                if w_sum:
                    sum_lbl = tk.Label(
                        card,
                        text=w_sum,
                        bg=t["card"],
                        fg=t["fg2"],
                        font=("Microsoft YaHei UI", 9),
                        anchor="w",
                        justify="left",
                        wraplength=init_wrap,
                        cursor="hand2",
                    )
                    sum_lbl.pack(fill="x", pady=(4, 0))
                    sum_lbl.bind("<Button-1>", lambda _e, kw=w_key: self._lookup_in_drawer(kw, push_parent=False))
                    self.wrap_labels.append((sum_lbl, 66))

        self._bind_drawer_scroll_and_resize(win, canvas, body, body_window, splitter, px, py, w, h)

    def _show_drawer(self, data: dict, host_bounds=None):
        """
        Render a sleek borderless right-edge docked panel aligned pixel-perfectly
        to Antigravity's right panel slot, reusing the live window when open to avoid flicker.
        """
        self.drawer_view = "lookup"
        self.current_data = data
        t = self.theme
        win, panel, splitter, px, py, w, h = self._prepare_drawer_shell(host_bounds)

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
                if self.current_data:
                    self.current_data["saved"] = is_saved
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

        tk.Button(
            header,
            text="收藏本",
            bg=t["card"],
            fg=t["fg2"],
            activebackground=t["accent_bg"],
            activeforeground=t["accent"],
            relief="flat",
            bd=0,
            padx=8,
            pady=2,
            font=("Microsoft YaHei UI", 8, "bold"),
            cursor="hand2",
            command=self._open_vocab_view,
        ).pack(side="right", padx=(0, 6))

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
            """
            Render a seamless, borderless, read-only selectable Text widget that looks identical
            to a Label, supports mouse drag / double-click selection & Ctrl+C copy, and pops up
            an instant chain-lookup pill for any highlighted English term!
            """
            kwargs.pop("_pad", None)
            kwargs.pop("wraplength", None)
            kwargs.pop("anchor", None)
            kwargs.pop("justify", None)
            text_val = str(kwargs.pop("text", "") or "")
            bg_col = kwargs.pop("bg", t["bg"])
            fg_col = kwargs.pop("fg", t["fg"])
            font_val = kwargs.pop("font", ("Microsoft YaHei UI", 9))

            est_lines = max(1, text_val.count("\n") + max(1, len(text_val) // 24))
            txt = tk.Text(
                parent,
                bg=bg_col,
                fg=fg_col,
                font=font_val,
                wrap="word",
                bd=0,
                highlightthickness=0,
                padx=0,
                pady=0,
                height=min(16, est_lines),
                selectbackground=t["accent_border"],
                selectforeground=t["fg"],
                inactiveselectbackground=t["accent_border"],
                cursor="xterm",
                exportselection=False,
                **kwargs,
            )
            txt.insert("1.0", text_val)
            txt.configure(state="disabled")

            def _on_press(_e, widget=txt):
                self._hide_badge()
                self._clear_drawer_selections(except_widget=widget)

            def _on_select_release(e, widget=txt):
                def _check_sel():
                    try:
                        if not widget.winfo_exists() or not widget.tag_ranges("sel"):
                            return
                        raw = widget.get("sel.first", "sel.last")
                        cand = normalize_english_candidate(raw)
                        if not cand:
                            return
                        # Skip pill if user just highlighted the exact same headword already open
                        cur_w = str((self.current_data or {}).get("word") or "").lower()
                        if cand.lower() == cur_w:
                            return
                        self._show_badge(cand, e.x_root, e.y_root, push_parent=True)
                        threading.Thread(
                            target=lambda w_p=cand: self.bridge.prefetch_audio(w_p),
                            daemon=True,
                        ).start()
                    except Exception:
                        pass

                win.after(15, _check_sel)

            txt.bind("<ButtonPress-1>", _on_press, add="+")
            txt.bind("<ButtonRelease-1>", _on_select_release, add="+")
            txt.bind("<Double-Button-1>", _on_select_release, add="+")

            self.selectable_texts.append(txt)
            return txt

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

        # UK / US Audio Strip (auto-stack vertically when combined phonetics are long so neither button clips!)
        audio_wrap = tk.Frame(body, bg=t["bg"])
        audio_wrap.pack(fill="x", pady=(8, 12))

        uk_ipa = f" /{data['ukPhone']}/" if data.get("ukPhone") else ""
        us_ipa = f" /{data['usPhone']}/" if data.get("usPhone") else ""
        word_q = data.get("word") or ""
        stack_audio = (len(uk_ipa) + len(us_ipa)) > 22

        uk_btn = tk.Button(
            audio_wrap,
            text=f"英式 UK{uk_ipa}  ▶",
            bg=t["uk_bg"],
            fg=t["uk_fg"],
            activebackground=t["accent"],
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=11,
            pady=6,
            anchor="w",
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            command=lambda: self._play_accent(word_q, "uk"),
        )
        us_btn = tk.Button(
            audio_wrap,
            text=f"美式 US{us_ipa}  ▶",
            bg=t["us_bg"],
            fg=t["us_fg"],
            activebackground=t["accent"],
            activeforeground="#ffffff",
            relief="flat",
            bd=0,
            padx=11,
            pady=6,
            anchor="w",
            font=("Microsoft YaHei UI", 9, "bold"),
            cursor="hand2",
            command=lambda: self._play_accent(word_q, "us"),
        )
        if stack_audio:
            uk_btn.pack(fill="x", pady=(0, 6))
            us_btn.pack(fill="x")
        else:
            uk_btn.pack(side="left", padx=(0, 8))
            us_btn.pack(side="left")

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
            chip_row = tk.Frame(chip_wrap, bg=t["accent_bg"])
            chip_row.pack(fill="x", pady=(0, 4))
            row_chars = 0
            for st in subs[:6]:
                tok = st.get("token") or ""
                gloss = (st.get("summary") or "")[:12]
                btn_lbl = f"{tok} · {gloss}" if gloss else tok
                est_len = len(tok) + len(gloss) * 2 + 4
                if row_chars > 0 and row_chars + est_len > 28:
                    chip_row = tk.Frame(chip_wrap, bg=t["accent_bg"])
                    chip_row.pack(fill="x", pady=(0, 4))
                    row_chars = 0
                tk.Button(
                    chip_row,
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
                ).pack(side="left", padx=(0, 6))
                row_chars += est_len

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

        self._bind_drawer_scroll_and_resize(win, canvas, body, body_window, splitter, px, py, w, h)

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
