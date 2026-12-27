"""Tests for yt-dlp option handling and CLI error output."""

import io
import os
from unittest.mock import patch

import pytest
from typer.testing import CliRunner
from yt_dlp.utils import DownloadError, ExtractorError

from pyutube.cli import app, split_arguments
from pyutube.core.exceptions import InvalidInputError
from pyutube.services.YtDlpService import QuietYoutubeDL, YtDlpService
from pyutube.ui import error_console

URL = "https://www.youtube.com/watch?v=FjMDADR6UX0"
MP3 = {"key": "FFmpegExtractAudio", "preferredcodec": "mp3"}


def options_for(*args):
    return YtDlpService(URL, "", list(args))._base_options()


def audio_processors(*args):
    options = YtDlpService(URL, "", list(args))._download_options(
        "song", format_selector="bestaudio", postprocessors=[MP3]
    )
    return [p for p in options["postprocessors"] if p["key"] == "FFmpegExtractAudio"]


def run_cli(*args, error=None):
    buffer = io.StringIO()
    with (
        patch.object(error_console, "_file", buffer),
        patch("pyutube.cli.UpdateChecker"),
        patch("pyutube.cli.clear"),
        patch("pyutube.cli.check_internet_connection", return_value=True),
        patch.object(QuietYoutubeDL, "extract_info", side_effect=error),
    ):
        result = CliRunner().invoke(app, [URL, "-f", *args])
    return result.exit_code, " ".join(buffer.getvalue().split())


def test_installed_js_runtimes_are_enabled_and_can_be_overridden():
    assert set(options_for()["js_runtimes"]) == {"deno", "node", "bun", "quickjs"}
    assert set(options_for("--no-js-runtimes", "--js-runtimes", "bun")["js_runtimes"]) == {"bun"}


def test_download_errors_are_only_ignored_on_request():
    assert options_for("--retries", "3")["ignoreerrors"] is False
    assert options_for("--ignore-errors")["ignoreerrors"] is True


def test_mp3_conversion_survives_forwarded_options():
    assert audio_processors("--retries", "3") == [MP3]
    assert audio_processors() == [MP3]


def test_user_audio_format_wins_over_mp3():
    (processor,) = audio_processors("-x", "--audio-format", "flac")
    assert processor["preferredcodec"] == "flac"


def test_invalid_option_raises_input_error():
    with pytest.raises(InvalidInputError, match="no such option: --nope"):
        options_for("--nope")


def test_cli_cookies_without_value_shows_short_message():
    exit_code, output = run_cli("--cookies")
    assert exit_code == 1
    assert "--cookies option requires 1 argument" in output
    assert "--cookies-from-browser chrome" in output
    assert "Error Report" not in output


def test_cli_known_ytdlp_error_shows_message_and_hint():
    error = DownloadError("\x1b[0;31mERROR:\x1b[0m [youtube] abc: The page needs to be reloaded.")
    exit_code, output = run_cli(error=error)
    assert exit_code == 1
    assert output.startswith("❗ [youtube] abc: The page needs to be reloaded.")
    assert 'pip install --upgrade "yt-dlp[default,secretstorage]"' in output
    assert "Error Report" not in output


def test_cli_expected_error_has_no_bug_report():
    cause = ExtractorError("Private video", expected=True)
    _, output = run_cli(error=DownloadError("ERROR: Private video", (type(cause), cause, None)))
    assert output == "❗ Private video"


def test_cli_unknown_ytdlp_error_keeps_full_report():
    _, output = run_cli(error=DownloadError("ERROR: something odd"))
    assert "Error Report" in output


def test_ytdlp_messages_stay_out_of_the_terminal(capsys):
    with QuietYoutubeDL({"quiet": True}) as ydl:
        ydl.to_stderr("ERROR: hidden")
    assert "hidden" not in capsys.readouterr().err


def test_plain_extract_audio_still_converts_to_mp3():
    (processor,) = audio_processors("-x")
    assert processor["preferredcodec"] == "mp3"


def test_split_arguments_keeps_every_forwarded_option():
    options = ["bun", "--js-runtimes", "node"]
    assert split_arguments("--js-runtimes", options) == (
        os.getcwd(),
        ["--js-runtimes", *options],
    )
    assert split_arguments("music", ["-4"]) == ("music", ["-4"])


@pytest.mark.parametrize(
    "args, path, forwarded",
    [
        (["--cookies-from-browser", "chrome"], None, ["--cookies-from-browser", "chrome"]),
        (["music", "--retries", "3"], "music", ["--retries", "3"]),
        (["music", "--", "-f", "18"], "music", ["-f", "18"]),
        (["--proxy", "http://p", "--", "--retries", "3"], None, ["--proxy", "http://p", "--retries", "3"]),
    ],
)
def test_cli_argument_forms(args, path, forwarded):
    with patch("pyutube.cli.DownloadService") as service:
        assert run_cli(*args)[0] == 0
    assert service.call_args.args[1] == (path or os.getcwd())
    assert service.call_args.kwargs["ytdlp_args"] == forwarded


@pytest.mark.parametrize("content", [None, "not a cookie file"])
def test_cookie_problems_show_short_message(tmp_path, content):
    args = ("--cookies-from-browser", f"firefox:{tmp_path}")
    if content:
        cookies = tmp_path / "cookies.txt"
        cookies.write_text(content)
        args = ("--cookies", str(cookies))
    exit_code, output = run_cli(*args)
    assert exit_code == 1
    assert "cookies" in output
    assert "Error Report" not in output


@pytest.mark.parametrize("args", [[], ["--ignore-errors"]])
def test_failed_download_always_raises(tmp_path, args):
    def fail(ydl, urls):
        ydl.report_error("HTTP Error 404")
        return ydl._download_retcode

    with patch.object(QuietYoutubeDL, "download", fail):
        with pytest.raises(DownloadError, match="404"):
            YtDlpService(URL, str(tmp_path), args).download_audio("song", "mp3")
