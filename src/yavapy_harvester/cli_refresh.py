"""
        YavaPy harvester -- Refresh

https://github.com/yavapy/yavapy-harvester

Look again at the projects with skills whose new release is waiting, and record
each one in a CSV in DIR.

A project is due when its row in the CSV has a skill count of at least 1 and
its row in index.csv has an empty checked_at. sync empties checked_at when a
project's serial moves, so run sync first. The run takes the due rows newest
first and stops at --limit. A row with serial 0 means removed, and the run
passes it with no call and no count. A name with no row in index.csv is passed
too. Every row it looks at is stamped in index.csv: a candidate with its whole
row, any other with checked_at and released_at. It keeps no mark, since a
stamped row is no longer due.

A candidate has the Environment :: Console classifier and a release in the
last 365 days. Its row records the version, the summary, the classifiers,
the release date, when it was checked, and its repository on GitHub, GitLab,
Codeberg, or Bitbucket. Only a GitHub repository is checked, at the tag of
the released version, v{version} and then {version}, for how many SKILL.md
files it holds and the path of one. No matching tag, or a repository GitHub
refuses, leaves it unchecked. A project that is no longer a candidate drops out.

A GitHub repository also gives its topics and licence, as they are now. PyPI
gives the keywords.

GITHUB_TOKEN, when set, authenticates the GitHub calls. Without it, GitHub
allows 60 an hour.

The one line printed reports the projects checked, the candidates among them,
the candidates with a skill, and the due rows left. It is worded to serve as
the data commit's title.
"""

import os
import urllib.error
from datetime import UTC, datetime

from yavapy_harvester import data, errors, harvest, shared

HELP = "look again at projects with skills whose new release is waiting"
USAGE = "yavapy-harvester refresh DIR [--limit N]"
SLOTS = ("DIR",)


def refresh(directory, get, limit=shared.DEFAULT_LIMIT, token=None, now=None):
    """Look at up to `limit` due rows of projects with skills and record them.

    A row is due when the CSV gives its project a skill count of at least 1 and
    its index row has no `checked_at`. A removed row is passed, with no lookup and
    no count. The index is written once, at the end, or when a lookup fails.
    Returns (checked, candidates, with skills, due rows left).
    """
    now = now or datetime.now(UTC)
    index = data.read_rows(directory, data.INDEX)
    rows = data.read_rows(directory)
    skilled = {name for name, row in rows.items() if row["skill_count"]}
    due = sorted(
        (
            entry
            for name, entry in index.items()
            if name in skilled and entry["serial"] != 0 and not entry["checked_at"]
        ),
        key=lambda entry: (-entry["serial"], entry["name"]),
    )

    checked = candidates = with_skills = 0
    try:
        for entry in due[:limit]:
            try:
                _, row = harvest.visit(directory, rows, index, entry, get, token, now)
            except (urllib.error.URLError, TimeoutError) as failure:
                raise errors.RuntimeFailure(
                    f"stopped at {entry['name']} after {checked} projects; the index is saved: {failure}"
                ) from failure
            checked += 1
            if row is not None:
                candidates += 1
                with_skills += bool(row["skill_count"])
    finally:
        if checked:
            data.write_index(directory, index)

    return checked, candidates, with_skills, len(due) - checked


def run(path, parsed):
    """Refresh the data directory at `path` and print a one-line summary."""
    shared.require_directory(path)
    checked, candidates, with_skills, left = refresh(
        path, shared.get, parsed.limit, os.environ.get("GITHUB_TOKEN")
    )
    print(
        f"chore: refresh {checked} projects, {candidates} candidates, {with_skills} with skills, {left} left"
    )
