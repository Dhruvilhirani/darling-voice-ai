from concurrent.futures import ThreadPoolExecutor
import speech_recognition as sr
from mouth import speak

_recognizer = sr.Recognizer()
_recognizer.pause_threshold = 0.45
_recognizer.non_speaking_duration = 0.25
_recognizer.dynamic_energy_threshold = False
_calibrated = False
_mic_ctx = None
_source = None

# "auto" = parallel English (en-IN) + Gujarati (gu-IN), or lock to "en-IN" / "gu-IN"
_language_mode = "auto"
_executor = ThreadPoolExecutor(max_workers=2)


def set_language(mode: str) -> str:
    global _language_mode
    m = (mode or "auto").strip().lower()
    if m in ("gu", "gu-in", "gujarati"):
        _language_mode = "gu-IN"
        return "Gujarati"
    if m in ("en", "en-in", "en-us", "english"):
        _language_mode = "en-IN"
        return "English"
    _language_mode = "auto"
    return "Auto (English + Gujarati)"


def get_language() -> str:
    return _language_mode


def _ensure_mic():
    global _mic_ctx, _source, _calibrated
    if _source is None or getattr(_source, "stream", None) is None:
        _mic_ctx = sr.Microphone()
        _source = _mic_ctx.__enter__()
        if not _calibrated:
            _recognizer.adjust_for_ambient_noise(_source, duration=0.45)
            _recognizer.energy_threshold = max(120, min(_recognizer.energy_threshold, 450))
            _calibrated = True
    return _source


def _reset_mic():
    global _mic_ctx, _source
    try:
        if _mic_ctx is not None:
            _mic_ctx.__exit__(None, None, None)
    except Exception:
        pass
    _mic_ctx = None
    _source = None


def _stt_one(audio, lang: str) -> tuple[str, float]:
    """Run Google STT for one language and return (transcript, confidence)."""
    try:
        res = _recognizer.recognize_google(audio, language=lang, show_all=True)
        if isinstance(res, dict) and res.get("alternative"):
            best = res["alternative"][0]
            txt = str(best.get("transcript", "")).strip()
            conf = float(best.get("confidence", 0.72))
            return txt, conf
    except Exception:
        pass
    return "", 0.0


def listen(silent=False, max_seconds=7):
    try:
        source = _ensure_mic()
        if not silent:
            print("Listening...")
        audio = _recognizer.listen(source, timeout=3.5, phrase_time_limit=max_seconds)
    except sr.WaitTimeoutError:
        return ""
    except Exception:
        _reset_mic()
        return ""

    if _language_mode in ("en-IN", "gu-IN"):
        text, _ = _stt_one(audio, _language_mode)
        if text:
            print(f"You said ({_language_mode}): {text}")
            return text.lower()
        if not silent:
            print("Didn't catch that.")
        return ""

    # Auto bilingual mode: query en-IN and gu-IN in parallel (zero extra latency!)
    fut_en = _executor.submit(_stt_one, audio, "en-IN")
    fut_gu = _executor.submit(_stt_one, audio, "gu-IN")
    en_txt, en_conf = fut_en.result()
    gu_txt, gu_conf = fut_gu.result()

    chosen = ""
    if gu_txt and (not en_txt or gu_conf > en_conf + 0.03):
        chosen = gu_txt
    elif en_txt:
        chosen = en_txt
    elif gu_txt:
        chosen = gu_txt

    if chosen:
        print(f"You said: {chosen}")
        return chosen.lower()
    if not silent:
        print("Didn't catch that.")
    return ""


if __name__ == "__main__":
    speak("I am listening in English and Gujarati!")
    heard = listen()
    if heard:
        speak(heard)
