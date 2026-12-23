"""
        YavaPy harvester -- Catchup

https://github.com/yavapy/yavapy-harvester

Climb index.csv in DIR from the catchup mark, and record each candidate in a
CSV in DIR, whether or not its repository holds a SKILL.md.

The run looks at the rows of index.csv above the mark in DIR's marks.json, oldest
first. It reads no PyPI index, so run sync first. A row already looked at is
jumped, with no call and no count toward --limit, and so is a row with serial 0,
which means removed. Every row it looks at is stamped in index.csv: a candidate
with its whole row, any other with checked_at and released_at. The mark moves
past each row, and is saved with index.csv when the run ends or stops, so the
next run picks up there. The first run sets the mark to the top of index.csv and
looks at nothing. Each run looks at most --limit projects.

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
the candidates with a skill, and where the catchup mark stands. It is worded to
serve as the data commit's title.
"""

import os
import urllib.error
from datetime import UTC, datetime

from yavapy_harvester import data, errors, harvest, shared

HELP = "climb from the catchup mark, oldest first"
USAGE = "yavapy-harvester catchup DIR [--limit N]"
SLOTS = ("DIR",)


def catchup(directory, get, limit=shared.DEFAULT_LIMIT, token=None, now=None):
    """Look at up to `limit` rows above the catchup mark and record the candidates.

    A row already looked at, or removed, is jumped, with no lookup and no count.
    A run that reaches the top moves the mark to the index's top serial. The
    index and the mark are written together, at the end, or when a lookup fails.
    Returns (checked, candidates, with skills, mark serial).
    """
    now = now or datetime.now(UTC)
    index = data.read_rows(directory, data.INDEX)
    rows = data.read_rows(directory)
    order = sorted(index.values(), key=lambda row: (row["serial"], row["name"]))
    top = order[-1]["serial"] if order else 0
    marks = data.read_marks(directory)
    if not marks:
        if order:
            data.write_marks(directory, {"catchup": top})
        return 0, 0, 0, top

    mark = start = marks["catchup"]
    checked = candidates = with_skills = 0
    try:
        for entry in order:
            if entry["serial"] <= mark:
                continue
            if entry["checked_at"] or entry["serial"] == 0:
                mark = entry["serial"]
                continue
            if checked >= limit:
                break
            try:
                _, row = harvest.visit(directory, rows, index, entry, get, token, now)
            except (urllib.error.URLError, TimeoutError) as failure:
                raise errors.RuntimeFailure(
                    f"stopped at {entry['name']} after {checked} projects; "
                    f"the index and the catchup mark are saved at {mark}: {failure}"
                ) from failure
            checked += 1
            mark = entry["serial"]
            if row is not None:
                candidates += 1
                with_skills += bool(row["skill_count"])
        else:
            mark = max(mark, top)
    finally:
        if checked:
            data.write_index(directory, index)
        if mark != start:
            data.write_marks(directory, {"catchup": mark})

    return checked, candidates, with_skills, mark


def run(path, parsed):
    """Climb from the catchup mark into the data directory at `path` and print a one-line summary."""
    shared.require_directory(path)
    checked, candidates, with_skills, serial = catchup(
        path, shared.get, parsed.limit, os.environ.get("GITHUB_TOKEN")
    )
    print(
        f"chore: catchup {checked} projects, {candidates} candidates, {with_skills} with skills, mark {serial}"
    )
