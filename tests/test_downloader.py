"""Unit tests for zhuk.downloader."""

import os
import shutil
import subprocess
from unittest.mock import ANY, MagicMock, patch

import mutagen.id3
import pytest
from yt_dlp.utils import DownloadError

from zhuk.downloader import (
    COVER_FFMPEG_ARGS,
    download_track,
    download_tracks,
    format_download_status,
    write_id3_tags,
)
from zhuk.spotify import TrackInfo


class TestWriteId3Tags:
    def test_writes_title_artist_album(self, tmp_path):
        mp3_path = str(tmp_path / "song.mp3")
        tags = mutagen.id3.ID3()
        tags.save(mp3_path)

        track = TrackInfo(title="Bohemian Rhapsody", artist="Queen", album="A Night at the Opera")
        write_id3_tags(mp3_path, track)

        saved = mutagen.id3.ID3(mp3_path)
        assert str(saved["TIT2"]) == "Bohemian Rhapsody"
        assert str(saved["TPE1"]) == "Queen"
        assert str(saved["TALB"]) == "A Night at the Opera"

    def test_writes_title_and_artist_without_album(self, tmp_path):
        mp3_path = str(tmp_path / "song.mp3")
        tags = mutagen.id3.ID3()
        tags.save(mp3_path)

        track = TrackInfo(title="Song", artist="Artist")
        write_id3_tags(mp3_path, track)

        saved = mutagen.id3.ID3(mp3_path)
        assert str(saved["TIT2"]) == "Song"
        assert str(saved["TPE1"]) == "Artist"
        assert "TALB" not in saved

    def test_creates_id3_header_if_missing(self, tmp_path):
        mp3_path_obj = tmp_path / "song.mp3"
        mp3_path_obj.write_bytes(b"\xff\xfb\x90\x00" * 10)

        track = TrackInfo(title="Song", artist="Artist", album="Album")
        write_id3_tags(str(mp3_path_obj), track)

        saved = mutagen.id3.ID3(str(mp3_path_obj))
        assert str(saved["TIT2"]) == "Song"
        assert str(saved["TPE1"]) == "Artist"
        assert str(saved["TALB"]) == "Album"

    def test_saves_id3v23(self, tmp_path):
        mp3_path = str(tmp_path / "song.mp3")
        mutagen.id3.ID3().save(mp3_path)

        write_id3_tags(mp3_path, TrackInfo(title="Song", artist="Artist"))

        assert mutagen.id3.ID3(mp3_path).version == (2, 3, 0)

    def test_keeps_cover_embedded_by_yt_dlp(self, tmp_path):
        mp3_path = str(tmp_path / "song.mp3")
        tags = mutagen.id3.ID3()
        tags.add(mutagen.id3.APIC(encoding=0, mime="image/jpeg", type=3, desc="Album cover", data=b"jpeg-data"))
        tags.save(mp3_path, v2_version=3)

        write_id3_tags(mp3_path, TrackInfo(title="Song", artist="Artist"))

        covers = mutagen.id3.ID3(mp3_path).getall("APIC")
        assert [(c.mime, c.data) for c in covers] == [("image/jpeg", b"jpeg-data")]


@pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg not installed")
class TestCoverFfmpegArgs:
    """Run the cover args through ffmpeg the way yt-dlp's EmbedThumbnail does."""

    @staticmethod
    def _convert(tmp_path, width: int, height: int) -> str:
        source, cover = tmp_path / "thumb.png", tmp_path / "cover.jpg"
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-f", "lavfi", "-i", f"color=red:s={width}x{height}",
             "-frames:v", "1", str(source)],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-loglevel", "error", "-i", str(source), *COVER_FFMPEG_ARGS,
             "-frames:v", "1", str(cover)],
            check=True,
        )
        return subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "stream=codec_name,width,height",
             "-of", "csv=p=0", str(cover)],
            capture_output=True, text=True, check=True,
        ).stdout.strip()

    def test_crops_and_shrinks_large_widescreen_image(self, tmp_path):
        assert self._convert(tmp_path, 1920, 1080) == "mjpeg,800,800"

    def test_crops_youtube_thumbnail_to_square_jpeg(self, tmp_path):
        assert self._convert(tmp_path, 1280, 720) == "mjpeg,720,720"

    def test_does_not_upscale_small_images(self, tmp_path):
        assert self._convert(tmp_path, 480, 360) == "mjpeg,360,360"


class TestDownloadTrack:
    def _make_info(self, title="Bohemian Rhapsody"):
        return {
            "title": title,
            "ext": "webm",
            "id": "abc123",
        }

    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_calls_ydl_with_search_query(self, mock_ydl_cls, mock_write_tags, tmp_path):
        track = TrackInfo(title="Bohemian Rhapsody", artist="Queen")
        info = self._make_info()

        mock_ydl = MagicMock()
        mock_ydl.extract_info.return_value = info
        mock_ydl.prepare_filename.return_value = str(tmp_path / "Bohemian Rhapsody.webm")
        mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
        mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = download_track(track, output_dir=str(tmp_path))

        mock_ydl.extract_info.assert_called_once_with(
            "Queen - Bohemian Rhapsody", download=True
        )
        assert result.endswith(".mp3")

    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_unwraps_entries(self, mock_ydl_cls, mock_write_tags, tmp_path):
        track = TrackInfo(title="Song", artist="Artist")
        entry_info = self._make_info("Song")
        result_info = {"entries": [entry_info]}

        mock_ydl = MagicMock()
        mock_ydl.extract_info.return_value = result_info
        mock_ydl.prepare_filename.return_value = str(tmp_path / "Song.webm")
        mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
        mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = download_track(track, output_dir=str(tmp_path))

        mock_ydl.prepare_filename.assert_called_once_with(entry_info)
        assert result.endswith(".mp3")

    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_creates_output_dir(self, mock_ydl_cls, mock_write_tags, tmp_path):
        track = TrackInfo(title="Song", artist="Artist")
        output_dir = str(tmp_path / "new_dir")

        mock_ydl = MagicMock()
        mock_ydl.extract_info.return_value = self._make_info()
        mock_ydl.prepare_filename.return_value = os.path.join(output_dir, "Song.webm")
        mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
        mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)

        download_track(track, output_dir=output_dir)

        assert os.path.isdir(output_dir)

    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_ydl_opts_include_mp3_postprocessor(self, mock_ydl_cls, mock_write_tags, tmp_path):
        track = TrackInfo(title="Song", artist="Artist")

        captured_opts: dict = {}

        def capture_opts(opts):
            captured_opts.update(opts)
            mock_ydl = MagicMock()
            mock_ydl.extract_info.return_value = self._make_info()
            mock_ydl.prepare_filename.return_value = str(tmp_path / "Song.webm")
            mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
            mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)
            return mock_ydl_cls.return_value

        mock_ydl_cls.side_effect = capture_opts

        download_track(track, output_dir=str(tmp_path))

        postprocessors = captured_opts.get("postprocessors", [])
        codecs = [pp.get("preferredcodec") for pp in postprocessors]
        assert "mp3" in codecs
        assert {"key": "EmbedThumbnail"} in postprocessors
        assert captured_opts["writethumbnail"] is True
        assert captured_opts["postprocessor_args"] == {"embedthumbnail+ffmpeg_o": COVER_FFMPEG_ARGS}

    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_writes_id3_tags_after_download(self, mock_ydl_cls, mock_write_tags, tmp_path):
        track = TrackInfo(title="Song", artist="Artist", album="Album")
        mp3_filename = str(tmp_path / "Song.mp3")

        mock_ydl = MagicMock()
        mock_ydl.extract_info.return_value = self._make_info("Song")
        mock_ydl.prepare_filename.return_value = str(tmp_path / "Song.webm")
        mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
        mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = download_track(track, output_dir=str(tmp_path))

        mock_write_tags.assert_called_once_with(result, track)

    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_returns_none_on_download_error(self, mock_ydl_cls, mock_write_tags, tmp_path, capsys):
        track = TrackInfo(title="Song", artist="Artist")

        mock_ydl = MagicMock()
        mock_ydl.extract_info.side_effect = DownloadError("Video unavailable")
        mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
        mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)

        result = download_track(track, output_dir=str(tmp_path))

        assert result is None
        captured = capsys.readouterr()
        assert "Error downloading 'Artist - Song': Video unavailable. Skipping." in captured.err
        mock_write_tags.assert_not_called()


class TestProgressReporting:
    @patch("zhuk.downloader.write_id3_tags")
    @patch("zhuk.downloader.yt_dlp.YoutubeDL")
    def test_hooks_update_progress_task(self, mock_ydl_cls, mock_write_tags, tmp_path):
        track = TrackInfo(title="Song", artist="Artist")
        progress = MagicMock()
        progress.add_task.return_value = 7

        def run_hooks(opts):
            def extract_info(query, download):
                opts["progress_hooks"][0](
                    {"status": "downloading", "downloaded_bytes": 500, "total_bytes": 1000}
                )
                opts["postprocessor_hooks"][0](
                    {"status": "started", "postprocessor": "ExtractAudio"}
                )
                return {"title": "Song", "ext": "webm"}

            mock_ydl = MagicMock()
            mock_ydl.extract_info.side_effect = extract_info
            mock_ydl.prepare_filename.return_value = str(tmp_path / "Song.webm")
            mock_ydl_cls.return_value.__enter__ = lambda s: mock_ydl
            mock_ydl_cls.return_value.__exit__ = MagicMock(return_value=False)
            return mock_ydl_cls.return_value

        mock_ydl_cls.side_effect = run_hooks

        download_track(track, output_dir=str(tmp_path), progress=progress)

        progress.update.assert_any_call(7, completed=500, total=1000, status="500 bytes / 1.0 kB")
        progress.update.assert_any_call(7, status="converting to MP3")
        progress.remove_task.assert_called_once_with(7)

    def test_format_download_status(self):
        status = format_download_status(
            {"downloaded_bytes": 1_200_000, "total_bytes_estimate": 4_300_000, "speed": 512_000.0}
        )
        assert status == "1.2 MB / 4.3 MB • 512.0 kB/s"

    def test_format_download_status_without_total(self):
        assert format_download_status({"downloaded_bytes": 2000}) == "2.0 kB"


class TestDownloadTracks:
    @patch("zhuk.downloader.download_track")
    def test_downloads_all_tracks(self, mock_download_track, tmp_path):
        tracks = [
            TrackInfo(title="Song A", artist="Artist A"),
            TrackInfo(title="Song B", artist="Artist B"),
        ]
        mock_download_track.side_effect = lambda track, output_dir, progress: f"/out/{track.title}.mp3"

        paths = download_tracks(tracks, output_dir=str(tmp_path))

        assert paths == ["/out/Song A.mp3", "/out/Song B.mp3"]
        assert mock_download_track.call_count == 2
        mock_download_track.assert_any_call(tracks[0], output_dir=str(tmp_path), progress=ANY)
        mock_download_track.assert_any_call(tracks[1], output_dir=str(tmp_path), progress=ANY)

    @patch("zhuk.downloader.download_track")
    def test_empty_list(self, mock_download_track, tmp_path):
        paths = download_tracks([], output_dir=str(tmp_path))
        assert paths == []
        mock_download_track.assert_not_called()

    @patch("zhuk.downloader.download_track")
    def test_skips_failed_tracks(self, mock_download_track, tmp_path):
        tracks = [
            TrackInfo(title="Song A", artist="Artist A"),
            TrackInfo(title="Song B", artist="Artist B"),
        ]
        failed = {"Song B"}
        mock_download_track.side_effect = (
            lambda track, output_dir, progress: None if track.title in failed else f"/out/{track.title}.mp3"
        )

        paths = download_tracks(tracks, output_dir=str(tmp_path))

        assert paths == ["/out/Song A.mp3"]

    @patch("zhuk.downloader.download_track")
    def test_preserves_order_with_parallel_workers(self, mock_download_track, tmp_path):
        tracks = [TrackInfo(title=f"Song {i}", artist="Artist") for i in range(10)]
        mock_download_track.side_effect = lambda track, output_dir, progress: f"/out/{track.title}.mp3"

        paths = download_tracks(tracks, output_dir=str(tmp_path), max_workers=4)

        assert paths == [f"/out/Song {i}.mp3" for i in range(10)]

    @patch("zhuk.downloader.download_track")
    def test_caps_workers_to_track_count(self, mock_download_track, tmp_path):
        tracks = [TrackInfo(title="Song A", artist="Artist A")]
        mock_download_track.side_effect = lambda track, output_dir, progress: f"/out/{track.title}.mp3"

        paths = download_tracks(tracks, output_dir=str(tmp_path), max_workers=8)

        assert paths == ["/out/Song A.mp3"]
