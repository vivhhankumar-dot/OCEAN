"""Scripted showcase run used to record OCEAN's promo reel (only active with OCEAN_DEMO=1).
It types commands exactly like the user would, drives the hologram tools, and logs scene timestamps so the
editor knows where every moment is. Personal data stays out: no camera, no mic, no file/Wi-Fi/email commands."""
import json
import os
import threading
import time
import wave
from pathlib import Path

from .config import DATA_DIR
from .core import bus, log
from .audio import Speaker, OUT_RATE

OUT = DATA_DIR / "demo"
OUT.mkdir(exist_ok=True)
MARK = []
_turn = threading.Event()
_link = threading.Event()


_spoke = threading.Event()


_holo = threading.Event()


_act = threading.Event()                            # OCEAN reacted (spoke, wrote text or called a tool)


TOOLS = []


def _on(kind, d):
    if kind == "tool":
        TOOLS.append(str(d.get("name") or d.get("tool") or d))
    if kind in ("tool", "ai_text") or (kind == "state" and d.get("state") == "speaking"):
        _act.set()
    if kind == "holo_done":
        _holo.set()
    if kind == "state" and d.get("state") == "speaking":
        _spoke.set()
    if kind == "turn_end" and _spoke.is_set():
        _turn.set()
    if kind == "link" and d.get("ok") and "Live" in str(d.get("text", "")):
        _link.set()


def mark(name, **extra):
    MARK.append({"t": time.time(), "scene": name, **extra})
    (OUT / "markers.json").write_text(json.dumps(MARK, indent=1), encoding="utf-8")
    log.info("DEMO scene %s", name)


HAND_JS = r"""
window.__hand = (cx, cy, pinch) => { const pts = [[cx, cy + .13]];
  [[-.07,-.04],[-.035,-.13],[0,-.15],[.03,-.13],[.06,-.1]].forEach((f, fi) => { for (let j = 1; j <= 4; j++) {
    const k = (pinch && (fi === 0 || fi === 1)) ? j / 4 * .55 : j / 4; pts.push([cx + f[0] * k * 1.2, cy + .13 + f[1] * k * 1.5]); } });
  return pts; };
window.__btn = t => { const st = document.querySelector('#holo-stage').getBoundingClientRect(),
  r = document.querySelector(`[data-tool=${t}]`).getBoundingClientRect();
  return [(r.left + r.width / 2 - st.left) / st.width, (r.top + r.height / 2 - st.top) / st.height]; };
"""


def _close_youtube():
    """Pause (if still playing) and close the YouTube tab so it doesn't keep loading the laptop."""
    import ctypes
    from . import showfront
    from .tools.uia import force_front
    try:
        import pyautogui
        for h in showfront._windows():
            if "youtube" in showfront._title(h).lower() and showfront._exe(h) in showfront.BROWSERS:
                force_front(h)
                time.sleep(0.4)
                from . import duck
                if duck.media_playing():
                    pyautogui.press("k")
                    time.sleep(0.3)
                pyautogui.hotkey("ctrl", "w")
                mark("youtube_closed")
                break
    except Exception as e:
        log.warning("demo close youtube: %s", e)


def run(window, brain):
    def js(code):                                   # one JS error must never stop the whole recording
        try:
            return window.evaluate_js(code)
        except Exception as e:
            log.warning("demo js failed: %s", str(e)[:200])
    say = brain.send_text

    def ask(text, scene, wait=25, extra=0.0):
        _turn.wait(15)                                  # let any earlier reply finish first
        time.sleep(0.8)
        mark(scene, text=text)
        _turn.clear()
        _spoke.clear()
        js(f"OCEAN.on('user_text', {{text: {json.dumps(text)}, stream: false, final: true}})")
        for method in ("realtime", "content", "realtime"):   # Live sometimes ignores a typed turn: resend
            _act.clear()
            say(text, method)
            if _act.wait(14):
                break
            log.warning("demo: no reaction to %r via %s, resending", text[:40], method)
            mark(scene + "_retry")
        _turn.wait(wait)                                # only a turn_end AFTER she spoke counts
        _turn.set() if not _turn.is_set() else None
        time.sleep(1.5 + extra)

    def hands(c):                                  # c: list of (id, x, y, pinch, label)
        items = ",".join("{id:%s,x:%.4f,y:%.4f,pinch:%s,g:%s,pts:__hand(%.4f,%.4f,%s)}" % (
            json.dumps(i), x, y, str(p).lower(), json.dumps(g), x, y, str(p).lower()) for i, x, y, p, g in c)
        js("OCEAN.on('holo_hands', {cursors: [%s]})" % items)

    def glide(a, b, steps, pinch, label, tid="h1", draw=False):
        for k in range(steps + 1):
            x = a[0] + (b[0] - a[0]) * k / steps
            y = a[1] + (b[1] - a[1]) * k / steps
            hands([(tid, x, y, pinch, label)])
            if draw:
                js(f"OCEAN.on('holo_draw', {{id:'{tid}', action:'{'start' if k == 0 else 'point'}', x:{x}, y:{y}}})")
            time.sleep(0.05)
        if draw:
            js(f"OCEAN.on('holo_draw', {{id:'{tid}', action:'end'}})")

    def tap_tool(tool, frm):
        pos = js(f"__btn('{tool}')")
        glide(frm, pos, 12, False, "READY")
        hands([("h1", pos[0], pos[1], True, "PINCH")])
        js(f"OCEAN.on('holo_draw', {{id:'h1', action:'start', x:{pos[0]}, y:{pos[1]}}}); OCEAN.on('holo_draw', {{id:'h1', action:'end'}})")
        time.sleep(0.35)
        return pos

    js(HAND_JS)
    _link.wait(40)
    _spoke.wait(15)                                 # greeting starts...
    _turn.wait(20)                                  # ...and ends
    time.sleep(1.5)
    mark("boot")
    if os.environ.get("OCEAN_DEMO") == "reel3":    # OCEAN promo reel: music, live data, PPT chart, website, hologram
        def front():                                # OCEAN's own window back on top of the browser / PowerPoint
            try:                                    # Win32 only — pywebview's maximize() from this thread freezes the UI
                import ctypes
                from .tools.uia import force_front
                h = ctypes.windll.user32.FindWindowW(None, "OCEAN")
                if h:
                    ctypes.windll.user32.ShowWindow(h, 3)
                    force_front(h)
            except Exception as e:
                log.warning("demo front: %s", e)
            mark("ocean_front")
        from .tools.docs import LAST
        front()
        time.sleep(2)
        # no-copyright track (NCS) so the YouTube upload is safe
        ask("YouTube pe NCS ka Cartoon On and On song chalao", "song", wait=40, extra=6)
        n = len(TOOLS)
        ask("Gaana pause karo", "song_pause", wait=20, extra=1)
        if not any("media" in t for t in TOOLS[n:]):     # OCEAN didn't pause → ask once more
            log.warning("demo: pause not done, asking again")
            ask("Song abhi bhi chal raha hai, YouTube pe gaana pause karo", "song_pause2", wait=20, extra=1)
        _close_youtube()
        front()
        ask("Abhi India mein is hafte AI ke top 5 YouTube videos kaun se hain? Jaldi batao", "ytdata", wait=60, extra=1)
        n0 = len(LAST)
        ask("Smartphone brands ke India market share par pie chart wali 4 slide ki PPT banao", "ppt", wait=120)
        t0 = time.time()
        while len(LAST) <= n0 and time.time() - t0 < 120:
            time.sleep(1)
        if len(LAST) > n0:
            mark("ppt_open", file=str(LAST[-1]))  # OCEAN opens it herself (recent._show_result)
            time.sleep(11)
        front()
        n0 = len(LAST)
        ask("Ek glassmorphism style, animated, premium coffee shop ki website banao, naam Brew Ocean", "website",
            wait=30)
        t0 = time.time()
        while len(LAST) <= n0 and time.time() - t0 < 420:   # Website Studio runs in the background
            time.sleep(1)
        mark("website_shown")
        time.sleep(4)
        js("window.scrollTo(0,0)")
        try:                                        # scroll the new site slowly in the browser for the reel
            import pyautogui
            sw, sh = pyautogui.size()
            pyautogui.moveTo(sw // 2, sh // 2)
            for _ in range(14):
                pyautogui.scroll(-350)
                time.sleep(0.45)
        except Exception as e:
            log.warning("demo scroll: %s", e)
        time.sleep(1)
        mark("website_scrolled")
        front()
        time.sleep(4)
        _holo.clear()
        ask("Iron Man suit ka ek detailed hologram banao", "holo_build", wait=70, extra=0)
        _holo.wait(60)
        js("(() => { if (!document.querySelector('#holo').classList.contains('full')) document.querySelector('#hx-full').click(); })()")
        time.sleep(0.6)
        mark("holo_ready")
        js("OCEAN.on('gesture', {on:true, mode:'holo'})")
        for k in range(60):
            hands([("h1", .35 + .3 * k / 60, .5, False, "ROTATE")])
            js("OCEAN.on('holo_ctrl', {yaw: 0.07})")
            time.sleep(0.05)
        for k in range(30):
            d = .12 + .2 * k / 30
            hands([("L", .5 - d, .55, False, "ZOOM ⇔"), ("R", .5 + d, .55, False, "ZOOM ⇔")])
            js("OCEAN.on('holo_ctrl', {zoom: 0.018})")
            time.sleep(0.05)
        js("OCEAN.on('holo_hands', {cursors: []}); OCEAN.on('gesture', {on:false})")
        time.sleep(2)
        js("(() => { if (document.querySelector('#holo').classList.contains('full')) document.querySelector('#hx-full').click(); })()")
        js("document.querySelector('#holo-close').click()")
        time.sleep(1)
        mark("goodbye")
        ask("Thank you OCEAN, ab shutdown ho jao, baaki apps khule rehne do", "shutdown", wait=20)
        mark("end")
        return
    if os.environ.get("OCEAN_DEMO") == "reel2":    # 1-minute reel: hologram, gestures, study, Coding Mode
        _holo.clear()
        ask("Floodlights, seats aur pitch ke saath ek detailed cricket stadium ka hologram banao", "holo_build",
            wait=70, extra=0)
        _holo.wait(60)
        js("(() => { if (!document.querySelector('#holo').classList.contains('full')) document.querySelector('#hx-full').click(); })()")                         # big, fullscreen hologram for the reel
        time.sleep(0.6)
        for _ in range(20):                         # smooth push-in
            js("OCEAN.on('holo_ctrl', {zoom: 0.03})")
            time.sleep(0.05)
        mark("holo_ready")
        time.sleep(5)
        mark("gesture_rotate")
        js("OCEAN.on('gesture', {on:true, mode:'holo'})")
        for k in range(50):
            hands([("h1", .35 + .3 * k / 50, .5, False, "ROTATE")])
            js("OCEAN.on('holo_ctrl', {yaw: 0.07})")
            time.sleep(0.05)
        mark("gesture_zoom")
        for k in range(30):
            d = .12 + .2 * k / 30
            hands([("L", .5 - d, .55, False, "ZOOM ⇔"), ("R", .5 + d, .55, False, "ZOOM ⇔")])
            js("OCEAN.on('holo_ctrl', {zoom: 0.018})")
            time.sleep(0.05)
        js("OCEAN.on('holo_hands', {cursors: []}); OCEAN.on('gesture', {on:false})")
        time.sleep(2)
        js("(() => { if (document.querySelector('#holo').classList.contains('full')) document.querySelector('#hx-full').click(); })()")
        js("document.querySelector('#holo-close').click()")
        time.sleep(1)
        ask("Newton ka third law ek simple example ke saath do line mein samjhao", "study", wait=30)
        ask("Coding mode on karo aur mere liye ek neon digital clock website bana do", "code_start", wait=30, extra=1)
        from .tools import coder
        t0 = time.time()
        while time.time() - t0 < 300 and (coder.JOB["running"] or not coder.JOB["task"]):
            time.sleep(1)
        mark("code_done")
        time.sleep(12)                              # OCEAN announces it's done
        ask("Website khol ke dikhao", "code_open", wait=20, extra=5)
        mark("goodbye")
        ask("Thank you OCEAN, ab shutdown ho jao", "shutdown", wait=20)
        mark("end")
        return
    ask("Internet speed check karo", "speed", wait=25)
    ask("Laptop ka health report do, short mein", "status", wait=25)
    ask("Ek cricket bat aur ball ka hologram banao", "holo_build", wait=30, extra=2)
    ask("Bat ka handle lamba karo aur teen stumps add karo", "holo_modify", wait=30, extra=2)
    # ---- gesture building (two-hand style controls in the hologram)
    mark("gesture_build")
    js("OCEAN.on('gesture', {on:true, mode:'holo'})")
    p = tap_tool("cube", (.5, .6))
    glide(p, (.72, .72), 10, False, "READY")
    glide((.72, .72), (.80, .72), 14, True, "DRAW", draw=True)
    p = tap_tool("sphere", (.8, .72))
    glide(p, (.76, .45), 10, False, "READY")
    glide((.76, .45), (.80, .45), 10, True, "DRAW", draw=True)
    p = tap_tool("cyl", (.8, .45))
    glide(p, (.28, .78), 10, False, "READY")
    glide((.28, .78), (.28, .62), 12, True, "DRAW", draw=True)
    mark("gesture_rotate")
    for k in range(40):                              # open hand rotates the model
        x = .35 + .3 * k / 40
        hands([("h1", x, .5, False, "ROTATE")])
        js(f"OCEAN.on('holo_ctrl', {{yaw: 0.07}})")
        time.sleep(0.05)
    mark("gesture_zoom")
    for k in range(30):                              # two open hands spread → zoom
        d = .12 + .2 * k / 30
        hands([("L", .5 - d, .55, False, "ZOOM ⇔"), ("R", .5 + d, .55, False, "ZOOM ⇔")])
        js("OCEAN.on('holo_ctrl', {zoom: 0.018})")
        time.sleep(0.05)
    js("OCEAN.on('holo_hands', {cursors: []}); OCEAN.on('gesture', {on:false})")
    time.sleep(2.5)
    js("document.querySelector('#holo-close').click()")
    time.sleep(1)
    ask("Space exploration par 3 viral hooks likho", "hooks", wait=45, extra=2)
    ask("Ohm's law ko class 10 ke liye do line mein samjhao", "study", wait=25)
    ask("Calculator kholo", "open_app", wait=20, extra=1.5)
    ask("Calculator band karo", "close_app", wait=20)
    mark("goodbye")
    ask("Thank you OCEAN, ab shutdown ho jao", "shutdown", wait=20)
    mark("end")


def start(window, brain):
    bus.subscribe(_on)
    f = open(OUT / "ocean_voice.pcm", "wb")          # raw 24 kHz mono s16 — survives a hard exit

    class _Rec:
        @staticmethod
        def writeframes(b):
            f.write(b)
            f.flush()
    Speaker.REC = _Rec
    from . import memory
    memory.LEARNER.learn_soon = lambda: None          # don't learn "facts" from a scripted demo
    brain.speaker.start()                            # keep one continuous, time-aligned audio track
    (OUT / "audio_start.txt").write_text(str(time.time()))
    threading.Thread(target=_safe_run, args=(window, brain), daemon=True).start()


def _safe_run(window, brain):
    try:
        run(window, brain)
    except Exception:
        log.exception("demo failed")
        mark("error")
