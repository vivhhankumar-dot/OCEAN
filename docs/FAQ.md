# FAQ & troubleshooting

**OCEAN says "No API key".** Settings (⚙) → paste your Gemini key from https://aistudio.google.com/apikey → Save.

**"Quota exceeded" / she stops answering.** The free Gemini tier has per-minute and per-day limits. Wait a minute or
until tomorrow, or enable billing on the key. With [Ollama](https://ollama.com) installed and `ollama_model` set in
`%USERPROFILE%\.ocean\config.json`, she falls back to an offline model for text answers.

**She hears the TV / other people.** Say *"meri awaaz pehchano"* (Voice ID enrolment, ~15 s of talking). After that
only your voice gives commands. Headphones also help (turn `half_duplex` off in config when using them).

**She says she did something but nothing happened.** That should be rare — the action guard sends her back to run
the tool. Check `%USERPROFILE%\.ocean\logs\ocean.log` (every tool call is logged with its result) and open an issue.

**Windows SmartScreen blocks OCEAN.exe.** The release is not code-signed. *More info → Run anyway*, or build it
yourself from source (`setup.ps1 -Build`).

**Blank window on Windows 10.** Install the Edge WebView2 runtime:
https://developer.microsoft.com/microsoft-edge/webview2/

**Video tools say "FFmpeg nahi mila".** `winget install Gyan.FFmpeg`, then restart OCEAN.

**Captions / background remover / upscaler missing.** Say *"studio setup karo"* — OCEAN installs the free engines
into `%USERPROFILE%\.ocean\studio-venv`.

**Gmail / YouTube "login expired" every week.** Your Google consent screen is in *Testing* mode — see
[GOOGLE_SETUP.md](GOOGLE_SETUP.md#3-sign-in).

**Where is my data? How do I reset OCEAN?** Everything is in `%USERPROFILE%\.ocean`. Close OCEAN and delete or rename
that folder to start fresh. Nothing is stored in the program folder.

**Does OCEAN work offline?** Partly: laptop control tools, files, Voice ID, Face ID and gestures run locally, but
the conversation needs Gemini (internet). With Ollama she can still answer text offline.

**Which languages?** Hindi, English and Hinglish are tuned; Gemini understands many more — change
`language_hint` in config.

**Can OCEAN read my passwords?** No. She never types passwords, OTPs, PINs or card numbers, and secrets in her own
config are sealed with Windows DPAPI.
