# Contributing to OCEAN

Thanks for helping! 🌊

## Dev setup

```powershell
git clone https://github.com/vivhhankumar-dot/OCEAN.git
cd OCEAN
powershell -ExecutionPolicy Bypass -File .\setup.ps1
& "$env:USERPROFILE\.ocean-venv\Scripts\python.exe" run_ocean.py
```

Read **[DEVELOPER_GUIDE.md](DEVELOPER_GUIDE.md)** first — it is the developer guide (layout, rules, how tools are registered).

## Adding a tool

```python
# ocean/tools/mytool.py
from ..core import tool

@tool("What it does and WHEN OCEAN should use it (the model reads this).",
      city=("str", "City name"), days=("int", "How many days", False))
def weather_week(city: str, days: int = 3):
    ...
    return {"city": city, "forecast": [...]}      # return a small JSON-able dict
```

Then import the module in the `from .tools import …` line of `ocean/app.py`.

Rules of thumb:
- Return real results or a clear `{"error": ...}` — never pretend.
- Anything that sends, posts, deletes, pays or shares must follow the confirmation rules in `ocean/brain.py`.
- Never type passwords / OTPs; never log secrets or the contents of the user's mail/chats.
- Keep it free: only the Gemini key + free / open-source libraries.

## Before opening a PR

```powershell
& "$env:USERPROFILE\.ocean-venv\Scripts\python.exe" -m compileall -q ocean
node --check ocean/ui/app.js
```

- One focused change per PR, with a short description and how you tested it (voice command you used + log line).
- Don't rename existing tools (the model and users' memories rely on their names).
- **Never commit personal data**: API keys, tokens, `%USERPROFILE%\.ocean` files, screenshots with your info.

## Code of conduct

Be kind and constructive. Harassment or hateful behaviour is not welcome; maintainers may remove such content.
