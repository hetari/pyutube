"""
Pyutube is a command-line interface, a versatile tool
to download YouTube videos, shorts, and playlists.

This module provides a command-line interface (CLI), a powerful tool designed
to simplify the process of downloading YouTube content directly from the terminal.
Pyutube supports downloading videos (as video or audio), shorts, and playlists,
offering users flexibility and convenience in managing their media downloads.

Usage:
    $ pyutube <URL> [options]
    $ pyutube <URL> [options] -- <yt-dlp options>

Options:
    -a, --audio          Download only audio.
    -f, --footage        Download only video (footage).
    -v, --version        Show the version number.

Example:
    $ pyutube <YouTube_URL> -a
        Download the audio of the specified YouTube video as MP3.

    $ pyutube <YouTube_URL> -f
        Download the video (footage) of the specified YouTube video.

    $ pyutube <YouTube_URL>
        Download the file of the specified YouTube video,
        it will ask you about downloading it as video or audio.

    $ pyutube <YouTube_playlist_URL>
        Download all videos from the specified YouTube playlist.

    $ pyutube <YouTube_short_URL>
        Download the specified YouTube short video.

    $ pyutube <YouTube_URL> -- --ignore-errors --write-info-json
        Forward extra yt-dlp options directly to yt-dlp.

        Pyutube still manages the URL, save path, and interactive format
        selection, so output-related flags may be overridden by the app.

Made with ❤️ By Ebraheem. Find me on GitHub: @Hetari. The project lives on @Hetari/pyutube.

Thank you for using Pyutube! Your support is greatly appreciated. ⭐️
"""

import os
import sys

import typer
from rich.markup import escape
from yt_dlp.utils import DownloadCancelled, YoutubeDLError

from pyutube.core.errors import handle_error
from pyutube.core.exceptions import DownloadCancelledError, PyutubeError
from pyutube.core.logger import logger
from pyutube.core.network import check_internet_connection
from pyutube.core.update_checker import UpdateChecker
from pyutube.core.ytdlp_errors import clean_message, describe_error
from pyutube.handlers import URLHandler
from pyutube.services.DownloadService import DownloadService
from pyutube.ui import console, error_console
from pyutube.utils import clear
from pyutube.version import __version__

app = typer.Typer(
    name="pyutube",
    add_completion=False,
    help="Download YouTube videos, audio, shorts, and playlists from the terminal.",
    rich_markup_mode="rich",
    context_settings={
        "allow_extra_args": True,
        "ignore_unknown_options": True,
    },
)


url_arg = typer.Argument(None, help="YouTube URL [red]required[/red]", show_default=False)
path_arg = typer.Argument(
    os.getcwd(), help="Path to save video [cyan]default: <current directory>[/cyan]", show_default=False
)
audio_option = typer.Option(False, "-a", "--audio", help="Download only audio")
video_option = typer.Option(False, "-f", "--footage", help="Download only video")
version_option = typer.Option(False, "-v", "--version", help="Show the version number")


def split_arguments(path: str, extra_args: list[str]) -> tuple[str, list[str]]:
    """Separate the save path from the options forwarded to yt-dlp."""
    if path.startswith("-"):
        # Without a path, Click puts the first yt-dlp option in its place.
        return os.getcwd(), [path, *extra_args]

    return path, list(extra_args)


@app.command(
    name="download",
    help="Download YouTube videos, audio, shorts, and playlists.",
    epilog=(
        "Made with ❤️ By Ebraheem. Find me on GitHub: "
        "[link=https://github.com/Hetari]@Hetari[/link].\n\n"
        "The project lives on [link=https://github.com/Hetari/pyutube]@Hetari/pyutube[/link]."
    ),
)
def pyutube(
    ctx: typer.Context,
    url: str = url_arg,
    path: str = path_arg,
    audio: bool = audio_option,
    video: bool = video_option,
    version: bool = version_option,
) -> None:
    if version:
        console.print(f"Pyutube {__version__}")
        sys.exit()

    if url is None:
        error_console.print("❗ Missing argument 'URL'.")
        sys.exit(1)

    clear()
    UpdateChecker().check_for_updates()

    if not check_internet_connection():
        sys.exit(1)

    logger.log(
        "cli.pyutube",
        {
            "url": url,
            "path": path,
            "audio": audio,
            "video": video,
            "extra_args": list(ctx.args),
        },
    )

    try:
        url_handler = URLHandler(url)
        _, link_type = url_handler.validate()
        path, yt_dlp_args = split_arguments(path, ctx.args)

        download_service = DownloadService(
            url,
            path,
            "",
            ytdlp_args=yt_dlp_args,
        )
        if audio or video or link_type == "short":
            download_service.is_audio = audio
            download_service.download()
        elif link_type == "video":
            download_service.asking_video_or_audio()
        else:
            download_service.get_playlist_links()
    except DownloadCancelledError as e:
        console.print(f"\n{escape(str(e))}", style="yellow")
        sys.exit(0)
    except PyutubeError as e:
        error_console.print(f"❗ {escape(str(e))}")
        sys.exit(1)
    except DownloadCancelled as e:
        # The user asked yt-dlp to stop, e.g. with --break-on-existing.
        console.print(f"\n{escape(clean_message(e))}", style="yellow")
        sys.exit(0)
    except YoutubeDLError as error:
        description = describe_error(error)
        if description is None:
            handle_error(error, context="Executing pyutube CLI")
        else:
            error_console.print(f"❗ {escape(description)}")
        sys.exit(1)
    except (KeyboardInterrupt, typer.Abort):
        console.print("\nOperation cancelled.", style="yellow")
        sys.exit(0)
    except Exception as error:
        handle_error(error, context="Executing pyutube CLI")
        sys.exit(1)

    sys.exit()
