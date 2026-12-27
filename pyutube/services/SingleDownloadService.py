"""Download a single YouTube video or audio stream."""

from typing import Optional

from rich.markup import escape

from pyutube.core.logger import logger
from pyutube.services.FileConflictResolver import FileConflictResolver
from pyutube.services.FileService import FileService
from pyutube.services.models import DownloadPreparation, FormatInfo, VideoInfo
from pyutube.services.StreamSelectionService import StreamSelectionService
from pyutube.services.VideoSearchService import VideoSearchService
from pyutube.services.YtDlpService import YtDlpService
from pyutube.ui import console


class SingleDownloadService:
    """Coordinate the full download flow for one video."""

    def __init__(
        self,
        url: str,
        path: str,
        quality: str,
        is_audio: bool = False,
        make_playlist_in_order: bool = False,
        ytdlp_args: Optional[list[str]] = None,
        search_service: Optional[VideoSearchService] = None,
        stream_selection_service: Optional[StreamSelectionService] = None,
        file_service: Optional[FileService] = None,
        conflict_resolver: Optional[FileConflictResolver] = None,
    ) -> None:
        self.url = url
        self.path = path
        self.quality = quality
        self.is_audio = is_audio
        self.audio_format = "mp3"
        self.make_playlist_in_order = make_playlist_in_order
        self.ytdlp_args = list(ytdlp_args or [])
        self.file_service = file_service or FileService()
        self.conflict_resolver = conflict_resolver or FileConflictResolver(
            self.file_service
        )
        self.search_service = search_service or VideoSearchService(
            self.url, self.ytdlp_args
        )
        self.stream_selection_service = stream_selection_service or StreamSelectionService(
            self.quality
        )
        self.backend = YtDlpService(self.url, self.path, self.ytdlp_args)

    def prepare_download(self) -> DownloadPreparation:
        """Resolve the current video metadata and its downloadable formats."""
        logger.log(
            "SingleDownloadService.prepare_download",
            {"url": self.url, "quality": self.quality, "is_audio": self.is_audio},
        )
        video_metadata = self.search_service.search_process()
        preparation = self.stream_selection_service.get_selected_stream(
            video_metadata,
            self.is_audio,
        )
        console.print(
            f"Title: {escape(preparation.video.get('title') or 'Unknown')}\n",
            style="info",
        )
        self.quality = preparation.quality
        return preparation

    def download(self, title_number: int = 0) -> None:
        """Download either audio only or the merged video package."""
        preparation = self.prepare_download()

        if self.is_audio:
            self.download_audio(preparation.video, preparation.video_audio, title_number)
            return

        video_stream = self.stream_selection_service.get_video_streams(
            self.quality, preparation.streams
        )
        self.download_video(preparation.video, video_stream, title_number)

    def _resolve_filename(
        self,
        video: VideoInfo,
        media: Optional[FormatInfo],
        is_audio: bool,
        title_number: int,
    ) -> Optional[str]:
        """Return the filename to write, or None when the user skips the file."""
        title = video.get("title") or video.get("fulltitle") or video.get("id") or ""
        filename = self.file_service.generate_filename(media, is_audio=is_audio, title=title)
        if self.make_playlist_in_order:
            filename = f"{title_number}__{filename}"

        return self.conflict_resolver.resolve(video, filename, self.path, is_audio)

    def download_audio(
        self,
        video: VideoInfo,
        video_audio: Optional[FormatInfo],
        title_number: int = 0,
    ) -> None:
        """Download the audio stream for a video."""
        filename = self._resolve_filename(video, video_audio, True, title_number)
        if filename is None:
            return

        logger.log(
            "SingleDownloadService.download_audio",
            {"audio_filename": filename, "audio_format": self.audio_format, "path": self.path},
        )
        console.print("⏳ Downloading the audio...", style="info")
        self.backend.download_audio(filename, self.audio_format)
        console.print("✅ Download completed", style="success")

    def download_video(
        self,
        video: VideoInfo,
        video_stream: FormatInfo,
        title_number: int = 0,
    ) -> None:
        """Download the selected video format and let yt-dlp merge audio."""
        filename = self._resolve_filename(video, video_stream, False, title_number)
        if filename is None:
            return

        format_id = str(video_stream.get("format_id") or "")
        logger.log(
            "SingleDownloadService.download_video",
            {"video_filename": filename, "format_id": format_id, "path": self.path},
        )
        console.print("⏳ Downloading the video...", style="info")
        self.backend.download_video(filename, format_id)
        console.print("✅ Download completed", style="success")
