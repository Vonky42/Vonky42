#!/usr/bin/env python3
"""Generate the profile card SVGs (dark + light) from GitHub language stats.

Env vars:
  GH_TOKEN  optional; with it, private repos are included (needs repo read access)
  GH_USER   GitHub username (default: Vonky42)
"""
import json
import os
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

# ---- Edit these -------------------------------------------------------------
NAME = "Vonky42"
SUBTITLE = "MSc Computer & Embedded Systems Engineering, TU Delft"
TOP_N = 5                     # languages shown before grouping the rest as "Other"
EXCLUDE_LANGS = set()         # e.g. {"Jupyter Notebook", "Makefile"}
EXCLUDE_REPOS = set()         # repo names to skip (the profile repo is always skipped)
# -----------------------------------------------------------------------------

USER = os.environ.get("GH_USER", "Vonky42")
TOKEN = os.environ.get("GH_TOKEN", "").strip()
OUT = Path(__file__).resolve().parents[2] / "assets"

THEMES = {
    "dark": dict(
        bg="#0d1117", border="#30363d", text="#e6edf3", dim="#7d8590", rule="#21262d",
        other="#484f58",
    ),
    "light": dict(
        bg="#ffffff", border="#d0d7de", text="#1f2328", dim="#656d76", rule="#d8dee4",
        other="#afb8c1",
    ),
}

LINGUIST_URL = "https://raw.githubusercontent.com/github-linguist/linguist/main/lib/linguist/languages.yml"

# Bar segments grow in left-to-right one after another, legend items fade in behind them.
# Set ANIMATE = False for a static card. Reduced-motion users always get the static card.
ANIMATE = True
STAGGER = 0.12  # seconds between segments

ANIMATION_CSS = """<style>
.seg{transform-box:fill-box;transform-origin:left center;animation:grow .55s cubic-bezier(.2,.7,.2,1) both}
.leg{animation:fade .5s ease-out both}
@keyframes grow{from{transform:scaleX(0)}to{transform:scaleX(1)}}
@keyframes fade{from{opacity:0}to{opacity:1}}
@media (prefers-reduced-motion:reduce){.seg,.leg{animation:none}}
</style>""" if ANIMATE else ""

FONT ="'JetBrains Mono','SFMono-Regular',ui-monospace,Menlo,Consolas,'Liberation Mono',monospace"


def api(path):
    req = urllib.request.Request(f"https://api.github.com{path}")
    req.add_header("Accept", "application/vnd.github+json")
    req.add_header("User-Agent", "profile-card-generator")
    if TOKEN:
        req.add_header("Authorization", f"Bearer {TOKEN}")
    with urllib.request.urlopen(req) as r:
        return json.load(r)


def linguist_colors():
    """Parse language -> color from Linguist's languages.yml (top-level keys + 'color:' lines)."""
    colors, current = {}, None
    try:
        req = urllib.request.Request(LINGUIST_URL, headers={"User-Agent": "profile-card-generator"})
        with urllib.request.urlopen(req) as r:
            for line in r.read().decode().splitlines():
                if line and not line[0].isspace() and line.endswith(":") and not line.startswith("#"):
                    current = line[:-1].strip('"\'')
                elif current and line.strip().startswith("color:"):
                    colors[current] = line.split(":", 1)[1].strip().strip('"\'')
    except Exception as e:
        print("Could not fetch Linguist colors:", e)
    return colors


def list_repos():
    repos, page = [], 1
    while True:
        if TOKEN:
            path = f"/user/repos?affiliation=owner&visibility=all&per_page=100&page={page}"
        else:
            path = f"/users/{USER}/repos?type=owner&per_page=100&page={page}"
        batch = api(path)
        repos += batch
        if len(batch) < 100:
            return repos
        page += 1


def language_totals():
    totals = {}
    for repo in list_repos():
        name = repo["name"]
        if repo.get("fork") or name.lower() == USER.lower() or name in EXCLUDE_REPOS:
            continue
        for lang, size in api(f"/repos/{repo['full_name']}/languages").items():
            if lang not in EXCLUDE_LANGS:
                totals[lang] = totals.get(lang, 0) + size
    return totals


def top_languages(totals):
    total = sum(totals.values())
    if not total:
        return []
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)
    top = [(lang, size / total) for lang, size in ranked[:TOP_N]]
    rest = sum(size for _, size in ranked[TOP_N:]) / total
    if rest > 0:
        top.append(("Other", rest))
    return top


def render(langs, t, colors):
    def color_of(lang):
        return colors.get(lang, t["other"]) if lang != "Other" else t["other"]

    W, PAD = 900, 40
    inner = W - 2 * PAD
    H = 280 if langs else 220
    o = []
    o.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
             f'role="img" aria-label="{escape(NAME)}: {escape(SUBTITLE)}">')
    o.append(f'<rect x="0.5" y="0.5" width="{W-1}" height="{H-1}" rx="8" fill="{t["bg"]}" stroke="{t["border"]}"/>')
    o.append(ANIMATION_CSS)
    o.append(f'<g font-family="{FONT}">')

    # header: user / README.md
    o.append(f'<text x="{PAD}" y="48" font-size="13" fill="{t["text"]}">{escape(USER)}'
             f'<tspan fill="{t["dim"]}"> / </tspan>README<tspan fill="{t["dim"]}">.md</tspan></text>')
    # name + subtitle
    o.append(f'<text x="{PAD}" y="118" font-size="44" font-weight="700" fill="{t["text"]}">{escape(NAME)}</text>')
    o.append(f'<text x="{PAD}" y="160" font-size="16" fill="{t["dim"]}">{escape(SUBTITLE)}</text>')

    if langs:
        o.append(f'<line x1="{PAD}" y1="190.5" x2="{W-PAD}" y2="190.5" stroke="{t["rule"]}"/>')

        # segmented bar
        gap, min_w = 4, 6
        avail = inner - gap * (len(langs) - 1)
        widths = [max(min_w, share * avail) for _, share in langs]
        scale = avail / sum(widths)
        x = PAD
        for i, w in enumerate(widths):
            w *= scale
            color = color_of(langs[i][0])
            o.append(f'<rect class="seg" style="animation-delay:{0.15 + i * STAGGER:.2f}s" '
                     f'x="{x:.1f}" y="212" width="{w:.1f}" height="6" rx="3" fill="{color}"/>')
            x += w + gap

        # legend
        x, fs = PAD, 13
        char_w = fs * 0.6
        for i, (lang, share) in enumerate(langs):
            color = color_of(lang)
            pct = f"{max(1, round(share * 100))}%"
            o.append(f'<g class="leg" style="animation-delay:{0.35 + i * STAGGER:.2f}s">')
            o.append(f'<circle cx="{x+4}" cy="243.5" r="4" fill="{color}"/>')
            o.append(f'<text x="{x+14}" y="248" font-size="{fs}" fill="{t["text"]}">{escape(lang)}'
                     f'<tspan fill="{t["dim"]}"> {pct}</tspan></text>')
            o.append('</g>')
            x += 14 + (len(lang) + 1 + len(pct)) * char_w + 26

    o.append('</g></svg>')
    return "\n".join(o) + "\n"


def main():
    print("Token:", "yes, private repos included" if TOKEN else "none, public repos only")
    langs = top_languages(language_totals())
    colors = linguist_colors()
    OUT.mkdir(exist_ok=True)
    for name, theme in THEMES.items():
        (OUT / f"card-{name}.svg").write_text(render(langs, theme, colors))
    print("Languages:", ", ".join(f"{l} {s:.1%}" for l, s in langs) or "none")


if __name__ == "__main__":
    main()
