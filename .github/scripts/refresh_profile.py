"""Refresh GitHub activity and recent public upstream merges."""

import hashlib
import html
import json
import re
import subprocess
from datetime import date
from pathlib import Path


README = Path(__file__).resolve().parents[2] / "README.md"
START = "<!-- recent-merges:start -->"
END = "<!-- recent-merges:end -->"
USERNAME = "ANSHUL-REAL"


def recent_merges():
    query = f"is:pr is:public is:merged author:{USERNAME} -user:{USERNAME}"
    output = subprocess.check_output(
        [
            "gh", "api", "--method", "GET", "--paginate", "--slurp",
            "search/issues", "-f", f"q={query}", "-F", "per_page=100",
        ],
        encoding="utf-8",
    )
    pages = json.loads(output)
    if any(page["incomplete_results"] for page in pages):
        raise RuntimeError("GitHub returned incomplete search results")

    pulls = [item for page in pages for item in page["items"]]
    return sorted(
        pulls, key=lambda item: item["pull_request"]["merged_at"], reverse=True
    )


def contributions(pulls):
    config = json.loads(Path(__file__).with_name("highlights.json").read_text())
    preferred = config["featured"]
    rows = {}
    for pr in pulls:
        url = pr["html_url"]
        if url in config["exclude"]:
            continue
        match = re.fullmatch(r"https://github\.com/([\w.-]+)/([\w.-]+)/pull/(\d+)", url, re.ASCII)
        if not match or match[1].lower() == USERNAME.lower():
            raise ValueError(f"Unexpected upstream PR URL {url}")
        title = " ".join(pr["title"].split())
        name, text = config["descriptions"].get(url, (match[2], title))
        rows[url] = dict(url=url, name=name, number=int(match[3]), description=text,
                         merged=pr["pull_request"]["merged_at"][:10])
    if not rows:
        raise ValueError("Refusing to replace the portfolio with an empty result")
    # Python's stable sort keeps unpinned PRs in reverse merge order.
    return sorted(rows.values(), key=lambda row: preferred.index(row["url"])
                  if row["url"] in preferred else len(preferred))


def safe(text):
    return re.sub(r'([\\\[\]*_~|])', r'\\\1', html.escape(text, quote=False)).replace(chr(96), "&#96;")


def merge_section(rows):
    def link(row):
        return f'[{safe(row["name"])} #{row["number"]}]({row["url"]})'

    lines = ["| Featured PR | What changed |", "| :--- | :--- |"]
    for row in rows[:3]:
        lines.append(f'| {link(row)} | {safe(row["description"])} |')
    if rows[3:]:
        lines += ["", "<details>", f"<summary>Show {len(rows)-3} more merged PRs · newest first</summary>", ""]
        for row in rows[3:]:
            lines.append(f'- {link(row)} · {safe(row["description"])} · {row["merged"]}')
        lines += ["", "</details>"]
    return "\n".join(lines)


def activity():
    query = """
    query($login: String!, $prs: String!, $issues: String!, $merged: String!) {
      user(login: $login) {
        contributionsCollection {
          contributionCalendar {
            weeks { contributionDays { date contributionCount } }
          }
        }
      }
      prs: search(query: $prs, type: ISSUE, first: 1) { issueCount }
      issues: search(query: $issues, type: ISSUE, first: 1) { issueCount }
      merged: search(query: $merged, type: ISSUE, first: 1) { issueCount }
    }
    """
    public = f"author:{USERNAME} is:public"
    result = subprocess.check_output([
        "gh", "api", "graphql", "-f", f"query={query}", "-f", f"login={USERNAME}",
        "-f", f"prs={public} is:pr", "-f", f"issues={public} is:issue",
        "-f", f"merged={public} is:pr is:merged -user:{USERNAME}",
    ], encoding="utf-8")
    data = json.loads(result)["data"]
    weeks = data["user"]["contributionsCollection"]["contributionCalendar"]["weeks"]
    days = [(date.fromisoformat(d["date"]), d["contributionCount"])
            for week in weeks for d in week["contributionDays"]][-365:]
    if len(days) != 365 or any((b[0] - a[0]).days != 1 for a, b in zip(days, days[1:])):
        raise ValueError("Expected 365 consecutive calendar days")
    return days, [data[key]["issueCount"] for key in ("prs", "merged", "issues")]


def streaks(counts):
    # Allow the unfinished calendar day to remain empty.
    run = best = 0
    for count in counts if counts[-1] else counts[:-1]:
        run = run + 1 if count else 0
        best = max(best, run)
    return run, best


def render_activity(days, totals):
    counts = [count for _, count in days]
    current, best = streaks(counts)
    labels = ["Contributions", "Current streak", "Best streak",
              "Pull requests", "Upstream merges", "Issues opened"]
    values = [f"{sum(counts):,}", *[f"{n} day{'s' if n != 1 else ''}" for n in (current, best)],
              *[f"{n:,}" for n in totals]]
    summary = ", ".join(f"{label} {v}" for label, v in zip(labels, values))
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="660" viewBox="0 0 960 660">',
        f'<title>{summary}</title>',
        '<rect width="960" height="660" rx="19" fill="#fff3d9"/>',
        '<g font-family="Arial, sans-serif" font-weight="bold" text-anchor="middle" fill="#211d29">',
    ]
    colors = ["#ffc449", "#fe93c9", "#b7a5ff", "#77e8be", "#ffc449", "#fe93c9"]
    for index, (label, value, color) in enumerate(zip(labels, values, colors)):
        x, y = 22 + index % 3 * 310, 20 + index // 3 * 302
        svg.extend([
            f'<rect x="{x+4}" y="{y+5}" width="292" height="101" rx="14" fill="#211d29"/>',
            f'<rect x="{x}" y="{y}" width="292" height="101" rx="14" fill="{color}" stroke="#211d29" stroke-width="3"/>',
            f'<text x="{x+146}" y="{y+51}" font-size="44">{value}</text>',
            f'<text x="{x+146}" y="{y+84}" font-size="27">{label}</text>',
        ])
    palette = ["#e2d7c5", "#c2afea", "#9977e0", "#714bba", "#432573"]
    offset = (days[0][0].weekday() + 1) % 7
    for i, (_, n) in enumerate(days):
        col, row = divmod(i + offset, 7)
        color = palette[sum(n >= limit for limit in (1, 3, 6, 10))]
        svg.append(f'<rect x="{30+col*17}" y="{150+row*17}" width="14" height="14" rx="3" fill="{color}"/>')
    svg += ['<text x="480" y="300" font-size="26">Last 365 days</text>',  '</g>']
    recent = days[-30:]
    peak = max(1, max(n for _, n in recent))
    summary += f", Last 30 days {sum(counts[-30:])} contributions"
    svg.append('<g font-family="Arial, sans-serif" fill="#211d29">')
    svg.append(f'<text x="26" y="485" font-size="25" font-weight="bold">30-day history</text>')
    svg.append(f'<text x="930" y="485" text-anchor="end" font-size="22">{sum(counts[-30:])} contributions · {sum(n>0 for n in counts[-30:])} active days</text>')
    for i, (day, n) in enumerate(recent):
        x, height = 30 + 30*i, max(4, round(92*n/peak))
        color = "#714bba" if n else "#ded3bd"
        svg.append(f'<rect x="{x}" y="{610-height}" width="22" height="{height}" rx="4" fill="{color}"><title>{day} · {n}</title></rect>')
        if n and n == peak:
            svg.append(f'<text x="{x+11}" y="511" text-anchor="middle" font-size="14">{n}</text>')
        if i in (0, 7, 14, 21, 29):
            anchor = "start" if i == 0 else "end" if i == 29 else "middle"
            svg.append(f'<text x="{x+11}" y="639" text-anchor="{anchor}" font-size="18">{day:%d %b}</text>')
    svg.append("</g></svg>")
    return "\n".join(svg) + "\n", summary




def main():
    current = README.read_text(encoding="utf-8")
    if current.count(START) != 1 or current.count(END) != 1:
        raise ValueError("Expected one pair of merge-list markers")
    before, after = current.split(START)
    _, after = after.split(END, 1)
    pulls = recent_merges()
    rows = contributions(pulls)
    body = merge_section(rows)
    updated = f"{before}{START}\n{body}\n{END}{after}"
    days, totals = activity()
    graphic, description = render_activity(days, totals)
    version = hashlib.sha256(graphic.encode()).hexdigest()[:12]
    start, end = "<!-- stats:start -->", "<!-- stats:end -->"
    if updated.count(start) != 1 or updated.count(end) != 1:
        raise ValueError("Expected one pair of activity markers")
    before, rest = updated.split(start)
    _, after = rest.split(end)
    updated = (f"{before}{start}\n![{description}](https://raw.githubusercontent.com/ANSHUL-REAL/ANSHUL-REAL/main/assets/activity.svg?v={version})\n\n"
               f"Through {days[-1][0]:%d %b %Y} · Streaks cover the last 365 days. PR and issue counts cover all public activity.\n{end}{after}")
    (README.parent / "assets/activity.svg").write_text(graphic, encoding="utf-8", newline="\n")
    (README.parent / "assets/merges.json").write_text(
        json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    if updated != current:
        README.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
