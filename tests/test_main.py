"""Unit tests for zhuk.main (CLI)."""

import json
import os
from pathlib import Path
from unittest.mock import patch

from click.testing import CliRunner

from zhuk.main import cli
from zhuk.spotify import PlaylistInfo, TrackInfo


class TestMainCLI:
    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_track_url_downloads_single_track(self, mock_download, mock_get_track):
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"
        
        runner = CliRunner()
        runner.invoke(cli, ['download', 'https://open.spotify.com/track/abc123'])

        mock_get_track.assert_called_once_with("https://open.spotify.com/track/abc123", client_id=None, redirect_uri=None)
        mock_download.assert_called_once()

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_saved_config_is_used_when_options_are_missing(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        config_file = tmp_path / "zhuk" / "config.json"
        config_file.parent.mkdir()
        config_file.write_text(json.dumps({"client_id": "saved-id", "redirect_uri": "saved-uri"}))
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"

        result = CliRunner().invoke(cli, ['download', 'https://open.spotify.com/track/abc123'])

        assert result.exit_code == 0
        mock_get_track.assert_called_once_with(
            "https://open.spotify.com/track/abc123", client_id="saved-id", redirect_uri="saved-uri"
        )

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_cli_options_override_and_update_saved_config(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setenv("SPOTIPY_CLIENT_ID", "environment-id")
        config_file = tmp_path / "zhuk" / "config.json"
        config_file.parent.mkdir()
        config_file.write_text(json.dumps({"client_id": "saved-id", "redirect_uri": "saved-uri"}))
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"

        result = CliRunner().invoke(cli, [
            "--client-id", "argument-id",
            "download", "https://open.spotify.com/track/abc123",
        ])

        assert result.exit_code == 0
        mock_get_track.assert_called_once_with(
            "https://open.spotify.com/track/abc123", client_id="argument-id", redirect_uri="saved-uri"
        )
        assert json.loads(config_file.read_text()) == {
            "client_id": "argument-id",
            "redirect_uri": "saved-uri",
        }

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_environment_options_override_config_without_saving(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setenv("SPOTIPY_CLIENT_ID", "environment-id")
        config_file = tmp_path / "zhuk" / "config.json"
        config_file.parent.mkdir()
        config_file.write_text(json.dumps({"client_id": "saved-id"}))
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"

        result = CliRunner().invoke(cli, ['download', 'https://open.spotify.com/track/abc123'])

        assert result.exit_code == 0
        mock_get_track.assert_called_once_with(
            "https://open.spotify.com/track/abc123", client_id="environment-id", redirect_uri=None
        )
        assert json.loads(config_file.read_text()) == {"client_id": "saved-id"}

    @patch("zhuk.main.get_playlist_info")
    @patch("zhuk.main.download_tracks")
    def test_playlist_url_uses_playlist_name_for_default_output(self, mock_download, mock_get_playlist):
        mock_get_playlist.return_value = PlaylistInfo(
            name="My Mix",
            tracks=[
                TrackInfo(title="Song A", artist="A"),
                TrackInfo(title="Song B", artist="B"),
            ],
        )
        mock_download.return_value = ["/downloads/Song A.mp3", "/downloads/Song B.mp3"]

        runner = CliRunner()
        result = runner.invoke(cli, ['download', 'https://open.spotify.com/playlist/pl123'])

        assert result.exit_code == 0
        mock_get_playlist.assert_called_once_with(
            "https://open.spotify.com/playlist/pl123", client_id=None, redirect_uri=None
        )
        mock_download.assert_called_once_with(
            mock_get_playlist.return_value.tracks,
            output_dir=Path("My Mix"),
            max_workers=4,
        )

    def test_invalid_url_exits_with_error(self):
        runner = CliRunner()
        result = runner.invoke(cli, ['download', "https://example.com/not-spotify"])
        assert result.exit_code == 1

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_custom_output_dir_passed_through(self, mock_download, mock_get_track):
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/my_dir/Song.mp3"

        runner = CliRunner()
        with runner.isolated_filesystem():
            os.mkdir("my_dir")
            result = runner.invoke(cli, [
                    'download',
                    "https://open.spotify.com/track/abc",
                    "--output",
                    "my_dir",
                ])

        _, kwargs = mock_download.call_args
        assert kwargs.get("output_dir").name == "my_dir"

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_track_download_error_is_skipped(self, mock_download, mock_get_track):
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = None

        runner = CliRunner()
        result = runner.invoke(cli, ['download', 'https://open.spotify.com/track/abc123'])

        assert result.exit_code == 0
        assert "✓" not in result.output

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.find_missing_tracks")
    @patch("zhuk.main.download_track")
    def test_track_already_exists_skips_download(self, mock_download, mock_find_missing, mock_get_track):
        track = TrackInfo(title="Song", artist="Artist")
        mock_get_track.return_value = track
        from zhuk.matcher import LocalTrack
        mock_find_missing.return_value = ([], [(track, LocalTrack(filepath="downloads/Song.mp3", title="Song", artist="Artist"))])

        runner = CliRunner()
        result = runner.invoke(cli, ['download', 'https://open.spotify.com/track/abc123'])

        assert "Skipping (already exists)" in result.output
        mock_download.assert_not_called()

    @patch("zhuk.main.get_playlist_info")
    @patch("zhuk.main.find_missing_tracks")
    @patch("zhuk.main.download_tracks")
    def test_playlist_partially_exists_skips_some(self, mock_download, mock_find_missing, mock_get_playlist):
        tracks = [
            TrackInfo(title="Song A", artist="A"),
            TrackInfo(title="Song B", artist="B"),
        ]
        mock_get_playlist.return_value = PlaylistInfo(name="My Mix", tracks=tracks)
        from zhuk.matcher import LocalTrack
        matched = [(tracks[0], LocalTrack(filepath="downloads/A.mp3", title="Song A", artist="A"))]
        missing = [tracks[1]]
        mock_find_missing.return_value = (missing, matched)
        mock_download.return_value = ["/downloads/B.mp3"]

        runner = CliRunner()
        result = runner.invoke(cli, ['download', 'https://open.spotify.com/playlist/pl123'])

        assert "Skipping 1 track(s) already in" in result.output
        assert "Starting download of 1 missing track(s)" in result.output
        mock_download.assert_called_once_with(missing, output_dir=Path("My Mix"), max_workers=4)

    @patch("zhuk.main.get_playlist_info")
    @patch("zhuk.main.find_missing_tracks")
    @patch("zhuk.main.download_tracks")
    def test_playlist_all_exist_skips_all(self, mock_download, mock_find_missing, mock_get_playlist):
        tracks = [TrackInfo(title="Song A", artist="A")]
        mock_get_playlist.return_value = PlaylistInfo(name="My Mix", tracks=tracks)
        from zhuk.matcher import LocalTrack
        mock_find_missing.return_value = ([], [(tracks[0], LocalTrack(filepath="downloads/A.mp3", title="Song A", artist="A"))])

        runner = CliRunner()
        result = runner.invoke(cli, ['download', 'https://open.spotify.com/playlist/pl123'])

        assert "All tracks already downloaded" in result.output
        mock_download.assert_not_called()

    @patch("zhuk.main.get_playlist_info")
    @patch("zhuk.main.download_tracks")
    def test_playlist_download_error_is_skipped(self, mock_download, mock_get_playlist):
        mock_get_playlist.return_value = PlaylistInfo(
            name="My Mix", tracks=[TrackInfo(title="Song A", artist="A")]
        )
        mock_download.return_value = []

        runner = CliRunner()
        result = runner.invoke(cli, ['download', 'https://open.spotify.com/playlist/pl123'])

        assert result.exit_code == 0
        assert "✓" not in result.output

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_corrupt_config_warns_and_is_not_overwritten(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        monkeypatch.setenv("SPOTIPY_CLIENT_ID", "environment-id")
        config_file = tmp_path / "zhuk" / "config.json"
        config_file.parent.mkdir()
        config_file.write_text("{broken")
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"

        result = CliRunner().invoke(cli, [
            "--client-id", "argument-id",
            "download", "https://open.spotify.com/track/abc123",
        ])

        assert result.exit_code == 0
        assert "Warning: Invalid JSON" in result.output
        mock_get_track.assert_called_once_with(
            "https://open.spotify.com/track/abc123", client_id="argument-id", redirect_uri=None
        )
        assert config_file.read_text() == "{broken"

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_cli_settings_are_saved_even_for_invalid_url(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        config_file = tmp_path / "zhuk" / "config.json"

        result = CliRunner().invoke(cli, [
            "--client-id", "argument-id",
            "download", "https://example.com/not-spotify",
        ])

        assert result.exit_code == 1
        assert json.loads(config_file.read_text()) == {"client_id": "argument-id"}
        mock_get_track.assert_not_called()

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_unchanged_cli_settings_do_not_rewrite_config(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        config_file = tmp_path / "zhuk" / "config.json"
        config_file.parent.mkdir()
        config_file.write_text(json.dumps({"client_id": "saved-id"}))
        mtime = config_file.stat().st_mtime_ns
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"

        result = CliRunner().invoke(cli, [
            "--client-id", "saved-id",
            "download", "https://open.spotify.com/track/abc123",
        ])

        assert result.exit_code == 0
        assert config_file.stat().st_mtime_ns == mtime

    @patch("zhuk.main.get_track")
    @patch("zhuk.main.download_track")
    def test_save_failure_warns_without_aborting(self, mock_download, mock_get_track, tmp_path, monkeypatch):
        monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
        mock_get_track.return_value = TrackInfo(title="Song", artist="Artist")
        mock_download.return_value = "/downloads/Song.mp3"

        with patch("zhuk.config.os.open", side_effect=OSError("read-only")):
            result = CliRunner().invoke(cli, [
                "--client-id", "argument-id",
                "download", "https://open.spotify.com/track/abc123",
            ])

        assert result.exit_code == 0
        assert "Warning: Cannot write config file" in result.output
        mock_download.assert_called_once()
