<div align="center">

<img src="ocean/ui/ocean.png" width="120" alt="OCEAN logo">

# OCEAN — your own JARVIS-style AI for Windows

**Talk to your laptop in Hindi, English or Hinglish — and it actually does the work.**
Opens apps, plays songs, writes and sends designed emails, makes Excel / PDF / Word / PowerPoint files, edits videos,
browses websites by itself, builds 3D holograms with hand gestures, studies with you, guards your laptop,
and lets you control everything from your phone.

[![License: MIT](https://img.shields.io/badge/License-MIT-19e3ff.svg)](LICENSE)
![Windows 10/11](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6?logo=windows)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![Gemini](https://img.shields.io/badge/AI-Google%20Gemini-8E75B2?logo=googlegemini&logoColor=white)
![Tools](https://img.shields.io/badge/tools-218-19e3ff)
![Cost](https://img.shields.io/badge/cost-free%20tier-2ea44f)

[Features](#-what-ocean-can-do) · [Install](#-install-in-5-minutes) · [Costs & APIs](#-what-it-costs--which-apis) ·
[Privacy](#-privacy--security) · [All tools](docs/TOOLS.md) · [Google setup](docs/GOOGLE_SETUP.md) ·
[Phone app](docs/PHONE_APP.md) · [FAQ](docs/FAQ.md)

<br><br>

<img src="docs/images/hud.png" width="860" alt="OCEAN desktop HUD">

<sub>The desktop HUD — talk to it, type to it, or let it watch your screen.</sub>

<br><br>

<img src="docs/images/phone-home.jpg" width="250" alt="OCEAN phone remote — home">
&nbsp;&nbsp;
<img src="docs/images/phone-connect.jpg" width="250" alt="OCEAN phone remote — connect">

<sub>The Android remote — control your PC from the same Wi-Fi or from anywhere.</sub>

<br><br>

**⭐ If OCEAN is useful to you, please star the repo — it helps more people find it!**

</div>

---

## ✨ Why OCEAN?

| | |
|---|---|
| 🎙️ **Real voice conversation** | Gemini Live native audio — natural, interruptible, always listening (no wake word needed). Hindi, English, Hinglish. |
| 🛠️ **218 tools in 46 modules** | She doesn't just chat — every request runs a real tool on your PC, and an *action guard* stops her from "pretending" she did something. |
| 💸 **Free to run** | Needs only a free Google Gemini API key. Everything else is free / open source. |
| 🔒 **Your data stays on your laptop** | Settings, memories, Face ID and Voice ID live in `%USERPROFILE%\.ocean` — secrets sealed with Windows DPAPI. |
| 📱 **Phone remote** | Android app: control the laptop from the same Wi-Fi or from anywhere (free Cloudflare tunnel), PIN pairing + fingerprint. |
| 🧠 **Learns & upgrades herself** | Remembers lessons you teach her, and can rewrite her own code with `self_upgrade` (with rollback). |
| 🖥️ **Holo HUD** | A cyan Iron-Man style desktop HUD with an arc-reactor core that reacts to her voice. |

## 🧭 What OCEAN can do

A short tour — the full, auto-generated list of every tool is in **[docs/TOOLS.md](docs/TOOLS.md)**.

| Area | Examples of what you can say | Tools |
|---|---|---|
| 🖥️ **Laptop control** | "Chrome kholo", "volume 40 karo", "brightness kam", "laptop slow kyu hai?", "screenshot lo", "lock karo" | apps, system, computer, daily |
| 🎵 **Music & media** | "Arijit ke gaane chalao", "next", "pause", "ye kaunsa gaana hai?", "download wali movie VLC mein chalao" | apps, system |
| 📁 **Files** | "kal wali PDF dhoondo", "downloads saaf karo", "sabse badi files dikhao", "isko desktop pe copy karo" | files (instant index), Recycle-Bin deletes |
| ✉️ **Gmail & Drive** | "inbox padho", "X ko 2 page ka decorative email bhejo PDF ke saath", "Drive pe upload karo" | mail, mail_more, drive, styles (100 designs) |
| 📄 **Documents** | "Excel bana do with pie chart", "5 slide ki PPT", "invoice bana ke mail kar do" | docs, files_any, writer, freelance |
| 🌐 **Own browser panel** | "browser mein khol ke search karo", "ye form bhar do", "is page pe kya likha hai?" — logins stay saved | browser (Chrome DevTools Protocol), webagent |
| 🔎 **Research** | "aaj ki news", "iska comparison karo", "Wikipedia pe batao", "ye video summarise karo" | web, ytwatch, videolearn |
| 🎬 **Creator studio** | "video trim karo", "captions lagao", "silence kaat do", "Reel size mein karo", "background hatao", "photo HD karo" | studio (FFmpeg, faster-whisper, rembg, Real-ESRGAN) |
| 🎨 **AI images & video** | "anime style poster banao", "is photo ko animate karo", "2 sec ka cinematic clip" | creative (free FLUX + Wan 2.2), 53 styles |
| ▶️ **YouTube** | "mere channel ke views", "channel analyze karo", "top trending Shorts Excel mein", "hooks likho", "upload schedule karo" | youtube, ytdata, ytwatch, creator, skills |
| 💬 **WhatsApp & Instagram** | "X ko message karo", "unread chats", "Insta DMs padho" | whatsapp, instagram |
| 🧊 **3D holograms** | "ek drone banao", "solar system dikhao", "isko 3D bana do" (air drawing), "STL export karo" | holo (18 tools) + hand gestures |
| 📚 **Study tutor** | "photosynthesis samjhao", "is PDF ke notes", "quiz lo", "exam plan banao", "Pomodoro" | study |
| 👨‍💻 **Coding mode** | "ek to-do app banao", "ye bug fix karo", "Android APK banao", "GitHub repo install karo" | coder, webstudio, github, selfdev |
| 🛡️ **OCEAN Shield** | "laptop safe hai?", "virus scan", "threat hunt", "security update" — defence of *this* laptop only | security (Defender, firewall, startup, hosts) |
| 👁️ **Vision** | "ye kya hai?" (OCEAN Lens via webcam), screen sharing, Face ID lock, hand-gesture mouse | vision, lens |
| 📱 **Phone** | Phone app remote, Telegram alerts, files from phone → laptop | remote, phone |
| 🔌 **Connectors** | "ElevenLabs connector add karo" — any MCP server | connectors |

## 🚀 Install in 5 minutes

### Option A — Download the app (easiest)

1. Go to **[Releases](../../releases/latest)** and download `OCEAN-windows-x64.zip`.
2. Unzip it anywhere (for example `C:\OCEAN`) and run **`OCEAN.exe`**.
   Windows SmartScreen may warn because the app is not code-signed → *More info* → *Run anyway*.
3. OCEAN asks for your **Gemini API key** → get one free at **https://aistudio.google.com/apikey** → paste → Save.
4. Say **"Hello Ocean"**. That's it. 🎉

> Needs the **Microsoft Edge WebView2 runtime** (already on Windows 11; on Windows 10 install it from
> https://developer.microsoft.com/microsoft-edge/webview2/) and a microphone.

### Option B — Run from source

```powershell
git clone https://github.com/vivhhankumar-dot/OCEAN.git
cd OCEAN
powershell -ExecutionPolicy Bypass -File .\setup.ps1            # Python 3.12 + venv + libraries + models
& "$env:USERPROFILE\.ocean-venv\Scripts\python.exe" run_ocean.py
```

Build your own `OCEAN.exe` + Desktop shortcut:

```powershell
powershell -ExecutionPolicy Bypass -File .\setup.ps1 -Build -WithFFmpeg
```

### Optional extras (turn on only what you want)

| Extra | What it unlocks | How |
|---|---|---|
| Google account | Gmail, Google Drive, your YouTube channel(s) | [docs/GOOGLE_SETUP.md](docs/GOOGLE_SETUP.md) (≈10 min, free) |
| FFmpeg | Video studio, screen recording, thumbnails | `winget install Gyan.FFmpeg` (or `setup.ps1 -WithFFmpeg`) |
| Studio engines | Auto captions, background remover, silence cutter, upscaler | say **"studio setup karo"** |
| Phone app | Control the laptop from your phone | [docs/PHONE_APP.md](docs/PHONE_APP.md) |
| Remote from anywhere | Phone works outside your Wi-Fi | put `cloudflared.exe` in `%USERPROFILE%\.ocean\bin` |
| Hugging Face token | More free image / video generations per day | free token → `%USERPROFILE%\.ocean\hf_token.txt` |
| Telegram | Alerts & messages to your phone | bot token + chat id in Settings |
| Ollama | Offline brain when Gemini quota is out | install Ollama, set `ollama_model` in config |
| Face ID / Voice ID | Only you can unlock / talk to OCEAN | say **"face scan karo"** / **"meri awaaz pehchano"** |

## 💸 What it costs & which APIs

**Short answer: ₹0 / $0 for normal personal use.** You only need one key.

| Service | Needed? | Used for | Cost |
|---|---|---|---|
| **Google Gemini API** (AI Studio key) | ✅ Required | Voice brain (Gemini Live native audio), vision, writing, research, coding | **Free tier** (rate-limited, no card needed). Optional paid tier for higher limits — see [ai.google.dev/pricing](https://ai.google.dev/pricing) |
| Gmail API | Optional | Read / send / reply / draft emails | Free |
| Google Drive API | Optional | Upload / download / share files | Free (uses your Drive storage) |
| YouTube Data API v3 | Optional | Your channel stats, comments, uploads, edits | Free (daily quota; uploads use a big share of it) |
| YouTube Analytics API | Optional | Watch time, views, subscribers gained | Free |
| Hugging Face Spaces (FLUX.1-schnell, Wan 2.2) | Optional | AI images / short video clips | Free (daily GPU quota) |
| Microsoft Edge TTS | Automatic | Fallback voice when Gemini Live is busy | Free |
| Cloudflare quick tunnel + ntfy.sh | Optional | Phone remote from anywhere | Free |

**Google APIs to enable** (only for the optional Google features, all in *your own* free Google Cloud project):
`Gmail API`, `Google Drive API`, `YouTube Data API v3`, `YouTube Analytics API`. Step-by-step:
**[docs/GOOGLE_SETUP.md](docs/GOOGLE_SETUP.md)**.

**Hardware:** Windows 10/11 64-bit, 8 GB RAM recommended (4 GB works), microphone, optional webcam. No GPU needed —
the heavy AI runs in Gemini; on-device models (MediaPipe, Voice ID, Vosk) are tiny CPU models.

## 🏗️ How it works

```mermaid
flowchart LR
    U((You)) -- voice / text --> HUD[Holo HUD<br/>pywebview + WebView2]
    PH[📱 Phone app] -- Wi-Fi or Cloudflare tunnel --> RS[Remote server]
    HUD --> B[Brain<br/>Gemini Live]
    RS --> B
    B -- function calls --> T{{218 tools}}
    T --> PC[Windows: apps, files,<br/>volume, keyboard, mouse]
    T --> BR[OCEAN Browser<br/>CDP side panel]
    T --> G[Gmail · Drive · YouTube]
    T --> S[Studio: FFmpeg,<br/>Whisper, rembg]
    T --> V[Vision: MediaPipe,<br/>Face ID, Lens]
    T --> SH[OCEAN Shield<br/>Defender, firewall]
    B <--> M[(Local memory<br/>%USERPROFILE%\.ocean)]
```

- **`ocean/brain.py`** — Gemini Live session (audio in/out), system prompt, tool calling, the *action guard*
  (if she only talked, she is sent back to actually run the tool) and a text fallback brain.
- **`ocean/core.py`** — `@tool(...)` registry: every tool is a plain Python function with a description.
- **`ocean/tools/*.py`** — one module per area (46 modules). Add a file + import it in `ocean/app.py` to add tools.
- **`ocean/ui/`** — the HUD (plain HTML/CSS/JS, no build step).
- **`ocean/browser_host.py`** — OCEAN's own browser window, driven over the Chrome DevTools Protocol.
- **`phone-app/`** — the Android remote (built without Gradle, see `build_apk.sh`).
- Developer guide: **[DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)** (also read by OCEAN when she upgrades herself).

## 🔐 Privacy & security

- **Nothing personal is in this repo.** All your data is created on *your* laptop in `%USERPROFILE%\.ocean`:
  settings, memories, lessons, Face ID / Voice ID prints, Google / YouTube logins, paired phones.
- **Secrets are sealed with Windows DPAPI** (API key, email app password, Telegram token, PINs) — a copied config
  file is useless on another PC or user account.
- **Never types your passwords, OTPs, PINs or card numbers** — you type those yourself. Payments always need your yes.
- **Your voice & screen go only to Google Gemini** (your own key) to answer you. Camera pictures of you / your room
  are never put into emails, logs or uploads.
- **Phone remote:** 6-digit PIN pairing (only on the local network), lockout after wrong tries, security headers,
  alerts when a new phone pairs. Pairing over the internet is refused.
- **OCEAN Shield** defends *this* laptop only (Defender, firewall, unsigned programs in Temp/Downloads, new
  startup entries, hosts-file changes, remote-access tools). It never scans or attacks other devices.
- Found a security issue? See **[SECURITY.md](SECURITY.md)**.

## 📂 Project structure

```
OCEAN/
├── run_ocean.py          # entry point
├── setup.ps1             # one-time setup (Python, venv, libraries, models)
├── build.ps1             # builds OCEAN.exe (PyInstaller, onedir) + Desktop shortcut
├── requirements.txt
├── ocean/
│   ├── app.py            # window, JS bridge, startup
│   ├── brain.py          # Gemini Live brain + system prompt + action guard
│   ├── core.py           # @tool registry, event bus
│   ├── config.py         # settings (DPAPI-sealed secrets) in %USERPROFILE%\.ocean
│   ├── vision.py         # webcam, hand gestures, Face ID
│   ├── voiceid.py        # offline speaker verification
│   ├── browser_host.py   # OCEAN's own browser panel
│   ├── tools/            # 46 tool modules
│   ├── ui/               # Holo HUD (HTML/CSS/JS)
│   └── assets/           # small on-device models
├── phone-app/            # Android remote (Java, no Gradle)
└── docs/                 # setup guides, tool list, FAQ
```

## 🙏 Built on great open source

| Project | Used for | License |
|---|---|---|
| [google-genai](https://github.com/googleapis/python-genai) | Gemini API client | Apache-2.0 |
| [pywebview](https://github.com/r0x0r/pywebview) | Desktop window (WebView2) | BSD-3 |
| [MediaPipe](https://github.com/google-ai-edge/mediapipe) | Hand gestures, face landmarks | Apache-2.0 |
| [Resemblyzer](https://github.com/resemble-ai/Resemblyzer) | Voice ID speaker encoder (converted to ONNX) | Apache-2.0 |
| [ONNX Runtime](https://github.com/microsoft/onnxruntime) | Runs the Voice ID model | MIT |
| [Vosk](https://github.com/alphacep/vosk-api) | Optional offline wake word | Apache-2.0 |
| [OpenCV](https://github.com/opencv/opencv) | Camera & image processing | Apache-2.0 |
| [edge-tts](https://github.com/rany2/edge-tts) | Free fallback voice | LGPL-3.0 |
| [browser-use](https://github.com/browser-use/browser-use) | Web agent | MIT |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | Learn from video links | Unlicense |
| [python-docx](https://github.com/python-openxml/python-docx) · [python-pptx](https://github.com/scanny/python-pptx) · [openpyxl](https://foss.heptapod.net/openpyxl/openpyxl) | Word · PowerPoint · Excel | MIT |
| [PyAutoGUI](https://github.com/asweigart/pyautogui) · [mss](https://github.com/BoboTiG/python-mss) · [pycaw](https://github.com/AndreMiras/pycaw) · [psutil](https://github.com/giampaolo/psutil) | Keyboard/mouse · screenshots · volume · system info | BSD / MIT |
| [MCP Python SDK](https://github.com/modelcontextprotocol/python-sdk) | Connectors | MIT |
| [gradio_client](https://github.com/gradio-app/gradio) | Free FLUX / Wan on Hugging Face Spaces | Apache-2.0 |
| [FFmpeg](https://ffmpeg.org) · [faster-whisper](https://github.com/SYSTRAN/faster-whisper) · [rembg](https://github.com/danielgatis/rembg) · [Real-ESRGAN](https://github.com/xinntao/Real-ESRGAN) · [auto-editor](https://github.com/WyattBlue/auto-editor) | Studio engines (installed on demand) | LGPL/GPL · MIT · MIT · BSD-3 · Unlicense |
| [cloudflared](https://github.com/cloudflare/cloudflared) · [ntfy](https://github.com/binwiederhier/ntfy) | Phone remote from anywhere | Apache-2.0 · Apache-2.0/GPL |
| [PyInstaller](https://github.com/pyinstaller/pyinstaller) | Builds OCEAN.exe | GPL-2.0 with bootloader exception |

## 🤝 Contributing

Ideas, bug reports and pull requests are welcome — see **[CONTRIBUTING.md](CONTRIBUTING.md)**.
Good first contributions: new tools in `ocean/tools/`, translations of the prompts, HUD themes, docs.

## ⚖️ License & disclaimer

MIT — see [LICENSE](LICENSE). OCEAN is an independent open-source project and is not affiliated with Google,
Microsoft, Meta, YouTube or WhatsApp. It controls your own computer: review what you ask it to do,
keep backups, and follow the terms of the services you connect.
