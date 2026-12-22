"""Refresh GitHub activity and recent public upstream merges."""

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
    )[:3]


def entry(pr):
    url = pr["html_url"]
    match = re.fullmatch(r"https://github\.com/([\w.-]+/[\w.-]+)/pull/(\d+)", url, re.ASCII)
    if not match:
        raise ValueError(f"Unexpected pull request URL: {url!r}")

    repository, number = match.groups()
    title = html.escape(" ".join(pr["title"].split()), quote=False)
    title = re.sub(r"([\\\[\]*_~])", r"\\\1", title).replace(chr(96), "&#96;")
    merged = date.fromisoformat(pr["pull_request"]["merged_at"][:10])
    return f"- [{repository} #{number}]({url}) · {title} · {merged:%b} {merged.day}, {merged.year}"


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
        '<svg xmlns="http://www.w3.org/2000/svg" width="960" height="448" viewBox="0 0 960 448">',
        f'<title>{summary}</title>',
        '<rect width="960" height="448" rx="19" fill="#fff3d9"/>',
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
    svg += ['<text x="480" y="300" font-size="26">Last 365 days</text>', '</g></svg>']
    return "\n".join(svg) + "\n", summary




def main():
    current = README.read_text(encoding="utf-8")
    if current.count(START) != 1 or current.count(END) != 1:
        raise ValueError("Expected one pair of merge-list markers")
    before, after = current.split(START)
    _, after = after.split(END, 1)
    pulls = recent_merges()
    body = "\n".join(entry(pr) for pr in pulls) or "No public upstream merges yet."
    updated = f"{before}{START}\n{body}\n{END}{after}"
    days, totals = activity()
    graphic, description = render_activity(days, totals)
    start, end = "<!-- stats:start -->", "<!-- stats:end -->"
    if updated.count(start) != 1 or updated.count(end) != 1:
        raise ValueError("Expected one pair of activity markers")
    before, rest = updated.split(start)
    _, after = rest.split(end)
    updated = (f"{before}{start}\n![{description}](assets/activity.svg)\n\n"
               f"Updated {days[-1][0]:%d %b %Y} · PR and issue totals cover all public activity.\n{end}{after}")
    (README.parent / "assets/activity.svg").write_text(graphic, encoding="utf-8", newline="\n")
    if updated != current:
        README.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
