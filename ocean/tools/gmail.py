"""Gmail backend over the Gmail API (used by the email_* tools when the Google account is connected through gapi).
Also builds beautifully designed HTML emails from plain text / light markdown."""
import base64
import html as H
import mimetypes
import re
from email.message import EmailMessage
from email.utils import parseaddr
from pathlib import Path

from . import gapi

API = "https://gmail.googleapis.com/gmail/v1/users/me"


def _hdr(msg, name):
    for h in msg.get("payload", {}).get("headers", []):
        if h["name"].lower() == name.lower():
            return h["value"]
    return ""


def _text(payload, limit=6000):
    def walk(p):
        yield p
        for c in p.get("parts", []) or []:
            yield from walk(c)
    parts = list(walk(payload))
    for want in ("text/plain", "text/html"):
        for p in parts:
            if p.get("mimeType") == want and p.get("body", {}).get("data"):
                t = base64.urlsafe_b64decode(p["body"]["data"] + "==").decode("utf-8", "replace")
                if want == "text/html":
                    t = re.sub(r"(?is)<(script|style).*?</\1>", "", t)
                    t = H.unescape(re.sub(r"<br\s*/?>|</p>|</div>", "\n", t))
                    t = re.sub(r"<[^>]+>", " ", t)
                return re.sub(r"\n\s*\n+", "\n\n", re.sub(r"[ \t]+", " ", t)).strip()[:limit]
    return ""


def inbox(unread_only=True, query="", limit=8):
    q = " ".join(x for x in ["in:inbox", "is:unread" if unread_only else "", query or ""] if x)
    ids = gapi.call("GET", API + "/messages", params={"q": q, "maxResults": int(limit)}).get("messages", [])
    out = []
    for m in ids:
        d = gapi.call("GET", API + f"/messages/{m['id']}", params={"format": "metadata",
                                                                    "metadataHeaders": ["From", "Subject", "Date"]})
        out.append({"id": m["id"], "from": _hdr(d, "From"), "subject": _hdr(d, "Subject"), "date": _hdr(d, "Date"),
                    "preview": H.unescape(d.get("snippet", ""))[:160], "unread": "UNREAD" in d.get("labelIds", [])})
    return {"count": len(out), "emails": out, "query": q}


def read(id):
    d = gapi.call("GET", API + f"/messages/{id}", params={"format": "full"})
    if "UNREAD" in d.get("labelIds", []):
        gapi.call("POST", API + f"/messages/{id}/modify", json={"removeLabelIds": ["UNREAD"]})
    atts = []

    def walk(p):
        if p.get("filename"):
            atts.append(p["filename"])
        for c in p.get("parts", []) or []:
            walk(c)
    walk(d.get("payload", {}))
    return {"id": id, "from": _hdr(d, "From"), "to": _hdr(d, "To"), "subject": _hdr(d, "Subject"),
            "date": _hdr(d, "Date"), "body": _text(d.get("payload", {})), "attachments": atts}


# ------------------------------------------------------------------ designed HTML email
THEMES = {
    # accent, tint, header band, band fallback colour, title colour, heading font, ornament, frame colour, page bg
    "simple":     ("#111827", "#f3f4f6", "#ffffff", "#ffffff", "#111827", "Segoe UI,Arial,sans-serif", "", "#e5e7eb", "#ffffff"),
    "designed":   ("#4f46e5", "#eef2ff", "linear-gradient(120deg,#06b6d4 0%,#6366f1 55%,#d946ef 100%)", "#6366f1",
                   "#ffffff", "Segoe UI,Arial,sans-serif", "", "#e2e8f0", "#eef4fb"),
    "decorative": ("#c026d3", "#fdf4ff", "linear-gradient(120deg,#f59e0b 0%,#ec4899 50%,#8b5cf6 100%)", "#ec4899",
                   "#ffffff", "Georgia,Segoe UI,serif", "✦ ❀ ✦", "#f0abfc", "#fff7ed"),
    "elegant":    ("#a16207", "#fefce8", "linear-gradient(120deg,#111827 0%,#1f2937 60%,#374151 100%)", "#1f2937",
                   "#facc15", "Georgia,'Times New Roman',serif", "❦ ❦ ❦", "#d4af37", "#faf7f0"),
    "modern":     ("#0ea5e9", "#f0f9ff", "#0f172a", "#0f172a", "#38bdf8", "'Segoe UI Semibold','Segoe UI',Arial,sans-serif",
                   "", "#0f172a", "#e2e8f0"),
    "ocean":      ("#0369a1", "#e0f2fe", "linear-gradient(120deg,#22d3ee 0%,#0284c7 55%,#1e3a8a 100%)", "#0284c7",
                   "#ffffff", "Segoe UI,Arial,sans-serif", "〰 🌊 〰", "#7dd3fc", "#ecfeff"),
}
from .styles import themes as _more, pick as _pick
THEMES.update(_more())
STYLES = list(THEMES)
ACCENT = {k: v[0] for k, v in THEMES.items()}


def _inline(text):
    t = H.escape(text)
    t = re.sub(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", r'<a href="\2" style="color:#0e7490;font-weight:600">\1</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    t = re.sub(r"(?<![\w*])\*(?!\*)(.+?)\*(?![\w*])", r"<i>\1</i>", t)
    t = re.sub(r'(?<!href=")(?<!">)(https?://[^\s<"]+)', r'<a href="\1" style="color:#0e7490">\1</a>', t)
    return t


def _md(body, style="designed"):
    """Email-safe HTML from light markdown: ## headings, **bold**, *italic*, - bullets, 1. lists, links,
    | tables |, > highlight boxes, --- dividers, [[Button text](url)] buttons. Emojis pass straight through."""
    acc = ACCENT.get(style, "#4f46e5")
    tint = THEMES.get(style, THEMES["designed"])[1]
    lines = body.strip().split("\n")
    out, lst, i = [], None, 0

    def close():
        nonlocal lst
        if lst:
            out.append(f"</{lst}>")
            lst = None
    while i < len(lines):
        raw = lines[i].rstrip()
        st = raw.strip()
        # table: consecutive lines with |
        if st.startswith("|") and st.count("|") >= 2:
            close()
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                r = lines[i].strip()
                if not re.match(r"^\|?\s*:?-{2,}", r):
                    rows.append([c.strip() for c in r.strip("|").split("|")])
                i += 1
            if rows:
                head = "".join(f'<th style="background:{acc};color:#fff;padding:9px 12px;text-align:left;'
                               f'font:600 13px Segoe UI,Arial,sans-serif">{_inline(c)}</th>' for c in rows[0])
                body_rows = ""
                for k, r in enumerate(rows[1:]):
                    bg = tint if k % 2 else "#ffffff"
                    body_rows += "<tr>" + "".join(
                        f'<td style="padding:9px 12px;border-bottom:1px solid #e5e7eb;background:{bg};'
                        f'font:14px Segoe UI,Arial,sans-serif">{_inline(c)}</td>' for c in r) + "</tr>"
                out.append(f'<table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="border-collapse:'
                           f'collapse;margin:12px 0 18px;border-radius:10px;overflow:hidden;border:1px solid #e5e7eb">'
                           f'<tr>{head}</tr>{body_rows}</table>')
            continue
        m_btn = re.match(r"^\[\[(.+?)\]\((https?://[^)\s]+)\)\]$", st)
        m_ul, m_ol = re.match(r"^[-•]\s+(.*)", st), re.match(r"^\d+[.)]\s+(.*)", st)
        kind = "ul" if m_ul else "ol" if m_ol else None
        if lst and kind != lst:
            close()
        if m_btn:
            out.append(f'<div style="margin:16px 0"><a href="{m_btn.group(2)}" style="display:inline-block;background:{acc};'
                       f'color:#ffffff;text-decoration:none;font:600 14px Segoe UI,Arial,sans-serif;padding:11px 22px;'
                       f'border-radius:999px">{H.escape(m_btn.group(1))}</a></div>')
        elif kind:
            if not lst:
                out.append(f'<{kind} style="margin:6px 0 14px 20px;padding:0">')
                lst = kind
            out.append(f'<li style="margin:5px 0">{_inline((m_ul or m_ol).group(1))}</li>')
        elif st.startswith(">"):
            out.append(f'<div style="margin:12px 0 16px;padding:12px 16px;background:{tint};border-left:4px solid {acc};'
                       f'border-radius:8px;color:#1e293b">{_inline(st.lstrip("> "))}</div>')
        elif re.fullmatch(r"-{3,}|\*{3,}|_{3,}", st):
            sep = THEMES.get(style, THEMES["designed"])[6]
            out.append(f'<div style="text-align:center;color:{acc};letter-spacing:.4em;margin:14px 0">{sep}</div>' if sep
                       else '<div style="height:1px;background:#e5e7eb;margin:16px 0"></div>')
        elif st.startswith("#"):
            lvl = len(st) - len(st.lstrip("#"))
            size = 20 if lvl == 1 else 17 if lvl == 2 else 15
            out.append(f'<h2 style="font:700 {size}px Segoe UI,Arial,sans-serif;color:{acc if style != "simple" else "#0f172a"};'
                       f'margin:20px 0 8px">{_inline(st.lstrip("# "))}</h2>')
        elif not st:
            out.append('<div style="height:8px"></div>')
        else:
            out.append(f'<p style="margin:0 0 10px">{_inline(st)}</p>')
        i += 1
    close()
    return "\n".join(out)


def designed_html(subject, body, sender_name="", style="designed"):
    style = _pick(style)
    if style not in ("simple", "designed", "decorative"):
        acc, tint, band, band_fb, tcol, hfont, orn, frame, bg = THEMES[style]
        top = f'<div style="font-size:16px;letter-spacing:.5em;color:{tcol};opacity:.9">{orn}</div>' if orn else ""
        return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
<body style="margin:0;padding:0;background:{bg}">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:{bg};padding:28px 12px">
<tr><td align="center">
<table role="presentation" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;background:#ffffff;
 border:{'2px' if style != 'modern' else '0'} solid {frame};border-radius:{'4px' if style == 'modern' else '18px'};overflow:hidden">
<tr><td style="background:{band_fb};background-image:{band};padding:28px 30px;text-align:{'left' if style == 'modern' else 'center'}">
 {top}<div style="font:700 {'22px' if style != 'modern' else '24px'} {hfont};color:{tcol};line-height:1.3;margin-top:4px;
 {'text-transform:uppercase;letter-spacing:.06em' if style == 'modern' else ''}">{H.escape(subject)}</div>{top}</td></tr>
<tr><td style="padding:26px 32px 10px;font:15px/1.7 Segoe UI,Arial,sans-serif;color:#1e293b">{_md(body, style)}</td></tr>
<tr><td style="padding:4px 32px 26px;font:13px {hfont};color:{acc};text-align:center">{orn}<br>{H.escape(sender_name)}</td></tr>
</table></td></tr></table></body></html>"""
    if style == "simple":
        return f"""<!doctype html><html><head><meta charset="utf-8"></head><body style="margin:0;background:#ffffff">
<div style="max-width:620px;margin:0 auto;padding:24px 20px;font:15px/1.65 Segoe UI,Arial,sans-serif;color:#1f2937">
<div style="font:700 19px Segoe UI,Arial,sans-serif;color:#111827;border-bottom:2px solid #111827;padding-bottom:10px;
 margin-bottom:16px">{H.escape(subject)}</div>{_md(body, style)}
<div style="margin-top:18px;color:#6b7280;font-size:13px">{H.escape(sender_name)}</div></div></body></html>"""
    if style == "decorative":
        return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>@keyframes oc-in{{from{{opacity:0;transform:scale(.97)}}to{{opacity:1;transform:none}}}}
@keyframes oc-glow{{0%,100%{{box-shadow:0 0 0 6px #fdf4ff,0 12px 34px rgba(192,38,211,.18)}}50%{{box-shadow:0 0 0 6px #fdf4ff,0 12px 40px rgba(245,158,11,.30)}}}}
.oc-card{{animation:oc-in .8s ease-out,oc-glow 4s ease-in-out infinite}}</style></head>
<body style="margin:0;padding:0;background:#fff7ed">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#fff7ed;padding:30px 12px">
<tr><td align="center">
<table role="presentation" class="oc-card" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;
 background:#ffffff;border:2px solid #f0abfc;border-radius:22px;overflow:hidden;box-shadow:0 0 0 6px #fdf4ff">
<tr><td style="background:#ec4899;background-image:linear-gradient(120deg,#f59e0b 0%,#ec4899 50%,#8b5cf6 100%);
 padding:28px 30px;text-align:center">
 <div style="font-size:20px;letter-spacing:.5em;color:#fff7ed">✦ ❀ ✦</div>
 <div style="font:700 24px Georgia,Segoe UI,serif;color:#ffffff;line-height:1.3;margin-top:6px">{H.escape(subject)}</div>
 <div style="font-size:20px;letter-spacing:.5em;color:#fff7ed;margin-top:6px">✦ ❀ ✦</div></td></tr>
<tr><td style="padding:28px 34px 10px;font:15px/1.75 Segoe UI,Arial,sans-serif;color:#3b0764">{_md(body, style)}</td></tr>
<tr><td style="padding:4px 34px 28px;text-align:center;color:#c026d3;font-size:14px;letter-spacing:.4em">❀ ✦ ❀</td></tr>
<tr><td style="padding:0 34px 26px;font:13px Segoe UI,Arial,sans-serif;color:#86198f;text-align:center">
 {H.escape(sender_name)}</td></tr>
</table></td></tr></table></body></html>"""
    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<style>@keyframes oc-in{{from{{opacity:0;transform:translateY(8px)}}to{{opacity:1;transform:none}}}}
@keyframes oc-wave{{from{{background-position:0 0}}to{{background-position:240px 0}}}}
.oc-card{{animation:oc-in .7s ease-out}}.oc-band{{animation:oc-wave 6s linear infinite}}</style></head>
<body style="margin:0;padding:0;background:#eef4fb">
<table role="presentation" width="100%" cellpadding="0" cellspacing="0" style="background:#eef4fb;padding:28px 12px">
<tr><td align="center">
<table role="presentation" class="oc-card" width="600" cellpadding="0" cellspacing="0" style="max-width:600px;width:100%;
 background:#ffffff;border-radius:18px;overflow:hidden;box-shadow:0 10px 30px rgba(15,23,42,.10)">
<tr><td class="oc-band" style="background:#0ea5e9;background-image:linear-gradient(120deg,#06b6d4 0%,#6366f1 55%,#d946ef 100%);
 background-size:240px 100%;padding:26px 30px">
 <div style="font:700 22px Segoe UI,Arial,sans-serif;color:#ffffff;line-height:1.3">{H.escape(subject)}</div></td></tr>
<tr><td style="padding:26px 30px 8px;font:15px/1.65 Segoe UI,Arial,sans-serif;color:#1e293b">{_md(body, style)}</td></tr>
<tr><td style="padding:6px 30px 26px;font:13px Segoe UI,Arial,sans-serif;color:#64748b">
 <div style="height:1px;background:#e2e8f0;margin:8px 0 14px"></div>{H.escape(sender_name)}</td></tr>
</table></td></tr></table></body></html>"""


def _raw(msg):
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


def send(to, subject, body, cc="", attachments=None, design=True, thread_id=None, in_reply_to=None, references=None,
         style="designed"):
    me = gapi.call("GET", API + "/profile").get("emailAddress", "")
    msg = EmailMessage()
    msg["To"], msg["Subject"] = to, subject
    msg["From"] = me
    if cc:
        msg["Cc"] = cc
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = references or in_reply_to
    msg.set_content(body)
    if design:
        msg.add_alternative(designed_html(subject, body, style=style), subtype="html")
    from .docs import resolve
    for a in attachments or []:
        p = resolve(a)
        if not p:
            raise RuntimeError(f"Attachment not found: {a} — email NOT sent. Make the document first, then use "
                               "attachments=['last'].")
        ctype, _ = mimetypes.guess_type(str(p))
        maj, sub = (ctype or "application/octet-stream").split("/", 1)
        msg.add_attachment(p.read_bytes(), maintype=maj, subtype=sub, filename=p.name)
    body_json = {"raw": _raw(msg)}
    if thread_id:
        body_json["threadId"] = thread_id
    r = gapi.call("POST", API + "/messages/send", json=body_json)
    return {"sent": True, "to": to, "id": r.get("id")}


def reply(id, body, design=False):
    d = gapi.call("GET", API + f"/messages/{id}", params={"format": "metadata",
                                                          "metadataHeaders": ["From", "Reply-To", "Subject", "Message-ID", "References"]})
    to = parseaddr(_hdr(d, "Reply-To") or _hdr(d, "From"))[1]
    subj = _hdr(d, "Subject")
    subj = subj if subj.lower().startswith("re:") else "Re: " + subj
    return to, subj, lambda: send(to, subj, body, design=design, thread_id=d.get("threadId"),
                                  in_reply_to=_hdr(d, "Message-ID"), references=_hdr(d, "References"))


def manage(ids, action):
    if action == "read":
        gapi.call("POST", API + "/messages/batchModify", json={"ids": ids, "removeLabelIds": ["UNREAD"]})
    elif action == "unread":
        gapi.call("POST", API + "/messages/batchModify", json={"ids": ids, "addLabelIds": ["UNREAD"]})
    elif action == "archive":
        gapi.call("POST", API + "/messages/batchModify", json={"ids": ids, "removeLabelIds": ["INBOX"]})
    elif action == "star":
        gapi.call("POST", API + "/messages/batchModify", json={"ids": ids, "addLabelIds": ["STARRED"]})
    elif action == "trash":
        for i in ids:
            gapi.call("POST", API + f"/messages/{i}/trash")
    return {"done": action, "count": len(ids)}
