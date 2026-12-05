"""Iron-Man style hologram 3D (the only 3D system in OCEAN — no Blender).

Gemini writes the object as code-like parts, ONE PART PER LINE, and we stream them: every finished line is drawn
in the HUD immediately with a draw-in animation, so the model builds up live in a second or two instead of
waiting for one big answer."""
import json
import re
import threading
import time

from ..config import CFG, DATA_DIR
from ..core import tool, bus, log

HOLO_DIR = DATA_DIR / "holo"
HOLO_DIR.mkdir(exist_ok=True)
CURRENT = HOLO_DIR / "current.json"

# fastest first: lite models answer in ~1 s; bigger ones only if those are busy
FAST_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.8-flash",
               "gemini-3.7-flash", "gemini-3.6-flash"]

RULES = """You are a 3D hologram modeller. Build the object from simple parts. Units: metres, z is up, the
object stands on z=0 centred at x=0,y=0. Output ONLY lines of compact JSON, nothing else, no markdown:
line 1: {"name":"<short name>","L":<length>,"W":<width>,"H":<height>}
then one line per part, using exactly one of:
{"t":"box","n":"<label>","s":[sx,sy,sz],"p":[x,y,z],"r":[rx,ry,rz],"c":"<colour>"}
{"t":"cyl","n":"<label>","rad":r,"h":height,"p":[x,y,z],"r":[rx,ry,rz]}
{"t":"cone","n":"<label>","rad":r,"h":height,"p":[x,y,z],"r":[rx,ry,rz]}
{"t":"sph","n":"<label>","rad":r,"p":[x,y,z]}                       (a perfect sphere)
{"t":"ell","n":"<label>","s":[rx,ry,rz],"p":[x,y,z],"r":[...]}      (ellipsoid / egg / muscle / head / torso — radii)
{"t":"cap","n":"<label>","rad":r,"h":length,"p":[x,y,z],"r":[...]}  (capsule = rounded limb, finger, bottle, pill)
{"t":"tor","n":"<label>","rad":R,"tube":r,"p":[x,y,z],"r":[...]}    (torus = ring, tyre, donut, halo)
p = centre of the part, r = rotation in degrees (omit if 0). Cylinders/cones point along z before rotation.
"c" = REQUIRED on EVERY part (any shape) = its REAL painted colour as a hex like "#b3121c" (or a colour name):
the model is shown as a solid, painted 3D object, so colour every part like the real thing (Iron Man: deep red armour
#b3121c + gold #d4a017 face/arms + glowing arc reactor #7fe9ff; car body in its paint colour, black tyres, silver rims;
wood brown, skin tones, grass green, roads dark grey, glass light cyan, walls off-white, roofs terracotta).
Objects: 8-30 parts, biggest first, then details (handles, seams, edges, bolts) so it is clearly recognisable.
A simple shape request ("sphere", "ball", "cube", "cone", "ring") = exactly that ONE clean part, nothing else.
PEOPLE / ANIMALS / CHARACTERS / ORGANIC things: 30-60 parts, smooth and anatomical, never blocky. Use "ell" for
head, chest, belly, hips, muscles and "cap" for neck, arms, forearms, thighs, shins, fingers; joints overlap a little.
Human (1.75 m): head ell [0.09,0.11,0.12] at z 1.62; neck cap; chest ell [0.18,0.11,0.17] z 1.32; waist ell z 1.08;
hips ell [0.17,0.1,0.1] z 0.95; upper arms cap rad 0.045 len 0.26 from the shoulders (x ±0.21, z 1.42) angled down;
forearms cap rad 0.038 len 0.24; hands ell; thighs cap rad 0.07 len 0.4 (x ±0.09); shins cap rad 0.05 len 0.4; feet
ell. Add hair (ell/caps), eyes (tiny sph), nose, ears, clothes as slightly bigger ell/cap shells in another colour.
Mirror every left part on the right (x -> -x). Pose naturally (slight arm angle). Animals: same approach.
ARCHITECTURE / CITY / SITE scenes (mall, house, school, hospital, parking, stadium, campus, town, road plan):
think like an architect + urban planner and use REAL sizes (people 1.7 m, cars 4.5x1.8x1.5 m, parking bay 2.5x5 m,
road lane 3.5 m, floor height 3.5-4.5 m, shop 6-10 m wide). Include: site boundary/ground, road network with lanes &
footpaths, entry/exit, parking bays in rows, the building with every floor as a slab, outer walls/glass facade,
atrium/void, escalators & lifts, shops along corridors, food court, washrooms, stairs, roof plant, trees/lawns,
street lights, and a few people (cylinder body 0.45 r 0.2 + sphere head r 0.12) and cars on roads/bays.
Name parts clearly ("Floor 2 slab", "Shop 3", "Escalator A", "Parking row B", "Main road").
Scenes may use 40-120 parts. Keep the whole site inside the requested area (e.g. 5 km = 5000 m)."""

_lock = threading.Lock()


def _norm(d):
    """compact line -> renderer part"""
    t = {"cyl": "cylinder", "sph": "sphere", "ell": "sphere", "cap": "capsule", "tor": "torus"}.get(d.get("t"), d.get("t", "box"))
    p = {"type": t, "label": d.get("n", ""), "pos": d.get("p", [0, 0, 0]), "rot": d.get("r", [0, 0, 0])}
    if d.get("c"):
        p["color"] = d["c"]
    if t == "box":
        p["size"] = d.get("s", [0.1, 0.1, 0.1])
    elif d.get("t") == "ell":
        rr = d.get("s") or [d.get("rad", 0.1)] * 3
        p["radius"] = max(rr)
        p["scale"] = [v / max(rr) for v in rr]
    elif t == "torus":
        p["radius"] = d.get("rad", 0.2)
        p["tube"] = d.get("tube", p["radius"] * 0.2)
    else:
        p["radius"] = d.get("rad", 0.05)
        p["height"] = d.get("h", 0.1)
    return p


def _stream(prompt):
    """Yield parsed JSON lines as they arrive; jump to the next model if one is busy/missing."""
    from google.genai import types
    from .computer import client, _dead
    last = None
    first = CFG.get("holo_model")
    chain = ([first] if first else []) + [m for m in FAST_MODELS if m != first]
    for m in chain:
        if m in _dead:
            continue
        got_any = False
        try:
            cfg = types.GenerateContentConfig(system_instruction=RULES, temperature=0.4,
                                              thinking_config=types.ThinkingConfig(thinking_budget=0))
            try:
                stream = client().models.generate_content_stream(model=m, contents=prompt, config=cfg)
            except Exception as e:
                if "thinking" in str(e).lower() or "budget" in str(e).lower():
                    cfg = types.GenerateContentConfig(system_instruction=RULES, temperature=0.4)
                    stream = client().models.generate_content_stream(model=m, contents=prompt, config=cfg)
                else:
                    raise
            buf = ""
            for chunk in stream:
                buf += chunk.text or ""
                while "\n" in buf:
                    line, buf = buf.split("\n", 1)
                    obj = _parse(line)
                    if obj is not None:
                        got_any = True
                        yield obj
            obj = _parse(buf)
            if obj is not None:
                got_any = True
                yield obj
            if got_any:
                CFG["holo_model"] = m        # remember the model that worked (this session)
                return
        except Exception as e:
            s = str(e)
            last = e
            if got_any:
                return
            if "404" in s or "NOT_FOUND" in s:
                _dead.add(m)
            log.warning("holo model %s failed: %s", m, s[:120])
    raise RuntimeError(f"All models busy right now: {last}")


def _parse(line):
    line = line.strip().strip(",").strip("`")
    if not line.startswith("{"):
        return None
    try:
        return json.loads(line)
    except Exception:
        m = re.search(r"\{.*\}", line)
        try:
            return json.loads(m.group(0)) if m else None
        except Exception:
            return None


def _build(prompt, history, title):
    with _lock:
        t0 = time.time()
        bus.emit("holo_open")
        bus.emit("holo_begin", title=title)
        model = {"name": title, "dims": {}, "parts": []}
        for obj in _stream(prompt):
            if "t" in obj:
                part = _norm(obj)
                model["parts"].append(part)
                bus.emit("holo_part", part=part)
            elif "name" in obj:
                model["name"] = obj.get("name", title)
                model["dims"] = {"length_m": obj.get("L"), "width_m": obj.get("W"), "height_m": obj.get("H")}
                bus.emit("holo_meta", name=model["name"], dims=model["dims"])
        if not model["parts"]:
            raise RuntimeError("The design came back empty — try describing it differently.")
        model["history"] = history
        CURRENT.write_text(json.dumps(model, indent=1), encoding="utf-8")
        # (no history copies — designs are saved to the gallery only when the user says "save it")
        secs = round(time.time() - t0, 1)
        bus.emit("holo_done", seconds=secs, parts=len(model["parts"]))
        return {"shown": model["name"], "parts": len(model["parts"]), "dims": model["dims"], "seconds": secs}


@tool("Draw/design anything in 3D as a glowing glass hologram in OCEAN's HUD, built live from code in a "
      "second or two (bat and ball, bed, car, house, phone…). This is OCEAN's only 3D system.",
      description=("str", "What to draw, with sizes if given"))
def holo_model(description: str):
    return _build(f"Object: {description}", [description], description[:40])


@tool("Change the current hologram, e.g. 'make the handle longer', 'headboard wider, bed shorter', 'add wheels'.",
      change=("str", "What to change"))
def holo_modify(change: str):
    if not CURRENT.exists():
        return holo_model(change)
    cur = json.loads(CURRENT.read_text(encoding="utf-8"))
    hist = cur.get("history", [])
    lines = [json.dumps({"name": cur.get("name"), "L": cur.get("dims", {}).get("length_m"),
                         "W": cur.get("dims", {}).get("width_m"), "H": cur.get("dims", {}).get("height_m")})]
    for p in cur["parts"]:
        d = {"t": {"cylinder": "cyl", "sphere": "sph", "capsule": "cap", "torus": "tor"}.get(p["type"], p["type"]),
             "n": p.get("label", ""), "p": p.get("pos"), "r": p.get("rot")}
        if p.get("color"):
            d["c"] = p["color"]
        if p["type"] == "box":
            d["s"] = p.get("size")
        elif p["type"] == "sphere" and p.get("scale"):
            d["t"], d["s"] = "ell", [round(p.get("radius", .1) * k, 3) for k in p["scale"]]
        elif p["type"] == "torus":
            d["rad"], d["tube"] = p.get("radius"), p.get("tube")
        else:
            d["rad"], d["h"] = p.get("radius"), p.get("height")
        lines.append(json.dumps(d))
    prompt = ("Current hologram (same line format):\n" + "\n".join(lines) +
              f"\n\nApply this change and output the FULL updated object in the same line format: {change}")
    return _build(prompt, hist + [change], cur.get("name", "model"))


def _sketch_png(strokes):
    """Render the user's air-drawing strokes to a clean black-on-white PNG for Gemini to look at."""
    import io
    from PIL import Image, ImageDraw
    W = 640
    img = Image.new("RGB", (W, W), "white")
    d = ImageDraw.Draw(img)
    for st in strokes:
        pts = [(x * W, y * W) for x, y in st]
        if len(pts) > 1:
            d.line(pts, fill="black", width=6, joint="curve")
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


@tool("Turn the user's air-drawing (sketch made with hand gestures in the HOLO column) into a proper 3D glass "
      "hologram: OCEAN looks at the sketch, recognises the object and builds it in 3D.",
      hint=("str", "Optional: what the sketch is meant to be", False))
def holo_sketch_to_3d(hint: str = ""):
    from google.genai import types
    from ..vision import HANDS
    strokes = HANDS.strokes + [v for v in HANDS.cur.values() if len(v) > 2]
    if not strokes:
        return {"error": "There's no drawing yet — turn HANDS ON in the HOLO column and pinch to draw."}
    png = _sketch_png(strokes)
    prompt = [types.Part.from_bytes(data=png, mime_type="image/png"),
              "This is a rough sketch the user drew in the air. Recognise what object it is"
              + (f" (the user says it is: {hint})" if hint else "")
              + ", keep its overall shape/proportions from the sketch, and build it as a detailed 3D hologram."]
    HANDS.clear_strokes()
    bus.emit("holo_draw", action="clear")
    return _build(prompt, [f"sketch: {hint or 'auto'}"], hint or "your sketch")


def current():
    try:
        return json.loads(CURRENT.read_text(encoding="utf-8"))
    except Exception:
        return None


def warm():
    """Open the connection early so the first hologram draws in ~1 s instead of ~6 s."""
    try:
        from .computer import client
        client().models.generate_content(model=FAST_MODELS[0], contents="ok")
    except Exception:
        pass


def add_part(part):
    """A shape the user built by hand/mouse joins the current hologram (so voice edits include it)."""
    cur = current() or {"name": "my_build", "dims": {}, "parts": [], "history": ["built by hand"]}
    cur["parts"].append(part)
    CURRENT.write_text(json.dumps(cur, indent=1), encoding="utf-8")


def remove_last():
    cur = current()
    if cur and cur.get("parts"):
        cur["parts"].pop()
        CURRENT.write_text(json.dumps(cur, indent=1), encoding="utf-8")


# ===================================================================== Hologram 2.0 voice tools
# The HUD owns the live model; these tools send it commands. current.json is kept in sync by the UI (holo_sync).
SEL = {"i": -1, "spec": None}


def _cmd(**c):
    bus.emit("holo_cmd", **c)
    return {"done": c.get("cmd"), **{k: v for k, v in c.items() if k != "cmd"}}


@tool("Edit the SELECTED hologram part (the user taps/pinches a part, or use holo_select first). "
      "action: color (value: cyan/orange/red/green/yellow/purple/white/blue), material (glass/metal/neon/wood), "
      "scale (value: factor e.g. 1.5 or 0.7), stretch (value factor + axis x/y/z), move (value [dx,dy,dz] metres), "
      "rotate (value [rx,ry,rz] degrees), rename (value text), duplicate, mirror, delete, drop (falls with gravity), "
      "push / pull (value metres — moves the SELECTED FACE out / in, like extrude; select a face with holo_select face=).",
      action=("str", "What to do", True, ["color", "material", "scale", "stretch", "move", "rotate", "rename",
                                         "duplicate", "mirror", "delete", "drop"]),
      value=("str", "Value as text/number/JSON list", False), axis=("str", "x / y / z for stretch", False))
def holo_edit(action: str, value: str = "", axis: str = "z"):
    v = value
    try:
        if value and value.strip()[:1] in "[0123456789.-":
            v = json.loads(value)
    except Exception:
        pass
    return _cmd(cmd="edit", action=action, value=v, axis=axis)


@tool("Select a hologram part by its name/label (e.g. 'handle', 'wheel', 'Earth') so it can be edited or explained. "
      "Optionally also select one FACE of it (top/bottom/front/back/left/right) e.g. 'cube ki upar wali side select karo'.",
      label=("str", "Part name ('' = keep the current selection)"),
      face=("str", "Face to select", False, ["top", "bottom", "front", "back", "left", "right"]))
def holo_select(label: str, face: str = ""):
    r = _cmd(cmd="select", label=label) if label else {"done": "select"}
    if face:
        time.sleep(0.15)
        r = _cmd(cmd="face", value=face)
    return r


@tool("Change how the hologram looks or behaves: view mode, exploded view, size labels, full screen, gesture guide, "
      "auto-rotate, undo, redo.",
      what=("str", "Setting", True, ["view", "explode", "labels", "fullscreen", "guide", "autorotate", "undo", "redo"]),
      value=("str", "view: glass (hologram) / dots (dotted model) / wire (line model) / solid (proper 3D, no lines); others: on/off", False))
def holo_display(what: str, value: str = "on"):
    on = str(value).lower() not in ("off", "false", "0", "no", "band")
    if what == "view":
        return _cmd(cmd="view", value=value if value in ("glass", "wire", "solid", "xray", "dots") else "glass")
    if what in ("undo", "redo"):
        return _cmd(cmd=what)
    return _cmd(cmd={"explode": "explode", "labels": "labels", "fullscreen": "full", "guide": "guide",
                     "autorotate": "rotate_view"}[what], value=on)


LIB_NAMES = ["Solar system", "Atom", "DNA helix", "Drone", "Windmill", "Car", "Robot", "House"]


@tool("Load a ready-made animated hologram instantly (no internet): Solar system, Atom, DNA helix, Drone, Windmill, "
      "Car, Robot, House. For anything else use holo_model.",
      name=("str", "Library item", True, LIB_NAMES))
def holo_library(name: str):
    return _cmd(cmd="library", value=name)


@tool("Animate the current hologram from a description, e.g. 'wheels ghumao', 'planets orbit karao', 'door kholo', "
      "'robot haath hilaye', or 'stop animation'.",
      instruction=("str", "What should move and how"))
def holo_animate(instruction: str):
    if re.search(r"\b(stop|band|ruko|rok)\b", instruction, re.I):
        return _cmd(cmd="stop_anim")
    cur = current()
    if not cur or not cur.get("parts"):
        return {"error": "No hologram to animate yet"}
    lst = "\n".join(f"{i}: {p.get('label', p.get('type'))} at {p.get('pos')}" for i, p in enumerate(cur["parts"]))
    from .computer import generate
    ask = ("Parts:\n" + lst + "\n\nUser wants: " + instruction + "\nReturn JSON "
           '{"anims":[{"i":index,"anim":{"type":"spin|orbit|swing|bob","speed":0.2-6,"axis":"x|y|z",'
           '"amount":radians_for_swing,"center":[x,y,z]}}]} for ONLY the parts that should move.')
    r = generate(ask, FAST_MODELS[0], temperature=0.2, response_mime_type="application/json")
    try:
        anims = json.loads(r.text)["anims"]
    except Exception:
        return {"error": "Couldn't work out the animation, say it differently"}
    return _cmd(cmd="animate_all", anims=anims)


@tool("Drop every part of the hologram with gravity (physics demo: falls and bounces).")
def holo_drop():
    return _cmd(cmd="drop_all")


@tool("Make a 3D hologram from a PHOTO: of an object held up to the CAMERA, what's on the SCREEN, or an image FILE.",
      source=("str", "'camera', 'screen' or a file path"), hint=("str", "Optional: what it is", False))
def holo_from_photo(source: str = "camera", hint: str = ""):
    from google.genai import types
    s = source.strip().lower()
    if s == "camera":
        from ..vision import CAM
        CAM.acquire("holo_photo")
        try:
            time.sleep(1.0)
            jpg = CAM.jpeg(1024, 90)
        finally:
            CAM.release("holo_photo")
        if not jpg:
            return {"error": "Camera didn't give a picture"}
        part = types.Part.from_bytes(data=jpg, mime_type="image/jpeg")
    elif s == "screen":
        from .computer import screenshot
        part = types.Part.from_bytes(data=screenshot(1280, 85)[0], mime_type="image/jpeg")
    else:
        from .web import doc_parts
        try:
            _, parts = doc_parts(source)
            part = parts[0]
        except Exception as e:
            return {"error": str(e)}
    prompt = [part, "Look at the main object in this image" + (f" (it is: {hint})" if hint else "") +
              ", keep its real shape and proportions, and build it as a detailed 3D hologram."]
    return _build(prompt, [f"photo: {hint or source}"], hint or "from photo")


@tool("Explain the selected hologram part (or the whole model): what it is and what it does, like a teacher.",
      question=("str", "Optional question", False))
def holo_explain(question: str = ""):
    cur = current() or {}
    target = SEL["spec"]
    from .computer import generate
    if target:
        what = f"the part '{target.get('label')}' of a {cur.get('name', 'model')}"
    else:
        what = f"this model: {cur.get('name', '?')}"
    r = generate(f"Explain {what} in 3-4 simple spoken sentences (Hinglish). {question}", CFG["text_model"])
    text = (r.text or "").strip()
    bus.emit("holo_status", text=text[:160])
    return {"explanation": text}


def _gallery_dir():
    from .files import known_folders
    return known_folders().get("documents", HOLO_DIR) / "OCEAN Holograms"


def save_specs(name, specs):
    if not specs:
        return {"error": "There's no hologram to save"}
    d = _gallery_dir()
    d.mkdir(parents=True, exist_ok=True)
    p = (d / (re.sub(r"[^\w\- ]+", "", name).strip()[:50] or "hologram")).with_suffix(".json")
    p.write_text(json.dumps({"name": name, "dims": {}, "parts": specs}, indent=1), encoding="utf-8")
    return {"saved": str(p)}


@tool("Save the current hologram to OCEAN's gallery. ONLY when the user asks to save it.",
      name=("str", "Name to save as"))
def holo_save(name: str):
    cur = current()
    return save_specs(name, (cur or {}).get("parts"))


@tool("List or open holograms saved in the gallery.", open_name=("str", "Name to open (omit to list)", False))
def holo_gallery(open_name: str = ""):
    d = _gallery_dir()
    items = sorted(p.stem for p in d.glob("*.json")) if d.exists() else []
    if not open_name:
        return {"items": items}
    match = [n for n in items if open_name.lower() in n.lower()]
    if not match:
        return {"error": f"No saved hologram like '{open_name}'", "items": items}
    m = json.loads((d / f"{match[0]}.json").read_text(encoding="utf-8"))
    bus.emit("holo_model", model=m)
    CURRENT.write_text(json.dumps(m, indent=1), encoding="utf-8")
    return {"opened": match[0]}


def _mesh(parts):
    """Triangulate the hologram specs into (vertices, triangles) for STL/OBJ export."""
    import math
    V, T = [], []

    def R(p):
        rx, ry, rz = [math.radians(a or 0) for a in (p.get("rot") or [0, 0, 0])]
        px, py, pz = p.get("pos") or [0, 0, 0]

        def f(v):
            x, y, z = v
            y, z = y * math.cos(rx) - z * math.sin(rx), y * math.sin(rx) + z * math.cos(rx)
            x, z = x * math.cos(ry) + z * math.sin(ry), -x * math.sin(ry) + z * math.cos(ry)
            x, y = x * math.cos(rz) - y * math.sin(rz), x * math.sin(rz) + y * math.cos(rz)
            return (x + px, y + py, z + pz)
        return f

    def quad(a, b, c, d):
        T.append((a, b, c))
        T.append((a, c, d))
    for p in parts:
        f, t, base = R(p), p.get("type", "box"), len(V)
        if t == "box":
            a, b, c = [s / 2 for s in (p.get("size") or [.1, .1, .1])]
            V += [f(v) for v in [(-a, -b, -c), (a, -b, -c), (a, b, -c), (-a, b, -c), (-a, -b, c), (a, -b, c), (a, b, c), (-a, b, c)]]
            for q in [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (2, 3, 7, 6), (1, 2, 6, 5), (0, 4, 7, 3)]:
                quad(*[base + i for i in q])
        elif t in ("cylinder", "cone"):
            r, h, n = p.get("radius", .05), (p.get("height", .1)) / 2, 24
            rt = 0 if t == "cone" else r
            for i in range(n):
                a = 2 * math.pi * i / n
                V += [f((r * math.cos(a), r * math.sin(a), -h)), f((rt * math.cos(a), rt * math.sin(a), h))]
            V += [f((0, 0, -h)), f((0, 0, h))]
            cb, ct = len(V) - 2, len(V) - 1
            for i in range(n):
                j = (i + 1) % n
                b0, t0, b1, t1 = base + 2 * i, base + 2 * i + 1, base + 2 * j, base + 2 * j + 1
                quad(b0, b1, t1, t0)
                T.append((cb, b1, b0))
                T.append((ct, t0, t1))
        elif t in ("sphere", "torus", "capsule"):
            r, la, lo = p.get("radius", .05), 10, 20
            kx, ky, kz = p.get("scale") or (1, 1, 1)
            if t == "capsule":
                kz = (p.get("height", .1) / 2 + r) / r
            for i in range(la + 1):
                th = math.pi * i / la
                for j in range(lo):
                    ph = 2 * math.pi * j / lo
                    V.append(f((r * kx * math.sin(th) * math.cos(ph), r * ky * math.sin(th) * math.sin(ph),
                                r * kz * math.cos(th))))
            for i in range(la):
                for j in range(lo):
                    a, b = base + i * lo + j, base + i * lo + (j + 1) % lo
                    quad(a, a + lo, b + lo, b)
    return V, T


@tool("Export the current hologram as a 3D-printable STL or OBJ file (only when the user asks).",
      fmt=("str", "stl or obj", False, ["stl", "obj"]))
def holo_export(fmt: str = "stl"):
    cur = current()
    if not cur or not cur.get("parts"):
        return {"error": "There's no hologram to export"}
    V, T = _mesh([p for p in cur["parts"] if p.get("type") != "poly"])
    d = _gallery_dir()
    d.mkdir(parents=True, exist_ok=True)
    name = re.sub(r"[^\w]+", "_", cur.get("name", "hologram"))[:40]
    p = d / f"{name}.{fmt}"
    if fmt == "obj":
        p.write_text("".join(f"v {x:.4f} {y:.4f} {z:.4f}\n" for x, y, z in V) +
                     "".join(f"f {a + 1} {b + 1} {c + 1}\n" for a, b, c in T), encoding="utf-8")
    else:
        lines = [f"solid {name}"]
        for a, b, c in T:
            lines += ["facet normal 0 0 0", " outer loop"]
            lines += [f"  vertex {V[k][0]:.4f} {V[k][1]:.4f} {V[k][2]:.4f}" for k in (a, b, c)]
            lines += [" endloop", "endfacet"]
        p.write_text("\n".join(lines + [f"endsolid {name}"]), encoding="utf-8")
    return {"saved": str(p), "triangles": len(T)}


@tool("Record a 6-second 360-degree turntable video of the hologram (9:16, for reels). Only when the user asks.")
def holo_turntable():
    return _cmd(cmd="video")


@tool("Save a PNG picture of the hologram. Only when the user asks.")
def holo_picture():
    return _cmd(cmd="png")



@tool("Colour / paint the current hologram nicely (walls, roofs, roads, trees, glass, people, cars get fitting colours) "
      "— e.g. 'isko colorful karo', 'paint kar do'.", style=("str", "Optional style hint", False))
def holo_paint(style: str = ""):
    return _cmd(cmd="paint", value=style)


@tool("Fly the hologram camera to a part and zoom in on it (e.g. 'mall ke andar dikhao', 'parking pe zoom karo'), "
      "or reset the view.", target=("str", "Part name to fly to, or 'reset'"))
def holo_focus(target: str):
    if target.strip().lower() in ("reset", "home", "sab", "full", "all"):
        return _cmd(cmd="reset_view")
    return _cmd(cmd="focus", label=target)
