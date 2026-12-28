"""Persistent brain & memory store for your voice assistant (saved in memory.json)."""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent
MEMORY_FILE = APP_DIR / "memory.json"

DEFAULT_PC_BASICS: dict[str, str] = {
    "tab": "A single page inside a browser (Chrome, Edge, Firefox) or app. One window can hold many tabs.",
    "window": "An open app box on your PC screen (for example Chrome, Notepad, VS Code, or WhatsApp).",
    "new_tab": "Ctrl+T opens a new blank tab in your browser.",
    "close_tab": "Ctrl+W closes the tab you are currently using.",
    "reopen_tab": "Ctrl+Shift+T reopens the tab you just closed.",
    "next_tab": "Ctrl+Tab moves to the next tab on the right.",
    "prev_tab": "Ctrl+Shift+Tab moves to the previous tab on the left.",
    "first_last_tab": "Ctrl+1 jumps to the first tab; Ctrl+9 jumps to the last tab; Ctrl+2..8 jump to tabs 2-8.",
    "duplicate_tab": "Ctrl+L then Alt+Enter duplicates the current tab.",
    "incognito": "Ctrl+Shift+N opens a private/incognito browser window.",
    "close_window": "Alt+F4 closes the active app window; Ctrl+Shift+W closes the entire browser window.",
    "switch_window": "Alt+Tab flips between open apps/windows on your PC.",
    "task_view": "Win+Tab shows every open window and virtual desktop on your PC at once.",
    "virtual_desktops": "Virtual desktops let you organize apps on separate screens: Ctrl+Win+D creates a new desktop, Ctrl+Win+Right goes to the next desktop (Desktop 2), Ctrl+Win+Left goes back (Desktop 1), Ctrl+Win+F4 closes the current desktop.",
    "taskbar_apps": "Win+1 through Win+9 opens or switches to apps pinned on the Windows taskbar (left to right).",
    "window_numbering": "When Task View or the open windows list is shown, 'open the first one' / 'second app' switches directly to that numbered open window.",
    "desktop": "Win+D hides or restores all windows to show the Desktop; Win+M minimizes all; Win+Shift+M restores all.",
    "minimize_maximize": "Win+Down minimizes/restores a window; Win+Up maximizes it.",
    "snap_window": "Win+Left or Win+Right snaps the active window to half of the screen; Win+Z opens Snap Layouts.",
    "clipboard": "Ctrl+C copies, Ctrl+X cuts, Ctrl+V pastes, Win+V opens clipboard history.",
    "edit_shortcuts": "Ctrl+Z undoes, Ctrl+Y redoes, Ctrl+A selects all, Ctrl+S saves, Ctrl+F finds text, Ctrl+P prints.",
    "refresh": "F5 reloads the current webpage or folder; Ctrl+F5 hard-reloads.",
    "back_forward": "Alt+Left goes back a page; Alt+Right goes forward a page.",
    "fullscreen": "F11 toggles fullscreen mode in browsers; Esc exits fullscreen or popups.",
    "zoom": "Ctrl+Plus zooms in, Ctrl+Minus zooms out, Ctrl+0 resets zoom to 100%.",
    "address_bar": "Ctrl+L jumps to the browser URL/search bar.",
    "history_downloads": "Ctrl+H opens browser history; Ctrl+J opens downloads; Ctrl+Shift+O opens bookmarks; Ctrl+Shift+A searches all browser tabs.",
    "task_manager": "Ctrl+Shift+Esc opens Task Manager to view/stop running apps.",
    "settings": "Win+I opens Windows Settings.",
    "file_explorer": "Win+E opens File Explorer; F2 renames a selected file; Delete sends to Recycle Bin; Shift+Delete permanently deletes.",
    "run_and_search": "Win+S opens Windows Search; Win+R opens the Run dialog; Win+A opens Quick Settings (Wi-Fi, Bluetooth, brightness, volume); Win+N opens Notifications.",
    "emoji_dictation": "Win+. opens the Emoji picker; Win+H opens built-in Windows Voice Typing.",
    "lock_pc": "Win+L locks your Windows PC.",
    "screenshot": "Win+Shift+S opens Snipping Tool to capture a screen region; Win+PrintScreen saves a full screenshot.",
}


def _default_memory() -> dict[str, Any]:
    return {
        "pc_basics": dict(DEFAULT_PC_BASICS),
        "facts": {},
        "taught_commands": {},
        "recent_actions": [],
    }


def load_memory() -> dict[str, Any]:
    if not MEMORY_FILE.exists():
        data = _default_memory()
        save_memory(data)
        return data
    try:
        data = json.loads(MEMORY_FILE.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Invalid memory JSON")
        # Ensure all core keys & default PC basics exist
        basics = dict(DEFAULT_PC_BASICS)
        basics.update(data.get("pc_basics") or {})
        data["pc_basics"] = basics
        data.setdefault("facts", {})
        data.setdefault("taught_commands", {})
        data.setdefault("recent_actions", [])
        return data
    except Exception:
        data = _default_memory()
        save_memory(data)
        return data


def save_memory(data: dict[str, Any]) -> None:
    MEMORY_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def remember_fact(key: str, value: str) -> str:
    k = key.strip().lower()
    v = value.strip()
    if not k or not v:
        return "Need both a label and something to remember."
    mem = load_memory()
    mem["facts"][k] = v
    save_memory(mem)
    return f"Got it, I'll remember {k} is {v}."


def save_raw_fact(statement: str) -> str:
    """Save a free-form memory like 'my favorite song is ...' or 'my email is ...'."""
    s = statement.strip(" .!?")
    if not s:
        return "Tell me what you want me to remember."
    mem = load_memory()
    # Try splitting 'X is Y' for neat key/value storage
    low = s.lower()
    for sep in (" is ", " are ", " = "):
        if sep in low:
            idx = low.index(sep)
            key = s[:idx].strip().lower()
            val = s[idx + len(sep) :].strip()
            if key and val:
                mem["facts"][key] = val
                save_memory(mem)
                return f"Remembered: {key} is {val}."
    key = f"fact_{len(mem['facts']) + 1}"
    mem["facts"][key] = s
    save_memory(mem)
    return f"Remembered: {s}."


def teach_command(trigger: str, action: str) -> str:
    trig = trigger.strip(" .,!?").lower()
    act = action.strip()
    if not trig or not act:
        return "Need both a phrase and what to do."
    mem = load_memory()
    mem["taught_commands"][trig] = act
    save_memory(mem)
    return f"Learned! When you say '{trig}', I will {act}."


def get_taught_command(user_text: str) -> str | None:
    norm = user_text.strip(" .,!?").lower()
    if not norm:
        return None
    mem = load_memory()
    taught = mem.get("taught_commands") or {}
    if norm in taught:
        return str(taught[norm])
    return None


def forget_fact(key: str) -> str:
    target = key.strip().lower()
    mem = load_memory()
    removed = []
    for k in list(mem["facts"].keys()):
        if target in k.lower() or target in str(mem["facts"][k]).lower():
            removed.append(k)
            del mem["facts"][k]
    for k in list(mem["taught_commands"].keys()):
        if target in k.lower():
            removed.append(f"command '{k}'")
            del mem["taught_commands"][k]
    if removed:
        save_memory(mem)
        return "Forgot: " + ", ".join(removed) + "."
    return f"I didn't have anything saved matching '{key}'."


def recall_memory(query: str = "") -> str:
    mem = load_memory()
    q = (query or "").strip().lower()
    parts: list[str] = []

    if q:
        for k, v in mem["pc_basics"].items():
            if q in k.lower() or q in str(v).lower():
                parts.append(f"PC ({k}): {v}")
        for k, v in mem["facts"].items():
            if q in k.lower() or q in str(v).lower():
                parts.append(f"{k}: {v}")
        for k, v in mem["taught_commands"].items():
            if q in k.lower() or q in str(v).lower():
                parts.append(f"When you say '{k}' -> {v}")
        if not parts:
            return f"I don't have anything saved about '{query}'."
        return " | ".join(parts[:6])

    if mem["facts"]:
        facts_str = "; ".join(f"{k} is {v}" for k, v in list(mem["facts"].items())[-8:])
        parts.append(f"Saved facts: {facts_str}")
    if mem["taught_commands"]:
        cmd_str = "; ".join(f"'{k}' -> {v}" for k, v in list(mem["taught_commands"].items())[-6:])
        parts.append(f"Taught commands: {cmd_str}")
    if not parts:
        return f"I know {len(mem['pc_basics'])} PC basics (tabs, windows, shortcuts). You haven't saved personal facts yet."
    return " | ".join(parts)


def auto_learn_fact(text: str) -> str | None:
    """Automatically save natural personal facts (e.g. 'my name is ...', 'call me ...', 'I live in ...') without needing the word 'remember'."""
    raw = (text or "").strip(" .,!?")
    low = raw.lower()
    if not raw or "?" in (text or "") or low.startswith(("what", "who", "where", "when", "why", "how", "is ", "are ", "can ", "do ", "remember", "forget", "open ", "close ", "show ", "click ", "download ", "search ", "type ", "write ")):
        return None

    patterns = [
        (r"^(?:call me|you can call me)\s+(.{1,30})$", "name"),
        (r"^my name is\s+(.{1,40})$", "name"),
        (r"^i(?:'m| am) from\s+(.{2,40})$", "from"),
        (r"^i live in\s+(.{2,40})$", "city"),
        (r"^my (?:favou?rite)\s+([a-z ]{2,25})\s+is\s+(.{1,50})$", None),
        (r"^my\s+(email|birthday|age|school|college|job|city|country|number|phone)\s+is\s+(.{1,60})$", None),
    ]
    for pat, fixed_key in patterns:
        m = re.match(pat, raw, re.IGNORECASE)
        if m:
            mem = load_memory()
            if fixed_key:
                val = m.group(1).strip()
                mem["facts"][fixed_key] = val
                save_memory(mem)
                return f"{fixed_key}={val}"
            key = ("favorite " + m.group(1).strip().lower()) if "favou" in pat else m.group(1).strip().lower()
            val = m.group(2).strip()
            mem["facts"][key] = val
            save_memory(mem)
            return f"{key}={val}"
    return None


def log_action(command: str, result: str, tools_used: list[str] | None = None) -> None:
    try:
        mem = load_memory()
        entry: dict[str, Any] = {
            "time": datetime.datetime.now().strftime("%H:%M"),
            "command": str(command)[:120],
            "result": str(result)[:160],
        }
        if tools_used:
            entry["tools"] = tools_used[:5]
        recent = list(mem.get("recent_actions") or [])
        recent.append(entry)
        mem["recent_actions"] = recent[-30:]
        save_memory(mem)
    except Exception:
        pass


def get_last_action_summary() -> str:
    mem = load_memory()
    recent = mem.get("recent_actions") or []
    if not recent:
        return "I haven't done any actions yet."
    last = recent[-1]
    return f"Last at {last['time']}, you said '{last['command']}' and I replied: {last['result']}"


def build_memory_prompt() -> str:
    """Build a compact memory section injected into Gemini's system prompt on every turn."""
    mem = load_memory()
    lines: list[str] = [
        "PERSISTENT PC KNOWLEDGE: You know Windows basics (tabs vs windows, Ctrl+T new tab, Ctrl+W close tab, "
        "Ctrl+Shift+T reopen tab, Ctrl+Tab next tab, Ctrl+Shift+Tab prev tab, Ctrl+1..9 jump to tab, Alt+Tab switch app, "
        "Win+Tab task view of all windows, Win+D desktop, Win+Left/Right snap, Ctrl+C/V/X/Z/Y/A/S/F, F5 refresh, "
        "F11 fullscreen, Ctrl+L address bar, Ctrl+H history, Ctrl+J downloads, Ctrl+Shift+Esc task manager, Win+I settings, "
        "Win+E explorer, Win+V clipboard history, Win+L lock PC, Win+Shift+S snipping tool)."
    ]
    facts = mem.get("facts") or {}
    if facts:
        items = "; ".join(f"{k}={v}" for k, v in list(facts.items())[-15:])
        lines.append(f"REMEMBERED USER FACTS: {items}")
    taught = mem.get("taught_commands") or {}
    if taught:
        items = "; ".join(f"'{k}' => {v}" for k, v in list(taught.items())[-12:])
        lines.append(f"TAUGHT COMMANDS: {items}")
    recent = mem.get("recent_actions") or []
    if recent:
        def _fmt(r: dict[str, Any]) -> str:
            t_str = f" [{','.join(r['tools'])}]" if r.get("tools") else ""
            return f"({r['time']}) '{r['command']}'{t_str} -> {r['result'][:60]}"
        rec = " | ".join(_fmt(r) for r in recent[-6:])
        lines.append(f"RECENT ACTIONS: {rec}")
    return "\n".join(lines)


if __name__ == "__main__":
    m = load_memory()
    print(f"Memory initialized at {MEMORY_FILE} with {len(m['pc_basics'])} PC basics.")
