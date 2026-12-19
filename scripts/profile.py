"""Render the GitHub README panels with Python 3.10+ and public GitHub data."""

import itertools
import json
import os
import re
from collections import Counter
from datetime import date
from html import escape
from html.parser import HTMLParser
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
USER = "raihantririzqi"
BLUE = "#499aff"
TEXT = "#e6edf7"
MUTED = "#a3b9d9"
LEVELS = ["#142344", "#183e7e", "#1c65cc", "#3996ff", "#9cdaff"]
COLORS = ["#378aff", "#79d8ff", "#a794ff", "#3662c0", "#48c6b2", "#435779"]
LOGOS = [
    "nextdotjs",
    "typescript",
    "go",
    "python",
    "rust",
    "flutter",
    "dart",
    "docker",
    "linux",
    "git",
]


# The base SVG is fully visible when motion is disabled or CSS is unavailable.
ENTRANCE = """<style>
@media (prefers-reduced-motion: no-preference) {
  .rise { animation: rise 360ms cubic-bezier(.2,.8,.3,1) var(--delay) backwards }
  .bar {
    transform-box: fill-box;
    transform-origin: center bottom;
    animation: grow 520ms steps(14,end) var(--delay) backwards;
  }
  .light { animation: illuminate 280ms ease-out var(--delay) backwards }
  @keyframes rise {
    from { opacity: 0; transform: translateY(10px) }
    to { opacity: 1; transform: translateY(0) }
  }
  @keyframes grow {
    from { transform: scaleY(0) }
    to { transform: scaleY(1) }
  }
  @keyframes illuminate {
    from { opacity: .14 }
    40% { opacity: 1; filter: brightness(1.6) }
    to { opacity: 1; filter: brightness(1) }
  }
}
</style>"""


def reveal(content, effect, delay_ms):
    return f'<g class="{effect}" style="--delay:{delay_ms}ms">{content}</g>'


def fetch(url):
    headers = {"User-Agent": "raihantririzqi-profile", "Accept-Language": "en"}
    token = os.getenv("GITHUB_TOKEN")
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = "Bearer " + token
    with urlopen(Request(url, headers=headers), timeout=20) as response:
        return response.read().decode()


class Calendar(HTMLParser):
    """Match each public calendar cell to its count by tooltip ID."""

    def __init__(self):
        super().__init__()
        self.cells = {}
        self.counts = {}
        self.target = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "td" and "data-date" in attr:
            self.cells[attr["id"]] = (
                date.fromisoformat(attr["data-date"]),
                int(attr["data-level"]),
            )
        if tag == "tool-tip":
            self.target = attr.get("for")

    def handle_data(self, data):
        match = re.match(r"(No|[\d,]+) contributions? on ", data.strip())
        if self.target and match:
            self.counts[self.target] = int(match[1].replace(",", "").replace("No", "0"))

    def handle_endtag(self, tag):
        if tag == "tool-tip":
            self.target = None

    def days(self):
        days = sorted(
            (day, self.counts[key], level) for key, (day, level) in self.cells.items()
        )
        if (
            not 365 <= len(days) <= 372
            or days[0][0].weekday() != 6
            or any(
                b[0].toordinal() - a[0].toordinal() != 1
                for a, b in itertools.pairwise(days)
            )
        ):
            raise ValueError("Incomplete GitHub contribution calendar")
        return days


def language_bytes():
    totals = Counter()
    page = 1
    while True:
        repos = json.loads(
            fetch(
                f"https://api.github.com/users/{USER}/repos?type=owner&per_page=100&page={page}"
            )
        )
        for repo in repos:
            if not repo["fork"] and not repo["private"]:
                totals.update(json.loads(fetch(repo["languages_url"])))
        if len(repos) < 100:
            return totals
        page += 1


def streaks(days):
    """Allow the final day to be in progress. Bound both streaks to the displayed window."""
    current = longest = 0
    for day, count, _ in days:
        if count:
            current += 1
            longest = max(longest, current)
        elif day != days[-1][0]:
            current = 0
    return current, longest


def shares(languages):
    """Allocate exactly 100 blocks by largest remainder, including smaller languages."""
    items = sorted(languages.items(), key=lambda item: (-item[1], item[0]))
    if len(items) > 6:
        items = items[:5] + [("Other", sum(size for _, size in items[5:]))]
    total = sum(size for _, size in items)
    if not total:
        raise ValueError("No public language data")
    percentages = [100 * size / total for _, size in items]
    blocks = [int(p) for p in percentages]
    order = sorted(
        range(len(items)), key=lambda i: percentages[i] - blocks[i], reverse=True
    )
    for i in order[: 100 - sum(blocks)]:
        blocks[i] += 1
    return [
        (name, pct, count) for (name, _), pct, count in zip(items, percentages, blocks)
    ]


def rect(x, y, width, height, color):
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{color}"/>'


def label(x, y, value, size=16, color=TEXT, anchor="start", weight=500):
    return (
        f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" '
        f'text-anchor="{anchor}" font-weight="{weight}">{escape(str(value))}</text>'
    )


def heading(x, y, name):
    return (
        rect(x - 3, y - 18, 16, 20, "#0f2751")
        + rect(x, y - 15, 10, 14, BLUE)
        + label(x + 21, y, name, 22, weight=700)
    )


def logo(slug, x, y):
    svg = ET.parse(ROOT / "assets" / "stack" / f"{slug}.svg").getroot()
    style = svg.findtext("{*}style")
    color = re.search(r"\.mark\s*\{\s*fill:\s*(#[\da-fA-F]+)", style)[1]
    path = svg.find("./{*}path[@class='mark']").get("d")
    return (
        f"<g><desc>{escape(svg.findtext('{*}desc'))}</desc>"
        f'<path transform="translate({x - 18} {y}) scale(1.5)" fill="{color}" d="{path}"/>'
        + label(x, y + 60, svg.findtext("{*}title"), 14, anchor="middle")
        + "</g>"
    )


def stats(x, y, days):
    months = Counter()
    for day, count, _ in days:
        months[day.replace(day=1)] += count
    values = sorted(months.items())[-6:]
    peak = max(1, max(n for _, n in values))
    parts = [
        heading(x, y, "Stats"),
        label(x + 408, y, "Contributions / month", 14, MUTED, "end"),
    ]
    for i, (month, count) in enumerate(values):
        cx = x + 34 + 68 * i
        height = round(110 * count / peak)
        parts.append(label(cx, y + 166, month.strftime("%b"), 15, MUTED, "middle"))
        delay = 320 + 65 * i
        value = label(cx, y + 132 - height, count, 16, TEXT, "middle", 700)
        parts.append(reveal(value, "rise", delay + 390))
        segments = []
        for offset in range(0, height, 8):
            h = min(height - offset, 6)
            color = "#88d6ff" if i == 5 else LEVELS[1 + offset // 38]
            segments.append(rect(cx - 21, y + 142 - offset - h, 42, h, color))
        parts.append(reveal("".join(segments), "bar", delay))
    return "".join(parts)


def language_chart(x, y, languages):
    parts = [
        heading(x, y, "Languages"),
        label(x + 408, y, "Public code bytes", 14, MUTED, "end"),
    ]
    cells = []
    for i, (name, pct, blocks) in enumerate(shares(languages)):
        cy = y + 40 + 25 * i
        color = COLORS[i]
        parts += [
            rect(x + 174, cy - 11, 11, 11, color),
            label(x + 195, cy, name, 15),
            label(x + 408, cy, f"{pct:.1f}%", 15, MUTED, "end"),
        ]
        for _ in range(blocks):
            row, col = divmod(len(cells), 10)
            cells.append(rect(x + col * 14, y + 28 + row * 14, 12, 12, color))
    for row in range(10):
        strip = "".join(cells[row * 10 : (row + 1) * 10])
        parts.append(reveal(strip, "light", 480 + row * 65))
    return "".join(parts)


def calendar(x, y, days, mobile):
    start, end = days[0][0], days[-1][0]
    current, longest = streaks(days)
    total = sum(count for _, count, _ in days)
    parts = [
        heading(x, y, "Streak"),
        label(
            x + (408 if mobile else 884),
            y,
            f"{start:%d %b %Y} – {end:%d %b %Y}",
            14,
            MUTED,
            "end",
        ),
    ]
    step = 7 if mobile else 12
    left = x + (35 if mobile else 45)
    for row, name in [(1, "Mon"), (3, "Wed"), (5, "Fri")]:
        parts.append(label(x, y + 53 + row * step, name, 12 if mobile else 14, MUTED))
    last = -6
    weeks = []
    for day, _, level in days:
        col = (day - start).days // 7
        cx = left + col * step
        if day.day == 1 and col - last >= (6 if mobile else 3) and col <= 49:
            parts.append(label(cx, y + 33, day.strftime("%b"), 13, MUTED))
            last = col
        if col == len(weeks):
            weeks.append([])
        weeks[col].append(
            rect(
                cx,
                y + 44 + (day.weekday() + 1) % 7 * step,
                step - 1 if mobile else step - 2,
                step - 1 if mobile else step - 2,
                LEVELS[level],
            )
        )
    for col, week in enumerate(weeks):
        parts.append(reveal("".join(week), "light", 790 + col * 18))
    for i, (value, name) in enumerate(
        [
            (f"{total:,}", "Contributions"),
            (f"{current}d", "Current streak"),
            (f"{longest}d", "Longest streak"),
        ]
    ):
        if mobile:
            cx = x + 68 + i * 136
            parts += [
                label(cx, y + 133, value, 23, BLUE, "middle", 700),
                label(cx, y + 155, name, 14, MUTED, "middle"),
            ]
        else:
            cy = y + 54 + i * 38
            parts += [
                label(x + 758, cy, value, 20, BLUE, "end", 700),
                label(x + 770, cy, name, 14, TEXT),
            ]
    return "".join(parts)


def render(days, languages, mobile=False):
    width, height = (456, 880) if mobile else (960, 552)
    margin = 24 if mobile else 38
    columns = (len(LOGOS) + 1) // 2 if mobile else len(LOGOS)
    parts = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
            f'width="{width}" height="{height}" font-family="ui-monospace,Menlo,Consolas,monospace">'
        ),
        "<title>Tech stack and GitHub activity for Raihan Tri Rizqi Wibowo</title>",
        ENTRANCE,
        rect(0, 0, width, height, "#070b16"),
    ]
    for i, slug in enumerate(LOGOS):
        x = round(margin + (i % columns + 0.5) * (width - 2 * margin) / columns)
        icon = logo(slug, x, 27 + i // columns * 87)
        parts.append(reveal(icon, "rise", i * 55))
    for y in [195, 430, 665] if mobile else [112, 350]:
        parts.append(
            f'<path d="M{margin} {y}H{width - margin}" stroke="#28477b" stroke-dasharray="5 6"/>'
        )
    parts.append(stats(margin, 232 if mobile else 150, days))
    parts.append(
        language_chart(24 if mobile else 514, 467 if mobile else 150, languages)
    )
    parts.append(calendar(margin, 702 if mobile else 388, days, mobile))
    return "\n".join(parts + ["</svg>\n"])


def main():
    page = Calendar()
    page.feed(fetch(f"https://github.com/users/{USER}/contributions"))
    days = page.days()
    languages = language_bytes()
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    for mobile, name in [(False, "profile.svg"), (True, "profile-mobile.svg")]:
        svg = render(days, languages, mobile)
        ET.fromstring(svg)
        (out / name).write_text(svg, encoding="utf-8")


if __name__ == "__main__":
    main()
