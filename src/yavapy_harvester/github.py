"""Read a GitHub repository: its topics and licence, and the SKILL.md files at a given ref."""

import json
import urllib.error
from urllib.parse import quote

RUN_WIDE = {401, 429}


def api_headers(token):
    """Return the headers for a GitHub API call, authenticated when there is a token."""
    headers = {"Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def refused(failure):
    """Return whether an HTTP error is about the one repository asked for, not the run.

    A 4xx is, except a bad token (401) and a rate limit: a 429, or an answer
    with `x-ratelimit-remaining: 0`, a `retry-after` header, or "rate limit"
    in its message. A 403 can be either kind.
    """
    headers = failure.headers or {}
    limited = (
        headers.get("x-ratelimit-remaining") == "0"
        or headers.get("retry-after") is not None
        or "rate limit" in str(failure.msg).lower()
    )
    return 400 <= failure.code < 500 and failure.code not in RUN_WIDE and not limited


def fetch(get, url, token):
    """Return the body of a GitHub API call, or None when it is missing or refused."""
    try:
        return get(url, api_headers(token))
    except urllib.error.HTTPError as failure:
        if refused(failure):
            return None
        raise


def topics_and_license(get, repo_url, token=None):
    """Return a repository's topics, sorted and joined, and its licence's SPDX id.

    One API call answers both, describing the repository now. A missing or
    refused repository, no topics, or no licence gives None in that place.
    """
    owner_repo = repo_url.removeprefix("https://github.com/")
    body = fetch(get, f"https://api.github.com/repos/{owner_repo}", token)
    if body is None:
        return None, None
    repo = json.loads(body)
    return "; ".join(sorted(repo.get("topics") or [])) or None, (
        repo.get("license") or {}
    ).get("spdx_id")


def skill_paths(get, repo_url, ref, token=None):
    """Return the path of every SKILL.md in a repository's tree at `ref`.

    One API call reads the whole tree. A missing or refused repository, a
    missing ref, or a truncated tree gives None, meaning the tree could not be
    checked.
    """
    owner_repo = repo_url.removeprefix("https://github.com/")
    tree_ish = quote(ref, safe="")
    body = fetch(
        get,
        f"https://api.github.com/repos/{owner_repo}/git/trees/{tree_ish}?recursive=1",
        token,
    )
    if body is None:
        return None
    tree = json.loads(body)
    if tree.get("truncated"):
        return None
    return [
        entry["path"]
        for entry in tree["tree"]
        if entry["type"] == "blob"
        and (entry["path"] == "SKILL.md" or entry["path"].endswith("/SKILL.md"))
    ]
