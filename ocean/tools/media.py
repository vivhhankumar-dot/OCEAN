"""OCEAN Gallery — everything OCEAN MADE (images, videos, audio, PDFs) shown in the side panel of her window and in
the phone remote's Gallery tab.

Nothing to call by hand: every tool result (and every "System: … finished" note from background jobs) is scanned for
file paths; new media files are added to ~/.ocean/gallery.json and a `media` event goes to the UI.
Camera / Face-ID / lens frames are never added (owner's privacy rule).
"""
import hashlib
import io
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from ..config import DATA_DIR
from ..core import tool, bus, log

KINDS = {".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image", ".gif": "image", ".bmp": "image",
         ".mp4": "video", ".mov": "video", ".webm": "video", ".mkv": "video", ".avi": "video",
         ".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".ogg": "audio", ".pdf": "pdf"}
SKIP_TOOLS = ("look", "camera", "cam_", "face", "lens", "vision", "see_", "watch_", "remote_", "email_inbox",
              "email_read", "email_attachments", "whatsapp", "instagram_read", "drive_files", "file_search", "find_",
              "list_", "media_")
SKIP_PARTS = ("\\.ocean\\cam", "\\.ocean\\face", "\\.ocean\\thumbs", "\\.ocean\\lens", "\\temp\\", "/tmp/")
GAL = DATA_DIR / "gallery.json"
THUMBS = DATA_DIR / "thumbs"
_LOCK = threading.Lock()
PATH_RX = re.compile(r"[A-Za-z]:[\\/][^\"'\n\r<>|*?]+?\.(?:png|jpe?g|webp|gif|bmp|mp4|mov|webm|mkv|avi|mp3|wav|m4a|ogg|pdf)\b",
                     re.I)


def _load():
    try:
        return json.loads(GAL.read_text(encoding="utf-8"))
    except Exception:
        return []


ITEMS = _load()


def _save():
    try:
        GAL.write_text(json.dumps(ITEMS[:120], ensure_ascii=False), encoding="utf-8")
    except Exception as e:
        log.warning("gallery save: %s", e)


def _id(path):
    return hashlib.md5(str(path).lower().encode()).hexdigest()[:10]


def add(path, title="", source=""):
    """Add one file OCEAN made. Returns the item or None."""
    try:
        p = Path(str(path).strip().strip('"'))
        kind = KINDS.get(p.suffix.lower())
        low = str(p).lower()
        if not kind or any(s in low for s in SKIP_PARTS) or not p.is_file() or p.stat().st_size < 2000:
            return None
        it = {"id": _id(p), "path": str(p), "kind": kind, "title": (title or p.stem.replace("_", " "))[:80],
              "source": source, "t": time.time(), "mb": round(p.stat().st_size / 1e6, 1)}
        with _LOCK:
            ITEMS[:] = [x for x in ITEMS if x["id"] != it["id"]]
            ITEMS.insert(0, it)
            del ITEMS[120:]
            _save()
        bus.emit("media", item=it)          # (not **it: the item's "kind" would clash with emit's kind)
        return it
    except Exception as e:
        log.warning("gallery add %s: %s", path, e)
        return None


def _paths(obj, out, depth=0):
    if depth > 5 or len(out) > 30:
        return
    if isinstance(obj, str):
        if len(obj) < 400 and Path(obj).suffix.lower() in KINDS and (":" in obj[:3]):
            out.append(obj)
        else:
            out.extend(PATH_RX.findall(obj[:8000]))
    elif isinstance(obj, dict):
        for k, v in obj.items():
            if k in ("deleted", "deleted_from_laptop", "removed", "gone"):
                continue
            _paths(v, out, depth + 1)
    elif isinstance(obj, (list, tuple)):
        for v in obj[:40]:
            _paths(v, out, depth + 1)


def after_tool(name, args, res):
    """Called by core.run_tool after every tool."""
    if name.startswith(SKIP_TOOLS) or not isinstance(res, dict) or "error" in res:
        return
    found = []
    _paths(res, found)
    title = str((args or {}).get("prompt") or (args or {}).get("title") or (args or {}).get("topic") or "")[:80]
    for f in dict.fromkeys(found):
        add(f, title if len(found) == 1 else "", name)


def _on_bus(kind, d):
    if kind == "system_say" and "finished" in str(d.get("text", "")):
        found = []
        _paths(d.get("text", ""), found)
        for f in dict.fromkeys(found):
            add(f, "", "background job")


bus.subscribe(_on_bus)


def items(limit=60):
    """Existing items only (files the owner deleted or that were emailed/uploaded drop out)."""
    with _LOCK:
        alive = [x for x in ITEMS if Path(x["path"]).exists()]
        if len(alive) != len(ITEMS):
            ITEMS[:] = alive
            _save()
        return [dict(x) for x in alive[:limit]]


def get(mid):
    for x in items(200):
        if x["id"] == mid:
            return x
    return None


def _ffmpeg():
    try:
        from .studio import _ff
        return _ff()
    except Exception:
        return "ffmpeg"


def thumb(it, size=420):
    """Small JPEG bytes for an image / video (cached in ~/.ocean/thumbs). None for audio/pdf."""
    THUMBS.mkdir(parents=True, exist_ok=True)
    p = Path(it["path"])
    out = THUMBS / f"{it['id']}_{int(p.stat().st_mtime)}_{size}.jpg"
    if out.exists():
        return out.read_bytes()
    try:
        if it["kind"] == "image":
            from PIL import Image
            im = Image.open(p)
            im.seek(0)
            im = im.convert("RGB")
            im.thumbnail((size, size))
            buf = io.BytesIO()
            im.save(buf, "JPEG", quality=78)
            out.write_bytes(buf.getvalue())
        elif it["kind"] == "video":
            subprocess.run([_ffmpeg(), "-y", "-loglevel", "error", "-ss", "1", "-i", str(p), "-frames:v", "1",
                            "-vf", f"scale='min({size},iw)':-2", str(out)], timeout=40, creationflags=0x08000000)
        return out.read_bytes() if out.exists() else None
    except Exception as e:
        log.warning("thumb %s: %s", p, e)
        return None


def thumb_data_url(mid):
    import base64
    it = get(mid)
    b = thumb(it) if it else None
    return "data:image/jpeg;base64," + base64.b64encode(b).decode() if b else ""


def act(mid, action, to=""):
    """open / folder / delete (Recycle Bin) / email — used by the side panel and the phone."""
    it = get(mid)
    if not it:
        return {"error": "not found (maybe already deleted)"}
    p = Path(it["path"])
    if action == "open":
        os.startfile(str(p))
        return {"opened": p.name}
    if action == "folder":
        subprocess.Popen(["explorer", "/select,", str(p)])
        return {"shown": p.name}
    if action == "delete":
        from send2trash import send2trash
        send2trash(str(p))
        items()
        return {"deleted": p.name, "where": "Recycle Bin"}
    if action == "email":
        from .mail import email_made_file
        from ..config import CFG
        to = to or CFG.get("owner_email", "")
        if not to:
            try:
                from . import gapi
                from .gmail import API
                to = gapi.call("GET", API + "/profile").get("emailAddress", "")
            except Exception:
                pass
        if not to:
            return {"error": "no email address"}
        return email_made_file(str(p), to, it["title"])
    return {"error": "unknown action"}


@tool("List what OCEAN made recently (images, videos, audio, PDFs) — the same list the side Gallery panel and the "
      "phone remote show. Use when the owner asks 'kya kya banaya' / 'show what you made'.",
      limit=("int", "How many (default 15)", False))
def media_list(limit: int = 15):
    bus.emit("media_panel", open=True)
    return {"items": [{"title": x["title"], "kind": x["kind"], "path": x["path"], "mb": x["mb"]}
                      for x in items(int(limit or 15))]}
