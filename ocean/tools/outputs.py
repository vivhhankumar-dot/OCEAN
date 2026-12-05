"""User rule: OCEAN never saves anything on her own. Results are only SHOWN; the last result is kept in RAM,
and it is written to disk only when the user says 'save it' (save_output)."""
import re
import time
from pathlib import Path

from ..core import tool, bus

LAST: dict = {}


def offer(kind: str, topic: str, text: str, folder: Path, ext: str = "md", extra: dict | None = None):
    """Show a result on screen and remember it (in memory only) so the user can ask to save it."""
    LAST.clear()
    LAST.update(kind=kind, topic=topic, text=text, folder=Path(folder), ext=ext, extra=extra or {}, t=time.time())
    bus.emit("ai_doc", title=f"{kind.title()} · {topic[:60]}", text=text, path="not saved — say “save it” to keep it")
    return {"shown": True, "saved": False, "note": "Shown on screen only. It is NOT saved unless the user asks."}


@tool("Save the last thing OCEAN made (hooks, script, notes, quiz, flashcards, solution, plan, research…) to a file. "
      "Only call this when the user explicitly asks to save it.",
      name=("str", "Optional file name", False), folder=("str", "Optional folder (default: a sensible one)", False))
def save_output(name: str = "", folder: str = ""):
    if not LAST:
        return {"error": "There is nothing to save yet."}
    from .files import resolve
    d = resolve(folder) if folder else LAST["folder"]
    d.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^\w\- ]+", "", name or f"{LAST['kind']} {LAST['topic']}").strip()[:60].replace(" ", "_") or "ocean"
    p = d / f"{time.strftime('%Y%m%d_%H%M')}_{base}.{LAST['ext']}"
    p.write_text(LAST["text"], encoding="utf-8")
    saved = [str(p)]
    for ext, content in LAST["extra"].items():           # e.g. flashcards also get an Anki CSV
        q = p.with_suffix("." + ext)
        q.write_text(content, encoding="utf-8")
        saved.append(str(q))
    bus.emit("toast", text="💾 Saved")
    return {"saved": saved}
