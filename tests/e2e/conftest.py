"""Fakes for the two network boundaries (Spotify API and yt-dlp).

Everything else - the CLI, config handling, fuzzy matching, thread pool, filesystem
and real ID3 tagging via mutagen - runs for real.
"""

from __future__ import annotations

import os
from unittest.mock import MagicMock

import pytest
from yt_dlp.utils import DownloadError

import zhuk.downloader


def spotify_item(title: str, artist: str, album: str = "Album") -> dict:
    return {"item": {"name": title, "artists": [{"name": artist}], "album": {"name": album}}}


class FakeSpotify:
    """Minimal stand-in for ``spotipy.Spotify`` serving one playlist and tracks."""

    def __init__(self, playlist_name="My Mix", pages=(), tracks=None):
        self.playlist_name = playlist_name
        self.pages = [list(p) for p in pages]
        self.tracks = tracks or {}

    def playlist(self, url, fields=None):
        return {"name": self.playlist_name}

    def playlist_tracks(self, url):
        return self._page(0)

    def next(self, results):
        return self._page(results["page"] + 1)

    def _page(self, index):
        has_next = index + 1 < len(self.pages)
        return {"items": self.pages[index], "page": index, "next": "more" if has_next else None}

    def track(self, url):
        return self.tracks[url]


class FakeYoutubeDL:
    """Replacement for ``yt_dlp.YoutubeDL`` that "downloads" a tiny MP3 file."""

    queries: list[str] = []
    failing: set[str] = set()

    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def extract_info(self, query, download=True):
        type(self).queries.append(query)
        if query in type(self).failing:
            raise DownloadError("video unavailable")
        info = {"title": f"yt {query}", "ext": "webm"}
        path = os.path.splitext(self.prepare_filename(info))[0] + ".mp3"
        with open(path, "wb") as handle:
            handle.write(b"\xff\xfb\x90\x00" * 64)
        return {"entries": [info]}

    def prepare_filename(self, info):
        return self.opts["outtmpl"] % {"title": info["title"], "ext": info["ext"]}


@pytest.fixture
def env(tmp_path, monkeypatch):
    """Isolated cwd, config dir and environment."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    for name in ("SPOTIPY_CLIENT_ID", "SPOTIPY_REDIRECT_URI"):
        monkeypatch.delenv(name, raising=False)
    return tmp_path


@pytest.fixture
def youtube(monkeypatch):
    FakeYoutubeDL.queries = []
    FakeYoutubeDL.failing = set()
    monkeypatch.setattr(zhuk.downloader.yt_dlp, "YoutubeDL", FakeYoutubeDL)
    return FakeYoutubeDL


@pytest.fixture
def spotify(monkeypatch):
    """Install a FakeSpotify; returns (fake, build_client mock)."""

    def install(fake: FakeSpotify) -> MagicMock:
        build_client = MagicMock(return_value=fake)
        monkeypatch.setattr("zhuk.spotify.build_client", build_client)
        return build_client

    return install
