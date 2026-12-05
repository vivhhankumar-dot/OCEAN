"""On-device camera (free, MediaPipe): live feed, Tony-Stark hand control (mouse / air-draw / hologram),
face scan + Face ID lock. One shared camera thread; everything runs locally."""
import base64
import math
import threading
import time
import urllib.request

import numpy as np

from .config import DATA_DIR, CFG, resource_dir
from .core import bus, log, tool

MODELS = {
    "hand": "https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
    "face": "https://storage.googleapis.com/mediapipe-models/face_landmarker/face_landmarker/float16/latest/face_landmarker.task",
}
FACE_DIR = DATA_DIR / "face"
SIG_PATH = FACE_DIR / "owner_sigs.npy"
IMG_PATH = FACE_DIR / "owner.jpg"


def model_path(kind):
    for p in (resource_dir() / "assets" / f"{kind}_landmarker.task", DATA_DIR / "mp" / f"{kind}_landmarker.task"):
        if p.exists():
            return str(p)
    dst = DATA_DIR / "mp" / f"{kind}_landmarker.task"
    bus.emit("toast", text=f"Downloading {kind} tracking model (one time)…")
    urllib.request.urlretrieve(MODELS[kind], dst)
    return str(dst)


# ------------------------------------------------------------------ filters
class OneEuro:
    """Low lag when moving fast, rock-steady when still (standard for hand cursors)."""

    def __init__(self, min_cutoff=1.2, beta=0.02, d_cutoff=1.0):
        self.mc, self.beta, self.dc = min_cutoff, beta, d_cutoff
        self.x = self.dx = None
        self.t = None

    @staticmethod
    def _a(cutoff, dt):
        r = 2 * math.pi * cutoff * dt
        return r / (r + 1)

    def __call__(self, x, t):
        if self.x is None:
            self.x, self.dx, self.t = x, 0.0, t
            return x
        dt = max(1e-3, t - self.t)
        self.t = t
        dx = (x - self.x) / dt
        self.dx += self._a(self.dc, dt) * (dx - self.dx)
        cutoff = self.mc + self.beta * abs(self.dx)
        self.x += self._a(cutoff, dt) * (x - self.x)
        return self.x


def _d3(a, b):
    return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + (a.z - b.z) ** 2)


def _extended(h, tip, pip):
    """Finger is straight if its tip is clearly farther from the wrist than its middle joint (any hand angle)."""
    return _d3(h[0], h[tip]) > _d3(h[0], h[pip]) * 1.12


# ------------------------------------------------------------------ camera service
class Camera:
    """Single owner of the webcam. Features subscribe; the camera stays open while anyone needs it and lingers
    6 s after the last user (so face-scan → gestures → camera don't keep re-opening a slow webcam)."""

    LINGER = 6.0

    def __init__(self):
        self.users: set[str] = set()
        self.lock = threading.Lock()
        self.frame = None          # latest BGR frame (mirrored)
        self.frame_id = 0
        self.th = None
        self.running = False
        self.error = None
        self.idle_since = 0.0

    def acquire(self, who, wait=8.0):
        with self.lock:
            self.users.add(who)
            self.idle_since = 0.0
            if not (self.th and self.th.is_alive()):
                self.running = True
                self.error = None
                self.frame = None
                self.th = threading.Thread(target=self._run, daemon=True, name="camera")
                self.th.start()
            self.running = True
        bus.emit("camera", on=True)
        end = time.time() + wait                       # many laptop webcams need 3-6 s for the first frame
        while time.time() < end and self.frame is None and not self.error:
            time.sleep(0.05)
        if self.error:
            self.release(who)
            raise RuntimeError(self.error)
        if self.frame is None:
            self.release(who)
            raise RuntimeError("Camera opened but sent no picture — close other camera apps and try again")

    def release(self, who):
        with self.lock:
            self.users.discard(who)
            if not self.users:
                self.idle_since = time.time()          # the camera thread closes it after LINGER seconds

    def _open(self):
        import cv2
        for backend in (cv2.CAP_DSHOW, cv2.CAP_MSMF, cv2.CAP_ANY):
            cap = cv2.VideoCapture(0, backend)
            if cap.isOpened():
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
                cap.set(cv2.CAP_PROP_FPS, 30)
                cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
                t0 = time.time()
                while time.time() - t0 < 4:            # make sure this backend really delivers frames
                    ok, _ = cap.read()
                    if ok:
                        return cap
                cap.release()
        return None

    def _run(self):
        import cv2
        cap = self._open()
        if cap is None:
            self.error = "No camera found or another app is using it"
            self.running = False
            bus.emit("camera", on=False)
            return
        last_ui, fails = 0, 0
        while True:
            with self.lock:
                if not self.users and self.idle_since and time.time() - self.idle_since > self.LINGER:
                    self.running = False
                    break
            ok, f = cap.read()
            if not ok:
                fails += 1
                if fails > 150:                        # ~3 s of no frames → reopen the device
                    cap.release()
                    cap = self._open()
                    fails = 0
                    if cap is None:
                        self.error = "Camera stopped responding"
                        break
                time.sleep(0.02)
                continue
            fails = 0
            fh, fw = f.shape[:2]
            if fw / fh > 1.4:                          # HD 16:9 -> centre 4:3 crop: Face ID was enrolled on 4:3 frames
                cw = int(fh * 4 / 3)
                f = f[:, (fw - cw) // 2:(fw - cw) // 2 + cw]
            f = cv2.flip(f, 1)
            self.frame = f
            self.frame_id += 1
            now = time.time()
            if self.users and now - last_ui > 0.1:     # ~10 fps preview to the HUD (only while someone uses it)
                last_ui = now
                small = cv2.resize(f, (320, 240))
                ok2, jpg = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 60])
                if ok2:
                    bus.emit("cam_frame", src="data:image/jpeg;base64," + base64.b64encode(jpg).decode())
        if cap is not None:
            cap.release()
        self.frame = None
        bus.emit("camera", on=False)

    def jpeg(self, width=640, quality=70):
        import cv2
        f = self.frame
        if f is None:
            return None
        h = int(f.shape[0] * width / f.shape[1])
        ok, jpg = cv2.imencode(".jpg", cv2.resize(f, (width, h)), [cv2.IMWRITE_JPEG_QUALITY, quality])
        return jpg.tobytes() if ok else None


CAM = Camera()


# ------------------------------------------------------------------ hand control
class Hands:
    """One hand-tracker, ONE mode at a time:
       mouse = control the Windows cursor;  holo = two-hand hologram control (never touches the mouse).
    Switching modes releases any held mouse button and resets every gesture state, so the two can't mix."""

    def __init__(self):
        self.on = False
        self.mode = "mouse"
        self.th = None
        self._reset = True
        self.strokes = []            # finished air-drawing strokes (normalised x,y) — used for sketch → 3D
        self.cur = {}

    # ---------------- control
    def start(self, mode=None):
        if mode and mode != self.mode:
            self.mode = mode
            self._reset = True
        bus.emit("hand_mode", mode=self.mode)
        if self.on:
            bus.emit("gesture", on=True, mode=self.mode)
            return {"ok": True, "mode": self.mode}
        try:
            CAM.acquire("hands")
        except Exception as e:
            return {"ok": False, "error": str(e)}
        self.on = True
        self._reset = True
        self.th = threading.Thread(target=self._run, daemon=True, name="hands")
        self.th.start()
        bus.emit("gesture", on=True, mode=self.mode)
        return {"ok": True, "mode": self.mode}

    def stop(self):
        was = self.on
        self.on = False
        if was:
            CAM.release("hands")
        bus.emit("gesture", on=False)
        return {"ok": True}

    def clear_strokes(self):
        self.strokes, self.cur = [], {}

    # ---------------- main loop
    def _run(self):
        import cv2
        import ctypes
        import mediapipe as mp
        from mediapipe.tasks.python import vision, BaseOptions
        from .tools.computer import move, mouse, click, wheel
        u = ctypes.windll.user32
        sw, sh = u.GetSystemMetrics(0), u.GetSystemMetrics(1)
        try:
            lm = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
                base_options=BaseOptions(model_asset_path=model_path("hand")),
                running_mode=vision.RunningMode.VIDEO, num_hands=2,
                min_hand_detection_confidence=0.55, min_hand_presence_confidence=0.5,
                min_tracking_confidence=0.5))
        except Exception as e:
            log.exception("hand model")
            bus.emit("toast", text=f"Hand tracking failed: {e}")
            self.stop()
            return
        st = hst = None
        fx = fy = None
        last_id, last_ui, mode_seen, errors = -1, 0.0, None, 0
        while self.on:
            if self._reset or mode_seen != self.mode:
                if st and st.get("down"):
                    mouse("left", False)                 # never leave the mouse button held
                st = {"pinch": False, "n": 0, "pinch_t": 0.0, "down": False, "drag": False, "last_click": 0.0,
                      "rp": False, "scroll_y": None, "last_xy": None}
                hst = {"tracks": {}, "next": 0, "zoom": None}
                fx, fy = OneEuro(1.0, 0.025), OneEuro(1.0, 0.025)
                for k in list(self.cur):
                    bus.emit("holo_draw", id=k, action="end")
                self.cur = {}
                self._reset, mode_seen = False, self.mode
                bus.emit("toast", text="Hand MOUSE on · point = move · pinch = click · hold pinch = drag · fist = pause"
                         if self.mode == "mouse" else "Presentation mode · flick right = next · flick left = back · hold palm = play/pause"
                         if self.mode == "present" else
                         "HOLO hands on · pinch = draw (both hands) · open hand = rotate · 2 open hands = zoom · fist 1 s = clear")
            f = CAM.frame
            if f is None or CAM.frame_id == last_id:
                time.sleep(0.004)
                continue
            last_id = CAM.frame_id
            now = time.time()
            try:
                res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                                   data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), int(now * 1000))
                hands = res.hand_landmarks or []
                if self.mode == "present":
                    gesture = self._present(hands, now, hst)
                elif self.mode != "mouse":
                    gesture = self._holo(hands, now, hst)
                else:
                    gesture = self._mouse(hands, now, st, fx, fy, sw, sh, move, mouse, click, wheel)
                errors = 0
            except Exception:
                errors += 1
                log.exception("hand frame")              # a bad frame must never freeze tracking
                if errors > 30:
                    bus.emit("toast", text="Hand tracking hit repeated errors — restart it")
                    break
                continue
            if now - last_ui > 0.066:
                last_ui = now
                bus.emit("vision", hands=[[[p.x, p.y] for p in hh] for hh in hands], gesture=gesture,
                         mode=self.mode.upper())
        if st and st.get("down"):
            mouse("left", False)
        for k in list(self.cur):
            bus.emit("holo_draw", id=k, action="end")
        lm.close()

    # ---------------- MOUSE mode
    def _mouse(self, hands, now, st, fx, fy, sw, sh, move, mouse, click, wheel):
        if not hands:
            if st["down"]:
                mouse("left", False)
            st.update(pinch=False, down=False, drag=False, scroll_y=None, n=0)
            return "no hand"
        h = hands[0]
        palm = (_d3(h[0], h[9]) + _d3(h[5], h[17])) / 2 + 1e-6
        pinch = _d3(h[4], h[8]) / palm
        mpinch = _d3(h[4], h[12]) / palm
        ext = [_extended(h, t, p) for t, p in ((8, 6), (12, 10), (16, 14), (20, 18))]
        k = float(CFG.get("pinch_k", 1.0))
        want = pinch < 0.32 * k if not st["pinch"] else pinch < 0.48 * k
        changed = False
        if want != st["pinch"]:
            st["n"] += 1
            if st["n"] >= 2:
                st["pinch"], st["n"], changed = want, 0, True
        else:
            st["n"] = 0
        if sum(ext) == 0 and pinch > 0.5:
            if st["down"]:
                mouse("left", False)
                st["down"] = st["drag"] = False
            return "fist · paused"
        if ext[0] and ext[1] and not ext[2] and not ext[3] and not st["pinch"]:
            y = h[9].y
            if st["scroll_y"] is None:
                st["scroll_y"] = y
            elif abs(y - st["scroll_y"]) > 0.015:
                wheel(int((st["scroll_y"] - y) * 3500))
                st["scroll_y"] = y
            return "scroll"
        st["scroll_y"] = None
        px = h[5].x * 0.7 + h[0].x * 0.3
        py = h[5].y * 0.7 + h[0].y * 0.3
        tx = float(np.clip((px - 0.2) / 0.6, 0, 1)) * sw
        ty = float(np.clip((py - 0.15) / 0.55, 0, 1)) * sh
        sx, sy = fx(tx, now), fy(ty, now)
        # click-lock: the cursor freezes while fingers close for a pinch (the hand shifts when pinching, which used
        # to drag the cursor off the target); a quick pinch = ONE click there, holding it 0.35 s = drag.
        closing = pinch < 0.55 * k
        if st.get("last_xy") is None:
            st["last_xy"] = (sx, sy)
        lx, ly = st["last_xy"]
        if st["drag"] or (not closing and not st["pinch"]):
            if abs(sx - lx) + abs(sy - ly) > 2.5:              # ignore tiny shakes
                move(sx, sy)
                st["last_xy"] = (sx, sy)
        g = "pointer" if not closing else "aim"
        if changed and st["pinch"]:
            st["pinch_t"] = now                                 # pinch started: wait to see click vs drag
        if st["pinch"] and not st["drag"] and now - st["pinch_t"] > 0.35:
            mouse("left", True)                                 # held -> drag from the frozen spot
            st["down"] = st["drag"] = True
        if changed and not st["pinch"]:
            if st["drag"]:
                mouse("left", False)
            else:
                click()                                         # quick pinch -> exactly one click
                g = "click"
            st["down"] = st["drag"] = False
        if st["pinch"]:
            g = "drag" if st["drag"] else "pinch"
        if not st["rp"] and mpinch < 0.3 and pinch > 0.5:
            st["rp"] = True
            click(button="right")
            g = "right click"
        elif st["rp"] and mpinch > 0.5:
            st["rp"] = False
        return g

    # ---------------- HOLO mode (two hands, no mouse)
    def _holo(self, hands, now, hst):
        tracks = hst["tracks"]
        # 1) match detected hands to existing tracks by wrist/palm position (left/right labels flip too often)
        dets = [(h, ((h[0].x + h[9].x) / 2, (h[0].y + h[9].y) / 2)) for h in hands]
        assigned, used = {}, set()
        for key, tr in sorted(tracks.items(), key=lambda kv: kv[1]["seen"], reverse=True):
            best, bd = None, 0.25
            for i, (_, c) in enumerate(dets):
                if i in used:
                    continue
                d = math.hypot(c[0] - tr["c"][0], c[1] - tr["c"][1])
                if d < bd:
                    best, bd = i, d
            if best is not None:
                assigned[best] = key
                used.add(best)
        for i in range(len(dets)):
            if i not in assigned:
                key = f"h{hst['next']}"
                hst["next"] += 1
                tracks[key] = {"pinch": False, "n": 0, "draw": False, "prev": None, "fist_t": 0.0, "lost": 0.0,
                               "fx": OneEuro(1.6, 0.25), "fy": OneEuro(1.6, 0.25), "c": dets[i][1], "seen": now}
                assigned[i] = key

        def m(v):                                       # centre 70 % of the camera = whole canvas
            return min(1.0, max(0.0, (v - 0.15) / 0.7))

        cursors, fists, palms, gestures = [], [], [], []
        live = set(assigned.values())
        for i, (h, c) in enumerate(dets):
            key = assigned[i]
            s = tracks[key]
            s["c"], s["seen"], s["lost"] = c, now, 0.0
            palm = (_d3(h[0], h[9]) + _d3(h[5], h[17])) / 2 + 1e-6
            pinch = _d3(h[4], h[8]) / palm
            ext = [_extended(h, t, p) for t, p in ((8, 6), (12, 10), (16, 14), (20, 18))]
            k = float(CFG.get("pinch_k", 1.0))
            # a FIST is: all four fingers folded AND the index tip curled back near its knuckle.
            # (In a fist the thumb also sits near the index, so a fist must never count as a pinch.)
            fist_pose = sum(ext) == 0 and _d3(h[8], h[5]) / palm < 0.62
            want = (not fist_pose) and (pinch < 0.33 * k if not s["pinch"] else pinch < 0.52 * k)
            if want != s["pinch"]:
                s["n"] += 1
                if s["n"] >= 2:
                    s["pinch"], s["n"] = want, 0
            else:
                s["n"] = 0
            x = s["fx"](m((h[4].x + h[8].x) / 2), now)
            y = s["fy"](m((h[4].y + h[8].y) / 2), now)
            side = "L" if c[0] < 0.5 else "R"
            cur = {"id": key, "side": side, "x": x, "y": y, "pinch": s["pinch"], "pts": [[m(q.x), m(q.y)] for q in h]}
            cursors.append(cur)
            if s["pinch"]:
                if not s["draw"]:
                    self.cur[key] = [[x, y]]
                    bus.emit("holo_draw", id=key, action="start", x=x, y=y)
                else:
                    self.cur.setdefault(key, []).append([x, y])
                    bus.emit("holo_draw", id=key, action="point", x=x, y=y)
                s["draw"], s["prev"], s["fist_t"] = True, None, 0.0
                cur["g"] = "DRAW"
                gestures.append("draw")
                continue
            if s["draw"]:
                self._end_stroke(key)
                s["draw"] = False
            # ---- clear, distinct poses (user's rules):
            #   open palm = cursor only · point (index) = cursor, pinch acts · FIST + move = rotate
            #   TWO FISTS apart/together = zoom · TWO OPEN PALMS held 1.5 s = clear · fast palm flick = undo/redo
            fist = fist_pose
            point = ext[0] and not ext[1] and not ext[2]
            if fist:
                fists.append((key, h[9].x, h[9].y))
                cur["g"] = "ROTATE ✊"
                continue
            s["prev"] = None
            if sum(ext) >= 3:
                palms.append(key)
                cur["g"] = "CURSOR"
                hist = s.setdefault("hist", [])
                hist.append((now, h[9].x))
                while hist and now - hist[0][0] > 0.25:
                    hist.pop(0)
                if len(hist) > 3 and now - hst.get("swipe_t", 0) > 1.0:
                    dx = hist[-1][1] - hist[0][1]
                    if abs(dx) > 0.32:                      # very fast sideways flick (mirrored: left = undo)
                        hst["swipe_t"] = now
                        bus.emit("holo_ctrl", undo=1) if dx < 0 else bus.emit("holo_ctrl", redo=1)
                        cur["g"] = "UNDO ↶" if dx < 0 else "REDO ↷"
                        hist.clear()
            else:
                cur["g"] = "POINT ☝" if point else "CURSOR"
        # 2) hands that vanished: keep their stroke alive for 0.6 s (brief tracking drop-outs),
        #    then end it cleanly so nothing ever stays frozen
        for key in list(tracks):
            if key in live:
                continue
            s = tracks[key]
            s["lost"] = s["lost"] or now
            if now - s["lost"] > 0.6:
                if s["draw"]:
                    self._end_stroke(key)
                tracks.pop(key)
        # 3) two fists → zoom (smoothed, dead-zone so it never drifts by itself)
        if len(fists) == 2:
            d = math.hypot(fists[0][1] - fists[1][1], fists[0][2] - fists[1][2])
            z = hst.get("zoom")
            if z is None:
                hst["zoom"] = d
            elif abs(d - z) > 0.012:
                bus.emit("holo_ctrl", zoom=max(-.25, min(.25, (d - z) * 3.0)))
                hst["zoom"] = z + (d - z) * .6
            for cc in cursors:
                if cc.get("g", "").startswith("ROTATE"):
                    cc["g"] = "ZOOM ⇔"
            gestures.append("zoom")
        else:
            hst["zoom"] = None
            if len(fists) == 1:                         # one fist moving → rotate
                key, px, py = fists[0]
                s = tracks[key]
                if s.get("prev"):
                    dx, dy = px - s["prev"][0], py - s["prev"][1]
                    if abs(dx) + abs(dy) > 0.003:
                        bus.emit("holo_ctrl", yaw=dx * 7, pitch=dy * 5)
                s["prev"] = (px, py)
                gestures.append("rotate")
        # 4) two open palms held still 1.5 s → clear (with a progress ring)
        if len(palms) == 2:
            hst["clear_t"] = hst.get("clear_t") or now
            held = (now - hst["clear_t"]) / 1.5
            for cc in cursors:
                cc["g"], cc["hold"] = "CLEAR", max(0.0, min(1.0, held))
            if held >= 1:
                self.clear_strokes()
                bus.emit("holo_draw", action="clear")
                hst["clear_t"] = now + 3
        else:
            hst["clear_t"] = 0
        bus.emit("holo_hands", cursors=cursors)
        return " + ".join(gestures) or ("no hand" if not hands else "ready")

    def _present(self, hands, now, hst):
        """Presentation mode: open-palm flick right = next slide, left = previous, palm held still 1 s = play/pause."""
        import ctypes
        key_ = lambda vk: (ctypes.windll.user32.keybd_event(vk, 0, 0, 0), ctypes.windll.user32.keybd_event(vk, 0, 2, 0))
        if not hands:
            hst.pop("p_hist", None)
            hst.pop("p_hold", None)
            return "no hand"
        h = hands[0]
        ext = [_extended(h, t, p) for t, p in ((8, 6), (12, 10), (16, 14), (20, 18))]
        if sum(ext) < 3:
            hst.pop("p_hold", None)
            return "ready"
        hist = hst.setdefault("p_hist", [])
        hist.append((now, h[9].x, h[9].y))
        while hist and now - hist[0][0] > 0.3:
            hist.pop(0)
        if len(hist) > 3 and now - hst.get("p_t", 0) > 0.9:
            dx = hist[-1][1] - hist[0][1]
            if abs(dx) > 0.22:
                hst["p_t"] = now
                key_(0x27 if dx > 0 else 0x25)            # → next / ← previous
                hist.clear()
                hst.pop("p_hold", None)
                return "NEXT ▶" if dx > 0 else "◀ PREV"
        moving = len(hist) > 1 and abs(hist[-1][1] - hist[0][1]) + abs(hist[-1][2] - hist[0][2]) > 0.03
        if moving:
            hst.pop("p_hold", None)
            return "palm"
        hst["p_hold"] = hst.get("p_hold") or now
        if now - hst["p_hold"] > 1.0 and now - hst.get("p_t", 0) > 1.5:
            hst["p_t"] = now
            hst["p_hold"] = now + 5
            key_(0x20)                                    # space = play / pause
            return "PLAY/PAUSE ⏯"
        return "hold to play/pause"

    def _end_stroke(self, key):
        pts = self.cur.pop(key, None)
        if pts and len(pts) > 2:
            self.strokes.append(pts)
        bus.emit("holo_draw", id=key, action="end")


HANDS = Hands()


@tool("Turn Tony-Stark hand-gesture control on/off. mode 'mouse' = control the PC cursor (pinch click, hold "
      "pinch to drag files, double pinch to open). mode 'holo' = two-hand hologram control: pinch to draw with "
      "either or both hands, open hand rotates, two open hands zoom, fist 1 s clears (never moves the mouse).",
      on=("bool", "true to start, false to stop"),
      mode=("str", "mouse / holo", False, ["mouse", "holo"]))
def gesture_control(on: bool, mode: str = "mouse"):
    if not on:
        return HANDS.stop()
    if mode == "draw":
        mode = "holo"
    if mode == "holo":
        bus.emit("holo_open")
    return HANDS.start(mode)          # start() also handles switching modes cleanly


# ------------------------------------------------------------------ camera vision for Gemini
class CamVision:
    on = False


CAMV = CamVision()


@tool("Open or close the webcam so OCEAN can see the user / what they hold (live video goes to OCEAN).",
      on=("bool", "true = open camera, false = close"))
def camera_vision(on: bool):
    if on and not CAMV.on:
        try:
            CAM.acquire("vision")
        except Exception as e:
            return {"error": str(e)}
        CAMV.on = True
    elif not on and CAMV.on:
        CAMV.on = False
        CAM.release("vision")
    bus.emit("cam_vision", on=CAMV.on)
    return {"camera": CAMV.on}


# ------------------------------------------------------------------ face ID
KEY = [33, 133, 362, 263, 1, 61, 291, 199, 10, 152, 234, 454, 168, 6, 197, 4, 98, 327, 70, 300, 105, 334, 13, 14]


def _signature(lms):
    p = np.array([[lms[i].x, lms[i].y, lms[i].z] for i in KEY])
    eye = np.linalg.norm(p[0] - p[3]) + 1e-6
    return np.array([np.linalg.norm(p[i] - p[j]) / eye for i in range(len(KEY)) for j in range(i + 1, len(KEY))])


_FL = {"m": None, "lock": threading.Lock()}


def _face_model():
    """Load the face landmarker once and keep it (re-creating it every scan cost ~1 s)."""
    from mediapipe.tasks.python import vision, BaseOptions
    if _FL["m"] is None:
        _FL["m"] = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=model_path("face")),
            running_mode=vision.RunningMode.VIDEO, num_faces=1, output_face_blendshapes=True))
    return _FL["m"]


def _blink_score(res):
    try:
        bs = {c.category_name: c.score for c in res.face_blendshapes[0]}
        return max(bs.get("eyeBlinkLeft", 0), bs.get("eyeBlinkRight", 0))
    except Exception:
        return None


def _capture_face(seconds=2.4, who="face", need_blink=False):
    import cv2
    import mediapipe as mp
    CAM.acquire(who)
    _FL["lock"].acquire()
    try:
        fl = _face_model()
        sigs, best, last_id = [], None, -1
        t_end = time.time() + seconds + 2.0          # extra time if the face isn't found at once
        need = 30 if who == "enroll" else 8
        # liveness: a real face blinks (open → closed → open). A photo / screen can't.
        live = {"open": False, "closed": False, "blinked": not need_blink}
        if need_blink:
            bus.emit("lock_status", text="Blink your eyes 👁")
        while time.time() < t_end and (len(sigs) < need or not live["blinked"]):
            f = CAM.frame
            if f is None or CAM.frame_id == last_id:
                time.sleep(0.01)
                continue
            last_id = CAM.frame_id
            res = fl.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                               data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)), int(time.time() * 1000))
            if res.face_landmarks:
                lmk = res.face_landmarks[0]
                b = _blink_score(res)
                if need_blink and b is not None:
                    if b < 0.25 and not live["closed"]:
                        live["open"] = True
                    elif b > 0.55 and live["open"]:
                        live["closed"] = True
                    elif b < 0.25 and live["closed"]:
                        live["blinked"] = True
                if b is not None and b > 0.45:
                    bus.emit("vision", face=[[p.x, p.y] for p in lmk[::2]], mode="FACE ID")
                    continue                               # don't use closed-eye frames for matching
                sigs.append(_signature(lmk))
                best = f.copy()
                bus.emit("vision", face=[[p.x, p.y] for p in lmk[::2]], mode="FACE ID")
        return (sigs, best, live["blinked"]) if need_blink else (sigs, best)
    finally:
        _FL["lock"].release()
        CAM.release(who)


def face_enrolled():
    return SIG_PATH.exists()


def enroll_face():
    import cv2
    sigs, best = _capture_face(3.5, "enroll")
    if len(sigs) < 8:
        return {"ok": False, "message": "I couldn't see your face clearly. Face the camera with some light."}
    np.save(SIG_PATH, np.array(sigs))
    cv2.imwrite(str(IMG_PATH), best)
    from . import config
    config.save(face_lock=True)
    bus.emit("face", ok=True, label="ENROLLED")
    return {"ok": True, "label": "ENROLLED", "message": f"Face ID set up for {CFG['user_name']}."}


def verify_face(use_ai=True, liveness=True):
    import cv2
    if liveness:
        sigs, best, blinked = _capture_face(5.0, "verify", need_blink=True)
    else:
        (sigs, best), blinked = _capture_face(2.0, "verify"), True
    if len(sigs) < 4:
        return {"ok": False, "label": "NO FACE", "message": "No face in view."}
    if not blinked:                                    # photo / phone screen / video freeze → refuse
        bus.emit("face", ok=False, label="NO BLINK")
        log.info("face verify refused: no blink (possible photo)")
        return {"ok": False, "label": "NO BLINK", "message": "Please blink — photos can't unlock me."}
    ref = np.load(SIG_PATH)
    ref_med = np.median(ref, axis=0)
    spread = float(np.median(np.mean(np.abs(ref - ref_med) / (ref_med + 1e-6), axis=1)))
    cur = np.median(np.array(sigs), axis=0)
    diff = float(np.mean(np.abs(cur - ref_med) / (ref_med + 1e-6)))
    limit = max(0.045, spread * 2.6)
    local_ok = diff < limit
    ai = None
    if not local_ok and use_ai and CFG.get("api_key") and IMG_PATH.exists() and diff < limit * 2:
        try:                                   # borderline → ask Gemini as a second opinion
            from google.genai import types
            from .tools.computer import generate
            _, jpg = cv2.imencode(".jpg", best)
            r = generate([types.Part.from_bytes(data=IMG_PATH.read_bytes(), mime_type="image/jpeg"),
                          types.Part.from_bytes(data=jpg.tobytes(), mime_type="image/jpeg"),
                          "Are these two photos the same person? Answer only YES or NO."], CFG["vision_model"])
            ai = "YES" in (r.text or "").upper()
        except Exception:
            log.exception("face ai check")
    ok = local_ok or bool(ai)
    label = f"{CFG['user_name'].upper()} ✓" if ok else "UNKNOWN"
    bus.emit("face", ok=ok, label=label)
    log.info("face verify diff=%.3f limit=%.3f ai=%s -> %s", diff, limit, ai, ok)
    return {"ok": ok, "label": label, "diff": round(diff, 3), "limit": round(limit, 3), "ai_match": ai,
            "message": f"Welcome back, {CFG['user_name']}." if ok else "Face not recognised."}


@tool("Face scan: first time it enrolls the owner's face (sets up Face ID); afterwards it verifies who is at "
      "the laptop.", mode=("str", "auto / enroll / verify", False, ["auto", "enroll", "verify"]))
def face_scan(mode: str = "auto"):
    if mode == "enroll" or (mode == "auto" and not face_enrolled()):
        return enroll_face()
    return verify_face()


@tool("Lock OCEAN behind Face ID right now (the HUD hides until the owner's face is recognised).")
def lock_ocean():
    if not face_enrolled():
        return {"error": "Face ID isn't set up yet — run a face scan first."}
    bus.emit("lock", on=True, force=True)
    return {"locked": True}
