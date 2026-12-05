"""OCEAN's short-term 'what I just did' memory (tiny: last 40 items, a few KB, local only). Every file she makes,
email she sends, YouTube data she fetches, upload she does… is noted automatically, so "send the file you made",
"jo abhi banaya", "wo mail dobara bhejo" are answered instantly instead of searching the laptop."""
import json
import threading
import time

from .config import DATA_DIR

FILE = DATA_DIR / "recent.json"
_lock = threading.Lock()


def _load():
    try:
        return json.loads(FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def record(kind, what, path="", extra=""):
    with _lock:
        r = _load()
        r.append({"t": time.strftime("%H:%M"), "d": time.strftime("%Y-%m-%d"), "kind": kind, "what": what[:160],
                  "path": path, "extra": extra[:120]})
        FILE.write_text(json.dumps(r[-40:], ensure_ascii=False), encoding="utf-8")


def items(n=12):
    return _load()[-n:]


def prompt_block():
    r = items(8)
    if not r:
        return ""
    lines = "\n".join(f"- {x['t']} {x['kind']}: {x['what']}" + (f" -> {x['path']}" if x.get("path") else "") for x in r)
    return f"\n\nRECENT WORK (what you did lately — use this for 'that file / wo mail / jo abhi banaya'):\n{lines}\n"


# --------------------------------------------------------------- automatic notes after tools (called from core)
def _show_result(name, res):
    """The owner wants to SEE what OCEAN made: open the new file (PPT / Excel / Word / PDF …) up front, maximized."""
    import os
    from .config import CFG
    f = res.get("file") if name in ("make_document", "make_file", "youtube_top") else None
    if f and CFG.get("show_results", True) and os.path.exists(str(f)):
        os.startfile(str(f))                 # showfront brings it to the front, maximized


def after_tool(name, args, res):
    try:
        if not isinstance(res, dict) or res.get("error"):
            return
        _show_result(name, res)
        if name in ("make_document", "make_file") and res.get("file"):
            record("file made", f"{res.get('kind', '')} '{args.get('title', '')}' ({res.get('style', '')})", res["file"])
        elif name == "youtube_top":
            record("youtube data", f"top {res.get('count')} {args.get('kind', 'all')} for '{args.get('topic', '')}' "
                                    f"({args.get('period', 'week')})", res.get("file", ""))
        elif name in ("email_send", "email_reply", "email_forward") and res.get("sent"):
            record("email sent", f"to {args.get('to', res.get('to', ''))}: {args.get('subject', '')}",
                   extra=", ".join(str(a) for a in (args.get("attachments") or [])))
        elif name == "email_draft" and res.get("draft_saved"):
            record("email draft", f"{args.get('subject', '')} (to {args.get('to', '')})", extra=res.get("draft_id", ""))
        elif name == "whatsapp_send" and res.get("sent"):
            record("whatsapp sent", f"to {args.get('contact', '')}")
        elif name == "drive_upload" and res.get("link"):
            record("drive upload", res.get("uploaded", ""), res.get("link", ""))
        elif name in ("take_screenshot", "screen_record") and (res.get("file") or res.get("saved")):
            record(name.replace("_", " "), "", res.get("file") or res.get("saved"))
        elif name == "play_youtube" and res.get("playing"):
            record("played", res.get("playing", "")[:120])
    except Exception:
        pass


from .core import tool  # noqa: E402


@tool("What OCEAN did recently (files made with their paths, emails sent, YouTube data, uploads, songs played) — "
      "instant. Use it whenever the owner says 'that file / wo mail / jo abhi banaya / pichla wala'.",
      n=("int", "How many recent items (default 12)", False))
def recent_activity(n: int = 12):
    return {"recent": items(int(n or 12))}
