"""The files: one row per candidate in the CSV, the index, and the mark in marks.json."""

import csv
import json
import os
from pathlib import Path

COLUMNS = (
    "name",
    "serial",
    "version",
    "summary",
    "classifiers",
    "released_at",
    "checked_at",
    "repo_url",
    "tag",
    "skill_count",
    "skill_path",
    "topics",
    "license",
    "keywords",
)
INTEGERS = {"serial", "skill_count"}
PROJECTS = "projects.csv"
INDEX = "index.csv"
MARKS = "marks.json"


def parse(row):
    """Return a CSV row as a dict, with empty or missing cells as None and counts as integers."""
    return {
        key: None if value in ("", None) else int(value) if key in INTEGERS else value
        for key, value in row.items()
    }


def read_rows(directory, filename=PROJECTS):
    """Return the rows of the CSV `filename` keyed by name, or {} when it is missing."""
    path = Path(directory) / filename
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as file:
        return {row["name"]: parse(row) for row in csv.DictReader(file)}


def write_csv(path, rows):
    """Write `rows`, a list of row dicts in order, to `path`, replacing the file in one step."""
    partial = path.with_suffix(".csv.partial")
    with partial.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(
                {key: "" if value is None else value for key, value in row.items()}
            )
    os.replace(partial, path)


def write_rows(directory, rows):
    """Write `rows`, a {name: row} map, to the CSV, sorted by name."""
    write_csv(Path(directory) / PROJECTS, [rows[name] for name in sorted(rows)])


def write_index(directory, rows):
    """Write `rows`, a {name: row} map, to the index, newest serial first, then by name."""
    write_csv(
        Path(directory) / INDEX,
        sorted(rows.values(), key=lambda row: (-row["serial"], row["name"])),
    )


def read_marks(directory):
    """Return the marks, or None before the first run.

    A missing file and an empty one both mean the first run. An old `forward`
    key reads as `catchup`, and the next write saves the new key.
    """
    path = Path(directory) / MARKS
    text = path.read_text().strip() if path.exists() else ""
    marks = json.loads(text) if text else None
    if marks and "forward" in marks:
        marks["catchup"] = marks.pop("forward")
    return marks


def write_marks(directory, marks):
    """Write the marks to marks.json."""
    path = Path(directory) / MARKS
    partial = path.with_suffix(".json.partial")
    partial.write_text(json.dumps(marks, indent=2, sort_keys=True) + "\n")
    os.replace(partial, path)
