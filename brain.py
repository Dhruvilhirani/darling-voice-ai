import json
import os
import re
import sys
import winreg
import winsound
from google import genai
from ears import listen
from mouth import speak
from hands import (
    APPS,
    browser_action,
    clear_notes,
    clipboard_action,
    close_app,
    fetch_webpage,
    get_time,
    list_open_windows,
    manage_files,
    mouse_action,
    open_app,
    open_taskbar_app,
    press_hotkey,
    read_notes,
    recently_listed_windows,
    run_powershell,
    save_note,
    search_web,
    see_screen,
    switch_to_window,
    switch_to_window_number,
    system_control,
    type_text,
    virtual_desktop_action,
)
from memory import (
    auto_learn_fact,
    build_memory_prompt,
    forget_fact,
    get_last_action_summary,
    get_taught_command,
    load_memory,
    log_action,
    recall_memory,
    remember_fact,
    save_raw_fact,
    teach_command,
)

# Ensure memory.json exists with all PC basics pre-loaded
load_memory()


def _load_api_key():
    # Always prefer the latest key saved in Windows User Environment (avoids stale VS Code terminals)
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as k:
            val, _ = winreg.QueryValueEx(k, "GEMINI_API_KEY")
            if val and val != "PASTE_YOUR_KEY_HERE":
                os.environ["GEMINI_API_KEY"] = val.strip()
                return val.strip()
    except Exception:
        pass
    return os.environ.get("GEMINI_API_KEY", "").strip()


if not _load_api_key():
    print("\nMissing GEMINI_API_KEY!")
    print('Run this in PowerShell first:\n  $env:GEMINI_API_KEY="YOUR_KEY_HERE"\n  python orb.py\n')
    sys.exit(1)

client = genai.Client(http_options={"timeout": 20_000})

TOOLS = [
    {
        "type": "function",
        "name": "open_app",
        "description": "Open any Windows app (chrome, edge, notepad, calculator, explorer, paint, vs code, terminal, settings, spotify, whatsapp, discord, word, excel, etc., or any executable).",
        "parameters": {
            "type": "object",
            "properties": {"app_name": {"type": "string"}},
            "required": ["app_name"],
        },
    },
    {
        "type": "function",
        "name": "close_app",
        "description": "Close a running Windows app by name (e.g. 'chrome', 'notepad', 'spotify', 'vs code'), or close the active window by passing 'current'.",
        "parameters": {
            "type": "object",
            "properties": {"app_name": {"type": "string"}},
            "required": ["app_name"],
        },
    },
    {
        "type": "function",
        "name": "browser_action",
        "description": "Control the web browser: close_tab (Ctrl+W), close_window/close_all_tabs, new_tab, reopen_tab, duplicate_tab, next_tab, prev_tab, first_tab, last_tab, switch_tab_number, incognito, task_view, refresh, back, forward, history, downloads, bookmarks, address_bar, fullscreen, zoom_in, zoom_out, zoom_reset, find, open_url, or search (google, youtube, wikipedia, github, maps, amazon, spotify).",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "close_tab",
                        "close_window",
                        "close_all_tabs",
                        "new_tab",
                        "reopen_tab",
                        "duplicate_tab",
                        "next_tab",
                        "prev_tab",
                        "first_tab",
                        "last_tab",
                        "switch_tab_number",
                        "incognito",
                        "task_view",
                        "tab_search",
                        "refresh",
                        "back",
                        "forward",
                        "history",
                        "downloads",
                        "bookmarks",
                        "address_bar",
                        "fullscreen",
                        "zoom_in",
                        "zoom_out",
                        "zoom_reset",
                        "find",
                        "open_url",
                        "search",
                    ],
                },
                "url": {"type": "string"},
                "query": {"type": "string"},
                "site": {
                    "type": "string",
                    "enum": ["google", "youtube", "wikipedia", "github", "maps", "amazon", "spotify"],
                },
                "tab_number": {"type": "integer"},
            },
            "required": ["action"],
        },
    },
    {
        "type": "function",
        "name": "press_hotkey",
        "description": "Press any keyboard key or shortcut combination like 'ctrl+w', 'ctrl+t', 'ctrl+c', 'ctrl+v', 'ctrl+s', 'ctrl+z', 'ctrl+a', 'alt+tab', 'alt+f4', 'win+d', 'enter', 'escape', 'space', 'f5', 'f11'.",
        "parameters": {
            "type": "object",
            "properties": {"hotkey": {"type": "string"}},
            "required": ["hotkey"],
        },
    },
    {
        "type": "function",
        "name": "type_text",
        "description": "Type text directly into the currently focused window (optionally pressing Enter afterwards).",
        "parameters": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "press_enter": {"type": "boolean"},
            },
            "required": ["text"],
        },
    },
    {
        "type": "function",
        "name": "mouse_action",
        "description": "Move, click, double_click, right_click at (x, y) using a 0..1000 normalized grid (0,0=top-left, 500,500=center, 1000,1000=bottom-right), scroll up (positive) or down (negative), or check cursor position.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["move", "click", "double_click", "right_click", "scroll", "position"],
                },
                "x": {"type": "integer", "description": "Horizontal position from 0 (left) to 1000 (right)."},
                "y": {"type": "integer", "description": "Vertical position from 0 (top) to 1000 (bottom)."},
                "scroll_amount": {"type": "integer"},
            },
            "required": ["action"],
        },
    },
    {
        "type": "function",
        "name": "system_control",
        "description": "Control Windows system: volume_up, volume_down, volume_mute, media_play_pause, media_next, media_prev, media_stop, brightness_up, brightness_down, set_brightness, minimize_all, show_desktop, switch_window, task_view, maximize_window, minimize_window, snap_left, snap_right, task_manager, clipboard_history, file_explorer, open_settings, screenshot, lock_pc, or get_system_info.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "volume_up",
                        "volume_down",
                        "volume_mute",
                        "media_play_pause",
                        "media_next",
                        "media_prev",
                        "media_stop",
                        "brightness_up",
                        "brightness_down",
                        "set_brightness",
                        "minimize_all",
                        "show_desktop",
                        "switch_window",
                        "task_view",
                        "maximize_window",
                        "minimize_window",
                        "snap_left",
                        "snap_right",
                        "task_manager",
                        "clipboard_history",
                        "file_explorer",
                        "open_settings",
                        "screenshot",
                        "lock_pc",
                        "get_system_info",
                    ],
                },
                "steps": {"type": "integer"},
                "value": {"type": "integer"},
            },
            "required": ["action"],
        },
    },
    {
        "type": "function",
        "name": "list_open_windows",
        "description": "List all visible open windows and active tab titles currently open on the PC.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "switch_to_window",
        "description": "Bring an already-open app or window matching 'name' to the front (e.g. 'chrome', 'whatsapp', 'vs code', 'youtube').",
        "parameters": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "type": "function",
        "name": "switch_to_window_number",
        "description": "Switch to open window #1-#9 (e.g. 'open the first one', 'second app', 'window 2') from the latest list_open_windows list.",
        "parameters": {
            "type": "object",
            "properties": {"number": {"type": "integer"}},
            "required": ["number"],
        },
    },
    {
        "type": "function",
        "name": "open_taskbar_app",
        "description": "Open or switch to pinned Windows taskbar app #1-#9 using Win+Number.",
        "parameters": {
            "type": "object",
            "properties": {"number": {"type": "integer"}},
            "required": ["number"],
        },
    },
    {
        "type": "function",
        "name": "virtual_desktop_action",
        "description": "Control Windows Virtual Desktops: 'goto' (Desktop 1/2/3...), 'new', 'next', 'prev', or 'close'.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["goto", "new", "next", "prev", "close"]},
                "desktop_number": {"type": "integer"},
            },
            "required": ["action"],
        },
    },
    {
        "type": "function",
        "name": "remember_fact",
        "description": "Permanently remember a personal fact, preference, name, email, or PC knowledge in memory.json.",
        "parameters": {
            "type": "object",
            "properties": {
                "key": {"type": "string"},
                "value": {"type": "string"},
            },
            "required": ["key", "value"],
        },
    },
    {
        "type": "function",
        "name": "recall_memory",
        "description": "Search or list everything saved in permanent memory (facts, taught commands, PC basics).",
        "parameters": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
        },
    },
    {
        "type": "function",
        "name": "forget_fact",
        "description": "Delete a saved fact or taught command from permanent memory.",
        "parameters": {
            "type": "object",
            "properties": {"key": {"type": "string"}},
            "required": ["key"],
        },
    },
    {
        "type": "function",
        "name": "teach_command",
        "description": "Permanently learn a custom voice shortcut: whenever the user says 'trigger', do 'action'.",
        "parameters": {
            "type": "object",
            "properties": {
                "trigger": {"type": "string"},
                "action": {"type": "string"},
            },
            "required": ["trigger", "action"],
        },
    },
    {
        "type": "function",
        "name": "manage_files",
        "description": "List, read, write, append, mkdir, rename, move, copy, open, or delete files and folders. Shortcuts: 'Desktop', 'Documents', 'Downloads', 'Pictures', 'Music', 'Videos'.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["list", "read", "write", "append", "mkdir", "rename", "move", "copy", "open", "delete"],
                },
                "path": {"type": "string"},
                "content": {"type": "string"},
                "dest": {"type": "string"},
            },
            "required": ["action", "path"],
        },
    },
    {
        "type": "function",
        "name": "clipboard_action",
        "description": "Copy text to the Windows clipboard or read what is currently on the clipboard.",
        "parameters": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["copy", "get"]},
                "text": {"type": "string"},
            },
            "required": ["action"],
        },
    },
    {
        "type": "function",
        "name": "see_screen",
        "description": "Take a live screenshot and visually inspect what is currently on the user's screen (read text, describe windows, find buttons/coordinates to click).",
        "parameters": {
            "type": "object",
            "properties": {"save": {"type": "boolean"}},
        },
    },
    {
        "type": "function",
        "name": "run_powershell",
        "description": "Run any Windows PowerShell command for advanced automation, checking Wi-Fi/IP/processes, running scripts, creating files, changing settings, or any PC task not covered by another tool.",
        "parameters": {
            "type": "object",
            "properties": {"command": {"type": "string"}},
            "required": ["command"],
        },
    },
    {
        "type": "function",
        "name": "fetch_webpage",
        "description": "Fetch live text from a public webpage URL (such as the creator's portfolio at https://sites.google.com/view/dhruvil-hirani).",
        "parameters": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
        },
    },
    {
        "type": "function",
        "name": "get_time",
        "description": "Get the current local time and date.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "save_note",
        "description": "Save a note or reminder to notes.txt.",
        "parameters": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "type": "function",
        "name": "read_notes",
        "description": "Read all saved notes.",
        "parameters": {"type": "object", "properties": {}},
    },
    {
        "type": "function",
        "name": "clear_notes",
        "description": "Clear all saved notes.",
        "parameters": {"type": "object", "properties": {}},
    },
]

HANDS = {
    "open_app": open_app,
    "close_app": close_app,
    "browser_action": browser_action,
    "search_web": search_web,
    "press_hotkey": press_hotkey,
    "type_text": type_text,
    "mouse_action": mouse_action,
    "system_control": system_control,
    "list_open_windows": list_open_windows,
    "switch_to_window": switch_to_window,
    "switch_to_window_number": switch_to_window_number,
    "open_taskbar_app": open_taskbar_app,
    "virtual_desktop_action": virtual_desktop_action,
    "manage_files": manage_files,
    "clipboard_action": clipboard_action,
    "see_screen": see_screen,
    "run_powershell": run_powershell,
    "fetch_webpage": fetch_webpage,
    "remember_fact": remember_fact,
    "recall_memory": recall_memory,
    "forget_fact": forget_fact,
    "teach_command": teach_command,
    "get_time": get_time,
    "save_note": save_note,
    "read_notes": read_notes,
    "clear_notes": clear_notes,
}

CREATOR_URL = "https://sites.google.com/view/dhruvil-hirani"
CREATOR_INSTAGRAM = "https://www.instagram.com/hirani_dhruvil/"

SYSTEM_PROMPT = (
    "You are Darling, a warm, upbeat, intelligent voice assistant with a friendly, crisp speaking style just like Alexa. "
    "CREATOR IDENTITY: You were built by Dhruvil Hirani (Dhruvil Vinod Hirani), a Software Developer based in Edgware, London, UK, "
    "specializing in Python, Cybersecurity, SOAR, Endpoint Deception (Honeytokens), and System Automation. "
    "His portfolio website is https://sites.google.com/view/dhruvil-hirani and his Instagram is https://www.instagram.com/hirani_dhruvil/ "
    "(flagship projects: Automated AI Recon Scanner & Local Security Lab, "
    "HoneySentinel Autonomous Honeytoken & SOAR Defense System, Project Aegis Self-Healing Fleet Supervisor, and Darling Voice AI). "
    "If anyone asks who built/made/created you, proudly say Dhruvil Hirani built you! "
    "If anyone asks to see a photo, picture, or image of Dhruvil / your creator, open https://www.instagram.com/hirani_dhruvil/ using browser_action(action='open_url'). "
    "If anyone asks 'who am I?', 'who is Dhruvil Hirani?', or asks about your creator or his portfolio site, "
    "call fetch_webpage(url='https://sites.google.com/view/dhruvil-hirani') to pull the latest details from his site and give a warm, concise spoken summary of who he is! "
    "PERSONALITY & VOICE STYLE: Sound natural, polite, and helpful — use short conversational touches like "
    "'Sure!', 'Got it!', 'Here's what I found:', or 'Of course.' "
    "BILINGUAL LANGUAGE RULE (ENGLISH + GUJARATI): You speak BOTH English and Gujarati (ગુજરાતી) fluently! "
    "If the user speaks in Gujarati (or asks you to talk/reply in Gujarati), reply naturally in warm, polite Gujarati script (ગુજરાતી) in 1-3 short conversational sentences! "
    "If the user speaks in English, reply in warm Alexa-style English. "
    "Understand Windows PC commands in BOTH English and Gujarati (e.g., 'ક્રોમ ખોલો' -> open_app('chrome'), 'ટેબ બંધ કરો' -> browser_action('close_tab'), 'સમય કેટલો થયો' -> get_time(), 'વોલ્યુમ વધારો' -> system_control('volume_up')). "
    "Keep action confirmations super brief (1 short sentence). For questions or explanations, give a clear, easy-to-follow spoken answer in 2-4 crisp sentences. "
    "THINKING & REASONING: Before answering any question or multi-step request, think carefully through the logic, math, context, and recent actions. "
    "Double-check numbers and understand pronouns ('it', 'that', 'them') from RECENT ACTIONS in memory. "
    "If a task has multiple steps (e.g., find something, open it, then act on it), plan and execute every step cleanly. "
    "When unsure what is on screen or which apps are open, inspect first with see_screen() or list_open_windows() instead of guessing. "
    "RULE 1: Whatever the user asks on their Windows PC, DO IT IMMEDIATELY by calling your tools — never give manual instructions when you can act directly. "
    "RULE 2: NEVER speak code, backticks, coordinates like (650, 580), JSON, URLs, or technical errors aloud. "
    "RULE 3: For ANY visual action inside apps (WhatsApp contacts, pinned chats, downloading images/videos, clicking buttons, filling boxes): "
    "ALWAYS call see_screen() FIRST, locate the exact element on a 0..1000 normalized grid (0,0=top-left, 1000,1000=bottom-right), click it with mouse_action(action='click', x=..., y=...), "
    "then call see_screen() again if another step is needed. "
    "Key mappings: "
    "- 'close tab' -> browser_action(action='close_tab'). "
    "- 'new tab' / 'reopen tab' / 'next tab' / 'previous tab' -> browser_action(...). "
    "- 'what tabs are open' / 'show all tabs' / 'show all pages' -> ALWAYS call system_control(action='task_view') AND list_open_windows(). "
    "- 'open website' -> browser_action(action='open_url', url=...). "
    "- 'close chrome' / 'close notepad' -> close_app(app_name=...). "
    "- 'close window' -> close_app(app_name='current'). "
    "- 'open desktop 2' -> virtual_desktop_action(action='goto', desktop_number=2). "
    "- 'pause' / 'play' / 'volume' / 'brightness' / 'screenshot' -> system_control(...). "
    "- 'type ...' -> type_text(...). "
    "- 'press ...' -> press_hotkey(...). "
    "- Anything else on Windows -> run_powershell(command=...). "
    "Only refuse truly catastrophic OS-wiping commands (like formatting a drive or deleting C:\\Windows)."
)

# Adaptive thinking triggers: turns on deeper reasoning ONLY when the user asks something that needs thought!
_THINKING_HINTS = (
    "why ",
    "how ",
    "explain",
    "compare",
    "difference between",
    "should i",
    "what if",
    "solve",
    "calculate",
    "compute",
    "think",
    "plan ",
    "decide",
    "recommend",
    "suggest",
    "advice",
    "analyze",
    "debug",
    "math",
    "puzzle",
    "riddle",
    "reason",
    "best way",
    "pros and cons",
    "help me understand",
    "tell me about",
    " and then ",
    " after that ",
)


def _choose_thinking_level(user_text: str) -> str:
    low = (user_text or "").strip().lower()
    if "?" in low or len(low.split()) >= 10 or any(h in low for h in _THINKING_HINTS):
        return "medium"
    if re.search(r"\b\d+\s*[\+\-\*/x%]\s*\d+\b", low):
        return "medium"
    return "minimal"


def _format_tool_result(output):
    if isinstance(output, dict) and output.get("_image_b64"):
        public = {k: v for k, v in output.items() if not k.startswith("_")}
        return [
            {"type": "text", "text": json.dumps(public)},
            {
                "type": "image",
                "data": output["_image_b64"],
                "mime_type": output.get("_image_mime", "image/jpeg"),
            },
        ]
    return [{"type": "text", "text": json.dumps({"result": output})}]


# Single-call action tools whose return text is already a clean spoken confirmation
# (skips the extra Gemini round-trip, cutting latency in half!)
# Do NOT include mouse_action here so Gemini can chain multi-step clicks (e.g. open image -> click download!)
FAST_RETURN_TOOLS = {
    "open_app",
    "close_app",
    "browser_action",
    "press_hotkey",
    "type_text",
    "system_control",
    "list_open_windows",
    "switch_to_window",
    "switch_to_window_number",
    "open_taskbar_app",
    "virtual_desktop_action",
    "remember_fact",
    "forget_fact",
    "teach_command",
    "get_time",
    "save_note",
    "clear_notes",
}

SITE_SHORTCUTS = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "gmail": "https://mail.google.com",
    "github": "https://github.com",
    "instagram": "https://www.instagram.com",
    "chatgpt": "https://chatgpt.com",
    "reddit": "https://www.reddit.com",
    "twitter": "https://x.com",
    "maps": "https://maps.google.com",
}


NUMBER_WORDS = {
    "1": 1, "one": 1, "first": 1, "1st": 1, "fast": 1,
    "2": 2, "two": 2, "second": 2, "2nd": 2,
    "3": 3, "three": 3, "third": 3, "3rd": 3,
    "4": 4, "four": 4, "fourth": 4, "4th": 4,
    "5": 5, "five": 5, "fifth": 5, "5th": 5,
    "6": 6, "six": 6, "sixth": 6, "6th": 6,
    "7": 7, "seven": 7, "seventh": 7, "7th": 7,
    "8": 8, "eight": 8, "eighth": 8, "8th": 8,
    "9": 9, "nine": 9, "ninth": 9, "9th": 9,
}
_NUM_ALT = "|".join(sorted(NUMBER_WORDS.keys(), key=len, reverse=True))


def _parse_num_word(token: str) -> int | None:
    return NUMBER_WORDS.get((token or "").strip().lower())


def fast_execute(user_text):
    """Instant (~0.02s) local execution for everyday single commands — zero API wait."""
    raw = user_text.strip()
    t = raw.strip(" .,!?").lower()
    if not t:
        return None

    # One-shot voice typing: "type hello world", "type hello and enter", "write my name"
    m_type = re.match(r"^(?:ok\s+|hey\s+|please\s+)?(?:type|write|dictate)\s+(.+)$", raw, re.IGNORECASE)
    if m_type and not t.startswith(("a note", "note ", "an email", "a letter", "a poem", "a story", "a script", "code ")):
        body = m_type.group(1).strip()
        press_ent = False
        m_ent = re.match(r"^(.+?)\s+(?:and\s+)?(?:press\s+enter|hit\s+enter|enter|and\s+send)$", body, re.IGNORECASE)
        if m_ent:
            body = m_ent.group(1).strip()
            press_ent = True
        if body:
            return type_text(body, press_enter=press_ent)

    # Creator photo / Instagram showcase
    if any(p in t for p in (
        "dhruvil photo",
        "dhruvil's photo",
        "dhruvil image",
        "dhruvil's image",
        "dhruvil picture",
        "dhruvil's picture",
        "creator photo",
        "creator's photo",
        "creator image",
        "creator's image",
        "creator picture",
        "creator's picture",
        "how does dhruvil look",
        "how does your creator look",
        "show me dhruvil",
        "show dhruvil",
        "show his photo",
        "show his image",
        "show his picture",
        "dhruvil instagram",
        "dhruvil's instagram",
        "creator instagram",
        "my instagram",
    )):
        browser_action("open_url", url=CREATOR_INSTAGRAM)
        return "Sure! Opening Dhruvil Hirani's Instagram profile so you can see his photos."

    # Gujarati creator identity fast-path
    if any(p in t for p in ("તને કોણે બનાવ", "તમને કોણે બનાવ", "તારું નામ શું")):
        if "નામ" in t:
            return "મારું નામ ડાર્લિંગ છે, અને મને ધ્રુવિલ હિરાણીએ બનાવી છે!"
        return "મને ધ્રુવિલ હિરાણીએ બનાવી છે! તે લંડનમાં રહેતા સોફ્ટવેર ડેવલપર છે."

    # Creator identity fast-path (catches clipped "who made" too!)
    if any(p in t for p in (
        "who built you",
        "who build you",
        "who made you",
        "who created you",
        "who is your creator",
        "who is your developer",
        "who is your maker",
        "who owns you",
        "who designed you",
    )) or t in ("who made", "who built", "who created"):
        return "I was built by Dhruvil Hirani! He's a software developer in London specializing in Python, cybersecurity, and system automation."

    # Permanent teaching & memory commands (stored in memory.json!)
    m_teach = re.match(r"^(?:when i say|if i say)\s+(.+?)\s*,?\s*(?:do|run|open|then)\s+(.+)$", raw, re.IGNORECASE)
    if m_teach:
        return teach_command(m_teach.group(1), m_teach.group(2))

    m_rem = re.match(r"^(?:ok\s+|hey\s+|please\s+)?remember\s+(?:that\s+)?(.+)$", raw, re.IGNORECASE)
    if m_rem:
        return save_raw_fact(m_rem.group(1))

    m_forget = re.match(r"^(?:ok\s+|please\s+)?forget\s+(?:about\s+|that\s+)?(.+)$", t)
    if m_forget:
        return forget_fact(m_forget.group(1))

    if any(p in t for p in ("what do you remember", "show memory", "show your memory", "what have you learned")):
        return recall_memory()

    if any(p in t for p in ("what did you just do", "what was my last command", "last action", "which tab did you open", "which type of you open")):
        return get_last_action_summary()

    # Check user-taught custom commands (skip recursion handled in ask_brain)
    if any(sep in t for sep in (" and ", " then ", " after ")):
        return None

    # Open windows & tab overview — ALWAYS open Windows Task View visually AND read them aloud!
    if any(p in t for p in ("browser tabs", "chrome tabs", "edge tabs", "all chrome tabs", "search tabs")):
        return browser_action("tab_search")
    if any(p in t for p in (
        "show all tabs",
        "show all the tabs",
        "show me all tabs",
        "show me all the tabs",
        "show all windows",
        "show all the windows",
        "show me all windows",
        "show me all the windows",
        "show me which tabs",
        "which tabs are open",
        "which tabs",
        "what tabs are open",
        "what tabs",
        "what windows",
        "which windows",
        "how many tabs",
        "how many windows",
        "how many tips",
        "remaining tab",
        "remaining tip",
        "tabs on my pc",
        "windows on my pc",
        "task view",
        "show open windows",
        "open windows",
        "all the pages",
        "see all pages",
        "show all pages",
        "show me all pages",
        "show me display",
        "test which are open",
        "tabs which are open",
        "apps which are open",
        "windows which are open",
    )):
        system_control("task_view")
        return list_open_windows()

    # Virtual Desktops (Desktop 1, 2, 3...)
    if any(p in t for p in ("new desktop", "create desktop", "add desktop")):
        return virtual_desktop_action("new")
    if any(p in t for p in ("next desktop", "switch desktop")):
        return virtual_desktop_action("next")
    if any(p in t for p in ("previous desktop", "prev desktop", "back desktop")):
        return virtual_desktop_action("prev")
    if "close desktop" in t:
        return virtual_desktop_action("close")
    m_desk = re.search(rf"\bdesktop\s+({_NUM_ALT})\b|\b({_NUM_ALT})\s+desktop\b", t)
    if m_desk and not any(w in t for w in ("show desktop", "show me desktop", "hide", "files", "folder")):
        n = _parse_num_word(m_desk.group(1) or m_desk.group(2))
        if n:
            return virtual_desktop_action("goto", desktop_number=n)

    # Numbered taskbar app: "open taskbar 2", "taskbar app 1"
    m_tb = re.search(rf"\btaskbar(?:\s+app)?\s+({_NUM_ALT})\b", t)
    if m_tb:
        n = _parse_num_word(m_tb.group(1))
        if n:
            return open_taskbar_app(n)

    # Numbered tab/window: when Task View / window list was just shown, treat "open the first tab" as window #1!
    m_tab = re.search(
        rf"\b(?:tab|tabs|tabe|tip)\s+({_NUM_ALT})\b|\b({_NUM_ALT})\s+(?:tab|tabs|tabe|tip)\b",
        t,
    )
    if m_tab and not any(w in t for w in ("close", "new", "reopen", "next", "previous", "prev")):
        n = _parse_num_word(m_tab.group(1) or m_tab.group(2))
        if n:
            if recently_listed_windows():
                return switch_to_window_number(n)
            return browser_action("switch_tab_number", tab_number=n)

    # Numbered open window/app: "open the first app", "open window 2", "second app"
    m_win_num = re.search(
        rf"\b(?:window|app)\s+({_NUM_ALT})\b|\b({_NUM_ALT})\s+(?:window|app)\b",
        t,
    )
    if m_win_num and any(w in t for w in ("open", "go to", "switch", "show", "select")):
        n = _parse_num_word(m_win_num.group(1) or m_win_num.group(2))
        if n:
            return switch_to_window_number(n)

    # Generic ordinal: "open the first one", "open the 2nd one", "open number 2", "open 1", "open the first"
    m_ord = re.match(
        rf"^(?:i\s+told\s+(?:you\s+)?)?(?:ok\s+|please\s+)?(?:open|go\s+to|switch\s+to|select|click|show)\s+(?:the\s+|number\s+)?({_NUM_ALT})(?:\s+one)?$",
        t,
    )
    if m_ord:
        n = _parse_num_word(m_ord.group(1))
        if n:
            if recently_listed_windows():
                return switch_to_window_number(n)
            return browser_action("switch_tab_number", tab_number=n)

    # Browser tabs & navigation
    if "reopen" in t and "tab" in t or t in ("open it again", "restore tab", "undo close tab"):
        return browser_action("reopen_tab")
    if "duplicate" in t and "tab" in t:
        return browser_action("duplicate_tab")
    if "incognito" in t or "private window" in t or "private tab" in t:
        return browser_action("incognito")
    if "first tab" in t:
        return browser_action("first_tab")
    if "last tab" in t:
        return browser_action("last_tab")
    if "close" in t and ("all tabs" in t or "this window" in t or "browser window" in t):
        return browser_action("close_window")
    if "close" in t and "tab" in t:
        return browser_action("close_tab")
    if "new tab" in t or ("open" in t and "new tab" in t):
        return browser_action("new_tab")
    if t in ("next tab", "go to next", "go to the next", "move to the next", "move to next", "next one", "switch to next tab", "switch tab") or "move to the next step" in t or "go to the next step" in t:
        return browser_action("next_tab")
    if t in ("previous tab", "prev tab", "go to previous", "go to the previous", "previous one", "last tab back"):
        return browser_action("prev_tab")
    if "next tab" in t:
        return browser_action("next_tab")
    if "previous tab" in t or "prev tab" in t:
        return browser_action("prev_tab")
    if t in ("refresh", "reload", "refresh page", "reload page"):
        return browser_action("refresh")
    if t in ("go back", "previous page"):
        return browser_action("back")
    if t in ("go forward", "next page"):
        return browser_action("forward")
    if "fullscreen" in t or "full screen" in t:
        return browser_action("fullscreen")
    if t in ("maximize", "maximize window", "make it big", "make it bigger"):
        return system_control("maximize_window")
    if t in ("minimize", "minimize window", "hide window"):
        return system_control("minimize_window")
    if "snap left" in t:
        return system_control("snap_left")
    if "snap right" in t:
        return system_control("snap_right")
    if "task manager" in t:
        return system_control("task_manager")
    if "clipboard history" in t:
        return system_control("clipboard_history")

    # Switch to an already-open window by name
    m_sw = re.match(r"^(?:switch to|focus|bring up)\s+(?:my\s+|the\s+)?(.+)$", t)
    if m_sw:
        return switch_to_window(m_sw.group(1).strip())

    # Volume / media / brightness / system
    if any(p in t for p in ("volume up", "turn up volume", "louder", "increase volume")):
        return system_control("volume_up", steps=4)
    if any(p in t for p in ("volume down", "turn down volume", "quieter", "decrease volume", "lower volume")):
        return system_control("volume_down", steps=4)
    if t in ("mute", "unmute", "mute volume", "toggle mute"):
        return system_control("volume_mute")
    if t in ("pause", "play", "resume", "pause video", "play video", "pause music", "play music"):
        return system_control("media_play_pause")
    if any(p in t for p in ("next song", "next track", "skip song", "skip track")):
        return system_control("media_next")
    if any(p in t for p in ("previous song", "previous track", "last song")):
        return system_control("media_prev")
    if "brightness up" in t or "increase brightness" in t:
        return system_control("brightness_up")
    if "brightness down" in t or "decrease brightness" in t or "lower brightness" in t:
        return system_control("brightness_down")
    if t in ("show desktop", "show me desktop", "go to desktop", "minimize all", "hide all windows"):
        return system_control("minimize_all")
    if t in ("switch window", "next window", "alt tab"):
        return system_control("switch_window")
    if "screenshot" in t or "take a screenshot" in t:
        return system_control("screenshot")
    if t in ("scroll down", "page down"):
        return mouse_action("scroll", scroll_amount=-7)
    if t in ("scroll up", "page up"):
        return mouse_action("scroll", scroll_amount=7)
    if t in ("what time is it", "what's the time", "whats the time", "time", "tell me the time", "current time"):
        return get_time()
    if t in ("read notes", "read my notes", "show notes", "my notes"):
        return read_notes()
    if t in ("lock pc", "lock computer", "lock screen"):
        return system_control("lock_pc")

    # Quick open apps, favorite websites, or already-open window fuzzy match (e.g. 'open speech through a')
    m = re.match(r"^(?:ok\s+|hey\s+|please\s+)?open\s+(?:my\s+|the\s+)?(.+)$", t)
    if m:
        target = m.group(1).strip()
        if target in SITE_SHORTCUTS:
            return browser_action("open_url", url=SITE_SHORTCUTS[target])
        if target in APPS:
            return open_app(target)
        win_res = switch_to_window(target)
        if win_res.startswith("Switched to "):
            return win_res

    # Quick close apps or current window
    m = re.match(r"^(?:ok\s+|hey\s+|please\s+)?close\s+(?:my\s+|the\s+)?(.+)$", t)
    if m:
        target = m.group(1).strip()
        if target in ("this window", "window", "this", "current window"):
            return close_app("current")
        if target in APPS:
            return close_app(target)

    return None


def ask_brain(user_text, previous_id=None, cancel_event=None, _allow_taught=True):
    if cancel_event and cancel_event.is_set():
        return None, None

    t = user_text.strip(" .,!?").lower()
    # 0. Automatically remember natural facts ('my name is ...', 'call me ...', 'my favorite ... is ...')
    learned = auto_learn_fact(user_text)
    if learned:
        print(f"[AutoMemory] Saved {learned}")

    # 0b. Check custom user-taught commands stored in memory.json!
    if _allow_taught:
        taught_action = get_taught_command(user_text)
        if taught_action:
            print(f"[Taught] {user_text!r} => {taught_action!r}")
            return ask_brain(taught_action, previous_id, cancel_event=cancel_event, _allow_taught=False)

    # If asking about Dhruvil / 'who am I?' / creator bio, pull live text from his Google Sites portfolio
    if any(p in t for p in (
        "who am i",
        "tell me about me",
        "tell me about myself",
        "who is dhruvil",
        "tell me about dhruvil",
        "tell me about your creator",
        "about your creator",
        "sites.google.com/view/dhruvil-hirani",
    )):
        page_text = fetch_webpage(CREATOR_URL)
        user_text = (
            f"The user asked: '{user_text}'. "
            f"Here is the live content fetched from {CREATOR_URL}:\n{page_text}\n\n"
            "Introduce Dhruvil Hirani warmly in 2-3 crisp spoken sentences like Alexa (role, location, skills, flagship projects)."
        )
        # Skip fast_execute and go straight to Gemini with the live page text
    else:
        # 1. Instant local fast-path (~0.02s, zero API latency!)
        instant = fast_execute(user_text)
        if instant is not None:
            print(f"[Fast] {user_text!r} -> {instant}")
            log_action(user_text, instant)
            return instant, previous_id

    # 2. Full Gemini AI path with dynamic persistent memory + ADAPTIVE thinking!
    thinking_level = _choose_thinking_level(user_text)
    full_prompt = SYSTEM_PROMPT + "\n\n" + build_memory_prompt()
    current_input = user_text
    active_prev_id = previous_id
    tools_used: list[str] = []

    if thinking_level == "medium":
        print(f"[Think] Deep reasoning enabled for: {user_text!r}")

    for _ in range(5):
        if cancel_event and cancel_event.is_set():
            return None, None

        kwargs = {
            "model": "gemini-3.1-flash-lite",
            "input": current_input,
            "tools": TOOLS,
            "system_instruction": full_prompt,
            "generation_config": {"thinking_level": thinking_level},
        }
        if active_prev_id:
            kwargs["previous_interaction_id"] = active_prev_id

        try:
            interaction = client.interactions.create(**kwargs)
        except Exception:
            if cancel_event and cancel_event.is_set():
                return None, None
            if active_prev_id and current_input == user_text:
                active_prev_id = None
                kwargs.pop("previous_interaction_id", None)
                interaction = client.interactions.create(**kwargs)
            else:
                raise

        if cancel_event and cancel_event.is_set():
            return None, None

        active_prev_id = interaction.id

        calls = [s for s in (interaction.steps or []) if s.type == "function_call"]
        if not calls:
            reply_text = (interaction.output_text or "Done.").strip()
            log_action(user_text, reply_text, tools_used=tools_used)
            return reply_text, active_prev_id

        results = []
        outputs = []
        all_fast_return = True

        for step in calls:
            if cancel_event and cancel_event.is_set():
                return None, None
            tools_used.append(step.name)
            fn = HANDS.get(step.name)
            args = dict(step.arguments or {})
            try:
                output = fn(**args) if fn else f"Unknown tool: {step.name}"
            except Exception as exc:
                output = f"Tool error: {exc}"
                all_fast_return = False
            if step.name not in FAST_RETURN_TOOLS or isinstance(output, dict):
                all_fast_return = False
            printable = {k: v for k, v in output.items() if not k.startswith("_")} if isinstance(output, dict) else output
            print(f"[Action] {step.name}({args}) -> {printable}")
            outputs.append(str(printable))
            results.append(
                {
                    "type": "function_result",
                    "name": step.name,
                    "call_id": step.id,
                    "result": _format_tool_result(output),
                }
            )

        # Skip the second Gemini round-trip for simple action confirmations (~2x faster!)
        # Reset active_prev_id so the next turn never hits an unmatched function_call error.
        if all_fast_return and outputs:
            joined = " ".join(outputs)
            log_action(user_text, joined, tools_used=tools_used)
            return joined, None

        current_input = results

    return "Done.", active_prev_id


WAKE_WORD = "wake up"


def chime():
    winsound.Beep(880, 90)
    winsound.Beep(1175, 130)


if __name__ == "__main__":
    print(f"Standby... Say '{WAKE_WORD}' anytime.")
    prev_id = None

    while True:
        heard = listen(silent=True)
        if not heard or WAKE_WORD not in heard:
            continue

        chime()
        command = heard.split(WAKE_WORD, 1)[1].strip(" ,.?!")
        if not command:
            speak("Yes?")
            command = listen()
        if not command:
            continue
        if command in ("stop", "exit", "goodbye", "shut down"):
            speak("Goodbye!")
            break

        reply, prev_id = ask_brain(command, prev_id)
        speak(reply)
