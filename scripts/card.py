"""Draw the "GitHub at a glance" card for the profile README.

Uses public data only, so it needs no token (a token just raises the API rate limit):
- commits and pull requests authored, from GitHub's search API
- daily contributions for the last year, from the public contributions calendar
- languages: each public, non-fork repository counts equally; its language byte counts
  are turned into shares and averaged, so one large notebook can't swamp everything else.
Writes assets/card-light.svg and assets/card-dark.svg.
"""
import datetime as dt
import json
import os
import re
import urllib.error
import urllib.request
from pathlib import Path

USER = os.environ.get("GH_USER", "harsh-github007")
TOKEN = os.environ.get("GITHUB_TOKEN", "")
OUT = Path(__file__).resolve().parents[1] / "assets"
COLORS = {  # GitHub's linguist colours
    "Python": "#3572A5", "JavaScript": "#f1e05a", "Jupyter Notebook": "#DA5B0B", "TeX": "#3D6117",
    "HTML": "#e34c26", "CSS": "#663399", "TypeScript": "#3178c6", "SQL": "#e38c00", "VBA": "#867db1",
    "Shell": "#89e051", "R": "#198CE7", "Java": "#b07219", "C++": "#f34b7d", "Rust": "#dea584",
    "Lean": "#5b3f8c", "Other": "#8b949e",
}
TOP = 7
FONT = "-apple-system,Segoe UI,Helvetica,Arial,sans-serif"


def fetch(url, accept="application/vnd.github+json"):
    headers = {"Accept": accept, "User-Agent": "profile-card"}
    if TOKEN and "api.github.com" in url:
        headers["Authorization"] = f"Bearer {TOKEN}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30) as r:
        return r.read().decode()


def get(url):
    return json.loads(fetch(url))


def repos():
    out, page = [], 1
    while True:
        batch = get(f"https://api.github.com/users/{USER}/repos?per_page=100&type=owner&page={page}")
        out += [r["name"] for r in batch if not r["fork"] and not r["archived"] and r["name"] != USER]
        if len(batch) < 100:
            return out
        page += 1


def languages(names):
    total, n = {}, 0
    for name in names:
        langs = get(f"https://api.github.com/repos/{USER}/{name}/languages")
        size = sum(langs.values())
        if not size:
            continue
        n += 1
        for lang, b in langs.items():
            total[lang] = total.get(lang, 0) + b / size
    ranked = sorted(((v / n, k) for k, v in total.items()), reverse=True)
    top = [(k, v) for v, k in ranked[:TOP]]
    rest = sum(v for v, _ in ranked[TOP:])
    if rest > 0.005:
        top.append(("Other", rest))
    return top, len(total)


def count(kind, q):
    return get(f"https://api.github.com/search/{kind}?q={q}&per_page=1")["total_count"]


def calendar():
    """[(date, contributions)] for the last year, oldest first."""
    html = fetch(f"https://github.com/users/{USER}/contributions", accept="text/html")
    dates = {cid: d for d, cid in re.findall(r'data-date="([\d-]+)"\s+id="([^"]+)"', html)}
    counts = {}
    for cid, text in re.findall(r'for="([^"]+)"[^>]*>([^<]*)', html):
        if cid in dates:
            m = re.match(r"(\d+) contribution", text)
            counts[dates[cid]] = int(m.group(1)) if m else 0
    return sorted((dt.date.fromisoformat(d), c) for d, c in counts.items())


def longest_streak(days):
    best = cur = 0
    for _, c in days:
        cur = cur + 1 if c else 0
        best = max(best, cur)
    return best


MONO = "SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"


def svg(s, dark):
    if dark:
        fg, muted, bg, grid, up, down, amber, track = "#e6edf3", "#7d8590", "#0b0f17", "#1f2633", "#22c55e", "#f85149", "#f0b429", "#161b22"
    else:
        fg, muted, bg, grid, up, down, amber, track = "#0f172a", "#64748b", "#ffffff", "#e2e8f0", "#16a34a", "#dc2626", "#b7791f", "#f1f5f9"
    w, pad = 1040, 28
    inner = w - 2 * pad
    p = []

    # Header bar
    asof = f"{s['updated']:%d %b %Y}".upper()
    p.append(f'<text x="{pad}" y="34" class="tk">HRAJ</text>'
             f'<text x="{pad + 58}" y="34" class="hd">GITHUB ACTIVITY REPORT</text>'
             f'<text x="{w - pad}" y="34" class="sm" text-anchor="end">AS OF {asof} · PUBLIC DATA</text>'
             f'<line x1="0" x2="{w}" y1="52.5" y2="52.5" stroke="{grid}"/>')

    # Daily series from the first active day
    days = s["days"]
    first = next((i for i, (_, c) in enumerate(days) if c), 0)
    first = max(0, min(first - 3, len(days) - 60))
    series = days[first:]
    last28 = sum(c for _, c in days[-28:])
    prev28 = sum(c for _, c in days[-56:-28])
    if prev28:
        chg = 100 * (last28 - prev28) / prev28
        chg_txt, chg_col = (f"▲ {chg:+.0f}% vs prior 4 wks", up) if chg >= 0 else (f"▼ {chg:.0f}% vs prior 4 wks", down)
    else:
        chg_txt, chg_col = (f"▲ {last28} in last 4 wks", up)

    # KPI strip
    kpis = [("COMMITS", f"{s['commits']:,}", "all-time, public", muted),
            ("CONTRIBUTIONS 12M", f"{s['year']:,}", chg_txt, chg_col),
            ("PULL REQUESTS", f"{s['prs']:,}", "opened", muted),
            ("REPOSITORIES", f"{s['repos']}", "public, non-fork", muted),
            ("LONGEST STREAK", f"{s['streak']}d", f"busiest week {s['peak']}", muted)]
    cw = inner / len(kpis)
    for i, (label, val, sub, col) in enumerate(kpis):
        x = pad + i * cw
        if i:
            p.append(f'<line x1="{x - 14:.1f}" x2="{x - 14:.1f}" y1="72" y2="140" stroke="{grid}"/>')
        p.append(f'<text x="{x:.1f}" y="84" class="lb">{label}</text>'
                 f'<text x="{x:.1f}" y="118" class="kv">{val}</text>'
                 f'<text x="{x:.1f}" y="138" class="sm" fill="{col}" style="fill:{col}">{sub}</text>')
    p.append(f'<line x1="0" x2="{w}" y1="160.5" y2="160.5" stroke="{grid}"/>')

    # Cumulative contributions chart with volume bars
    since = f"{series[0][0]:%b %Y}".upper()
    p.append(f'<text x="{pad}" y="190" class="lb">CUMULATIVE CONTRIBUTIONS</text>'
             f'<text x="{w - pad}" y="190" class="sm" text-anchor="end">DAILY VOLUME BELOW · SINCE {since}</text>')
    x0, x1, y0, y1 = pad, w - pad - 64, 206, 356
    vol_h = 34
    n = len(series)
    step = (x1 - x0) / max(n - 1, 1)
    cum, pts = 0, []
    for i, (_, c) in enumerate(series):
        cum += c
        pts.append((x0 + i * step, cum))
    top = cum or 1
    nice = next(m for m in (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000, 10000) if m * 4 >= top)
    ymax = nice * 4
    plot_bottom = y1 - vol_h - 8
    Y = lambda v: plot_bottom - (plot_bottom - y0) * v / ymax
    for k in range(5):
        v = nice * k
        yy = Y(v)
        p.append(f'<line x1="{x0}" x2="{x1}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="{grid}" stroke-dasharray="{"" if k == 0 else "3 4"}"/>'
                 f'<text x="{x1 + 8}" y="{yy + 4:.1f}" class="ax">{v:,}</text>')
    line = " ".join(f"{x:.1f},{Y(v):.1f}" for x, v in pts)
    p.append(f'<defs><linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{up}" stop-opacity=".28"/><stop offset="1" stop-color="{up}" stop-opacity="0"/></linearGradient></defs>')
    p.append(f'<polygon points="{x0},{Y(0):.1f} {line} {pts[-1][0]:.1f},{Y(0):.1f}" fill="url(#g)"/>')
    p.append(f'<polyline points="{line}" fill="none" stroke="{up}" stroke-width="2" stroke-linejoin="round"/>')
    lx, lv = pts[-1][0], pts[-1][1]
    p.append(f'<circle cx="{lx:.1f}" cy="{Y(lv):.1f}" r="3.5" fill="{up}"/>'
             f'<rect x="{x1 + 2}" y="{Y(lv) - 10:.1f}" width="58" height="20" rx="3" fill="{up}"/>'
             f'<text x="{x1 + 31}" y="{Y(lv) + 4:.1f}" class="tag" text-anchor="middle">{lv:,}</text>')
    vpeak = max(c for _, c in series) or 1
    bw = max(step * .7, 1)
    for i, (_, c) in enumerate(series):
        if c:
            h = max(vol_h * (c / vpeak) ** .5, 1.5)
            p.append(f'<rect x="{x0 + i * step - bw / 2:.1f}" y="{y1 - h:.1f}" width="{bw:.1f}" height="{h:.1f}" fill="{muted}" opacity=".55"/>')
    last_month = None
    for i, (d, _) in enumerate(series):
        if d.month != last_month:
            if last_month is not None or d.day < 8:
                xx = x0 + i * step
                mon = f"{d:%b}".upper()
                p.append(f'<line x1="{xx:.1f}" x2="{xx:.1f}" y1="{y1}" y2="{y1 + 4}" stroke="{muted}"/>'
                         f'<text x="{xx:.1f}" y="{y1 + 18}" class="ax" text-anchor="middle">{mon}</text>')
            last_month = d.month
    p.append(f'<line x1="0" x2="{w}" y1="{y1 + 34.5}" y2="{y1 + 34.5}" stroke="{grid}"/>')

    # Language allocation table
    ty = y1 + 64
    p.append(f'<text x="{pad}" y="{ty}" class="lb">LANGUAGE ALLOCATION</text>'
             f'<text x="{w - pad}" y="{ty}" class="sm" text-anchor="end">WEIGHT = AVERAGE SHARE OF CODE PER REPOSITORY · {s["langs"]} LANGUAGES</text>')
    rows = (len(s["top"]) + 1) // 2
    colw = (inner - 40) / 2
    for i, (lang, v) in enumerate(s["top"]):
        col, row = i // rows, i % rows
        cx = pad + col * (colw + 40)
        yy = ty + 30 + row * 28
        color = COLORS.get(lang, COLORS["Other"])
        bar_x, bar_w = cx + 210, colw - 210 - 70
        p.append(f'<text x="{cx}" y="{yy}" class="ax">{i + 1:02d}</text>'
                 f'<rect x="{cx + 28}" y="{yy - 10}" width="10" height="10" rx="2" fill="{color}"/>'
                 f'<text x="{cx + 46}" y="{yy}" class="nm">{lang}</text>'
                 f'<rect x="{bar_x:.1f}" y="{yy - 8}" width="{bar_w:.1f}" height="6" rx="3" fill="{track}"/>'
                 f'<rect x="{bar_x:.1f}" y="{yy - 8}" width="{max(bar_w * v / s["top"][0][1], 2):.1f}" height="6" rx="3" fill="{color}"/>'
                 f'<text x="{cx + colw}" y="{yy}" class="pc" text-anchor="end">{100 * v:5.1f}%</text>')
        if row < rows - 1:
            p.append(f'<line x1="{cx}" x2="{cx + colw}" y1="{yy + 10.5}" y2="{yy + 10.5}" stroke="{grid}"/>')
    h = ty + 30 + (rows - 1) * 28 + 26

    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="GitHub activity report: {s['commits']} commits, {s['year']} contributions in 12 months, {s['prs']} pull requests, {s['langs']} languages">
<style>
text{{font-family:{FONT}}}
.tk{{font:700 15px {MONO};fill:{amber};letter-spacing:1px}}
.hd{{font:600 13px {MONO};fill:{fg};letter-spacing:1.5px}}
.lb{{font:600 11px {MONO};fill:{muted};letter-spacing:1.2px}}
.kv{{font:600 28px {MONO};fill:{fg}}}
.sm{{font:11px {MONO};fill:{muted};letter-spacing:.3px}}
.ax{{font:11px {MONO};fill:{muted}}}
.tag{{font:700 12px {MONO};fill:{bg}}}
.nm{{font:13px {FONT};fill:{fg}}}
.pc{{font:600 13px {MONO};fill:{fg}}}
</style>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="{bg}" stroke="{grid}"/>
<rect x="0.5" y="0.5" width="4" height="{h - 1}" fill="{amber}"/>
{"".join(p)}
</svg>
'''


TOOLKIT = [
    ("ANALYTICS", ["Python", "pandas", "NumPy", "SQL"]),
    ("BI & REPORTING", ["Excel / VBA", "Power BI", "Tableau", "Alteryx"]),
    ("CLOUD & WEB", ["AWS", "JavaScript"]),
    ("RESEARCH", ["LaTeX"]),
]


def toolkit_svg(dark):
    """A static strip of tools, drawn in the same style as the activity card."""
    if dark:
        fg, muted, bg, grid, amber, chip = "#e6edf3", "#7d8590", "#0b0f17", "#1f2633", "#f0b429", "#161b22"
    else:
        fg, muted, bg, grid, amber, chip = "#0f172a", "#64748b", "#ffffff", "#e2e8f0", "#b7791f", "#f1f5f9"
    w, pad, rowh = 1040, 28, 36
    rows = (len(TOOLKIT) + 1) // 2
    h = 56 + rows * rowh + 10
    p = [f'<text x="{pad}" y="30" class="lb">TOOLKIT</text>', f'<line x1="0" x2="{w}" y1="44.5" y2="44.5" stroke="{grid}"/>']
    left = 560  # the BI row is the widest
    widths = (left, w - 2 * pad - 40 - left)
    for i, (group, items) in enumerate(TOOLKIT):
        col, row = i // rows, i % rows
        colw = widths[col]
        x, y = pad + col * (left + 40), 56 + row * rowh
        p.append(f'<text x="{x:.1f}" y="{y + 16}" class="lb">{group.replace("&", "&amp;")}</text>')
        cx = x + 140
        for t in items:
            tw = 7.6 * len(t) + 18
            p.append(f'<rect x="{cx:.1f}" y="{y}" width="{tw:.1f}" height="24" rx="3" fill="{chip}" stroke="{grid}"/>'
                     f'<text x="{cx + tw / 2:.1f}" y="{y + 16}" class="ch" text-anchor="middle">{t}</text>')
            cx += tw + 8
        if row < rows - 1:
            p.append(f'<line x1="{x:.1f}" x2="{x + colw:.1f}" y1="{y + rowh - 5.5}" y2="{y + rowh - 5.5}" stroke="{grid}"/>')
    p.append(f'<line x1="{pad + left + 20:.1f}" x2="{pad + left + 20:.1f}" y1="56" y2="{h - 14}" stroke="{grid}"/>')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="Toolkit: {"; ".join(g + ": " + ", ".join(i) for g, i in TOOLKIT).replace("&", "and")}">
<style>.lb{{font:600 11px {MONO};fill:{muted};letter-spacing:1.2px}}.ch{{font:600 12px {MONO};fill:{fg}}}</style>
<rect x="0.5" y="0.5" width="{w - 1}" height="{h - 1}" rx="8" fill="{bg}" stroke="{grid}"/>
<rect x="0.5" y="0.5" width="4" height="{h - 1}" fill="{amber}"/>
{"".join(p)}
</svg>
'''


def commit(path, content):
    """Update a file through the contents API, so GitHub signs the commit."""
    import base64
    repo = os.environ["GITHUB_REPOSITORY"]
    url = f"https://api.github.com/repos/{repo}/contents/{path}"
    try:
        current = get(url)
        if base64.b64decode(current["content"]).decode() == content:
            return False
        sha = current["sha"]
    except urllib.error.HTTPError:
        sha = None
    body = {"message": f"Update {path}", "content": base64.b64encode(content.encode()).decode(), **({"sha": sha} if sha else {})}
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="PUT",
                                 headers={"Accept": "application/vnd.github+json", "Authorization": f"Bearer {TOKEN}"})
    urllib.request.urlopen(req, timeout=30).read()
    return True


def main():
    names = repos()
    top, nlangs = languages(names)
    days = calendar()
    s = {
        "commits": count("commits", f"author:{USER}"),
        "prs": count("issues", f"author:{USER}+type:pr"),
        "repos": len(names), "langs": nlangs, "top": top, "days": days,
        "year": sum(c for _, c in days), "streak": longest_streak(days),
        "peak": max(sum(c for _, c in days[i:i + 7]) for i in range(0, len(days), 7)),
        "updated": dt.date.today(),
    }
    OUT.mkdir(exist_ok=True)
    for dark in (False, True):
        theme = "dark" if dark else "light"
        for name, content in ((f"card-{theme}.svg", svg(s, dark)), (f"toolkit-{theme}.svg", toolkit_svg(dark))):
            (OUT / name).write_text(content)
            if os.environ.get("COMMIT") == "1":
                print(name, "updated" if commit(f"assets/{name}", content) else "unchanged")
    print({k: v for k, v in s.items() if k != "days"})


if __name__ == "__main__":
    main()
