"""Draw the profile's activity panel as SVG from the GitHub GraphQL API. Standard library only.

usage: GITHUB_TOKEN=... python scripts/stats.py <login> <output dir>
       python scripts/stats.py --check
"""
import datetime as dt
import html
import json
import math
import os
import pathlib
import sys
import urllib.request

GLYPHS = json.loads((pathlib.Path(__file__).parent / "glyphs.json").read_text("utf-8"))
THEMES = {
    "light": dict(bg="#e9f0eb", ink="#14433a", mid="#5f8f80", faint="#bfd3c8", acc="#c9540f"),
    "dark": dict(bg="#0c1614", ink="#cde5d8", mid="#5d9483", faint="#1f3a33", acc="#f58a3c"),
}
W, H = 840, 520


def text(s, x, y, size, weight="r", anchor="start"):
    """Text as outlines, so it looks the same on every machine."""
    k, adv = size / 1000, GLYPHS["adv"] * size / 1000
    x -= adv * len(s) * {"start": 0, "middle": 0.5, "end": 1}[anchor]
    out = []
    for i, ch in enumerate(s):
        d = GLYPHS[weight].get(ch, GLYPHS[weight]["?"])
        if d:
            out.append(f'<path transform="translate({x + i * adv:.2f} {y:.2f}) scale({k:.4f})" d="{d}"/>')
    return "".join(out)


def streaks(days, today):
    """days: {iso date: count}. A day that is not over yet does not break the current streak."""
    longest = run = 0
    for d in sorted(d for d in days if d <= today):
        if days[d]:
            run += 1
            longest = max(longest, run)
        elif d != today:
            run = 0
    return run, longest


def curve(values, x0, x1, n=420):
    """Cosine-interpolated samples of values across x0..x1."""

    pts = []
    for i in range(n + 1):
        t = i / n * (len(values) - 1)
        a = min(int(t), len(values) - 2)
        u = (1 - math.cos((t - a) * math.pi)) / 2
        pts.append((x0 + (x1 - x0) * i / n, values[a] * (1 - u) + values[a + 1] * u))
    return pts


def panel(d, theme):
    c = THEMES[theme]
    x0, x1, base, top = 44, W - 44, 372, 212
    peak = max(max(d["weeks"]), 1)
    pts = [(x, base - v / peak * (base - top)) for x, v in curve(d["weeks"], x0, x1)]
    hatch, y = "", base - 4
    while y > top:
        start = None
        for x, yy in pts + [(x1, base + 1)]:
            if yy <= y and start is None:
                start = x
            elif yy > y and start is not None:
                if x - start > 1:
                    hatch += f"M{start:.1f} {y}H{x:.1f}"
                start = None
        y -= 4
    line = "M" + "L".join(f"{x:.1f} {yy:.1f}" for x, yy in pts)
    cells = ""
    for i, (label, value) in enumerate(d["numbers"]):
        x = 44 + (i % 3) * 262
        yy = 76 + (i // 3) * 80
        cells += f'<g fill="{c["acc"] if i == 0 else c["ink"]}">{text(value, x, yy, 38, "b")}</g>'
        cells += f'<g fill="{c["ink"]}">{text(label, x, yy + 24, 15)}</g>'
    total = d["bytes"] or 1
    bars, labels, x = "", "", float(x0)
    gaps = [3, 4, 5.5, 7.5, 10]
    for i, (name, v) in enumerate(d["langs"][:5]):
        w = (x1 - x0) * v / (sum(n for _, n in d["langs"][:5]) or 1)
        bars += f'<rect x="{x:.1f}" y="412" width="{max(w - 4, 1):.1f}" height="30" fill="none" stroke="{c["ink"]}" stroke-width="1.2"/>'
        n, p = int(max(w - 4, 1) / gaps[i]), ""
        for k in range(1, n + 1):
            if k * gaps[i] < w - 4:
                p += f"M{x + k * gaps[i]:.1f} 412v30"
        bars += f'<path d="{p}" stroke="{c["acc"] if i == 0 else c["ink"]}" stroke-width="1.1"/>'
        lx = x0 + i * (x1 - x0) / 5
        labels += f'<g fill="{c["ink"]}">{text(name[:12], lx, 470, 15, "b")}{text(f"{v / total:.0%}", lx, 490, 14)}</g>'
        x += w
    alt = "; ".join(f"{a}: {b}" for a, b in d["numbers"]) + ". Languages: " + ", ".join(
        f"{a} {v / total:.0%}" for a, v in d["langs"][:5])
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{html.escape(alt)}">
<rect width="{W}" height="{H}" rx="8" fill="{c["bg"]}"/><rect x="14" y="14" width="{W - 28}" height="{H - 28}" fill="none" stroke="{c["ink"]}" stroke-width="1.6"/>
{cells}<path d="{hatch}" stroke="{c["ink"]}" stroke-width="1.3" fill="none"/><path d="{line}" stroke="{c["acc"]}" stroke-width="2" fill="none" stroke-linejoin="round"/><path d="M{x0} {base}H{x1}" stroke="{c["ink"]}" stroke-width="1.6"/>
<g fill="{c["ink"]}">{text(d["span"][0], x0, base + 20, 13)}{text(d["span"][1], x1, base + 20, 13, "r", "end")}</g>
{bars}{labels}</svg>'''


def city(d, theme):
    """The contribution calendar as isometric blocks: one block a day, taller for busier days."""
    c, a, b, h = THEMES[theme], 12.4, 5.2, 470
    counts = sorted(n for w in d["grid"] for _, n in w if n)
    hot = counts[int(len(counts) * 0.95)] if counts else 1
    ox, oy, blocks = 44 + 7 * a, 112, ""
    for i, week in enumerate(d["grid"]):
        offset = (dt.date.fromisoformat(week[0][0]).weekday() + 1) % 7
        for j, (_, n) in enumerate(week):
            q = j + offset
            x, y = ox + (i - q) * a, oy + (i + q) * b
            z = 0 if not n else 5 + 105 * math.sqrt(n / counts[-1])
            s, t = a - 1.6, b - 0.7
            top = f"M{x:.1f} {y - t - z:.1f}l{s:.1f} {t:.1f}l{-s:.1f} {t:.1f}l{-s:.1f} {-t:.1f}z"
            if not n:
                blocks += f'<path d="{top}" fill="none" stroke="{c["faint"]}"/>'
                continue
            roof = c["acc"] if n >= hot else c["bg"]
            blocks += (f'<g style="animation-delay:{i * 0.025:.2f}s">'
                       f'<path d="M{x - s:.1f} {y - z:.1f}l{s:.1f} {t:.1f}v{z:.1f}l{-s:.1f} {-t:.1f}z" fill="{c["mid"]}"/>'
                       f'<path d="M{x:.1f} {y + t - z:.1f}l{s:.1f} {-t:.1f}v{z:.1f}l{-s:.1f} {t:.1f}z" fill="{c["ink"] if theme == "light" else c["faint"]}"/>'
                       f'<path d="{top}" fill="{roof}" stroke="{c["ink"]}" stroke-width=".9"/></g>')
    n, label = d["numbers"][0][1], "busiest days"
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {h}" width="{W}" height="{h}" role="img" aria-label="Contribution calendar as a city: {html.escape(n)} contributions in a year">
<style>g[style]{{animation:u .5s ease-out both}}@keyframes u{{from{{opacity:0;transform:translateY(10px)}}}}@media (prefers-reduced-motion:reduce){{*{{animation:none!important}}}}</style>
<rect width="{W}" height="{h}" rx="8" fill="{c["bg"]}"/><rect x="14" y="14" width="{W - 28}" height="{h - 28}" fill="none" stroke="{c["ink"]}" stroke-width="1.6"/>
{blocks}<g fill="{c["ink"]}">{text(d["span"][0] + " to " + d["span"][1], 44, h - 44, 14)}</g>
<rect x="{W - 166}" y="48" width="12" height="12" fill="{c["acc"]}" stroke="{c["ink"]}" stroke-width=".9"/><g fill="{c["ink"]}">{text(label, W - 44, 59, 14, "r", "end")}</g></svg>'''


def gql(query, **v):
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": v}).encode(),
        {"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "profile-stats"},
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        body = json.load(r)
    if body.get("errors"):
        raise SystemExit(body["errors"])
    return body["data"]["user"]


CAL = "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}"


def fetch(login):
    u = gql(
        "query($l:String!){user(login:$l){createdAt contributionsCollection{totalCommitContributions"
        " totalPullRequestContributions totalIssueContributions " + CAL + "}"
        " repositories(first:100,ownerAffiliations:OWNER,isFork:false,privacy:PUBLIC){nodes{"
        "languages(first:10,orderBy:{field:SIZE,direction:DESC}){edges{size node{name}}}}}}}", l=login)
    now = dt.datetime.now(dt.timezone.utc)
    days = {}
    for year in range(int(u["createdAt"][:4]), now.year + 1):
        y = gql("query($l:String!,$a:DateTime!,$b:DateTime!){user(login:$l){contributionsCollection(from:$a,to:$b){" + CAL + "}}}",
                l=login, a=f"{year}-01-01T00:00:00Z", b=f"{year}-12-31T23:59:59Z")
        for w in y["contributionsCollection"]["contributionCalendar"]["weeks"]:
            for x in w["contributionDays"]:
                days[x["date"]] = x["contributionCount"]
    cc = u["contributionsCollection"]
    cal = cc["contributionCalendar"]
    cur, best = streaks(days, now.date().isoformat())
    langs = {}
    for r in u["repositories"]["nodes"]:
        for e in r["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    fmt = lambda iso: dt.date.fromisoformat(iso).strftime("%b %Y")
    return dict(
        numbers=[("contributions in a year", f"{cal['totalContributions']:,}"),
                 ("commits", f"{cc['totalCommitContributions']:,}"),
                 ("pull requests", f"{cc['totalPullRequestContributions']:,}"),
                 ("contributions, all time", f"{sum(days.values()):,}"),
                 ("day streak now", str(cur)), ("day streak, longest", str(best))],
        weeks=[sum(x["contributionCount"] for x in w["contributionDays"]) for w in cal["weeks"]],
        span=(fmt(cal["weeks"][0]["contributionDays"][0]["date"]), fmt(cal["weeks"][-1]["contributionDays"][-1]["date"])),
        langs=sorted(langs.items(), key=lambda kv: -kv[1])[:5],
        bytes=sum(langs.values()),
        grid=[[(x["date"], x["contributionCount"]) for x in w["contributionDays"]] for w in cal["weeks"]],
    )


def check():
    assert streaks({"2026-01-01": 1, "2026-01-02": 2, "2026-01-03": 0}, "2026-01-03") == (2, 2)
    assert streaks({"2026-01-01": 1, "2026-01-02": 0, "2026-01-03": 1}, "2026-01-03") == (1, 1)
    assert streaks({"2026-01-01": 1, "2026-01-02": 0, "2026-01-03": 0}, "2026-01-03") == (0, 1)
    import xml.dom.minidom
    d = dict(numbers=[("a & b", "1")] * 6, weeks=[0] * 53, span=("a", "b"), langs=[], bytes=0,
             grid=[[("2026-01-04", 0), ("2026-01-05", 9)]])
    xml.dom.minidom.parseString(panel(d, "light"))
    xml.dom.minidom.parseString(city(d, "dark"))
    d.update(weeks=list(range(53)), langs=[("C++", 3), ("x", 1)], bytes=4)
    for s in "&<>\"":
        d["langs"][1] = (s, 1)
        xml.dom.minidom.parseString(panel(d, "dark"))
    print("ok")


if __name__ == "__main__":
    if sys.argv[1:] == ["--check"]:
        check()
    else:
        data = fetch(sys.argv[1])
        out = pathlib.Path(sys.argv[2])
        out.mkdir(parents=True, exist_ok=True)
        for t in THEMES:
            (out / f"stats-{t}.svg").write_text(panel(data, t), "utf-8")
            (out / f"city-{t}.svg").write_text(city(data, t), "utf-8")
