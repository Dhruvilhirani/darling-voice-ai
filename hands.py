import base64
import ctypes
import datetime
import html as _html
import io
import os
import platform
import re
import shutil
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

from PIL import Image, ImageGrab

# Keep mouse coordinates aligned 1:1 with physical screenshot pixels on Windows DPI displays
try:
    ctypes.windll.user32.SetProcessDPIAware()
except Exception:
    pass

APP_DIR = Path(__file__).resolve().parent
NOTES_FILE = APP_DIR / "notes.txt"
SCREENSHOT_DIR = Path.home() / "Pictures" / "NovaAI"

APPS = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "brave": "brave",
    "opera": "opera",
    "notepad": "notepad",
    "calculator": "calc",
    "calc": "calc",
    "explorer": "explorer",
    "file explorer": "explorer",
    "files": "explorer",
    "paint": "mspaint",
    "vs code": "code",
    "vscode": "code",
    "visual studio code": "code",
    "code": "code",
    "terminal": "wt",
    "windows terminal": "wt",
    "cmd": "cmd",
    "command prompt": "cmd",
    "powershell": "powershell",
    "settings": "ms-settings:",
    "task manager": "taskmgr",
    "control panel": "control",
    "snipping tool": "snippingtool",
    "spotify": "spotify",
    "discord": "discord",
    "whatsapp": "whatsapp:",
    "word": "winword",
    "excel": "excel",
    "powerpoint": "powerpnt",
    "outlook": "outlook",
    "vlc": "vlc",
}

PROCESS_NAMES = {
    "chrome": "chrome",
    "google chrome": "chrome",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "firefox": "firefox",
    "brave": "brave",
    "opera": "opera",
    "notepad": "notepad",
    "calculator": "CalculatorApp",
    "calc": "CalculatorApp",
    "paint": "mspaint",
    "vs code": "Code",
    "vscode": "Code",
    "visual studio code": "Code",
    "code": "Code",
    "spotify": "Spotify",
    "discord": "Discord",
    "whatsapp": "WhatsApp",
    "word": "WINWORD",
    "excel": "EXCEL",
    "powerpoint": "POWERPNT",
    "outlook": "OUTLOOK",
    "vlc": "vlc",
    "task manager": "Taskmgr",
    "terminal": "WindowsTerminal",
    "windows terminal": "WindowsTerminal",
    "cmd": "cmd",
    "powershell": "powershell",
}

BROWSER_PROCESS_CANDIDATES = ("chrome", "msedge", "brave", "firefox", "opera")

VK_CODES = {
    "ctrl": 0x11,
    "control": 0x11,
    "shift": 0x10,
    "alt": 0x12,
    "win": 0x5B,
    "windows": 0x5B,
    "enter": 0x0D,
    "return": 0x0D,
    "esc": 0x1B,
    "escape": 0x1B,
    "tab": 0x09,
    "space": 0x20,
    "backspace": 0x08,
    "delete": 0x2E,
    "del": 0x2E,
    "insert": 0x2D,
    "up": 0x26,
    "down": 0x28,
    "left": 0x25,
    "right": 0x27,
    "home": 0x24,
    "end": 0x23,
    "pageup": 0x21,
    "pagedown": 0x22,
    "plus": 0xBB,
    "=": 0xBB,
    "minus": 0xBD,
    "-": 0xBD,
    "comma": 0xBC,
    ",": 0xBC,
    "period": 0xBE,
    ".": 0xBE,
    "slash": 0xBF,
    "/": 0xBF,
    "volume_mute": 0xAD,
    "volume_down": 0xAE,
    "volume_up": 0xAF,
    "media_next": 0xB0,
    "media_prev": 0xB1,
    "media_stop": 0xB2,
    "media_play_pause": 0xB3,
    "printscreen": 0x2C,
    "f1": 0x70,
    "f2": 0x71,
    "f3": 0x72,
    "f4": 0x73,
    "f5": 0x74,
    "f6": 0x75,
    "f7": 0x76,
    "f8": 0x77,
    "f9": 0x78,
    "f10": 0x79,
    "f11": 0x7A,
    "f12": 0x7B,
}

# Only block truly catastrophic OS-wiping commands
CATASTROPHIC_PATTERNS = [
    r"\bformat-volume\b",
    r"\bformat\s+[a-z]:",
    r"\bdiskpart\b",
    r"\bremove-item\b.*(?:c:\\windows|c:\\system32|c:\\\s*['\"]?\s*$)",
    r"\brmdir\b.*(?:/s).*c:\\(?:windows|system32|\s*$)",
    r"\bdel\b.*(?:/s).*c:\\(?:windows|system32)",
    r"\bbcdedit\b",
]

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
KEYEVENTF_KEYUP = 0x0002


class _POINT(ctypes.Structure):
    _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]


def _vk_for_token(token: str) -> int | None:
    t = token.strip().lower()
    if t in VK_CODES:
        return VK_CODES[t]
    if len(t) == 1 and t.isalnum():
        return ord(t.upper())
    return None


def _press_vk(vk_code: int, times: int = 1) -> None:
    user32 = ctypes.windll.user32
    for _ in range(max(1, min(times, 25))):
        user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.015)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.015)


def _get_active_window_title() -> str:
    try:
        user32 = ctypes.windll.user32
        hwnd = user32.GetForegroundWindow()
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return ""


def _focus_browser_if_needed() -> str:
    """If Nova AI or the desktop has focus, bring the user's open browser window to the front."""
    title = _get_active_window_title().lower()
    browser_hints = ("chrome", "edge", "firefox", "brave", "opera", "youtube", "google")
    if title and title not in ("darling", "baby ai", "nova ai") and any(h in title for h in browser_hints):
        return title

    # Bring a running browser window to the foreground using Win32 WScript.Shell AppActivate / EnumWindows
    user32 = ctypes.windll.user32
    found_hwnds: list[int] = []

    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        win_title = buf.value.lower()
        if any(h in win_title for h in ("google chrome", "microsoft​ edge", "microsoft edge", "mozilla firefox", "brave", "opera")):
            found_hwnds.append(hwnd)
            return False
        return True

    user32.EnumWindows(EnumProc(_cb), 0)
    if found_hwnds:
        _activate_hwnd(found_hwnds[0])
        time.sleep(0.12)
        return _get_active_window_title()
    return title


def _resolve_path(raw_path: str) -> Path:
    cleaned = (raw_path or "").strip()
    home = Path.home()
    if not cleaned:
        return home / "Desktop"
    low = cleaned.lower().replace("\\", "/")
    shortcuts = {
        "desktop": home / "Desktop",
        "documents": home / "Documents",
        "downloads": home / "Downloads",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
        "home": home,
    }
    for key, base in shortcuts.items():
        if low == key:
            return base
        if low.startswith(key + "/"):
            return base / cleaned[len(key) + 1 :]
    p = Path(os.path.expandvars(os.path.expanduser(cleaned)))
    if not p.is_absolute():
        p = home / "Desktop" / p
    return p


def _set_clipboard_text(text: str) -> None:
    """Fast, Unicode-safe Win32 clipboard copy with PowerShell fallback."""
    try:
        ps_text = text.replace("'", "''")
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Set-Clipboard -Value '{ps_text}'"],
            check=True,
            creationflags=NO_WINDOW,
            timeout=5,
        )
    except Exception:
        subprocess.run(["clip"], input=text, text=True, check=True, creationflags=NO_WINDOW)


def open_app(app_name: str) -> str:
    """Open a Windows application by name or executable."""
    key = app_name.lower().strip()
    target = APPS.get(key, app_name.strip())
    try:
        if target.endswith(":"):
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", f"Start-Process '{target}'"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=NO_WINDOW,
            )
        return f"Opened {app_name}."
    except Exception as exc:
        return f"Could not open {app_name}: {exc}"


def close_app(app_name: str = "current") -> str:
    """Close a running app by name, or close the active window when app_name is 'current'."""
    key = (app_name or "current").lower().strip()
    if key in ("current", "active", "window", "this", "this window", "active window"):
        title = _get_active_window_title()
        if title.lower() in ("darling", "baby ai", "nova ai"):
            return "Focused window is Darling itself; say 'shut down' to close it."
        press_hotkey("alt+f4")
        return f"Closed window: {title or 'active window'}."

    proc_name = PROCESS_NAMES.get(key, key.replace(".exe", ""))
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", f"Stop-Process -Name '{proc_name}' -Force -ErrorAction Stop"],
            capture_output=True,
            text=True,
            timeout=8,
            creationflags=NO_WINDOW,
        )
        if proc.returncode == 0:
            return f"Closed {app_name}."
        return f"Could not find a running app named {app_name}."
    except Exception as exc:
        return f"Could not close {app_name}: {exc}"


def press_hotkey(hotkey: str) -> str:
    """Press a keyboard shortcut or single key (e.g. 'ctrl+w', 'ctrl+t', 'alt+tab', 'enter', 'f5')."""
    if not hotkey or not hotkey.strip():
        return "No hotkey provided."
    raw = hotkey.strip().lower()
    # Support literal '+' like 'ctrl++'
    raw = raw.replace("ctrl++", "ctrl+plus").replace("++", "+plus")
    tokens = [tok.strip() for tok in raw.split("+") if tok.strip()]
    vks = []
    for tok in tokens:
        vk = _vk_for_token(tok)
        if vk is None:
            return f"Unsupported key: {tok}"
        vks.append(vk)

    user32 = ctypes.windll.user32
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
        time.sleep(0.02)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)
    return f"Pressed {hotkey}."


def browser_action(action: str, url: str = "", query: str = "", site: str = "google", tab_number: int = 1) -> str:
    """Control browser tabs, navigation, URLs, and web searches."""
    act = (action or "").lower().strip()

    if act == "open_url":
        cleaned = (url or "").strip()
        if not cleaned:
            return "No URL provided."
        if not re.match(r"^https?://", cleaned, re.IGNORECASE):
            cleaned = "https://" + cleaned
        webbrowser.open(cleaned)
        return f"Opened {cleaned}."

    if act == "search":
        q = urllib.parse.quote_plus((query or "").strip())
        site_key = (site or "google").lower().strip()
        templates = {
            "google": f"https://www.google.com/search?q={q}",
            "youtube": f"https://www.youtube.com/results?search_query={q}",
            "wikipedia": f"https://en.wikipedia.org/wiki/Special:Search?search={q}",
            "github": f"https://github.com/search?q={q}",
            "maps": f"https://www.google.com/maps/search/{q}",
            "amazon": f"https://www.amazon.com/s?k={q}",
            "spotify": f"https://open.spotify.com/search/{q}",
        }
        target_url = templates.get(site_key, templates["google"])
        webbrowser.open(target_url)
        return f"Searching {site_key} for {query}."

    # Tab & navigation shortcuts always make sure the browser window has focus first
    _focus_browser_if_needed()

    hotkeys = {
        "close_tab": "ctrl+w",
        "close_window": "ctrl+shift+w",
        "close_all_tabs": "ctrl+shift+w",
        "new_tab": "ctrl+t",
        "reopen_tab": "ctrl+shift+t",
        "next_tab": "ctrl+tab",
        "prev_tab": "ctrl+shift+tab",
        "first_tab": "ctrl+1",
        "last_tab": "ctrl+9",
        "incognito": "ctrl+shift+n",
        "task_view": "win+tab",
        "refresh": "f5",
        "reload": "f5",
        "back": "alt+left",
        "forward": "alt+right",
        "history": "ctrl+h",
        "downloads": "ctrl+j",
        "bookmarks": "ctrl+shift+o",
        "address_bar": "ctrl+l",
        "fullscreen": "f11",
        "zoom_in": "ctrl+plus",
        "zoom_out": "ctrl+minus",
        "zoom_reset": "ctrl+0",
        "find": "ctrl+f",
    }

    if act == "duplicate_tab":
        press_hotkey("ctrl+l")
        time.sleep(0.05)
        press_hotkey("alt+enter")
        return "Duplicated current tab."

    if act == "task_view":
        return _open_task_view()

    if act == "tab_search":
        press_hotkey("ctrl+shift+a")
        return "Opened browser tab search."

    if act in hotkeys:
        press_hotkey(hotkeys[act])
        return f"Done: {act.replace('_', ' ')}."

    if act == "switch_tab_number":
        n = max(1, min(int(tab_number or 1), 9))
        press_hotkey(f"ctrl+{n}")
        return f"Switched to tab {n}."

    return f"Unknown browser action: {action}"


def search_web(query: str, site: str = "google") -> str:
    """Backwards-compatible wrapper for searching the web."""
    return browser_action("search", query=query, site=site)


def type_text(text: str, press_enter: bool = False) -> str:
    """Type text into the currently focused window using the clipboard for speed and accuracy."""
    if not text:
        return "No text provided."
    try:
        _set_clipboard_text(text)
        time.sleep(0.05)
        press_hotkey("ctrl+v")
        if press_enter:
            time.sleep(0.04)
            press_hotkey("enter")
        return f"Typed text ({len(text)} characters)."
    except Exception as exc:
        return f"Could not type text: {exc}"


_last_screen_size = (1920, 1200)
_last_image_size = (1024, 640)


def mouse_action(
    action: str,
    x: int = -1,
    y: int = -1,
    scroll_amount: int = -5,
    coord_space: str = "normalized",
) -> str:
    """Move, click, double-click, right-click, scroll, or get cursor position.

    Default coord_space='normalized' maps Gemini's native 0..1000 grid directly to
    exact physical DPI monitor pixels — zero math mistakes or aspect-ratio drift!
    """
    act = (action or "").lower().strip()
    user32 = ctypes.windll.user32
    try:
        if act == "position":
            pt = _POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            return f"Cursor at ({pt.x}, {pt.y})."
        if x >= 0 and y >= 0:
            _dismiss_task_view_if_open()
            sw, sh = user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
            if coord_space == "screen":
                real_x, real_y = int(x), int(y)
            else:
                # Always use 0..1000 normalized grid (Gemini's native coordinate system!)
                real_x = int(round((float(x) / 1000.0) * sw))
                real_y = int(round((float(y) / 1000.0) * sh))
            real_x = max(0, min(real_x, sw - 1))
            real_y = max(0, min(real_y, sh - 1))
            user32.SetCursorPos(real_x, real_y)
            time.sleep(0.06)
        if act == "move":
            return "Moved the mouse."
        if act == "click":
            user32.mouse_event(0x0002, 0, 0, 0, 0)
            user32.mouse_event(0x0004, 0, 0, 0, 0)
            return "Clicked."
        if act == "double_click":
            for _ in range(2):
                user32.mouse_event(0x0002, 0, 0, 0, 0)
                user32.mouse_event(0x0004, 0, 0, 0, 0)
                time.sleep(0.06)
            return "Double clicked."
        if act == "right_click":
            user32.mouse_event(0x0008, 0, 0, 0, 0)
            user32.mouse_event(0x0010, 0, 0, 0, 0)
            return "Right clicked."
        if act == "scroll":
            delta = int(scroll_amount or -5) * 120
            user32.mouse_event(0x0800, 0, 0, delta, 0)
            return f"Scrolled {'up' if scroll_amount > 0 else 'down'}."
        return f"Unknown mouse action: {action}"
    except Exception as exc:
        return f"Mouse error: {exc}"


_task_view_open = False


def _open_task_view() -> str:
    """Open Windows Task View visually using Shell.Application.WindowSwitcher() (reliable on Win 10/11)."""
    global _task_view_open
    _task_view_open = True
    try:
        subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(New-Object -ComObject Shell.Application).WindowSwitcher()"],
            timeout=5,
            creationflags=NO_WINDOW,
        )
        return "Showing all open windows on your screen."
    except Exception:
        press_hotkey("win+tab")
        return "Opened task view."


def _dismiss_task_view_if_open() -> None:
    global _task_view_open
    if _task_view_open:
        press_hotkey("escape")
        time.sleep(0.18)
        _task_view_open = False


def system_control(action: str, steps: int = 4, value: int = -1) -> str:
    """Control volume, media, brightness, screenshot, desktop, window switching, lock PC, and system info."""
    act = (action or "").lower().strip()

    if act in ("volume_up", "volume_down"):
        _press_vk(VK_CODES[act], times=max(1, min(int(steps or 4), 25)))
        return f"Volume {'up' if act == 'volume_up' else 'down'}."

    if act in ("volume_mute", "media_play_pause", "media_next", "media_prev", "media_stop"):
        _press_vk(VK_CODES[act], times=1)
        return f"Done: {act.replace('_', ' ')}."

    if act in ("brightness_up", "brightness_down", "set_brightness"):
        try:
            if act == "set_brightness" and 0 <= value <= 100:
                level = int(value)
                ps = f"(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,{level})"
            else:
                delta = 15 if act == "brightness_up" else -15
                ps = (
                    "$b=(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightness).CurrentBrightness; "
                    f"$n=[Math]::Max(5,[Math]::Min(100,$b+({delta}))); "
                    "(Get-WmiObject -Namespace root/WMI -Class WmiMonitorBrightnessMethods).WmiSetBrightness(1,$n); $n"
                )
            p = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True, timeout=8, creationflags=NO_WINDOW)
            return f"Brightness updated ({p.stdout.strip()}%)." if p.returncode == 0 else "Brightness control isn't supported on this display."
        except Exception as exc:
            return f"Brightness error: {exc}"

    if act == "minimize_all" or act == "show_desktop":
        press_hotkey("win+d")
        return "Showing desktop."

    if act == "switch_window":
        press_hotkey("alt+tab")
        return "Switched windows."

    if act == "task_view":
        return _open_task_view()

    quick_sys_hotkeys = {
        "maximize_window": ("win+up", "Maximized window."),
        "minimize_window": ("win+down", "Minimized window."),
        "minimize_all": ("win+d", "Showing desktop."),
        "show_desktop": ("win+d", "Showing desktop."),
        "snap_left": ("win+left", "Snapped window left."),
        "snap_right": ("win+right", "Snapped window right."),
        "snap_layouts": ("win+z", "Opened snap layouts."),
        "task_manager": ("ctrl+shift+esc", "Opened Task Manager."),
        "clipboard_history": ("win+v", "Opened clipboard history."),
        "file_explorer": ("win+e", "Opened File Explorer."),
        "open_settings": ("win+i", "Opened Settings."),
        "windows_search": ("win+s", "Opened Windows search."),
        "quick_settings": ("win+a", "Opened quick settings."),
        "notifications": ("win+n", "Opened notifications."),
        "run_dialog": ("win+r", "Opened Run dialog."),
        "emoji_picker": ("win+period", "Opened emoji picker."),
        "new_desktop": ("ctrl+win+d", "Created a new desktop."),
        "next_desktop": ("ctrl+win+right", "Switched to next desktop."),
        "prev_desktop": ("ctrl+win+left", "Switched to previous desktop."),
        "close_desktop": ("ctrl+win+f4", "Closed current desktop."),
    }
    if act in quick_sys_hotkeys:
        hk, msg = quick_sys_hotkeys[act]
        press_hotkey(hk)
        return msg

    if act == "screenshot":
        res = see_screen(save=True)
        return f"Screenshot saved to {res.get('path', 'Pictures/NovaAI')}." if res.get("ok") else res.get("error", "Screenshot failed.")

    if act == "lock_pc":
        ctypes.windll.user32.LockWorkStation()
        return "Locked your PC."

    if act == "get_system_info":
        usage = shutil.disk_usage(Path.home())
        free_gb = round(usage.free / (1024**3), 1)
        total_gb = round(usage.total / (1024**3), 1)
        bat = ""
        try:
            p = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Battery).EstimatedChargeRemaining"],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=NO_WINDOW,
            )
            if p.stdout.strip():
                bat = f", battery {p.stdout.strip()}%"
        except Exception:
            pass
        return f"{platform.system()} {platform.release()}, {free_gb} GB free of {total_gb} GB{bat}."

    return f"Unknown system action: {action}"


def manage_files(action: str, path: str = "Desktop", content: str = "", dest: str = "") -> str:
    """List, read, write, append, mkdir, rename/move, copy, open, or delete files and folders."""
    act = (action or "").lower().strip()
    target = _resolve_path(path)
    try:
        if act == "list":
            if not target.exists():
                return f"Path not found: {target}"
            items = [f"{'[D]' if e.is_dir() else '[F]'} {e.name}" for e in sorted(target.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))[:40]]
            return f"{target} ({len(items)} items): " + ", ".join(items)
        if act == "read":
            if not target.is_file():
                return f"File not found: {target}"
            return target.read_text(encoding="utf-8", errors="replace")[:3500]
        if act == "write":
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return f"Saved file: {target}"
        if act == "append":
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("a", encoding="utf-8") as f:
                f.write(content)
            return f"Appended to: {target}"
        if act == "mkdir":
            target.mkdir(parents=True, exist_ok=True)
            return f"Created folder: {target}"
        if act in ("move", "rename"):
            dst = _resolve_path(dest)
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(target), str(dst))
            return f"Moved {target} to {dst}"
        if act == "copy":
            dst = _resolve_path(dest)
            dst.parent.mkdir(parents=True, exist_ok=True)
            if target.is_dir():
                shutil.copytree(str(target), str(dst), dirs_exist_ok=True)
            else:
                shutil.copy2(str(target), str(dst))
            return f"Copied {target} to {dst}"
        if act == "open":
            os.startfile(str(target))  # type: ignore[attr-defined]
            return f"Opened {target}"
        if act == "delete":
            if not target.exists():
                return f"Path not found: {target}"
            if target in (Path.home(), Path("C:\\"), Path("C:\\Windows")):
                return "Refused to delete a critical system folder."
            if target.is_dir():
                shutil.rmtree(target)
            else:
                target.unlink()
            return f"Deleted: {target}"
        return f"Unknown file action: {action}"
    except Exception as exc:
        return f"File error: {exc}"


def clipboard_action(action: str, text: str = "") -> str:
    """Copy text to the clipboard or read what's currently copied."""
    act = (action or "").lower().strip()
    try:
        if act == "copy":
            _set_clipboard_text(text)
            return f"Copied {len(text)} characters to clipboard."
        if act == "get":
            p = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard"],
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=NO_WINDOW,
            )
            return (p.stdout or "").strip()[:3000] or "(clipboard is empty)"
        return f"Unknown clipboard action: {action}"
    except Exception as exc:
        return f"Clipboard error: {exc}"


def run_powershell(command: str) -> str:
    """Run any Windows PowerShell command for general PC automation."""
    cmd = (command or "").strip()
    if not cmd:
        return "No command provided."
    for pat in CATASTROPHIC_PATTERNS:
        if re.search(pat, cmd, re.IGNORECASE):
            return "Blocked: that command would dangerously wipe critical Windows system data."
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=25,
            creationflags=NO_WINDOW,
        )
        out = (proc.stdout or "").strip()
        err = (proc.stderr or "").strip()
        if proc.returncode == 0:
            return out[:2500] if out else "Command completed."
        return f"Error ({proc.returncode}): {(err or out)[:1500]}"
    except subprocess.TimeoutExpired:
        return "Command timed out after 25 seconds."
    except Exception as exc:
        return f"PowerShell error: {exc}"


def see_screen(save: bool = False) -> dict[str, Any]:
    """Capture the live Windows screen so Gemini can visually see what's open and click accurately."""
    try:
        img = ImageGrab.grab()
        width, height = img.size
        active_window = _get_active_window_title()
        saved_path = ""
        if save:
            SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
            stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            out_path = SCREENSHOT_DIR / f"nova_{stamp}.png"
            img.save(out_path)
            saved_path = str(out_path)

        global _last_screen_size, _last_image_size
        preview = img.convert("RGB")
        max_w = 1024
        if preview.width > max_w:
            ratio = max_w / float(preview.width)
            preview = preview.resize((max_w, int(preview.height * ratio)), Image.Resampling.LANCZOS)
        _last_screen_size = (width, height)
        _last_image_size = (preview.width, preview.height)
        buf = io.BytesIO()
        preview.save(buf, format="JPEG", quality=60)
        b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        return {
            "ok": True,
            "screen_width": width,
            "screen_height": height,
            "image_width": preview.width,
            "image_height": preview.height,
            "active_window": active_window,
            "click_instructions": (
                "COORDINATES: Pass x and y on a 0..1000 normalized grid "
                "(0,0 = top-left, 500,500 = center, 1000,1000 = bottom-right) "
                "using mouse_action(action='click', x=..., y=...). Python converts it to exact pixels automatically."
            ),
            "path": saved_path,
            "_image_b64": b64,
            "_image_mime": "image/jpeg",
        }
    except Exception as exc:
        return {"ok": False, "error": f"Could not capture screen: {exc}"}


def _enum_visible_windows() -> list[tuple[int, str]]:
    """Return list of (hwnd, title) for visible user application windows."""
    user32 = ctypes.windll.user32
    skip_titles = {
        "",
        "darling",
        "baby ai",
        "nova ai",
        "program manager",
        "windows input experience",
        "microsoft text input application",
        "settings",
    }
    windows: list[tuple[int, str]] = []
    EnumProc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def _cb(hwnd, _lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        length = user32.GetWindowTextLengthW(hwnd)
        if length <= 0:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        title = buf.value.strip()
        if title.lower() in skip_titles:
            return True
        windows.append((int(hwnd), title))
        return True

    user32.EnumWindows(EnumProc(_cb), 0)
    return windows


# Track the last numbered list of windows shown so "open the first one" / "open the second app" works!
_last_windows_cache: list[tuple[int, str]] = []
_last_windows_time: float = 0.0


def _activate_hwnd(hwnd: int) -> None:
    """Reliably close Task View (if open) and bring hwnd to the front on Windows 10/11."""
    _dismiss_task_view_if_open()
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    # Brief Alt tap unlocks SetForegroundWindow when called from a background process
    user32.keybd_event(0x12, 0, 0, 0)
    user32.keybd_event(0x12, 0, KEYEVENTF_KEYUP, 0)
    fg_hwnd = user32.GetForegroundWindow()
    cur_tid = kernel32.GetCurrentThreadId()
    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None)
    if fg_tid and fg_tid != cur_tid:
        user32.AttachThreadInput(fg_tid, cur_tid, True)
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)
        user32.AttachThreadInput(fg_tid, cur_tid, False)
    else:
        user32.BringWindowToTop(hwnd)
        user32.SetForegroundWindow(hwnd)


def list_open_windows() -> str:
    """List every visible open window and active tab title currently running on the PC (numbered)."""
    global _last_windows_cache, _last_windows_time
    wins = _enum_visible_windows()
    _last_windows_cache = wins
    _last_windows_time = time.time()
    if not wins:
        return "No visible app windows are open right now."
    short_names = [f"{i + 1}. {title[:38]}" for i, (_, title) in enumerate(wins[:8])]
    more = f", and {len(wins) - 8} more" if len(wins) > 8 else ""
    return f"You have {len(wins)} open windows: " + "; ".join(short_names) + more + "."


def switch_to_window_number(number: int) -> str:
    """Switch to open window #number (1-based) from the latest window list."""
    global _last_windows_cache, _last_windows_time
    wins = _last_windows_cache if (_last_windows_cache and (time.time() - _last_windows_time) < 60) else _enum_visible_windows()
    _last_windows_cache = wins
    _last_windows_time = time.time()
    idx = int(number) - 1
    if not wins:
        return "No open windows found."
    if idx < 0 or idx >= len(wins):
        return f"Only {len(wins)} windows are open right now."
    hwnd, title = wins[idx]
    _activate_hwnd(hwnd)
    return f"Opened window {number}: {title[:38]}."


def open_taskbar_app(number: int) -> str:
    """Open or switch to pinned Windows taskbar app #1-#9 using Win+Number."""
    n = max(1, min(int(number or 1), 9))
    press_hotkey(f"win+{n}")
    return f"Opened taskbar app {n}."


def _desktop_count() -> int:
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\VirtualDesktops") as k:
            raw, _ = winreg.QueryValueEx(k, "VirtualDesktopIDs")
            # Each desktop GUID is 16 bytes
            return max(1, len(raw) // 16)
    except Exception:
        return 1


def virtual_desktop_action(action: str, desktop_number: int = 1) -> str:
    """Switch, create, or close Windows Virtual Desktops (Desktop 1, 2, 3...)."""
    act = (action or "").lower().strip()
    if act == "new":
        press_hotkey("ctrl+win+d")
        return "Created a new desktop."
    if act == "next":
        press_hotkey("ctrl+win+right")
        return "Switched to the next desktop."
    if act == "prev":
        press_hotkey("ctrl+win+left")
        return "Switched to the previous desktop."
    if act == "close":
        press_hotkey("ctrl+win+f4")
        return "Closed the current desktop."
    if act == "goto":
        target = max(1, min(int(desktop_number or 1), 9))
        count = _desktop_count()
        created = False
        while count < target:
            press_hotkey("ctrl+win+d")
            time.sleep(0.25)
            count += 1
            created = True
        if created:
            return f"Created and opened desktop {target}."
        # Step to Desktop 1 first, then step right to target
        for _ in range(max(1, count - 1)):
            press_hotkey("ctrl+win+left")
            time.sleep(0.08)
        for _ in range(target - 1):
            press_hotkey("ctrl+win+right")
            time.sleep(0.08)
        return f"Opened desktop {target}."
    return f"Unknown desktop action: {action}"


def recently_listed_windows() -> bool:
    return (_task_view_open or bool(_last_windows_cache)) and (time.time() - _last_windows_time) < 60


def switch_to_window(name: str) -> str:
    """Bring an already-open window matching 'name' (or fuzzy word match) to the front."""
    target = (name or "").strip().lower()
    if not target:
        return "Tell me which window to switch to."
    wins = _enum_visible_windows()
    # 1. Exact substring match
    match = next(((h, t) for h, t in wins if target in t.lower()), None)
    # 2. Compact alphanumeric match (handles 'speech through a' -> 'Speechthrough AI')
    if not match:
        compact_target = re.sub(r"[^a-z0-9]", "", target)
        if len(compact_target) >= 3:
            match = next(
                ((h, t) for h, t in wins if compact_target in re.sub(r"[^a-z0-9]", "", t.lower())),
                None,
            )
    # 3. Any significant word overlap
    if not match:
        words = [w for w in re.split(r"\W+", target) if len(w) >= 3]
        if words:
            best = max(
                wins,
                key=lambda ht: sum(1 for w in words if w in ht[1].lower()),
                default=None,
            )
            if best and any(w in best[1].lower() for w in words):
                match = best
    if not match:
        return f"I couldn't find an open window matching {name}."

    hwnd, title = match
    _activate_hwnd(hwnd)
    return f"Switched to {title[:40]}."


def fetch_webpage(url: str) -> str:
    """Fetch a public webpage and return clean visible text (e.g. creator's portfolio site)."""
    cleaned = (url or "").strip()
    if not cleaned:
        return "No URL provided."
    if not re.match(r"^https?://", cleaned, re.IGNORECASE):
        cleaned = "https://" + cleaned
    try:
        req = urllib.request.Request(cleaned, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=10).read().decode("utf-8", errors="replace")
        text = re.sub(r"<(script|style)[^>]*>[\s\S]*?</\1>", " ", raw, flags=re.IGNORECASE)
        text = re.sub(r"<[^>]+>", "\n", text)
        text = _html.unescape(text)
        lines = [ln.strip() for ln in text.splitlines() if len(ln.strip()) > 1]
        seen: set[str] = set()
        unique = []
        for ln in lines:
            if ln not in seen:
                seen.add(ln)
                unique.append(ln)
        return "\n".join(unique)[:3200]
    except Exception as exc:
        return f"Could not fetch webpage: {exc}"


def get_time() -> str:
    now = datetime.datetime.now()
    return f"It is {now.strftime('%I:%M %p')} on {now.strftime('%A, %B %d, %Y')}."


def save_note(text: str) -> str:
    with NOTES_FILE.open("a", encoding="utf-8") as f:
        f.write(f"- {text.strip()}\n")
    return f"Saved your note: {text.strip()}"


def read_notes() -> str:
    if not NOTES_FILE.exists():
        return "You don't have any saved notes yet."
    content = NOTES_FILE.read_text(encoding="utf-8").strip()
    return content or "You don't have any saved notes yet."


def clear_notes() -> str:
    NOTES_FILE.write_text("", encoding="utf-8")
    return "Cleared all notes."
