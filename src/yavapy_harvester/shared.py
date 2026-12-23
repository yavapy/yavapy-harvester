"""Helpers shared across commands."""

import gzip
import http.client
import json
import urllib.error
import urllib.request
from pathlib import Path

from yavapy_harvester.errors import ReadinessError

USER_AGENT = "yavapy-harvester (+https://github.com/yavapy/yavapy-harvester)"
TIMEOUT = 60
DEFAULT_LIMIT = 50


def get(url, headers=None):
    """Return the body of a GET request to `url`, or None when it answers 404.

    The request asks for gzip, and a gzipped answer comes back unpacked. Every
    other HTTP or network failure raises URLError or TimeoutError, a dropped
    connection included, so the caller decides whether the run goes on. An
    HTTPError carries the server's JSON `message`, when there is one.
    """
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept-Encoding": "gzip",
            **(headers or {}),
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
            body = response.read()
            return (
                gzip.decompress(body)
                if response.headers.get("Content-Encoding") == "gzip"
                else body
            )
    except urllib.error.HTTPError as failure:
        if failure.code == 404:
            return None
        message = server_message(failure)
        if message:
            failure.msg = f"{failure.msg}: {message}"
        raise
    except (http.client.HTTPException, ConnectionError) as failure:
        raise urllib.error.URLError(failure) from failure


def server_message(failure):
    """Return the `message` of an HTTP error's JSON body, or None when it has none."""
    try:
        body = failure.read()
        if failure.headers.get("Content-Encoding") == "gzip":
            body = gzip.decompress(body)
        message = json.loads(body).get("message")
    except OSError, ValueError, AttributeError:
        return None
    return message if isinstance(message, str) else None


def require_directory(path):
    """Refuse a data directory that does not exist."""
    if not Path(path).is_dir():
        raise ReadinessError(f"no directory at {path}")
