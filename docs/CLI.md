# YavaPy harvester command line

```text
yavapy-harvester sync DIR
yavapy-harvester walkdown DIR [--limit N]
yavapy-harvester catchup DIR [--limit N]
yavapy-harvester backfill DIR [--limit N]
yavapy-harvester refresh DIR [--limit N]
yavapy-harvester update DIR NAME
yavapy-harvester version
```

Paths come right after the command word, then options in any order. No option
abbreviates.

## Bare words

- `yavapy-harvester` alone prints the banner and the full help.
- `yavapy-harvester sync`, `walkdown`, `catchup`, `backfill`, `refresh`, and
  `update` alone print the command's own page.
- `yavapy-harvester version` and `yavapy-harvester --version` print
  `yavapy-harvester` and the installed version on one line.

Each exits 0.

## sync

Brings `index.csv` in DIR in step with PyPI's index, with one call and no lookups.

- A project above serial 32,000,000 with no row gets one, holding its name and
  serial alone. One at or under it gets none.
- A row whose serial moved takes the new one, and its `checked_at` is emptied. Its
  other cells stay.
- A row with serial 0 stays as it is, and so does a name missing from the index.
- It never reads `projects.csv`. A missing `index.csv` reads as empty.

It writes only `index.csv`, and takes no `--limit`. It prints the new rows, the moved
ones, and PyPI's current serial.

## walkdown

Works down `index.csv` from the top, newest first, and reads no PyPI index. Run
`sync` first, or the top of `index.csv` holds nothing new.

- It looks at the rows with an empty `checked_at`, and stops at the limit or at
  the first row already looked at. It keeps no mark, so a run straight after
  another looks at nothing.
- A row with serial 0 means removed, and the run passes it with no call and no
  count toward the limit.
- It stamps rows as `backfill` does, and the row keeps the serial `index.csv`
  holds.

## catchup

Climbs `index.csv` from the catchup mark, oldest first, and reads no PyPI index.
Run `sync` first.

- It looks at the rows above the mark with an empty `checked_at`. A row already
  looked at, or with serial 0, is jumped, with no call and no count toward the
  limit, and the mark passes it.
- It stamps rows as `backfill` does, and the row keeps the serial `index.csv`
  holds.
- A run that reaches the top moves the mark to the top of `index.csv`.
- `index.csv` and `marks.json` are written together, once, at the end of the run.
- A `marks.json` that is missing, empty, or `{}` means a first run, which sets the
  mark to the top of `index.csv` and looks at nothing. With no rows in
  `index.csv`, it writes no mark.

## backfill

Works down `index.csv` from the row below its lowest candidate, newest first, and
reads no PyPI index. With no candidate in `index.csv`, it starts at the top.

- It looks at the rows with an empty `checked_at`. A row already looked at, or one
  with serial 0, is passed with no call and no count toward the limit.
- Every row it looks at is stamped in `index.csv`: a candidate with its whole row,
  any other with `checked_at` and `released_at`.
- The row keeps the serial `index.csv` holds.
- The run stops after 10 projects in a row whose latest release is older than 365
  days. A project inside the window resets the count, and one with no release
  leaves it.
- `index.csv` is written once, at the end of the run.

## refresh

Looks again at the projects with skills whose new release is waiting, newest
first, and reads no PyPI index. Run `sync` first, since it is what empties
`checked_at` when a serial moves.

- A row is due when its `projects.csv` row has a skill count of at least 1 and
  its `index.csv` row has an empty `checked_at`. Every other row is passed with
  no call and no count toward the limit, and a stamped row does not stop the run.
- A row with serial 0 is passed, and so is a name with no row in `index.csv`.
- It stamps rows as `backfill` does, and the row keeps the serial `index.csv`
  holds. It keeps no mark.
- `index.csv` is written once, at the end of the run.

## update

Checks NAME whatever its row's serial. A name in `index.csv` keeps the serial
`index.csv` holds, and any other takes the one PyPI's JSON API reports.

- A row with serial 0 in either file means removed, and is refused with no call.
- A project that is no longer a candidate loses its row in `projects.csv`.
- The look is stamped in `index.csv` as in `backfill`. A name with no row there
  gets one, unless its serial is older than the oldest row, and then the line
  says `too old`. One newer than the top is added.
- A failed lookup writes nothing.

It takes no `--limit`.

## All commands

Each but `sync` records every candidate in `projects.csv` in DIR, whether or not
its repository holds a `SKILL.md`. DIR must exist. A missing CSV reads as empty.

`--limit N` checks at most N projects, on all but `sync` and `update`. The default
is 50.

`GITHUB_TOKEN`, when set, authenticates the GitHub calls. Without it, GitHub
allows 60 an hour.

Each prints one line: the projects checked, the candidates among them, the
candidates with a skill, and where the run got to, or for `refresh` how many due
rows are left. `update` prints the version and
the skill files found, that the project is not a candidate, or that it is too
old, and `sync` its new and moved rows. The line is worded to serve as the data
commit's title, and a failed run prints nothing, so git aborts:

```text
chore: sync 1204 new, 87 moved, top 43317471
chore: walkdown 40 projects, 1 candidates, 0 with skills, down to 43085133
chore: catchup 5 projects, 0 candidates, 0 with skills, mark 43027309
chore: backfill 5 projects, 1 candidates, 1 with skills, down to 42987415
chore: refresh 3 projects, 3 candidates, 3 with skills, 126 left
chore: update abx-dl to 1.13.317, 1 with skills
chore: update some-project, not a candidate
chore: update old-project, too old
```

## Files

The CSV has one row per candidate, sorted by name. Its columns are listed in
the data repository's README, at <https://github.com/yavapy/yavapy-data>.

`index.csv` has one row per project above the floor, sorted by serial, newest
first, with the CSV's columns.

`marks.json` holds the `catchup` serial.

## Exit codes

| Code | Means |
| --- | --- |
| 0 | success, and documentation |
| 1 | yavapy-harvester's own error, listed below |
| 2 | an unknown command, an unknown option, or a bad value |

Code 1 covers a bad command line, a missing directory, a removed row given to
`update`, and a run that could not reach PyPI or GitHub. A GitHub error about one
repository does not stop a run: the project is left unchecked.

A grammar error prints the command's usage line. A run that stops partway
names where it stopped. Its `index.csv`, and `catchup`'s mark, are saved, so the
next run picks up there.

## Use of AI

Both the use of AI and its disclosure are deliberate. Code and documentation in
this project are written in collaboration with Artificial Intelligence (AI). The
division of labour: the AI explores, challenges assumptions and edge cases, and
drafts; the human initiates, drafts the designs, explores alongside the AI,
reviews every change, and decides what gets committed.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
