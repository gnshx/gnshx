#!/usr/bin/env python3
"""Generate theme-aware GitHub activity dashboard SVGs for a user profile."""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import random
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

USER_AGENT = "gnshx-profile-metrics/1.0"

@dataclass
class ProfileMetrics:
    """Aggregated GitHub metrics used to render the activity dashboard."""

    username: str
    public_repos: int
    non_fork_repos: int
    total_stars: int
    total_contributions: int
    calendar_days: list[tuple[dt.date, int]]  # (date, contribution count)
    languages: list[tuple[str, int, float]]  # (name, value, pct)
    language_unit: str  # "bytes" or "repos"
    updated_utc: str


def _http_get(url: str, headers: dict[str, str] | None = None) -> bytes:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    req = urllib.request.Request(url, headers=req_headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return resp.read()


def _http_post_json(url: str, payload: dict[str, Any], token: str) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_graphql(username: str, token: str) -> ProfileMetrics:
    query = """
    query($login: String!, $cursor: String) {
      user(login: $login) {
        repositories(
          first: 100
          after: $cursor
          privacy: PUBLIC
          ownerAffiliations: OWNER
        ) {
          totalCount
          pageInfo {
            hasNextPage
            endCursor
          }
          nodes {
            name
            isFork
            stargazerCount
            primaryLanguage { name }
            languages(first: 10, orderBy: { field: SIZE, direction: DESC }) {
              edges {
                size
                node { name }
              }
            }
          }
        }
        contributionsCollection {
          contributionCalendar {
            totalContributions
            weeks {
              contributionDays {
                date
                contributionCount
              }
            }
          }
        }
      }
    }
    """
    repos: list[dict[str, Any]] = []
    calendar_raw: list[tuple[dt.date, int]] = []
    total_contributions = 0
    public_repos_count = 0
    cursor: str | None = None

    while True:
        res = _http_post_json(
            "https://api.github.com/graphql",
            {"query": query, "variables": {"login": username, "cursor": cursor}},
            token,
        )
        if "errors" in res:
            raise RuntimeError(f"GraphQL errors: {res['errors']}")
        user = res["data"]["user"]
        if user is None:
            raise RuntimeError(f"GitHub user '{username}' not found")

        repo_conn = user["repositories"]
        public_repos_count = repo_conn["totalCount"]
        repos.extend(repo_conn["nodes"])

        if not calendar_raw:
            cal = user["contributionsCollection"]["contributionCalendar"]
            total_contributions = int(cal["totalContributions"])
            for week in cal["weeks"]:
                for day in week["contributionDays"]:
                    d = dt.date.fromisoformat(day["date"])
                    count = int(day["contributionCount"])
                    calendar_raw.append((d, count))

        page_info = repo_conn["pageInfo"]
        if not page_info["hasNextPage"]:
            break
        cursor = page_info["endCursor"]

    non_fork = [r for r in repos if not r["isFork"]]
    total_stars = sum(int(r.get("stargazerCount", 0)) for r in repos)

    lang_bytes: dict[str, int] = {}
    for repo in non_fork:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            lang_bytes[name] = lang_bytes.get(name, 0) + int(edge["size"])

    languages = _rank_languages(lang_bytes)
    calendar_raw.sort(key=lambda item: item[0])

    return ProfileMetrics(
        username=username,
        public_repos=public_repos_count,
        non_fork_repos=len(non_fork),
        total_stars=total_stars,
        total_contributions=total_contributions,
        calendar_days=calendar_raw,
        languages=languages,
        language_unit="bytes",
        updated_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    )


def _fetch_rest_fallback(username: str, token: str | None) -> ProfileMetrics:
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    user_data = json.loads(
        _http_get(f"https://api.github.com/users/{username}", headers=headers).decode("utf-8")
    )
    public_repos_count = int(user_data.get("public_repos", 0))

    repos: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = json.loads(
            _http_get(
                f"https://api.github.com/users/{username}/repos?per_page=100&type=owner&page={page}",
                headers=headers,
            ).decode("utf-8")
        )
        if not batch:
            break
        repos.extend(batch)
        if len(batch) < 100:
            break
        page += 1

    non_fork = [r for r in repos if not r.get("fork")]
    total_stars = sum(int(r.get("stargazers_count", 0)) for r in repos)

    # Fetch per-repo language bytes only when authenticated to avoid exhausting unauthenticated rate limits.
    lang_bytes: dict[str, int] = {}
    lang_repos: dict[str, int] = {}
    rate_limited = not bool(token)
    for repo in non_fork:
        primary = repo.get("language")
        if primary:
            lang_repos[primary] = lang_repos.get(primary, 0) + 1
        if rate_limited:
            continue
        try:
            langs = json.loads(
                _http_get(
                    f"https://api.github.com/repos/{username}/{repo['name']}/languages",
                    headers=headers,
                ).decode("utf-8")
            )
            for name, byte_count in langs.items():
                lang_bytes[name] = lang_bytes.get(name, 0) + int(byte_count)
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429):
                rate_limited = True
            else:
                raise

    if lang_bytes and not rate_limited:
        languages = _rank_languages(lang_bytes)
        language_unit = "bytes"
    else:
        languages = _rank_languages(lang_repos)
        language_unit = "repos"

    # Fetch public contribution calendar HTML fragment
    contrib_html = _http_get(f"https://github.com/users/{username}/contributions").decode(
        "utf-8", errors="ignore"
    )
    cells = re.findall(r'data-date="([\d-]+)"[^>]*? id="([^"]+)"', contrib_html)
    tips = dict(re.findall(
        r'for="(contribution-day-component-[^"]+)"[^>]*>\s*(No|[\d,]+) contributions? on ',
        contrib_html,
    ))
    calendar_days = [
        (dt.date.fromisoformat(day), int(tips[key].replace("No", "0").replace(",", "")))
        for day, key in cells
    ]
    total_contributions = sum(count for _, count in calendar_days)
    calendar_days.sort(key=lambda item: item[0])

    return ProfileMetrics(
        username=username,
        public_repos=public_repos_count or len(repos),
        non_fork_repos=len(non_fork),
        total_stars=total_stars,
        total_contributions=total_contributions,
        calendar_days=calendar_days,
        languages=languages,
        language_unit=language_unit,
        updated_utc=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
    )


def _mock_metrics(username: str) -> ProfileMetrics:
    today = dt.date(2026, 12, 5)
    start = today - dt.timedelta(days=364)
    calendar_days: list[tuple[dt.date, int]] = []
    total = 0
    for i in range(365):
        d = start + dt.timedelta(days=i)
        # Deterministic pseudo-activity pattern
        seed = (i * 17 + d.weekday() * 7) % 19
        count = [0, 1, 3, 12, 28, 62][seed % 6]
        total += count
        calendar_days.append((d, count))

    raw_langs = {
        "Python": 540_000,
        "TypeScript": 410_000,
        "JavaScript": 210_000,
        "Go": 95_000,
        "C++": 62_000,
        "Shell": 28_000,
    }
    return ProfileMetrics(
        username=username,
        public_repos=38,
        non_fork_repos=35,
        total_stars=14,
        total_contributions=total,
        calendar_days=calendar_days,
        languages=_rank_languages(raw_langs),
        language_unit="bytes",
        updated_utc=today.isoformat(),
    )


def _rank_languages(counts: dict[str, int], limit: int = 6) -> list[tuple[str, int, float]]:
    total = sum(counts.values())
    if total <= 0:
        return []
    ordered = sorted(counts.items(), key=lambda kv: kv[1], reverse=True)
    top = ordered[:limit]
    other = sum(v for _, v in ordered[limit:])
    if other > 0 and len(top) == limit:
        top = top[: limit - 1] + [("Other", sum(v for _, v in ordered[limit - 1 :]))]
    return [(name, val, (val / total) * 100.0) for name, val in top]


def render_activity_svg(metrics: ProfileMetrics, theme_name: str) -> str:
    """Project 52 weeks onto one continuous waterfront, oldest week at left."""
    days = sorted(metrics.calendar_days)[-364:]
    if len(days) != 364 or any(
        date != days[0][0] + dt.timedelta(days=i) or count < 0
        for i, (date, count) in enumerate(days)
    ):
        raise ValueError("Expected 364 consecutive days of contribution counts")
    dark = theme_name == "dark"
    bg, ink, muted, rule = (
        ("#0a111f", "#eff7ff", "#a3bbd3", "#22364d") if dark else
        ("#f6faff", "#142943", "#46617a", "#d2e2ef")
    )
    total = sum(count for _, count in days)
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1120 420" width="1120" height="420" font-family="Arial, sans-serif" role="img">',
           f'<title>Contribution city · {total:,} contributions over 52 weeks</title>',
           f'<rect width="1120" height="420" rx="16" fill="{bg}"/>']
    add = svg.append

    def label(x, y, text, size=14, color=muted, weight=400, anchor="start"):
        add(f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{color}" font-weight="{weight}">{html.escape(text)}</text>')

    def line(x, y, dx, dy, color, width=1):
        add(f'<path d="M{x:.1f} {y:.1f}l{dx:.1f} {dy:.1f}" stroke="{color}" stroke-width="{width}"/>')

    def dot(x, y, r, color):
        add(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r}" fill="{color}"/>')

    def face(color, *points):
        coords = " ".join(f"{x:.1f},{y:.1f}" for x,y in points)
        add(f'<polygon fill="{color}" points="{coords}"/>')

    def block(x, y, w, depth, h, colors):
        # The week and weekday axes share the same projection at every scale.
        u, v = 18*w, 1.15*w
        a, b = 15*depth, 13*depth
        z = y-h
        face(colors[1], (x-a,z+b),(x-a+u,z+b+v),(x-a+u,y+b+v),(x-a,y+b))
        face(colors[2], (x-a+u,z+b+v),(x+u,z+v),(x+u,y+v),(x-a+u,y+b+v))
        face(colors[0], (x,z),(x+u,z+v),(x+u-a,z+v+b),(x-a,z+b))

    label(32,31,"DEVELOPMENT  /  52 WEEKS",13,"#59e6c6" if dark else "#007767",700)
    label(30,68,"Contribution city",31,ink,700)
    label(1088,51,f"{total:,} contributions",23,ink,700,"end")
    # Reserve headroom as peak days move toward the left of the calendar.
    heights = [10 + min(88, 4.1 * count**.7) if count else 0 for _,count in days]
    highest = min(137 + 1.15*(i//7) + 13*(i%7) - h - 16 for i,h in enumerate(heights))
    if highest < 82:
        scale = (303 - 82) / (303 - highest)
        add(f'<g transform="translate(0 {303*(1-scale):.3f}) scale(1 {scale:.4f})">')
    water = random.Random(17)
    for _ in range(500):
        line(water.randrange(25,1080), water.randrange(126,309), water.randrange(2,13), 0,
             water.choice(("#172c43","#112238") if dark else ("#d9ebf6","#cfe6f2")))
    block(145,151,52,7,12,("#182e44","#203b55","#15293e"))
    block(145,139,52,7,2,("#20374b","#466783","#314e6b"))
    towers = [
        ("#4bbed6","#227c9c","#144969"), ("#36dfce","#138e95","#0b5763"),
        ("#87ffcc","#21b399","#116574"), ("#ffdc8b","#da8656","#873f50")
    ]
    for i,(day,count) in enumerate(days):
        col,row = divmod(i,7)
        x,y = 145+18*col-15*row,137+1.15*col+13*row
        rng = random.Random(day.toordinal())
        add(f'<g><title>{day.isoformat()} · {count} contributions</title>')
        if count == 0:
            block(x,y,.95,.94,1.5,(rng.choice(["#285366","#244c5c","#274654"]),"#163447","#152b40"))
            for j in range(rng.choice([1,1,2])):
                tx,ty = x+rng.uniform(-2,5)+j*5,y+6+j*2
                h = rng.uniform(8,17)
                line(tx,ty,0,-5,"#b29e86",1.3)
                for tier in range(2):
                    w = 4.7-tier
                    base = ty-2-tier*h*.24
                    face("#4d9989",(tx-w,base),(tx,base-h*.76),(tx,base+1))
                    face("#206063",(tx+w,base),(tx,base-h*.76),(tx,base+1))
            if rng.random()<.23:
                line(x-5,y+9,0,-5,"#9ab7c5")
                dot(x-5,y+4,1.4,"#ffe6ac")
        else:
            level = sum(count >= threshold for threshold in (5,15,40))
            height = heights[i]
            colors = towers[level]
            block(x,y,.82,.82,height,colors)
            for z in range(4,int(height)-1,4):
                for k in range(3):
                    u = 2+4*k
                    if rng.random()<.8:
                        line(x-12+u,y+11+u*.064-z,2.2,.14,rng.choice(["#bffaff","#ffdfa1","#64deda"]),1.3)
                    if rng.random()<.65:
                        line(x+3+u,y+11.6-u*.867-z,1.9,-1.65,"#8df4df",1.1)
            roof = y-height
            if level >= 2:
                block(x+1,roof+3,.49,.49,5,colors)
            if level == 3:
                block(x+1,roof,.27,.27,5,colors)
                line(x+1,roof-3,0,-11,"#bbd8e7",1.4)
                dot(x+1,roof-14,1.8,"#ff846f")
        add('</g>')

    if highest < 82:
        add("</g>")
    label(32,323,f"{days[0][0]:%d %b %Y}   —   {days[-1][0]:%d %b %Y}",15,ink,600)
    for i,(name,color) in enumerate(zip(["Trees · 0","1–4","5–14","15–39","40+"],["#4d9989"]+[c[0] for c in towers])):
        x = 658+94*i
        dot(x,318,5,color)
        label(x+12,323,name)
    line(30,344,1060,0,rule)
    label(30,374,"Primary languages" if metrics.language_unit=="repos" else "Language bytes",15,ink,700)
    x=30
    palette=["#49bafe","#807dff","#ffd566","#22cadf","#c88dff","#8396ad"]
    for i,(name,_,share) in enumerate(metrics.languages[:6]):
        pos=212+i*149
        dot(pos,369,4,palette[i])
        label(pos+10,374,f"{name} {round(share, 1):g}%",13,ink)
        width=10.6*share
        line(x,397,max(0,width-3),0,palette[i],5)
        x+=width
    return "\n".join(svg+["</svg>",""])


def collect_metrics(username: str, use_mock: bool = False) -> ProfileMetrics:
    """Collect GitHub metrics via GraphQL (when token is set), REST fallback, or mock data."""
    if use_mock:
        return _mock_metrics(username)

    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        try:
            return _fetch_graphql(username, token)
        except Exception as exc:
            print(f"Warning: GraphQL fetch failed ({exc}); falling back to REST.", file=sys.stderr)

    return _fetch_rest_fallback(username, token)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate GitHub profile activity SVGs.")
    parser.add_argument("--username", default="gnshx", help="GitHub username (default: gnshx)")
    parser.add_argument("--output-dir", default="assets", help="Output directory (default: assets)")
    parser.add_argument("--mock", action="store_true", help="Use deterministic mock data")
    args = parser.parse_args()

    metrics = collect_metrics(args.username, use_mock=args.mock)
    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    for theme in ("dark", "light"):
        svg = render_activity_svg(metrics, theme)
        out_path = out_dir / f"contribution-city-{theme}.svg"
        out_path.write_text(svg, encoding="utf-8")
        print(f"Wrote {out_path}")

    print(
        f"Summary for @{metrics.username}: {metrics.public_repos} public repos "
        f"({metrics.non_fork_repos} non-fork), {metrics.total_stars} stars, "
        f"{metrics.total_contributions} contributions ({metrics.language_unit})."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
