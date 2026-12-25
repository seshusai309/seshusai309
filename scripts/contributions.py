#!/usr/bin/env python3
"""Draw the last year of GitHub contributions as an accretion disk.

One wedge per week, one ring per day of the week, bar height = contributions
that day (linear). Standard library only; type is pre-outlined in
glyphs.json (Anybody typeface, SIL Open Font License 1.1).

    GITHUB_TOKEN=... python3 scripts/contributions.py <login> <output dir>

Pass a saved API response as a third argument to draw without the network.
"""
import datetime as dt
import json
import math
import os
import pathlib
import sys
import urllib.request

GLYPHS = json.loads((pathlib.Path(__file__).parent / "glyphs.json").read_text())
QUERY = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
totalContributions weeks{contributionDays{date contributionCount weekday}}}}}}"""
RAMP = [(58, 34, 140), (112, 66, 255), (140, 160, 255), (214, 240, 255)]
LOOP = 14  # seconds for the light to travel the year


def fetch(login):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['GITHUB_TOKEN']}", "User-Agent": "contribution-disk"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def calendar_from(body):
    if body.get("errors") or not (body.get("data") or {}).get("user"):
        sys.exit(f"GitHub API returned no calendar: {body.get('errors')}")
    return body["data"]["user"]["contributionsCollection"]["contributionCalendar"]


def text(s, x, y, size, fill, face="text", anchor="start"):
    glyphs, k = GLYPHS[face], size / 1000
    width = sum(glyphs[c][0] for c in s) * k
    x -= {"start": 0, "middle": width / 2, "end": width}[anchor]
    out = []
    for c in s:
        advance, d = glyphs[c]
        if d:
            out.append(f'<path transform="translate({x:.1f} {y:.1f}) scale({k:.4f})" d="{d}"/>')
        x += advance * k
    return f'<g fill="{fill}">{"".join(out)}</g>'


def colour(t, shade=1.0):
    t = max(0.0, min(1.0, t)) * (len(RAMP) - 1)
    i = min(int(t), len(RAMP) - 2)
    return "#" + "".join(f"{round((a + (b - a) * (t - i)) * shade):02x}" for a, b in zip(RAMP[i], RAMP[i + 1]))


def polygon(points, fill, extra=""):
    return f'<path{extra} fill="{fill}" d="M{"L".join(f"{x:.1f} {y:.1f}" for x, y in points)}Z"/>'


def disk(weeks, cx, cy, outer, tilt, tallest):
    inner = outer * 0.42
    peak = max((d["contributionCount"] for w in weeks for d in w["contributionDays"]), default=0) or 1
    step = math.radians(342) / len(weeks)
    start = math.radians(99)
    ring = (outer - inner) / 7

    def at(r, a, h=0.0):
        return cx + r * math.cos(a), cy + r * math.sin(a) * tilt - h

    cells, labels, month = [], [], None
    for i, week in enumerate(weeks):
        a1, a2 = start + step * (i + 0.1), start + step * (i + 0.9)
        mid = (a1 + a2) / 2
        for day in week["contributionDays"]:
            n = day["contributionCount"]
            r1 = inner + ring * (day["weekday"] + 0.1)
            r2 = r1 + ring * 0.8
            h = tallest * n / peak
            top = [at(r1, a1, h), at(r2, a1, h), at(r2, a2, h), at(r1, a2, h)]
            if not n:
                cells.append((-1e9, polygon(top, "#120d26")))
                continue
            t = 0.12 + 0.88 * math.sqrt(n / peak)
            faces = []
            if math.cos(a1) < 0:
                faces.append(polygon([at(r1, a1), at(r2, a1), top[1], top[0]], colour(t, 0.42)))
            if math.cos(a2) > 0:
                faces.append(polygon([at(r1, a2), at(r2, a2), top[2], top[3]], colour(t, 0.42)))
            if math.sin(mid) > 0:
                faces.append(polygon([at(r2, a1), at(r2, a2), top[2], top[1]], colour(t, 0.6)))
            else:
                faces.append(polygon([at(r1, a1), at(r1, a2), top[3], top[0]], colour(t, 0.6)))
            faces.append(polygon(top, colour(t)))
            delay = LOOP * i / len(weeks) - LOOP
            faces.append(polygon(top, "#fff", f' class="s" style="animation-delay:{delay:.2f}s"'))
            cells.append(((r1 + r2) / 2 * math.sin(mid), "".join(faces)))
        first = dt.date.fromisoformat(week["contributionDays"][0]["date"])
        if first.month != month:
            if month is not None and i < len(weeks) - 1:
                labels.append((mid, first.strftime("%b")))
            month = first.month
    cells.sort(key=lambda c: c[0])
    return "".join(c[1] for c in cells), labels, at, inner


def render(calendar, mobile):
    weeks = calendar["weeks"]
    days = [d for w in weeks for d in w["contributionDays"]]
    best = max(days, key=lambda d: d["contributionCount"])
    active = sum(d["contributionCount"] > 0 for d in days)
    total = f"{calendar['totalContributions']:,}"
    when = dt.date.fromisoformat(best["date"])
    facts = [f"{active} active days", f"Best day: {best['contributionCount']}, on {when.day} {when:%B}"]
    if mobile:
        w, h, cx, cy, outer, size = 800, 900, 400, 600, 340, 30
    else:
        w, h, cx, cy, outer, size = 1600, 660, 1112, 356, 408, 25
    bars, labels, at, inner = disk(weeks, cx, cy, outer, 0.46, 150 if not mobile else 120)
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img" '
        f'aria-label="{total} contributions in the last year. {facts[0]}. {facts[1]}.">',
        f"<style>.s{{opacity:0;animation:s {LOOP}s linear infinite}}"
        "@keyframes s{0%{opacity:0}1%{opacity:.95}14%{opacity:0}100%{opacity:0}}"
        "@media(prefers-reduced-motion:reduce){.s{animation:none}}</style>",
        '<defs><radialGradient id="g"><stop offset=".3" stop-color="#6a3cff" stop-opacity=".34"/>'
        '<stop offset="1" stop-color="#6a3cff" stop-opacity="0"/></radialGradient></defs>',
        f'<path fill="#000" d="M0 0h{w}v{h}H0z"/>',
        f'<ellipse cx="{cx}" cy="{cy}" rx="{outer * 1.2:.0f}" ry="{outer * 0.62:.0f}" fill="url(#g)"/>',
        f'<ellipse cx="{cx}" cy="{cy}" rx="{inner * 0.93:.0f}" ry="{inner * 0.43:.0f}" fill="#000" stroke="#b9a8ff" stroke-width="1.5"/>',
        bars,
    ]
    for angle, name in labels:
        x, y = at(outer * 1.085, angle)
        lift = size * 1.1 if math.sin(angle) < -0.3 else 0  # clear the bars behind
        out.append(text(name, x, y - lift + size * 0.35, size * 0.88, "#9a93c4", anchor="middle"))
    if mobile:
        out += [text(total, 46, 150, 128, "#fff", "display"), text("contributions in the last year", 50, 212, 34, "#cfd2ff"),
                text(facts[0], 50, 268, 30, "#9a93c4"), text(facts[1], 50, 310, 30, "#9a93c4")]
    else:
        out += [text(total, 72, 300, 150, "#fff", "display"), text("contributions in the last year", 78, 366, 32, "#cfd2ff"),
                text(facts[0], 78, 432, 27, "#9a93c4"), text(facts[1], 78, 472, 27, "#9a93c4")]
    return "".join(out) + "</svg>\n"


if __name__ == "__main__":
    login, folder = sys.argv[1], pathlib.Path(sys.argv[2])
    calendar = calendar_from(json.loads(pathlib.Path(sys.argv[3]).read_text()) if len(sys.argv) > 3 else fetch(login))
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "contributions.svg").write_text(render(calendar, False))
    (folder / "contributions-mobile.svg").write_text(render(calendar, True))
    print(f"{calendar['totalContributions']} contributions over {len(calendar['weeks'])} weeks")
