#!/usr/bin/env python3
"""Generate animated assets/codebase-stats.svg from GitHub GraphQL API stats."""

from __future__ import annotations

import html
import json
import os
import sys
import urllib.request
from pathlib import Path

USERNAME = os.environ.get("GH_USERNAME", "deepaksah11")
OUT_PATH = Path(__file__).resolve().parent.parent / "assets" / "codebase-stats.svg"

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC, isFork: false) {
      totalCount
      nodes {
        name
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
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

FALLBACK_COLORS = {
    "TypeScript": "#3178C6",
    "JavaScript": "#F1E05A",
    "Java": "#E07A2F",
    "CSS": "#818CF8",
    "Python": "#34D399",
    "EJS": "#F472B6",
    "HTML": "#FB923C",
    "Dockerfile": "#38BDF8",
}


def fetch_stats() -> dict:
    if len(sys.argv) > 1 and Path(sys.argv[1]).is_file():
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    token = os.environ.get("GITHUB_TOKEN")
    if not token:
        raise RuntimeError("GITHUB_TOKEN is required when no JSON file argument is given.")

    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "deepaksah11-profile-stats",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def format_bytes(num_bytes: int) -> str:
    if num_bytes >= 1_000_000:
        return f"{num_bytes / 1_000_000:.2f} MB"
    return f"{num_bytes / 1_000:.0f} KB"


def render_svg(data: dict) -> str:
    user = data["data"]["user"]
    repo_count = user["repositories"]["totalCount"]
    cal = user["contributionsCollection"]["contributionCalendar"]
    total_contribs = cal["totalContributions"]

    lang_totals: dict[str, int] = {}
    lang_colors: dict[str, str] = {}
    for repo in user["repositories"]["nodes"]:
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            lang_totals[name] = lang_totals.get(name, 0) + edge["size"]
            lang_colors[name] = FALLBACK_COLORS.get(name, edge["node"].get("color") or "#94A3B8")

    total_bytes = max(sum(lang_totals.values()), 1)
    sorted_langs = sorted(lang_totals.items(), key=lambda x: -x[1])

    top = sorted_langs[:5]
    other_bytes = sum(v for _, v in sorted_langs[5:])
    items = [(name, size, lang_colors[name]) for name, size in top]
    if other_bytes > 0:
        items.append(("Other", other_bytes, "#64748B"))

    bar_x = 34
    bar_y = 92
    bar_w = 432
    bar_h = 14
    cur_x = float(bar_x)
    segments = []
    for name, size, color in items:
        seg_w = (size / total_bytes) * bar_w
        if seg_w < 1:
            continue
        segments.append(
            f'<rect x="{cur_x:.2f}" y="{bar_y}" width="{seg_w:.2f}" height="{bar_h}" fill="{color}"/>'
        )
        cur_x += seg_w

    legend_svg = []
    for idx, (name, size, color) in enumerate(items):
        col = idx % 2
        row = idx // 2
        lx = 34 + col * 222
        ly = 132 + row * 28
        pct = (size / total_bytes) * 100
        safe_name = html.escape(name)
        delay = f"{0.15 + idx * 0.08:.2f}s"
        legend_svg.append(
            f'<g style="opacity:0;animation:fadeUp 0.45s ease-out {delay} forwards;">'
            f'<circle cx="{lx + 5}" cy="{ly - 4}" r="4.5" fill="{color}"/>'
            f'<text x="{lx + 18}" y="{ly}" fill="#E2E8F0" font-size="12.5" font-weight="500" class="sans">{safe_name}</text>'
            f'<text x="{lx + 196}" y="{ly}" text-anchor="end" fill="#94A3B8" font-size="12" class="mono">{pct:.1f}%</text>'
            f'</g>'
        )

    tiles = [
        ("ORIGINAL PUBLIC REPOS", str(repo_count), "#38BDF8"),
        ("CONTRIBUTIONS (12M)", str(total_contribs), "#34D399"),
        ("PUBLIC SOURCE CODE", format_bytes(total_bytes), "#818CF8"),
        ("VERIFIED CERTIFICATIONS", "2", "#FBBF24"),
    ]
    tiles_svg = []
    for idx, (label, val, accent) in enumerate(tiles):
        col = idx % 2
        row = idx // 2
        tx = 516 + col * 181
        ty = 64 + row * 72
        delay = f"{idx * 0.55:.2f}s"
        tiles_svg.append(
            f'<rect x="{tx}" y="{ty}" width="169" height="60" rx="10" fill="#111A2E" stroke="#1E293B" stroke-width="1"/>'
            f'<rect x="{tx}" y="{ty + 14}" width="3.5" height="32" rx="1.75" fill="{accent}" style="animation:accentGlow 2.8s ease-in-out {delay} infinite;"/>'
            f'<text x="{tx + 16}" y="{ty + 27}" fill="#F8FAFC" font-size="22" font-weight="700" class="sans">{html.escape(val)}</text>'
            f'<text x="{tx + 16}" y="{ty + 45}" fill="#94A3B8" font-size="9.5" font-weight="600" letter-spacing="0.5" class="mono">{html.escape(label)}</text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 220" width="900" height="220" role="img" aria-label="Deepak Sah public GitHub engineering snapshot">
  <defs>
    <linearGradient id="sbg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="#0B1120"/>
      <stop offset="100%" stop-color="#0F172A"/>
    </linearGradient>
    <linearGradient id="barShine" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="#FFFFFF" stop-opacity="0"/>
      <stop offset="50%" stop-color="#FFFFFF" stop-opacity="0.38"/>
      <stop offset="100%" stop-color="#FFFFFF" stop-opacity="0"/>
    </linearGradient>
    <clipPath id="sclip">
      <rect x="1" y="1" width="898" height="218" rx="14" ry="14"/>
    </clipPath>
    <clipPath id="barClip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="7" ry="7"/>
    </clipPath>
    <style>
      .sans {{ font-family: 'Segoe UI', -apple-system, BlinkMacSystemFont, Roboto, Helvetica, Arial, sans-serif; }}
      .mono {{ font-family: 'JetBrains Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; }}
      @keyframes growBar {{
        0% {{ transform: scaleX(0); }}
        100% {{ transform: scaleX(1); }}
      }}
      @keyframes shineMove {{
        0% {{ transform: translateX(-140px); }}
        65%, 100% {{ transform: translateX(520px); }}
      }}
      @keyframes accentGlow {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.4; }}
      }}
      @keyframes livePulse {{
        0%, 100% {{ opacity: 1; transform: scale(1); }}
        50% {{ opacity: 0.45; transform: scale(0.8); }}
      }}
      @keyframes fadeUp {{
        0% {{ opacity: 0; transform: translateY(5px); }}
        100% {{ opacity: 1; transform: translateY(0); }}
      }}
      .bar-grow {{
        transform-box: fill-box;
        transform-origin: left center;
        animation: growBar 1.1s cubic-bezier(0.22, 1, 0.36, 1) forwards;
      }}
      .shine {{ animation: shineMove 4.2s ease-in-out infinite; }}
      .live-dot {{
        transform-box: fill-box;
        transform-origin: center;
        animation: livePulse 2s ease-in-out infinite;
      }}
    </style>
  </defs>

  <g clip-path="url(#sclip)">
    <rect x="0" y="0" width="900" height="220" fill="url(#sbg)"/>

    <!-- Left panel header -->
    <text x="34" y="39" fill="#38BDF8" font-size="11" font-weight="600" letter-spacing="1.4" class="mono">CODEBASE DISTRIBUTION</text>
    <text x="34" y="64" fill="#F8FAFC" font-size="18" font-weight="700" class="sans">Languages Across Public Repos</text>

    <!-- Animated stacked progress bar + shimmer -->
    <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="7" fill="#1E293B"/>
    <g clip-path="url(#barClip)">
      <g class="bar-grow">
        {''.join(segments)}
      </g>
      <rect x="{bar_x}" y="{bar_y}" width="110" height="{bar_h}" fill="url(#barShine)" class="shine"/>
    </g>

    <!-- Legend -->
    {''.join(legend_svg)}

    <!-- Vertical divider -->
    <line x1="490" y1="26" x2="490" y2="194" stroke="#1E293B" stroke-width="1"/>

    <!-- Right panel header with pulsing live dot -->
    <text x="516" y="39" fill="#34D399" font-size="11" font-weight="600" letter-spacing="1.4" class="mono">ENGINEERING SNAPSHOT</text>
    <circle cx="852" cy="35" r="3.8" fill="#34D399" class="live-dot"/>
    <text x="842" y="38.5" text-anchor="end" fill="#64748B" font-size="9" font-weight="600" letter-spacing="0.8" class="mono">LIVE</text>

    <!-- Stat tiles -->
    {''.join(tiles_svg)}
  </g>

  <rect x="1" y="1" width="898" height="218" rx="14" ry="14" fill="none" stroke="#1E293B" stroke-width="1.2"/>
</svg>
"""


def main() -> None:
    data = fetch_stats()
    svg = render_svg(data)
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(svg, encoding="utf-8")
    print(f"Wrote {OUT_PATH} ({len(svg)} bytes)")


if __name__ == "__main__":
    main()
