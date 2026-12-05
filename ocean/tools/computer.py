"""Mouse/keyboard control + Gemini-vision 'click on the thing that says My channel'."""
import ctypes
import io
import json
import re
import time

import mss
from PIL import Image

from ..config import CFG
from ..core import tool, log

# Same DPI mode pywebview uses (system-aware): screenshots, clicks and the window all use physical pixels.
ctypes.windll.user32.SetProcessDPIAware()

_client = None


def client():
    global _client
    from google import genai
    if _client is None or getattr(_client, "_ocean_key", None) != CFG["api_key"]:
        from google.genai import types
        # no hidden SDK retries: if a model is busy we jump to the next one ourselves (much faster)
        _client = genai.Client(api_key=CFG["api_key"], http_options=types.HttpOptions(
            timeout=120000, retry_options=types.HttpRetryOptions(attempts=1)))
        _client._ocean_key = CFG["api_key"]
    return _client


def screenshot(max_side=1280, quality=70):
    """Primary monitor -> (jpeg bytes, real width, real height, scale)."""
    with mss.mss() as s:
        mon = s.monitors[1]
        raw = s.grab(mon)
    img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
    w, h = img.size
    scale = min(1.0, max_side / max(w, h))
    if scale < 1:
        img = img.resize((int(w * scale), int(h * scale)), Image.BILINEAR)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue(), w, h, mon


_no_budget: set = set()


FALLBACK_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.7-flash", "gemini-3.6-flash",
                   "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]
_dead: set = set()          # models this key can't use (retired / not found)


def _one(model, contents, cfg, fast):
    from google.genai import types
    if fast and model not in _no_budget:
        try:
            return client().models.generate_content(model=model, contents=contents, config=types.GenerateContentConfig(
                thinking_config=types.ThinkingConfig(thinking_budget=0), **cfg))
        except Exception as e:
            m = str(e).lower()
            if not any(k in m for k in ("thinking", "budget", "invalid_argument", "invalid argument")):
                raise
            _no_budget.add(model)
    return client().models.generate_content(model=model, contents=contents,
                                            config=types.GenerateContentConfig(**cfg))


_busy = {}                      # model -> time until which it is rate-limited (skip it, don't wait on it)


def generate(contents, model=None, fast=True, **cfg):
    """generate_content with thinking off for speed; if a model is busy (503/429) or retired (404),
    move on to the next Flash model so OCEAN never just fails. Busy models are skipped for their cool-down
    (from Google's retry hint, else 45 s) so later calls go straight to a free model instead of re-trying."""
    import re as _re
    first = model or CFG["text_model"]
    chain = [first] + [m for m in FALLBACK_MODELS if m != first]
    now = time.time()
    ready = [m for m in chain if m not in _dead and _busy.get(m, 0) <= now]
    cooling = sorted((m for m in chain if m not in _dead and _busy.get(m, 0) > now), key=lambda m: _busy[m])
    last = None
    for m in ready + cooling:
        try:
            return _one(m, contents, cfg, fast)
        except Exception as e:
            s = str(e)
            last = e
            if "404" in s or "NOT_FOUND" in s or "no longer available" in s:
                _dead.add(m)
                continue
            if any(k in s for k in ("503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED", "overloaded", "500",
                                    "504", "DEADLINE", "timed out", "Timeout", "INVALID_ARGUMENT")):
                hint = _re.search(r"retry in ([\d.]+)s|'retryDelay': '(\d+)s'", s)
                wait = float(next(g for g in hint.groups() if g)) if hint else 45.0
                _busy[m] = time.time() + min(wait, 120)
                log.warning("model %s busy (cool-down %ds), trying next", m, int(min(wait, 120)))
                continue
            raise
    off = _ollama(contents, cfg)                   # every Gemini model busy / out of quota → offline brain
    if off is not None:
        return off
    raise last


class _Resp:
    def __init__(self, text):
        self.text = text


def _local_model(parts):
    """Best installed offline model for the job: a coder model for code, else the biggest general one."""
    import json as _j
    import urllib.request as _u
    want = CFG.get("ollama_model")
    if want:
        return want
    try:
        with _u.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r:
            have = [m["name"] for m in _j.loads(r.read()).get("models", [])]
    except Exception:
        have = []
    text = " ".join(parts).lower()
    codey = any(k in text for k in ("html", "javascript", "python", "code", "css", "function", "website", "app", "<!doctype"))
    order = (["qwen2.5-coder:7b", "qwen2.5-coder:3b", "qwen3:4b", "qwen3:1.7b"] if codey
             else ["qwen3:4b", "qwen2.5-coder:7b", "qwen3:1.7b", "qwen2.5-coder:3b"])
    return next((m for m in order if m in have), have[0] if have else "qwen3:4b")


def _ollama(contents, cfg):
    """Offline fallback via Ollama (localhost:11434) for text-only requests. Returns None if unavailable."""
    import json as _j
    import urllib.request as _u
    parts = contents if isinstance(contents, list) else [contents]
    if any(not isinstance(p, str) for p in parts):
        return None                                # images/audio need Gemini
    sysmsg = cfg.get("system_instruction") or ""
    msgs = ([{"role": "system", "content": str(sysmsg)}] if sysmsg else []) + \
           [{"role": "user", "content": "\n\n".join(parts) + " /no_think"}]
    body = {"model": _local_model(parts), "messages": msgs, "stream": False,
            "options": {"temperature": float(cfg.get("temperature", 0.4))}}
    if cfg.get("response_mime_type") == "application/json":
        body["format"] = "json"
    try:
        req = _u.Request("http://127.0.0.1:11434/api/chat", data=_j.dumps(body).encode(),
                         headers={"Content-Type": "application/json"})
        with _u.urlopen(req, timeout=int(CFG.get("ollama_timeout", 900))) as r:   # laptop CPU: big jobs are slow
            txt = _j.loads(r.read())["message"]["content"]
        import re as _re
        txt = _re.sub(r"<think>.*?</think>", "", txt, flags=_re.S).strip()
        log.info("answered offline with Ollama")
        return _Resp(txt)
    except Exception as e:
        log.warning("ollama fallback unavailable: %s", str(e)[:120])
        return None


def _vision(prompt: str, jpeg: bytes, json_out=False):
    from google.genai import types
    r = generate([types.Part.from_bytes(data=jpeg, mime_type="image/jpeg"), prompt], CFG["vision_model"],
                 temperature=0.1, response_mime_type="application/json" if json_out else "text/plain")
    return r.text or ""


@tool("Look at the screen right now and answer a question about it (read text, describe, find something).",
      question=("str", "What to look for / answer"))
def look_at_screen(question: str):
    jpeg, *_ = screenshot()
    return {"answer": _vision(question, jpeg)}


def locate(description: str):
    jpeg, w, h, mon = screenshot(1600, 80)
    prompt = ("Find this UI element on the screenshot: \"" + description + "\". Return JSON "
              '{"found": true/false, "box_2d": [ymin, xmin, ymax, xmax] normalized 0-1000, "label": "..."}. '
              "Pick the single best match.")
    txt = _vision(prompt, jpeg, json_out=True)
    m = re.search(r"\{.*\}", txt, re.S)
    data = json.loads(m.group(0)) if m else {}
    if isinstance(data, list):
        data = data[0] if data else {}
    if not data.get("found", True) or "box_2d" not in data:
        return None
    y0, x0, y1, x1 = data["box_2d"]
    cx = mon["left"] + int((x0 + x1) / 2 / 1000 * w)
    cy = mon["top"] + int((y0 + y1) / 2 / 1000 * h)
    return cx, cy, data.get("label", description)


# ------------------------------------------------------------------ raw input via SendInput-compatible calls
U = ctypes.windll.user32


def move(x, y):
    U.SetCursorPos(int(x), int(y))


def mouse(button="left", down=True):
    flags = {("left", True): 0x2, ("left", False): 0x4, ("right", True): 0x8, ("right", False): 0x10,
             ("middle", True): 0x20, ("middle", False): 0x40}[(button, down)]
    U.mouse_event(flags, 0, 0, 0, 0)


def click(x=None, y=None, button="left", double=False):
    if x is not None:
        move(x, y)
        time.sleep(0.03)
    for _ in range(2 if double else 1):
        mouse(button, True)
        mouse(button, False)
        time.sleep(0.05)


def wheel(amount):
    U.mouse_event(0x0800, 0, 0, int(amount), 0)


@tool("Click on something visible on screen described in words, e.g. 'the My channel button', 'Subscribe', "
      "'the search box'. OCEAN looks at the screen, finds it and clicks it.",
      target=("str", "Description of what to click"),
      button=("str", "left/right", False, ["left", "right"]),
      double=("bool", "Double-click", False))
def click_on(target: str, button: str = "left", double: bool = False):
    try:                                       # 1) instant + free: the real links/buttons of the window (UI Automation)
        from . import uia
        h = uia.find(target)
        if h:
            name, (x, y), _el = h
            click(x, y, button, double)
            return {"clicked": name[:80], "x": x, "y": y, "how": "ui"}
    except Exception as e:
        log.warning("uia click: %s", str(e)[:120])
    hit = locate(target)                       # 2) fallback: look at the screen with vision
    if not hit:
        return {"error": f"Couldn't see '{target}' on the screen"}
    x, y, label = hit
    click(x, y, button, double)
    return {"clicked": label, "x": x, "y": y}


@tool("Type text into whatever is focused (like typing on the keyboard).",
      text=("str", "Text to type"), press_enter=("bool", "Press Enter after", False))
def type_text(text: str, press_enter: bool = False):
    import pyautogui
    pyautogui.FAILSAFE = False
    if text.isascii():
        pyautogui.write(text, interval=0.008)
    else:  # Hindi/emoji: paste via clipboard
        from .system import clipboard
        clipboard(text)
        pyautogui.hotkey("ctrl", "v")
    if press_enter:
        pyautogui.press("enter")
    return {"typed": len(text)}


@tool("Press a key or shortcut, e.g. 'enter', 'ctrl+c', 'alt+tab', 'win+d', 'ctrl+shift+esc', 'f5'.",
      keys=("str", "Key combo"), times=("int", "Repeat count", False))
def press_keys(keys: str, times: int = 1):
    import pyautogui
    pyautogui.FAILSAFE = False
    parts = [k.strip().lower().replace("windows", "win") for k in keys.split("+")]
    for _ in range(max(1, int(times))):
        pyautogui.hotkey(*parts) if len(parts) > 1 else pyautogui.press(parts[0])
        time.sleep(0.05)
    return {"pressed": keys}


@tool("Scroll the window under the mouse up or down.",
      direction=("str", "up/down", True, ["up", "down"]), amount=("int", "Notches (default 5)", False))
def scroll(direction: str, amount: int = 5):
    wheel((120 if direction == "up" else -120) * int(amount))
    return {"scrolled": direction}


@tool("Take a screenshot and save it to the Pictures/Screenshots folder.")
def take_screenshot():
    from .files import known_folders
    folder = known_folders().get("pictures") / "Screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    with mss.mss() as s:
        path = folder / time.strftime("OCEAN_%Y%m%d_%H%M%S.png")
        s.shot(mon=1, output=str(path))
    return {"saved": str(path)}


@tool("Switch to / bring forward a window whose title contains the text (e.g. 'YouTube', 'Blender').",
      title=("str", "Part of the window title"))
def focus_window(title: str):
    from ..core import ps
    safe = title.replace("'", "''")
    out = ps.run(
        "Add-Type @'\nusing System;using System.Runtime.InteropServices;public class FW{"
        "[DllImport(\"user32.dll\")]public static extern bool SetForegroundWindow(IntPtr h);"
        "[DllImport(\"user32.dll\")]public static extern bool ShowWindow(IntPtr h,int c);}\n'@ -ErrorAction SilentlyContinue\n"
        f"$p = Get-Process | Where-Object {{ $_.MainWindowTitle -like '*{safe}*' }} | Select-Object -First 1\n"
        "if ($p) { [FW]::ShowWindow($p.MainWindowHandle, 9) | Out-Null; [FW]::SetForegroundWindow($p.MainWindowHandle) | Out-Null; $p.MainWindowTitle } else { 'NONE' }")
    return {"error": f"No window titled like '{title}'"} if "NONE" in out else {"focused": out}


@tool("List the titles of open windows.")
def list_windows():
    from ..core import ps
    out = ps.run("Get-Process | Where-Object { $_.MainWindowTitle } | ForEach-Object { $_.ProcessName + ' | ' + $_.MainWindowTitle }")
    return {"windows": out.splitlines()[:40]}
