"""OCEAN desktop app entry point: HUD window (WebView2 via pywebview) + brain + background services."""
import ctypes
from pathlib import Path
import json
import os
import sys
import threading
import time
import webbrowser
from ctypes import wintypes

import webview

from . import config
from .config import CFG, resource_dir
from .core import bus, log, tool, bg

# tools register themselves on import
from . import voiceid, duck, recent  # noqa: F401  (voice ID, music ducking, recent-work memory)
from .tools import system, files, apps, computer, holo, creator, mail, web, study, outputs, daily, phone, coder, lens, webagent, selfdev, remote, whatsapp, whatsapp_more, gapi, drive, instagram, docs, writer, styles, files_any, learn, mail_more, ytdata, webstudio, videolearn, browser, youtube, github, creative, studio, connectors, freelance, media, security, ytwatch  # noqa: F401
from . import vision, memory  # noqa: F401
from .brain import Brain

brain = Brain()
window: webview.Window | None = None


# ------------------------------------------------------------------ tools that need the app
@tool("Turn screen sharing with OCEAN on/off (OCEAN then sees the screen live).",
      on=("bool", "true = share, false = stop"))
def screen_share(on: bool):
    brain.screen_on = bool(on)
    bus.emit("screen", on=brain.screen_on)
    return {"screen_share": brain.screen_on}


@tool("Shut OCEAN down: closes every app/file OCEAN opened this session (apps that were already open stay), "
      "turns off camera, hand control, screen share and mic, then OCEAN closes itself. Use when the user says "
      "'shutdown ho jao', 'band ho jao', 'OCEAN shut down', 'goodbye OCEAN'. Say a short goodbye first.",
      close_opened_apps=("bool", "Also close the apps/files OCEAN opened (default true)", False))
def shutdown_ocean(close_opened_apps: bool = True):
    import time as _t
    import psutil
    closed = []
    if close_opened_apps:
        procs = [p for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() in apps.OPENED]
        closed = sorted({p.info["name"].lower() for p in procs})
        apps._close_windows({p.pid for p in procs})      # polite close (like X) -> no Chrome "Restore pages"
        _t.sleep(3)
        for p in procs:
            if p.is_running() and p.info["name"].lower() not in ("chrome.exe", "msedge.exe", "brave.exe"):
                try:
                    p.terminate()
                except Exception:
                    pass
    try:
        if vision.HANDS.on:
            vision.HANDS.stop()
        vision.camera_vision(False)
    except Exception:
        pass
    brain.screen_on = False
    brain.mic.enabled = False
    bus.emit("toast", text="OCEAN shutting down… Goodbye, Boss.")
    log.info("shutdown_ocean closed %s", closed)

    def bye():
        for _ in range(60):                 # let the goodbye finish playing (max ~9 s)
            _t.sleep(0.15)
            if not brain.speaker.speaking:
                break
        _t.sleep(0.6)
        os._exit(0)
    bg(bye)
    return {"closing": sorted(set(closed)), "ocean": "shutting down"}


@tool("Show/hide or minimise OCEAN's own window.",
      action=("str", "show/minimize", True, ["show", "minimize"]))
def ocean_window(action: str):
    if window:
        window.restore() if action == "show" else window.minimize()
    return {"done": action}


# ------------------------------------------------------------------ UI event pump (batched, ~20/s)
_pending: list = []
_plock = threading.Lock()
_ui_ready = threading.Event()
_UNLOCKED = threading.Event()


def _on_event(kind, data):
    if kind == "system_say":                      # timers etc. ask OCEAN to speak up on her own
        brain.system_say(data.get("text", ""))
        return
    if kind == "phone_ask":                       # a message from the paired phone
        brain.send_text(data.get("text", ""))
        return
    with _plock:
        if kind in ("level", "stats", "vision"):          # keep only the newest of noisy events
            for i in range(len(_pending) - 1, -1, -1):
                if _pending[i][0] == kind:
                    _pending.pop(i)
                    break
        _pending.append((kind, data))


def _pump():
    _ui_ready.wait()
    while True:
        time.sleep(0.05)
        with _plock:
            batch = _pending[:]
            _pending.clear()
        if not batch or not window:
            continue
        js = ";".join(f"OCEAN.on({json.dumps(k)},{json.dumps(d, default=str)})" for k, d in batch)
        try:
            window.evaluate_js(js)
        except Exception:
            pass


def _stats_loop():
    import psutil
    psutil.cpu_percent(None)
    n = 0
    while True:
        snap = system.snapshot()
        bus.emit("stats", **snap)
        n += 1
        if n % 30 == 0:                              # every 30 s: low-battery watch
            try:
                daily.battery_watch(snap)
            except Exception:
                pass
        time.sleep(1.0)


# ------------------------------------------------------------------ global hotkey Ctrl+Alt+F = mic toggle
def _hotkey_loop():
    user32 = ctypes.windll.user32
    MOD_ALT, MOD_CTRL, MOD_NOREPEAT = 0x1, 0x2, 0x4000
    if not user32.RegisterHotKey(None, 1, MOD_ALT | MOD_CTRL | MOD_NOREPEAT, ord("F")):
        log.warning("hotkey Ctrl+Alt+F unavailable")
        return
    msg = wintypes.MSG()
    while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) != 0:
        if msg.message == 0x0312:
            brain.set_mic(not brain.mic.enabled)
            if window:
                window.restore()


def _set_autostart(on: bool):
    import winreg
    key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run", 0,
                         winreg.KEY_SET_VALUE)
    if on:
        exe = sys.executable if getattr(sys, "frozen", False) else f'"{sys.executable}" -m ocean'
        winreg.SetValueEx(key, "OCEAN", 0, winreg.REG_SZ, f'"{exe}"' if getattr(sys, "frozen", False) else exe)
    else:
        try:
            winreg.DeleteValue(key, "OCEAN")
        except FileNotFoundError:
            pass


def _get_autostart():
    import winreg
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Run")
        winreg.QueryValueEx(key, "OCEAN")
        return True
    except OSError:
        return False


# ------------------------------------------------------------------ JS API
class API:
    def ui_ready(self, info=None):
        log.info("ui viewport %s", info)
        _ui_ready.set()
        bus.emit("index", files=files.INDEX.count, state="ready" if files.INDEX.ready else "scanning")
        bus.emit("mic", on=brain.mic.enabled)
        if os.environ.get("OCEAN_DEMO"):
            pass                                   # demo recording: no Face ID screen (keeps the owner's face out)
        elif CFG.get("face_lock") and vision.face_enrolled() and not getattr(self, "_unlocked", False):
            bus.emit("lock", on=True, pin=_has_pin())
        cur = holo.current()
        if cur:
            bus.emit("holo_model", model=cur)
            bus.emit("holo_close")
        return True

    # ---------------- Face ID
    def face_unlock(self):
        try:
            r = vision.verify_face()
        except Exception as e:
            return {"ok": False, "message": str(e)}
        if r.get("ok"):
            self._unlocked = True
            _UNLOCKED.set()
        return r

    def check_pin(self, pin):
        now = time.time()
        if now < _PIN["until"]:
            return {"ok": False, "message": f"Too many wrong PINs — wait {int(_PIN['until'] - now)} s"}
        ok = _pin_ok(str(pin).strip())
        if not ok:
            _PIN["fails"] += 1
            if _PIN["fails"] >= 5:
                _PIN.update(fails=0, until=now + 60)
            return {"ok": False, "message": "Wrong PIN"}
        _PIN["fails"] = 0
        if ok:
            self._unlocked = True
            _UNLOCKED.set()
        return {"ok": ok}

    def enroll_face(self):
        try:
            return vision.enroll_face()
        except Exception as e:
            return {"ok": False, "message": str(e)}

    # ---------------- camera / hands / hologram
    def set_camera(self, on):
        return vision.camera_vision(bool(on))

    def set_hand_mode(self, mode):
        from .core import run_tool
        if not mode:
            return run_tool("gesture_control", {"on": False})
        return run_tool("gesture_control", {"on": True, "mode": mode})

    def memory_list(self):
        return memory.list_all()

    def memory_delete(self, fid):
        memory.delete(fid)
        return {"ok": True}

    # ---------------- Hologram 2.0 bridge
    def holo_sync(self, data):
        """UI is the source of truth for the live model; keep current.json in step (working state, not a 'save')."""
        try:
            parts = [x for x in (data or {}).get("specs", []) if x.get("type") != "poly"]
            cur = holo.current() or {}
            cur.update(name=(data or {}).get("name") or cur.get("name", "model"), parts=parts)
            holo.CURRENT.write_text(json.dumps(cur, indent=1), encoding="utf-8")
        except Exception:
            log.exception("holo_sync")
        return {"ok": True}

    def holo_selected(self, i, spec):
        holo.SEL.update(i=i, spec=spec)
        return {"ok": True}

    def holo_save_ui(self, name, specs):
        return holo.save_specs(name, [x for x in (specs or []) if x.get("type") != "poly"])

    def holo_gallery(self):
        return holo.holo_gallery()

    def holo_open_saved(self, name):
        return holo.holo_gallery(name)

    def holo_export(self, fmt):
        return holo.holo_export(fmt)

    def holo_png(self, data_url):
        import base64
        d = holo._gallery_dir()
        d.mkdir(parents=True, exist_ok=True)
        p = d / time.strftime("hologram_%Y%m%d_%H%M%S.png")
        p.write_bytes(base64.b64decode(data_url.split(",", 1)[1]))
        return {"saved": str(p)}

    def holo_turntable(self, b64):
        """WebM from the canvas â†’ 1080x1920 MP4 (centered on the dark backdrop) for reels."""
        import base64
        import shutil
        import subprocess
        d = holo._gallery_dir()
        d.mkdir(parents=True, exist_ok=True)
        web = d / time.strftime("turntable_%Y%m%d_%H%M%S.webm")
        web.write_bytes(base64.b64decode(b64))
        ff = shutil.which("ffmpeg") or next((str(x) for x in Path(os.environ.get("LOCALAPPDATA", "")).glob(
            "Microsoft/WinGet/Packages/*FFmpeg*/*/bin/ffmpeg.exe")), None)
        if not ff:
            return {"saved": str(web), "note": "ffmpeg not found, kept the WebM"}
        mp4 = web.with_suffix(".mp4")
        subprocess.run([ff, "-y", "-loglevel", "error", "-i", str(web), "-vf",
                        "scale=1080:-2,pad=1080:1920:(ow-iw)/2:(oh-ih)/2:color=0x141b27,format=yuv420p",
                        "-c:v", "libx264", "-crf", "20", "-movflags", "+faststart", str(mp4)],
                       creationflags=0x08000000)
        if mp4.exists():
            web.unlink(missing_ok=True)
            return {"saved": str(mp4)}
        return {"saved": str(web)}

    def holo_strokes(self, strokes):
        vision.HANDS.strokes = [s for s in (strokes or []) if len(s) > 1]
        return {"ok": True}

    def holo_add_part(self, part):
        holo.add_part(part)
        return {"ok": True}

    def holo_remove_last(self):
        holo.remove_last()
        return {"ok": True}

    def holo_clear(self):
        vision.HANDS.clear_strokes()
        try:
            holo.CURRENT.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": True}

    def holo_sketch(self, hint=""):
        from .core import run_tool
        r = run_tool("holo_sketch_to_3d", {"hint": hint or ""})
        if "error" in r:
            bus.emit("holo_status", text=str(r["error"])[:140])
        return r

    def holo_design(self, text, modify=False):
        from .core import run_tool
        bus.emit("holo_status", text="Designing…")
        r = run_tool("holo_modify" if modify else "holo_model",
                     {"change": text} if modify else {"description": text})
        if "error" in r:
            bus.emit("holo_status", text="Couldn't design that: " + str(r["error"])[:120])
        return r

    def window(self, action):
        if action == "min":
            window.minimize()
        elif action == "max":
            window.restore() if getattr(self, "_max", False) else window.maximize()
            self._max = not getattr(self, "_max", False)
        elif action == "close":
            os._exit(0)

    def send_text(self, text):
        brain.send_text(text)

    def interrupt(self):
        brain.interrupt()

    def set_mic(self, on):
        brain.set_mic(bool(on))
        return {}

    def set_screen_share(self, on):
        return screen_share(bool(on))

    def set_gesture(self, on):
        from .core import run_tool
        return run_tool("gesture_control", {"on": bool(on), "mode": "mouse"})

    def face_scan(self):
        try:
            from .core import run_tool
            return run_tool("face_scan", {"mode": "auto"})
        except Exception as e:
            return {"ok": False, "message": str(e)}

    def speed_test(self):
        from .core import run_tool
        return run_tool("internet_speed", {})

    def get_settings(self):
        d = dict(CFG)
        d["pair_code"] = phone.STATE["code"]
        d["bot_username"] = phone.bot_username() if CFG.get("telegram_token") and not CFG.get("telegram_owner") else ""
        d["phone_paired"] = bool(CFG.get("telegram_owner"))
        d["autostart"] = _get_autostart()
        return d

    def save_settings(self, d):
        auto = d.pop("autostart", None)
        pin = str(d.pop("face_pin", "") or "").strip()
        if pin and pin != "••••":                     # keep only a salted hash of the unlock PIN
            d["face_pin_hash"], d["face_pin"] = _pin_hash(pin), ""
        old_key, old_voice = CFG.get("api_key"), CFG.get("voice")
        config.save(**d)
        if auto is not None:
            _set_autostart(bool(auto))
        if CFG["api_key"] != old_key or CFG["voice"] != old_voice:
            brain.fallback = None
            brain.restart()
        return {"ok": True}

    def media_items(self):
        from .tools import media
        return media.items(60)

    def media_thumb(self, mid):
        from .tools import media
        return media.thumb_data_url(mid)

    def media_act(self, mid, action):
        from .tools import media
        try:
            return media.act(mid, action)
        except Exception as e:
            return {"error": str(e)[:200]}

    def open_link(self, url):
        webbrowser.open(url)


_PIN = {"fails": 0, "until": 0.0}


def _pin_hash(pin, salt=None):
    import hashlib
    import secrets as _s
    salt = salt or _s.token_hex(8)
    return salt + "$" + hashlib.pbkdf2_hmac("sha256", pin.encode(), salt.encode(), 120_000).hex()


def _pin_ok(pin):
    import hmac
    h = CFG.get("face_pin_hash") or ""
    if h and "$" in h:
        return hmac.compare_digest(_pin_hash(pin, h.split("$")[0]), h)
    return bool(CFG.get("face_pin")) and hmac.compare_digest(pin, str(CFG.get("face_pin")))


def _has_pin():
    return bool(CFG.get("face_pin_hash") or CFG.get("face_pin"))


def _single_instance():
    ctypes.windll.kernel32.CreateMutexW(None, False, "OCEAN_SINGLE_INSTANCE")
    if ctypes.windll.kernel32.GetLastError() == 183:
        hwnd = ctypes.windll.user32.FindWindowW(None, "OCEAN")
        if hwnd:
            ctypes.windll.user32.ShowWindow(hwnd, 9)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
        sys.exit(0)


def main():
    if "--browser-host" in sys.argv:              # OCEAN Browser side panel = its own process
        from . import browser_host
        i = sys.argv.index("--browser-host")
        return browser_host.main(sys.argv[i + 1] if len(sys.argv) > i + 1 else "about:blank")
    from . import showfront
    showfront.install()                     # everything OCEAN opens comes up front + maximized
    global window
    _single_instance()
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Ocean.AI.Assistant")
    except Exception:
        pass
    bus.subscribe(_on_event)
    try:   # logical (DIP) work-area size without touching pywebview before start()
        u = ctypes.windll.user32
        scale = u.GetDpiForSystem() / 96.0
        rc = wintypes.RECT()
        u.SystemParametersInfoW(0x30, 0, ctypes.byref(rc), 0)      # SPI_GETWORKAREA
        sw, sh = int((rc.right - rc.left) / scale), int((rc.bottom - rc.top) / scale)
    except Exception:
        sw, sh = 1536, 864
    w, h = min(1440, int(sw * 0.92)), min(860, int(sh * 0.88))
    window = webview.create_window(
        "OCEAN", url=str(resource_dir() / "ui" / "index.html"), js_api=API(),
        width=w, height=h, x=(sw - w) // 2, y=max(0, (sh - h) // 2 - 10),
        min_size=(960, 600), frameless=True, easy_drag=False,
        background_color="#03070d")

    def boot():
        _ui_ready.wait(15)
        _ui_ready.set()
        bg(_stats_loop)
        bg(_hotkey_loop)
        files.INDEX.start()
        memory.start()
        bg(holo.warm)
        # Face ID: OCEAN stays completely silent (no Gemini connection, no greeting, no mic) until unlocked.
        if CFG.get("face_lock") and vision.face_enrolled() and not os.environ.get("OCEAN_DEMO"):
            bus.emit("link", ok=False, warn=True, text="Locked")
            _UNLOCKED.wait()
            time.sleep(2.2)                          # let the unlock animation finish first
        brain.start()
        daily.start()
        security.start()                           # defensive watch: Defender/firewall/new ports/startup
        if not os.environ.get("OCEAN_DEMO"):
            phone.start()                          # no Telegram messages during a demo recording
            from .tools import remote as _remote
            bg(_remote.start_service)               # OCEAN phone app (LAN, paired devices only)
        if CFG.get("morning_briefing", True) and CFG.get("last_briefing") != time.strftime("%Y-%m-%d")                 and 5 <= time.localtime().tm_hour < 12 and not os.environ.get("OCEAN_DEMO"):
            def brief():
                for _ in range(60):
                    if brain.session:
                        break
                    time.sleep(0.5)
                time.sleep(4)
                config.save(last_briefing=time.strftime("%Y-%m-%d"))
                brain.system_say("(System: it's the first time today the user opened you in the morning. Call "
                                 "morning_briefing and give a warm, short spoken briefing.)")
            bg(brief)
        if os.environ.get("OCEAN_DEMO"):
            from . import demo
            demo.start(window, brain)
        elif CFG.get("mic_on_start", True) and CFG.get("api_key"):
            brain.set_mic(True)

    brain.extra_frames = lambda: vision.CAM.jpeg(640, 65) if vision.CAMV.on else None
    # lighter WebView2: one renderer, small JS heap, no background services OCEAN doesn't need
    os.environ.setdefault("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", " ".join([
        "--renderer-process-limit=1", "--js-flags=--max-old-space-size=96", "--disable-background-networking",
        "--disable-extensions", "--disable-component-update", "--disable-sync", "--no-first-run",
        "--disable-features=Translate,OptimizationHints,MediaRouter,SpareRendererForSitePerProcess,"
        "msSmartScreenProtection,msEdgeShoppingAssistant,AutofillServerCommunication",
        "--disk-cache-size=8000000"]))
    bg(_pump)
    bg(boot)
    webview.start(gui="edgechromium", debug=bool(os.environ.get("OCEAN_DEBUG")),
                  storage_path=str(config.DATA_DIR / "webview"))


if __name__ == "__main__":
    main()
