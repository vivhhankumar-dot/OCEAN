"""OCEAN Browser — the side-panel browser OCEAN drives herself (docked on the right).

Runs as its OWN process (`OCEAN.exe --browser-host` / `python -m ocean --browser-host`) so heavy sites (YouTube,
Instagram, Studio) never slow down or crash OCEAN, and OCEAN's lean WebView2 flags don't break those sites.
The window is a normal WebView2 browser docked on the right side of the screen. Logins the OWNER types stay saved
(own profile in ~/.ocean/browser).

Control: Chrome DevTools Protocol on 127.0.0.1 (random port, written to ~/.ocean/browser/host.json) — gives REAL
(trusted) mouse clicks, typing and key presses that work on React sites, plus page screenshots.
"""
import ctypes
import json
import os
import random
import socket
import sys
import time

from .config import DATA_DIR

DIR = DATA_DIR / "browser"
INFO = DIR / "host.json"


def _free_port():
    for _ in range(20):
        p = random.randint(19200, 19900)
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", p))
                return p
            except OSError:
                continue
    return 19222


def _work_area():
    try:
        u = ctypes.windll.user32
        scale = u.GetDpiForSystem() / 96.0
        from ctypes import wintypes
        rc = wintypes.RECT()
        u.SystemParametersInfoW(0x30, 0, ctypes.byref(rc), 0)
        return int((rc.right - rc.left) / scale), int((rc.bottom - rc.top) / scale)
    except Exception:
        return 1536, 864


def main(url="about:blank"):
    import webview
    # owner (5 Dec 2026): "Sign in" / target=_blank links must open INSIDE OCEAN's browser - pywebview's default
    # sends every new-window request to the laptop's own browser, so he could never log in to Gmail/Drive here.
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = False
    webview.settings["ALLOW_DOWNLOADS"] = True              # Drive / Gmail attachments download normally
    DIR.mkdir(parents=True, exist_ok=True)
    port = _free_port()
    os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = (
        f"--remote-debugging-port={port} --remote-allow-origins=http://127.0.0.1:{port} "
        "--disable-features=msSmartScreenProtection,msEdgeShoppingAssistant --no-first-run")
    sw, sh = _work_area()
    w = int(sw * 0.46)
    start = url if url and url != "about:blank" else (
        "data:text/html,<body style='background:%2303070d;color:%237fe9ff;font:20px Segoe UI;display:grid;"
        "place-items:center;height:100vh;margin:0'><div>🌊 OCEAN Browser — ready</div></body>")
    win = webview.create_window("OCEAN Browser", url=start, x=sw - w, y=0, width=w, height=sh,
                                min_size=(420, 500), background_color="#03070d", text_select=True)

    def ready():
        INFO.write_text(json.dumps({"port": port, "pid": os.getpid(), "t": time.time()}))
    win.events.loaded += lambda *a: ready()
    try:
        webview.start(gui="edgechromium", storage_path=str(DIR / "profile"), private_mode=False)
    finally:
        try:
            INFO.unlink()
        except Exception:
            pass


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "about:blank")
