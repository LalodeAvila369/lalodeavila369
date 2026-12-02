#!/usr/bin/env python3
"""Shared palette, stats row and contribution heatmap for the GitHub profile README.

Two uses:
  * imported by scripts/profile_readme.py when the profile is generated;
  * copied into the profile repo as update_stats.py, where a daily GitHub Action runs it
    to refresh the commit count and the contribution calendar (reads stats.json,
    writes assets/stats-*.svg and assets/contrib-*.svg).

The commit number is GitHub's own `totalCommitContributions` for the last 12 months
(public commits; GitHub counts private ones only with the user's own token and setting).
"""
import datetime
import json
import os
import subprocess
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

# "Forest and amber": greens sampled from the avatar photo, amber as the signature accent.
THEMES = {
    "dark": dict(bg1="#121A15", bg2="#1E2B21", surface="#18231B", line="#2E3D31", ink="#F4EFE4", muted="#B9C2A8",
                 accent="#E8A33D", accent2="#94995C", on_accent="#121A15",
                 heat=["#223027", "#3B4A2E", "#6D7241", "#B8862F", "#E8A33D"]),
    "light": dict(bg1="#F8F5EC", bg2="#E9EEDF", surface="#FFFDF7", line="#CBD5BC", ink="#1C2A20", muted="#4F5E46",
                  accent="#2F5A3A", accent2="#B8741F", on_accent="#FFFDF7",
                  heat=["#E6EBDA", "#C7D3AE", "#94995C", "#5A7A4A", "#2F5A3A"]),
}
SERIF = "Georgia, 'Times New Roman', serif"
SANS = "-apple-system, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif"

QUERY = ("query($login:String!){user(login:$login){contributionsCollection{totalCommitContributions "
         "contributionCalendar{totalContributions weeks{firstDay contributionDays{contributionCount contributionLevel}}}}}}")
LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}
MOTION_OFF = "@media (prefers-reduced-motion:reduce){*{animation:none!important}}"


def _token():
    t = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if t:
        return t
    try:
        return subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=20).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def fetch_activity(login):
    """Commits and the contribution calendar for the last 12 months, or None when it cannot be fetched."""
    token = _token()
    if not token:
        return None
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": "Bearer " + token, "Content-Type": "application/json", "User-Agent": "profile-stats"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            cc = json.load(r)["data"]["user"]["contributionsCollection"]
    except Exception:
        return None
    cal = cc["contributionCalendar"]
    return {
        "commits": cc["totalCommitContributions"],
        "total": cal["totalContributions"],
        "weeks": [{"first": w["firstDay"],
                   "days": [[d["contributionCount"], LEVELS.get(d["contributionLevel"], 0)] for d in w["contributionDays"]]}
                  for w in cal["weeks"]],
    }


def contrib_svg(t, total, weeks):
    """Contribution heatmap, forest-to-amber scale; cells appear in a diagonal wave."""
    c = THEMES[t]
    W, LEFT, TOP = 1200, 4, 132
    step = (W - 2 * LEFT) / len(weeks)
    cell = step - 4
    H = round(TOP + 7 * step + 8)
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    cells, months, last_m = "", "", None
    for i, w in enumerate(weeks):
        mid = datetime.date.fromisoformat(w["first"]) + datetime.timedelta(days=3)
        if mid.month != last_m and i < len(weeks) - 2:
            months += (f'<text x="{LEFT + i * step:.1f}" y="{TOP - 14}" font-family="{SANS}" font-size="19" '
                       f'fill="{c["muted"]}">{names[mid.month - 1]}</text>')
            last_m = mid.month
        for j, (_, lv) in enumerate(w["days"]):
            cells += (f'<rect class="d" style="animation-delay:{i * .02 + j * .03:.2f}s" x="{LEFT + i * step:.1f}" '
                      f'y="{TOP + j * step:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="4" fill="{c["heat"][lv]}"/>')
    legend = "".join(f'<rect x="{W - 4 - (5 - k) * 36}" y="42" width="28" height="28" rx="5" fill="{c["heat"][k]}"/>'
                     for k in range(5))
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="{total} contributions in the last year">
<style>.d{{transform-box:fill-box;transform-origin:center;animation:in .6s ease both}}@keyframes in{{from{{opacity:0;transform:scale(.3)}}}}{MOTION_OFF}</style>
<text x="{LEFT}" y="68" font-family="{SERIF}" font-size="44" font-weight="700" fill="{c['ink']}"><tspan fill="{c['accent']}">{total}</tspan> contributions in the last year</text>
{legend}{months}{cells}
</svg>
"""


def stats_svg(t, items):
    """items: list of (value, label). Big numbers, no boxes, organic dotted separators. Labels may contain '|' for a line break."""
    c = THEMES[t]
    n = len(items)
    W, H = 1200, 196
    cw = W / n
    out = ""
    for i, (v, lab) in enumerate(items):
        x = i * cw
        if i:
            out += (f'<path d="M{x:.0f} 26 C{x - 12:.0f} 76 {x + 12:.0f} 118 {x:.0f} 170" stroke="{c["line"]}" '
                    f'stroke-width="2" fill="none" stroke-dasharray="3 7"/>')
        lines = "".join(f'<text x="{x + 36:.0f}" y="{142 + 32 * k}" font-family="{SANS}" font-size="28" fill="{c["muted"]}">{escape(l)}</text>'
                        for k, l in enumerate(lab.split("|")))
        out += (f'<g class="in" style="animation-delay:{i * .12:.2f}s"><text x="{x + 32:.0f}" y="102" font-family="{SERIF}" '
                f'font-size="88" font-weight="700" fill="{c["accent"]}">{escape(str(v))}</text>{lines}</g>')
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" aria-label="Key numbers">
<style>.in{{animation:in .8s ease both}}@keyframes in{{from{{opacity:0;transform:translateY(12px)}}}}{MOTION_OFF}</style>
{out}</svg>
"""


def items_from(data):
    out = [(f"{datetime.date.today().year - data['since']}+", "years of|research"),
           (data["publications"], "publications"),
           (data["projects"], "open-source|projects")]
    if data.get("commits") is not None:
        out.append((data["commits"], "commits in|12 months"))
    return out


def main():
    """Run inside the profile repo: refresh commits and the contribution calendar, rewrite the SVGs."""
    here = Path(__file__).resolve().parent
    sj = here / "stats.json"
    data = json.loads(sj.read_text(encoding="utf8"))
    act = fetch_activity(data["login"])
    if act is None:
        print("could not fetch activity; keeping the previous values")
    else:
        data.update(act)
    sj.write_text(json.dumps(data) + "\n", encoding="utf8")
    for t in THEMES:
        (here / "assets" / f"stats-{t}.svg").write_text(stats_svg(t, items_from(data)), encoding="utf8")
        if data.get("weeks"):
            (here / "assets" / f"contrib-{t}.svg").write_text(contrib_svg(t, data["total"], data["weeks"]), encoding="utf8")
    print("commits:", data.get("commits"), "contributions:", data.get("total"))


if __name__ == "__main__":
    main()
