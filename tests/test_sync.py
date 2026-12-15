"""Tests for the sync command, from a fixture index into a real data directory."""

import json
import urllib.error

import pytest

from yavapy_harvester import cli, cli_sync, data, errors

FLOOR = cli_sync.FLOOR


def index(top, **serials):
    """Return a `get` serving only the index, with `serials` a {name: serial} map."""
    body = json.dumps(
        {
            "meta": {"_last-serial": top},
            "projects": [
                {"name": name, "_last-serial": serial}
                for name, serial in serials.items()
            ],
        }
    ).encode()

    def get(url, headers=None):
        """Serve the index, and fail the test on any other call."""
        if url != "https://pypi.org/simple/":
            pytest.fail(f"unexpected call: {url}")
        return body

    return get


def row(name, serial, **cells):
    """Return a looked-at row for `name`, with `cells` on top."""
    looked = {
        "version": "1.0",
        "checked_at": "2026-10-30T00:00:00+00:00",
        "summary": "does things",
    }
    return (
        {column: None for column in data.COLUMNS}
        | {"name": name, "serial": serial}
        | looked
        | cells
    )


def indexed(directory):
    """Return the index rows."""
    return data.read_rows(directory, data.INDEX)


def seeded(directory, *rows):
    """Write `rows` as the index."""
    data.write_index(directory, {r["name"]: r for r in rows})


def test_new_name_above_the_floor_gets_name_and_serial(tmp_path):
    """A name with no row gets a row holding its name and serial alone."""
    assert cli_sync.sync(tmp_path, index(FLOOR + 9, tool=FLOOR + 5)) == (
        1,
        0,
        FLOOR + 9,
    )
    assert indexed(tmp_path) == {
        "tool": {column: None for column in data.COLUMNS}
        | {"name": "tool", "serial": FLOOR + 5}
    }


def test_names_at_or_under_the_floor_get_no_row(tmp_path):
    """The floor itself is out."""
    cli_sync.sync(tmp_path, index(FLOOR + 9, at=FLOOR, under=FLOOR - 1, over=FLOOR + 1))
    assert set(indexed(tmp_path)) == {"over"}


def test_moved_row_takes_the_serial_and_empties_checked_at(tmp_path):
    """The other cells keep the last look."""
    seeded(tmp_path, row("tool", FLOOR + 1))
    assert cli_sync.sync(tmp_path, index(FLOOR + 9, tool=FLOOR + 5)) == (
        0,
        1,
        FLOOR + 9,
    )
    stored = indexed(tmp_path)["tool"]
    assert stored["serial"] == FLOOR + 5
    assert stored["checked_at"] is None
    assert stored["version"] == "1.0"
    assert stored["summary"] == "does things"


@pytest.mark.parametrize("serial", [FLOOR + 5, FLOOR + 7])
def test_row_holding_the_serial_or_newer_is_untouched(tmp_path, serial):
    """Only an older serial counts as moved."""
    seeded(tmp_path, row("tool", serial))
    assert cli_sync.sync(tmp_path, index(FLOOR + 9, tool=FLOOR + 5)) == (
        0,
        0,
        FLOOR + 9,
    )
    assert indexed(tmp_path)["tool"] == row("tool", serial)


def test_removed_row_stays_removed(tmp_path):
    """A serial 0 row is left alone, however high the index lists the name."""
    seeded(
        tmp_path,
        row("gone", FLOOR + 1),
        {column: None for column in data.COLUMNS} | {"name": "gone", "serial": 0},
    )
    cli_sync.sync(tmp_path, index(FLOOR + 9, gone=FLOOR + 5))
    assert indexed(tmp_path)["gone"]["serial"] == 0


def test_name_spelled_another_way_finds_its_row(tmp_path):
    """The index's spelling is normalized before the lookup."""
    seeded(tmp_path, row("my-tool", FLOOR + 1))
    assert cli_sync.sync(tmp_path, index(FLOOR + 9, My_Tool=FLOOR + 5)) == (
        0,
        1,
        FLOOR + 9,
    )
    assert set(indexed(tmp_path)) == {"my-tool"}


def test_name_missing_from_the_index_keeps_its_row(tmp_path):
    """No removal by absence."""
    seeded(tmp_path, row("quiet", FLOOR + 1))
    cli_sync.sync(tmp_path, index(FLOOR + 9))
    assert indexed(tmp_path)["quiet"] == row("quiet", FLOOR + 1)


def test_sync_ignores_the_csv(tmp_path):
    """An empty index is not seeded from projects.csv; the fold job does that."""
    data.write_rows(tmp_path, {"other": row("other", FLOOR + 2)})
    cli_sync.sync(tmp_path, index(FLOOR + 9, tool=FLOOR + 5))
    assert set(indexed(tmp_path)) == {"tool"}


def test_index_is_sorted_by_serial_newest_first_then_by_name(tmp_path):
    """Removed rows sit at the end."""
    seeded(
        tmp_path,
        {column: None for column in data.COLUMNS} | {"name": "gone", "serial": 0},
    )
    cli_sync.sync(tmp_path, index(FLOOR + 9, b=FLOOR + 5, a=FLOOR + 5, c=FLOOR + 8))
    names = [
        line.split(",")[0]
        for line in (tmp_path / data.INDEX).read_text().splitlines()[1:]
    ]
    assert names == ["c", "a", "b", "gone"]


def test_csv_and_marks_are_untouched(tmp_path):
    """Sync writes the index and nothing else."""
    data.write_rows(tmp_path, {"tool": row("tool", FLOOR + 1)})
    data.write_marks(tmp_path, {"catchup": FLOOR})
    before = {
        name: (tmp_path / name).read_bytes() for name in (data.PROJECTS, data.MARKS)
    }
    cli_sync.sync(tmp_path, index(FLOOR + 9, tool=FLOOR + 5))
    assert {
        name: (tmp_path / name).read_bytes() for name in (data.PROJECTS, data.MARKS)
    } == before


def test_failed_index_read_writes_nothing(tmp_path):
    """An unreadable index is a readiness error, before the first write."""

    def down(url, headers=None):
        """Fail every call."""
        raise urllib.error.URLError("down")

    with pytest.raises(errors.ReadinessError):
        cli_sync.sync(tmp_path, down)
    assert not (tmp_path / data.INDEX).exists()


def test_printed_line(tmp_path, capsys, monkeypatch):
    """The one line is the data commit's title."""
    monkeypatch.setattr(cli_sync.shared, "get", index(FLOOR + 9, tool=FLOOR + 5))
    assert cli.main(["sync", str(tmp_path)]) == cli.EXIT_OK
    assert capsys.readouterr().out == f"chore: sync 1 new, 0 moved, top {FLOOR + 9}\n"


def test_missing_directory(tmp_path, capsys):
    """Running into a missing directory is a readiness error, with no call."""
    path = tmp_path / "nowhere"
    assert cli.main(["sync", str(path)]) == cli.EXIT_ERROR
    assert capsys.readouterr().err == f"yavapy-harvester: no directory at {path}\n"
