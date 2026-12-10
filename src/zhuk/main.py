from pathlib import Path

import click

from zhuk.config import ConfigError, load_config, save_config
from zhuk.downloader import DEFAULT_MAX_WORKERS, DEFAULT_OUTPUT_DIR, download_tracks
from zhuk.matcher import find_missing_tracks
from zhuk.spotify import get_playlist_info, get_track

TRACK_URL_HINT = "open.spotify.com/track/"
PLAYLIST_URL_HINT = "open.spotify.com/playlist/"


@click.group()
@click.option('--client-id', envvar='SPOTIPY_CLIENT_ID', help='Spotify client ID')
@click.option('--redirect-uri', envvar='SPOTIPY_REDIRECT_URI', help='Spotify redirect URI')
@click.pass_context
def cli(ctx, client_id, redirect_uri):
    ctx.ensure_object(dict)
    try:
        saved = load_config()
    except ConfigError as exc:
        click.echo(f"Warning: {exc} Saved settings are ignored.", err=True)
        saved = {}

    # Click has already applied CLI and env values, so saved settings only fill the gaps.
    ctx.obj.update(
        client_id=client_id or saved.get('client_id'),
        redirect_uri=redirect_uri or saved.get('redirect_uri'),
    )

    # Only values typed on the command line are persisted; env and saved values are not.
    typed = {
        name: value
        for name, value in (('client_id', client_id), ('redirect_uri', redirect_uri))
        if ctx.get_parameter_source(name) == click.core.ParameterSource.COMMANDLINE
    }
    try:
        save_config(typed)
    except ConfigError as exc:
        click.echo(f"Warning: {exc} Settings were not saved.", err=True)


@click.command()
@click.argument('url')
@click.option(
        '-o',
        '--output',
        help="Directory to save MP3 files (default: playlist name for playlists, downloads for tracks)",
        type=click.Path(file_okay=False, resolve_path=True, writable=True, path_type=Path),
        default=None,
        )
@click.option(
        '-j',
        '--jobs',
        help="Number of tracks to download in parallel (default: 4)",
        type=click.IntRange(min=1),
        default=DEFAULT_MAX_WORKERS,
        )
@click.pass_context
def download(ctx, url: str, output: Path | None, jobs: int):
    """
    Download a Spotify playlist via URL (single track URLs are deprecated) as MP3 from YouTube
    """
    if TRACK_URL_HINT not in url and PLAYLIST_URL_HINT not in url:
        raise click.ClickException(
            "URL must be a Spotify track or playlist URL.\n"
            "  Track:    https://open.spotify.com/track/<id>\n"
            "  Playlist: https://open.spotify.com/playlist/<id>",
        )

    kwargs = dict(client_id=ctx.obj['client_id'], redirect_uri=ctx.obj['redirect_uri'])
    if TRACK_URL_HINT in url:
        click.secho(
            "Warning: downloading a single track is deprecated and will be removed; "
            "it is now handled as a playlist with one track.",
            fg="yellow",
            err=True,
        )
        click.echo("Fetching track from Spotify…")
        track = get_track(url, **kwargs)
        assert track is not None
        tracks = [track]
        output_dir = output or DEFAULT_OUTPUT_DIR
    else:
        click.echo("Fetching playlist from Spotify…")
        playlist = get_playlist_info(url, **kwargs)
        tracks = playlist.tracks
        output_dir = output or playlist_output_dir(playlist.name)
        click.echo(f"Found {len(tracks)} track(s) in playlist.")

    missing, matched = find_missing_tracks(tracks, output_dir)
    if matched:
        click.echo(f"Skipping {len(matched)} track(s) already in {output_dir}:")
        for _, local in matched:
            click.echo(f"  ✓ {local.filepath}")

    if not missing:
        click.echo("All tracks already downloaded.")
        return

    click.echo(f"Starting download of {len(missing)} missing track(s)…")
    paths = download_tracks(missing, output_dir=output_dir, max_workers=jobs)
    for path in paths:
        click.echo(f"  ✓ {path}")


def playlist_output_dir(name: str) -> Path:
    """Use a safe single directory component derived from the playlist name."""
    directory_name = name.replace("/", "_").replace("\\", "_").strip()
    if directory_name in {"", ".", ".."}:
        directory_name = "playlist"
    return Path(directory_name)


cli.add_command(download)

if __name__ == '__main__':
    cli()
