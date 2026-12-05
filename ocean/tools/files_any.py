"""Make ANY kind of file: PowerPoint slides (.pptx, themed with OCEAN's 100 styles) and every text-based format
(.txt .md .csv .json .html .xml .yaml .py .js .css .sql .srt .ics .vcf .bat .ps1 .ini …). The writer brain writes
the content in exactly that format. Excel / PDF / Word stay in make_document. Saved in Documents/OCEAN."""
import json
import re

from ..core import tool, log
from .docs import OUT, LAST, _name

FORMATS = {
    "txt": "plain text", "md": "Markdown", "csv": "CSV (comma-separated, header row first)", "json": "valid JSON",
    "html": "a complete, beautiful single-file HTML page with inline CSS (responsive, modern, emojis welcome)",
    "xml": "valid XML", "yaml": "YAML", "yml": "YAML", "py": "Python code", "js": "JavaScript code",
    "css": "CSS", "sql": "SQL", "srt": "SRT subtitles (numbered cues with hh:mm:ss,mmm --> times)",
    "vtt": "WebVTT subtitles", "ics": "iCalendar (VCALENDAR with VEVENTs)", "vcf": "vCard 3.0 contact card",
    "bat": "Windows batch script", "ps1": "PowerShell script", "ini": "INI config", "log": "log text",
    "tsv": "TSV (tab-separated)", "svg": "a valid SVG image", "java": "Java code", "cpp": "C++ code", "c": "C code",
    "ts": "TypeScript code", "sh": "bash script", "toml": "TOML", "rtf": "RTF document", "tex": "LaTeX document",
}


def _clean(text, ext):
    t = (text or "").strip()
    m = re.search(r"```[\w+-]*\n(.*?)```", t, re.S)
    if m:
        t = m.group(1).strip()
    t = re.sub(r"(?im)^PRODID:.*$", "PRODID:-//OCEAN//Personal AI//EN", t)
    t = re.sub(r"(?i)(openai|chatgpt|gpt-4|google gemini)", "OCEAN", t) if ext in ("ics", "vcf", "xml") else t
    if ext == "json":
        try:
            t = json.dumps(json.loads(t), indent=2, ensure_ascii=False)
        except Exception:
            pass
    return t + "\n"


@tool("Make ANY file type the owner asks for (except Excel/PDF/Word — use make_document for those): PowerPoint "
      "slides (.pptx, themed), a web page (.html), .txt, .md, .csv, .json, .xml, .yaml, code files (.py .js .css .sql "
      ".java …), subtitles (.srt), calendar invite (.ics), contact card (.vcf), scripts (.bat .ps1) and more. The "
      "writer brain writes the content. Attach to an email with attachments=['last'].",
      ext=("str", "File extension, e.g. pptx, html, txt, csv, json, srt, ics, py"), title=("str", "File title / name"),
      brief=("str", "What it must contain"), pages=("str", "Size: pages for text, or number of slides for pptx", False),
      style=("str", "Theme for pptx/html (any of the 100 styles, e.g. galaxy, corporate, diwali; or surprise)", False),
      language=("str", "English / Hindi / Hinglish", False),
      data=("str", "Real numbers for charts (CSV or markdown table, first column = labels). PPT slides get REAL "
                   "pie / bar / line charts from it. Use 'last_youtube' for the last youtube_top result.", False),
      email_to=("str", "If the owner said to EMAIL it: the address. OCEAN makes it, attaches it, sends it, then deletes it from the laptop (one step).", False),
      email_subject=("str", "Email subject (optional)", False))
def make_file(ext: str, title: str, brief: str, pages: str = "", style: str = "designed", language: str = "English",
              data: str = "", email_to: str = "", email_subject: str = ""):
    ext = ext.lower().lstrip(".")
    from .styles import pick
    style = pick(style)
    if ext in ("xlsx", "xls", "pdf", "docx", "doc"):
        return {"error": "Use make_document for Excel / PDF / Word."}
    if ext in ("pptx", "ppt"):
        n = int(re.findall(r"\d+", str(pages))[0]) if re.findall(r"\d+", str(pages)) else 8
        p = make_pptx(title, brief, max(3, min(n, 40)), style, language, data)
    else:
        from .computer import generate
        fmt = FORMATS.get(ext, f"a .{ext} file")
        size = f" Length about {pages} page(s)." if pages else ""
        theme = ""
        if ext == "html":
            from .gmail import THEMES
            acc, tint, band, fb, tcol, font, orn, frame, bg = THEMES.get(style, THEMES["designed"])
            theme = (f" Use this colour theme: accent {acc}, light tint {tint}, header gradient {band}, title colour "
                     f"{tcol}, heading font {font}, page background {bg}, ornament '{orn}'.")
        prompt = (f"Write the COMPLETE contents of a file in this format: {fmt}.{theme}{size}\nTitle: {title}\n"
                  f"Language: {language}.\nWhat it must contain:\n{brief}\n\nOutput ONLY the raw file content, no "
                  "explanations, no code fences. Never invent false facts; use real information only. Where a file "
                  "needs an app/author name in its metadata, use OCEAN.")
        r = generate(prompt, fast=False, max_output_tokens=24000, temperature=0.6)
        p = _name(title, ext)
        p.write_text(_clean(r.text, ext), encoding="utf-8")
    LAST.append(p)
    log.info("file made: %s", p.name)
    res = {"file": str(p), "name": p.name, "kind": ext, "style": style,
            "next": "Attach with email_send(attachments=['last']) or upload with drive_upload."}
    if email_to and res.get("file"):
        from .mail import email_made_file
        res.update(email_made_file(res["file"], email_to, email_subject or res.get("name", "")))
    return res


# ------------------------------------------------------------------ PowerPoint (with REAL charts)
CHART_TYPES = {"pie": "PIE", "donut": "DOUGHNUT", "doughnut": "DOUGHNUT", "bar": "BAR_CLUSTERED",
               "column": "COLUMN_CLUSTERED", "line": "LINE_MARKERS", "area": "AREA"}


def _num(v):
    t = str(v).lower().replace(",", "").replace("%", "").strip()
    m = re.match(r"^-?[\d.]+", t)
    if not m:
        return None
    n = float(m.group(0))
    for k, mult in (("crore", 1e7), ("lakh", 1e5), ("k", 1e3), ("m", 1e6), ("b", 1e9)):
        if t[len(m.group(0)):].strip().startswith(k):
            n *= mult
            break
    return n


def _table(data):
    """Rows from CSV / markdown table / 'last_youtube'."""
    if (data or "").strip().lower() in ("last_youtube", "youtube", "last"):
        from .ytdata import LAST_RESULT
        r = LAST_RESULT.get("rows") or []
        return [["Video", "Views"]] + [[x["title"][:40], x["views"]] for x in r]
    from .docs import _rows
    return _rows(data or "")


def _series_from_rows(rows):
    """First column = categories; every numeric column = a series."""
    if len(rows) < 2:
        return None
    head, body = rows[0], rows[1:]
    series = []
    for j in range(1, len(head)):
        vals = [_num(r[j]) if j < len(r) else None for r in body]
        if sum(v is not None for v in vals) >= max(2, len(body) // 2):
            series.append((head[j], [v or 0 for v in vals]))
    if not series:
        return None
    return {"categories": [str(r[0])[:40] for r in body], "series": series}


def _add_chart(slide, prs, kind, cats, series, theme, title, example=False):
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    acc, tint, band, fb, tcol, font, orn, frame, bg = theme
    cd = CategoryChartData()
    cd.categories = cats
    for name, vals in (series[:1] if kind in ("pie", "donut", "doughnut") else series[:4]):
        cd.add_series(name, vals)
    ct = getattr(XL_CHART_TYPE, CHART_TYPES.get(kind, "COLUMN_CLUSTERED"))
    gf = slide.shapes.add_chart(ct, Inches(0.8), Inches(1.55), Inches(11.7), Inches(5.3), cd)
    ch = gf.chart
    ch.has_title = True
    ch.chart_title.text_frame.text = title + ("  (example data)" if example else "")
    ch.chart_title.text_frame.paragraphs[0].font.size = Pt(18)
    ch.chart_title.text_frame.paragraphs[0].font.bold = True
    pie = kind in ("pie", "donut", "doughnut")
    ch.has_legend = pie or len(series) > 1
    if ch.has_legend:
        ch.legend.position = XL_LEGEND_POSITION.RIGHT
        ch.legend.include_in_layout = False
        ch.legend.font.size = Pt(12)
    plot = ch.plots[0]
    plot.has_data_labels = True
    dl = plot.data_labels
    dl.font.size = Pt(11)
    if pie:
        dl.show_percentage, dl.show_value, dl.number_format, dl.number_format_is_linked = True, False, "0%", False
    # theme-matched colours: accent shades for slices / bars
    base = [int(acc.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    palette = []
    for k in range(max(len(cats), 4)):
        f = 0.15 + 0.7 * (k / max(1, len(cats) - 1)) if pie else 0
        palette.append(RGBColor(*[int(c + (255 - c) * f) for c in base]))
    if pie:
        for k, pt in enumerate(plot.series[0].points):
            pt.format.fill.solid()
            pt.format.fill.fore_color.rgb = palette[k % len(palette)]
    else:
        for k, sr in enumerate(plot.series):
            sr.format.fill.solid()
            shade = 0.0 + 0.3 * k
            sr.format.fill.fore_color.rgb = RGBColor(*[int(c + (255 - c) * shade) for c in base])
    return gf


def make_pptx(title, brief, n, style, language, data=""):
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.util import Inches, Pt
    from .computer import generate
    from .gmail import THEMES
    theme = THEMES.get(style, THEMES["designed"])
    acc, tint, band, fb, tcol, font, orn, frame, bg = theme
    rgb = lambda h: RGBColor.from_string(h.lstrip("#")[:6].upper())
    hfont = font.split(",")[0].strip("'\" ")
    rows = _table(data) if data else []
    real = _series_from_rows(rows) if rows else None
    want_chart = bool(real) or bool(re.search(r"chart|graph|pie|bar|plot|data|statistic|growth|compare|trend",
                                              (brief or "") + " " + title, re.I))
    data_txt = ""
    if real:
        data_txt = ("\nREAL DATA you must use for charts (do not change numbers):\n" +
                    "\n".join(" | ".join(str(c) for c in r) for r in rows[:30]))
    prompt = (f"Plan a {n}-slide presentation titled '{title}'. Language: {language}. About: {brief}{data_txt}\n"
              "Return ONLY JSON: a list of slides. Each slide: {\"title\": str, \"emoji\": one emoji, "
              "\"bullets\": [2-5 short strings]} and, when a visual helps, \"chart\": {\"type\": \"pie|donut|bar|"
              "column|line\", \"title\": str, \"categories\": [labels], \"series\": [{\"name\": str, \"values\": "
              "[numbers]}], \"example\": true/false}. First slide = title slide (bullets = 1 subtitle). Last slide = "
              "summary / thank you." + (" Include at least " + str(max(2, n // 3)) + " chart slides (a pie for "
              "shares, bars for comparisons, line for trends)." if want_chart else "") +
              " Use ONLY the real data given; if no real numbers are given, set \"example\": true. Never claim "
              "made-up numbers are real.")
    raw = generate(prompt, fast=False, max_output_tokens=12000, temperature=0.5).text
    m = re.search(r"\[.*\]", raw or "", re.S)
    try:
        slides = json.loads(m.group(0)) if m else []
    except Exception:
        slides = []
    if not slides:
        slides = [{"title": title, "bullets": [brief[:120]], "emoji": "✨"}]
    if real and not any(sd.get("chart") for sd in slides):       # make sure the real data is charted
        cats, ser = real["categories"][:12], real["series"]
        slides.insert(min(1, len(slides)), {"title": f"{ser[0][0]} by item", "emoji": "📊",
                                            "chart": {"type": "bar", "title": ser[0][0], "categories": cats,
                                                      "series": [{"name": ser[0][0], "values": ser[0][1][:12]}]}})
        slides.insert(2, {"title": "Share of total", "emoji": "🥧",
                          "chart": {"type": "pie", "title": f"Share of {ser[0][0]}", "categories": cats[:8],
                                    "series": [{"name": ser[0][0], "values": ser[0][1][:8]}]}})
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    charts = 0
    for i, sd in enumerate(slides[:max(n, len(slides))]):
        s = prs.slides.add_slide(blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = rgb(fb if i == 0 else bg)
        if i == 0:
            tb = s.shapes.add_textbox(Inches(0.8), Inches(2.4), Inches(11.7), Inches(1.6)).text_frame
            tb.word_wrap = True
            pr = tb.paragraphs[0]
            pr.text = f"{sd.get('emoji', '')} {sd.get('title', title)}".strip()
            pr.font.size, pr.font.bold, pr.font.name = Pt(48), True, hfont
            pr.font.color.rgb = rgb(tcol)
            p2 = tb.add_paragraph()
            p2.text = (sd.get("bullets") or [""])[0]
            p2.font.size, p2.font.name = Pt(22), hfont
            p2.font.color.rgb = rgb(tcol)
            if orn:
                p3 = tb.add_paragraph()
                p3.text = orn
                p3.font.size = Pt(20)
                p3.font.color.rgb = rgb(tcol)
            continue
        bar = s.shapes.add_shape(1, 0, 0, prs.slide_width, Inches(1.25))
        bar.fill.solid()
        bar.fill.fore_color.rgb = rgb(fb)
        bar.line.fill.background()
        ht = bar.text_frame
        ht.text = f"{sd.get('emoji', '')}  {sd.get('title', '')}".strip()
        hp = ht.paragraphs[0]
        hp.font.size, hp.font.bold, hp.font.name = Pt(32), True, hfont
        hp.font.color.rgb = rgb(tcol)
        ch = sd.get("chart")
        made = False
        if isinstance(ch, dict) and ch.get("categories") and ch.get("series"):
            try:
                ser = [(x.get("name", "Value"), [float(_num(v) or 0) for v in x.get("values", [])]) for x in ch["series"]]
                cats = [str(c)[:40] for c in ch["categories"]][:len(ser[0][1])]
                _add_chart(s, prs, str(ch.get("type", "column")).lower(), cats, ser, theme,
                           ch.get("title") or sd.get("title", ""), bool(ch.get("example")) and not real)
                charts += 1
                made = True
            except Exception as e:
                log.warning("pptx chart: %s", e)
        if not made:
            body = s.shapes.add_textbox(Inches(0.9), Inches(1.7), Inches(11.5), Inches(5.2)).text_frame
            body.word_wrap = True
            for k, b in enumerate(sd.get("bullets", [])[:6]):
                para = body.paragraphs[0] if k == 0 else body.add_paragraph()
                para.text = f"•  {b}"
                para.font.size, para.font.name = Pt(22), "Segoe UI"
                para.font.color.rgb = rgb("#1e293b")
                para.space_after = Pt(14)
        foot = s.shapes.add_textbox(Inches(0.9), Inches(6.95), Inches(11.5), Inches(0.4)).text_frame
        foot.text = f"{title}   ·   {i + 1}"
        foot.paragraphs[0].font.size = Pt(11)
        foot.paragraphs[0].font.color.rgb = rgb(acc)
    p = _name(title, "pptx")
    prs.save(p)
    log.info("pptx: %d slides, %d charts", len(prs.slides), charts)
    return p
