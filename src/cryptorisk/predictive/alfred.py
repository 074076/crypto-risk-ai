"""Exact ALFRED request and complete-vintage admission for local research."""

import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

from cryptorisk.macro.registry import ALFRED_URL
from cryptorisk.macro.sources import EARLIEST_VINTAGE, LATEST_VINTAGE, MAX_BYTES, MAX_ROWS

SERIES = ("CPIAUCSL", "UNRATE", "DFII10", "WALCL", "WDTGAL", "RRPONTSYD")


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class AlfredError(ValueError):
    def __init__(self, message, *, status=None, retry_after=None):
        super().__init__(message)
        self.status, self.retry_after = status, retry_after


def download_vintages(series, key, *, opener=None):
    if series not in SERIES or not isinstance(key, str) or not re.fullmatch(r"[a-z0-9]{32}", key):
        raise AlfredError("ALFRED requires an approved series and a valid local FRED API key")
    params = {
        "series_id": series,
        "api_key": key,
        "realtime_start": EARLIEST_VINTAGE,
        "realtime_end": LATEST_VINTAGE,
        "units": "lin",
        "output_type": 1,
        "file_type": "json",
        "limit": MAX_ROWS,
    }
    # Keep authentication out of the shared HTTP request logger and all saved manifests.
    request = Request(
        f"{ALFRED_URL}?{urlencode(params)}",
        headers={
            "User-Agent": "CryptoRiskAI/0.1",
            "Accept-Encoding": "identity",
        },
    )
    client = opener or build_opener(NoRedirect())
    try:
        with client.open(request, timeout=20) as response:
            if response.headers.get("Content-Encoding", "identity") != "identity":
                raise AlfredError("Unsupported ALFRED response encoding")
            body = response.read(MAX_BYTES + 1)
    except HTTPError as exc:
        code = exc.code
        message = {
            400: "ALFRED rejected the credentials or request",
            401: "ALFRED authentication failed",
            403: "ALFRED access denied",
            429: "ALFRED rate limited the request",
        }.get(code, f"ALFRED HTTP {code}")
        raise AlfredError(
            message, status=code, retry_after=exc.headers.get("Retry-After")
        ) from None
    except (URLError, OSError):
        raise AlfredError("ALFRED connection unavailable or blocked") from None
    if len(body) > MAX_BYTES:
        raise AlfredError("ALFRED response exceeds the complete-vintage input budget")
    try:
        # Preserve original nested bytes so the existing parser can reject duplicate keys.
        json.loads(body)
    except (ValueError, UnicodeError, RecursionError):
        raise AlfredError("ALFRED returned invalid JSON") from None
    wrapped = b'{"series_id":' + json.dumps(series).encode() + b',"response":' + body + b"}"
    if len(wrapped) > MAX_BYTES:
        raise AlfredError("ALFRED wrapped response exceeds the production parser budget")
    return wrapped
