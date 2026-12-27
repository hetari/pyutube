"""Tests for the single and playlist download flows."""

from unittest.mock import MagicMock, patch

import pytest
from yt_dlp.utils import DownloadError

from pyutube.core.exceptions import DownloadCancelledError, PyutubeError
from pyutube.services.models import PlaylistDownloadPlan
from pyutube.services.PlaylistDownloadService import PlaylistDownloadService
from pyutube.services.SingleDownloadService import SingleDownloadService

VIDEO = {
    "title": "Song [/b] live",
    "formats": [
        {"format_id": "137", "vcodec": "avc1", "acodec": "none", "height": 1080},
        {"format_id": "140", "vcodec": "none", "acodec": "mp4a"},
    ],
}


def single_service(tmp_path, **kwargs):
    service = SingleDownloadService("url", str(tmp_path), "1080p", **kwargs)
    service.search_service = MagicMock()
    service.search_service.search_process.return_value = VIDEO
    service.backend = MagicMock()
    return service


def test_video_download_with_markup_in_title(tmp_path):
    service = single_service(tmp_path)
    service.download()
    service.backend.download_video.assert_called_once_with("Song [_b] live_1080p.mp4", "137")


def test_ordered_audio_download(tmp_path):
    service = single_service(tmp_path, is_audio=True, make_playlist_in_order=True)
    service.download(3)
    service.backend.download_audio.assert_called_once_with("3__Song [_b] live_audio.mp3", "mp3")


def run_playlist(errors):
    downloaders = [MagicMock(quality="720p") for _ in errors]
    for downloader, error in zip(downloaders, errors):
        downloader.download.side_effect = error
    factory = MagicMock(side_effect=downloaders)
    ids = [f"id{index}" for index in range(len(errors))]
    plan = PlaylistDownloadPlan(
        new_path="folder",
        is_audio=False,
        videos_selected=ids,
        make_in_order=False,
        playlist_videos=[(video_id, video_id) for video_id in ids],
    )
    with patch("pyutube.services.PlaylistDownloadService.PlaylistHandler") as handler:
        handler.return_value.process_playlist.return_value = plan
        try:
            PlaylistDownloadService(factory).download_playlist("url", "path", "")
        finally:
            qualities = [call.args[2] for call in factory.call_args_list]
    return qualities


def test_playlist_asks_quality_once():
    assert run_playlist([None, None, None]) == ["", "720p", "720p"]


def test_playlist_continues_after_failure_and_reports_it(capsys):
    with pytest.raises(PyutubeError, match="1 of 3 videos"):
        run_playlist([DownloadError("ERROR: HTTP Error 404"), None, None])


def test_playlist_stops_when_user_cancels():
    with pytest.raises(DownloadCancelledError):
        run_playlist([DownloadCancelledError(), None])
