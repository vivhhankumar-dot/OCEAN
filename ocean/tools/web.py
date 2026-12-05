"""Research + reading connectors (all free, only the Gemini key):
  research_web      – Google-grounded answer with real source links
  read_webpage      – fetch any public URL and answer about it
  wikipedia         – Wikipedia summaries (English / Hindi), no key needed
  youtube_video     – Gemini watches a public YouTube video and answers / summarises
  read_document     – PDF, Word (.docx), text, code or image files from the laptop"""
import html
import re
import urllib.parse
import urllib.request

from ..core import urlopen as _urlopen
import zipfile
from datetime import datetime
from pathlib import Path

from ..config import CFG
from ..core import tool, bus

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) OCEAN-assistant"}


def _gen(contents, system=None, search=False, fast=False):
    from google.genai import types
    from .computer import generate
    cfg = {"temperature": 0.3}
    if system:
        cfg["system_instruction"] = system
    if search:
        cfg["tools"] = [types.Tool(google_search=types.GoogleSearch())]
    return generate(contents, CFG.get("code_model", CFG["text_model"]), fast=fast, **cfg)


def _sources(r):
    out = []
    try:
        for ch in r.candidates[0].grounding_metadata.grounding_chunks or []:
            if ch.web and ch.web.uri:
                out.append({"title": ch.web.title, "url": ch.web.uri})
    except Exception:
        pass
    return out[:8]


def _ddg(query, n=5):
    """Free web search (DuckDuckGo HTML) — backup when Google grounding quota is used up."""
    url = "https://lite.duckduckgo.com/lite/?" + urllib.parse.urlencode({"q": query})
    raw = _urlopen(urllib.request.Request(url, headers=UA), timeout=12).read().decode("utf-8", "ignore")
    out = []
    for m in re.finditer(r'<a rel="nofollow" href="([^"]+)" class=.result-link.>(.*?)</a>', raw):
        href = html.unescape(m.group(1))
        if href.startswith("//"):
            href = "https:" + href
        u = urllib.parse.parse_qs(urllib.parse.urlparse(href).query).get("uddg", [href])[0]
        if u.startswith("http") and "duckduckgo.com" not in u:
            out.append({"title": html.unescape(re.sub(r"<[^>]+>", "", m.group(2))), "url": u})
        if len(out) >= n:
            break
    return out


def _research_backup(question, style):
    hits = _ddg(question)
    texts = []
    for h in hits[:2]:
        try:
            _, t = _page_text(h["url"])
            texts.append(f"SOURCE: {h['title']} ({h['url']})\n{t[:6000]}")
        except Exception:
            pass
    if not texts:
        raise RuntimeError("No web results right now")
    r = _gen("\n\n".join(texts) + f"\n\nUsing ONLY the sources above, answer: {question}\n{style}", fast=True)
    return (r.text or "").strip(), hits


@tool("Research a question on the live web (Google-grounded) and answer with real sources — for news, facts, "
      "comparisons, prices, 'latest' anything, or deep questions. Shows the answer + links on screen.",
      question=("str", "What to research"),
      depth=("str", "quick / deep", False, ["quick", "deep"]))
def research_web(question: str, depth: str = "quick"):
    style = ("Give a thorough, well-structured answer with headings and bullet points, then a short summary."
             if depth == "deep" else "Answer clearly in a short paragraph plus up to 5 key bullet points.")
    try:
        r = _gen(f"Today is {datetime.now():%A %d %B %Y}. {question}\n\n{style} Use the latest information and mention dates for time-sensitive facts.", search=True)
        text, src = (r.text or "").strip(), _sources(r)
        if not src:                                            # search quota used up → answer came offline
            raise RuntimeError("no live sources")
    except Exception:
        text, src = _research_backup(question, style)          # Google quota used up → free search
    doc = text + ("\n\nSources:\n" + "\n".join(f"- {s['title']}: {s['url']}" for s in src) if src else "")
    bus.emit("ai_doc", title=f"Research · {question[:50]}", text=doc, path="(not saved)")
    return {"answer": text[:3000], "sources": src}


def _page_text(url):
    req = urllib.request.Request(url, headers=UA)
    raw = _urlopen(req, timeout=15).read(3_000_000).decode("utf-8", "ignore")
    raw = re.sub(r"(?is)<(script|style|noscript|svg|nav|footer|header).*?</\1>", " ", raw)
    title = re.search(r"(?is)<title>(.*?)</title>", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    text = re.sub(r"\s+", " ", text).strip()
    return (title.group(1).strip() if title else url), text


@tool("Open and read a web page (article, docs, blog, product page) and answer a question about it or summarise it.",
      url=("str", "The page URL"), question=("str", "What to find / 'summarise'", False))
def read_webpage(url: str, question: str = "Summarise this page in simple words."):
    if not re.match(r"^https?://", url):
        url = "https://" + url
    try:
        title, text = _page_text(url)
    except Exception as e:
        return {"error": f"Couldn't open the page: {e}"}
    if len(text) < 40:
        return {"error": "The page has almost no readable text (it may need a login or block bots)."}
    r = _gen(f"Web page: {title}\nURL: {url}\n\nPAGE TEXT:\n{text[:60000]}\n\nTask: {question}")
    return {"title": title, "answer": (r.text or "")[:3500]}


@tool("Look up a topic on Wikipedia (free) and return its summary — English or Hindi.",
      topic=("str", "Topic / person / place"), lang=("str", "en or hi", False, ["en", "hi"]))
def wikipedia(topic: str, lang: str = "en"):
    base = f"https://{lang}.wikipedia.org"
    q = urllib.parse.urlencode({"action": "opensearch", "search": topic, "limit": 1, "format": "json"})
    import json
    hits = json.loads(_urlopen(urllib.request.Request(f"{base}/w/api.php?{q}", headers=UA), timeout=10).read())
    if not hits[1]:
        return {"error": f"No Wikipedia page for '{topic}'"}
    title = hits[1][0]
    s = json.loads(_urlopen(urllib.request.Request(
        f"{base}/api/rest_v1/page/summary/{urllib.parse.quote(title.replace(' ', '_'))}", headers=UA), timeout=10).read())
    return {"title": s.get("title"), "summary": s.get("extract"), "url": s.get("content_urls", {}).get("desktop", {}).get("page")}


@tool("Watch a public YouTube video (by link) and summarise it, take notes from it, or answer a question about it.",
      url=("str", "YouTube video link"), question=("str", "What to do, e.g. 'summarise', 'make study notes'", False))
def youtube_video(url: str, question: str = "Summarise this video with the key points and timestamps."):
    from google.genai import types
    if not re.search(r"(youtube\.com/watch\?v=|youtu\.be/|youtube\.com/shorts/)", url):
        return {"error": "That doesn't look like a YouTube video link"}
    r = _gen([types.Part(file_data=types.FileData(file_uri=url)), question])
    text = (r.text or "").strip()
    bus.emit("ai_doc", title="YouTube video", text=text, path=url)
    return {"answer": text[:3500]}


def _docx_text(p: Path):
    with zipfile.ZipFile(p) as z:
        xml = z.read("word/document.xml").decode("utf-8", "ignore")
    xml = re.sub(r"</w:p>", "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def doc_parts(path: str):
    """Turn a laptop file into Gemini input parts (PDF / images inline, docx/text as text)."""
    from google.genai import types
    from .files import resolve
    p = resolve(path)
    if not p.exists():
        raise FileNotFoundError(f"not found: {p}")
    ext = p.suffix.lower()
    if ext == ".pdf":
        if p.stat().st_size > 18_000_000:
            raise ValueError("PDF is bigger than 18 MB — split it first")
        return p, [types.Part.from_bytes(data=p.read_bytes(), mime_type="application/pdf")]
    if ext in (".png", ".jpg", ".jpeg", ".webp"):
        mime = "image/png" if ext == ".png" else "image/webp" if ext == ".webp" else "image/jpeg"
        return p, [types.Part.from_bytes(data=p.read_bytes(), mime_type=mime)]
    if ext == ".docx":
        return p, [f"DOCUMENT ({p.name}):\n" + _docx_text(p)[:120000]]
    return p, [f"FILE ({p.name}):\n" + p.read_text(encoding="utf-8", errors="replace")[:120000]]


@tool("Read a file from the laptop — PDF, Word .docx, text/code, or a photo of notes — and answer a question, "
      "summarise it, or explain it.",
      path=("str", "File path or name words (OCEAN finds it)"),
      question=("str", "What to do with it", False))
def read_document(path: str, question: str = "Summarise this document clearly with key points."):
    try:
        p, parts = doc_parts(path)
    except Exception as e:
        return {"error": str(e)}
    r = _gen(parts + [question])
    text = (r.text or "").strip()
    bus.emit("ai_doc", title=f"{p.name}", text=text, path=str(p))
    return {"file": str(p), "answer": text[:3500]}
