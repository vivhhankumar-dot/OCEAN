"""OCEAN Creative — Gemini + free models only.

* SKILLS: skill playbooks in ~/.ocean/skills ( hooks, reel scripts, captions,
  hashtags, YouTube SEO, thumbnails, storytelling, carousels…) — OCEAN reads the skill's SKILL.md and follows it
  with Gemini, so she gets the same playbooks.
* IMAGES: FLUX.1-schnell (free Hugging Face space) -> Pictures/OCEAN AI. 53 STYLES presets (image_styles).
* VIDEOS: Wan 2.2 image-to-video (free Hugging Face ZeroGPU space, ~3 min/day free quota; a token in
  ~/.ocean/hf_token.txt gives more) — from a photo, or text -> FLUX image -> video. -> Videos/OCEAN AI.
"""
import os
import re
import shutil
import threading
import time
from pathlib import Path

from ..config import DATA_DIR
from ..core import tool, bus, log

SKILL_DIRS = [DATA_DIR / "skills" / "own",            # the user's own skill playbooks
              DATA_DIR / "skills"]          # + skill packs installed from GitHub
JOB = {"running": False, "what": "", "result": None, "started": 0.0}


def _folders():
    from .files import known_folders
    k = known_folders()
    return k.get("pictures", Path.home() / "Pictures"), k.get("videos", Path.home() / "Videos")


def _skills():
    """name -> SKILL.md path (own skills win over plugin copies)."""
    found = {}
    for root in SKILL_DIRS:
        if not root.exists():
            continue
        for p in root.rglob("SKILL.md"):
            if "node_modules" in p.parts:
                continue
            found.setdefault(p.parent.name.lower(), p)
    return found


def _about(p: Path):
    t = p.read_text(encoding="utf-8", errors="ignore")
    m = re.search(r"^description:\s*(.+)$", t, re.M)
    return (m.group(1).strip().strip('"') if m else t[:160]).replace("\n", " ")[:220]


@tool("List the creator SKILLS OCEAN has (playbooks: viral hooks, reel scripts, captions & hashtags, YouTube "
      "SEO/titles/chapters, thumbnails, storytelling, carousels, content calendars, analytics readouts…). Optional "
      "search word.", search=("str", "Filter word, e.g. 'hook', 'youtube', 'caption'", False))
def skill_list(search: str = ""):
    s = _skills()
    q = (search or "").lower().strip()
    if q in ("youtube", "yt", "studio", "youtube studio"):
        q = "yt"
    rows = [{"skill": n, "does": _about(p)} for n, p in sorted(s.items())
            if not q or q in n or q in _about(p).lower()]
    # every name always (the 'yt-…' YouTube Studio skills sort last and used to be cut off at 60)
    return {"count": len(rows), "skills": rows[:60] if q else rows[:25], "all_names": sorted(s)}


@tool("USE one of the creator skills on a task — OCEAN follows the skill's full playbook. "
      "E.g. skill='viral-hook-writer' task='Karna ke kavach kundal wale short ke 5 hooks'; skill='yt-seo' task='title "
      "+ description for ...'; skill='caption-and-hashtags'. Use skill_list to find the name.",
      skill=("str", "Skill name (or close words)"), task=("str", "What to make, with all details"))
def use_skill(skill: str, task: str):
    import difflib
    s = _skills()
    key = skill.lower().strip().replace(" ", "-")
    if key not in s:
        near = difflib.get_close_matches(key, list(s), n=1, cutoff=0.4) or [n for n in s if key in n]
        if not near:
            return {"error": f"skill '{skill}' nahi mili", "try": list(s)[:30]}
        key = near[0]
    p = s[key]
    guide = p.read_text(encoding="utf-8", errors="ignore")
    for extra in sorted(p.parent.glob("references/*.md"))[:4]:          # small reference files help a lot
        guide += f"\n\n--- {extra.name} ---\n" + extra.read_text(encoding="utf-8", errors="ignore")[:6000]
    from .computer import generate
    prompt = (f"You are OCEAN. Follow this SKILL playbook exactly (ignore parts that need tools you don't have — "
              f"just produce the written result).\n\n=== SKILL {key} ===\n{guide[:60000]}\n=== END SKILL ===\n\n"
              f"TASK from the owner: {task}\n\nGive the final result, ready to use (Hinglish/Hindi if the task is).")
    out = generate(prompt, fast=False).text or ""
    from .outputs import offer                 # owner's rule: show it, save only when he says "save it"
    offer(key, task[:60], out, Path.home() / "Documents" / "OCEAN" / "skills")
    return {"skill": key, "result": out[:6000], "saved": False}


def _flux(prompt, w, h):
    from gradio_client import Client
    res = Client("black-forest-labs/FLUX.1-schnell", verbose=False, token=_hf() or None).predict(
        prompt=prompt, seed=0, randomize_seed=True, width=w, height=h, num_inference_steps=4, api_name="/infer")
    return res[0] if isinstance(res, (list, tuple)) else res


def _pollinations(prompt, w, h, seed=0):
    """Backup free image engine (no GPU quota, no key). Retries while busy; crops its corner watermark."""
    import io, random, urllib.parse, urllib.request
    from PIL import Image
    url = ("https://image.pollinations.ai/prompt/" + urllib.parse.quote(prompt[:900]) +
           f"?width={w}&height={int(h * 1.07)}&nologo=true&model=flux&seed={seed or random.randint(1, 99999)}")
    last = ""
    for _ in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "OCEAN"}), timeout=150) as r:
                im = Image.open(io.BytesIO(r.read())).convert("RGB")
            W, H = im.size
            return im.crop((0, 0, W, int(H * 0.935)))       # drop the bottom strip with the logo
        except Exception as e:
            last = str(e)[:120]
            time.sleep(12)
    raise RuntimeError("backup image engine busy: " + last)


def _make_image(prompt, w, h, state=None):
    """FLUX (best) at full / smaller sizes, then the backup engine. Returns a PIL image of size w x h."""
    from PIL import Image
    state = state if state is not None else {}
    errs = state.setdefault("errs", [])
    if not state.get("flux_out"):
        for sw, sh in ((w, h), (w * 2 // 3 // 16 * 16, h * 2 // 3 // 16 * 16), (w // 2 // 16 * 16, h // 2 // 16 * 16)):
            try:
                return Image.open(_flux(prompt, sw, sh)).convert("RGB").resize((w, h), Image.LANCZOS)
            except Exception as e:
                errs.append(str(e)[:160])
                if "exceeded" in str(e).lower() or "quota" in str(e).lower():
                    state["flux_out"] = True          # daily free GPU quota over -> go straight to the backup
                    break
                time.sleep(3)
    state["engine"] = "backup"
    return _pollinations(prompt, w, h).resize((w, h), Image.LANCZOS)


def _hf():
    t = DATA_DIR / "hf_token.txt"
    return t.read_text(encoding="utf-8").strip() if t.exists() else ""


SIZES = {"square": (1024, 1024), "portrait": (768, 1344), "reel": (768, 1344), "9:16": (768, 1344),
         "landscape": (1344, 768), "16:9": (1344, 768), "youtube": (1344, 768)}

# Style presets: name -> (Hindi/English hint for the owner, words added to the prompt).
# FLUX can draw any style from words; these presets make the look the same every time.
STYLES = {
    # photo / film
    "realistic": ("asli photo jaisa", "ultra realistic photograph, 85mm lens, natural light, sharp focus, 8k detail"),
    "cinematic": ("film ka shot", "cinematic film still, anamorphic lens, dramatic lighting, color graded, shallow depth of field"),
    "portrait": ("studio portrait", "professional studio portrait, softbox lighting, bokeh background, high detail skin"),
    "product": ("product ad photo", "commercial product photography, clean studio background, soft reflections, advertising shot"),
    "drone": ("upar se drone shot", "aerial drone photograph, wide landscape, golden hour, high detail"),
    "vintage": ("purani photo", "vintage 1970s film photo, grain, faded warm colors"),
    "black-white": ("black & white", "black and white photograph, high contrast, dramatic shadows"),
    "long-exposure": ("light trails, night", "long exposure night photography, light trails, neon reflections"),
    # animation
    "anime": ("Japanese anime", "anime style, clean line art, vibrant cel shading, detailed background"),
    "ghibli": ("Ghibli jaisa soft anime", "hand-painted Studio Ghibli inspired anime style, soft watercolor backgrounds, warm gentle light"),
    "shinkai": ("Makoto Shinkai jaisa aasmaan", "Makoto Shinkai inspired anime, luminous sky, lens flare, hyper detailed clouds"),
    "pixar-3d": ("Pixar jaisa 3D cartoon", "3D animated movie style, Pixar-like, soft global illumination, expressive cute characters"),
    "disney": ("Disney cartoon", "classic Disney-style 2D animation, expressive characters, rich colors"),
    "chibi": ("chhota cute character", "chibi style, big head, cute kawaii proportions, pastel colors"),
    "cartoon": ("simple cartoon", "flat 2D cartoon, bold outlines, bright colors"),
    "comic": ("comic book", "American comic book art, bold ink lines, halftone dots, dynamic action pose"),
    "manga": ("black-white manga", "black and white manga panel, screentone shading, dramatic ink"),
    "claymation": ("clay model", "claymation style, plasticine figures, handmade stop-motion look"),
    "lego": ("toy bricks", "made of toy building bricks, miniature diorama, tilt-shift"),
    # art
    "oil-painting": ("oil painting", "classical oil painting on canvas, visible brush strokes, rich texture"),
    "watercolor": ("watercolor", "delicate watercolor painting, soft bleeding colors, paper texture"),
    "sketch": ("pencil sketch", "detailed graphite pencil sketch, cross hatching, on paper"),
    "ink": ("ink drawing", "black ink brush drawing, sumi-e, expressive strokes"),
    "pop-art": ("pop art", "pop art, Andy Warhol inspired, bold flat colors, halftone"),
    "pixel-art": ("retro game pixels", "16-bit pixel art, retro video game sprite style"),
    "low-poly": ("low poly 3D", "low poly 3D render, geometric facets, minimal colors"),
    "isometric": ("isometric 3D", "isometric 3D illustration, miniature world, clean soft lighting"),
    "vector": ("flat vector / logo-type", "flat vector illustration, clean shapes, minimal, graphic design"),
    "paper-cut": ("paper craft", "layered paper cut art, depth, soft shadows, handmade"),
    "stained-glass": ("stained glass", "stained glass window art, glowing colored glass, lead lines"),
    # Indian / devotional
    "devotional": ("bhakti painting", "divine Indian devotional painting, glowing halo, ornate gold details, spiritual light"),
    "raja-ravi-varma": ("Ravi Varma jaisa classic Indian", "Raja Ravi Varma inspired classical Indian oil painting, realistic, rich jewellery and silk"),
    "madhubani": ("Madhubani folk art", "Madhubani folk painting, intricate line patterns, natural colors"),
    "mughal-miniature": ("Mughal miniature", "Mughal miniature painting, fine detail, gold border, flat perspective"),
    "tanjore": ("Tanjore painting", "Tanjore painting, gold foil, gems, rich red and green, divine figure"),
    "warli": ("Warli tribal art", "Warli tribal art, white stick figures on terracotta background"),
    "amar-chitra-katha": ("purani Indian comic", "vintage Indian mythology comic book illustration, bold colors, classic 1980s print"),
    # sci-fi / design
    "cyberpunk": ("neon future city", "cyberpunk, neon lights, rainy night, futuristic city, high tech"),
    "sci-fi": ("science fiction", "epic science fiction concept art, futuristic technology, volumetric light"),
    "fantasy": ("magic duniya", "epic fantasy art, magical atmosphere, highly detailed, dramatic sky"),
    "steampunk": ("steampunk", "steampunk, brass gears, victorian machinery, warm sepia tones"),
    "concept-art": ("movie concept art", "professional movie concept art, matte painting, highly detailed"),
    "armor-design": ("suit/armor design (Iron-Man type)", "high-tech powered armor suit design, concept art, front side and back view turnaround, "
                     "panel lines, glowing arc reactor, metallic paint, design sheet with callouts, white background"),
    "character-sheet": ("character design sheet", "character design sheet, front side back views, expressions, color palette, white background"),
    "blueprint": ("blueprint", "technical blueprint drawing, white lines on blue paper, measurements, schematic"),
    "hologram": ("hologram", "glowing blue hologram projection, translucent, sci-fi HUD lines, dark background"),
    "logo": ("logo design", "minimal modern logo design, vector, flat, centered, plain background, no text"),
    "poster": ("movie poster", "dramatic movie poster composition, epic lighting, title space at top"),
    "thumbnail": ("YouTube thumbnail", "YouTube thumbnail, bold high contrast, expressive face, vibrant, clear subject, space for text"),
    "3d-render": ("3D render", "octane render, 3D, physically based materials, studio lighting, ultra detailed"),
    "neon": ("neon glow", "neon glow art, dark background, vivid glowing lines"),
    "horror": ("dark / horror", "dark horror atmosphere, fog, eerie lighting, unsettling"),
    "minimal": ("minimal", "minimalist, lots of negative space, simple shapes, calm colors"),
}


def _style(name):
    """Find a preset by name or close words ('ghibli', 'iron man suit', 'pixar')."""
    import difflib
    if not name:
        return "", ""
    k = name.lower().strip().replace(" ", "-").replace("_", "-")
    alias = {"iron-man": "armor-design", "ironman": "armor-design", "suit": "armor-design", "armor": "armor-design",
             "armour": "armor-design", "pixar": "pixar-3d", "3d": "3d-render", "photo": "realistic", "real": "realistic",
             "studio-ghibli": "ghibli", "bhakti": "devotional", "god": "devotional", "painting": "oil-painting",
             "pencil": "sketch", "bw": "black-white", "8bit": "pixel-art", "pixel": "pixel-art", "film": "cinematic"}
    for a, v in alias.items():
        if a in k:
            k = v
            break
    if k not in STYLES:
        near = difflib.get_close_matches(k, list(STYLES), n=1, cutoff=0.5) or [n for n in STYLES if k in n or n in k]
        if not near:
            return "", f"style '{name}' list mein nahi — prompt ke words se bana diya"
        k = near[0]
    return k, STYLES[k][1]


@tool("List OCEAN's IMAGE/VIDEO STYLES (anime, Ghibli, Pixar 3D, cinematic, realistic, devotional, Madhubani, "
      "Ravi Varma, cyberpunk, armor/suit design like Iron Man, character sheet, logo, thumbnail, pixel art …). Use when "
      "the owner asks 'kaun kaun se styles hain'. Any other style also works — just describe it in the prompt.",
      search=("str", "Filter word, optional", False))
def image_styles(search: str = ""):
    q = (search or "").lower()
    rows = [{"style": n, "looks": hint} for n, (hint, words) in STYLES.items()
            if not q or q in n or q in hint.lower() or q in words.lower()]
    return {"count": len(rows), "styles": rows,
            "how": "Bolo: '<style> style mein <cheez> banao'. List ke bahar ka koi bhi style bhi chalega."}


@tool("GENERATE an AI IMAGE from a description (free FLUX model) — photos, posters, characters (Krishna, Karna…), "
      "scenes, logos, backgrounds. Saved to Pictures/OCEAN AI and opened. Write a rich English prompt (subject, "
      "style, lighting, colours).",
      prompt=("str", "Detailed English description of the picture"),
      size=("str", "square | portrait (9:16 reel) | landscape (16:9 YouTube)", False), count=("int", "1-4 images", False),
      style=("str", "Optional style preset from image_styles (anime, ghibli, pixar-3d, cinematic, realistic, devotional, "
             "armor-design, character-sheet, logo, thumbnail, cyberpunk…)", False))
def generate_image(prompt: str, size: str = "square", count: int = 1, style: str = ""):
    w, h = SIZES.get((size or "square").lower(), (1024, 1024))
    sname, words = _style(style)
    note = words if not sname else ""
    if sname:
        prompt = f"{prompt}, {words}"
    pics, _ = _folders()
    out = pics / "OCEAN AI"
    out.mkdir(parents=True, exist_ok=True)
    saved, errs = [], []
    state = {}
    for i in range(max(1, min(int(count or 1), 4))):
        try:
            p = out / (re.sub(r"[^\w]+", "_", prompt)[:40] + time.strftime("_%H%M%S") + f"_{i}.png")
            _make_image(prompt, w, h, state).save(p)
            saved.append(str(p))
        except Exception as e:
            errs.append(str(e)[:160])
    errs += state.get("errs", [])
    if not saved:
        return {"error": "image model busy / quota over — thodi der baad", "details": errs[-2:]}
    os.startfile(saved[0])
    out = {"images": saved, "size": f"{w}x{h}"}
    if sname:
        out["style"] = sname
    if note:
        out["note"] = note
    if state.get("engine"):
        out["engine"] = "backup (FLUX free quota over for today)"
    return out


def _video_job(prompt, image, seconds):
    try:
        from gradio_client import Client, handle_file
        if not image:
            bus.emit("toast", text="🎬 pehle image bana rahi hoon…")
            first = Path(DATA_DIR) / "genvideo_first.png"
            _make_image(prompt + ", cinematic, highly detailed", 768, 1344).save(first)
            image = str(first)
        bus.emit("toast", text="🎬 video ban raha hai (1-3 min)…")
        c = Client("zerogpu-aoti/wan2-2-fp8da-aoti-faster", verbose=False, token=_hf() or None)
        r = c.predict(input_image=handle_file(str(image)), prompt=prompt, steps=6,
                      duration_seconds=float(max(2.0, min(seconds, 5.0))), guidance_scale=1, guidance_scale_2=1,
                      seed=7, randomize_seed=True, api_name="/generate_video")
        vid = r[0]["video"] if isinstance(r[0], dict) else r[0]
        _, vids = _folders()
        out = vids / "OCEAN AI"
        out.mkdir(parents=True, exist_ok=True)
        p = out / (re.sub(r"[^\w]+", "_", prompt)[:40] + time.strftime("_%H%M%S.mp4"))
        shutil.copy(vid, p)
        os.startfile(str(p))
        JOB["result"] = {"video": str(p)}
        bus.emit("system_say", text=f"(System: generate_video finished: {p}. Tell the owner it's ready and open.)")
    except Exception as e:
        log.exception("generate_video")
        msg = str(e)[:300]
        JOB["result"] = {"error": msg}
        hint = (" The free daily GPU quota is probably used up — a free Hugging Face token in ~/.ocean/hf_token.txt "
                "gives more." if "quota" in msg.lower() or "gpu" in msg.lower() else "")
        bus.emit("system_say", text=f"(System: generate_video failed: {msg}.{hint} Tell the owner briefly.)")
    finally:
        JOB["running"] = False


@tool("GENERATE a short AI VIDEO clip (2-5 s, 9:16) with the free Wan 2.2 model: from a text description (OCEAN "
      "first makes an image) or by animating a photo/image file. Runs in the background (1-3 min); saved to "
      "Videos/OCEAN AI and opened. Free quota ≈ a few clips per day.",
      prompt=("str", "What should happen / move in the video (English, detailed)"),
      image=("str", "Optional path of an image to animate", False), seconds=("int", "2-5 seconds", False),
      style=("str", "Optional style preset (anime, ghibli, pixar-3d, cinematic, devotional, cyberpunk…)", False))
def generate_video(prompt: str, image: str = "", seconds: int = 4, style: str = ""):
    sname, words = _style(style)
    if sname:
        prompt = f"{prompt}, {words}"
    if JOB["running"]:
        return {"busy": JOB["what"]}
    if image and not Path(image).exists():
        return {"error": f"image not found: {image}"}
    JOB.update(running=True, what=prompt[:80], result=None, started=time.time())
    threading.Thread(target=_video_job, args=(prompt, image, seconds or 4), daemon=True, name="genvideo").start()
    return {"started": True, "note": "Tell the owner the clip is being made (1-3 min) and you'll say when it's ready."}
