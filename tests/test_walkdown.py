"""Tests for walkdown, from fixture responses into a real index and CSV."""

import urllib.error

import pytest
from test_backfill import candidate, counting, indexed, stored, stub, web
from test_harvest import NOW, skill

from yavapy_harvester import cli_walkdown, data, errors

STAMP = "2026-10-30T00:00:00+00:00"


def test_starts_at_the_top_and_works_down(tmp_path):
    """The newest rows come first."""
    indexed(tmp_path, stub("c", 90), stub("b", 80), stub("a", 70))
    get, calls = counting({name: (0, *web(name)) for name in "abc"})
    assert cli_walkdown.walkdown(tmp_path, get, now=NOW) == (3, 0, 0, 70)
    assert calls == ["c", "b", "a"]


def test_stops_at_the_first_row_already_looked_at(tmp_path):
    """A stamped row is the stop sign, and nothing below it is looked up."""
    indexed(tmp_path, stub("c", 90), candidate("b", 80), stub("a", 70))
    get, calls = counting({"c": (90, *web("c")), "a": (70, *web("a"))})
    assert cli_walkdown.walkdown(tmp_path, get, now=NOW) == (1, 0, 0, 90)
    assert calls == ["c"]
    assert stored(tmp_path)["a"]["checked_at"] is None


def test_a_stamped_non_candidate_stops_the_run_too(tmp_path):
    """Any row looked at counts, not only a candidate."""
    indexed(tmp_path, stub("b", 80, checked_at=STAMP), stub("a", 70))
    get, calls = counting({"a": (70, *web("a"))})
    assert cli_walkdown.walkdown(tmp_path, get, now=NOW) == (0, 0, 0, 80)
    assert calls == []


def test_row_sync_moved_is_looked_at_again(tmp_path):
    """An emptied checked_at on a candidate's row means a fresh look."""
    indexed(tmp_path, stub("tool", 90, version="0.9"), candidate("b", 80))
    get, _calls = counting({"tool": (90, *skill("tool"))})
    assert cli_walkdown.walkdown(tmp_path, get, now=NOW) == (1, 1, 1, 90)
    assert stored(tmp_path)["tool"]["version"] == "1.0"


def test_removed_row_is_passed_with_no_call_and_no_count(tmp_path):
    """With a limit of 1, the one lookup goes to the row under the removed one."""
    indexed(tmp_path, stub("a", 70), stub("gone", 0))
    get, calls = counting({"a": (70, *web("a")), "gone": (90, *skill("gone"))})
    assert cli_walkdown.walkdown(tmp_path, get, limit=1, now=NOW) == (1, 0, 0, 70)
    assert calls == ["a"]
    assert stored(tmp_path)["gone"] == stub("gone", 0)


def test_candidate_lands_whole_in_both_files(tmp_path):
    """The index row and the CSV row are the same full row, at the index's serial."""
    indexed(tmp_path, stub("tool", 90))
    get, _ = counting({"tool": (90, *skill("tool"))})
    cli_walkdown.walkdown(tmp_path, get, now=NOW)
    row = stored(tmp_path)["tool"]
    assert (row["version"], row["serial"], row["skill_count"]) == ("1.0", 90, 1)
    assert data.read_rows(tmp_path)["tool"] == row


def test_non_candidate_is_stamped_in_the_index_only(tmp_path):
    """It gets checked_at and released_at, and no CSV row."""
    indexed(tmp_path, stub("web", 90))
    get, _ = counting({"web": (90, *web("web"))})
    cli_walkdown.walkdown(tmp_path, get, now=NOW)
    assert stored(tmp_path)["web"] == stub(
        "web", 90, checked_at=STAMP, released_at="2026-10-01T12:00:00+00:00"
    )
    assert data.read_rows(tmp_path) == {}


def test_csv_row_no_longer_a_candidate_drops_out(tmp_path):
    """A rechecked project that fails the filter leaves the CSV."""
    indexed(tmp_path, stub("was", 90))
    data.write_rows(tmp_path, {"was": candidate("was", 80)})
    get, _ = counting({"was": (90, *web("was"))})
    cli_walkdown.walkdown(tmp_path, get, now=NOW)
    assert data.read_rows(tmp_path) == {}


def test_limit_caps_the_lookups(tmp_path):
    """Three rows, two looked at, and the third waits."""
    indexed(tmp_path, stub("c", 90), stub("b", 80), stub("a", 70))
    get, _calls = counting({name: (0, *web(name)) for name in "abc"})
    assert cli_walkdown.walkdown(tmp_path, get, limit=2, now=NOW) == (2, 0, 0, 80)
    assert stored(tmp_path)["a"]["checked_at"] is None


def test_rerun_with_no_sync_looks_at_nothing(tmp_path):
    """The top row is stamped, so a second run stops at once."""
    indexed(tmp_path, stub("b", 80), stub("a", 70))
    get, calls = counting({name: (0, *web(name)) for name in "ab"})
    cli_walkdown.walkdown(tmp_path, get, limit=1, now=NOW)
    assert cli_walkdown.walkdown(tmp_path, get, now=NOW) == (0, 0, 0, 80)
    assert calls == ["b"]


def test_failed_lookup_saves_the_index_then_raises(tmp_path):
    """The rows looked at before the failure keep their stamps."""
    indexed(tmp_path, stub("c", 90), stub("b", 80))
    good, _ = counting({"c": (90, *web("c")), "b": (80, *web("b"))})

    def get(url, headers=None):
        """Fail on project b, serve everything else."""
        if url.endswith("/b/json"):
            raise urllib.error.URLError("rate limited")
        return good(url, headers)

    with pytest.raises(
        errors.RuntimeFailure,
        match=r"stopped at b after 1 projects; the index is saved",
    ):
        cli_walkdown.walkdown(tmp_path, get, now=NOW)
    assert stored(tmp_path)["c"]["checked_at"] == STAMP
    assert stored(tmp_path)["b"]["checked_at"] is None


def test_marks_are_untouched(tmp_path):
    """Walkdown writes no mark and leaves catchup's alone."""
    indexed(tmp_path, stub("a", 70))
    data.write_marks(tmp_path, {"catchup": 40})
    get, _ = counting({"a": (70, *web("a"))})
    cli_walkdown.walkdown(tmp_path, get, now=NOW)
    assert data.read_marks(tmp_path) == {"catchup": 40}


def test_missing_index_checks_nothing(tmp_path):
    """No index, no work, and nothing written."""
    get, _calls = counting({})
    assert cli_walkdown.walkdown(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert list(tmp_path.iterdir()) == []
