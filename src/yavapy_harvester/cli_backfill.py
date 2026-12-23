"""
        YavaPy harvester -- Backfill

https://github.com/yavapy/yavapy-harvester

Work down index.csv in DIR from its lowest candidate, and record each candidate
in a CSV in DIR, whether or not its repository holds a SKILL.md.

The run starts below the lowest row in index.csv with a version, or at the top
when there is none, and looks at the rows with an empty checked_at, newest
first. A row already looked at is passed, with no call and no count toward
--limit, and so is a row with serial 0, which means removed. Every row it looks
at is stamped in index.csv: a candidate with its whole row, any other with
checked_at and released_at. The run stops at --limit, or after 10 projects in a
row whose latest release is older than 365 days, since every row below has
expired. One old release among new ones does not stop it: a serial can move
with no release.
It keeps no mark, so a stopped run picks up where it left off.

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
the candidates with a skill, and the lowest serial reached. It is worded to
serve as the data commit's title.
"""

import os
import urllib.error
from datetime import UTC, datetime

from yavapy_harvester import data, errors, harvest, pypi, shared

HELP = "work down the index from its lowest candidate, newest first"
USAGE = "yavapy-harvester backfill DIR [--limit N]"
SLOTS = ("DIR",)
EXPIRED_RUN = 10


def backfill(directory, get, limit=shared.DEFAULT_LIMIT, token=None, now=None):
    """Look at up to `limit` rows below the index's lowest candidate and record the candidates.

    The run stops after `EXPIRED_RUN` looks in a row whose latest release is older
    than the window. A look inside the window resets the count, and one with no
    release leaves it. The index is written once, at the end, or when a lookup
    fails. Returns (checked, candidates, with skills, lowest serial reached).
    """
    now = now or datetime.now(UTC)
    index = data.read_rows(directory, data.INDEX)
    rows = data.read_rows(directory)
    order = sorted(index.values(), key=lambda row: (-row["serial"], row["name"]))
    found = [
        place for place, row in enumerate(order) if row["version"] and row["serial"] > 0
    ]
    start = found[-1] + 1 if found else 0
    reached = (
        order[start - 1]["serial"] if start else order[0]["serial"] if order else 0
    )

    checked = candidates = with_skills = expired = 0
    try:
        for entry in order[start:]:
            if entry["checked_at"] or entry["serial"] == 0:
                continue
            if checked >= limit:
                break
            try:
                released, row = harvest.visit(
                    directory, rows, index, entry, get, token, now
                )
            except (urllib.error.URLError, TimeoutError) as failure:
                raise errors.RuntimeFailure(
                    f"stopped at {entry['name']} after {checked} projects; the index is saved: {failure}"
                ) from failure
            checked += 1
            reached = entry["serial"]
            if row is not None:
                candidates += 1
                with_skills += bool(row["skill_count"])
            if released is not None:
                expired = expired + 1 if now - released > pypi.WINDOW else 0
            if expired >= EXPIRED_RUN:
                break
    finally:
        if checked:
            data.write_index(directory, index)

    return checked, candidates, with_skills, reached


def run(path, parsed):
    """Work down the index in the data directory at `path` and print a one-line summary."""
    shared.require_directory(path)
    checked, candidates, with_skills, reached = backfill(
        path, shared.get, parsed.limit, os.environ.get("GITHUB_TOKEN")
    )
    print(
        f"chore: backfill {checked} projects, {candidates} candidates, {with_skills} with skills, down to {reached}"
    )
