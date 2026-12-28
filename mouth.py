"""Natural Alexa-like neural voice output (edge-tts en-US-AriaNeural + disk cache + Zira fallback)."""

from __future__ import annotations

import asyncio
import ctypes
import hashlib
import re
import subprocess
import threading
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
CACHE_DIR = APP_DIR / ".tts_cache"
CACHE_DIR.mkdir(exist_ok=True)

# Warm, natural neural voices: English (Alexa-like) + Gujarati (native female)
EN_VOICE = "en-US-AriaNeural"
GU_VOICE = "gu-IN-DhwaniNeural"
NEURAL_RATE = "+5%"
_GUJARATI_RE = re.compile(r"[\u0A80-\u0AFF]")

_MCI = ctypes.windll.winmm.mciSendStringW
_ALIAS = "darling_tts"
_lock = threading.Lock()
_stop_flag = threading.Event()
_ps_fallback = None


def _clean_for_speech(text: str) -> str:
    """Strip code blocks, coordinates, markdown, and raw technical symbols so replies sound human."""
    s = str(text or "")
    s = re.sub(r"```[\s\S]*?```", " ", s)
    s = s.replace("`", "")
    s = re.sub(r"\(\s*\d+\s*,\s*\d+\s*\)", "", s)
    s = re.sub(r"https?://\S+", "", s)
    s = re.sub(r"[*_#{}[\]|<>]", " ", s)
    s = " ".join(s.split()).strip()
    if len(s) > 360:
        s = s[:360].rsplit(" ", 1)[0] + "."
    return s


def _pick_voice(text: str) -> str:
    return GU_VOICE if _GUJARATI_RE.search(text or "") else EN_VOICE


def _cache_path(text: str, voice: str) -> Path:
    key = hashlib.sha1(f"{voice}|{NEURAL_RATE}|{text}".encode("utf-8")).hexdigest()[:16]
    return CACHE_DIR / f"{key}.mp3"


async def _synthesize_async(text: str, voice: str, out_path: Path) -> None:
    import edge_tts

    tmp_path = out_path.with_suffix(".tmp")
    comm = edge_tts.Communicate(text, voice=voice, rate=NEURAL_RATE)
    await comm.save(str(tmp_path))
    if tmp_path.exists() and tmp_path.stat().st_size > 200:
        tmp_path.replace(out_path)


def _get_or_create_mp3(text: str) -> Path | None:
    voice = _pick_voice(text)
    path = _cache_path(text, voice)
    if path.exists() and path.stat().st_size > 200:
        return path
    try:
        asyncio.run(_synthesize_async(text, voice, path))
        return path if path.exists() and path.stat().st_size > 200 else None
    except Exception:
        return None


def _play_mp3(path: Path) -> bool:
    buf = ctypes.create_unicode_buffer(128)
    _MCI(f"close {_ALIAS}", None, 0, 0)
    if _MCI(f'open "{path}" type mpegvideo alias {_ALIAS}', buf, 128, 0) != 0:
        return False
    _MCI(f"status {_ALIAS} length", buf, 128, 0)
    try:
        length_ms = int(buf.value or "0")
    except Exception:
        length_ms = 0

    if _MCI(f"play {_ALIAS}", None, 0, 0) != 0:
        _MCI(f"close {_ALIAS}", None, 0, 0)
        return False

    # Poll cleanly so stop_speaking() cuts audio within ~25ms!
    deadline = time.monotonic() + (length_ms / 1000.0) + 0.6 if length_ms > 0 else time.monotonic() + 12.0
    while time.monotonic() < deadline:
        if _stop_flag.is_set():
            break
        _MCI(f"status {_ALIAS} mode", buf, 128, 0)
        if buf.value.lower() not in ("playing", "seeking"):
            break
        time.sleep(0.03)

    _MCI(f"stop {_ALIAS}", None, 0, 0)
    _MCI(f"close {_ALIAS}", None, 0, 0)
    return True


def _get_fallback_speaker():
    global _ps_fallback
    if _ps_fallback is None or _ps_fallback.poll() is not None:
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            "try { $s.SelectVoice('Microsoft Zira Desktop') } catch {}; "
            "$s.Rate = 1; "
            "while (($line = [Console]::In.ReadLine()) -ne $null) { "
            "if ($line.Length -gt 0) { $s.Speak($line) }; "
            "[Console]::Out.WriteLine('DONE'); [Console]::Out.Flush() }"
        )
        _ps_fallback = subprocess.Popen(
            ["powershell", "-NoProfile", "-Command", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    return _ps_fallback


def _speak_fallback(text: str) -> None:
    try:
        proc = _get_fallback_speaker()
        proc.stdin.write(text + "\n")
        proc.stdin.flush()
        proc.stdout.readline()
    except Exception:
        pass


def warmup() -> None:
    """Pre-cache common Alexa-style quick replies so they play instantly (0.01s!)."""
    common = [
        "Hi! I'm listening.",
        "Sure, what can I do for you?",
        "Got it!",
        "Done!",
        "Okay, stopped.",
        "Okay, typing mode is on.",
        "Got it, typing mode is off.",
        "Okay, going to sleep. Just say wake up whenever you need me.",
        "Goodbye!",
    ]

    def _init():
        for phrase in common:
            _get_or_create_mp3(phrase)

    threading.Thread(target=_init, daemon=True).start()


def stop_speaking() -> None:
    """Immediately cut off any speech currently playing."""
    _stop_flag.set()
    try:
        _MCI(f"stop {_ALIAS}", None, 0, 0)
        _MCI(f"close {_ALIAS}", None, 0, 0)
    except Exception:
        pass
    global _ps_fallback
    proc = _ps_fallback
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
        except Exception:
            pass
    _ps_fallback = None


def speak(text: str) -> None:
    clean = _clean_for_speech(text)
    print(f"AI: {clean}")
    if not clean:
        return
    with _lock:
        _stop_flag.clear()
        mp3 = _get_or_create_mp3(clean)
        if _stop_flag.is_set():
            return
        if mp3 is not None and _play_mp3(mp3):
            return
        if not _stop_flag.is_set():
            _speak_fallback(clean)


if __name__ == "__main__":
    speak("Hi! I'm Darling, now with a warm, natural voice and real thinking power. How can I help you today?")
