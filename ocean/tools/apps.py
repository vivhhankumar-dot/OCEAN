"""Apps, browser, YouTube, VLC, shell commands."""
import difflib
import json
import os
import re
import subprocess
import urllib.parse
import urllib.request

from ..core import urlopen as _urlopen
import webbrowser

import psutil

from ..config import CFG, find_vlc
from ..core import tool, ps, bg, log

_APPS: dict[str, str] = {}      # lower name -> AppID (works for Win32 + Store apps)
OPENED: set[str] = set()        # process names OCEAN launched this session (closed on "shutdown OCEAN")
_SKIP = {"explorer.exe", "ocean.exe", "python.exe", "pythonw.exe", "msedgewebview2.exe", "conhost.exe",
         "powershell.exe", "svchost.exe", "runtimebroker.exe", "applicationframehost.exe", "dllhost.exe",
         "backgroundtaskhost.exe", "searchhost.exe", "sihost.exe", "ctfmon.exe", "audiodg.exe"}


def track_launch():
    """Call right before launching something; ~4 s later we note which new programs appeared."""
    before = {p.info["name"].lower() for p in psutil.process_iter(["name"]) if p.info["name"]}

    def later():
        import time
        time.sleep(4)
        for p in psutil.process_iter(["name"]):
            n = (p.info["name"] or "").lower()
            if n and n not in before and n not in _SKIP:
                OPENED.add(n)
    bg(later)

ALIASES = {"chrome": "google chrome", "vs code": "visual studio code", "vscode": "visual studio code",
           "code": "visual studio code", "word": "word", "excel": "excel", "powerpoint": "powerpoint",
           "settings": "settings", "calculator": "calculator", "notepad": "notepad", "explorer": "file explorer",
           "file manager": "file explorer", "cmd": "command prompt", "terminal": "terminal", "vlc": "vlc media player",
           "store": "microsoft store", "camera": "camera", "paint": "paint", "edge": "microsoft edge"}


def load_apps():
    global _APPS
    try:
        out = ps.run("Get-StartApps | Select-Object Name,AppID | ConvertTo-Json -Compress", timeout=40)
        data = json.loads(out[out.find("["):]) if "[" in out else []
        _APPS = {d["Name"].lower(): d["AppID"] for d in data if d.get("Name")}
        log.info("loaded %d start apps", len(_APPS))
    except Exception:
        log.exception("Get-StartApps failed")


bg(load_apps)


def _match_app(name: str):
    n = ALIASES.get(name.lower().strip(), name.lower().strip())
    if n in _APPS:
        return n
    starts = [k for k in _APPS if k.startswith(n)]
    if starts:
        return min(starts, key=len)
    contains = [k for k in _APPS if n in k]
    if contains:
        return min(contains, key=len)
    close = difflib.get_close_matches(n, list(_APPS), n=1, cutoff=0.6)
    return close[0] if close else None


@tool("Open / launch any installed app by name (Chrome, VLC, Blender, Word, Settings, Calculator, Spotify...).",
      name=("str", "App name"))
def open_app(name: str):
    if not _APPS:
        load_apps()
    key = _match_app(name)
    if key in ("google chrome", "microsoft edge", "brave"):
        h = _browser_win()
        if h:
            _focus(h)
            return {"opened": key, "note": "already open - brought it to the front (no new window)"}
    if key:
        track_launch()
        subprocess.Popen(["explorer.exe", f"shell:AppsFolder\\{_APPS[key]}"])
        return {"opened": key}
    try:
        os.startfile(name)
        return {"opened": name}
    except OSError:
        return {"error": f"Couldn't find an app called '{name}'"}


@tool("Close an app (all its windows) by name, e.g. 'chrome', 'vlc', 'notepad'.",
      name=("str", "App or process name"))
def close_app(name: str):
    import time
    n = name.lower().replace(".exe", "").strip()
    n = {"chrome": "chrome", "google chrome": "chrome", "vs code": "code", "visual studio code": "code",
         "word": "winword", "excel": "excel", "edge": "msedge", "vlc media player": "vlc"}.get(n, n)
    procs = []
    for p in psutil.process_iter(["name"]):
        pn = (p.info["name"] or "").lower().replace(".exe", "")
        if pn == n or (len(n) > 3 and n in pn):
            if pn in ("ocean", "python", "pythonw", "explorer", "msedgewebview2"):
                continue
            procs.append(p)
    if not procs:
        return {"error": f"No running app matched '{name}'"}
    names = sorted({p.info["name"] for p in procs})
    # 1) polite close: WM_CLOSE to every window of the app = same as clicking X, so Chrome/Edge save the session
    #    normally and DON'T show "Restore pages?" next time (killing the process makes them think they crashed).
    _close_windows({p.pid for p in procs})
    deadline = time.time() + 8
    while time.time() < deadline and any(p.is_running() and p.status() != psutil.STATUS_ZOMBIE for p in procs):
        time.sleep(0.4)
    # 2) only what is still alive after 8 s (stuck / background helpers) gets terminated
    left = [p for p in procs if p.is_running()]
    if left and n not in ("chrome", "msedge", "brave"):
        for p in left:
            try:
                p.terminate()
            except Exception:
                pass
    elif left:                                  # browser helpers left behind: let them exit on their own
        time.sleep(2)
    return {"closed": names, "how": "closed normally (like clicking X)"}


def _close_windows(pids: set):
    import ctypes
    from ctypes import wintypes
    U = ctypes.windll.user32
    hs = []

    def cb(h, _):
        pid = wintypes.DWORD()
        U.GetWindowThreadProcessId(h, ctypes.byref(pid))
        if pid.value in pids and U.IsWindowVisible(h) and U.GetWindowTextLengthW(h):
            hs.append(h)
        return True
    U.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    for h in hs:
        U.PostMessageW(h, 0x0010, 0, 0)        # WM_CLOSE


def _chrome():
    for p in (r"C:\Program Files\Google\Chrome\Application\chrome.exe",
              r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
              os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe")):
        if os.path.exists(p):
            return p
    return None


_RECENT: dict[str, float] = {}      # url -> when OCEAN last opened it (stops the same page opening 3-4 times)
_BROWSER_RX = re.compile(r"(?: - [^-]+)? - Microsoft\W*Edge$| - Google Chrome$| - Brave$")


def _browser_windows():
    """[(hwnd, page title)] of visible Chrome / Edge / Brave windows, front-most first (title = the ACTIVE tab)."""
    import ctypes
    from ctypes import wintypes
    U = ctypes.windll.user32
    out = []

    def cb(h, _):
        if U.IsWindowVisible(h):
            n = U.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                U.GetWindowTextW(h, b, n + 1)
                if _BROWSER_RX.search(b.value):
                    out.append((h, _BROWSER_RX.sub("", b.value)))
        return True
    U.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return out


def _browser_win(word: str | None = None):
    for h, page in _browser_windows():
        if not word or word.lower() in page.lower():
            return h
    return None


def _site_word(url: str) -> str:
    host = urllib.parse.urlparse(url).netloc.lower()
    for pre in ("www.", "m.", "mobile."):
        host = host.removeprefix(pre)
    known = {"youtube.com": "YouTube", "youtu.be": "YouTube", "music.youtube.com": "YouTube Music",
             "studio.youtube.com": "YouTube Studio", "google.com": "Google", "instagram.com": "Instagram",
             "facebook.com": "Facebook", "web.whatsapp.com": "WhatsApp", "x.com": "X", "twitter.com": "X",
             "github.com": "GitHub", "gmail.com": "Gmail", "mail.google.com": "Gmail"}
    return known.get(host) or host.split(".")[0].capitalize()


def _nav_in(h, url: str):
    """Load url in the active tab of browser window h (no new tab)."""
    import time
    import pyautogui
    _focus(h)
    time.sleep(0.35)
    pyautogui.FAILSAFE = False
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.1)
    pyautogui.write(url, interval=0.004)
    pyautogui.press("enter")


def open_in_browser(url: str, reuse: bool = True) -> str:
    """Open url WITHOUT piling up tabs: the same url asked again within 30 s just brings the browser up; if that
    site is already the active tab of a browser window it is re-used (same tab). Only otherwise a new tab."""
    import time
    key = url.rstrip("/").lower()
    now = time.time()
    if reuse:
        try:
            if now - _RECENT.get(key, 0) < 30:
                h = _browser_win()
                if h:
                    _focus(h)
                    return "already open"
            h = _browser_win(_site_word(url))
            if h:
                _RECENT[key] = now
                p = urllib.parse.urlparse(url)
                if p.path in ("", "/") and not p.query:
                    _focus(h)
                    return "already open"
                _nav_in(h, url)
                return "same tab"
        except Exception as e:
            log.warning("browser reuse failed: %s", str(e)[:120])
    _RECENT[key] = now
    track_launch()
    c = _chrome()
    if c:
        subprocess.Popen([c, url])
    else:
        webbrowser.open(url)
    return "new tab"


@tool("Open a website / URL in the browser. If that site is already open it re-uses that tab (never call it twice "
      "for the same site).", url=("str", "URL or site name like youtube.com"))
def open_url(url: str):
    if not re.match(r"^[a-z]+://", url):
        url = "https://" + url.strip()
    return {"opened": url, "tab": open_in_browser(url)}


@tool("Google something in the browser (for the user to see). Re-uses the Google tab if one is in front. For "
      "answering facts yourself, use your own Google Search grounding instead. For YouTube searches use "
      "youtube_search, NOT this.", query=("str", "Search text"))
def web_search(query: str):
    tab = open_in_browser("https://www.google.com/search?q=" + urllib.parse.quote(query))
    return {"searched": query, "tab": tab}


@tool("Search YouTube and show the results page ('YouTube pe X search karo / dhoondo'). Re-uses the open YouTube "
      "tab. To PLAY something use play_youtube instead.", query=("str", "What to search on YouTube"))
def youtube_search(query: str):
    url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query)
    h = _yt_hwnd()
    if h:
        _nav_in(h, url)
        tab = "same tab"
    else:
        tab = open_in_browser(url)
    return {"searched_youtube": query, "tab": tab}


def _first_video(query: str):
    req = urllib.request.Request("https://www.youtube.com/results?search_query=" + urllib.parse.quote(query),
                                 headers={"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    html = _urlopen(req, timeout=6).read().decode("utf-8", "ignore")
    m = re.search(r'"videoRenderer":\{"videoId":"([\w-]{11})".*?"title":\{"runs":\[\{"text":"(.*?)"', html)
    if m:
        try:
            title = json.loads("\"" + m.group(2) + "\"")
        except Exception:
            title = m.group(2)
        return m.group(1), title
    m = re.search(r'"lockupViewModel".{0,400}?"contentId":"([\w-]{11})"', html, re.S) or         re.search(r'"videoId":"([\w-]{11})"', html)
    return (m.group(1), query) if m else (None, None)


def _yt_hwnd():
    """Handle of a visible browser window whose active tab is YouTube (or None)."""
    import ctypes
    from ctypes import wintypes
    U = ctypes.windll.user32
    found = []

    def cb(h, _):
        if U.IsWindowVisible(h):
            n = U.GetWindowTextLengthW(h)
            if n:
                b = ctypes.create_unicode_buffer(n + 1)
                U.GetWindowTextW(h, b, n + 1)
                t = b.value
                if "YouTube" in t and ("Chrome" in t or "Edge" in t or "Brave" in t):
                    found.append(h)
        return True
    U.EnumWindows(ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(cb), 0)
    return found[0] if found else None


def _focus(h):
    import ctypes
    U = ctypes.windll.user32
    U.ShowWindow(h, 9 if U.IsIconic(h) else 5)
    U.keybd_event(0x12, 0, 0, 0)            # tap Alt so Windows allows the focus change
    U.SetForegroundWindow(h)
    U.keybd_event(0x12, 0, 2, 0)


def yt_navigate(url: str):
    """Load url in the YouTube tab that's already open (so the old song stops) — or open a new one."""
    import time
    import pyautogui
    h = _yt_hwnd()
    if not h:
        open_in_browser(url)
        return "new"
    _focus(h)
    time.sleep(0.35)
    pyautogui.FAILSAFE = False
    pyautogui.hotkey("ctrl", "l")
    time.sleep(0.1)
    pyautogui.write(url, interval=0.004)
    pyautogui.press("enter")
    return "same tab"


AD_WATCH = {"until": 0.0}


def _ad_watch(secs=50):
    """For ~50 s after a video starts: every 1.5 s look for YouTube's 'Skip' button through UI Automation (free,
    no AI call — the old screenshot+Gemini way used up the free limit and made clicks fail) and press it."""
    import time
    from . import uia
    AD_WATCH["until"] = time.time() + secs
    time.sleep(3)
    while time.time() < AD_WATCH["until"]:
        try:
            h = _yt_hwnd()
            if h and uia.press_named(h, "Skip"):
                log.info("youtube: skipped an ad")
                time.sleep(3)
                continue
        except Exception as e:
            log.warning("ad watch: %s", str(e)[:120])
        time.sleep(1.5)


@tool("Play a song/video on YouTube directly. Re-uses the YouTube tab that is already open, so the previous song "
      "stops, and then automatically watches for ads and clicks 'Skip Ad' when it appears.",
      query=("str", "What to play"))
def play_youtube(query: str):
    vid, title = _first_video(query)
    url = (f"https://www.youtube.com/watch?v={vid}" if vid
           else "https://www.youtube.com/results?search_query=" + urllib.parse.quote(query))
    how = yt_navigate(url)
    if vid:
        bg(_ad_watch)
    from .files import note_context
    note_context(now_playing=title or query, player="YouTube", last_song_request=query)
    return {"playing": title or query, "video_id": vid, "tab": how, "ads": "auto-skip on"}


@tool("Skip the YouTube ad that is on screen now (looks for the Skip button for ~30 s and clicks it).")
def youtube_skip_ad():
    bg(_ad_watch, 30)
    return {"watching": "will click Skip as soon as it appears"}


@tool("Open the user's own YouTube channel or YouTube Studio.",
      studio=("bool", "true = YouTube Studio dashboard", False))
def open_my_youtube_channel(studio: bool = False):
    if studio:
        url = "https://studio.youtube.com"
    else:
        url = CFG.get("youtube_channel_url") or "https://www.youtube.com/profile"   # /profile redirects to own channel
    open_in_browser(url)
    return {"opened": url}


@tool("Play a video or audio file in VLC. Give a path, or words from the file name and OCEAN will find it.",
      target=("str", "File path or name words"))
def play_in_vlc(target: str):
    from .files import resolve, _db_find
    vlc = find_vlc()
    if not vlc:
        return {"error": "VLC is not installed"}
    p = resolve(target)
    if not p.exists():
        media = _db_find(target, ext="media", limit=30)
        if not media and len(target.split()) > 1:      # forgive extra spoken words ("wala", "video", "meri")
            media = _db_find(max(target.split(), key=len), ext="media", limit=30)
        if not media:
            return {"error": f"No media file matching '{target}'"}
        p = media[0]["path"]
    track_launch()
    subprocess.Popen([vlc, "--one-instance", str(p)])
    from .files import note_context
    note_context(now_playing=os.path.basename(str(p)), player="VLC", last_file=str(p))
    return {"playing": str(p)}


DANGER = re.compile(r"(format\s+[a-z]:|remove-item.+-recurse|rm\s+-r|rd\s+/s|del\s+/s|reg\s+delete|"
                    r"bcdedit|diskpart|cipher\s+/w|stop-computer|restart-computer|Set-ExecutionPolicy|"
                    r"Remove-ItemProperty|vssadmin\s+delete)", re.I)


@tool("Run a PowerShell command on this PC and return its output (for anything no other tool covers). "
      "Destructive commands need the user's spoken yes and confirmed=true.",
      command=("str", "PowerShell command"),
      confirmed=("bool", "true after the user approved a risky command", False))
def run_command(command: str, confirmed: bool = False):
    if DANGER.search(command) and not confirmed:
        return {"needs_confirmation": f"This command looks destructive: {command}. Ask the user first."}
    out = ps.run(command, timeout=60)
    return {"output": out[-5000:] or "(no output)"}
