# Changelog

## [Unreleased]

## [0.1.4] - 2026-12-23

### Fixed

- A GitHub error about one repository, such as an empty one, leaves the project
  unchecked instead of stopping the run. A stopped run's error line carries GitHub's
  message.
- The documents link the data at github.com/yavapy/yavapy-data, not the archived copy
  on github.com/east-van-ai.

## [0.1.3] - 2026-12-15

### Added

- GitHub Actions CI runs pytest and ruff on Python 3.14 and 3.15.
- The package metadata declares the MIT licence and Python 3.14 and 3.15.

### Changed

- The repository lives at github.com/yavapy/yavapy-harvester, not
  github.com/east-van-ai, and the user agent and README name it there.

### Fixed

- A connection dropped mid-request stops a run with the usual one-line error, not a
  traceback.

## [0.1.2] - 2026-11-15

- `refresh DIR` looks again at projects with skills whose `checked_at` was emptied by
  `sync`, newest first, and prints how many are left.

## [0.1.1] - 2026-11-07

- `sync` writes `index.csv`, one row per PyPI project above serial 32,000,000. It is
  the only command that reads PyPI's index.
- `walkdown`, `catchup`, and `backfill` work from `index.csv` and stamp every row
  they look at, there and in `projects.csv`. `walkdown` and `catchup` no longer read
  PyPI's index, so `sync` runs first.
- `walkdown` goes down from the top of `index.csv` and stops at the first row already
  looked at. `catchup` climbs it from its mark and jumps rows already looked at.
- `backfill DIR` works down from the lowest candidate in `index.csv` and stops after
  10 expired releases in a row. FILE and the backfill list are gone.
- `update` stamps its look in `index.csv` too, keeps the serial the index holds, and
  reports a project older than the index as `too old`.
- A separate job, `python -m yavapy_harvester.fold DIR`, carries the rows of
  `projects.csv` into `index.csv`.
- The default `--limit` is 50, down from 200.

## [0.1.0] - 2026-11-05

First release.

- Four commands write the CSV: `walkdown` from PyPI's newest change down, `catchup`
  up from its mark, `backfill` through a list of names, and `update` for one project.
- The CSV holds one row per console project, with or without a skill.
- Skills are counted at the release tag, `v{version}` or `{version}`.
