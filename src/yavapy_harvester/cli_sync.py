"""
        YavaPy harvester -- Sync

https://github.com/yavapy/yavapy-harvester

Bring index.csv in DIR in step with PyPI's index, with no lookups.

The run reads PyPI's index once. Every project whose serial is above
32,000,000 gets a row: a new name gets one holding its name and serial alone.
A row whose serial moved takes the new one, and its checked_at is emptied, so
it is due for a look. Its other cells keep the last look. A row with serial 0
means removed, and stays as it is. A name missing from the index keeps its row.

It reads nothing but PyPI's index and index.csv, and writes nothing but
index.csv, sorted by serial, newest first. A missing index.csv reads as empty.

The one line printed reports the new rows, the moved ones, and PyPI's current
serial. It is worded to serve as the data commit's title.
"""

from yavapy_harvester import data, harvest, pypi, shared

HELP = "bring index.csv in step with PyPI's index, with no lookups"
USAGE = "yavapy-harvester sync DIR"
SLOTS = ("DIR",)
FLOOR = 32_000_000


def sync(directory, get):
    """Bring the index in `directory` in step with PyPI's index.

    Returns (new, moved, PyPI's current serial).
    """
    top, projects = harvest.read_index(get)
    rows = data.read_rows(directory, data.INDEX)

    new = moved = 0
    for serial, name in projects:
        if serial <= FLOOR:
            continue
        key = pypi.normalize(name)
        row = rows.get(key)
        if row is None:
            rows[key] = {column: None for column in data.COLUMNS} | {
                "name": key,
                "serial": serial,
            }
            new += 1
        elif 0 < row["serial"] < serial:
            row["serial"] = serial
            row["checked_at"] = None
            moved += 1

    data.write_index(directory, rows)
    return new, moved, top


def run(path, parsed):
    """Sync the index in the data directory at `path` and print a one-line summary."""
    shared.require_directory(path)
    new, moved, top = sync(path, shared.get)
    print(f"chore: sync {new} new, {moved} moved, top {top}")
