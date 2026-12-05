"""OCEAN Lens — Google-Lens-style object recognition.

lens_identify: grabs the sharpest webcam (or screen) frame and asks Gemini Vision + live Google Search what exactly
it is (brand / model / species / dish …) — target 3-5 s.
lens_details: "iske baare mein batao" — searches Google about the last identified thing and returns the useful facts
(what it is, how it works / uses, price in India, specs or ingredients, tips) — target 6-7 s.
Nothing is saved to disk (the user's rule); the last photo stays in RAM only.
"""
import time

from ..config import CFG
from ..core import tool, bus, log

LAST = {"jpeg": None, "name": "", "summary": "", "t": 0.0}
FAST_MODELS = ["gemini-3.8-flash", "gemini-3.5-flash", "gemini-3.7-flash", "gemini-2.5-flash"]


def _sharp_frame():
    """Best of a few webcam frames (least motion blur), as JPEG."""
    import cv2
    from ..vision import CAM, CAMV
    own = not CAMV.on
    if own:
        CAM.acquire("lens", wait=6)
    try:
        shots, seen = [], -1
        t0 = time.time()
        while time.time() - t0 < 0.8:                  # ~20 frames; keep the sharpest (least motion blur)
            if CAM.frame_id != seen and CAM.frame is not None:
                seen = CAM.frame_id
                f = CAM.frame.copy()
                shots.append((cv2.Laplacian(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var(), seen, f))
            time.sleep(0.03)
        if not shots:
            raise RuntimeError("camera gave no picture")
        shots.sort(key=lambda s: -s[0])
        best = [shots[0][2]] + ([shots[len(shots) // 3][2]] if len(shots) > 3 else [])
        out = []
        for f in best:
            f = cv2.flip(f, 1)                         # un-mirror so text / logos read correctly
            out.append(cv2.imencode(".jpg", f, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tobytes())
        LAST["extra"] = out[1:]
        return out[0]
    finally:
        if own:
            CAM.release("lens")


_CL = {}


def client():
    """Lens keeps its own client (racing threads on the shared one closed it under them)."""
    from google import genai
    from google.genai import types
    # one long-lived client per racing slot (a shared one got closed under the others; new ones cost ~1 s each)
    import threading
    k = (CFG["api_key"], threading.current_thread().name)
    if k not in _CL:
        _CL[k] = genai.Client(api_key=CFG["api_key"], http_options=types.HttpOptions(
            timeout=30000, retry_options=types.HttpRetryOptions(attempts=1)))
    return _CL[k]


def _one(model, parts, prompt, search, max_tokens):
    from google.genai import types
    cfg = dict(temperature=0.2, max_output_tokens=max_tokens)
    if "lite" not in model:
        cfg["thinking_config"] = types.ThinkingConfig(thinking_budget=0)
    if search:
        cfg["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    c = client()                                   # keep a reference: a temporary client gets closed mid-request
    r = c.models.generate_content(model=model, contents=parts + [prompt], config=types.GenerateContentConfig(**cfg))
    txt = (r.text or "").strip()
    if not txt:
        raise RuntimeError("empty")
    return txt


# Google's servers are sometimes slow for one model and instant for another, so every request RACES several fast
# models at once (with and without live Google Search) and takes the first good answer; grounded answers are
# preferred if they arrive within the budget.
RACE = [("gemini-3.6-flash", True), ("gemini-3.8-flash", True), ("gemini-3.1-flash-lite", False),
        ("gemini-3.6-flash", False)]


POOL = None
_YOLO = {}
COCO = ("person bicycle car motorcycle airplane bus train truck boat traffic-light fire-hydrant stop-sign parking-meter "
        "bench bird cat dog horse sheep cow elephant bear zebra giraffe backpack umbrella handbag tie suitcase frisbee "
        "skis snowboard sports-ball kite baseball-bat baseball-glove skateboard surfboard tennis-racket bottle wine-glass "
        "cup fork knife spoon bowl banana apple sandwich orange broccoli carrot hot-dog pizza donut cake chair couch "
        "potted-plant bed dining-table toilet tv laptop mouse remote keyboard cell-phone microwave oven toaster sink "
        "refrigerator book clock vase scissors teddy-bear hair-drier toothbrush").split()
COCO = [w.replace("-", " ") for w in COCO]


def _yolo(jpeg):
    """Ultralytics YOLO (github.com/ultralytics/ultralytics) — instant on-device detection of 80 common objects.
    Gives OCEAN a first label in a fraction of a second; Gemini then names the exact brand/model."""
    # The model is exported once to ONNX (assets/yolo11n.onnx) and run with OpenCV's DNN module, so OCEAN.exe needs
    # no PyTorch / ultralytics at runtime (tiny, ~60 ms on a laptop CPU).
    try:
        import cv2
        import numpy as np
        if "m" not in _YOLO:
            from ..config import resource_dir, DATA_DIR
            cands = [resource_dir() / "assets" / "yolo11n.onnx", DATA_DIR / "yolo11n.onnx"]
            path = next((p for p in cands if p.exists()), None)
            if not path:
                _YOLO["m"] = None
                return []
            _YOLO["m"] = cv2.dnn.readNetFromONNX(str(path))
        net = _YOLO["m"]
        if net is None:
            return []
        im = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
        net.setInput(cv2.dnn.blobFromImage(im, 1 / 255, (640, 640), swapRB=True, crop=False))
        out = net.forward()[0]                            # (84, N): 4 box values + 80 class scores
        scores = out[4:].max(0)
        cls = out[4:].argmax(0)
        keep = scores > 0.5
        found = sorted(zip(scores[keep], cls[keep]), reverse=True)
        names = [COCO[int(c)] for _, c in found]
        names = list(dict.fromkeys(names))
        return [n for n in names if n != "person"] or names[:1]
    except Exception as e:
        log.warning("yolo: %s", str(e)[:120])
        return []


def _small(jpeg, side=768):
    """Downscale before upload: a 768 px photo is plenty to recognise an object and uploads/decodes much faster."""
    import cv2
    import numpy as np
    im = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    h, w = im.shape[:2]
    s = side / max(h, w)
    if s < 1:
        im = cv2.resize(im, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    return cv2.imencode(".jpg", im, [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()


def _ask(parts, prompt, search=True, max_tokens=400, budget=6.0, prefer_full=False):
    import concurrent.futures as cf
    jobs = [(m, s and search) for m, s in ([(CFG["lens_model"], True)] if CFG.get("lens_model") else []) + RACE]
    jobs = list(dict.fromkeys(jobs))
    global POOL
    if POOL is None:                               # persistent threads => persistent, warm clients
        POOL = cf.ThreadPoolExecutor(8, thread_name_prefix="lens")
    ex = POOL
    futs = {ex.submit(_one, m, parts, prompt, s, max_tokens): (m, s) for m, s in jobs}
    t0, plain, errors = time.time(), None, []
    try:
        for f in cf.as_completed(futs, timeout=budget + 25):
            m, s = futs[f]
            try:
                txt = f.result()
            except Exception as e:
                errors.append(f"{m}{'+search' if s else ''}: {str(e)[:80]}")
                continue
            if prefer_full and "lite" in m and time.time() - t0 < budget:
                plain = plain or txt                   # a lite answer: keep it, but give a full model until the budget
                rest = [x for x in futs if "lite" not in futs[x][0] and not x.done()]
                try:
                    for g in cf.as_completed(rest, timeout=max(0.1, budget - (time.time() - t0))):
                        try:
                            txt2 = g.result()
                            log.info("lens answer from %s (preferred over lite) in %.1fs", futs[g][0], time.time() - t0)
                            return txt2
                        except Exception:
                            continue
                except cf.TimeoutError:
                    pass
                log.info("lens answer from %s in %.1fs", m, time.time() - t0)
                return plain
            if s or not search:
                log.info("lens answer from %s%s in %.1fs", m, "+search" if s else "", time.time() - t0)
                return txt
            plain = plain or txt                       # ungrounded answer: keep it, wait a bit for a grounded one
            if time.time() - t0 > budget * 0.6:
                return plain
            left = budget - (time.time() - t0)
            for g in cf.as_completed([x for x in futs if futs[x][1] and not x.done()], timeout=max(0.1, left)):
                try:
                    return g.result()
                except Exception:
                    continue
            return plain
    except cf.TimeoutError:
        pass
    except Exception:
        log.exception("lens race")
    finally:
        pass
    if plain:
        return plain
    for e in errors:
        log.warning("lens: %s", e)
    raise RuntimeError("all models failed: " + "; ".join(errors)[:300])


@tool("OCEAN LENS (like Google Lens): look through the webcam (or at the screen) and identify EXACTLY what object the "
      "user is showing — brand, model, product, plant/animal species, food, landmark, text — using vision + live Google "
      "search, in ~3-5 s. Use for 'ye kya hai', 'isko pehchano', 'dekho maine kya pakda hai'.",
      source=("str", "camera (default) or screen", False, ["camera", "screen"]),
      question=("str", "What the user asked about it, if anything specific", False))
def lens_identify(source: str = "camera", question: str = ""):
    from google.genai import types
    t0 = time.time()
    bus.emit("toast", text="🔍 OCEAN Lens: dekh rahi hoon…")
    try:
        if source == "screen":
            from .computer import screenshot
            jpeg = screenshot(1280, 80)[0]
        else:
            LAST["extra"] = []
            jpeg = _small(_sharp_frame(), 1280)       # keep detail: logos and small text decide the brand
    except Exception as e:
        return {"error": f"camera: {e}"}
    extra = [_small(x, 1024) for x in LAST.get("extra", [])]
    quick = _yolo(jpeg)                               # on-device first look (~0.1-0.3 s), shown instantly
    if quick:
        bus.emit("toast", text="👁️ dikh raha hai: " + ", ".join(quick[:4]))
    bus.emit("lens_photo", src="data:image/jpeg;base64," + __import__("base64").b64encode(jpeg).decode())
    prompt = ("You are Google Lens. The photo(s) show the SAME object the person is holding/showing (ignore the person, "
              "face and room). Identify it precisely.\n"
              "1. First READ every visible logo, brand name, model text or label on the object (write it in EVIDENCE).\n"
              "2. Brand + model ONLY from readable text/logo or a truly unique design. For phones: use the logo on the back "
              "and the exact camera-module layout; many brands look alike (Realme, Infinix, Tecno, Redmi, Vivo, Oppo, "
              "Samsung) — if no logo is readable, say the likely brands and ask to show the back/logo.\n"
              "3. Never present a guess as certain.\nAnswer in EXACTLY this format, nothing else:\n"
              "NAME: <most specific correct name>\nCONFIDENCE: <0-100>\nEVIDENCE: <logo/text read, or the design clue>\n"
              "WHAT: <one short line: what it is / what it's for>\nTIP: <if confidence < 70: what to show next, else ->"
              + (f"\nAlso answer briefly: {question}" if question else ""))
    parts = [types.Part.from_bytes(data=j, mime_type="image/jpeg") for j in [jpeg] + extra[:1]]
    try:
        txt = _ask(parts, prompt, search=False, max_tokens=220, budget=5, prefer_full=True)
    except Exception as e:
        return {"error": str(e)[:200]}

    def field(k, default=""):
        return next((l.split(":", 1)[1].strip() for l in txt.splitlines() if l.upper().startswith(k + ":")), default)
    name = field("NAME", txt[:80])
    try:
        conf = max(0, min(100, int("".join(ch for ch in field("CONFIDENCE", "0") if ch.isdigit())[:3] or 0)))
    except ValueError:
        conf = 0
    LAST.update(jpeg=jpeg, name=name, summary=txt, t=time.time())
    secs = round(time.time() - t0, 1)
    bus.emit("lens_result", src="data:image/jpeg;base64," + __import__("base64").b64encode(jpeg).decode(),
             name=name, conf=conf, evidence=field("EVIDENCE"), what=field("WHAT"), tip=field("TIP"), seconds=secs,
             quick=quick[:4])
    log.info("lens identify %.1fs: %s (%s%%)", secs, name, conf)
    return {"result": txt, "confidence_percent": conf, "seconds": secs,
            "say": ("Tell the user in one short line: 'Boss, ye <name> hai — <conf>% sure' (+ the one-line what). "
                    "If confidence < 70, say you're not fully sure and ask them to show the logo/back (the TIP). "
                    "If they want more, call lens_details.")}


@tool("OCEAN LENS details: after lens_identify, search Google about that object and give the full useful info in "
      "~6-7 s — what it is, how it works / uses, key specs or ingredients, price in India, pros/cons, tips. "
      "Use for 'iske baare mein batao', 'aur detail do', 'kitne ka hai'.",
      question=("str", "What exactly the user wants to know (price, specs, how to use…)", False))
def lens_details(question: str = ""):
    from google.genai import types
    if not LAST["jpeg"]:
        return {"error": "Nothing identified yet — call lens_identify first."}
    t0 = time.time()
    bus.emit("toast", text=f"🌐 Google par dhoondh rahi hoon: {LAST['name']}")
    prompt = (f"The object in the photo was identified as: {LAST['name']}.\nSearch Google and give the most useful facts "
              f"about it{(' — focus on: ' + question) if question else ''}. In simple Hinglish (Roman script), max 8 "
              "short bullet points: what it is, how it works / main uses, key specs or ingredients, approx price in India "
              "(₹) if it's a product, 1-2 tips or interesting facts. No intro, no sources list.")
    try:
        txt = _ask([types.Part.from_bytes(data=LAST["jpeg"], mime_type="image/jpeg")], prompt, search=True, max_tokens=700)
    except Exception as e:
        return {"error": str(e)[:200]}
    secs = round(time.time() - t0, 1)
    bus.emit("ai_doc", title=f"🔍 {LAST['name']}", text=txt)
    log.info("lens details %.1fs", secs)
    return {"info": txt, "seconds": secs, "say": "Summarise the 2-3 most interesting points out loud; the full list is "
                                                  "shown on screen."}
