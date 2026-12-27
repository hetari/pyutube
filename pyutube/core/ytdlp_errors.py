"""Turn yt-dlp failures into short, actionable messages."""

import optparse
import re
from typing import Optional, Union

from yt_dlp.cookies import CookieLoadError
from yt_dlp.networking.exceptions import RequestError
from yt_dlp.utils import ExtractorError, YoutubeDLError

_ANSI_PATTERN = re.compile(r"\x1b\[[0-9;]*m")
_ERROR_PREFIX_PATTERN = re.compile(r"^ERROR:\s*")

YTDLP_UPDATE_COMMAND = 'pip install --upgrade "yt-dlp[default,secretstorage]"'

_UPDATE_HINT = (
    "YouTube changes often and an outdated yt-dlp stops working. "
    f"Update it with: {YTDLP_UPDATE_COMMAND}"
)
_COOKIES_HINT = (
    "Pass the cookies of a browser where you are logged into YouTube, "
    "e.g. --cookies-from-browser chrome"
)
_NETWORK_HINT = "Check your connection, or try again with a VPN."

# Checked in order; the first matching fragment wins.
_HINTS = (
    ("page needs to be reloaded", _UPDATE_HINT),
    ("not a bot", _COOKIES_HINT),
    ("sign in to confirm your age", _COOKIES_HINT),
    ("requested format is not available", _UPDATE_HINT),
    ("http error 403", _UPDATE_HINT),
    ("timed out", _NETWORK_HINT),
    ("unreachable", _NETWORK_HINT),
    ("failed to resolve", _NETWORK_HINT),
    ("connection", _NETWORK_HINT),
)


def clean_message(error: Union[Exception, str]) -> str:
    """Return the yt-dlp message without colors or the 'ERROR:' prefix."""
    return _ERROR_PREFIX_PATTERN.sub("", _ANSI_PATTERN.sub("", str(error))).strip()


def hint_for(message: str) -> Optional[str]:
    """Return advice for a known yt-dlp failure."""
    lowered = message.lower()
    return next((hint for fragment, hint in _HINTS if fragment in lowered), None)


def is_expected(error: BaseException) -> bool:
    """Return True for normal failures, such as a private video or an HTTP error."""
    pending: list[Optional[BaseException]] = [error]
    seen: set[int] = set()
    while pending:
        current = pending.pop()
        if current is None or id(current) in seen:
            continue

        seen.add(id(current))
        if isinstance(current, (CookieLoadError, RequestError)):
            return True
        if isinstance(current, ExtractorError) and current.expected:
            return True

        # yt-dlp keeps the original error in exc_info or in the exception chain.
        exc_info = getattr(current, "exc_info", None)
        pending += [exc_info[1] if exc_info else None, current.__cause__, current.__context__]

    return False


def describe_error(error: YoutubeDLError) -> Optional[str]:
    """Return a short description, or None when the error needs a full report."""
    message = clean_message(error)
    hint = hint_for(message)
    if hint:
        return f"{message}\n💡 {hint}"

    return message if is_expected(error) else None


def option_error_message(error: optparse.OptParseError) -> str:
    """Return the reason yt-dlp rejected its options, without the usage text."""
    reason = str(error).strip().rsplit("error: ", 1)[-1]
    message = f"Invalid yt-dlp option: {reason}"
    if reason.startswith("--cookies option"):
        message += (
            "\n💡 Use --cookies-from-browser chrome to read your browser cookies, "
            "or --cookies cookies.txt to use an exported file."
        )
    return message
