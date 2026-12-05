"""50 looks for OCEAN's emails and documents. Each style = header gradient (3 colours), accent, title colour,
title font, ornament and a mood line (so OCEAN can pick one that fits the occasion). gmail.THEMES is built from this."""
import random

from ..core import tool

SANS = "Segoe UI,Arial,sans-serif"
SERIF = "Georgia,'Times New Roman',serif"
PALA = "'Palatino Linotype',Georgia,serif"
ROUND = "'Trebuchet MS','Segoe UI',sans-serif"
MONO = "Consolas,'Courier New',monospace"
BOLD = "'Segoe UI Semibold','Segoe UI',Arial,sans-serif"
VERD = "Verdana,Geneva,sans-serif"
TAHO = "Tahoma,Verdana,sans-serif"
GARA = "Garamond,'EB Garamond',Georgia,serif"
BOOK = "'Book Antiqua',Palatino,Georgia,serif"
CENT = "'Century Gothic','Segoe UI',sans-serif"
FRANK = "'Franklin Gothic Medium','Arial Narrow',Arial,sans-serif"
CAMB = "Cambria,Georgia,serif"
CAND = "Candara,'Trebuchet MS',sans-serif"
CONS = "Constantia,Georgia,serif"
CORB = "Corbel,'Segoe UI',sans-serif"
IMPACT = "Impact,'Arial Black',sans-serif"
LUCI = "'Lucida Bright',Georgia,serif"
COMIC = "'Comic Sans MS','Trebuchet MS',cursive"
SCRIPT = "'Segoe Script','Brush Script MT',cursive"
PRINT = "'Segoe Print','Comic Sans MS',cursive"

# name: (c1, c2, c3, accent, title colour, font, ornament, mood)
RAW = {
    "royal":      ("#312e81", "#4338ca", "#6d28d9", "#4338ca", "#fde68a", PALA, "♛ ✦ ♛", "regal, important announcements"),
    "sunset":     ("#f97316", "#ef4444", "#db2777", "#ea580c", "#ffffff", SANS, "☀ ✦ ☀", "warm, friendly updates"),
    "forest":     ("#064e3b", "#047857", "#10b981", "#047857", "#ecfdf5", SERIF, "🌿 ✦ 🌿", "calm, nature, wellness"),
    "rose":       ("#fb7185", "#f43f5e", "#be123c", "#e11d48", "#ffffff", PALA, "❀ ❀ ❀", "love, thanks, gentle notes"),
    "midnight":   ("#020617", "#0f172a", "#1e293b", "#6366f1", "#c7d2fe", BOLD, "✧ ✧ ✧", "sleek, night, tech"),
    "mint":       ("#99f6e4", "#5eead4", "#14b8a6", "#0d9488", "#064e3b", ROUND, "✿ ✦ ✿", "fresh, light, cheerful"),
    "lavender":   ("#ddd6fe", "#c4b5fd", "#a78bfa", "#7c3aed", "#2e1065", ROUND, "❁ ❁ ❁", "soft, soothing, personal"),
    "coral":      ("#fda4af", "#fb923c", "#f97316", "#ea580c", "#ffffff", ROUND, "✺ ✦ ✺", "fun, summer, invitations"),
    "sapphire":   ("#1e3a8a", "#1d4ed8", "#3b82f6", "#1d4ed8", "#ffffff", SANS, "◆ ◆ ◆", "trustworthy, business"),
    "emerald":    ("#065f46", "#059669", "#34d399", "#059669", "#ffffff", SERIF, "❖ ❖ ❖", "growth, success, finance"),
    "ruby":       ("#7f1d1d", "#b91c1c", "#ef4444", "#b91c1c", "#fff1f2", PALA, "♦ ♦ ♦", "bold, passionate, urgent"),
    "amber":      ("#78350f", "#b45309", "#f59e0b", "#b45309", "#fffbeb", SERIF, "✶ ✶ ✶", "harvest, warm, rich"),
    "slate":      ("#1e293b", "#334155", "#475569", "#334155", "#f1f5f9", SANS, "", "neutral, formal reports"),
    "sky":        ("#bae6fd", "#7dd3fc", "#38bdf8", "#0284c7", "#0c4a6e", ROUND, "☁ ✦ ☁", "airy, light, travel"),
    "peach":      ("#fed7aa", "#fdba74", "#fb923c", "#ea580c", "#7c2d12", ROUND, "✿ ✿ ✿", "sweet, casual, friends"),
    "cherry":     ("#fecdd3", "#fb7185", "#e11d48", "#be123c", "#ffffff", ROUND, "🍒 ✦ 🍒", "playful, cute"),
    "galaxy":     ("#0f0529", "#4c1d95", "#be185d", "#a855f7", "#f5d0fe", BOLD, "✦ ☄ ✦", "cosmic, futuristic, AI"),
    "aurora":     ("#064e3b", "#0891b2", "#7c3aed", "#0891b2", "#ecfeff", SANS, "✧ ✦ ✧", "magical, northern lights"),
    "desert":     ("#92400e", "#d97706", "#fcd34d", "#b45309", "#fffbeb", SERIF, "☼ ✦ ☼", "adventure, travel stories"),
    "autumn":     ("#7c2d12", "#c2410c", "#eab308", "#c2410c", "#fff7ed", PALA, "🍁 ✦ 🍁", "cosy, seasonal"),
    "spring":     ("#bbf7d0", "#86efac", "#f9a8d4", "#16a34a", "#14532d", ROUND, "🌸 ✦ 🌸", "new beginnings, bloom"),
    "winter":     ("#e0f2fe", "#bae6fd", "#94a3b8", "#0369a1", "#0c4a6e", SERIF, "❄ ✦ ❄", "cool, holidays, calm"),
    "diwali":     ("#7c2d12", "#ea580c", "#facc15", "#c2410c", "#fffbeb", PALA, "🪔 ✦ 🪔", "Diwali wishes, festive lights"),
    "holi":       ("#ec4899", "#f59e0b", "#22c55e", "#db2777", "#ffffff", ROUND, "🎨 ✦ 🎨", "Holi, colourful celebration"),
    "birthday":   ("#f472b6", "#a855f7", "#38bdf8", "#c026d3", "#ffffff", ROUND, "🎉 🎂 🎉", "birthday wishes"),
    "wedding":    ("#fdf2f8", "#fbcfe8", "#f9a8d4", "#be185d", "#831843", PALA, "💍 ❦ 💍", "weddings, engagements, elegant invites"),
    "corporate":  ("#0f172a", "#1e3a8a", "#2563eb", "#1e3a8a", "#ffffff", SANS, "", "corporate, client, official"),
    "startup":    ("#4f46e5", "#7c3aed", "#ec4899", "#6d28d9", "#ffffff", BOLD, "🚀 ✦ 🚀", "pitch, launch, product"),
    "neon":       ("#0a0a0a", "#111827", "#1f2937", "#22d3ee", "#22d3ee", BOLD, "⚡ ✦ ⚡", "gaming, tech, bold"),
    "retro":      ("#f59e0b", "#ef4444", "#8b5cf6", "#dc2626", "#fffbeb", MONO, "★ ★ ★", "fun, nostalgic, 80s"),
    "vintage":    ("#78716c", "#a8a29e", "#d6d3d1", "#57534e", "#1c1917", SERIF, "❧ ❧ ❧", "classic letters, stories"),
    "newspaper":  ("#fafaf9", "#f5f5f4", "#e7e5e4", "#1c1917", "#1c1917", SERIF, "— ✦ —", "newsletter, articles"),
    "mono":       ("#000000", "#171717", "#262626", "#000000", "#ffffff", BOLD, "", "minimal black & white"),
    "pastel":     ("#fbcfe8", "#ddd6fe", "#bfdbfe", "#8b5cf6", "#4c1d95", ROUND, "✿ ✦ ✿", "soft, kawaii, gentle"),
    "candy":      ("#f9a8d4", "#f472b6", "#c084fc", "#db2777", "#ffffff", ROUND, "🍬 ✦ 🍬", "sweet, kids, fun"),
    "chocolate":  ("#3f2a1d", "#6b4226", "#a0673f", "#6b4226", "#fde68a", SERIF, "✦ ✦ ✦", "rich, warm, premium food"),
    "coffee":     ("#44403c", "#78716c", "#d6b98c", "#78350f", "#fef3c7", SERIF, "☕ ✦ ☕", "cafe, cosy catch-ups"),
    "matcha":     ("#365314", "#65a30d", "#bef264", "#4d7c0f", "#f7fee7", ROUND, "🍵 ✦ 🍵", "zen, healthy, calm"),
    "ice":        ("#ecfeff", "#a5f3fc", "#67e8f9", "#0891b2", "#164e63", SANS, "❄ ❄ ❄", "cool, crisp, clean"),
    "fire":       ("#450a0a", "#dc2626", "#f97316", "#dc2626", "#fff7ed", BOLD, "🔥 ✦ 🔥", "energetic, sale, hype"),
    "gold":       ("#1c1917", "#44403c", "#78716c", "#ca8a04", "#facc15", PALA, "✦ ♛ ✦", "luxury, VIP, premium"),
    "silver":     ("#e5e7eb", "#d1d5db", "#9ca3af", "#4b5563", "#111827", SANS, "◇ ◇ ◇", "polished, professional"),
    "rainbow":    ("#ef4444", "#eab308", "#3b82f6", "#7c3aed", "#ffffff", ROUND, "🌈 ✦ 🌈", "pride, joy, celebration"),
    "tropical":   ("#0d9488", "#22c55e", "#facc15", "#0f766e", "#ffffff", ROUND, "🌴 ✦ 🌺", "vacation, summer, beach"),
    "lotus":      ("#fce7f3", "#f9a8d4", "#ec4899", "#be185d", "#500724", PALA, "🪷 ✦ 🪷", "spiritual, peaceful, devotional"),
    "saffron":    ("#9a3412", "#ea580c", "#fb923c", "#ea580c", "#fff7ed", PALA, "🕉 ✦ 🕉", "Indian, devotional, puja"),
    "indigo":     ("#1e1b4b", "#3730a3", "#6366f1", "#4338ca", "#e0e7ff", SANS, "✦ ✦ ✦", "deep, thoughtful"),
    "teal":       ("#134e4a", "#0f766e", "#2dd4bf", "#0f766e", "#f0fdfa", SANS, "◈ ◈ ◈", "balanced, modern health"),
}

# the six original looks keep their names
BASE = ["simple", "designed", "decorative", "elegant", "modern", "ocean"]

RAW.update({
    "blush":      ("#fff1f2", "#fecdd3", "#fda4af", "#e11d48", "#881337", SCRIPT, "♡ ✦ ♡", "romantic, sweet notes"),
    "valentine":  ("#be123c", "#e11d48", "#fb7185", "#be123c", "#ffffff", SCRIPT, "💖 ✦ 💖", "love letters, Valentine"),
    "christmas":  ("#14532d", "#15803d", "#dc2626", "#b91c1c", "#ffffff", BOOK, "🎄 ✦ 🎅", "Christmas, holidays"),
    "newyear":    ("#0f172a", "#7c3aed", "#facc15", "#7c3aed", "#fde68a", IMPACT, "🎆 ✦ 🎇", "New Year wishes"),
    "eid":        ("#064e3b", "#047857", "#d4af37", "#047857", "#fef9c3", BOOK, "🌙 ✦ ⭐", "Eid wishes"),
    "rakhi":      ("#9d174d", "#db2777", "#f59e0b", "#db2777", "#fffbeb", PALA, "🧵 ✦ 🧵", "Raksha Bandhan"),
    "ganesh":     ("#9a3412", "#f97316", "#fde047", "#ea580c", "#ffffff", BOOK, "🐘 ✦ 🌺", "Ganesh Chaturthi, blessings"),
    "navratri":   ("#831843", "#c026d3", "#f97316", "#be185d", "#ffffff", PALA, "🪔 ✦ 💃", "Navratri, garba"),
    "independence": ("#ff9933", "#ffffff", "#138808", "#138808", "#000080", FRANK, "🇮🇳 ✦ 🇮🇳", "Independence/Republic Day"),
    "graduation": ("#1e3a8a", "#1d4ed8", "#facc15", "#1d4ed8", "#ffffff", CAMB, "🎓 ✦ 🎓", "results, graduation, congrats"),
    "babyblue":   ("#e0f2fe", "#bae6fd", "#fbcfe8", "#0284c7", "#0c4a6e", PRINT, "👶 ✦ 🍼", "baby shower, newborn"),
    "anniversary": ("#4c0519", "#9f1239", "#d4af37", "#9f1239", "#fef3c7", SCRIPT, "💞 ✦ 💞", "anniversary wishes"),
    "condolence": ("#f5f5f4", "#e7e5e4", "#d6d3d1", "#57534e", "#292524", GARA, "🕊", "condolence, sympathy, serious"),
    "thankyou":   ("#fef3c7", "#fde68a", "#fbbf24", "#b45309", "#78350f", SCRIPT, "🙏 ✦ 🙏", "thank-you notes"),
    "invoice":    ("#ffffff", "#f8fafc", "#e2e8f0", "#0f172a", "#0f172a", FRANK, "", "invoices, bills, receipts"),
    "resume":     ("#111827", "#1f2937", "#374151", "#2563eb", "#ffffff", CAMB, "", "CV, job application"),
    "legal":      ("#fafaf9", "#e7e5e4", "#d6d3d1", "#1c1917", "#1c1917", GARA, "§", "legal, notices, agreements"),
    "academic":   ("#1e3a8a", "#334155", "#64748b", "#1e3a8a", "#ffffff", LUCI, "", "school, college, assignments"),
    "medical":    ("#ecfeff", "#a5f3fc", "#22d3ee", "#0e7490", "#164e63", CORB, "✚ ✦ ✚", "health, clinic, reports"),
    "fitness":    ("#14532d", "#16a34a", "#a3e635", "#16a34a", "#ffffff", IMPACT, "💪 ✦ 🏃", "gym, fitness plans"),
    "food":       ("#7c2d12", "#ea580c", "#fde047", "#c2410c", "#ffffff", CAND, "🍕 ✦ 🍜", "menus, food, recipes"),
    "travel":     ("#0c4a6e", "#0369a1", "#f59e0b", "#0369a1", "#ffffff", CENT, "✈ ✦ 🗺", "trips, itineraries"),
    "music":      ("#1e1b4b", "#7c3aed", "#ec4899", "#7c3aed", "#ffffff", BOLD, "♪ ♫ ♪", "music, playlists, events"),
    "gaming":     ("#052e16", "#16a34a", "#22d3ee", "#16a34a", "#bbf7d0", IMPACT, "🎮 ✦ 🕹", "gaming, esports"),
    "cricket":    ("#14532d", "#15803d", "#e2e8f0", "#15803d", "#ffffff", FRANK, "🏏 ✦ 🏏", "cricket, sports"),
    "cinema":     ("#0a0a0a", "#7f1d1d", "#b91c1c", "#b91c1c", "#fde68a", IMPACT, "🎬 ✦ 🍿", "movies, film updates"),
    "youtube":    ("#7f1d1d", "#dc2626", "#ef4444", "#dc2626", "#ffffff", BOLD, "▶ ✦ ▶", "YouTube channel updates"),
    "instagram":  ("#f59e0b", "#e11d48", "#7c3aed", "#db2777", "#ffffff", CENT, "📸 ✦ 📸", "social media, creators"),
    "techblue":   ("#0b1120", "#1e40af", "#06b6d4", "#0ea5e9", "#e0f2fe", CONS, "⌘ ✦ ⌘", "software, product docs"),
    "terminal":   ("#000000", "#052e16", "#14532d", "#22c55e", "#22c55e", MONO, "> _", "coding, hacker, dev logs"),
    "blueprint":  ("#1e3a8a", "#1e40af", "#2563eb", "#1e40af", "#dbeafe", MONO, "⊞ ✦ ⊞", "plans, engineering, specs"),
    "paper":      ("#fffbeb", "#fef3c7", "#fde68a", "#92400e", "#78350f", PRINT, "✎ ✦ ✎", "handwritten feel, notes"),
    "chalkboard": ("#1c2e1c", "#22402a", "#2f5233", "#16a34a", "#f0fdf4", PRINT, "✏ ✦ ✏", "teaching, study notes"),
    "comic":      ("#facc15", "#fb923c", "#38bdf8", "#ea580c", "#1e1b4b", COMIC, "💥 ✦ 💥", "comic, funny, kids"),
    "bubblegum":  ("#fbcfe8", "#f9a8d4", "#a5f3fc", "#db2777", "#831843", COMIC, "🫧 ✦ 🫧", "cute, playful"),
    "lemon":      ("#fef9c3", "#fde047", "#a3e635", "#a16207", "#365314", CAND, "🍋 ✦ 🍋", "zesty, fresh, summer"),
    "grape":      ("#3b0764", "#6b21a8", "#a855f7", "#7e22ce", "#f3e8ff", CAND, "🍇 ✦ 🍇", "rich purple, creative"),
    "ocean_deep": ("#082f49", "#075985", "#0891b2", "#0e7490", "#cffafe", CENT, "🐋 ✦ 🌊", "deep sea, calm power"),
    "sand":       ("#fef3c7", "#fde68a", "#d6d3d1", "#a16207", "#44403c", GARA, "⌇ ✦ ⌇", "beige, soft, natural"),
    "earth":      ("#3f2a1d", "#57534e", "#65a30d", "#4d7c0f", "#fef9c3", CAMB, "🌍 ✦ 🌱", "eco, sustainability"),
    "storm":      ("#1f2937", "#374151", "#6b7280", "#4b5563", "#e5e7eb", FRANK, "⚡ ✦ ⛈", "serious, dramatic"),
    "sunrise":    ("#fde68a", "#fdba74", "#f472b6", "#ea580c", "#7c2d12", CENT, "🌅 ✦ 🌅", "good morning, positive"),
    "moonlight":  ("#0f172a", "#1e293b", "#475569", "#94a3b8", "#e2e8f0", LUCI, "☾ ✦ ☾", "good night, calm"),
    "crystal":    ("#f0f9ff", "#e0e7ff", "#f5d0fe", "#6366f1", "#312e81", CONS, "◇ ✦ ◇", "clean, premium, glassy"),
    "bronze":     ("#431407", "#9a3412", "#d97706", "#b45309", "#ffedd5", BOOK, "❖ ✦ ❖", "classic, trophies, awards"),
    "platinum":   ("#f8fafc", "#e2e8f0", "#cbd5e1", "#334155", "#0f172a", CENT, "✧ ✦ ✧", "luxury minimal, VIP"),
})
NAMES = BASE + list(RAW)


def _tint(hexc, k=0.9):
    r, g, b = (int(hexc[i:i + 2], 16) for i in (1, 3, 5))
    return "#%02x%02x%02x" % (int(r + (255 - r) * k), int(g + (255 - g) * k), int(b + (255 - b) * k))


def themes():
    """THEMES rows for gmail.py: accent, tint, band gradient, band fallback, title colour, font, ornament, frame, bg."""
    out = {}
    for name, (c1, c2, c3, acc, tcol, font, orn, _mood) in RAW.items():
        out[name] = (acc, _tint(acc, .9), f"linear-gradient(120deg,{c1} 0%,{c2} 55%,{c3} 100%)", c2, tcol, font, orn,
                     _tint(acc, .55), _tint(acc, .95))
    return out


def pick(style):
    if (style or "").lower() in ("surprise", "random", "any"):
        return random.choice(NAMES[2:])
    return style if style in NAMES else "designed"


@tool("List OCEAN's 100 email/document styles with the mood each fits, so you can pick the right one "
      "(or tell the owner a few to choose from). 'surprise' picks a random one.",
      occasion=("str", "Optional occasion to suggest styles for (birthday, business, Diwali, love, tech…)", False))
def email_styles(occasion: str = ""):
    base = {"simple": "plain formal", "designed": "colour header card (default)", "decorative": "festive ornaments",
            "elegant": "dark + gold classic", "modern": "bold dark tech", "ocean": "blue waves"}
    rows = [{"style": k, "mood": v} for k, v in base.items()] + [{"style": k, "mood": v[7]} for k, v in RAW.items()]
    if occasion:
        o = occasion.lower()
        hits = [r for r in rows if any(w in r["mood"] for w in o.split()) or o in r["style"]]
        if hits:
            return {"suggested": hits[:6], "total_styles": len(rows)}
    return {"styles": rows, "total": len(rows)}
