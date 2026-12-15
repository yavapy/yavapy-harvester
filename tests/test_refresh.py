"""Tests for refresh, from fixture responses into a real index and CSV."""

import urllib.error

import pytest
from test_backfill import candidate, counting, indexed, stored, stub, web
from test_harvest import NOW, pypi_doc, skill, tree

from yavapy_harvester import cli_refresh, data, errors

STAMP = "2026-10-30T00:00:00+00:00"
EARLIER = "2026-10-29T00:00:00+00:00"


def skilled(name, serial, count=1):
    """Return a CSV row for a candidate with `count` skills, looked at before."""
    return candidate(name, serial) | {"skill_count": count, "skill_path": "SKILL.md"}


def kept(directory, *rows):
    """Write `rows` as the CSV."""
    data.write_rows(directory, {row["name"]: row for row in rows})


def test_due_skilled_row_is_looked_at_and_lands_whole(tmp_path):
    """A moved serial on a project with skills brings its new release into both files."""
    indexed(tmp_path, stub("tool", 90))
    kept(tmp_path, skilled("tool", 80))
    get, calls = counting({"tool": (90, *skill("tool"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (1, 1, 1, 0)
    assert calls == ["tool"]
    row = stored(tmp_path)["tool"]
    assert (row["serial"], row["checked_at"], row["skill_count"]) == (90, STAMP, 1)
    assert data.read_rows(tmp_path)["tool"] == row


def test_stamped_skilled_row_is_passed(tmp_path):
    """A row already looked at is not due, so no call goes out."""
    indexed(tmp_path, stub("tool", 90, checked_at=EARLIER))
    kept(tmp_path, skilled("tool", 90))
    get, calls = counting({"tool": (90, *skill("tool"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert calls == []


@pytest.mark.parametrize("count", [None, 0])
def test_due_row_with_no_skill_is_passed(tmp_path, count):
    """An unchecked or skill-free candidate waits for the other commands."""
    indexed(tmp_path, stub("tool", 90))
    kept(tmp_path, skilled("tool", 80, count=count))
    get, calls = counting({"tool": (90, *skill("tool"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert calls == []


def test_due_row_with_no_csv_row_is_passed(tmp_path):
    """A project never found as a candidate is not refresh's work."""
    indexed(tmp_path, stub("new", 90))
    get, calls = counting({"new": (90, *skill("new"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert calls == []


def test_skilled_name_with_no_index_row_is_passed(tmp_path):
    """Refresh works from the index, so a name it does not hold gets no call."""
    indexed(tmp_path, stub("other", 70, checked_at=EARLIER))
    kept(tmp_path, skilled("old", 10))
    get, calls = counting({"old": (10, *skill("old"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert calls == []


def test_removed_row_is_passed_with_no_call_and_no_count(tmp_path):
    """A serial 0 index row is left alone, whatever the CSV says."""
    indexed(tmp_path, stub("gone", 0))
    kept(tmp_path, skilled("gone", 80))
    get, calls = counting({"gone": (90, *skill("gone"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert calls == []
    assert stored(tmp_path)["gone"] == stub("gone", 0)


def test_newest_first_and_the_limit_leaves_the_rest(tmp_path):
    """Three due rows, two looked at from the top, one left."""
    indexed(tmp_path, stub("a", 70), stub("c", 90), stub("b", 80))
    kept(tmp_path, skilled("a", 60), skilled("b", 60), skilled("c", 60))
    get, calls = counting({name: (0, *skill(name)) for name in "abc"})
    assert cli_refresh.refresh(tmp_path, get, limit=2, now=NOW) == (2, 2, 2, 1)
    assert calls == ["c", "b"]
    assert stored(tmp_path)["a"]["checked_at"] is None


def test_rows_not_due_are_jumped_not_stopped_at(tmp_path):
    """Unlike walkdown, a stamped row in the middle does not end the run."""
    indexed(tmp_path, stub("c", 90), stub("b", 80, checked_at=EARLIER), stub("a", 70))
    kept(tmp_path, skilled("a", 60), skilled("c", 60))
    get, calls = counting({name: (0, *skill(name)) for name in "ac"})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (2, 2, 2, 0)
    assert calls == ["c", "a"]


def test_no_longer_a_candidate_drops_out_and_is_stamped(tmp_path):
    """A skilled project that fails the filter leaves the CSV and keeps an index stamp."""
    indexed(tmp_path, stub("was", 90))
    kept(tmp_path, skilled("was", 80))
    get, _ = counting({"was": (90, *web("was"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (1, 0, 0, 0)
    assert data.read_rows(tmp_path) == {}
    assert stored(tmp_path)["was"]["checked_at"] == STAMP


def test_new_tag_with_no_skill_keeps_the_row_at_zero(tmp_path):
    """A release whose tag holds no SKILL.md is a candidate with a count of 0."""
    indexed(tmp_path, stub("tool", 90))
    kept(tmp_path, skilled("tool", 80))
    get, _ = counting({"tool": (90, pypi_doc("tool"), tree("README.md"))})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (1, 1, 0, 0)
    assert data.read_rows(tmp_path)["tool"]["skill_count"] == 0


def test_failed_lookup_saves_the_index_then_raises(tmp_path):
    """The rows looked at before the failure keep their stamps."""
    indexed(tmp_path, stub("c", 90), stub("b", 80))
    kept(tmp_path, skilled("b", 60), skilled("c", 60))
    good, _ = counting({"c": (90, *skill("c")), "b": (80, *skill("b"))})

    def get(url, headers=None):
        """Fail on project b, serve everything else."""
        if url.endswith("/b/json"):
            raise urllib.error.URLError("rate limited")
        return good(url, headers)

    with pytest.raises(
        errors.RuntimeFailure,
        match=r"stopped at b after 1 projects; the index is saved",
    ):
        cli_refresh.refresh(tmp_path, get, now=NOW)
    assert stored(tmp_path)["c"]["checked_at"] == STAMP
    assert stored(tmp_path)["b"]["checked_at"] is None


def test_marks_are_untouched(tmp_path):
    """Refresh writes no mark and leaves catchup's alone."""
    indexed(tmp_path, stub("tool", 90))
    kept(tmp_path, skilled("tool", 80))
    data.write_marks(tmp_path, {"catchup": 40})
    get, _ = counting({"tool": (90, *skill("tool"))})
    cli_refresh.refresh(tmp_path, get, now=NOW)
    assert data.read_marks(tmp_path) == {"catchup": 40}


def test_nothing_due_makes_no_call_and_no_write(tmp_path):
    """With no due row, both files keep their bytes."""
    indexed(tmp_path, stub("tool", 90, checked_at=EARLIER))
    kept(tmp_path, skilled("tool", 90))
    before = {path.name: path.read_bytes() for path in tmp_path.iterdir()}
    get, calls = counting({})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert calls == []
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == before


def test_missing_files_check_nothing(tmp_path):
    """No index and no CSV, no work, and nothing written."""
    get, _calls = counting({})
    assert cli_refresh.refresh(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert list(tmp_path.iterdir()) == []
