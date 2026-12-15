"""Tests for the fold job, from a real projects.csv into a real index.csv."""

from yavapy_harvester import data, fold

EARLY = "2026-10-30T00:00:00+00:00"
LATE = "2026-11-06T00:00:00+00:00"


def row(name, serial, checked_at=EARLY, **cells):
    """Return a row for `name`, with `cells` on top."""
    return (
        {column: None for column in data.COLUMNS}
        | {"name": name, "serial": serial, "checked_at": checked_at}
        | cells
    )


def stored(directory, projects=(), index=()):
    """Write `projects` as the CSV and `index` as the index."""
    data.write_rows(directory, {r["name"]: r for r in projects})
    data.write_index(directory, {r["name"]: r for r in index})


def indexed(directory):
    """Return the index rows."""
    return data.read_rows(directory, data.INDEX)


def test_csv_row_with_no_index_row_is_added(tmp_path):
    """A name the index lacks comes across whole."""
    stored(tmp_path, projects=[row("tool", 10, version="1.0")])
    assert fold.fold(tmp_path) == 1
    assert indexed(tmp_path)["tool"] == row("tool", 10, version="1.0")


def test_later_look_replaces_the_index_row(tmp_path):
    """The CSV row wins when it was checked later."""
    stored(
        tmp_path,
        projects=[row("tool", 10, LATE, version="2.0")],
        index=[row("tool", 10, version="1.0")],
    )
    assert fold.fold(tmp_path) == 1
    assert indexed(tmp_path)["tool"]["version"] == "2.0"


def test_earlier_or_equal_look_does_not(tmp_path):
    """The index keeps a row checked at the same time or later."""
    stored(
        tmp_path,
        projects=[
            row("same", 10, version="old"),
            row("older", 10, EARLY, version="old"),
        ],
        index=[row("same", 10, version="kept"), row("older", 10, LATE, version="kept")],
    )
    assert fold.fold(tmp_path) == 0
    assert {r["version"] for r in indexed(tmp_path).values()} == {"kept"}


def test_unlooked_index_row_with_the_same_serial_is_replaced(tmp_path):
    """A row sync added, then a harvest checked, comes across."""
    stored(
        tmp_path,
        projects=[row("tool", 10, version="1.0")],
        index=[row("tool", 10, None)],
    )
    assert fold.fold(tmp_path) == 1
    assert indexed(tmp_path)["tool"]["checked_at"] == EARLY


def test_row_sync_moved_is_kept(tmp_path):
    """A newer serial with an emptied checked_at is not undone by an older look."""
    stored(
        tmp_path,
        projects=[row("tool", 10, version="1.0")],
        index=[row("tool", 20, None, version="1.0")],
    )
    assert fold.fold(tmp_path) == 0
    assert indexed(tmp_path)["tool"]["serial"] == 20
    assert indexed(tmp_path)["tool"]["checked_at"] is None


def test_removed_csv_row_replaces_the_index_row(tmp_path):
    """A removal made by hand in projects.csv reaches the index."""
    stored(
        tmp_path,
        projects=[row("gone", 0, None)],
        index=[row("gone", 20, LATE, version="1.0")],
    )
    assert fold.fold(tmp_path) == 1
    assert indexed(tmp_path)["gone"]["serial"] == 0


def test_removed_index_row_is_never_replaced(tmp_path):
    """Removed stays removed."""
    stored(
        tmp_path,
        projects=[row("gone", 30, LATE, version="1.0")],
        index=[row("gone", 0, None)],
    )
    assert fold.fold(tmp_path) == 0
    assert indexed(tmp_path)["gone"]["serial"] == 0


def test_name_missing_from_the_csv_keeps_its_index_row(tmp_path):
    """No removal by absence."""
    stored(tmp_path, index=[row("quiet", 10, version="1.0")])
    assert fold.fold(tmp_path) == 0
    assert indexed(tmp_path)["quiet"] == row("quiet", 10, version="1.0")


def test_nothing_folded_leaves_the_index_unwritten(tmp_path):
    """No change, no write."""
    stored(tmp_path, projects=[row("tool", 10)], index=[row("tool", 10)])
    path = tmp_path / data.INDEX
    path.write_text(path.read_text() + "\n")
    before = path.read_bytes()
    fold.fold(tmp_path)
    assert path.read_bytes() == before


def test_csv_and_marks_are_untouched(tmp_path):
    """The job writes the index and nothing else."""
    stored(tmp_path, projects=[row("tool", 10)])
    data.write_marks(tmp_path, {"catchup": 10})
    before = {
        name: (tmp_path / name).read_bytes() for name in (data.PROJECTS, data.MARKS)
    }
    fold.fold(tmp_path)
    assert {
        name: (tmp_path / name).read_bytes() for name in (data.PROJECTS, data.MARKS)
    } == before


def test_missing_csv_folds_nothing(tmp_path):
    """No projects.csv, nothing to carry across."""
    assert fold.fold(tmp_path) == 0
    assert not (tmp_path / data.INDEX).exists()


def test_printed_line(tmp_path, capsys):
    """The one line can serve as a commit title."""
    stored(tmp_path, projects=[row("a", 10), row("b", 11)])
    assert fold.main([str(tmp_path)]) == 0
    assert capsys.readouterr().out == "chore: fold 2 rows into the index\n"


def test_missing_directory(tmp_path, capsys):
    """A missing DIR is exit 1, with the reason on stderr."""
    path = tmp_path / "nowhere"
    assert fold.main([str(path)]) == 1
    assert capsys.readouterr().err == f"fold: no directory at {path}\n"


def test_wrong_argument_count(capsys):
    """DIR alone, or the usage line."""
    assert fold.main([]) == 1
    assert fold.main(["a", "b"]) == 1
    assert capsys.readouterr().err == f"Usage: {fold.USAGE}\n" * 2
