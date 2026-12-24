"""Read and bind a local packet to its retained evidence files."""

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
from urllib.parse import urlsplit

from .domain.handoff import Artifact, Candidate, Check, ObservedReceipt, Packet, Receipt, Verdict

MAX_PACKET = 256 * 1024
MAX_RECEIPT = 16 * 1024 * 1024


def _unique_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON field {key}")
        result[key] = value
    return result


def _object(raw: object, fields: set[str], label: str) -> dict[str, object]:
    if not isinstance(raw, dict) or set(raw) != fields:
        raise ValueError(f"{label} requires fields {', '.join(sorted(fields))}")
    return raw


def _text(raw: object, label: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise ValueError(f"{label} must be nonblank text")
    return raw


def _candidate(raw: object) -> Candidate:
    fields = _object(raw, {"repository", "revision"}, "candidate")
    repository = _text(fields["repository"], "repository")
    revision = _text(fields["revision"], "revision")
    if (
        not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repository)
        or any(part in {".", ".."} for part in repository.split("/"))
    ):
        raise ValueError("repository must have the form owner/name")
    if not re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", revision):
        raise ValueError("revision must be a full lowercase Git object ID")
    return Candidate(repository, revision)


def parse_candidate(text: str) -> Candidate:
    repository, separator, revision = text.rpartition("@")
    if not separator:
        raise ValueError("expected candidate must have the form owner/name@revision")
    return _candidate({"repository": repository, "revision": revision})


def _receipt(raw: object) -> Receipt:
    fields = _object(
        raw,
        {"check", "candidate", "producer", "scope", "command", "verdict", "path", "sha256"},
        "receipt",
    )
    path = _text(fields["path"], "receipt path")
    relative = PurePosixPath(path)
    if (
        relative.is_absolute()
        or not relative.parts
        or ".." in relative.parts
        or "\\" in path
        or ":" in path
        or "\x00" in path
    ):
        raise ValueError("receipt path must be relative to the packet directory")
    digest = _text(fields["sha256"], "receipt sha256")
    if not re.fullmatch(r"[0-9a-f]{64}", digest):
        raise ValueError("receipt sha256 must be 64 lowercase hexadecimal characters")
    return Receipt(
        Check(_text(fields["check"], "check")),
        _candidate(fields["candidate"]),
        _text(fields["producer"], "producer"),
        _text(fields["scope"], "scope"),
        _text(fields["command"], "command"),
        Verdict(_text(fields["verdict"], "verdict")),
        path,
        digest,
    )


def read_packet(path: Path) -> Packet:
    if not path.is_file():
        raise ValueError("packet must be a regular file")
    with path.open("rb") as stream:
        data = stream.read(MAX_PACKET + 1)
    return decode_packet(data)


def decode_packet(data: bytes) -> Packet:
    if len(data) > MAX_PACKET:
        raise ValueError("packet exceeds 256 KiB")
    fields = _object(
        json.loads(data.decode("utf-8"), object_pairs_hook=_unique_fields),
        {"schemaVersion", "issue", "intent", "candidate", "receipts"},
        "packet",
    )
    if type(fields["schemaVersion"]) is not int or fields["schemaVersion"] != 1:
        raise ValueError("packet requires schemaVersion 1")
    issue = _text(fields["issue"], "issue")
    url = urlsplit(issue)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username is not None:
        raise ValueError("issue must be an HTTP(S) URL without credentials")
    raw = fields["receipts"]
    if not isinstance(raw, list) or len(raw) > len(Check):
        raise ValueError("receipts must be a list with at most one entry per check")
    receipts = tuple(_receipt(entry) for entry in raw)
    if len({receipt.check for receipt in receipts}) != len(receipts):
        raise ValueError("multiple receipts for the same check")
    return Packet(issue, _text(fields["intent"], "intent"), _candidate(fields["candidate"]), receipts)


def _observe(root: Path, receipt: Receipt) -> Artifact:
    try:
        target = (root / receipt.path).resolve(strict=True)
        if not target.is_relative_to(root):
            return Artifact.OUTSIDE_PACKET
        if not target.is_file():
            return Artifact.UNAVAILABLE
        with target.open("rb") as stream:
            data = stream.read(MAX_RECEIPT + 1)
    except FileNotFoundError:
        return Artifact.MISSING
    except OSError:
        return Artifact.UNAVAILABLE
    if not data or len(data) > MAX_RECEIPT:
        return Artifact.UNAVAILABLE
    if hashlib.sha256(data).hexdigest() != receipt.sha256:
        return Artifact.CHANGED
    return Artifact.MATCHES


def observe_receipts(path: Path, packet: Packet) -> tuple[ObservedReceipt, ...]:
    root = path.parent.resolve(strict=True)
    return tuple(ObservedReceipt(receipt, _observe(root, receipt)) for receipt in packet.receipts)
