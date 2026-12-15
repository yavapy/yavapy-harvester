"""Tests for one project's check, from fixture responses, and the fixtures the other tests share."""

import json
from datetime import UTC, datetime

from yavapy_harvester import data, harvest

NOW = datetime(2026, 10, 30, tzinfo=UTC)


def pypi_doc(
    name,
    console=True,
    uploaded="2026-10-01T12:00:00Z",
    repo="https://github.com/o/{name}",
):
    """Return a JSON API document for a fixture project."""
    classifiers = (
        ["Environment :: Console"] if console else ["Environment :: Web Environment"]
    )
    info = {
        "name": name,
        "version": "1.0",
        "summary": f"{name} does things",
        "classifiers": classifiers,
        "project_urls": {"Source": repo.format(name=name)},
        "home_page": None,
    }
    return json.dumps(
        {"info": info, "last_serial": 55, "urls": [{"upload_time_iso_8601": uploaded}]}
    ).encode()


def tree(*paths):
    """Return a GitHub tree response holding `paths` as blobs."""
    return json.dumps(
        {"truncated": False, "tree": [{"path": p, "type": "blob"} for p in paths]}
    ).encode()


def fake_pypi(serial, projects, tag="v1.0"):
    """Return a `get` serving the index for `projects`, a {name: (serial, json, tree)} map.

    Each tree sits at `tag`. Any other URL, and any None body, is a 404.
    """
    index = {
        "meta": {"_last-serial": serial},
        "projects": [
            {"name": name, "_last-serial": s} for name, (s, _, _) in projects.items()
        ],
    }
    bodies = {"https://pypi.org/simple/": json.dumps(index).encode()}
    for name, (_, doc, paths) in projects.items():
        bodies[f"https://pypi.org/pypi/{name}/json"] = doc
        bodies[f"https://api.github.com/repos/o/{name}/git/trees/{tag}?recursive=1"] = (
            paths
        )

    def get(url, headers=None):
        """Serve a fixture body."""
        return bodies.get(url)

    return get


def skill(name, *paths):
    """Return a candidate whose GitHub tree holds `paths`, SKILL.md at the root by default."""
    return pypi_doc(name), tree("README.md", *(paths or ("SKILL.md",)))


def rows(directory):
    """Return the stored rows."""
    return data.read_rows(directory)


def check(projects, name, tag="v1.0"):
    """Return `name`'s row from `check()` against fixture `projects`, at its fixture serial."""
    return harvest.check(
        fake_pypi(110, projects, tag=tag), name, projects[name][0], None, NOW
    )


def test_row_holds_every_column():
    """A candidate's row carries its release, its repository, and its skills."""
    assert check({"t": (105, *skill("t", "skills/b/SKILL.md", "SKILL.md"))}, "t") == {
        "name": "t",
        "serial": 105,
        "version": "1.0",
        "summary": "t does things",
        "classifiers": "Environment :: Console",
        "released_at": "2026-10-01T12:00:00+00:00",
        "checked_at": "2026-10-30T00:00:00+00:00",
        "repo_url": "https://github.com/o/t",
        "tag": "v1.0",
        "skill_count": 2,
        "skill_path": "SKILL.md",
        "topics": None,
        "license": None,
        "keywords": "",
    }


def test_bare_version_tag_is_tried_second():
    """A repository tagged `1.0` instead of `v1.0` is still checked."""
    row = check({"t": (105, *skill("t"))}, "t", tag="1.0")
    assert (row["tag"], row["skill_count"]) == ("1.0", 1)


def test_no_matching_tag_leaves_the_row_unchecked():
    """Without a release tag there is no fallback to HEAD."""
    row = check({"t": (105, *skill("t"))}, "t", tag="release-1.0")
    assert (row["tag"], row["skill_count"], row["skill_path"]) == (None, None, None)


def test_misses_are_kept_and_non_candidates_are_not():
    """Candidates without a skill get a row; old, non-console, or missing projects do not."""
    projects = {
        "plain": (101, pypi_doc("plain"), tree("README.md")),
        "nohost": (102, pypi_doc("nohost", repo="https://example.com/{name}"), None),
        "gitlab": (103, pypi_doc("gitlab", repo="https://gitlab.com/o/{name}"), None),
        "deadrepo": (104, pypi_doc("deadrepo"), None),
        "web": (105, pypi_doc("web", console=False), None),
        "stale": (106, pypi_doc("stale", uploaded="2025-01-01T00:00:00Z"), None),
        "gone": (107, None, None),
    }
    found = {name: check(projects, name) for name in projects}
    assert {
        name: (row["repo_url"], row["skill_count"])
        for name, row in found.items()
        if row
    } == {
        "plain": ("https://github.com/o/plain", 0),
        "nohost": (None, None),
        "gitlab": ("https://gitlab.com/o/gitlab", None),
        "deadrepo": ("https://github.com/o/deadrepo", None),
    }
