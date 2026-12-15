# YavaPy harvester

![CI](https://github.com/yavapy/yavapy-harvester/actions/workflows/ci.yaml/badge.svg)

The harvest behind YavaPy, Yet Another Virtual Aggregator for PyPI. It finds
the Agent Skills that live beside published Python command-line tools, and
records them in a CSV file, beside an index of every recent PyPI project.

Some PyPI projects keep a `SKILL.md` in their source repository. It teaches an
agent how to drive the tool: which command, when, and why. An agent could use
it today, but nobody thinks to look there. The harvester looks.

## What gets recorded

A PyPI project is a candidate when it carries the `Environment :: Console`
classifier and published a release in the last twelve months. Every candidate
gets a row, with or without a skill. So the file is a census of candidates as
well as a directory of skills.

The harvester reads the repository at the release's tag, so a row describes
what the release shipped. It points to a skill. It never copies, rewrites, or
summarizes one.

## Running it

The harvester is not on PyPI. It runs with [uv](https://docs.astral.sh/uv/) from
a checkout of this repository, beside a checkout of the data repository:

```bash
git clone https://github.com/yavapy/yavapy-harvester ~/yavapy-harvester
```

```bash
git clone https://github.com/east-van-ai/yavapy-data ~/yavapy-data
```

From `~/yavapy-harvester`:

```bash
uv run yavapy-harvester sync ~/yavapy-data
uv run yavapy-harvester walkdown ~/yavapy-data --limit 50
uv run yavapy-harvester catchup ~/yavapy-data --limit 50
uv run yavapy-harvester backfill ~/yavapy-data --limit 50
uv run yavapy-harvester refresh ~/yavapy-data --limit 50
uv run yavapy-harvester update ~/yavapy-data some-project
```

The first path is the data checkout. A run rewrites its CSV files in place.
Commit the result to keep the history. Each command prints one line,
written to be the commit's title:

```bash
git commit -am "$(uv run --project ~/yavapy-harvester yavapy-harvester walkdown . --limit 50)"
```

`sync` brings the index in step with PyPI, with no lookups. It runs first,
since the others work from the index.

`walkdown` looks at what is newest. It starts at PyPI's latest change and goes
down, stopping at the first project it has already recorded.

`catchup` climbs from where it last stopped, oldest first, and moves its mark in
`marks.json`. A project already recorded is jumped.

`backfill` works down the past. It starts below the oldest project recorded and
goes down, newest first, marking each project it looks at. It stops where
releases are too old to count.

`refresh` keeps the projects with skills current. When one of them publishes a
new release, it is looked at again ahead of everything else waiting.

`update` checks one project again, by name, even with no new release.

Every run is capped, so it goes gently on PyPI and GitHub. Without a
`GITHUB_TOKEN`, GitHub allows 60 calls an hour, which runs out fast.
`GITHUB_TOKEN=$(gh auth token)` covers a run.

## More documentation

- [CLI](docs/CLI.md): the command line, word by word
- [Design](docs/DESIGN.md): the boundary, the decisions, and the reasons
- [Changelog](CHANGELOG.md): project history and releases

## Use of AI

Code and documentation are written in collaboration with remote and local AI; design
decisions, code review, semantic and auditory review, and final judgement stay human.

---

**East Van AI** · AI for the rest of us! · Vancouver, BC, Canada

[github.com/east-van-ai](https://github.com/east-van-ai) · <east-van-ai@proton.me>

Copyright (c) 2026 Go Nakamaru
