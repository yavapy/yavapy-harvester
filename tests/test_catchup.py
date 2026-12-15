"""Tests for catchup, from fixture responses into a real index, CSV, and mark."""

import urllib.error

import pytest
from test_backfill import candidate, counting, indexed, stored, stub, web
from test_harvest import NOW, skill

from yavapy_harvester import cli_catchup, data, errors

STAMP = "2026-10-30T00:00:00+00:00"


def marked(directory, serial):
    """Set the catchup mark to `serial`."""
    data.write_marks(directory, {"catchup": serial})


def test_first_run_sets_the_mark_to_the_top_and_looks_at_nothing(tmp_path):
    """No mark means start at the top of the index."""
    indexed(tmp_path, stub("b", 90), stub("a", 70))
    get, calls = counting({})
    assert cli_catchup.catchup(tmp_path, get, now=NOW) == (0, 0, 0, 90)
    assert data.read_marks(tmp_path) == {"catchup": 90}
    assert calls == []


def test_brace_marks_file_is_a_first_run(tmp_path):
    """A marks.json holding `{}` starts the mark at the index's top."""
    indexed(tmp_path, stub("a", 70))
    (tmp_path / data.MARKS).write_text("{}\n")
    assert cli_catchup.catchup(tmp_path, counting({})[0], now=NOW) == (0, 0, 0, 70)
    assert data.read_marks(tmp_path) == {"catchup": 70}


def test_empty_index_writes_no_mark(tmp_path):
    """A mark of 0 would climb the whole index once it fills."""
    assert cli_catchup.catchup(tmp_path, counting({})[0], now=NOW) == (0, 0, 0, 0)
    assert not (tmp_path / data.MARKS).exists()


def test_climbs_from_the_mark_lowest_first(tmp_path):
    """Rows at or under the mark are left alone."""
    indexed(tmp_path, stub("c", 90), stub("b", 80), stub("at", 60), stub("under", 50))
    marked(tmp_path, 60)
    get, calls = counting({name: (0, *web(name)) for name in ("b", "c", "at", "under")})
    assert cli_catchup.catchup(tmp_path, get, now=NOW) == (2, 0, 0, 90)
    assert calls == ["b", "c"]
    assert stored(tmp_path)["under"]["checked_at"] is None


def test_row_already_looked_at_is_jumped_and_the_mark_passes_it(tmp_path):
    """No call and no count, so the one lookup goes to the row above it."""
    indexed(tmp_path, stub("c", 90), candidate("b", 80), stub("a", 70))
    marked(tmp_path, 60)
    get, calls = counting({"a": (70, *web("a")), "c": (90, *web("c"))})
    assert cli_catchup.catchup(tmp_path, get, limit=1, now=NOW) == (1, 0, 0, 80)
    assert cli_catchup.catchup(tmp_path, get, limit=1, now=NOW) == (1, 0, 0, 90)
    assert calls == ["a", "c"]


def test_removed_row_is_never_looked_at(tmp_path):
    """Serial 0 sits under any mark."""
    indexed(tmp_path, stub("a", 70), stub("gone", 0))
    marked(tmp_path, 60)
    get, calls = counting({"a": (70, *web("a")), "gone": (80, *skill("gone"))})
    cli_catchup.catchup(tmp_path, get, now=NOW)
    assert calls == ["a"]
    assert stored(tmp_path)["gone"] == stub("gone", 0)


def test_a_run_that_reaches_the_top_moves_the_mark_there(tmp_path):
    """Jumped rows at the top still carry the mark to the index's top."""
    indexed(tmp_path, candidate("top", 90), stub("a", 70))
    marked(tmp_path, 60)
    get, _ = counting({"a": (70, *web("a"))})
    assert cli_catchup.catchup(tmp_path, get, now=NOW) == (1, 0, 0, 90)
    assert cli_catchup.catchup(tmp_path, get, now=NOW) == (0, 0, 0, 90)


def test_limit_caps_the_lookups_and_the_mark_stops_at_the_last(tmp_path):
    """Three rows, two looked at, and the mark waits under the third."""
    indexed(tmp_path, stub("c", 90), stub("b", 80), stub("a", 70))
    marked(tmp_path, 60)
    get, _calls = counting({name: (0, *web(name)) for name in "abc"})
    assert cli_catchup.catchup(tmp_path, get, limit=2, now=NOW) == (2, 0, 0, 80)
    assert data.read_marks(tmp_path) == {"catchup": 80}
    assert stored(tmp_path)["c"]["checked_at"] is None


def test_candidate_lands_whole_in_both_files(tmp_path):
    """The index row and the CSV row are the same full row, at the index's serial."""
    indexed(tmp_path, stub("tool", 70))
    marked(tmp_path, 60)
    get, _ = counting({"tool": (70, *skill("tool"))})
    assert cli_catchup.catchup(tmp_path, get, now=NOW) == (1, 1, 1, 70)
    row = stored(tmp_path)["tool"]
    assert (row["version"], row["serial"]) == ("1.0", 70)
    assert data.read_rows(tmp_path)["tool"] == row


def test_non_candidate_is_stamped_in_the_index_only(tmp_path):
    """It gets checked_at and released_at, and no CSV row."""
    indexed(tmp_path, stub("web", 70))
    marked(tmp_path, 60)
    get, _ = counting({"web": (70, *web("web"))})
    cli_catchup.catchup(tmp_path, get, now=NOW)
    assert stored(tmp_path)["web"] == stub(
        "web", 70, checked_at=STAMP, released_at="2026-10-01T12:00:00+00:00"
    )
    assert data.read_rows(tmp_path) == {}


def test_failed_lookup_saves_the_index_and_the_mark_then_raises(tmp_path):
    """The next run picks up at the row that failed."""
    indexed(tmp_path, stub("b", 80), stub("a", 70))
    marked(tmp_path, 60)
    good, _ = counting({"a": (70, *web("a")), "b": (80, *web("b"))})

    def get(url, headers=None):
        """Fail on project b, serve everything else."""
        if url.endswith("/b/json"):
            raise urllib.error.URLError("rate limited")
        return good(url, headers)

    with pytest.raises(
        errors.RuntimeFailure, match=r"stopped at b after 1 projects; .* saved at 70"
    ):
        cli_catchup.catchup(tmp_path, get, now=NOW)
    assert stored(tmp_path)["a"]["checked_at"] == STAMP
    assert data.read_marks(tmp_path) == {"catchup": 70}


def test_old_forward_mark_keeps_its_place(tmp_path):
    """An old `forward` key is where catchup starts, and the next write saves `catchup`."""
    indexed(tmp_path, stub("new", 70), stub("old", 50))
    (tmp_path / data.MARKS).write_text('{"forward": 60}\n')
    get, calls = counting({"new": (70, *web("new")), "old": (50, *web("old"))})
    cli_catchup.catchup(tmp_path, get, now=NOW)
    assert calls == ["new"]
    assert data.read_marks(tmp_path) == {"catchup": 70}
