"""Tests for backfill, from fixture responses into a real index and CSV."""

import urllib.error

import pytest
from test_harvest import NOW, fake_pypi, pypi_doc, skill

from yavapy_harvester import cli_backfill, data, errors

OLD = "2025-06-01T12:00:00Z"


def stub(name, serial, **cells):
    """Return an index row holding `name` and `serial`, with `cells` on top."""
    return (
        {column: None for column in data.COLUMNS}
        | {"name": name, "serial": serial}
        | cells
    )


def candidate(name, serial):
    """Return an index row for a candidate already looked at."""
    return stub(name, serial, version="1.0", checked_at="2026-10-29T00:00:00+00:00")


def indexed(directory, *rows):
    """Write `rows` as the index."""
    data.write_index(directory, {row["name"]: row for row in rows})


def stored(directory):
    """Return the index rows."""
    return data.read_rows(directory, data.INDEX)


def counting(projects):
    """Return a `get` serving `projects`, and the project lookups it served, failing on the index."""
    good = fake_pypi(100, projects)
    calls = []

    def get(url, headers=None):
        """Note each PyPI lookup, then serve it."""
        assert url != "https://pypi.org/simple/"
        if url.startswith("https://pypi.org/pypi/"):
            calls.append(url.split("/")[4])
        return good(url, headers)

    return get, calls


def web(name):
    """Return a fixture project that is not a candidate."""
    return pypi_doc(name, console=False), None


def test_starts_below_the_lowest_candidate_and_works_down(tmp_path):
    """Rows above the lowest candidate are left to the other commands."""
    indexed(
        tmp_path,
        stub("top", 90),
        candidate("high", 80),
        candidate("low", 60),
        stub("b", 50),
        stub("a", 40),
    )
    get, calls = counting(
        {"top": (90, *web("top")), "b": (50, *web("b")), "a": (40, *web("a"))}
    )
    assert cli_backfill.backfill(tmp_path, get, now=NOW) == (2, 0, 0, 40)
    assert calls == ["b", "a"]


def test_no_candidate_starts_at_the_top(tmp_path):
    """An index of stubs alone is worked from its newest row."""
    indexed(tmp_path, stub("b", 50), stub("a", 40))
    get, calls = counting({"b": (50, *web("b")), "a": (40, *web("a"))})
    cli_backfill.backfill(tmp_path, get, limit=1, now=NOW)
    assert calls == ["b"]


def test_row_already_looked_at_is_passed_and_not_counted(tmp_path):
    """The limit counts lookups only."""
    indexed(
        tmp_path,
        candidate("low", 60),
        stub("seen", 50, checked_at="2026-10-29T00:00:00+00:00"),
        stub("a", 40),
    )
    get, calls = counting({"a": (40, *web("a"))})
    assert cli_backfill.backfill(tmp_path, get, limit=1, now=NOW) == (1, 0, 0, 40)
    assert calls == ["a"]


def test_removed_row_is_passed_with_no_call(tmp_path):
    """Serial 0 sits at the end, and stays as it is."""
    indexed(tmp_path, stub("a", 40), stub("gone", 0))
    get, calls = counting({"a": (40, *web("a")), "gone": (30, *skill("gone"))})
    cli_backfill.backfill(tmp_path, get, now=NOW)
    assert calls == ["a"]
    assert stored(tmp_path)["gone"] == stub("gone", 0)


def test_candidate_lands_whole_in_both_files(tmp_path):
    """The index row and the CSV row are the same full row."""
    indexed(tmp_path, stub("tool", 40))
    get, _ = counting({"tool": (40, *skill("tool"))})
    assert cli_backfill.backfill(tmp_path, get, now=NOW) == (1, 1, 1, 40)
    row = stored(tmp_path)["tool"]
    assert row["version"] == "1.0"
    assert row["skill_count"] == 1
    assert data.read_rows(tmp_path)["tool"] == row


def test_non_candidate_is_stamped_in_the_index_only(tmp_path):
    """It gets checked_at and released_at, and no CSV row."""
    indexed(tmp_path, stub("web", 40))
    get, _ = counting({"web": (40, *web("web"))})
    cli_backfill.backfill(tmp_path, get, now=NOW)
    assert stored(tmp_path)["web"] == stub(
        "web",
        40,
        checked_at="2026-10-30T00:00:00+00:00",
        released_at="2026-10-01T12:00:00+00:00",
    )
    assert data.read_rows(tmp_path) == {}


def test_missing_project_gets_checked_at_alone(tmp_path):
    """A 404 is stamped, so it is not looked at again."""
    indexed(tmp_path, stub("lost", 40))
    get, _ = counting({})
    assert cli_backfill.backfill(tmp_path, get, now=NOW) == (1, 0, 0, 40)
    assert stored(tmp_path)["lost"] == stub(
        "lost", 40, checked_at="2026-10-30T00:00:00+00:00"
    )


def test_csv_row_no_longer_a_candidate_drops_out(tmp_path):
    """As in the other commands, a rechecked row that fails the filter leaves the CSV."""
    indexed(tmp_path, stub("was", 40))
    data.write_rows(tmp_path, {"was": candidate("was", 30)})
    get, _ = counting({"was": (40, *web("was"))})
    cli_backfill.backfill(tmp_path, get, now=NOW)
    assert data.read_rows(tmp_path) == {}


def test_row_keeps_the_index_serial(tmp_path):
    """PyPI's newer serial is sync's to find."""
    indexed(tmp_path, stub("tool", 40))
    get, _ = counting({"tool": (40, *skill("tool"))})
    cli_backfill.backfill(tmp_path, get, now=NOW)
    assert stored(tmp_path)["tool"]["serial"] == 40


def ladder(directory, kinds):
    """Index one stub per letter of `kinds`, newest first: o for an old release, n for new, x for missing.

    Returns a `get` serving them and the lookups it served.
    """
    names = [f"p{place:02}" for place in range(len(kinds))]
    indexed(directory, *(stub(name, 100 - place) for place, name in enumerate(names)))
    docs = {
        "o": lambda name: (pypi_doc(name, console=False, uploaded=OLD), None),
        "n": web,
    }
    return counting(
        {
            name: (0, *docs[kind](name))
            for name, kind in zip(names, kinds)
            if kind != "x"
        }
    )


def test_one_old_release_among_new_ones_does_not_stop_the_run(tmp_path):
    """A serial can move with no release, so one old date is not the line."""
    get, _calls = ladder(tmp_path, "nonn")
    assert cli_backfill.backfill(tmp_path, get, now=NOW)[0] == 4


def test_ten_old_releases_in_a_row_stop_the_run(tmp_path):
    """The tenth is stamped, and nothing below it is looked up."""
    get, _calls = ladder(tmp_path, "n" + "o" * cli_backfill.EXPIRED_RUN + "nn")
    assert (
        cli_backfill.backfill(tmp_path, get, now=NOW)[0] == 1 + cli_backfill.EXPIRED_RUN
    )
    assert stored(tmp_path)["p10"]["checked_at"] == "2026-10-30T00:00:00+00:00"
    assert stored(tmp_path)["p11"]["checked_at"] is None


def test_a_new_release_resets_the_count(tmp_path):
    """Nine old, one new, nine old: no ten in a row."""
    run = cli_backfill.EXPIRED_RUN - 1
    get, _calls = ladder(tmp_path, "o" * run + "n" + "o" * run)
    assert cli_backfill.backfill(tmp_path, get, now=NOW)[0] == 2 * run + 1


def test_a_look_with_no_release_leaves_the_count(tmp_path):
    """A 404 in the middle of the stretch neither adds nor resets."""
    half = cli_backfill.EXPIRED_RUN // 2
    get, calls = ladder(
        tmp_path, "o" * half + "x" + "o" * (cli_backfill.EXPIRED_RUN - half) + "n"
    )
    assert (
        cli_backfill.backfill(tmp_path, get, now=NOW)[0] == cli_backfill.EXPIRED_RUN + 1
    )
    assert "p11" not in calls


def test_a_look_with_no_release_does_not_stop_the_run(tmp_path):
    """A 404 has no release date, so the run goes on."""
    indexed(tmp_path, stub("lost", 50), stub("a", 40))
    get, calls = counting({"a": (40, *web("a"))})
    cli_backfill.backfill(tmp_path, get, now=NOW)
    assert calls == ["lost", "a"]


def test_limit_caps_the_lookups(tmp_path):
    """Three rows, two looked at."""
    indexed(tmp_path, stub("c", 50), stub("b", 40), stub("a", 30))
    get, _calls = counting({name: (40, *web(name)) for name in "abc"})
    assert cli_backfill.backfill(tmp_path, get, limit=2, now=NOW) == (2, 0, 0, 40)
    assert stored(tmp_path)["a"]["checked_at"] is None


def test_failed_lookup_saves_the_index_then_raises(tmp_path):
    """The rows looked at before the failure keep their stamps."""
    indexed(tmp_path, stub("c", 50), stub("b", 40))
    good, _ = counting({"c": (50, *web("c")), "b": (40, *web("b"))})

    def get(url, headers=None):
        """Fail on project b, serve everything else."""
        if url.endswith("/b/json"):
            raise urllib.error.URLError("rate limited")
        return good(url, headers)

    with pytest.raises(
        errors.RuntimeFailure,
        match=r"stopped at b after 1 projects; the index is saved",
    ):
        cli_backfill.backfill(tmp_path, get, now=NOW)
    assert stored(tmp_path)["c"]["checked_at"] == "2026-10-30T00:00:00+00:00"
    assert stored(tmp_path)["b"]["checked_at"] is None


def test_nothing_to_look_at_makes_no_call_and_no_write(tmp_path):
    """The line ends on the start's serial, and the index is left alone."""
    indexed(tmp_path, candidate("low", 60))
    before = (tmp_path / data.INDEX).read_bytes()
    get, calls = counting({})
    assert cli_backfill.backfill(tmp_path, get, now=NOW) == (0, 0, 0, 60)
    assert calls == []
    assert (tmp_path / data.INDEX).read_bytes() == before


def test_missing_index_checks_nothing(tmp_path):
    """No index, no work, and nothing written."""
    get, _calls = counting({})
    assert cli_backfill.backfill(tmp_path, get, now=NOW) == (0, 0, 0, 0)
    assert list(tmp_path.iterdir()) == []
