"""Refresh the latest public upstream merges in README.md."""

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


def main():
    current = README.read_text(encoding="utf-8")
    if current.count(START) != 1 or current.count(END) != 1:
        raise ValueError("Expected one pair of merge-list markers")
    before, after = current.split(START)
    _, after = after.split(END, 1)
    pulls = recent_merges()
    body = "\n".join(entry(pr) for pr in pulls) or "No public upstream merges yet."
    updated = f"{before}{START}\n{body}\n{END}{after}"
    if updated != current:
        README.write_text(updated, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
