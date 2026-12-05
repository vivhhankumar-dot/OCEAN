"""Learn from any reel / video link (Instagram, YouTube, X, Facebook…) like a human: download it (free yt-dlp), let
Gemini WATCH it (frames + sound), and understand what's shown — design, layout, colours, animations, steps, code,
tips. Then act on it: build a website in that style (Website Studio), write the steps / code, or just explain."""
import re
import tempfile
import time
from pathlib import Path

from ..core import tool, log, bus

DL = Path(tempfile.gettempdir()) / "ocean_videos"


def _download(url):
    import yt_dlp
    DL.mkdir(exist_ok=True)
    opts = {"outtmpl": str(DL / "%(id)s.%(ext)s"), "format": "bv*[height<=720]+ba/b[height<=720]/bv*+ba/b", "merge_output_format": "mp4",
            "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True, "max_filesize": 60 * 1024 * 1024}
    with yt_dlp.YoutubeDL(opts) as y:
        info = y.extract_info(url, download=True)
        f = Path(y.prepare_filename(info)).with_suffix(".mp4")
    if not f.exists():
        cands = sorted(DL.glob(f"{info.get('id', '*')}.*"), key=lambda p: p.stat().st_mtime)
        f = cands[-1] if cands else f
    return f, {"title": info.get("title", ""), "uploader": info.get("uploader", ""),
               "duration": info.get("duration"), "description": (info.get("description") or "")[:1500]}


def _watch(path, question):
    """Let Gemini watch the video (inline if small, else via the Files API)."""
    from google.genai import types
    from .computer import client, FALLBACK_MODELS
    from ..config import CFG
    data = path.read_bytes()
    if len(data) < 18 * 1024 * 1024:
        part = types.Part.from_bytes(data=data, mime_type="video/mp4")
    else:
        up = client().files.upload(file=str(path))
        for _ in range(60):
            up = client().files.get(name=up.name)
            if str(getattr(up.state, "name", up.state)).upper() == "ACTIVE":
                break
            time.sleep(2)
        part = up
    last = None
    for m in [CFG.get("vision_model") or CFG["text_model"]] + list(FALLBACK_MODELS):
        try:
            r = client().models.generate_content(model=m, contents=[part, question])
            return r.text or ""
        except Exception as e:
            last = e
            if any(k in str(e) for k in ("429", "503", "RESOURCE_EXHAUSTED", "UNAVAILABLE", "404")):
                continue
            raise
    raise last


@tool("WATCH & LEARN from a reel / video link (Instagram reel, YouTube, Shorts, X, Facebook…): OCEAN downloads it, "
      "watches it (picture + sound) and understands it. goal: 'explain' (what it shows/teaches), 'steps' (exact "
      "how-to steps / code shown), 'website' (build a website in the same style with Website Studio), or any custom "
      "question. Use it whenever the owner gives a video link and says 'dekho', 'isse seekho', 'aisi banao'.",
      url=("str", "Video link"), goal=("str", "explain / steps / website / or a question", False),
      extra=("str", "For goal=website: what the new site is for (business, content) — the style comes from the video",
             False))
def learn_from_video(url: str, goal: str = "explain", extra: str = ""):
    t0 = time.time()
    bus.emit("toast", text="🎬 Watching the video…")
    try:
        path, meta = _download(url)
    except Exception as e:
        return {"error": f"Couldn't download the video (private, login-only or removed?): {str(e)[:160]}"}
    g = (goal or "explain").lower()
    if g == "website":
        q = ("You are a senior web designer. Watch this video carefully (it shows a website, UI or design idea). Describe "
             "PRECISELY so another designer can rebuild the look: overall style, colour palette with hex guesses, fonts "
             "feel, layout of each section in order, glass/3D/gradient effects, every animation and transition (what "
             "moves, how, timing), hover effects, special interactions, and the content/text shown. Be concrete.")
    elif g == "steps":
        q = ("Watch this video and write the exact step-by-step instructions it teaches (numbered). Include any code, "
             "commands, settings, prompts or values shown on screen word for word. Then a short summary.")
    elif g == "explain":
        q = ("Watch this video (picture and sound). Explain in simple Hinglish what it shows / teaches, the key points, "
             "any useful tips, and what the owner could do with it. Mention on-screen text and spoken words that matter.")
    else:
        q = f"Watch this video (picture and sound) and answer: {goal}"
    try:
        notes = _watch(path, q)
    except Exception as e:
        return {"error": f"Couldn't analyse the video: {str(e)[:160]}", "video": meta}
    finally:
        try:
            path.unlink(missing_ok=True)
        except Exception:
            pass
    out = {"video": meta, "learned": notes[:6000], "seconds": round(time.time() - t0)}
    if g == "website":
        from .webstudio import website_studio
        site = website_studio(brief=(extra or f"A website inspired by: {meta.get('title', '')}") +
                              "\n\nRECREATE THIS LOOK AND THESE ANIMATIONS (from the reference video):\n" + notes[:5000],
                              name=re.sub(r"[^\w ]", "", (extra or meta.get("title") or "video site"))[:30],
                              style="exactly like the reference video described below")
        out["website"] = site
    try:
        from ..recent import record
        record("video learned", f"{meta.get('title', '')[:80]} ({g})", url)
    except Exception:
        pass
    log.info("learn_from_video: %s in %ss", g, out["seconds"])
    return out
