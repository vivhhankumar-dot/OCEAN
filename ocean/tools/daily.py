"""Everyday assistant skills: morning briefing, laptop doctor, routines, reminders, Downloads auto-sort,
battery saver, screen recording, whiteboard maths, presentation mode, YouTube channel report, thumbnails."""
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

import psutil

from ..config import CFG, DATA_DIR, save as cfg_save
from ..core import tool, bus, log, ps, bg, CREATE_NO_WINDOW, urlopen

# ===================================================================== reminders (RAM + small json so they survive a restart)
REM_FILE = DATA_DIR / "reminders.json"
_rem_lock = threading.Lock()


def _rems():
    try:
        return json.loads(REM_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_rems(r):
    REM_FILE.write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")


def _fire(rem):
    bus.emit("toast", text=f"⏰ {rem['text']}")
    bus.emit("system_say", text=f"(System: reminder time. Tell the user, warmly and briefly: {rem['text']})")
    bus.emit("phone_alert", text=f"⏰ Reminder: {rem['text']}")


def reminder_loop():
    while True:
        time.sleep(5)
        now = time.time()
        with _rem_lock:
            r = _rems()
            due = [x for x in r if x["at"] <= now]
            if due:
                _save_rems([x for x in r if x["at"] > now])
        for x in due:
            _fire(x)


@tool("Set a reminder / alarm the user asked for: in N minutes, or at a clock time today/tomorrow (e.g. '18:30').",
      text=("str", "What to remind"), minutes=("int", "Minutes from now", False), at=("str", "Clock time HH:MM (24h)", False))
def set_reminder(text: str, minutes: int = 0, at: str = ""):
    if at:
        h, m = [int(x) for x in re.findall(r"\d+", at)[:2]] + [0] * (2 - len(re.findall(r"\d+", at)[:2]))
        t = time.localtime()
        target = time.mktime((t.tm_year, t.tm_mon, t.tm_mday, h, m, 0, 0, 0, -1))
        if target <= time.time():
            target += 86400
    else:
        target = time.time() + max(1, int(minutes or 1)) * 60
    with _rem_lock:
        r = _rems()
        r.append({"text": text, "at": target})
        _save_rems(r)
    return {"set": text, "when": time.strftime("%I:%M %p, %d %b", time.localtime(target))}


@tool("List or cancel reminders.", cancel=("str", "Words of a reminder to cancel (omit to list)", False))
def reminders(cancel: str = ""):
    with _rem_lock:
        r = _rems()
        if cancel:
            keep = [x for x in r if cancel.lower() not in x["text"].lower()]
            _save_rems(keep)
            return {"cancelled": len(r) - len(keep)}
    return {"reminders": [{"text": x["text"], "when": time.strftime("%I:%M %p, %d %b", time.localtime(x["at"]))} for x in r]}


# ===================================================================== morning briefing
def _weather():
    try:
        d = json.loads(urlopen("https://wttr.in/?format=j1", timeout=6).read())
        c = d["current_condition"][0]
        area = d.get("nearest_area", [{}])[0].get("areaName", [{}])[0].get("value", "")
        return {"place": area, "temp_c": c["temp_C"], "feels_c": c["FeelsLikeC"], "sky": c["weatherDesc"][0]["value"],
                "rain_chance": d["weather"][0]["hourly"][4].get("chanceofrain")}
    except Exception:
        return None


@tool("Morning briefing: date & time, weather, battery/RAM health, today's reminders, unread email count, and a "
      "short motivating line. Use when the user says good morning or asks 'aaj ka briefing'.")
def morning_briefing():
    from .system import snapshot
    s = snapshot()
    out = {"now": time.strftime("%A, %d %B, %I:%M %p"), "weather": _weather(),
           "battery": s.get("battery"), "charging": s.get("plugged"), "ram_pct": s.get("ram"), "disk_pct": s.get("disk")}
    today_end = time.mktime(time.localtime()[:3] + (23, 59, 59, 0, 0, -1))
    out["reminders_today"] = [x["text"] for x in _rems() if x["at"] <= today_end]
    if CFG.get("email_address") and CFG.get("email_app_password"):
        try:
            from .mail import email_inbox
            out["unread_emails"] = email_inbox(True, "", 5).get("count")
        except Exception:
            pass
    return out


# ===================================================================== laptop doctor
def _dir_size(p: Path, limit_s=4.0):
    total, t0 = 0, time.time()
    for root, _, files in os.walk(p):
        for f in files:
            try:
                total += os.path.getsize(os.path.join(root, f))
            except OSError:
                pass
        if time.time() - t0 > limit_s:
            break
    return total


@tool("Laptop doctor: find why the laptop is slow (heavy apps, RAM, disk, startup apps, temp/junk size) and, ONLY "
      "after the user says yes, clean temp files.",
      action=("str", "check / clean_temp", False, ["check", "clean_temp"]), confirmed=("bool", "true after the user's yes", False))
def laptop_doctor(action: str = "check", confirmed: bool = False):
    temp = Path(os.environ.get("TEMP", ""))
    if action == "clean_temp":
        if not confirmed:
            return {"needs_confirmation": f"Delete temporary files in {temp} (about {_dir_size(temp) / 2**30:.2f} GB)? Files in use are skipped."}
        freed = 0
        for item in temp.iterdir():
            try:
                size = _dir_size(item, 1) if item.is_dir() else item.stat().st_size
                shutil.rmtree(item) if item.is_dir() else item.unlink()
                freed += size
            except Exception:
                pass
        return {"freed_gb": round(freed / 2**30, 2)}
    procs = {}
    for p in psutil.process_iter(["name", "memory_info", "cpu_percent"]):
        try:
            n = p.info["name"]
            d = procs.setdefault(n, [0, 0.0])
            d[0] += p.info["memory_info"].rss
            d[1] += p.cpu_percent(None)
        except Exception:
            pass
    time.sleep(1.0)
    for p in psutil.process_iter(["name"]):
        try:
            procs[p.info["name"]][1] += p.cpu_percent(None)
        except Exception:
            pass
    heavy = sorted(procs.items(), key=lambda kv: -kv[1][0])[:6]
    vm = psutil.virtual_memory()
    du = psutil.disk_usage("C:\\")
    startup = ps.run("Get-CimInstance Win32_StartupCommand | Select-Object -ExpandProperty Name").splitlines()
    tips = []
    if vm.percent > 85:
        tips.append("RAM is almost full — close the heaviest apps (often Chrome tabs).")
    if du.percent > 85:
        tips.append("Disk C: is above 85% — clear Downloads/temp or move videos to D:.")
    if len(startup) > 8:
        tips.append(f"{len(startup)} apps start with Windows — disabling some speeds up boot.")
    return {"ram_pct": vm.percent, "ram_free_gb": round(vm.available / 2**30, 1), "disk_c_pct": du.percent,
            "disk_c_free_gb": round(du.free / 2**30, 1), "heaviest_apps": [{"name": n, "ram_mb": int(v[0] / 2**20)} for n, v in heavy],
            "startup_apps": startup[:15], "temp_gb": round(_dir_size(temp) / 2**30, 2), "tips": tips}


# ===================================================================== routines
BUILTIN_ROUTINES = {
    "study mode": [("study_timer", {"minutes": 25, "topic": "study"}), ("set_volume", {"level": 25}), ("media_control", {"action": "stop"})],
    "edit mode": [("open_app", {"name": "VLC"}), ("open_url", {"url": "https://studio.youtube.com"})],
    "chill mode": [("play_youtube", {"query": "lofi hindi chill mix"}), ("set_volume", {"level": 40})],
    "sleep mode": [("media_control", {"action": "stop"}), ("set_brightness", {"level": 20}), ("set_volume", {"level": 10})],
}


@tool("Run a routine (several actions at once): built-in 'study mode', 'edit mode', 'chill mode', 'sleep mode', or one "
      "the user created.", name=("str", "Routine name"))
def run_routine(name: str):
    from ..core import run_tool
    routines = dict(BUILTIN_ROUTINES)
    routines.update({k: [tuple(x) for x in v] for k, v in (CFG.get("routines") or {}).items()})
    key = next((k for k in routines if name.lower() in k.lower() or k.lower() in name.lower()), None)
    if not key:
        return {"error": f"No routine '{name}'", "available": list(routines)}
    done = []
    for tname, args in routines[key]:
        r = run_tool(tname, args)
        done.append({tname: "ok" if "error" not in r else r["error"]})
    return {"routine": key, "steps": done}


@tool("Create or change a routine — ONLY when the user asks to save one. steps = list like "
      "[\"open_app:Chrome\", \"set_volume:30\", \"open_url:youtube.com\"].",
      name=("str", "Routine name"), steps=("list", "Steps as 'tool:value'"))
def save_routine(name: str, steps: list):
    mp = {"open_app": "name", "set_volume": "level", "set_brightness": "level", "open_url": "url", "play_youtube": "query",
          "media_control": "action", "study_timer": "minutes"}
    parsed = []
    for st in steps:
        t, _, v = str(st).partition(":")
        t = t.strip()
        if t in mp:
            val = int(v) if v.strip().isdigit() else v.strip()
            parsed.append([t, {mp[t]: val}])
    r = dict(CFG.get("routines") or {})
    r[name.lower()] = parsed
    cfg_save(routines=r)
    return {"saved_routine": name, "steps": parsed}


# ===================================================================== Downloads auto-sort
SORT = {"Videos": {".mp4", ".mkv", ".avi", ".mov", ".webm"}, "Images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".heic"},
        "Documents": {".pdf", ".docx", ".doc", ".txt", ".xlsx", ".pptx", ".csv"}, "Audio": {".mp3", ".wav", ".m4a", ".flac"},
        "Archives": {".zip", ".rar", ".7z", ".tar", ".gz"}, "Installers": {".exe", ".msi", ".apk"}}


@tool("Sort the Downloads folder into Videos / Images / Documents / Audio / Archives / Installers subfolders. First call "
      "shows the plan; move only after the user says yes (confirmed=true).", confirmed=("bool", "true after yes", False))
def sort_downloads(confirmed: bool = False):
    from .files import known_folders
    d = known_folders().get("downloads")
    if not d:
        return {"error": "Downloads folder not found"}
    plan = {}
    for f in d.iterdir():
        if f.is_file():
            for folder, exts in SORT.items():
                if f.suffix.lower() in exts:
                    plan.setdefault(folder, []).append(f)
    summary = {k: len(v) for k, v in plan.items()}
    if not confirmed:
        return {"plan": summary, "needs_confirmation": "Move these files into subfolders of Downloads?"}
    moved = 0
    for folder, files in plan.items():
        (d / folder).mkdir(exist_ok=True)
        for f in files:
            try:
                shutil.move(str(f), str(d / folder / f.name))
                moved += 1
            except Exception:
                pass
    return {"moved": moved, "into": summary}


# ===================================================================== battery saver
BATT = {"auto_done": False}


@tool("Battery saver on/off: dims the screen, lowers volume and turns off camera/hand tracking to save power.",
      on=("bool", "true = save battery"))
def battery_saver(on: bool = True):
    from .system import set_brightness, set_volume
    if on:
        try:
            set_brightness(35)
        except Exception:
            pass
        try:
            set_volume(level=30)
        except Exception:
            pass
        try:
            from ..vision import HANDS, camera_vision
            if HANDS.on:
                HANDS.stop()
            camera_vision(False)
        except Exception:
            pass
        bus.emit("toast", text="🔋 Battery saver ON")
        return {"battery_saver": "on"}
    try:
        set_brightness(70)
    except Exception:
        pass
    return {"battery_saver": "off"}


def battery_watch(snapshot):
    """Called from the stats loop: at 20% on battery, apply the saver once and warn (phone too)."""
    b, plugged = snapshot.get("battery"), snapshot.get("plugged")
    if b is None:
        return
    if plugged or b > 25:
        BATT["auto_done"] = False
        return
    if b <= 20 and not BATT["auto_done"]:
        BATT["auto_done"] = True
        battery_saver(True)
        bus.emit("system_say", text=f"(System: battery is at {b}%. Tell the user briefly you turned on battery saver and suggest charging.)")
        bus.emit("phone_alert", text=f"🔋 Laptop battery {b}% — battery saver turned on")


# ===================================================================== screen recording (only when asked)
REC = {"p": None, "path": None}


def _ffmpeg():
    return shutil.which("ffmpeg") or next((str(x) for x in Path(os.environ.get("LOCALAPPDATA", "")).glob(
        "Microsoft/WinGet/Packages/*FFmpeg*/*/bin/ffmpeg.exe")), None)


@tool("Start or stop recording the screen to Videos\\OCEAN Recordings (only when the user asks).",
      on=("bool", "true = start, false = stop"))
def screen_record(on: bool):
    from .files import known_folders
    if not on:
        if not REC["p"]:
            return {"error": "No recording is running"}
        try:
            REC["p"].stdin.write(b"q")
            REC["p"].stdin.flush()
            REC["p"].wait(15)
        except Exception:
            REC["p"].kill()
        p, REC["p"] = REC["path"], None
        return {"saved": p}
    ff = _ffmpeg()
    if not ff:
        return {"error": "ffmpeg is not installed (winget install Gyan.FFmpeg)"}
    d = known_folders().get("videos", Path.home()) / "OCEAN Recordings"
    d.mkdir(parents=True, exist_ok=True)
    REC["path"] = str(d / time.strftime("recording_%Y%m%d_%H%M%S.mp4"))
    REC["p"] = subprocess.Popen([ff, "-y", "-loglevel", "error", "-f", "gdigrab", "-framerate", "24", "-i", "desktop",
                                 "-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p", REC["path"]],
                                stdin=subprocess.PIPE, creationflags=CREATE_NO_WINDOW)
    bus.emit("toast", text="⏺ Screen recording started")
    return {"recording": True}


# ===================================================================== whiteboard maths (hand-written in the air)
@tool("Solve the maths / question the user wrote in the air on the hologram whiteboard (with hand gestures).",
      language=("str", "Hindi / Hinglish / English", False))
def solve_drawing(language: str = "Hinglish"):
    from google.genai import types
    from ..vision import HANDS
    from .holo import _sketch_png
    from .computer import generate
    strokes = HANDS.strokes + [v for v in HANDS.cur.values() if len(v) > 2]
    if not strokes:
        return {"error": "Nothing written yet — HANDS ON in the HOLO column, then pinch and write."}
    r = generate([types.Part.from_bytes(data=_sketch_png(strokes), mime_type="image/png"),
                  f"This is handwriting drawn in the air (maybe messy). Read the question/equation, then solve it step by step "
                  f"in {language}. Start with 'I read: …'. End with 'Answer: …'."], CFG.get("code_model", CFG["text_model"]), fast=False)
    text = (r.text or "").strip()
    bus.emit("ai_doc", title="✏️ Whiteboard", text=text, path="not saved")
    return {"solution": text[:2500]}


# ===================================================================== presentation mode (gestures → slides)
@tool("Presentation mode: hand flick right = next slide, flick left = previous, open palm held 1 s = play/pause. "
      "Works with PowerPoint, PDF viewers, YouTube, VLC.", on=("bool", "true = start, false = stop"))
def presentation_mode(on: bool):
    from ..vision import HANDS
    if not on:
        return HANDS.stop()
    return HANDS.start("present")


# ===================================================================== YouTube (public data, no login)
def _yt_html(url):
    req = __import__("urllib.request").request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    return urlopen(req, timeout=12).read().decode("utf-8", "ignore")


@tool("YouTube channel report from public data: subscribers + latest videos with views. Give a handle like "
      "'@yourchannel' or a channel link (defaults to the user's channel link in Settings).",
      channel=("str", "Handle or URL", False))
def youtube_report(channel: str = ""):
    ch = channel or CFG.get("youtube_channel_url", "")
    if not ch:
        return {"error": "Tell me the channel handle (e.g. @name) or put your channel link in Settings."}
    url = ch if ch.startswith("http") else f"https://www.youtube.com/{ch if ch.startswith('@') else '@' + ch}"
    try:
        html = _yt_html(url.rstrip("/") + "/videos")
    except Exception as e:
        return {"error": f"Couldn't open the channel: {e}"}
    subs = re.search(r'"subscriberCountText":\{[^}]*?"simpleText":"([^"]+)"', html) or re.search(r'([\d.,]+[KMB]?) subscribers', html)
    title = re.search(r'<meta property="og:title" content="([^"]+)"', html)
    vids = []
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if m:
        def walk(o):
            if isinstance(o, dict):
                if "videoRenderer" in o:
                    v = o["videoRenderer"]
                    t = "".join(r.get("text", "") for r in v.get("title", {}).get("runs", []))
                    vids.append({"title": t, "views": v.get("viewCountText", {}).get("simpleText", ""),
                                 "published": v.get("publishedTimeText", {}).get("simpleText", "")})
                if "lockupViewModel" in o:                    # 2026 layout
                    lv = o["lockupViewModel"].get("metadata", {}).get("lockupMetadataViewModel", {})
                    t = lv.get("title", {}).get("content", "")
                    parts = []
                    for row in lv.get("metadata", {}).get("contentMetadataViewModel", {}).get("metadataRows", []):
                        for mp in row.get("metadataParts", []):
                            parts.append(mp.get("text", {}).get("content", ""))
                    if t:
                        vids.append({"title": t, "views": next((x for x in parts if "view" in x), ""),
                                     "published": next((x for x in parts if "ago" in x), "")})
                for x in o.values():
                    walk(x)
            elif isinstance(o, list):
                for x in o:
                    walk(x)
        try:
            walk(json.loads(m.group(1)))
        except Exception:
            pass
    return {"channel": title.group(1) if title else ch, "subscribers": subs.group(1) if subs else "?", "latest_videos": vids[:8]}


@tool("Make a YouTube thumbnail (1280x720): free AI background image + bold title text. Shown on screen; saved to "
      "Desktop\\YouTube\\OCEAN Thumbnails because the user asked for it.",
      title=("str", "Big text on the thumbnail (2-5 words)"), scene=("str", "What the background should show"))
def make_thumbnail(title: str, scene: str):
    from PIL import Image, ImageDraw, ImageFont, ImageFilter
    from .files import known_folders
    try:
        from gradio_client import Client
        res = Client("black-forest-labs/FLUX.1-schnell", verbose=False).predict(
            prompt=f"YouTube thumbnail background, dramatic, high contrast, cinematic lighting, {scene}, no text",
            seed=0, randomize_seed=True, width=1280, height=720, num_inference_steps=4, api_name="/infer")
        bg_path = res[0] if isinstance(res, (list, tuple)) else res
        img = Image.open(bg_path).convert("RGB").resize((1280, 720))
    except Exception as e:
        log.warning("thumbnail bg failed: %s", e)
        img = Image.new("RGB", (1280, 720), (20, 24, 48))
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype("C:/Windows/Fonts/impact.ttf", 120)
    words, lines, cur = title.upper().split(), [], ""
    for w in words:
        if len(cur + " " + w) > 14 and cur:
            lines.append(cur); cur = w
        else:
            cur = (cur + " " + w).strip()
    lines.append(cur)
    y = 720 - 70 - len(lines) * 125
    for i, ln in enumerate(lines):
        col = (255, 214, 0) if i == len(lines) - 1 else (255, 255, 255)
        d.text((60, y + i * 125), ln, font=font, fill=col, stroke_width=10, stroke_fill=(0, 0, 0))
    out_dir = known_folders().get("desktop", Path.home()) / "YouTube" / "OCEAN Thumbnails"
    out_dir.mkdir(parents=True, exist_ok=True)
    p = out_dir / (re.sub(r"[^\w]+", "_", title)[:40] + time.strftime("_%H%M%S.jpg"))
    img.save(p, quality=92)
    os.startfile(str(p))
    return {"saved": str(p)}


def start():
    bg(reminder_loop)
