"""LIVE YouTube data in seconds (free, no API key, no Gemini call): reads YouTube's own search results for a topic in
a region (India by default) filtered to today / this week / this month and sorted by views — videos and Shorts —
with real titles, channels, views, upload time, length and links. Can save the table straight to Excel / PDF."""
import json
import re
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

from ..core import tool, log

LAST_RESULT = {"rows": []}
SP = {"today": "CAMSBAgCEAE=", "week": "CAMSBAgDEAE=", "month": "CAMSBAgEEAE=", "year": "CAMSBAgFEAE=",
      "any": "CAM="}


def _views(s):
    """'20,46,286 views' / '95 lakh views' / '1.2 crore' / '63K' / '1.7M' -> number."""
    t = (s or "").lower().replace(",", "")
    m = re.search(r"([\d.]+)\s*(crore|cr|lakh|k|m|b)?", t)
    if not m:
        return 0
    n = float(m.group(1))
    mult = {"crore": 1e7, "cr": 1e7, "lakh": 1e5, "k": 1e3, "m": 1e6, "b": 1e9}.get(m.group(2) or "", 1)
    return int(n * mult)


STOP = {"video", "videos", "reel", "reels", "short", "shorts", "generated", "made", "by", "the", "top", "new", "viral",
        "trending", "india", "indian", "best", "latest", "today", "with", "and", "of", "in", "a", "an", "on", "#shorts"}


def _relevant(title, topic):
    keys = [w for w in re.findall(r"[\w#]+", topic.lower()) if w not in STOP]
    if not keys:
        return True
    t = title.lower()
    return any(re.search(r"(?<![a-z])" + re.escape(k) + r"(?![a-z])", t) for k in keys)


def _page(q, sp, region):
    url = "https://www.youtube.com/results?" + urllib.parse.urlencode({"search_query": q, "sp": sp, "gl": region,
                                                                       "hl": "en"})
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                                               "Accept-Language": "en-IN,en;q=0.9"})
    html = urllib.request.urlopen(req, timeout=15).read().decode("utf-8", "replace")
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", html, re.S)
    if not m:
        return []
    data, out = json.loads(m.group(1)), []

    def walk(o):
        if isinstance(o, dict):
            v = o.get("videoRenderer")
            if v and v.get("videoId"):
                ln = v.get("lengthText", {}).get("simpleText", "")
                out.append({
                    "title": "".join(r.get("text", "") for r in v.get("title", {}).get("runs", [])),
                    "channel": "".join(r.get("text", "") for r in v.get("ownerText", {}).get("runs", [])),
                    "views": _views(v.get("viewCountText", {}).get("simpleText", "")),
                    "published": v.get("publishedTimeText", {}).get("simpleText", ""),
                    "length": ln,
                    "short": bool(ln) and len(ln.split(":")) == 2 and int(ln.split(":")[0]) < 3,
                    "url": f"https://www.youtube.com/watch?v={v['videoId']}"})
            sl = o.get("shortsLockupViewModel")
            if sl:
                om = sl.get("overlayMetadata", {}) or {}
                vid = (sl.get("onTap", {}).get("innertubeCommand", {}).get("reelWatchEndpoint", {}) or {}).get("videoId")
                if vid:
                    out.append({"title": (om.get("primaryText") or {}).get("content", ""), "channel": "",
                                "views": _views((om.get("secondaryText") or {}).get("content", "")),
                                "published": "", "length": "Short", "short": True,
                                "url": f"https://www.youtube.com/shorts/{vid}"})
            for x in o.values():
                walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(data)
    return out


@tool("LIVE YouTube data in 2-5 seconds (real numbers, no limits): the top / trending / most-viewed videos or Shorts "
      "(reels) for any topic in India (or another country) uploaded today / this week / this month, with title, "
      "channel, views, upload time, length and link. Use this for ANY 'top YouTube videos/reels/shorts' request. "
      "save_as='excel' or 'pdf' makes the file at once (then email it with attachments=['last']). "
      "NOT for presentations / reports / documents about a topic (market share, companies, science, history…) — "
      "those are make_file(ext='pptx') / make_document. Only when the owner asks about YouTube videos.",
      topic=("str", "What to look for, e.g. 'AI generated video', 'AI reel', 'cricket', 'Hindi song'"),
      period=("str", "today / week / month / year / any", False, ["today", "week", "month", "year", "any"]),
      kind=("str", "all / videos / shorts", False, ["all", "videos", "shorts"]),
      limit=("int", "How many (default 10, max 50)", False), region=("str", "Country code (default IN)", False),
      save_as=("str", "Optional: excel / pdf / pptx (pptx = deck with real bar + pie charts of the views)", False),
      style=("str", "Style for the file (any of the 100, default designed)", False))
def youtube_top(topic: str, period: str = "week", kind: str = "all", limit: int = 10, region: str = "IN",
                save_as: str = "", style: str = "designed"):
    t0 = time.time()
    limit = max(1, min(int(limit or 10), 50))
    sp = SP.get(period, SP["week"])
    if kind == "shorts":
        sp = "EgIQCQ=="                                   # YouTube's Shorts filter (it has no upload-date option)
    base = topic.strip()
    queries = [base, base + " India", base + " viral", base + " trending"]
    if kind == "shorts":
        queries = [q + " shorts" for q in queries]
    if limit > 20:
        queries += [base + " new", base + " hindi", base + " 2026", base + " best"]
    rows, seen = [], set()
    with ThreadPoolExecutor(8) as ex:                         # all searches in parallel
        for res in ex.map(lambda q: _safe(q, sp, region), queries):
            for r in res:
                if r["url"] in seen or not _relevant(r["title"], topic):
                    continue
                if kind == "shorts" and not r["short"]:
                    continue
                if kind == "videos" and r["short"]:
                    continue
                seen.add(r["url"])
                rows.append(r)
    rows.sort(key=lambda r: -r["views"])
    rows = rows[:limit]
    LAST_RESULT["rows"] = rows
    out = {"topic": topic, "region": region, "period": period if kind != "shorts" else "recent (YouTube shows no "
           "upload date for Shorts)", "kind": kind, "count": len(rows),
           "seconds": round(time.time() - t0, 1),
           "results": [{"rank": i + 1, "title": r["title"], "channel": r["channel"], "views": f"{r['views']:,}",
                        "uploaded": r["published"], "length": r["length"], "url": r["url"]}
                       for i, r in enumerate(rows)]}
    if save_as == "pptx" and rows:
        from .files_any import make_file
        f = make_file("pptx", f"Top {len(rows)} YouTube {'Shorts' if kind == 'shorts' else 'videos'} - {topic}",
                      f"Live YouTube data ({region}, {period}) for '{topic}': who leads, view comparison, share of views, "
                      "key insights.", pages="7", style=style, data="last_youtube")
        out["file"] = f.get("file")
    if save_as in ("excel", "pdf", "word") and rows:
        from .docs import make_document
        csv_rows = ["Rank,Title,Channel,Views,Uploaded,Length,Link"]
        for i, r in enumerate(rows):
            cells = [str(i + 1), r["title"], r["channel"], f"{r['views']:,}", r["published"], r["length"], r["url"]]
            csv_rows.append(",".join('"' + c.replace('"', "'") + '"' for c in cells))
        title = f"Top {len(rows)} YouTube {'Shorts' if kind == 'shorts' else 'videos'} - {topic} ({period}, {region})"
        doc = make_document(save_as, title, content=f"## Live YouTube data\nCollected {time.strftime('%d %b %Y %H:%M')} "
                            f"from YouTube search ({region}, {period}, sorted by views).", table="\n".join(csv_rows),
                            style=style)
        out["file"] = doc.get("file")
        out["next"] = "Email it with email_send(..., attachments=['last'])."
    log.info("youtube_top: %d rows in %.1fs", len(rows), time.time() - t0)
    return out


def _safe(q, sp, region):
    try:
        return _page(q, sp, region)
    except Exception as e:
        log.warning("yt search %s: %s", q, str(e)[:80])
        return []
