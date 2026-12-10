# AGENTS.md

Guidance for AI coding agents (Claude Code, pi, etc.) working in this repository.
`CLAUDE.md` is a symlink to this file.

## Project

`zhuk` is a Python (>=3.10) CLI that downloads Spotify playlists as MP3 files from YouTube.
Data flows one way: Spotify metadata -> local duplicate check -> YouTube search -> MP3 with ID3 tags.

## Commands

```bash
uv sync --dev                         # install all dependencies including dev
uv run pytest tests/ -v               # run all tests
uv run pytest tests/e2e/test_cli.py   # run a single test file
uv run zhuk download <spotify-url>    # run the CLI
```

FFmpeg must be on `PATH` for real downloads (not needed for tests).

## Architecture (`src/zhuk/`)

- `main.py` - Click CLI. A `cli` group (`--client-id`, `--redirect-uri`) and one `download` command (`-o/--output`, `-j/--jobs`). Track URLs are **deprecated**: they are fetched with `get_track`, wrapped as a one-track list, and run through the same flow as playlists, after a yellow warning on stderr. Output goes through `click.echo`/`click.secho`, errors through `click.ClickException`; do not use `print`.
- `spotify.py` - Wraps `spotipy` with PKCE auth (`SpotifyPKCE`, no client secret; opens a browser on first login). Produces `TrackInfo` (title, artist, album) and `PlaylistInfo` (name, tracks) via `get_track` and `get_playlist_info`.
- `matcher.py` - Fuzzy-matches (`rapidfuzz`, threshold 90) Spotify tracks against ID3 tags of local MP3s. `find_missing_tracks` returns `(missing, matched)` so re-runs only download what is absent.
- `downloader.py` - `download_track` searches YouTube with `yt-dlp` (`"artist - title"`), converts to 192 kbps MP3 via FFmpeg, embeds a square JPEG cover (max 800px) and writes ID3v2.3 tags with `mutagen`. `download_tracks` runs it on a thread pool and skips failed tracks.
- `config.py` - Saved settings in `$XDG_CONFIG_HOME/zhuk/config.json` (default `~/.config/zhuk/`), file mode 0600.

## Behaviour to preserve

- Credential precedence: command line > environment (`SPOTIPY_CLIENT_ID`, `SPOTIPY_REDIRECT_URI`) > saved config. Only command-line values are persisted, and each setting is merged individually.
- A corrupt config file produces a warning, is never overwritten, and does not abort the command.
- Default output directory: the playlist name (sanitised by `playlist_output_dir`) for playlists, `downloads/` for tracks.
- An invalid URL exits with code 1 (after command-line settings are saved).

## Tests

Only E2E tests live in `tests/e2e/`. They run the real CLI through `CliRunner` and fake just the network boundaries (`zhuk.spotify.build_client` and `yt_dlp.YoutubeDL`, see `conftest.py`). Config, matching, threading, filesystem and ID3 tagging run for real. Never make real Spotify or YouTube requests.

**Only write deep E2E tests, or update the existing ones.** Do not add unit tests, shallow tests or tests that mock internal modules. Extend an existing scenario in `tests/e2e/test_cli.py` when the change fits it; add a new test only for a genuinely new end-to-end flow, and make it exercise the whole path (CLI -> files on disk).

## Publishing

Pushing a tag matching `v*` triggers `.github/workflows/publish.yml`, which builds with `uv build` and publishes to PyPI via OIDC Trusted Publishing (no stored tokens). Bump `version` in `pyproject.toml` before tagging.

## Merging and releasing

When asked to merge changes, whether as a PR or directly into `main`:

1. **Align the version bump with the user first.** Propose a semver bump (patch/minor/major) with a one-line reason, and wait for confirmation. Do not pick or apply a version unilaterally.
2. Apply the agreed bump to `version` in `pyproject.toml` (and refresh `uv.lock` with `uv sync`), then commit it.
3. Merge the changes.
4. Proceed with tagging and the release: create the tag `v<version>` on the merge commit on `main`, push it, and create the release (e.g. `gh release create v<version> --generate-notes`). The tag push triggers the PyPI publish workflow.
5. Report the tag, release URL and workflow status back to the user.
