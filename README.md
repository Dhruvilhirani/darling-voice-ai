# D.A.R.L.I.N.G. — Voice-Controlled Windows AI Assistant

A fast, voice-first Windows desktop AI assistant with a **60 FPS holographic Iron Man / J.A.R.V.I.S.-inspired HUD**, natural **Alexa-like neural voice**, **adaptive thinking**, **permanent memory**, and full **Windows PC control**.

## Features

- **Natural Voice Wake & Sleep:** Runs silently in the background — say **`"Wake up"`** or **`"Hey Darling"`** to pop open the glowing HUD, and **`"Go to sleep"`** to hide it back to standby.
- **Zero-Lag Holographic HUD (`hud/index.html` + `hud_app.py`):**
  - 60 FPS additive neon bloom Arc-Reactor animation with 3D tilted orbital ring, radar sweep, floating particles, and curved 45-bar audio spectrum.
  - Real-time Windows telemetry (`CPU`, `RAM`, `Storage`, `Battery/AC`, `Network`, `Open Windows`, `Saved Facts`, `Taught Commands`).
  - Live timestamped **Neural Feed**, clickable **Active Windows** switcher, quick-action dock, and command input bar.
- **Alexa-Like Neural Voice (`mouth.py`):** Powered by `edge-tts` (`en-US-AriaNeural`) played via Windows MCI with disk caching (`.tts_cache/`) for near-instant common replies, 25ms mid-sentence interruption, and offline `Microsoft Zira Desktop` fallback.
- **Adaptive Thinking Brain (`brain.py`):**
  - `<1 ms` local fast-path for everyday commands (tabs, apps, volume, media, brightness, desktop switching, time, typing).
  - `gemini-3.1-flash-lite` with `thinking_level="minimal"` for fast actions and **`thinking_level="medium"`** for questions, math, planning, and multi-step reasoning.
- **Permanent Memory (`memory.py`):** Auto-generates `memory.json` with 34 Windows PC basics, auto-learns personal facts (`"My name is..."`, `"My favorite ... is ..."`), supports custom taught voice shortcuts (`"When I say X, do Y"`), and keeps recent action history.
- **Full Windows PC Control (`hands.py`, 21 tools):**
  - Open/close apps & websites, full browser tab control (close/reopen/next/prev/numbered tabs/tab search), Task View (`Shell.Application.WindowSwitcher`), virtual desktops (`Desktop 1/2/3`), taskbar apps (`Win+1..9`), window snapping.
  - Screen vision (`see_screen`) with accurate `0–1000` normalized mouse clicking (`mouse_action`), typing & shortcuts (`type_text`, `press_hotkey`), continuous **Voice Typing Mode** (`"Start typing"` / `"Stop typing"`).
  - Volume, media, brightness, screenshots, clipboard, file management, notes, and PowerShell automation (with hard safety guard against catastrophic OS-wiping commands).
- **Mid-Task Interrupt:** Say **`"Leave it"`** (or click the reactor) anytime to stop a running task and cut off speech immediately.

## Setup (Windows)

1. **Clone the repository:**
   ```powershell
   git clone https://github.com/Dhruvilhirani/darling-voice-ai.git
   cd darling-voice-ai
   ```

2. **Install dependencies:**
   ```powershell
   pip install -r requirements.txt
   ```

3. **Set your Gemini API key** (get one from [Google AI Studio](https://aistudio.google.com/api-keys)):
   ```powershell
   setx GEMINI_API_KEY "YOUR_API_KEY"
   ```
   *(Open a new terminal after running `setx`.)*

4. **Launch D.A.R.L.I.N.G.:**
   ```powershell
   python orb.py
   ```
   Or run silently in the background (great for Windows Startup):
   ```powershell
   pythonw orb.py --hidden
   ```

## Voice Commands

| Command | What it does |
|---|---|
| `"Wake up"` / `"Hey Darling"` | Pops up the HUD & starts listening |
| `"Go to sleep"` | Hides HUD & keeps listening in background |
| `"Leave it"` / `"Stop"` / `"Cancel"` | Interrupts the current task & speech |
| `"Show me all tabs"` | Opens Windows Task View & reads open windows |
| `"Open the first tab"` / `"Open tab 2"` | Switches to numbered tab or window |
| `"Open desktop 2"` | Switches to (or creates) Virtual Desktop 2 |
| `"Start typing"` / `"Stop typing"` | Toggles continuous voice dictation |
| `"Type hello and send"` | Types text into the active box & hits Enter |
| `"Remember my ... is ..."` | Saves a fact permanently to `memory.json` |
| `"When I say X, do Y"` | Teaches a custom voice shortcut |
| `"Shut down darling"` | Exits the background app completely |

## Project Structure

- `orb.py` — Entry launcher
- `hud_app.py` — Local HTTP bridge, Edge/Chrome `--app` HUD window manager & voice loop
- `hud/index.html` — 60 FPS holographic Arc-Reactor HUD UI
- `brain.py` — Instant fast-path, Gemini Interactions API tool loop & adaptive thinking
- `hands.py` — 21 Windows PC automation & vision tools
- `ears.py` — Persistent microphone listener (`SpeechRecognition` + `PyAudio`)
- `mouth.py` — Cached `edge-tts` neural voice + offline Zira fallback
- `memory.py` — Persistent memory store & PC basics (writes local `memory.json`)
- `clap.py` — Optional clap detector module

## Privacy & Security

Local personal files (`memory.json`, `nova_log.txt`, `notes.txt`, `.hud_profile/`, `.tts_cache/`) and API keys are excluded via `.gitignore`. Never commit your `GEMINI_API_KEY`.
