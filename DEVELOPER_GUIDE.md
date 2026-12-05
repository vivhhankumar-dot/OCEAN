# OCEAN — developer guide (read this before changing anything)

OCEAN is the owner's personal JARVIS-style AI for this Windows laptop. She is FEMALE ("main karti hoon").
This file is read by the coding engine when OCEAN upgrades herself (`self_upgrade`) and by any developer.

## Layout
- `run_ocean.py` → `ocean/app.py` (pywebview window + JS bridge `Api`, event pump `bus` → `window.OCEAN.on(kind, data)`).
- `ocean/brain.py` — Gemini Live voice brain (system prompt in `system_prompt()`, tools run in `_run_tools`), text fallback `TextBrain`.
  ONE persona: OCEAN, a female AI (voice `CFG["voice"]`). The offline wake word (`ocean/wake.py`, NAMES=("ocean",)) wakes
  her only on "Ocean" / "Hey Ocean", double-checked by a full-vocabulary recogniser (`Wake._really`) so room talk never
  triggers her. No JARVIS / second persona, and no security/attack/pentest/DoS tooling — those were declined and the JARVIS
  persona was fully removed on the owner's request (4 Dec 2026).
- `ocean/core.py` — `@tool(description, param=("str"|"int"|"bool"|"list", "desc", required, [enum]))` registers a tool
  for Gemini; `bus.emit(kind, **data)` sends events to the UI; `bg(fn)` runs in a thread; `log`.
- `ocean/config.py` — `CFG` dict + `save(**changes)`; `DATA_DIR` = `~/.ocean` (logs in `~/.ocean/logs/ocean.log`).
- `ocean/tools/*.py` — one module per area: apps, files, system, computer (screen/vision helpers, `generate()`
  model fallback chain), holo (3D hologram), study, coder (Coding Mode + modes), lens (Google-Lens style),
  webagent (browser-use), mail, phone (Telegram), daily, creator, web, outputs, selfdev (self upgrade).
  browser (own CDP side-panel browser), youtube (owner's channels), github (github_install), creative (skill playbooks via use_skill, generate_image FLUX, generate_video Wan).
  studio (free FFmpeg editing + engines in ~/.ocean/studio-venv: auto-editor, faster-whisper captions, rembg;
  Real-ESRGAN in ~/.ocean/bin), connectors (MCP client, ~/.ocean/connectors.json — owner pastes keys), freelance
  (proposals, Fiverr gigs, PDF invoices, youtube_package), media (Gallery: every tool result is scanned in
  core.run_tool for media files OCEAN made -> ~/.ocean/gallery.json, `media` UI event = right slide-in panel #gal,
  phone remote /api/media + /media/<id> with Range).
  A NEW tool module must also be imported in `ocean/app.py` (the `from .tools import …` line).
- `ocean/vision.py` — webcam owner `CAM` (4:3 frames — Face ID depends on it), hands/gestures, Face ID.
- `ocean/ui/` — `index.html`, `style.css`, `app.js` (plain JS, no build step). The centre is the Orb Core
  (`const AV` in app.js, draws on the `#core` canvas). New UI events: add a `case 'name':` in `OCEAN.on`'s switch.
- Assets for the exe go in `ocean/assets/` (bundled by `build.ps1`).

## Rules (the owner's — never break them)
- OWNER'S AUTONOMY RULE (since 2026-12-03, `CFG["autonomy"]`, `autonomy_block()` in brain.py): OCEAN does NOT ask
  permission — when the owner asks, she does it (sends, uploads, deletes to Recycle Bin, posts…) with confirmed=true,
  and keeps retrying / trying other ways (up to 4) until it works, reporting only the final result.
  Only exceptions: never type passwords/OTPs/PINs/card numbers (owner types them), and payments/purchases need a yes.
- Never save memories on her own unless asked.
- Don't put camera images of the owner's face/room in emails, logs or uploads.
- Keep OCEAN free: only the Gemini API key + free/open-source libraries.
- Never commit or print API keys, tokens or anyone's personal data (config lives in ~/.ocean, outside the repo).

## How to verify a change (must pass before it is installed)
- `python -m py_compile` on every changed .py file (venv: `%USERPROFILE%\.ocean-venv\Scripts\python.exe`).
- `node --check ocean/ui/app.js` if app.js changed.
- Keep changes small and focused; don't rename existing tools (the model and memories rely on their names).
- The exe is rebuilt with `build.ps1` only by `self_apply` (it restarts OCEAN) — don't run it yourself.
