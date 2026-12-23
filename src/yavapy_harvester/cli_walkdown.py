"""
        YavaPy harvester -- Walkdown

https://github.com/yavapy/yavapy-harvester

Work down index.csv in DIR from the top, and record each candidate in a CSV in
DIR, whether or not its repository holds a SKILL.md.

The run looks at the rows with an empty checked_at, newest first, and stops at
--limit, or at the first row already looked at. It reads no PyPI index, so run
sync first: without it, the top of index.csv holds nothing new. A row with
serial 0 means removed, and the run passes it with no call and no count. Every
row it looks at is stamped in index.csv: a candidate with its whole row, any
other with checked_at and released_at. It keeps no mark, since index.csv is its
stop sign.

A candidate has the Environment :: Console classifier and a release in the
last 365 days. Its row records the version, the summary, the classifiers,
the release date, when it was checked, and its repository on GitHub, GitLab,
Codeberg, or Bitbucket. Only a GitHub repository is checked, at the tag of
the released version, v{version} and then {version}, for how many SKILL.md
files it holds and the path of one. No matching tag, another host, or a
repository GitHub refuses leaves it unchecked. A rechecked project that is no
longer a candidate drops out.

A GitHub repository also gives its topics and licence, as they are now. PyPI
gives the keywords.

GITHUB_TOKEN, when set, authenticates the GitHub calls. Without it, GitHub
allows 60 an hour.

The one line printed reports the projects checked, the candidates among them,
the candidates with a skill, and the lowest serial reached. It is worded to serve
as the data commit's title.
"""

import os
import urllib.error
from datetime import UTC, datetime

from yavapy_harvester import data, errors, harvest, shared

HELP = "work down the index from the top, newest first"
USAGE = "yavapy-harvester walkdown DIR [--limit N]"
SLOTS = ("DIR",)


def walkdown(directory, get, limit=shared.DEFAULT_LIMIT, token=None, now=None):
    """Look at up to `limit` rows from the top of the index and record the candidates.

    The run stops at the first row already looked at. A removed row is passed,
    with no lookup and no count. The index is written once, at the end, or when a
    lookup fails. Returns (checked, candidates, with skills, lowest serial reached).
    """
    now = now or datetime.now(UTC)
    index = data.read_rows(directory, data.INDEX)
    rows = data.read_rows(directory)
    order = sorted(index.values(), key=lambda row: (-row["serial"], row["name"]))
    reached = order[0]["serial"] if order else 0

    checked = candidates = with_skills = 0
    try:
        for entry in order:
            if entry["serial"] == 0:
                continue
            if checked >= limit or entry["checked_at"]:
                break
            try:
                _, row = harvest.visit(directory, rows, index, entry, get, token, now)
            except (urllib.error.URLError, TimeoutError) as failure:
                raise errors.RuntimeFailure(
                    f"stopped at {entry['name']} after {checked} projects; the index is saved: {failure}"
                ) from failure
            checked += 1
            reached = entry["serial"]
            if row is not None:
                candidates += 1
                with_skills += bool(row["skill_count"])
    finally:
        if checked:
            data.write_index(directory, index)

    return checked, candidates, with_skills, reached


def run(path, parsed):
    """Work down the index in the data directory at `path` and print a one-line summary."""
    shared.require_directory(path)
    checked, candidates, with_skills, reached = walkdown(
        path, shared.get, parsed.limit, os.environ.get("GITHUB_TOKEN")
    )
    print(
        f"chore: walkdown {checked} projects, {candidates} candidates, {with_skills} with skills, down to {reached}"
    )
