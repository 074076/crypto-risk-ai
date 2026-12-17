"""Tailscale Serve request checks for the isolated mobile companion."""

import re

IDENTITY_HEADER = "Tailscale-User-Login"
HOST_PATTERN = re.compile(r"[a-z0-9-]+\.[a-z0-9-]+\.ts\.net")


def valid_origin(origin):
    return origin.endswith(":8443") and bool(HOST_PATTERN.fullmatch(origin[:-5]))


def authorized(headers, operator, host):
    """Trust Serve's sanitized identity only at the configured private HTTPS origin."""
    return (
        bool(operator)
        and valid_origin(host)
        and headers.get_all("Host") == [host]
        and headers.get_all("Origin") == [f"https://{host}"]
        and headers.get_all(IDENTITY_HEADER) == [operator]
    )
