"""Make real documents for the owner (free, all on the laptop): Excel (.xlsx), PDF and Word (.docx), in a plain,
designed or decorative look — ready to open, share on Drive or attach to an email (email_send attachments=[path])."""
import csv
import html as H
import io
import re
import subprocess
import time
from pathlib import Path

from ..core import tool, log

OUT = Path.home() / "Documents" / "OCEAN"
LAST = []                        # files made in this session, newest last (for attachments=["last"])


def resolve(a):
    """Turn whatever the model passed as an attachment into a real file: "last"/"latest" = newest document made;
    a slightly wrong path or just a name = the matching file in Documents/OCEAN, Downloads, Desktop or Documents."""
    a = str(a or "").strip().strip('"')
    if a.lower() in ("last", "latest", "last_document", "the document", "pdf", "excel", "word"):
        if LAST:
            if a.lower() in ("pdf", "excel", "word"):
                ext = {"pdf": ".pdf", "excel": ".xlsx", "word": ".docx"}[a.lower()]
                hit = [x for x in LAST if x.suffix == ext]
                return hit[-1] if hit else None
            return LAST[-1]
        files = sorted(OUT.glob("*.*"), key=lambda f: f.stat().st_mtime) if OUT.exists() else []
        return files[-1] if files else None
    p = Path(a).expanduser()
    if p.exists():
        return p
    name = p.name.lower()
    stem = re.sub(r"[^a-z0-9]", "", p.stem.lower())
    roots = [OUT, Path.home() / "OneDrive" / "Documents" / "OCEAN", Path.home() / "Downloads",
             Path.home() / "OneDrive" / "Desktop", Path.home() / "Desktop", Path.home() / "Documents"]
    for r in roots:
        if r.exists():
            for f in r.glob("*.*"):
                if f.name.lower() == name:
                    return f
    for r in roots:                                   # loose: same letters ignoring punctuation
        if r.exists() and stem:
            cands = [f for f in r.glob("*.*") if stem[:25] in re.sub(r"[^a-z0-9]", "", f.stem.lower())]
            if cands:
                return max(cands, key=lambda f: f.stat().st_mtime)
    return None
EDGE = [Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")]


def _name(title, ext):
    OUT.mkdir(parents=True, exist_ok=True)
    base = re.sub(r"[^\w\- ]+", "", title or "OCEAN document").strip()[:60].replace(" ", "_") or "OCEAN_document"
    p = OUT / f"{base}.{ext}"
    i = 2
    while p.exists():
        p = OUT / f"{base}_{i}.{ext}"
        i += 1
    return p


def _rows(table: str):
    """Rows from CSV text, a markdown table ('| a | b |') or tab-separated text."""
    t = (table or "").strip()
    if not t:
        return []
    lines = [l for l in t.splitlines() if l.strip()]
    if all("|" in l for l in lines[:2]):
        rows = []
        for l in lines:
            if re.match(r"^\s*\|?\s*:?-{2,}", l):
                continue
            rows.append([c.strip() for c in l.strip().strip("|").split("|")])
        return rows
    if "\t" in lines[0]:
        return [l.split("\t") for l in lines]
    return [r for r in csv.reader(io.StringIO(t))]


def _num(v):
    s = str(v).replace(",", "").replace("₹", "").strip()
    try:
        return int(s) if re.fullmatch(r"-?\d+", s) else float(s) if re.fullmatch(r"-?\d+\.\d+", s) else v
    except Exception:
        return v


# ------------------------------------------------------------------ Excel
def _xl_chart(ws, rows, r0, chart, title):
    """Add a real Excel chart when the sheet has numbers: pie (shares), bar (compare) or line (trend)."""
    if chart == "none" or len(rows) < 3:
        return
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    head, body = rows[0], rows[1:]
    num_cols = []
    for j in range(1, len(head)):
        vals = [r[j] if j < len(r) else "" for r in body]
        ok = sum(isinstance(_num(v), (int, float)) for v in vals)
        if ok >= max(2, len(body) * 0.6):
            num_cols.append(j)
    if not num_cols:
        return
    kind = chart if chart in ("pie", "bar", "line", "column") else ("pie" if len(body) <= 8 and len(num_cols) == 1
                                                                      else "bar")
    n = min(len(body), 25)
    cats = Reference(ws, min_col=1, min_row=r0 + 1, max_row=r0 + n)
    if kind == "pie":
        ch = PieChart()
        ch.add_data(Reference(ws, min_col=num_cols[0] + 1, min_row=r0, max_row=r0 + n), titles_from_data=True)
    else:
        ch = LineChart() if kind == "line" else BarChart()
        if kind == "bar":
            ch.type = "bar"
        for j in num_cols[:3]:
            ch.add_data(Reference(ws, min_col=j + 1, min_row=r0, max_row=r0 + n), titles_from_data=True)
        ch.y_axis.title = str(head[num_cols[0]])
    ch.set_categories(cats)
    ch.title = title
    ch.height, ch.width = 9, 17
    from openpyxl.utils import get_column_letter
    ws.add_chart(ch, f"{get_column_letter(len(head) + 2)}{r0}")


def make_excel(title, rows, style="designed", notes="", chart="auto"):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws = wb.active
    ws.title = (title or "Sheet")[:30]
    from .gmail import THEMES
    th = THEMES.get(style, THEMES["designed"])
    _h = lambda c: c.lstrip("#").upper()[:6] if c.startswith("#") else "4F46E5"
    font_name = th[5].split(",")[0].strip("'\" ")
    pal_theme = (_h(th[0]), "FFFFFF", _h(th[1]))
    pal = {"simple": ("FFFFFF", "1F2937", "F3F4F6"), "designed": ("4F46E5", "FFFFFF", "EEF2FF"),
           "decorative": ("C026D3", "FFFFFF", "FDF4FF"), "elegant": ("A16207", "FFFFFF", "FEFCE8"),
           "modern": ("0F172A", "38BDF8", "F0F9FF"), "ocean": ("0369A1", "FFFFFF", "E0F2FE")}.get(style, pal_theme)
    ncol = max((len(r) for r in rows), default=1)
    r0 = 1
    if title:
        ws.cell(1, 1, ("✦ " + title + " ✦") if style == "decorative" else title).font = Font(bold=True, size=16, name=font_name,
                                                                                              color=pal[0] if style != "simple" else "111827")
        ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(ncol, 1))
        ws.row_dimensions[1].height = 28
        r0 = 3
    thin = Side(style="thin", color="D1D5DB")
    for i, row in enumerate(rows):
        for j, v in enumerate(row):
            c = ws.cell(r0 + i, j + 1, _num(v) if i else v)
            c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
            c.alignment = Alignment(vertical="center", wrap_text=True)
            if i == 0:
                c.font = Font(bold=True, color=pal[1], name=font_name)
                c.fill = PatternFill("solid", fgColor=pal[0] if style != "simple" else "E5E7EB")
                c.alignment = Alignment(horizontal="center", vertical="center")
            elif i % 2 == 0 and style != "simple":
                c.fill = PatternFill("solid", fgColor=pal[2])
    for j in range(ncol):
        width = max((len(str(r[j])) for r in rows if j < len(r)), default=8)
        ws.column_dimensions[get_column_letter(j + 1)].width = min(max(10, width + 3), 60)
    if rows:
        ws.freeze_panes = ws.cell(r0 + 1, 1)
        ws.auto_filter.ref = f"A{r0}:{get_column_letter(ncol)}{r0 + len(rows) - 1}"
    if notes:
        ws.cell(r0 + len(rows) + 1, 1, notes).font = Font(italic=True, color="6B7280")
    _xl_chart(ws, rows, r0, chart, title)
    p = _name(title, "xlsx")
    wb.save(p)
    return p


# ------------------------------------------------------------------ PDF (designed HTML -> Edge, free)
def _table_html(rows, style):
    if not rows:
        return ""
    head = "".join(f"<th>{H.escape(str(c))}</th>" for c in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{H.escape(str(c))}</td>" for c in r) + "</tr>" for r in rows[1:])
    return f'<table class="t"><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def page_html(title, content, rows=None, style="designed"):
    from .gmail import _md, THEMES
    from .styles import pick
    style = pick(style)
    acc, tint, band, band_fb, tcol, hfont, orn, frame, bg = THEMES.get(style, THEMES["designed"])
    simple, modern = style == "simple", style == "modern"
    framed = style in ("decorative", "elegant", "ocean")
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
@page{{size:A4;margin:14mm}} body{{font:13.5px/1.65 'Segoe UI','Nirmala UI',Arial,sans-serif;color:#1e293b;margin:0}}
.band{{background:{band};color:{tcol};padding:24px 28px;border-radius:{'0' if simple or modern else '14px'};
 {'border-bottom:3px solid #111827;' if simple else ''}{'border-left:8px solid ' + acc + ';' if modern else ''}}}
.band h1{{margin:0;font:700 {'26px' if not modern else '28px'} {hfont};{'text-transform:uppercase;letter-spacing:.05em;' if modern else ''}}}
.band small{{opacity:.85;color:{'#cbd5e1' if style in ('elegant', 'modern') else 'inherit'}}}
.orn{{text-align:center;color:{acc};letter-spacing:.6em;margin:14px 0 4px;font-size:13px}}
.wrap{{padding:8px 6px}} h2{{color:{acc};font-family:{hfont}}}
.t{{border-collapse:collapse;width:100%;margin:14px 0;font-size:12.5px}}
.t th{{background:{acc};color:#fff;padding:8px;text-align:left}}
.t td{{padding:7px 8px;border-bottom:1px solid #e5e7eb}} .t tr:nth-child(even) td{{background:{tint}}}
.frame{{{('border:2px solid ' + frame + ';border-radius:18px;padding:16px;box-shadow:0 0 0 6px ' + tint + ' inset') if framed else ''}}}
table, tr, h2, li, p, div {{page-break-inside:avoid}} h2{{page-break-after:avoid}}
</style></head><body><div class="frame">
<div class="band"><h1>{('✦ ' if style == 'decorative' else '')}{H.escape(title or '')}{(' ✦' if style == 'decorative' else '')}</h1>
<small>{time.strftime('%d %B %Y')}</small></div>
{f'<div class="orn">{orn}</div>' if orn else ''}
<div class="wrap">{_md(content or '', style)}{_table_html(rows or [], style)}</div>
{f'<div class="orn">{orn}</div>' if orn else ''}
</div></body></html>"""


def make_pdf(title, content, rows=None, style="designed"):
    edge = next((e for e in EDGE if e.exists()), None)
    if not edge:
        raise RuntimeError("Microsoft Edge not found (needed to print the PDF)")
    p = _name(title, "pdf")
    tmp = p.with_suffix(".html")
    tmp.write_text(page_html(title, content, rows, style), encoding="utf-8")
    subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                    f"--print-to-pdf={p}", tmp.as_uri()], timeout=90, capture_output=True,
                   creationflags=0x08000000)
    tmp.unlink(missing_ok=True)
    if not p.exists():
        raise RuntimeError("PDF printing failed")
    return p


# ------------------------------------------------------------------ Word
def make_word(title, content, rows=None, style="designed"):
    import docx
    from docx.shared import Pt, RGBColor
    d = docx.Document()
    col = {"simple": RGBColor(0x11, 0x18, 0x27), "designed": RGBColor(0x4F, 0x46, 0xE5),
           "decorative": RGBColor(0xC0, 0x26, 0xD3), "elegant": RGBColor(0xA1, 0x62, 0x07),
           "modern": RGBColor(0x0F, 0x17, 0x2A), "ocean": RGBColor(0x03, 0x69, 0xA1)}.get(style, None)
    if col is None:
        from .gmail import THEMES
        a = THEMES.get(style, THEMES["designed"])[0].lstrip("#")
        col = RGBColor(int(a[0:2], 16), int(a[2:4], 16), int(a[4:6], 16))
    h = d.add_heading(("✦ " + title + " ✦") if style == "decorative" else title, 0)
    for r in h.runs:
        r.font.color.rgb = col
    for line in (content or "").splitlines():
        s = line.strip()
        if not s:
            continue
        if s.startswith("#"):
            hh = d.add_heading(s.lstrip("# "), 2)
            for r in hh.runs:
                r.font.color.rgb = col
        elif re.match(r"^[-•]\s+", s):
            d.add_paragraph(re.sub(r"^[-•]\s+", "", s).replace("**", ""), style="List Bullet")
        elif re.match(r"^\d+[.)]\s+", s):
            d.add_paragraph(re.sub(r"^\d+[.)]\s+", "", s).replace("**", ""), style="List Number")
        else:
            para = d.add_paragraph()
            for k, part in enumerate(re.split(r"\*\*", s)):
                run = para.add_run(part)
                run.bold = k % 2 == 1
                run.font.size = Pt(11)
    if rows:
        t = d.add_table(rows=len(rows), cols=max(len(r) for r in rows))
        t.style = "Light Grid Accent 1" if style != "simple" else "Table Grid"
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                t.cell(i, j).text = str(v)
    p = _name(title, "docx")
    d.save(p)
    return p


@tool("Make a real document file: Excel (.xlsx), PDF or Word (.docx), in a 'simple', 'designed' or 'decorative' "
      "look. BEST: give brief + pages and OCEAN's writer brain writes the full content to that length (a '4 page "
      "PDF' really becomes 4 pages). Or give ready content (light markdown) and/or a table (CSV / markdown). Saved in "
      "Documents/OCEAN; attach to an email with email_send(attachments=[file]) or upload to Drive.",
      kind=("str", "excel / pdf / word", True, ["excel", "pdf", "word"]), title=("str", "Document title"),
      brief=("str", "What the document must contain (topic, points, audience) — the writer brain writes it", False),
      pages=("str", "Length in pages when using brief, e.g. '2', '4'", False),
      content=("str", "Ready body text (light markdown) if you already have it", False),
      table=("str", "Table as CSV or markdown table", False),
      style=("str", "One of OCEAN's 50 styles (email_styles lists them), e.g. designed, decorative, elegant, birthday, diwali, corporate, galaxy; or surprise", False, ["simple", "designed", "decorative", "elegant", "modern", "ocean"]),
      language=("str", "English / Hindi / Hinglish", False),
      chart=("str", "Excel chart: auto (default) / pie / bar / line / none", False),
      email_to=("str", "If the owner said to EMAIL it: the address. OCEAN makes it, attaches it, sends it, then deletes it from the laptop (one step).", False),
      email_subject=("str", "Email subject (optional)", False))
def make_document(kind: str, title: str, brief: str = "", pages: str = "", content: str = "", table: str = "",
                  style: str = "designed", language: str = "English", chart: str = "auto", email_to: str = "",
                  email_subject: str = ""):
    if brief and kind != "excel":
        from .writer import write
        try:
            pg = float(re.findall(r"[\d.]+", str(pages))[0]) if re.findall(r"[\d.]+", str(pages)) else 1.5
        except Exception:
            pg = 1.5
        content = write("document", f"Title: {title}\n{brief}\n{content}", pg, style, language)
    from .styles import pick
    style = pick(style)
    if kind == "excel" and brief and not table:            # writer brain fills the whole sheet
        from .writer import write_table
        table = write_table(f"Title: {title}\n{brief}\n{content}", 0, language)
    rows = _rows(table)
    if kind == "excel":
        if not rows:
            rows = [[l] for l in (content or brief or "").splitlines() if l.strip()] or [[title]]
        p = make_excel(title, rows, style, chart=chart)
    elif kind == "pdf":
        p = make_pdf(title, content, rows, style)
    else:
        p = make_word(title, content, rows, style)
    log.info("document made: %s", p.name)
    LAST.append(p)
    words = len(re.findall(r"\w+", content or ""))
    if kind == "excel" and len(rows) < 3:
        return {"error": "The Excel sheet came out empty — give the data as a table or a clearer brief",
                "file": str(p)}
    res = {"file": str(p), "name": p.name, "kind": kind, "style": style, "words": words,
            "rows": max(0, len(rows) - 1) if kind == "excel" else None,
            "approx_pages": round(words / 450, 1),
            "next": "To email it use email_send(..., attachments=[\"last\"]) — no need to type the path."}
    if email_to and res.get("file"):
        from .mail import email_made_file
        res.update(email_made_file(res["file"], email_to, email_subject or res.get("name", "")))
    return res
