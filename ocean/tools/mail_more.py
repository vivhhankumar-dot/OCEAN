"""More Gmail powers for OCEAN (owner's rule: no confirmation for mail): summarise one email or the whole inbox
in simple words, save drafts, forward, download attachments. Uses the connected Google account (gapi)."""
import base64
import re
from email.message import EmailMessage
from pathlib import Path

from ..core import tool
from . import gapi, gmail

API = gmail.API


def _need():
    if not gapi.connected():
        raise RuntimeError("Google isn't connected — call google_connect first.")


@tool("Read emails and SUMMARISE them for the owner in simple words ('Boss, is email mein ye likha hai…'): one email "
      "by id, or the latest / unread ones (optionally a Gmail search like 'from:amazon' or 'newer_than:1d'). Gives "
      "who sent it, what they want, important dates/amounts/links, and what the owner should do.",
      id=("str", "One email id (from email_inbox) — or leave empty to summarise several", False),
      query=("str", "Gmail search for several, e.g. 'is:unread', 'from:bank newer_than:7d'", False),
      limit=("int", "How many emails when summarising several (default 6)", False),
      language=("str", "Hinglish / Hindi / English (default Hinglish)", False))
def email_summary(id: str = "", query: str = "", limit: int = 6, language: str = "Hinglish"):
    _need()
    from .computer import generate
    if id:
        mails = [gmail.read(id)]
    else:
        q = query or "in:inbox is:unread"
        ids = gapi.call("GET", API + "/messages", params={"q": q, "maxResults": int(limit or 6)}).get("messages", [])
        mails = [gmail.read(m["id"]) for m in ids]
    if not mails:
        return {"summary": "Koi email nahi mila." if language != "English" else "No emails found."}
    blob = "\n\n".join(f"[{i + 1}] FROM: {m['from']}\nSUBJECT: {m['subject']}\nDATE: {m['date']}\n"
                       f"ATTACHMENTS: {', '.join(m['attachments']) or 'none'}\nBODY:\n{m['body'][:3500]}"
                       for i, m in enumerate(mails))
    from ..config import CFG
    who = CFG.get("user_name") or "Boss"
    prompt = (f"Summarise these emails for the owner in {language}, warmly, like OCEAN (a female personal assistant) "
              f"talking to her owner — address him as '{who}' (he is male; never 'ma'am'). For each email: who sent it, what it is about / what they want, important dates, amounts, OTP-free "
              "key info and links, and what the owner should do (if anything). Mark anything urgent or suspicious "
              "(phishing, fake prizes, password requests). Keep it short — 2-4 lines per email. Never invent details.\n\n"
              + blob)
    text = (generate(prompt, fast=True, max_output_tokens=3000).text or "").strip()
    return {"summary": text, "count": len(mails), "ids": [m["id"] for m in mails]}


@tool("Save an email as a Gmail DRAFT (not sent) — the owner can send it later from Gmail, or you can send it. "
      "Supports the same styles, writer brain (brief + pages) and attachments as email_send.",
      to=("str", "Recipient(s)", False), subject=("str", "Subject"), body=("str", "Text (light markdown)", False),
      brief=("str", "Instead of body: what it should say — the writer brain writes it", False),
      pages=("str", "Length in pages with brief", False),
      style=("str", "Any of the 100 styles (default designed)", False),
      attachments=("list", "['last'] = document just made, or file paths", False))
def email_draft(subject: str, to: str = "", body: str = "", brief: str = "", pages: str = "", style: str = "designed",
                attachments: list = None):
    _need()
    from .styles import pick
    from .docs import resolve
    style = pick(style)
    if brief and not body:
        from .writer import write
        pg = float(re.findall(r"[\d.]+", str(pages))[0]) if re.findall(r"[\d.]+", str(pages)) else 0.6
        body = write("email", brief, pg, style, "English", to=to)
    msg = EmailMessage()
    if to:
        msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    msg.add_alternative(gmail.designed_html(subject, body, style=style), subtype="html")
    import mimetypes
    for a in attachments or []:
        p = resolve(a)
        if not p:
            return {"error": f"Attachment not found: {a}"}
        ctype = (mimetypes.guess_type(str(p))[0] or "application/octet-stream").split("/", 1)
        msg.add_attachment(p.read_bytes(), maintype=ctype[0], subtype=ctype[1], filename=p.name)
    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode()
    r = gapi.call("POST", API + "/drafts", json={"message": {"raw": raw}})
    return {"draft_saved": True, "draft_id": r.get("id"), "subject": subject, "to": to or "(not set)"}


@tool("Forward an email (by id) to someone, optionally with a short note on top. Sends directly when the owner asked.",
      id=("str", "Email id"), to=("str", "Forward to (email address)"), note=("str", "Optional note on top", False))
def email_forward(id: str, to: str, note: str = ""):
    _need()
    m = gmail.read(id)
    body = (note + "\n\n" if note else "") + (f"---------- Forwarded message ----------\nFrom: {m['from']}\n"
                                              f"Date: {m['date']}\nSubject: {m['subject']}\n\n{m['body']}")
    files = email_attachments(id).get("saved", [])
    subj = m["subject"] if m["subject"].lower().startswith("fwd") else "Fwd: " + m["subject"]
    return gmail.send(to, subj, body, attachments=files, design=False)


@tool("Download the attachments of an email (by id) to Downloads/OCEAN Mail and return their paths.",
      id=("str", "Email id"))
def email_attachments(id: str):
    _need()
    d = gapi.call("GET", API + f"/messages/{id}", params={"format": "full"})
    out = Path.home() / "Downloads" / "OCEAN Mail"
    saved = []

    def walk(p):
        fn = p.get("filename")
        aid = (p.get("body") or {}).get("attachmentId")
        if fn and aid:
            data = gapi.call("GET", API + f"/messages/{id}/attachments/{aid}")["data"]
            out.mkdir(parents=True, exist_ok=True)
            f = out / re.sub(r'[\\/:*?"<>|]+', "_", fn)
            f.write_bytes(base64.urlsafe_b64decode(data + "=="))
            saved.append(str(f))
        for c in p.get("parts", []) or []:
            walk(c)
    walk(d.get("payload", {}))
    return {"saved": saved, "folder": str(out)}


@tool("List the owner's Gmail drafts (subject, to), or send / delete one draft by its id.",
      action=("str", "list / send / delete", False, ["list", "send", "delete"]), draft_id=("str", "Draft id", False))
def email_drafts(action: str = "list", draft_id: str = ""):
    _need()
    if action == "send" and draft_id:
        r = gapi.call("POST", API + "/drafts/send", json={"id": draft_id})
        return {"sent": True, "id": r.get("id")}
    if action == "delete" and draft_id:
        gapi.call("DELETE", API + f"/drafts/{draft_id}")
        return {"deleted_draft": draft_id}
    r = gapi.call("GET", API + "/drafts", params={"maxResults": 15}).get("drafts", [])
    out = []
    for d in r:
        m = gapi.call("GET", API + f"/drafts/{d['id']}", params={"format": "metadata"})["message"]
        h = {x["name"]: x["value"] for x in m.get("payload", {}).get("headers", [])}
        out.append({"draft_id": d["id"], "to": h.get("To", ""), "subject": h.get("Subject", "")})
    return {"drafts": out}
