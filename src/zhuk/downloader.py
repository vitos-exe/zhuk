"""YouTube search and MP3 download via yt-dlp."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import sys

import mutagen.id3
import yt_dlp
from yt_dlp.utils import DownloadError

from zhuk.spotify import TrackInfo

DEFAULT_OUTPUT_DIR = Path("downloads")
DEFAULT_MAX_WORKERS = 4




# Rekordbox and Pioneer players only show JPEG covers up to 800x800, but YouTube
# thumbnails are 16:9 WebP/PNG. These ffmpeg output args are applied while
# yt-dlp embeds the thumbnail: re-encode as JPEG, centre-crop to a square and cap at
# 800px without upscaling. The quotes stop the commas in min() splitting the filter.
MAX_COVER_SIZE = 800
COVER_FFMPEG_ARGS = [
    "-c:v", "mjpeg", "-q:v", "2",
    "-vf", f"crop='min(iw,ih)':'min(iw,ih)',scale='min({MAX_COVER_SIZE},iw)':-1",
]


def write_id3_tags(mp3_path: str, track: TrackInfo) -> None:
    """Embed ID3 title, artist and album tags into an MP3 file.

    Tags are saved as ID3v2.3, the version yt-dlp writes and Pioneer documents for MP3;
    mutagen would otherwise upgrade them to ID3v2.4 and Rekordbox may drop the artwork.
    """
    try:
        tags = mutagen.id3.ID3(mp3_path)
    except mutagen.id3.ID3NoHeaderError:
        tags = mutagen.id3.ID3()

    tags["TIT2"] = mutagen.id3.TIT2(encoding=3, text=track.title)
    tags["TPE1"] = mutagen.id3.TPE1(encoding=3, text=track.artist)
    if track.album:
        tags["TALB"] = mutagen.id3.TALB(encoding=3, text=track.album)

    tags.save(mp3_path, v2_version=3)


def download_track(track: TrackInfo, output_dir: Path = DEFAULT_OUTPUT_DIR) -> str | None:
    """Search YouTube for track and download as MP3; returns the absolute path."""
    os.makedirs(output_dir, exist_ok=True)

    output_template = os.path.join(output_dir, "%(title)s.%(ext)s")

    ydl_opts = {
        "format": "bestaudio/best",
        "outtmpl": output_template,
        "quiet": True,
        "no_warnings": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "mp3",
                "preferredquality": "192",
            },
            {"key": "EmbedThumbnail"},
        ],
        "writethumbnail": True,
        "postprocessor_args": {"embedthumbnail+ffmpeg_o": COVER_FFMPEG_ARGS},
        "default_search": "ytsearch1",
        "noplaylist": True,
    }

    query = track.search_query()
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(query, download=True)
            if "entries" in info:
                info = info["entries"][0]
            filename = ydl.prepare_filename(info)
            # yt-dlp replaces the extension after post-processing
            base, _ = os.path.splitext(filename)
            mp3_path = base + ".mp3"
    except DownloadError as exc:
        print(f"Error downloading '{query}': {exc}. Skipping.", file=sys.stderr)
        return None

    mp3_path = os.path.abspath(mp3_path)
    write_id3_tags(mp3_path, track)
    return mp3_path


def download_tracks(
    tracks: list[TrackInfo],
    output_dir: Path = DEFAULT_OUTPUT_DIR,
    max_workers: int = DEFAULT_MAX_WORKERS,
) -> list[str]:
    """Download each track in *tracks* concurrently and return their MP3 paths.

    Downloads run on a thread pool of *max_workers* threads since each download
    is I/O bound. Results preserve the order of *tracks*; tracks that failed to
    download are skipped.
    """
    if not tracks:
        return []

    workers = max(1, min(max_workers, len(tracks)))
    with ThreadPoolExecutor(max_workers=workers) as executor:
        results = executor.map(
            lambda track: download_track(track, output_dir=output_dir), tracks
        )
        return [path for path in results if path is not None]
