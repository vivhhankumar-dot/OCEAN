"""WEBSITE STUDIO — OCEAN's own website maker (free Gemini): writes a complete, beautiful
website (glassmorphism / 3D / animated / modern), then LOOKS at it (renders desktop + mobile screenshots with Edge
and reviews them with vision), fixes what looks wrong, opens it, and can give a shareable internet link."""
import re
import socket
import subprocess
import threading
import time
from pathlib import Path

from ..core import tool, log, bus

EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]
SHARES = {}

DESIGN = """You are a world-class web designer + front-end engineer (Awwwards level). Build the COMPLETE website as ONE
self-contained index.html (inline <style> and <script>; Google Fonts and these CDNs are allowed: cdnjs, jsdelivr,
unpkg). Requirements:
- Real, specific content written for this brief (names, sections, texts, prices/specs if relevant). NO lorem ipsum.
- Look: {style}. Modern, premium, consistent design tokens (CSS variables), fluid typography (clamp), generous spacing.
- Glass UI where it fits: translucent cards with backdrop-filter: blur(), soft borders rgba(255,255,255,.18), layered
  gradient-mesh / animated blob background, subtle noise, depth shadows, hover lift + glow.
- Sticky glass navbar with smooth-scroll links + mobile hamburger menu; hero with big animated headline, CTA buttons;
  then the sections the brief needs (features/cards grid, gallery/products, about, testimonials, FAQ, contact form
  with mailto: or a fake-submit toast, footer with links/address).
- Motion: scroll-reveal (IntersectionObserver), smooth hover transitions, one tasteful hero animation; respect
  prefers-reduced-motion.
- Images: NEVER random/unrelated stock photos. Products and devices (phones, laptops, gadgets, cars, food items…) are
  DRAWN with CSS/SVG mockups (e.g. a phone: rounded body, notch, gradient screen in the brand colour, brand + model
  text on the screen, soft reflection) — consistent and beautiful. Use https://picsum.photos only for generic
  atmosphere backgrounds where any photo works. Icons: inline SVG.
- Phone layout: nothing may be wider than the screen — no fixed px widths/min-widths on big elements, use max-width:100%,
  flex-wrap / grid auto-fit, long words wrap (overflow-wrap:anywhere for headings).
- Fully responsive (looks perfect at 390px phone and 1440px desktop), accessible (contrast, alt, labels), no console errors.
Output ONLY the full HTML document, nothing else."""


SAFE = "<style>html,body{max-width:100%;overflow-x:clip}img,svg,video{max-width:100%;height:auto}</style>"


def _safe(html):
    """Decorative layers (blobs, glows) must never make the page wider than the phone screen."""
    if "overflow-x:clip" in html:
        return html
    return html.replace("</head>", SAFE + "</head>", 1) if "</head>" in html else SAFE + html


def _gen(prompt, tokens=30000):
    from .computer import generate
    r = generate(prompt, fast=False, max_output_tokens=tokens, temperature=0.7)
    t = (r.text or "").strip()
    m = re.search(r"```(?:html)?\s*(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    i = t.lower().find("<!doctype")
    return t[i:] if i >= 0 else t


def _shot(html_path, w, h):
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        return None
    out = html_path.with_name(f"_shot_{w}.png")
    subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={w},{h}",
                    "--virtual-time-budget=6000", f"--screenshot={out}", html_path.as_uri()],
                   timeout=90, capture_output=True, creationflags=0x08000000)
    return out if out.exists() else None


def _review(html_path):
    """Look at the rendered site (desktop + phone) and list concrete visual problems (or 'OK')."""
    from .computer import _vision
    from PIL import Image
    import io
    shots = [s for s in (_shot(html_path, 1440, 2200), _shot(html_path, 390, 1700)) if s]
    if not shots:
        return ""
    ims = [Image.open(s).convert("RGB") for s in shots]
    ims[1] = ims[1].resize((int(ims[1].width * ims[0].height / ims[1].height), ims[0].height))
    canvas = Image.new("RGB", (ims[0].width + ims[1].width + 20, ims[0].height), "white")
    canvas.paste(ims[0], (0, 0))
    canvas.paste(ims[1], (ims[0].width + 20, 0))
    canvas.thumbnail((1800, 1400))
    b = io.BytesIO()
    canvas.save(b, "JPEG", quality=80)
    for s in shots:
        s.unlink(missing_ok=True)
    crit = _vision("These are screenshots of a website (left: desktop, right: phone). As a strict senior designer, "
                   "list up to 8 CONCRETE visual problems to fix: photos that don't match the business (e.g. bridges or "
                   "forests on a phone shop), text or buttons CUT OFF at the right edge on the phone, overlapping text, "
                   "bad contrast, ugly spacing, invisible or empty elements, missing content. If it already looks "
                   "premium and correct, answer exactly: OK", b.getvalue()) or ""
    pw = _phone_width(html_path)
    if pw and (pw[0] > 4 or pw[1]):
        extra = (f"PHONE OVERFLOW: on a narrow phone screen the page is {pw[0]}px wider than the screen and these texts "
                 f"are cut off: {pw[1] or '-'}. Make them fluid (max-width:100%, no fixed widths/min-widths, wrap).")
        crit = extra if crit.strip().upper().startswith("OK") else crit + "\n" + extra
    return crit


def _phone_width(html_path):
    """Real page width at a 390 px phone screen (Edge headless). > 400 means things are cut off at the right."""
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        return None
    probe = html_path.with_name("_probe.html")
    html = html_path.read_text(encoding="utf-8")
    # Edge's desktop window can't be narrower than ~480 px, so compare against the real window width and count only
    # visible text that is partly cut (fully off-screen things are hidden mobile menus — fine)
    js = ("<script>addEventListener('load',()=>setTimeout(()=>{const V=innerWidth,W=document.documentElement.scrollWidth;"
          "let w=[];document.querySelectorAll('h1,h2,h3,p,a,button,img,li,span').forEach(e=>{const r=e.getBoundingClientRect(),"
          "c=getComputedStyle(e);if(r.width>0&&r.left<V-4&&r.right>V+2&&c.visibility!=='hidden'&&c.display!=='none')"
          "w.push((e.textContent||e.tagName).trim().slice(0,24))});"
          "document.title='PW:'+(W>V+2?W:V)+':'+V+':'+[...new Set(w)].slice(0,8).join('|')},800))</script>")
    probe.write_text(html.replace("</body>", js + "</body>"), encoding="utf-8")
    r = subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--window-size=390,844", "--virtual-time-budget=4000",
                        "--dump-dom", probe.as_uri()], capture_output=True, text=True, errors="replace", timeout=90,
                       creationflags=0x08000000)
    probe.unlink(missing_ok=True)
    m = re.search(r"PW:(\d+):(\d+):([^<]*)</title>", r.stdout or "")
    if not m:
        return None
    width, view, cut = int(m.group(1)), int(m.group(2)), m.group(3)
    return (width - view, cut)                       # overflow in px beyond the window, + cut texts


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _share(folder):
    """Serve the folder locally and give a public https link (free Cloudflare quick tunnel)."""
    from .tunnel import EXE
    if not EXE.exists():
        return None
    import sys
    port = _free_port()
    py = Path.home() / ".ocean-venv" / "Scripts" / "python.exe"
    srv = subprocess.Popen([str(py if py.exists() else sys.executable), "-m", "http.server", str(port), "--bind",
                            "127.0.0.1", "--directory", str(folder)], creationflags=0x08000000,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    tun = subprocess.Popen([str(EXE), "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{port}"],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace",
                           creationflags=0x08000000)
    url = None
    end = time.time() + 40
    while time.time() < end:
        line = tun.stdout.readline()
        m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line or "")
        if m:
            url = m.group(0)
            break
    SHARES[str(folder)] = (srv, tun, url)
    threading.Thread(target=lambda: [None for _ in tun.stdout], daemon=True).start()   # keep the pipe drained
    return url


@tool("WEBSITE STUDIO: build a stunning complete website by yourself (free) — glassmorphism, "
      "3D-looking, animated, modern, for any purpose (shop, portfolio, business, landing page, event, fan page…). "
      "OCEAN writes it, renders it on desktop + phone, reviews the screenshots and fixes problems, saves it, opens it "
      "in the browser, and with share=true gives a public link anyone can open. Takes about 1-3 minutes.",
      brief=("str", "What the website is for + everything to include (business name, products, address, sections…)"),
      name=("str", "Short project/site name", False),
      style=("str", "Look, e.g. 'glassmorphism dark neon', 'clean white Apple-like', 'luxury gold', '3D futuristic'",
             False),
      share=("bool", "true = also make a public internet link", False),
      polish=("int", "Review-and-fix rounds (default 1, max 2)", False))
def website_studio(brief: str, name: str = "", style: str = "glassmorphism, dark premium, neon accents",
                   share: bool = False, polish: int = 1):
    t0 = time.time()
    slug = re.sub(r"[^\w\- ]+", "", name or brief[:40]).strip().replace(" ", "-")[:40] or "website"
    root = Path.home() / "OneDrive" / "Desktop"
    base = next((root / d for d in ("OCEAN-Projects", "FRIDAY-Projects") if (root / d).exists()), root / "OCEAN-Projects")
    folder = base / slug
    folder.mkdir(parents=True, exist_ok=True)
    page = folder / "index.html"
    bus.emit("toast", text=f"🌐 Website Studio: designing '{slug}'…")
    html = _gen(DESIGN.format(style=style) + f"\n\nBRIEF:\n{brief}\n")
    if "<html" not in html.lower():
        return {"error": "The designer didn't return a web page — try again in a moment (Gemini busy)."}
    html = _safe(html)
    page.write_text(html, encoding="utf-8")
    notes = []
    for _ in range(max(0, min(int(polish or 1), 2))):
        try:
            crit = _review(page).strip()
        except Exception as e:
            log.warning("site review: %s", e)
            break
        if not crit or crit.upper().startswith("OK"):
            notes.append("review: looks good")
            break
        notes.append(crit[:400])
        bus.emit("toast", text="🛠 Website Studio: fixing what didn't look right…")
        fixed = _gen("Here is a website's full HTML and a designer's review of how it currently LOOKS. Fix every "
                     "problem while keeping all content and the overall design. Return ONLY the complete corrected HTML "
                     f"document.\n\nREVIEW:\n{crit}\n\nHTML:\n{html}")
        if "<html" in fixed.lower() and len(fixed) > len(html) * 0.6:
            html = _safe(fixed)
            page.write_text(html, encoding="utf-8")
    import webbrowser
    webbrowser.open(page.as_uri())
    out = {"built": True, "folder": str(folder), "file": str(page), "seconds": round(time.time() - t0),
           "size_kb": round(len(html) / 1024), "review": notes}
    if share:
        url = _share(folder)
        out["link"] = url or "couldn't make a public link (cloudflared missing or offline)"
    try:
        from ..recent import record
        record("website", f"'{slug}' ({style})", str(page), out.get("link", ""))
        from .docs import LAST
        LAST.append(page)
    except Exception:
        pass
    return out
