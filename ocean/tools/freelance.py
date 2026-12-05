"""OCEAN Freelance + YouTube desk — the owner's side-business helpers (Gemini only, free).

* freelance_proposal — Upwork / Fiverr / LinkedIn proposal for a job post, in the owner's voice.
* freelance_gig      — a complete Fiverr gig (title, description, 3 packages, tags, FAQ, requirements).
* make_invoice       — a clean PDF invoice (HTML -> PDF with the laptop's Edge, no paid library).
* youtube_package    — full YouTube pack for one idea: 3 titles, script (with retention beats), description with
                       chapters, tags, thumbnail text + brief, pinned comment — uses the yt-* skill playbooks.
Text results are SHOWN on screen and saved only when the owner says "save it" (his rule). Invoices are files he asked for.
"""
import datetime as dt
import html
import json
import os
import re
import subprocess
from pathlib import Path

from ..config import CFG
from ..core import tool, log

NOWIN = 0x08000000

OWNER_PROFILE = (CFG.get("owner_profile") or "Owner: creator & developer (set owner_profile in ~/.ocean/config.json: skills, channels, niche).")


def _gen(prompt, temp=0.8):
    from .computer import generate
    return (generate(prompt, CFG.get("code_model", CFG["text_model"]), fast=False, temperature=temp).text or "").strip()


def _show(kind, topic, text, sub="Freelance"):
    from .files import known_folders
    from .outputs import offer
    offer(kind, topic, text, known_folders().get("documents", Path.home()) / "OCEAN" / sub)


def _skill(name):
    try:
        from .creative import _skills
        p = _skills().get(name)
        return p.read_text(encoding="utf-8", errors="ignore")[:20000] if p else ""
    except Exception:
        return ""


@tool("Write a winning FREELANCE PROPOSAL / cover letter for a job post (Upwork, Fiverr buyer request, LinkedIn, "
      "email). Short, specific, proves skill, asks a smart question, clear price/time if given.",
      job_post=("str", "The client's job post text (or a summary of it)"),
      price=("str", "Optional price / rate to quote", False), extra=("str", "Optional: portfolio links, notes", False))
def freelance_proposal(job_post: str, price: str = "", extra: str = ""):
    p = f"""{OWNER_PROFILE}
Write a freelance proposal for this job. Rules: 120-180 words, first line hooks with THEIR problem (not 'Hi, I am…'),
2-3 concrete steps of how I'll do it, one relevant proof/example, {('quote ' + price) if price else 'suggest a fair price & timeline'},
end with one smart question. Natural, confident English, no buzzwords, no fake claims. {extra}
Then give 2 shorter variants (60-80 words). JOB POST:
{job_post}"""
    out = _gen(p)
    _show("proposal", job_post[:50], out)
    return {"proposal": out[:4000], "saved": False}


@tool("Create a complete FIVERR GIG for a service: SEO title, description, 3 packages (Basic/Standard/Premium with "
      "price, delivery, revisions), search tags, FAQ, buyer requirements, and gig image text ideas.",
      service=("str", "What you sell, e.g. 'YouTube Shorts editing with captions', 'AI voice-over in Hindi'"),
      price_range=("str", "Optional, e.g. '$10-$80' or '₹500-₹5000'", False))
def freelance_gig(service: str, price_range: str = ""):
    p = f"""{OWNER_PROFILE}
Create a complete Fiverr gig for: {service}. {('Price range: ' + price_range) if price_range else ''}
Give: 1) gig title (max 80 chars, starts 'I will'), 2) 5 search tags, 3) description (1200 chars max, scannable,
benefits first), 4) 3 packages table (name, what's included, price, delivery days, revisions), 5) 5 FAQs,
6) buyer requirements questions, 7) 3 gig-image headline ideas. Realistic beginner-friendly prices."""
    out = _gen(p)
    _show("fiverr gig", service[:50], out)
    return {"gig": out[:5000], "saved": False}


@tool("Make a professional PDF INVOICE for a freelance client (opens it; with email_to it is emailed WITH the PDF attached, then deleted). Items like 'Shorts editing x10 @ 500'.",
      client=("str", "Client name (and company/email if any)"),
      items=("list", "Lines like 'Video editing x4 @ 1500' or 'Thumbnail design - 800'"),
      currency=("str", "INR | USD | EUR (default INR)", False), note=("str", "Optional payment note (UPI / bank / due date)", False),
      email_to=("str", "If the owner said to EMAIL it: the address. OCEAN makes it, attaches it, sends it, then deletes it from the laptop (one step).", False),
      email_subject=("str", "Email subject (optional)", False))
def make_invoice(client: str, items: list, currency: str = "INR", note: str = "", email_to: str = "",
                 email_subject: str = ""):
    sym = {"INR": "₹", "USD": "$", "EUR": "€", "GBP": "£"}.get((currency or "INR").upper(), currency + " ")
    rows, total = [], 0.0
    for it in (items if isinstance(items, list) else [items]):
        s = str(it)
        m = re.match(r"\s*(.+?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*@\s*([\d,.]+)\s*$", s)
        if m:
            desc, qty, rate = m.group(1), float(m.group(2)), float(m.group(3).replace(",", ""))
        else:
            m = re.match(r"\s*(.+?)\s*[-:=]\s*([\d,.]+)\s*$", s)
            desc, qty, rate = (m.group(1), 1.0, float(m.group(2).replace(",", ""))) if m else (s, 1.0, 0.0)
        amt = qty * rate
        total += amt
        rows.append((desc, qty, rate, amt))
    no = "INV-" + dt.datetime.now().strftime("%Y%m%d-%H%M")
    today = dt.date.today().strftime("%d %b %Y")
    f = lambda x: f"{sym}{x:,.2f}"
    trs = "".join(f"<tr><td>{html.escape(d)}</td><td>{q:g}</td><td>{f(r)}</td><td>{f(a)}</td></tr>" for d, q, r, a in rows)
    page = f"""<!doctype html><meta charset="utf-8"><style>
body{{font-family:Segoe UI,Arial;margin:48px;color:#1b2330}} h1{{margin:0;font-size:34px;color:#0b6bcb}}
.top{{display:flex;justify-content:space-between}} table{{width:100%;border-collapse:collapse;margin-top:28px}}
th{{background:#0b6bcb;color:#fff;text-align:left;padding:10px}} td{{padding:10px;border-bottom:1px solid #e3e8ef}}
.tot{{text-align:right;font-size:22px;margin-top:18px;font-weight:700}} .muted{{color:#6b7684}}</style>
<div class="top"><div><h1>INVOICE</h1><div class="muted">{no}<br>Date: {today}</div></div>
<div style="text-align:right"><b>Bill to</b><br>{html.escape(client)}</div></div>
<table><tr><th>Description</th><th>Qty</th><th>Rate</th><th>Amount</th></tr>{trs}</table>
<div class="tot">Total: {f(total)}</div>
<p class="muted" style="margin-top:40px">{html.escape(note) if note else 'Thank you for your business!'}</p>"""
    from .files import known_folders
    d = known_folders().get("documents", Path.home()) / "OCEAN" / "Invoices"
    d.mkdir(parents=True, exist_ok=True)
    src = d / f"{no}.html"
    src.write_text(page, encoding="utf-8")
    pdf = d / f"{no}_{re.sub(r'[^\w]+', '_', client)[:30]}.pdf"
    edge = next((p for p in (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
                             r"C:\Program Files\Microsoft\Edge\Application\msedge.exe") if os.path.exists(p)), None)
    if edge:
        subprocess.run([edge, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={pdf}",
                        src.as_uri()], capture_output=True, timeout=90, creationflags=NOWIN)
    out = pdf if pdf.exists() else src
    if pdf.exists():
        src.unlink(missing_ok=True)
    res = {"invoice": str(out), "total": f(total), "items": len(rows)}
    if email_to:                                   # make -> attach -> send -> delete (owner's rule)
        from .mail import email_made_file
        res.update(email_made_file(str(out), email_to, email_subject or f"Invoice {no} — {client}",
                                   f"Hi,\n\nPlease find invoice {no} attached. Total: {f(total)}.\n\nThank you!"))
        return res
    os.startfile(str(out))
    return res


@tool("Full YOUTUBE PACKAGE for one video idea (long video or Short): 3 click-worthy titles, the complete script with "
      "hook + retention beats, description with chapters, tags, thumbnail text + design brief, pinned comment. Uses "
      "the YouTube skill playbooks (yt-script, yt-seo, yt-package, yt-chapters).",
      idea=("str", "The video idea / topic"), kind=("str", "long | short (default long)", False),
      language=("str", "Hindi | Hinglish | English (default Hinglish)", False),
      channel=("str", "Optional channel/niche, e.g. 'Tech Explained'", False))
def youtube_package(idea: str, kind: str = "long", language: str = "Hinglish", channel: str = ""):
    guides = "\n\n".join(f"=== SKILL {n} ===\n{_skill(n)[:9000]}" for n in ("yt-script", "yt-seo", "yt-package")
                         if _skill(n))
    p = f"""You are a top YouTube strategist + scriptwriter. Follow these playbooks where useful:
{guides}

Make a COMPLETE package for a {('YouTube Short (40-55 s)' if (kind or '').lower().startswith('s') else 'long YouTube video (8-12 min)')}
in {language or 'Hinglish'}. Channel/niche: {channel or 'general'}. IDEA: {idea}
Sections (markdown):
1. 3 TITLES (scored /10, pick one)  2. THUMBNAIL: 2-4 word text + visual brief  3. HOOK (first 15 s, word for word)
4. FULL SCRIPT with [B-ROLL]/[ON-SCREEN] cues and retention beats marked  5. DESCRIPTION (first 2 lines SEO) +
CHAPTERS with timestamps  6. TAGS (15)  7. PINNED COMMENT  8. 3 Shorts to cut from it (if long)."""
    out = _gen(p, 0.85)
    _show("youtube package", idea[:50], out, "YouTube")
    return {"package": out[:7000], "saved": False}
