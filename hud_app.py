"""D.A.R.L.I.N.G. Mark-X GPU-Accelerated Holographic HUD backend & voice controller."""

from __future__ import annotations

import base64
import ctypes
import datetime
import hmac
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
import traceback
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

# Single-instance Windows mutex so launching twice NEVER creates double voice
_MUTEX_HANDLE = ctypes.windll.kernel32.CreateMutexW(None, False, "Local\\DarlingHUD_SingleInstance_Mutex")
if ctypes.windll.kernel32.GetLastError() == 183:  # ERROR_ALREADY_EXISTS
    sys.exit(0)

from brain import ask_brain, chime
from ears import listen, set_language
from hands import _enum_visible_windows, press_hotkey, see_screen, switch_to_window, switch_to_window_number, system_control, type_text
from memory import load_memory
from mouth import speak, stop_speaking, warmup

APP_DIR = Path(__file__).resolve().parent
HUD_HTML = APP_DIR / "hud" / "index.html"
MOBILE_HTML = APP_DIR / "hud" / "mobile.html"
REMOTE_CFG = APP_DIR / ".remote_config.json"
HUD_PROFILE = APP_DIR / ".hud_profile"
LOG_FILE = APP_DIR / "nova_log.txt"
PORT = 8790
HUD_URL = f"http://127.0.0.1:{PORT}"


def _load_or_create_remote_pin() -> str:
    """Load the saved 6-digit phone remote PIN from .remote_config.json (gitignored), or create one."""
    if REMOTE_CFG.exists():
        try:
            data = json.loads(REMOTE_CFG.read_text(encoding="utf-8"))
            pin = str(data.get("pin", "")).strip()
            if len(pin) == 6 and pin.isdigit():
                return pin
        except Exception:
            pass
    pin = f"{secrets.randbelow(900000) + 100000}"
    REMOTE_CFG.write_text(json.dumps({"pin": pin}, indent=2), encoding="utf-8")
    return pin


def _get_lan_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


REMOTE_PIN = _load_or_create_remote_pin()
_remote_tokens: set[str] = set()
_failed_attempts: dict[str, list[float]] = {}
_auth_lock = threading.Lock()

SLEEP_PHRASES = ("go to sleep", "sleep mode", "take a nap", "સૂઈ જા", "સુઈ જા", "સૂઈ જાઓ", "સુઈ જાઓ")
SLEEP_EXACT = {"sleep", "ok sleep", "please sleep", "sleep now", "baby sleep", "nova sleep", "darling sleep", "good night", "goodnight", "ok good night", "શુભ રાત્રી"}

CANCEL_PHRASES = (
    "leave it",
    "leave that",
    "leave this",
    "never mind",
    "nevermind",
    "cancel it",
    "cancel that",
    "cancel the task",
    "cancel task",
    "forget it",
    "drop it",
    "skip it",
    "stop it",
    "stop that",
    "રહેવા દે",
    "રહેવા દો",
    "છોડી દે",
    "છોડી દો",
    "બંધ કર",
    "બંધ કરો",
)
CANCEL_EXACT = {"cancel", "leave", "stop", "abort"}

EXIT_EXACT = {
    "shut down darling",
    "shutdown darling",
    "close darling",
    "quit darling",
    "exit darling",
    "shut down baby",
    "shutdown baby",
    "close baby",
    "quit baby",
    "exit baby",
    "close app",
    "quit app",
    "goodbye darling",
    "bye darling",
    "shut down",
}

TYPING_START_EXACT = {
    "start typing",
    "typing mode",
    "dictation mode",
    "start dictation",
    "type what i say",
    "enable typing mode",
    "turn on typing mode",
}
TYPING_STOP_EXACT = {
    "stop typing",
    "exit typing mode",
    "stop dictation",
    "end dictation",
    "command mode",
    "disable typing mode",
    "turn off typing mode",
}

# Also catches clipped 'wake', 'hey darling', 'darling', and Gujarati 'જાગ' / 'જાગી જા' / 'ડાર્લિંગ'
WAKE_PATTERN = re.compile(r"\b(?:wake(?:\s*up)?(?:\s+darling)?|(?:hey|hi|ok|hello)\s+darling|darling)\b|જાગ(?:ી\s*જા)?|ડાર્લિંગ", re.IGNORECASE)

# Shared UI state served to the 60 FPS HTML5 HUD
_state_lock = threading.Lock()
_ui: dict[str, Any] = {
    "state": "sleeping",
    "status_text": "Awaiting voice command — Say 'Wake up' or 'Hey Darling'",
    "last_heard": "",
    "typing_mode": False,
    "ping_seq": 0,
    "feed": [
        [datetime.datetime.now().strftime("%H:%M"), "SYS", "Mark-X holographic core online"],
        [datetime.datetime.now().strftime("%H:%M"), "MEM", "PC basics & permanent brain loaded"],
        [datetime.datetime.now().strftime("%H:%M"), "MIC", "Acoustic sensor array ready"],
    ],
}

awake_flag = threading.Event()
_task_lock = threading.Lock()
_active_cancel: threading.Event | None = None
_active_thread: threading.Thread | None = None
_shared_ctx = {"prev_id": None}
_hud_proc: subprocess.Popen | None = None
_hud_lock = threading.Lock()

# Win32 telemetry structs
class _FILETIME(ctypes.Structure):
    _fields_ = [("dwLowDateTime", ctypes.c_ulong), ("dwHighDateTime", ctypes.c_ulong)]


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("sullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _SYSTEM_POWER_STATUS(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


_prev_cpu = {"idle": 0, "kernel": 0, "user": 0}
_cached_stats: dict[str, Any] = {
    "cpu_pct": 10,
    "ram_pct": 0,
    "ram_gb": "0/0GB",
    "disk_pct": 0,
    "disk_free": 0,
    "bat_pct": 100,
    "ac": True,
    "wins": 0,
    "mem_facts": 0,
    "mem_taught": 0,
    "net_ok": True,
}
_cached_wins: list[str] = []
_stats_ts = 0.0


def _refresh_stats() -> None:
    global _stats_ts, _cached_wins
    now = time.time()
    if now - _stats_ts < 2.0:
        return
    _stats_ts = now

    try:
        idle_ft, kern_ft, user_ft = _FILETIME(), _FILETIME(), _FILETIME()
        if ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle_ft), ctypes.byref(kern_ft), ctypes.byref(user_ft)):
            idle = (idle_ft.dwHighDateTime << 32) | idle_ft.dwLowDateTime
            kern = (kern_ft.dwHighDateTime << 32) | kern_ft.dwLowDateTime
            user = (user_ft.dwHighDateTime << 32) | user_ft.dwLowDateTime
            if _prev_cpu["kernel"] > 0:
                di = idle - _prev_cpu["idle"]
                dt = (kern - _prev_cpu["kernel"]) + (user - _prev_cpu["user"])
                if dt > 0:
                    _cached_stats["cpu_pct"] = max(0, min(100, int(round((1.0 - di / dt) * 100.0))))
            _prev_cpu["idle"], _prev_cpu["kernel"], _prev_cpu["user"] = idle, kern, user
    except Exception:
        pass

    try:
        mem = _MEMORYSTATUSEX()
        mem.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem))
        used_gb = (mem.ullTotalPhys - mem.ullAvailPhys) / (1024**3)
        tot_gb = mem.ullTotalPhys / (1024**3)
        _cached_stats["ram_pct"] = int(mem.dwMemoryLoad)
        _cached_stats["ram_gb"] = f"{used_gb:.1f}/{tot_gb:.0f}GB"
    except Exception:
        pass

    try:
        usage = shutil.disk_usage(Path.home())
        _cached_stats["disk_free"] = round(usage.free / (1024**3))
        _cached_stats["disk_pct"] = int((usage.used / usage.total) * 100)
    except Exception:
        pass

    try:
        pwr = _SYSTEM_POWER_STATUS()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(pwr)):
            pct = int(pwr.BatteryLifePercent)
            if 0 <= pct <= 100:
                _cached_stats["bat_pct"] = pct
            _cached_stats["ac"] = pwr.ACLineStatus == 1
    except Exception:
        pass

    try:
        wins = _enum_visible_windows()
        _cached_wins = [title[:44] for _, title in wins[:8] if "d.a.r.l.i.n.g" not in title.lower()]
        _cached_stats["wins"] = len(_cached_wins)
    except Exception:
        pass

    try:
        m = load_memory()
        _cached_stats["mem_facts"] = len(m.get("facts") or {})
        _cached_stats["mem_taught"] = len(m.get("taught_commands") or {})
    except Exception:
        pass

    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.05)
        sock.connect(("8.8.8.8", 53))
        sock.close()
        _cached_stats["net_ok"] = True
    except Exception:
        _cached_stats["net_ok"] = False


def set_ui(state: str, text: str) -> None:
    with _state_lock:
        _ui["state"] = state
        _ui["status_text"] = text


def push_feed(tag: str, msg: str) -> None:
    clean = " ".join(str(msg).splitlines()).strip()
    if len(clean) > 64:
        clean = clean[:63] + "…"
    stamp = datetime.datetime.now().strftime("%H:%M")
    with _state_lock:
        _ui["feed"].append([stamp, tag, clean])
        if len(_ui["feed"]) > 24:
            del _ui["feed"][:-24]


def trigger_ping() -> None:
    with _state_lock:
        _ui["ping_seq"] += 1


def set_typing(enabled: bool) -> None:
    with _state_lock:
        _ui["typing_mode"] = enabled


def log_error(msg: str) -> None:
    try:
        with LOG_FILE.open("a", encoding="utf-8") as f:
            f.write(msg + "\n")
    except Exception:
        pass


def _find_browser_exe() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    return None


def open_hud_window() -> None:
    """Open the dedicated GPU-accelerated frameless --app HUD window."""
    global _hud_proc
    with _hud_lock:
        if _hud_proc is not None and _hud_proc.poll() is None:
            return
        exe = _find_browser_exe()
        if not exe:
            import webbrowser
            webbrowser.open(HUD_URL)
            return
        HUD_PROFILE.mkdir(parents=True, exist_ok=True)
        # Launch maximized in dedicated app mode so it fills the screen cleanly like a real Iron Man HUD
        _hud_proc = subprocess.Popen(
            [
                exe,
                f"--app={HUD_URL}",
                f"--user-data-dir={HUD_PROFILE}",
                "--start-maximized",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-extensions",
                "--disable-background-networking",
                "--disable-component-update",
                "--disable-features=TranslateUI",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Bring the freshly opened HUD window cleanly to the front after paint
        def _bring_front():
            for _ in range(8):
                time.sleep(0.35)
                if "Switched to" in switch_to_window("D.A.R.L.I.N.G."):
                    break
        threading.Thread(target=_bring_front, daemon=True).start()


def close_hud_window() -> None:
    """Close only the dedicated HUD window while keeping background voice listening alive."""
    global _hud_proc
    with _hud_lock:
        if _hud_proc is not None and _hud_proc.poll() is None:
            try:
                _hud_proc.terminate()
            except Exception:
                pass
        _hud_proc = None


def cancel_active_task() -> None:
    global _active_cancel
    with _task_lock:
        if _active_cancel is not None:
            _active_cancel.set()
        _shared_ctx["prev_id"] = None
    stop_speaking()


def _is_task_busy() -> bool:
    with _task_lock:
        return _active_thread is not None and _active_thread.is_alive()


def _run_task_worker(command_text: str, cancel_ev: threading.Event) -> None:
    try:
        set_ui("thinking", f"Executing: {command_text[:60]}")
        push_feed("CMD", command_text)
        trigger_ping()
        reply, new_prev_id = ask_brain(command_text, _shared_ctx["prev_id"], cancel_event=cancel_ev)
        if cancel_ev.is_set() or reply is None:
            push_feed("SYS", "Task aborted")
            return
        _shared_ctx["prev_id"] = new_prev_id
        set_ui("speaking", reply[:88] + ("..." if len(reply) > 88 else ""))
        push_feed("AI", reply)
        speak(reply)
        if not cancel_ev.is_set() and awake_flag.is_set():
            set_ui("listening", "Standing by — Speak your next command")
    except Exception:
        if not cancel_ev.is_set():
            log_error(traceback.format_exc())
            push_feed("ERR", "Task failed — retrying")
            set_ui("speaking", "Something went wrong. Trying again...")


def _dispatch_command(command: str) -> None:
    global _active_cancel, _active_thread
    cancel_ev = threading.Event()
    t = threading.Thread(target=_run_task_worker, args=(command, cancel_ev), daemon=True)
    with _task_lock:
        _active_cancel = cancel_ev
        _active_thread = t
    t.start()


def assistant_loop() -> None:
    warmup()

    while True:
        try:
            if not awake_flag.is_set():
                set_ui("sleeping", "Awaiting voice command — Say 'Wake up' or 'Hey Darling'")
                # Shorter 3.5s chunk while sleeping so room noise never blocks 'wake up'!
                heard = listen(silent=True, max_seconds=3.5)
                if not heard:
                    continue
                log_error(f"[HEARD while sleeping] {heard}")
                match = WAKE_PATTERN.search(heard)
                if not match:
                    set_ui("sleeping", f"Heard: '{heard[:38]}' — say 'Wake up'")
                    continue

                awake_flag.set()
                open_hud_window()
                push_feed("SYS", "Wake phrase detected — online")
                trigger_ping()
                chime()
                after = heard[match.end():].strip(" ,.?!")
                if after:
                    command = after
                else:
                    set_ui("speaking", "Hi! I'm listening.")
                    speak("Hi! I'm listening.")
                    time.sleep(0.12)
                    set_ui("listening", "Standing by — Speak your next command")
                    command = listen(silent=True)
            else:
                if not _is_task_busy():
                    if _ui["typing_mode"]:
                        set_ui("typing", "Typing Mode ACTIVE — Speak to type")
                    else:
                        set_ui("listening", "Standing by — Speak your next command")
                command = listen(silent=True)

            if not awake_flag.is_set() or not command:
                continue

            with _state_lock:
                _ui["last_heard"] = command[:80]
            trigger_ping()
            log_error(f"[COMMAND] {command}")
            norm = command.strip(" .,!?").lower()

            if norm in EXIT_EXACT:
                set_typing(False)
                cancel_active_task()
                push_feed("SYS", "Powering down")
                set_ui("speaking", "Goodbye!")
                speak("Goodbye!")
                close_hud_window()
                os._exit(0)

            if norm in SLEEP_EXACT or any(p in norm for p in SLEEP_PHRASES):
                set_typing(False)
                cancel_active_task()
                awake_flag.clear()
                push_feed("SYS", "Entering standby")
                set_ui("speaking", "Going to sleep...")
                speak("Okay, going to sleep. Just say wake up whenever you need me.")
                close_hud_window()
                time.sleep(0.15)
                continue

            if norm in CANCEL_EXACT or any(p in norm for p in CANCEL_PHRASES):
                set_typing(False)
                cancel_active_task()
                push_feed("SYS", "Task stopped")
                set_ui("listening", "Okay, stopped — Ready for next command")
                speak("Okay, stopped.")
                time.sleep(0.1)
                continue

            if norm in ("gujarati mode", "speak gujarati", "talk in gujarati", "ગુજરાતી મોડ", "ગુજરાતીમાં વાત કર"):
                set_language("gu-IN")
                push_feed("MOD", "Language: Gujarati")
                set_ui("speaking", "ગુજરાતી મોડ ચાલુ છે!")
                speak("હા, હવે હું ગુજરાતીમાં સાંભળીશ અને વાત કરીશ!")
                continue

            if norm in ("english mode", "speak english", "talk in english", "અંગ્રેજી મોડ"):
                set_language("en-IN")
                push_feed("MOD", "Language: English")
                set_ui("speaking", "English mode ON.")
                speak("Sure! Switched to English mode.")
                continue

            if norm in ("both languages", "auto language", "bilingual mode", "gujarati and english"):
                set_language("auto")
                push_feed("MOD", "Language: Auto (EN+GU)")
                set_ui("speaking", "Auto bilingual mode ON (English + Gujarati).")
                speak("Got it! I'm listening in both English and Gujarati.")
                continue

            if _is_task_busy():
                continue

            if norm in TYPING_START_EXACT:
                set_typing(True)
                push_feed("MOD", "Typing mode ON")
                set_ui("typing", "Typing Mode ON — Speak to type!")
                speak("Okay, typing mode is on.")
                continue

            if _ui["typing_mode"]:
                if norm in TYPING_STOP_EXACT:
                    set_typing(False)
                    push_feed("MOD", "Typing mode OFF")
                    set_ui("speaking", "Got it, typing mode is off.")
                    speak("Got it, typing mode is off.")
                    continue
                if norm in ("new line", "newline", "press enter", "enter", "send message"):
                    press_hotkey("enter")
                    push_feed("TYP", "[Enter]")
                    continue
                if norm in ("backspace", "delete that", "undo last"):
                    press_hotkey("ctrl+z" if norm == "undo last" else "backspace")
                    push_feed("TYP", f"[{norm}]")
                    continue
                type_text(command + " ")
                push_feed("TYP", command)
                set_ui("typing", f"Typed: {command[:52]}")
                continue

            _dispatch_command(command)

        except Exception:
            log_error(traceback.format_exc())
            push_feed("ERR", "Loop error recovered")
            time.sleep(0.4)


class HudHandler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        return

    def _json(self, payload: dict[str, Any], status: int = HTTPStatus.OK) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _is_local(self) -> bool:
        return self.client_address[0] in ("127.0.0.1", "::1")

    def _is_authorized(self) -> bool:
        if self._is_local():
            return True
        auth = self.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            tok = auth[7:].strip()
            with _auth_lock:
                return tok in _remote_tokens
        return False

    def _send_html(self, path_obj: Path) -> None:
        data = path_obj.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self) -> None:
        path = self.path.split("?", 1)[0]
        if path == "/mobile" or path == "/mobile/":
            self._send_html(MOBILE_HTML)
            return

        if path == "/" or path == "/index.html":
            if not self._is_local():
                self.send_response(HTTPStatus.FOUND)
                self.send_header("Location", "/mobile")
                self.end_headers()
                return
            self._send_html(HUD_HTML)
            return

        if path == "/api/state":
            if not self._is_authorized():
                self._json({"error": "Unauthorized"}, status=HTTPStatus.UNAUTHORIZED)
                return
            _refresh_stats()
            with _state_lock:
                snap = {
                    "state": _ui["state"],
                    "status_text": _ui["status_text"],
                    "last_heard": _ui["last_heard"],
                    "typing_mode": _ui["typing_mode"],
                    "ping_seq": _ui["ping_seq"],
                    "feed": list(_ui["feed"]),
                    "stats": dict(_cached_stats),
                    "windows": list(_cached_wins),
                }
            self._json(snap)
            return

        if path == "/api/screen":
            if not self._is_authorized():
                self._json({"error": "Unauthorized"}, status=HTTPStatus.UNAUTHORIZED)
                return
            shot = see_screen(save=False)
            if not shot.get("ok") or not shot.get("_image_b64"):
                self._json({"error": "Screen capture failed"}, status=HTTPStatus.INTERNAL_SERVER_ERROR)
                return
            img_bytes = base64.b64decode(shot["_image_b64"])
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "image/jpeg")
            self.send_header("Content-Length", str(len(img_bytes)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(img_bytes)
            return

        self.send_error(HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = self.path.split("?", 1)[0]
        try:
            n = int(self.headers.get("Content-Length", "0") or "0")
            body = json.loads(self.rfile.read(n).decode("utf-8")) if n > 0 else {}
        except Exception:
            self._json({"ok": False}, status=HTTPStatus.BAD_REQUEST)
            return

        if path == "/api/auth":
            client_ip = self.client_address[0]
            now = time.time()
            with _auth_lock:
                recent = [ts for ts in _failed_attempts.get(client_ip, []) if now - ts < 30]
                if len(recent) >= 5:
                    _failed_attempts[client_ip] = recent
                    self._json({"error": "Too many wrong PINs. Wait 30 seconds."}, status=HTTPStatus.TOO_MANY_REQUESTS)
                    return
                provided = str(body.get("pin", "")).strip()
                if not hmac.compare_digest(provided, REMOTE_PIN):
                    recent.append(now)
                    _failed_attempts[client_ip] = recent
                    self._json({"error": f"Wrong PIN ({5 - len(recent)} tries left)."}, status=HTTPStatus.UNAUTHORIZED)
                    return
                _failed_attempts.pop(client_ip, None)
                tok = secrets.token_urlsafe(24)
                _remote_tokens.add(tok)
            push_feed("SYS", f"Phone connected ({client_ip})")
            self._json({"ok": True, "token": tok})
            return

        if path != "/api/action":
            self.send_error(HTTPStatus.NOT_FOUND)
            return

        if not self._is_authorized():
            self._json({"error": "Unauthorized"}, status=HTTPStatus.UNAUTHORIZED)
            return

        act = str(body.get("action", "")).lower()
        if act == "toggle_orb":
            trigger_ping()
            if _is_task_busy():
                cancel_active_task()
                push_feed("SYS", "Task stopped")
                set_ui("listening", "Stopped — Ready for next command")
            elif awake_flag.is_set():
                awake_flag.clear()
                set_ui("sleeping", "Awaiting voice command — Say 'Wake up' or 'Hey Darling'")
            else:
                awake_flag.set()
                set_ui("listening", "Online — Listening...")
                push_feed("SYS", "Core online (manual)")
                threading.Thread(target=lambda: (chime(), speak("Hi! I'm listening.")), daemon=True).start()
        elif act == "stop":
            set_typing(False)
            cancel_active_task()
            push_feed("SYS", "Task stopped")
            set_ui("listening", "Stopped — Ready for next command")
        elif act == "sleep":
            set_typing(False)
            cancel_active_task()
            awake_flag.clear()
            push_feed("SYS", "Entering standby")
            threading.Timer(0.15, close_hud_window).start()
        elif act == "typing":
            enabled = not _ui["typing_mode"]
            set_typing(enabled)
            if enabled:
                awake_flag.set()
                set_ui("typing", "Typing Mode ON — Speak to type!")
                push_feed("MOD", "Typing mode ON")
            else:
                set_ui("listening", "Typing mode off — Listening")
                push_feed("MOD", "Typing mode OFF")
        elif act == "screenshot":
            threading.Thread(target=lambda: (system_control("screenshot"), push_feed("SYS", "Screenshot saved")), daemon=True).start()
        elif act == "tabs":
            threading.Thread(target=lambda: (system_control("task_view"), push_feed("SYS", "Opened Task View")), daemon=True).start()
        elif act == "mute":
            system_control("volume_mute")
            push_feed("SYS", "Toggled mute")
        elif act == "switch_window":
            num = int(body.get("number", 1))
            res = switch_to_window_number(num)
            push_feed("UI", res)
        elif act == "command":
            txt = str(body.get("text", "")).strip()
            if txt:
                awake_flag.set()
                with _state_lock:
                    _ui["last_heard"] = txt[:80]
                if not self._is_local():
                    push_feed("PHN", txt)
                _dispatch_command(txt)

        self._json({"ok": True})


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HudHandler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    lan_ip = _get_lan_ip()
    print(f"D.A.R.L.I.N.G. HUD server running at {HUD_URL}")
    print(f"Phone Remote (same Wi-Fi): http://{lan_ip}:{PORT}/mobile  |  PIN: {REMOTE_PIN}")

    if "--hidden" not in sys.argv:
        awake_flag.set()
        set_ui("listening", "Core online — Speak or click the reactor")
        open_hud_window()

    assistant_loop()


if __name__ == "__main__":
    main()
