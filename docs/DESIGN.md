# YavaPy harvester design

## The question

YavaPy answers one question: which published Python command-line projects have
an Agent Skill in their source repository? It is an existence index. It is not
a marketplace, a review service, or a benchmark.

General skill directories start from GitHub, or from what people submit. Both
populations are huge. PyPI gives a bounded one, with named projects and
declared source links, and it stays small next to GitHub.

Every PyPI project began as a public statement of intent. Many names are
empty lots, registered and never built on. A release in the last twelve months
shows the intent was carried through and is still alive. That is a signal of
seriousness that needs no judgement of quality.

## Scope

- **PyPI only.** Other registries, npm included, are a possible later
  population, not a design input.
- **Console projects.** The `Environment :: Console` classifier marks the
  candidates. It is an imperfect signal for a command-line tool, and it is good
  enough. A command-line tool is the natural home for a skill, because an agent
  can run what the skill describes.
- **Released in the last twelve months.** Older projects stay out.
- **Useful, not complete.** A project whose repository URL is missing or odd
  is simply not found.

## Inclusion

Existence is the admission test. A `SKILL.md` in the declared source
repository qualifies, whatever its quality. A quality gate would need an answer
to "good for which model, which runtime, which task?", and none of those
answers is stable. Leaving quality out keeps the index reproducible, neutral,
and cheap to run.

A listing is a statement of fact, never an endorsement. The site says so.

YavaPy links to a skill and never republishes it. The repository is the source
of truth and keeps its own licence. The directory stores the metadata needed
to search and to link, nothing more.

## Data model

One table, one row per candidate. The columns are listed in the data
repository's README, at <https://github.com/yavapy/yavapy-data>. That
README is the reference for the format, for the harvester, the search page,
and anyone else who reads the file. What follows is the reasoning behind it.

The classifiers are the map for widening the search. The ones that projects
with a skill carry say where to look past the console filter.

Misses stay in the table. The table is then a census of candidates as well as
a directory: how many there are, which host each lives on, and how many carry
a skill.

A skill has no record of its own. A skill shared across a monorepo shows as
two rows with the same repository. The count says when a repository holds
more than one `SKILL.md`, and the repository shows the rest. The skill's
frontmatter is not read. Messy files would break the parse, and the PyPI
summary already says what the tool does.

An empty skill count means unchecked, not zero. Only GitHub is checked. A
repository on GitLab, Codeberg, or Bitbucket is still recorded, so the table
shows whether another host would be worth adding.

A stale row is normal for an index. A row says a file was found, not that it
is still there. The check date says when.

## Storage

The table is a CSV, sorted by name, in its own public repository. Each
harvest's diff reads line by line, so the data's history is readable. Anyone
can use the file as is. The harvester writes it, and the search page reads it.
This repository holds no data.

Beside it, `index.csv` lists every project above a floor, sorted by serial,
newest first, with the same columns. It is the harvest's working list: a row
with an empty `checked_at` is waiting for a look. Every command writes both
files, so a look is never lost, candidate or not.

The catchup mark sits beside the CSV in a small JSON file. It cannot come from
the stamps in `index.csv`: a row stamped by `update` sits above rows nobody has
looked at, and would read as progress that never happened.

## Harvest

The source is PyPI itself. Its JSON Simple index lists every project with a
serial, a counter PyPI raises on each change. Serials only rise, so one number
marks how far a harvest has read.

The index does not say which projects are console. Only a project's own JSON
does, so each project costs one lookup, and most lookups find no candidate.

The three directions are three command words, so the command line always names
the one it runs. A flag would leave one of them an unnamed default.

PyPI changes faster than a capped run reads, and newer finds matter more. So
`walkdown` starts at the top of `index.csv` and goes down, newest first. It keeps no
mark, because the index is its stop sign: a row with a `checked_at` means a run
has been here. Every look is stamped, so a project that is not a candidate stops
the run as well as one that is. When a serial moves, `sync` empties the row's
`checked_at`, so the project is checked again. `sync` is the only reader of PyPI's
index, so walkdown runs after it.

`catchup` climbs `index.csv` from its one mark, oldest first, and jumps a row
already looked at. The mark is saved with the index once a run, since a 12 MB
rewrite per project would cost more than a stopped run repeating its lookups.

`walkdown` leaves holes. When more changes than a run's limit arrive between
runs, it never reaches what lies under them, and a stamped row in the middle
stops it early. Useful, not complete, allows that. `catchup` climbs through that
ground from below. Every look is stamped, so it never repeats what `walkdown`
covered. It has no ceiling.

A backfill run works down `index.csv`, which holds every project above a floor.
Everything above its lowest candidate is ground `walkdown` and `catchup` cover, so
the run starts there and goes down, newest first, because newer finds matter more.
The rows with an empty `checked_at` are the work, and every row looked at is
stamped, so backfill keeps no mark and no list.

A serial doubles as a rough date. Serial 32007461, a release of the project Xul,
dates to October 25, 2025. So a project below that floor has not released since,
and the index alone rules it out. The same holds as time moves on: a release
bumps the serial, so the line where releases expire rises every day. But a serial
can also move with no release, so one old release proves nothing. A backfill run
stops after ten in a row, a stretch that stray serials do not make.

`refresh` puts the projects with skills at the front of the line. They are the
rows the search page lists, so their new releases matter most. A moved serial on
one of them otherwise waits for `catchup` to climb that far, which can take
weeks. A row is due when `projects.csv` gives it a skill and `index.csv` has no
`checked_at` for it. The two files are read together, because `sync` empties
the stamp in `index.csv` alone. A refreshed row is stamped like any other, so it
can stop `walkdown` early, the same as any stamped row in the middle.

`update` rechecks one name on demand. The other commands skip a row already
looked at, so a project with no new release is otherwise never read again. It takes
a name, not a list, because a shell loop already makes a list, and one name needs
no cap.

A removed project keeps its row, emptied to its name and serial 0. Deleting the
row would not hold, because the project's next release would bring it back. A real
serial is never that low, so the row cannot be mistaken for a checked one. Every
command leaves it alone with no lookup, and `update` refuses it. A separate list of
removed names was the alternative, and it is one more file for every reader to
know about.

A change is what triggers a recheck. A project with no new release has
nothing new to say about its repository, at least not through PyPI. The next
release brings it back for a fresh look.

A candidate's repository is the first code-host URL among its declared
project URLs. One call to GitHub's tree API lists every path, so a `SKILL.md`
in any folder counts. The shortest path is the one recorded, so a skill at
the root wins.

The tree is read at the release tag, not at the default branch. A row then
describes what the release shipped, and a skill added later waits for the
next release, as every other change does. The tag is `v{version}` or the bare
version. Tag names are not standard, so a project tagged any other way, or
not at all, stays unchecked. Falling back to the default branch would mix the
release with whatever came after it.

A repository GitHub refuses stays unchecked too. An error about one
repository, such as a 409 for an empty one or a 403 for one closed to the
token, leaves the project its row with empty skill cells, and the run goes on.
A project that stopped the run would stop the next one at the same place. A
bad token, a rate limit, or a server error still stops the run, since it
would refuse every project after it.

Topics and the licence describe the repository when it was checked, not the
release, because GitHub has no topics at a tag. One call answers both. The
licence is GitHub's SPDX id, since PyPI's licence fields are free text. Keywords
are PyPI's own string, left as published.

Every run is capped at a few hundred projects. GitHub allows more, but a
steady run near its ceiling looks like abuse. The backfill can be slow,
because older finds matter less.

Each run's result is committed to the data repository, so the data has
history and needs no database server.

## Refusals

YavaPy does not generate, rewrite, or summarize skills. It does not test
whether a skill works, judge its writing, rate model compatibility, rank by
popularity, certify security, or install anything. Each of these is a separate
product with its own costs. Another tool can build any of them on top of the
data.

## Alternatives left out

- **Starting from GitHub code search for `SKILL.md`.** It caps at 1,000
  results. PyPI bounds the population instead.
- **BigQuery's PyPI dataset.** One query would bound a year of candidates, but
  it needs a Google account and a key.
- **Every name in the CSV, with empty cells.** A row means a candidate, and most
  names are not one.
- **Marks for `walkdown`, closing a gap from both ends.** It leaves no holes, for
  two more numbers and a meeting point to get right.
- **PyPI's XML-RPC changelog.** PyPI plans to deprecate it.
- **PyPI's RSS feeds.** The newest 100 items cover about eleven minutes, with
  no classifiers.
- **Separate project and skill records.** One row per project carries all the
  site shows.
- **A SQLite file in git.** Git sees a binary blob, so the history does not
  read.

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
