"""Whatever OCEAN opens (a website, a YouTube tab, a PPT/Excel/PDF, an app) must really be SHOWN: in front of
everything and MAXIMIZED — never hidden behind OCEAN's window or opened small.
install() wraps webbrowser.open*, os.startfile and subprocess.Popen once at start-up, so every tool gets it."""
import ctypes
import os
import subprocess
import threading
import time
import webbrowser
from ctypes import wintypes

from .core import log

U = ctypes.windll.user32
BROWSERS = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe")
_SKIP = ("python.exe", "pythonw.exe", "ocean.exe", "cmd.exe", "conhost.exe", "powershell.exe", "ffmpeg.exe",
         "cloudflared.exe", "msedgewebview2.exe", "explorer.exe", "textinputhost.exe")
_busy = threading.Lock()


def _exe(h):
    pid = wintypes.DWORD()
    U.GetWindowThreadProcessId(h, ctypes.byref(pid))
    k = ctypes.windll.kernel32.OpenProcess(0x1000, False, pid.value)
    if not k:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(520)
        n = wintypes.DWORD(520)
        ctypes.windll.kernel32.QueryFullProcessImageNameW(k, 0, buf, ctypes.byref(n))
        return os.path.basename(buf.value).lower()
    finally:
        ctypes.windll.kernel32.CloseHandle(k)


def _title(h):
    b = ctypes.create_unicode_buffer(300)
    U.GetWindowTextW(h, b, 300)
    return b.value


def _windows():
    """Visible top-level app windows, front-most first."""
    out = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def cb(h, _):
        if U.IsWindowVisible(h) and not U.GetWindow(h, 4) and _title(h).strip():   # GW_OWNER == 4 → skip popups
            out.append(h)
        return True
    U.EnumWindows(cb, 0)
    return out


def _show(h):
    from .tools.uia import force_front
    U.ShowWindow(h, 3)                               # SW_MAXIMIZE
    force_front(h)
    U.ShowWindow(h, 3)
    log.info("shown maximized: %s (%s)", _title(h)[:60], _exe(h))


def _watch(before, browser, hint=""):
    """Find the window that the open created (or the browser that got the new tab) and bring it up maximized."""
    if not _busy.acquire(timeout=1):
        return
    try:
        hint = (hint or "").lower()
        end = time.time() + 12
        while time.time() < end:
            time.sleep(0.6)
            wins = _windows()
            new = [h for h in wins if h not in before and _exe(h) not in _SKIP]
            if hint:
                named = [h for h in wins if hint in _title(h).lower() and _exe(h) not in _SKIP]
                if named:
                    new = named + new
            if new:
                time.sleep(0.8)                      # let it finish creating (Office shows a splash first)
                _show(new[0])
                return
            if browser and time.time() > end - 9:    # new tab in an already open browser
                br = [h for h in wins if _exe(h) in BROWSERS]
                if br:
                    _show(br[0])
                    return
    except Exception as e:
        log.warning("showfront: %s", e)
    finally:
        _busy.release()


def after_open(browser=False, hint=""):
    try:
        before = set(_windows())
    except Exception:
        before = set()
    threading.Thread(target=_watch, args=(before, browser, hint), daemon=True).start()


def install():
    if getattr(webbrowser, "_ocean_front", False):
        return
    webbrowser._ocean_front = True
    _wb = webbrowser.open

    def wb_open(url, new=0, autoraise=True):
        r = _wb(url, new, autoraise)
        if not str(url).startswith(("http://127.0.0.1:87", "http://localhost:87")):
            after_open(browser=True)
        return r
    webbrowser.open = wb_open
    webbrowser.open_new = lambda url: wb_open(url, 1)
    webbrowser.open_new_tab = lambda url: wb_open(url, 2)

    _sf = os.startfile

    def startfile(path, *a, **k):
        r = _sf(path, *a, **k)
        s = str(path)
        if not k.get("operation") and not (a and a[0] not in ("open", None)):
            after_open(browser=s.startswith("http"), hint=os.path.splitext(os.path.basename(s))[0][:30])
        return r
    os.startfile = startfile

    _P = subprocess.Popen

    class Popen(_P):                                 # apps launched with Popen (open_app, start …) — GUI only
        def __init__(self, args, *a, **k):
            gui = not (k.get("creationflags", 0) & 0x08000000) and k.get("stdout") is None
            before = set(_windows()) if gui else None
            super().__init__(args, *a, **k)
            if gui:
                threading.Thread(target=_watch, args=(before, False), daemon=True).start()
    subprocess.Popen = Popen
    log.info("showfront: opened windows will come up front + maximized")
