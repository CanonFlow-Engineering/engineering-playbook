"""Translate WebKit requests and desktop settings into navigation inputs."""

from urllib.parse import SplitResult, urlsplit, urlunsplit

from domain.workspace import Address


def split_uri(uri: str) -> SplitResult | None:
    if "\\" in uri or uri != uri.strip() or any(ord(character) < 32 or ord(character) == 127 for character in uri):
        return None
    try:
        parts = urlsplit(uri)
        if parts.username is not None or parts.password is not None or parts.port == 0:
            return None
        return parts
    except ValueError:
        return None


def web_origin(parts: SplitResult | None) -> str | None:
    if parts is None or parts.scheme not in ("http", "https") or not parts.hostname:
        return None
    return f"{parts.scheme}://{parts.netloc.lower()}"


def configured_origin(value: object, key: str) -> str:
    if not isinstance(value, str):
        raise ValueError(f"{key} requires an HTTP or HTTPS origin.")
    parts = split_uri(value)
    origin = web_origin(parts)
    if parts is None or origin is None or parts.path not in ("", "/") or parts.query or parts.fragment:
        raise ValueError(f"{key} requires an origin such as http://localhost:3000.")
    return origin


def parse_address(uri: str) -> Address | None:
    parts = split_uri(uri)
    if parts is None:
        return None
    if parts.scheme == "file" and not parts.netloc:
        return Address(uri, None, parts.path, "", parts._replace(query="", fragment="").geturl())
    origin = web_origin(parts)
    if origin is None:
        return None
    suffix = urlunsplit(("", "", parts.path, parts.query, parts.fragment))
    return Address(uri, origin, parts.path, suffix, None)
