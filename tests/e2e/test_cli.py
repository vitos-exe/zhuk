"""End-to-end tests driving the real ``zhuk`` CLI with only the network faked."""

import json

import mutagen.id3
from click.testing import CliRunner

from zhuk.main import cli
from tests.e2e.conftest import FakeSpotify, spotify_item

PLAYLIST_URL = "https://open.spotify.com/playlist/pl123"
TRACK_URL = "https://open.spotify.com/track/abc123"


def mp3s(directory):
    return sorted(p.name for p in directory.glob("*.mp3"))


def test_playlist_download_tags_files_and_skips_on_rerun(env, youtube, spotify):
    # Two pages (pagination), one unavailable entry (null item), one failing download.
    pages = [
        [spotify_item("Song A", "Artist A", "Album A"), {"item": None}],
        [spotify_item("Song B", "Artist B"), spotify_item("Broken", "Nobody")],
    ]
    spotify(FakeSpotify(playlist_name="My Mix", pages=pages))
    youtube.failing = {"Nobody - Broken"}

    first = CliRunner().invoke(cli, ["download", PLAYLIST_URL])

    assert first.exit_code == 0, first.output
    assert "Found 3 track(s) in playlist." in first.output
    assert "Starting download of 3 missing track(s)" in first.output
    assert sorted(youtube.queries) == ["Artist A - Song A", "Artist B - Song B", "Nobody - Broken"]

    # Files land in a directory named after the playlist; the failed track is skipped.
    out = env / "My Mix"
    assert mp3s(out) == ["yt Artist A - Song A.mp3", "yt Artist B - Song B.mp3"]
    tags = mutagen.id3.ID3(out / "yt Artist A - Song A.mp3")
    assert (str(tags["TIT2"]), str(tags["TPE1"]), str(tags["TALB"])) == ("Song A", "Artist A", "Album A")
    assert tags.version == (2, 3, 0)

    # Re-running only retries what is missing: the two good tracks are matched locally.
    youtube.queries.clear()
    youtube.failing = set()
    second = CliRunner().invoke(cli, ["download", PLAYLIST_URL])

    assert second.exit_code == 0, second.output
    assert "Skipping 2 track(s) already in My Mix" in second.output
    assert youtube.queries == ["Nobody - Broken"]
    assert len(mp3s(out)) == 3


def test_single_track_is_deprecated_but_handled_as_one_track_playlist(env, youtube, spotify):
    spotify(FakeSpotify(tracks={TRACK_URL: {
        "name": "Song", "artists": [{"name": "Artist"}], "album": {"name": "Album"},
    }}))

    result = CliRunner().invoke(cli, ["download", TRACK_URL, "--output", "my_dir", "--jobs", "1"])

    assert result.exit_code == 0, result.output
    assert "deprecated" in result.output
    assert "Starting download of 1 missing track(s)" in result.output
    assert mp3s(env / "my_dir") == ["yt Artist - Song.mp3"]

    again = CliRunner().invoke(cli, ["download", TRACK_URL, "-o", "my_dir"])

    assert again.exit_code == 0, again.output
    assert "All tracks already downloaded." in again.output
    assert youtube.queries == ["Artist - Song"]  # not downloaded a second time


def test_track_without_output_uses_default_downloads_dir(env, youtube, spotify):
    spotify(FakeSpotify(tracks={TRACK_URL: {
        "name": "Song", "artists": [{"name": "Artist"}], "album": {"name": "Album"},
    }}))

    result = CliRunner().invoke(cli, ["download", TRACK_URL])

    assert result.exit_code == 0, result.output
    assert mp3s(env / "downloads") == ["yt Artist - Song.mp3"]


def test_credentials_precedence_and_persistence(env, youtube, spotify, monkeypatch):
    build_client = spotify(FakeSpotify(pages=[[spotify_item("Song", "Artist")]]))
    config_file = env / "config" / "zhuk" / "config.json"
    config_file.parent.mkdir(parents=True)
    config_file.write_text(json.dumps({"client_id": "saved-id", "redirect_uri": "saved-uri"}))

    # Saved settings fill the gaps.
    assert CliRunner().invoke(cli, ["download", PLAYLIST_URL]).exit_code == 0
    build_client.assert_called_with("saved-id", "saved-uri")

    # Environment beats saved settings and is not persisted.
    monkeypatch.setenv("SPOTIPY_CLIENT_ID", "env-id")
    assert CliRunner().invoke(cli, ["download", PLAYLIST_URL]).exit_code == 0
    build_client.assert_called_with("env-id", "saved-uri")
    assert json.loads(config_file.read_text())["client_id"] == "saved-id"

    # Command line beats everything and is persisted.
    result = CliRunner().invoke(cli, ["--client-id", "cli-id", "download", PLAYLIST_URL])
    assert result.exit_code == 0
    build_client.assert_called_with("cli-id", "saved-uri")
    assert json.loads(config_file.read_text()) == {"client_id": "cli-id", "redirect_uri": "saved-uri"}


def test_invalid_url_fails_but_still_saves_cli_settings(env, youtube, spotify):
    build_client = spotify(FakeSpotify())

    result = CliRunner().invoke(cli, ["--client-id", "cli-id", "download", "https://example.com/x"])

    assert result.exit_code == 1
    assert "Spotify track or playlist URL" in result.output
    build_client.assert_not_called()
    assert youtube.queries == []
    config_file = env / "config" / "zhuk" / "config.json"
    assert json.loads(config_file.read_text()) == {"client_id": "cli-id"}


def test_corrupt_config_warns_and_is_left_untouched(env, youtube, spotify):
    spotify(FakeSpotify(pages=[[spotify_item("Song", "Artist")]]))
    config_file = env / "config" / "zhuk" / "config.json"
    config_file.parent.mkdir(parents=True)
    config_file.write_text("{broken")

    result = CliRunner().invoke(cli, ["--client-id", "cli-id", "download", PLAYLIST_URL])

    assert result.exit_code == 0, result.output
    assert "Warning: Invalid JSON" in result.output
    assert config_file.read_text() == "{broken"
    assert mp3s(env / "My Mix") == ["yt Artist - Song.mp3"]
