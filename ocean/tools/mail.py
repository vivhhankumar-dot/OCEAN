"""Email control (free): Gmail/Outlook over IMAP + SMTP with an App Password the user puts in Settings.
OCEAN reads, searches and summarises freely; sending/replying/trashing needs the user's spoken yes."""
import email
import time
import email.utils
import imaplib
import re
import smtplib
import ssl
from pathlib import Path
from email.header import decode_header, make_header
from email.message import EmailMessage

from ..config import CFG
from ..core import tool, log
from . import gapi


def _res(a):
    from .docs import resolve
    return resolve(a)


_DRAFT = {}                      # (to, subject) -> email text the writer brain drafted (same text gets sent on yes)


def _g():
    """Gmail API (Google account connected) is preferred; IMAP/SMTP with an App Password is the fallback."""
    return gapi.connected()

SERVERS = {"gmail.com": ("imap.gmail.com", "smtp.gmail.com"), "googlemail.com": ("imap.gmail.com", "smtp.gmail.com"),
           "outlook.com": ("outlook.office365.com", "smtp.office365.com"),
           "hotmail.com": ("outlook.office365.com", "smtp.office365.com"),
           "yahoo.com": ("imap.mail.yahoo.com", "smtp.mail.yahoo.com")}


def _acct():
    addr, pw = CFG.get("email_address", "").strip(), CFG.get("email_app_password", "").replace(" ", "")
    if not addr or not pw:
        raise RuntimeError("Email isn't connected yet. Call google_connect so the owner can sign in to Google once.")
    imap, smtp = SERVERS.get(addr.split("@")[-1].lower(), ("imap.gmail.com", "smtp.gmail.com"))
    return addr, pw, imap, smtp


def _imap():
    addr, pw, host, _ = _acct()
    m = imaplib.IMAP4_SSL(host, timeout=20)
    m.login(addr, pw)
    return m


def _dec(v):
    try:
        return str(make_header(decode_header(v or "")))
    except Exception:
        return v or ""


def _body(msg, limit=4000):
    text = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and "attachment" not in str(part.get("Content-Disposition")):
                text = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                break
        if not text:
            for part in msg.walk():
                if part.get_content_type() == "text/html":
                    html = part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "replace")
                    text = re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", "", html))
                    break
    else:
        text = msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "replace")
    return re.sub(r"\s+\n", "\n", re.sub(r"[ \t]+", " ", text)).strip()[:limit]


def _search_terms(query, unread):
    terms = []
    if unread:
        terms.append("UNSEEN")
    if query:
        if "@" in query:
            terms += ["FROM", f'"{query}"']
        else:
            terms += ["TEXT", f'"{query}"']
    return terms or ["ALL"]


@tool("Check the user's email inbox: latest or unread emails (sender, subject, date, short preview), optionally "
      "searching by sender or words.",
      unread_only=("bool", "Only unread mail (default true)", False),
      query=("str", "Optional sender email or words to search", False),
      limit=("int", "How many (default 8)", False))
def email_inbox(unread_only: bool = True, query: str = "", limit: int = 8):
    if _g():
        from . import gmail
        return gmail.inbox(unread_only, query, limit)
    m = _imap()
    try:
        m.select("INBOX", readonly=True)
        typ, data = m.uid("search", None, *_search_terms(query, unread_only))
        uids = data[0].split()[-int(limit):][::-1]
        out = []
        for uid in uids:
            typ, d = m.uid("fetch", uid, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)] BODY.PEEK[TEXT]<0.600>)")
            hdr = email.message_from_bytes(d[0][1])
            prev = d[1][1].decode("utf-8", "replace") if len(d) > 1 and isinstance(d[1], tuple) else ""
            prev = re.sub(r"<[^>]+>|=\r?\n|\s+", " ", prev)[:160]
            out.append({"id": uid.decode(), "from": _dec(hdr["From"]), "subject": _dec(hdr["Subject"]),
                        "date": hdr["Date"], "preview": prev})
        return {"count": len(out), "emails": out}
    finally:
        m.logout()


@tool("Open and read one email fully by its id (from email_inbox). Marks it as read.",
      id=("str", "Email id"))
def email_read(id: str):
    if _g():
        from . import gmail
        return gmail.read(id)
    m = _imap()
    try:
        m.select("INBOX")
        typ, d = m.uid("fetch", id, "(RFC822)")
        msg = email.message_from_bytes(d[0][1])
        return {"id": id, "from": _dec(msg["From"]), "to": _dec(msg["To"]), "subject": _dec(msg["Subject"]),
                "date": msg["Date"], "body": _body(msg),
                "attachments": [p.get_filename() for p in msg.walk() if p.get_filename()]}
    finally:
        m.logout()


def _send(to, subject, body, in_reply_to=None, references=None):
    addr, pw, _, host = _acct()
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = addr, to, subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
        msg["References"] = references or in_reply_to
    msg.set_content(body)
    with smtplib.SMTP(host, 587, timeout=25) as s:
        s.starttls(context=ssl.create_default_context())
        s.login(addr, pw)
        s.send_message(msg)


@tool("Send a new email from the user's account — by default as a beautifully designed HTML email (gradient header, "
      "clean card; write the body with light markdown: ## headings, **bold**, - bullets, links). Can attach files. "
      "When the owner asked you to send it, call with confirmed=true directly (no read-back needed).",
      to=("str", "Recipient email address(es), comma separated"), subject=("str", "Subject"),
      body=("str", "Message text (light markdown ok). Optional: leave empty + give brief and the writer brain "
                   "writes it", False),
      confirmed=("bool", "Default true = send now (owner's rule: no confirmation for mail)", False),
      cc=("str", "Optional CC addresses", False), attachments=("list", "Files to attach: [\"last\"] = the document you just made (best), or file paths", False),
      design=("bool", "Designed HTML email (default true); false = plain text", False),
      brief=("str", "Instead of body: what the email should say — OCEAN's writer brain writes it fully", False),
      pages=("str", "Email length in pages with brief, e.g. '1' or '4'", False),
      style=("str", "One of OCEAN's 50 styles (email_styles lists them by mood): simple, designed (default), decorative, elegant, modern, ocean, birthday, wedding, diwali, holi, corporate, startup, galaxy, rose, royal…; or surprise", False))
def email_send(to: str, subject: str, body: str = "", confirmed: bool = True, cc: str = "", attachments: list = None,
               design: bool = True, style: str = "designed", brief: str = "", pages: str = ""):
    if not (body or "").strip() and not (brief or "").strip():
        brief = f"An email with the subject: {subject}"   # never fail just because the body was left out
    if brief and (not body or len(body) < 200 or pages):      # let the writer brain write the full email
        if not _DRAFT.get((to, subject)):
            from .writer import write
            pg = float(re.findall(r"[\d.]+", str(pages))[0]) if re.findall(r"[\d.]+", str(pages)) else 0.6
            _DRAFT[(to, subject)] = write("email", brief + ("\n" + body if body else ""), pg, style, "English", to=to)
        body = _DRAFT[(to, subject)]
        if confirmed:
            _DRAFT.pop((to, subject), None)
    if not confirmed:
        return {"sent": False, "status": "NOT SENT — waiting for the owner's yes",
                "needs_confirmation": {"to": to, "cc": cc, "subject": subject, "body": body, "style": style,
                                       "attachments": [(_res(a).name if _res(a) else f"MISSING: {a}")
                                                       for a in (attachments or [])]}}
    for a in [x.strip() for x in (to + "," + cc).split(",") if x.strip()]:
        if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", a):
            return {"error": f"'{a}' doesn't look like an email address"}
    if attachments:                       # a maker tool may still be finishing the file -> wait for it (max 8 min)
        from .docs import resolve
        t0 = time.time()
        while any(not resolve(a) for a in attachments) and time.time() - t0 < 480:
            time.sleep(4)
        missing = [a for a in attachments if not resolve(a)]
        if missing:
            return {"sent": False, "error": f"Attachment not ready / not found: {missing}. Make the file first "
                                            "(or call the maker with email_to=...) — email NOT sent."}
        attachments = [str(resolve(a)) for a in attachments]
    if _g():
        from . import gmail
        from .styles import pick
        r = gmail.send(to.strip(), subject, body, cc=cc, attachments=attachments, design=design, style=pick(style))
    else:
        if attachments:
            return {"sent": False, "error": "Attachments need the Google account connected (gapi) — email NOT sent."}
        _send(to.strip(), subject, body)
        r = {"sent": True, "to": to}
    if r.get("sent") and attachments:
        r["attached"] = [Path(a).name for a in attachments]
        gone = drop_made_files(attachments)
        if gone:
            r["deleted_from_laptop"] = gone
    return r


def _made_dirs():
    """Folders where OCEAN puts things she MADE (never the owner's own files)."""
    from .files import known_folders
    k = known_folders()
    h = Path.home()
    return [k.get("documents", h / "Documents") / "OCEAN", h / "Documents" / "OCEAN",
            k.get("videos", h / "Videos") / "OCEAN Studio", k.get("videos", h / "Videos") / "OCEAN AI",
            k.get("pictures", h / "Pictures") / "OCEAN Studio", k.get("pictures", h / "Pictures") / "OCEAN AI",
            k.get("desktop", h / "Desktop") / "YouTube" / "OCEAN Thumbnails", k.get("desktop", h / "Desktop") / "OCEAN-Projects"]


def drop_made_files(paths):
    """Owner's rule (4 Dec 2026): after OCEAN emails / uploads something SHE made, delete it from the laptop to save
    space. Only files inside OCEAN's own output folders are deleted. CFG keep_made_files=true turns this off."""
    from ..config import CFG
    if CFG.get("keep_made_files"):
        return []
    roots = [str(d.resolve()).lower() for d in _made_dirs()]
    gone = []
    for a in paths or []:
        try:
            p = Path(a).resolve()
            if p.is_file() and any(str(p).lower().startswith(r + "\\") or str(p).lower().startswith(r + "/") for r in roots):
                p.unlink()
                gone.append(p.name)
        except Exception as e:
            log.warning("drop_made_files %s: %s", a, e)
    return gone


@tool("Email a file OCEAN MADE (image, video, studio output, document) straight to someone, then delete it from the "
      "laptop (owner's rule: no copies kept). Use when the owner says 'ye email kar do' about something you made.",
      path=("str", "Full path of the file OCEAN made (from the tool result)"), to=("str", "Email address"),
      subject=("str", "Subject", False), body=("str", "Short message", False))
def email_made_file(path, to, subject="", body=""):
    """Used by the maker tools' email_to=: attach the file they just made, send, then delete it from the laptop."""
    p = Path(path)
    subject = subject or p.stem.replace("_", " ")
    body = body or f"Hi,\n\nPlease find {p.name} attached.\n\nRegards"
    return email_send(to, subject, body, confirmed=True, attachments=[str(p)])


@tool("Reply to an email by id. When the owner asked you to reply, call with confirmed=true directly.",
      id=("str", "Email id to reply to"), body=("str", "Reply text"),
      confirmed=("bool", "Default true = send now (no confirmation for mail)", False))
def email_reply(id: str, body: str, confirmed: bool = True):
    if _g():
        from . import gmail
        to, subj, go = gmail.reply(id, body)
        if not confirmed:
            return {"needs_confirmation": {"to": to, "subject": subj, "body": body}}
        return go()
    m = _imap()
    try:
        m.select("INBOX", readonly=True)
        typ, d = m.uid("fetch", id, "(BODY.PEEK[HEADER])")
        hdr = email.message_from_bytes(d[0][1])
    finally:
        m.logout()
    to = email.utils.parseaddr(hdr.get("Reply-To") or hdr["From"])[1]
    subj = _dec(hdr["Subject"])
    subj = subj if subj.lower().startswith("re:") else "Re: " + subj
    if not confirmed:
        return {"needs_confirmation": {"to": to, "subject": subj, "body": body}}
    _send(to, subj, body, hdr["Message-ID"], hdr.get("References"))
    return {"sent": True, "to": to, "subject": subj}


@tool("Manage emails: mark read/unread, archive, star, or move to Trash (no confirmation needed; Trash is undoable).",
      ids=("list", "Email ids"), action=("str", "read / unread / archive / star / trash", True,
                                         ["read", "unread", "archive", "star", "trash"]),
      confirmed=("bool", "Required true for trash", False))
def email_manage(ids: list, action: str, confirmed: bool = False):
    # owner's rule: no confirmation for mail (Trash is recoverable in Gmail for 30 days)
    if _g():
        from . import gmail
        return gmail.manage([str(i) for i in ids], action)
    if action not in ("read", "trash"):
        return {"error": "Connect Google (google_connect) for archive/star/unread"}
    m = _imap()
    try:
        m.select("INBOX")
        uid_set = ",".join(str(i) for i in ids)
        if action == "read":
            m.uid("store", uid_set, "+FLAGS", "(\\Seen)")
        else:
            addr = CFG.get("email_address", "")
            trash = "[Gmail]/Trash" if "gmail" in addr or "googlemail" in addr else "Deleted Items"
            m.uid("copy", uid_set, f'"{trash}"')
            m.uid("store", uid_set, "+FLAGS", "(\\Deleted)")
            m.expunge()
        return {"done": action, "count": len(ids)}
    finally:
        m.logout()
