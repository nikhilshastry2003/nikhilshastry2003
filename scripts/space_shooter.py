"""Draw the GitHub contribution graph as a looping space shooter (SVG).

Pipeline: fetch calendar -> plan the shots on a timeline -> render the SVG.
Only the standard library is used, so the workflow has nothing to install.

  GITHUB_TOKEN=... python scripts/space_shooter.py USER OUT.svg
  python scripts/space_shooter.py --input calendar.json OUT.svg
"""
import json
import os
import random
import sys
import urllib.request
from datetime import date

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2,
          "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
COLOURS = ["#17233b", "#17635f", "#138a80", "#22bfae", "#7df3e1"]
WIDTH, HEIGHT = 840, 262
PITCH, CELL, LEFT, TOP = 14.7, 11, 32, 66
SHIP_Y = 226
MOVE, SHOT, FLIGHT, REST = 0.45, 0.28, 0.3, 2.5  # seconds
MAX_LOOP = 45


# 1. Fetch ------------------------------------------------------------------
def fetch(user, token):
    query = """query($u:String!){user(login:$u){contributionsCollection{
      contributionCalendar{totalContributions weeks{contributionDays{
      date contributionLevel}}}}}}"""
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query, "variables": {"u": user}}).encode(),
        {"Authorization": f"Bearer {token}", "User-Agent": user})
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    calendar = body["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    days = [{"date": d["date"], "level": LEVELS[d["contributionLevel"]]}
            for week in calendar["weeks"] for d in week["contributionDays"]]
    return {"total": calendar["totalContributions"], "days": days}


# 2. Plan -------------------------------------------------------------------
def place(days):
    """Give every day a column (week) and a row (Sunday = 0)."""
    days = sorted(days, key=lambda d: d["date"])
    offset = (date.fromisoformat(days[0]["date"]).weekday() + 1) % 7
    return [{**d, "col": (i + offset) // 7, "row": (i + offset) % 7,
             "x": LEFT + (i + offset) // 7 * PITCH,
             "y": TOP + (i + offset) % 7 * PITCH} for i, d in enumerate(days)]


def plan(cells):
    """Visit each active week left to right, shooting its lowest day first."""
    stops, shots, now = [], [], 0.6
    for col in sorted({c["col"] for c in cells if c["level"]}):
        targets = sorted((c for c in cells if c["col"] == col and c["level"]),
                         key=lambda c: -c["row"])
        now += MOVE
        arrive = now
        for cell in targets:
            shots.append({"cell": cell, "fire": now, "hit": now + FLIGHT})
            now += SHOT
        stops.append({"x": targets[0]["x"] + CELL / 2, "arrive": arrive, "leave": now})
    return stops, shots, now + FLIGHT + REST


# 3. Render -----------------------------------------------------------------
def render(data):
    cells = place(data["days"])
    stops, shots, length = plan(cells)
    pct = lambda t: f"{max(0, min(100, t / length * 100)):.2f}%"
    css, body = [], []
    home = WIDTH / 2

    for cell in cells:
        body.append(f'<rect x="{cell["x"]:.1f}" y="{cell["y"]:.1f}" width="{CELL}" '
                    f'height="{CELL}" rx="2.5" fill="{COLOURS[0]}"/>')
    for i, shot in enumerate(shots):
        c, fire, hit = shot["cell"], shot["fire"], shot["hit"]
        cx, cy = c["x"] + CELL / 2, c["y"] + CELL / 2
        css.append(
            f"@keyframes c{i}{{0%,{pct(hit)}{{opacity:1}}{pct(hit + .08)},{pct(length - .9)}{{opacity:0}}100%{{opacity:1}}}}"
            f"@keyframes b{i}{{0%,{pct(fire)}{{opacity:0;transform:none}}{pct(fire + .01)}{{opacity:1;transform:none}}"
            f"{pct(hit)}{{opacity:1;transform:translateY({cy - SHIP_Y + 16:.0f}px)}}{pct(hit + .01)},100%{{opacity:0;transform:translateY({cy - SHIP_Y + 16:.0f}px)}}}}"
            f"@keyframes r{i}{{0%,{pct(hit)}{{opacity:0;transform:scale(.3)}}{pct(hit + .02)}{{opacity:1;transform:scale(.5)}}"
            f"{pct(hit + .4)},100%{{opacity:0;transform:scale(1.9)}}}}")
        body.append(
            f'<rect class="a" style="animation-name:c{i}" x="{c["x"]:.1f}" y="{c["y"]:.1f}" width="{CELL}" height="{CELL}" rx="2.5" fill="{COLOURS[c["level"]]}"/>'
            f'<circle class="a h" style="animation-name:r{i};transform-origin:{cx:.1f}px {cy:.1f}px" cx="{cx:.1f}" cy="{cy:.1f}" r="8" fill="none" stroke="#fbbf24" stroke-width="2"/>'
            f'<rect class="a h" style="animation-name:b{i}" x="{cx - 1.5:.1f}" y="{SHIP_Y - 22}" width="3" height="10" rx="1.5" fill="#fbbf24"/>')

    frames = [f"0%{{transform:translateX({home:.0f}px)}}"]
    for s in stops:
        frames.append(f'{pct(s["arrive"])},{pct(s["leave"])}{{transform:translateX({s["x"]:.1f}px)}}')
    frames.append(f"100%{{transform:translateX({home:.0f}px)}}")
    css.append(f"@keyframes ship{{{''.join(frames)}}}")

    months, last = [], None
    for c in cells:
        month = c["date"][:7]
        if c["row"] == 0 and month != last:
            if last is not None and c["col"] < 51:
                label = date.fromisoformat(c["date"]).strftime("%b")
                months.append(f'<text x="{c["x"]:.1f}" y="56" font-size="12" fill="#8fa3c0">{label}</text>')
            last = month

    rng = random.Random(7)  # fixed seed, so the sky does not change every run
    stars = "".join(
        f'<circle cx="{rng.uniform(4, WIDTH - 4):.0f}" cy="{rng.uniform(176, HEIGHT - 4):.0f}" '
        f'r="{rng.choice([.6, .9, 1.3])}" fill="#dbe7ff" opacity="{rng.uniform(.25, .75):.2f}"/>'
        for _ in range(40))
    duration = min(length, MAX_LOOP)
    return f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-label="A spaceship shooting through {data["total"]} contributions from the last year">
<style>.a,.ship{{animation:{duration:.1f}s linear infinite}}.ship{{animation-name:ship;transform:translateX({home:.0f}px)}}.h{{opacity:0}}.f{{animation:f .18s ease-in-out infinite alternate;transform-origin:0 12px}}@keyframes f{{to{{transform:scaleY(.55)}}}}
{"".join(css)}
@media (prefers-reduced-motion:reduce){{.a,.ship,.f{{animation:none}}}}</style>
<rect width="{WIDTH}" height="{HEIGHT}" rx="14" fill="#0b1222"/>{stars}
<g font-family="-apple-system,BlinkMacSystemFont,'Segoe UI',Helvetica,Arial,sans-serif">
<text x="{LEFT}" y="32" font-size="17" font-weight="600" fill="#f4f7fb">{data["total"]} contributions in the last year</text>
{"".join(months)}</g>
{"".join(body)}
<g class="ship"><g transform="translate(0 {SHIP_Y})"><path class="f" d="M-5 12 L0 25 L5 12Z" fill="#fb923c"/><path d="M-6 4 L-17 15 L-6 12Z M6 4 L17 15 L6 12Z" fill="#60a5fa"/><path d="M0 -17 C7 -9 8 2 6 13 L-6 13 C-8 2 -7 -9 0 -17Z" fill="#eef4ff"/><circle cy="-2" r="3.2" fill="#0f766e"/></g></g>
</svg>
'''


def main(args):
    if len(args) == 3 and args[0] == "--input":
        with open(args[1]) as handle:
            data = json.load(handle)
    elif len(args) == 2:
        data = fetch(args[0], os.environ["GITHUB_TOKEN"])
    else:
        raise SystemExit(__doc__)
    with open(args[-1], "w") as handle:
        handle.write(render(data))


if __name__ == "__main__":
    main(sys.argv[1:])
