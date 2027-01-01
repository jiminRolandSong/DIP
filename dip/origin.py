"""Shared HTTPS authority validation."""

import re


def hostname(value: str) -> str:
    if len(value) > 253 or not all(
        re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", part)
        for part in value.split(".")
    ):
        raise ValueError("invalid DNS name")
    return value


def destination(url: str) -> tuple[str, int]:
    match = re.fullmatch(r"https://([a-z0-9.-]+)(?::([1-9][0-9]{0,4}))?/?", url)
    if not match or int(match[2] or 443) > 65535:
        raise ValueError("expected an HTTPS origin")
    return hostname(match[1]), int(match[2] or 443)


WORKSPACE_HOST = "app.dipcloud.dev"
DEMO_HOST = "dip-ingress.dip-staging-741e6515.workers.dev"


def public_host(value: str) -> str:
    host = hostname(value)
    if (
        host == DEMO_HOST
        or host == "dipcloud.dev"
        or (host.endswith(".dipcloud.dev") and host != WORKSPACE_HOST)
        or not re.fullmatch(r".+\.[a-z]{2,63}", host)
        or host.endswith((".internal", ".localhost", ".local"))
    ):
        raise ValueError("Expected a public DNS hostname")
    return host
