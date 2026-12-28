import speech_recognition as sr
from mouth import speak

_recognizer = sr.Recognizer()
_recognizer.pause_threshold = 0.45
_recognizer.non_speaking_duration = 0.25
_recognizer.dynamic_energy_threshold = False
_calibrated = False
_mic_ctx = None
_source = None


def _ensure_mic():
    global _mic_ctx, _source, _calibrated
    if _source is None or getattr(_source, "stream", None) is None:
        _mic_ctx = sr.Microphone()
        _source = _mic_ctx.__enter__()
        if not _calibrated:
            _recognizer.adjust_for_ambient_noise(_source, duration=0.45)
            # Reliable range: ignores quiet hum without going deaf from Realtek suppression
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

    try:
        text = _recognizer.recognize_google(audio)
        print(f"You said: {text}")
        return text.lower()
    except sr.UnknownValueError:
        if not silent:
            print("Didn't catch that.")
        return ""
    except sr.RequestError as e:
        print(f"Speech service error: {e}")
        return ""


if __name__ == "__main__":
    speak("I am listening. Say something!")
    heard = listen()
    if heard:
        speak(f"You said: {heard}")
    else:
        speak("Sorry, I did not hear anything.")
