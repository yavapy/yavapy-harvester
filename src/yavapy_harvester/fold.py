"""Fold the rows of projects.csv into index.csv, as a job run after the harvest.

The harvest commands write projects.csv, and index.csv knows nothing of their
rows until this job carries them across. It lasts until the commands write
index.csv themselves. Run it as `python -m yavapy_harvester.fold DIR`.
"""

import sys

from yavapy_harvester import data, errors, shared

USAGE = "python -m yavapy_harvester.fold DIR"


def replaces(current, row):
    """Return whether the CSV's `row` should replace `current`, the index row or None.

    A removed index row stays. A removed CSV row wins. Otherwise the CSV row wins
    when it was looked at later and the index holds no newer serial, so a row
    `sync` moved keeps its emptied `checked_at`.
    """
    if current is None:
        return True
    if current["serial"] == 0:
        return False
    if row["serial"] == 0:
        return True
    return current["serial"] <= row["serial"] and (row["checked_at"] or "") > (
        current["checked_at"] or ""
    )


def fold(directory):
    """Fold the CSV in `directory` into its index, and return how many rows came across."""
    shared.require_directory(directory)
    index = data.read_rows(directory, data.INDEX)
    folded = 0
    for name, row in data.read_rows(directory).items():
        if replaces(index.get(name), row):
            index[name] = row
            folded += 1
    if folded:
        data.write_index(directory, index)
    return folded


def main(argv=None):
    """Fold the data directory named in `argv`, print a one-line summary, return an exit code."""
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(f"Usage: {USAGE}", file=sys.stderr)
        return 1
    try:
        folded = fold(argv[0])
    except errors.ReadinessError as failure:
        print(f"fold: {failure}", file=sys.stderr)
        return 1
    print(f"chore: fold {folded} rows into the index")
    return 0


if __name__ == "__main__":
    sys.exit(main())
