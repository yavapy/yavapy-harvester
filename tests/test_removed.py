"""Tests for hand-typed rows with serial 0 in the CSV."""

from test_harvest import NOW, fake_pypi, skill

from yavapy_harvester import cli_update, data

HEADER = ",".join(data.COLUMNS)


def removed(directory, *names):
    """Write a CSV holding `names` as short, hand-typed rows with serial 0."""
    lines = [HEADER, *(f"{name},0" for name in names)]
    (directory / data.PROJECTS).write_text("\n".join(lines) + "\n")


def test_a_short_row_comes_back_full_width_after_a_write(tmp_path):
    """Writing another row puts the commas back on a hand-typed one."""
    removed(tmp_path, "gone")
    get = fake_pypi(120, {"below": (110, *skill("below"))})
    cli_update.update(tmp_path, "below", get, now=NOW)
    lines = (tmp_path / data.PROJECTS).read_text().splitlines()
    assert "gone,0" + "," * (len(data.COLUMNS) - 2) in lines
