"""
        YavaPy harvester -- Update

https://github.com/yavapy/yavapy-harvester

Check one project again, and record it in a CSV in DIR, whether or not its
repository holds a SKILL.md.

NAME is checked whatever its row's serial, so a project with no new release can
be read again. A name in index.csv keeps the serial index.csv holds, and any
other takes the one PyPI's JSON API reports. A row with serial 0 in
either file means removed, and it is refused with no call. A project that is no
longer a candidate drops out.

The look is stamped in index.csv too: a candidate with its whole row, any other
with checked_at and released_at. A name with no row in index.csv gets one,
unless its serial is older than the oldest row there. One newer than the top is
added.

A candidate has the Environment :: Console classifier and a release in the
last 365 days. Its row records the version, the summary, the classifiers,
the release date, when it was checked, and its repository on GitHub, GitLab,
Codeberg, or Bitbucket. Only a GitHub repository is checked, at the tag of
the released version, v{version} and then {version}, for how many SKILL.md
files it holds and the path of one. No matching tag, another host, or a
repository GitHub refuses leaves it unchecked.

A GitHub repository also gives its topics and licence, as they are now. PyPI
gives the keywords.

GITHUB_TOKEN, when set, authenticates the GitHub calls. Without it, GitHub
allows 60 an hour.

The one line printed reports the version and the skill files found, that the
project is not a candidate, or that it is too old for index.csv. It is worded to
serve as the data commit's title.
"""

import os
import urllib.error
from datetime import UTC, datetime

from yavapy_harvester import data, errors, harvest, pypi, shared

HELP = "check one project again, whatever its serial"
USAGE = "yavapy-harvester update DIR NAME"
SLOTS = ("DIR", "NAME")


def update(directory, name, get, token=None, now=None):
    """Check `name` and record it in both files, returning (row, too old).

    The row is None when the project is not a candidate. A name in the index keeps
    the index's serial, since the JSON API's can lag far behind it. Too old is True
    when a name with no index row has a serial older than the index's oldest row,
    and the index was left alone. A removed row is refused with no lookup. A
    failed lookup is a readiness error, since nothing has been written.
    """
    now = now or datetime.now(UTC)
    rows = data.read_rows(directory)
    index = data.read_rows(directory, data.INDEX)
    key = pypi.normalize(name)
    if harvest.removed(rows, name) or harvest.removed(index, name):
        raise errors.ReadinessError(f"{key} was removed: its row has serial 0")
    entry = index.get(key)
    try:
        released, serial, row = harvest.look(
            get, name, entry["serial"] if entry else None, token, now
        )
    except (urllib.error.URLError, TimeoutError) as failure:
        raise errors.ReadinessError(f"could not check {name}: {failure}") from failure
    harvest.record(directory, rows, row, name)

    oldest = min(
        (other["serial"] for other in index.values() if other["serial"] > 0),
        default=None,
    )
    if entry is None and serial is not None and oldest is not None and serial < oldest:
        return row, True
    if row is not None:
        index[key] = row
    elif serial is not None:
        entry = entry or {column: None for column in data.COLUMNS} | {
            "name": key,
            "serial": serial,
        }
        entry["checked_at"] = now.isoformat(timespec="seconds")
        if released is not None:
            entry["released_at"] = released.isoformat(timespec="seconds")
        index[key] = entry
    elif entry is not None:
        entry["checked_at"] = now.isoformat(timespec="seconds")
    else:
        return row, False
    data.write_index(directory, index)
    return row, False


def run(path, name, parsed):
    """Check one project into the data directory at `path` and print a one-line summary."""
    shared.require_directory(path)
    row, too_old = update(path, name, shared.get, os.environ.get("GITHUB_TOKEN"))
    if too_old:
        print(f"chore: update {pypi.normalize(name)}, too old")
    elif row is None:
        print(f"chore: update {pypi.normalize(name)}, not a candidate")
    else:
        print(
            f"chore: update {row['name']} to {row['version']}, {row['skill_count'] or 0} with skills"
        )
