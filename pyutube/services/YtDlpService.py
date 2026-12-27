"""Helpers built on top of yt-dlp."""

import optparse
import os
import sys
from typing import Any, Dict, List, Optional

from yt_dlp import YoutubeDL, parse_options
from yt_dlp.utils import DownloadError, MaxDownloadsReached

from pyutube.core.exceptions import InvalidInputError
from pyutube.core.logger import logger
from pyutube.core.ytdlp_errors import clean_message, option_error_message

# yt-dlp only enables deno by default, but YouTube needs a JavaScript runtime.
# Runtimes that are not installed are ignored, and user options still win.
JS_RUNTIME_ARGS = [
    arg for runtime in ("node", "bun", "quickjs") for arg in ("--js-runtimes", runtime)
]


class QuietYoutubeDL(YoutubeDL):
    """YoutubeDL that keeps its messages out of pyutube's own terminal output."""

    last_error: Optional[DownloadError] = None

    def trouble(
        self, message: Optional[str] = None, tb: Optional[str] = None, is_error: bool = True
    ) -> None:
        if is_error:
            # With --ignore-errors nothing is raised, so remember what failed.
            self.last_error = DownloadError(message, sys.exc_info())
        super().trouble(message, tb, is_error)

    def to_stderr(self, message: str, only_once: bool = False) -> None:
        if self.params.get("verbose"):
            super().to_stderr(message, only_once)
            return
        # Fatal errors are also raised, so the CLI can report them once.
        logger.log("yt-dlp", {"message": clean_message(message)})

    def load_cookies(self) -> None:
        """Load the cookies now, hiding yt-dlp's cookie counter."""
        noprogress = self.params.get("noprogress")
        self.params["noprogress"] = not self.params.get("verbose")
        try:
            _ = self.cookiejar
        finally:
            self.params["noprogress"] = noprogress


class YtDlpService:
    """Thin wrapper around yt-dlp extraction and download calls."""

    def __init__(
        self,
        url: str,
        path: str,
        ytdlp_args: Optional[List[str]] = None,
    ) -> None:
        self.url = url
        self.path = path
        self.ytdlp_args = list(ytdlp_args or [])

    @staticmethod
    def _parsed_options(ytdlp_args: List[str]) -> Dict[str, Any]:
        try:
            parsed = parse_options(JS_RUNTIME_ARGS + ytdlp_args)
        except optparse.OptParseError as error:
            raise InvalidInputError(option_error_message(error)) from error

        return dict(parsed.ydl_opts)

    @staticmethod
    def _apply_pyutube_defaults(options: Dict[str, Any]) -> Dict[str, Any]:
        if options.get("verbose"):
            options["quiet"] = False
            options["no_warnings"] = False
        else:
            options["quiet"] = True
            options["no_warnings"] = True

        # yt-dlp's CLI default hides failed downloads; only keep an explicit opt-in.
        if options.get("ignoreerrors") is not True:
            options["ignoreerrors"] = False

        return options

    def _base_options(self) -> Dict[str, Any]:
        options = self._parsed_options(self.ytdlp_args)
        return self._apply_pyutube_defaults(options)

    def extract_info(
        self,
        noplaylist: bool = True,
        extract_flat: bool = False,
    ) -> Dict[str, Any]:
        """Return yt-dlp metadata for the configured URL."""
        options = self._base_options()
        options.update(
            {
                "skip_download": True,
                "noplaylist": noplaylist,
                "ignoreerrors": False,
            }
        )
        if extract_flat:
            options["extract_flat"] = "in_playlist"

        logger.log(
            "YtDlpService.extract_info",
            {
                "url": self.url,
                "noplaylist": noplaylist,
                "extract_flat": extract_flat,
            },
        )
        with QuietYoutubeDL(options) as ydl:
            ydl.load_cookies()
            return ydl.extract_info(self.url, download=False)

    def _download_options(
        self,
        output_stem: str,
        *,
        format_selector: str,
        merge_output_format: Optional[str] = None,
        postprocessors: Optional[List[Dict[str, Any]]] = None,
        extra_options: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        options = self._base_options()
        options.update(
            {
                "noplaylist": True,
                "outtmpl": {"default": output_stem + ".%(ext)s"},
            }
        )

        if extra_options:
            options.update(extra_options)

        if "format" not in options or not options["format"]:
            options["format"] = format_selector

        if merge_output_format and not options.get("merge_output_format"):
            options["merge_output_format"] = merge_output_format

        # yt-dlp always adds its own postprocessors, so only skip duplicates.
        existing = options.get("postprocessors") or []
        codecs = {
            processor["key"]: processor.get("preferredcodec")
            for processor in postprocessors or []
        }
        for processor in existing:
            # A plain "-x" means "best", which would skip the MP3 conversion.
            if processor.get("preferredcodec") == "best" and codecs.get(processor["key"]):
                processor["preferredcodec"] = codecs[processor["key"]]
        existing_keys = {processor["key"] for processor in existing}
        options["postprocessors"] = [
            processor
            for processor in postprocessors or []
            if processor["key"] not in existing_keys
        ] + existing

        return options

    def _download(self, options: Dict[str, Any]) -> None:
        with QuietYoutubeDL(options) as ydl:
            ydl.load_cookies()
            try:
                failed = ydl.download([self.url])
            except MaxDownloadsReached:
                # Raised after the last allowed download has finished.
                return

            if failed:
                raise ydl.last_error or DownloadError("The download failed.")

    def download_video(self, output_path: str, format_id: str) -> None:
        """Download a selected video format and merge the best audio track."""
        os.makedirs(self.path, exist_ok=True)
        output_stem, _ = os.path.splitext(output_path)
        output_stem = os.path.join(self.path, output_stem)
        options = self._download_options(
            output_stem,
            format_selector=f"{format_id}+bestaudio/best",
            merge_output_format="mp4",
        )

        logger.log(
            "YtDlpService.download_video",
            {
                "url": self.url,
                "output_path": output_path,
                "format_id": format_id,
                "path": self.path,
            },
        )
        self._download(options)

    def download_audio(self, output_path: str, audio_format: str) -> None:
        """Download the best audio track and transcode it to the target format."""
        os.makedirs(self.path, exist_ok=True)
        output_stem, _ = os.path.splitext(output_path)
        output_stem = os.path.join(self.path, output_stem)
        options = self._download_options(
            output_stem,
            format_selector="bestaudio/best",
            postprocessors=[
                {
                    "key": "FFmpegExtractAudio",
                    "preferredcodec": audio_format,
                }
            ],
        )

        logger.log(
            "YtDlpService.download_audio",
            {
                "url": self.url,
                "output_path": output_path,
                "audio_format": audio_format,
                "path": self.path,
            },
        )
        self._download(options)
