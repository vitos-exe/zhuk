# zhuk

A command-line tool that downloads Spotify tracks and playlists as MP3 files from YouTube.

## Requirements

- Python ≥ 3.10
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (build tool and package manager)
- [FFmpeg](https://ffmpeg.org/download.html) installed and on your `PATH` (used by yt-dlp for audio conversion)
- A [Spotify Developer](https://developer.spotify.com/dashboard) application (free) to obtain API credentials

## Installation

```bash
uv sync
```

## Configuration

Set your Spotify API credentials as environment variables:

```bash
export SPOTIPY_CLIENT_ID=your_spotify_client_id
export SPOTIPY_REDIRECT_URI=your_spotify_redirect_uri
```

Or pass credentials directly via the CLI. Values passed this way are saved
to `~/.config/zhuk/config.json` (or `$XDG_CONFIG_HOME/zhuk/config.json`) for
future runs:

```bash
zhuk --client-id your_spotify_client_id --redirect-uri your_redirect_uri download <url>
```

Explicit CLI options take priority over environment variables, which take
priority over values saved in the JSON config file. Environment variables are
not written to the config file. Settings are merged individually, so passing
one credential leaves the other saved setting unchanged.

You can create a free Spotify application at <https://developer.spotify.com/dashboard>.

## Usage

```
zhuk download <spotify-url> [--output DIR]
```

### Download a single track

```bash
zhuk download https://open.spotify.com/track/4u7EnebtmKWzUH433cf5Qv
```

### Download an entire playlist

```bash
zhuk download https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M
```

### Save to a custom directory

```bash
zhuk download https://open.spotify.com/track/4u7EnebtmKWzUH433cf5Qv --output ~/Music
```

Playlist MP3s are saved to a directory named after the playlist by default.
Single-track MP3s are saved to `downloads/`. Use `--output` to choose a
different directory.

## How it works

1. **Spotify metadata** – `spotipy` calls the Spotify Web API using a PKCE auth flow (opens a browser on first run) to retrieve the track title and primary artist name.
2. **YouTube search & download** – `yt-dlp` searches YouTube for `"<artist> - <title>"` and downloads the best audio stream.
3. **MP3 conversion and cover art** – `yt-dlp` uses FFmpeg to produce a 192 kbps MP3 file and embeds the YouTube thumbnail as its cover art.

## Development

```bash
uv sync --dev
uv run pytest tests/ -v
```

## Publishing to PyPI

The repository includes a GitHub Actions workflow (`.github/workflows/publish.yml`) that automatically builds and publishes the package to PyPI on every push to the `main` branch.

### One-time setup: configure a PyPI Trusted Publisher

This workflow uses [PyPI Trusted Publishing](https://docs.pypi.org/trusted-publishers/) (OIDC) — no API tokens are stored in GitHub.

1. Log in to <https://pypi.org> and go to your account → *Publishing*.
2. Under **Add a new pending publisher**, fill in:
   - **PyPI project name**: `zhuk`
   - **Owner**: `vitos-exe` (your GitHub user/org)
   - **Repository**: `zhuk`
   - **Workflow name**: `publish.yml`
   - **Environment name**: `pypi`
3. Save the pending publisher.
4. In your GitHub repository go to **Settings → Environments** and create an environment named **`pypi`**. Add any required protection rules (e.g. require a reviewer before deploying).

### Publishing a new version

1. Bump the `version` field in `pyproject.toml`, commit, and push to `main`.
2. Tag the release and push the tag:
   ```bash
   git tag v1.2.0
   git push origin v1.2.0
   ```
3. The *Publish to PyPI* workflow triggers on the tag and uploads the built distributions to PyPI.
