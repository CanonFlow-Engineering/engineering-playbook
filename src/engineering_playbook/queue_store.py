"""Linux local owner storage. Serialize changes before handing work to any operator."""

from contextlib import contextmanager
from fcntl import LOCK_EX, flock
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile
from typing import Iterator

from .domain.coordination import (
    Block, Brief, Dispatch, Event, Phase, Prepare, Reason, Reconcile, Refusal, Report, Resume, Run, advance,
)
from .domain.handoff import Candidate, Profile, Verdict
from .packet import _object, _text, _unique_fields, parse_candidate

MAX_JOURNAL = 1024 * 1024
TOKEN = r"[a-z][a-z0-9-]{0,39}"
KEY = r"[0-9a-f]{32}"
HASH = r"[0-9a-f]{64}"
FORGE = r"http://(?:localhost|127\.0\.0\.1):3000"
MULTICA = r"http://(?:localhost|127\.0\.0\.1):3002/canonflow-engineering/issues/[A-Z][A-Z0-9]{0,15}-[1-9][0-9]{0,8}"


def canonical(data: object) -> bytes:
    return json.dumps(data, sort_keys=True, allow_nan=False, separators=(",", ":")).encode()


def matched(raw: object, pattern: str) -> str:
    if not isinstance(raw, str) or not re.fullmatch(pattern, raw):
        raise ValueError("invalid identifier")
    return raw


def load_file(path: Path, limit: int = 65536) -> bytes:
    if path.resolve(strict=True) != path.absolute() or not path.is_file():
        raise ValueError("expected a regular local file")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError("not regular")
        raw = stream.read(limit + 1)
    if not raw or len(raw) > limit:
        raise ValueError("empty or oversized file")
    return raw


def document(path: Path, limit: int = 65536) -> object:
    return json.loads(load_file(path, limit).decode("utf-8"), object_pairs_hook=_unique_fields)


def decode_brief(raw: object, candidate: Candidate) -> Brief:
    fields = _object(raw, {"issue", "pull", "head", "multica", "linkedPull", "decision",
                           "author", "reviewer", "profile"}, "brief")
    if len(candidate.repository) > 201:
        raise ValueError("repository too long")
    base = FORGE + "/" + re.escape(candidate.repository)
    issue = matched(fields["issue"], base + r"/issues/[1-9][0-9]{0,8}")
    host = issue.split("/")[2]
    pull = matched(fields["pull"], re.escape("http://" + host + "/" + candidate.repository)
                   + r"/pulls/[1-9][0-9]{0,8}")
    if fields["head"] != candidate.revision or fields["linkedPull"] != pull:
        raise ValueError("cross-link or head mismatch")
    return Brief(candidate, issue, pull, matched(fields["multica"], MULTICA),
                 matched(fields["decision"], TOKEN), matched(fields["author"], TOKEN),
                 matched(fields["reviewer"], "kimi|codex"), Profile(_text(fields["profile"], "profile")))


def decode(raw: object) -> Event:
    if not isinstance(raw, dict):
        raise ValueError("invalid event")
    key = matched(raw.get("request"), KEY)
    if raw.get("action") == "prepare":
        data = _object(raw, {"action", "request", "candidate", "brief", "previous"}, "prepare")
        candidate = parse_candidate(_text(data["candidate"], "candidate"))
        previous = data["previous"]
        return Prepare(key, None if previous is None else matched(previous, KEY),
                       decode_brief(data["brief"], candidate))
    worker = matched(raw.get("worker"), TOKEN)
    common = {"action", "request", "worker"}
    if raw.get("action") == "dispatch":
        _object(raw, common, "dispatch")
        return Dispatch(key, worker)
    if raw.get("action") == "report":
        _object(raw, common | {"reviewer", "verdict", "packetSha256", "reviewSha256"}, "report")
        return Report(key, worker, matched(raw["reviewer"], "kimi|codex"),
                      Verdict(_text(raw["verdict"], "verdict")),
                      matched(raw["packetSha256"], HASH), matched(raw["reviewSha256"], HASH))
    sequence = raw.get("sequence")
    if type(sequence) is not int or sequence < 1:
        raise ValueError("invalid sequence")
    if raw.get("action") == "reconcile":
        _object(raw, common | {"sequence", "confirmedUnsent", "evidenceSha256"}, "reconcile")
        if raw["confirmedUnsent"] is not True:
            raise ValueError("unconfirmed reservation")
        return Reconcile(key, worker, sequence, matched(raw["evidenceSha256"], HASH))
    if raw.get("action") == "block":
        _object(raw, common | {"sequence", "reason"}, "block")
        return Block(key, worker, Reason(_text(raw["reason"], "reason")), sequence)
    if raw.get("action") == "resume":
        _object(raw, common | {"sequence"}, "resume")
        return Resume(key, worker, sequence)
    raise ValueError("unknown action")


def view(run: Run) -> dict[str, object]:
    brief = run.brief
    return {
        "request": run.request, "generation": run.generation, "sequence": run.sequence,
        "repository": brief.candidate.repository, "revision": brief.candidate.revision,
        "issue": int(brief.issue.rsplit("/", 1)[1]), "pull": int(brief.pull.rsplit("/", 1)[1]),
        "card": brief.multica.rsplit("/", 1)[1], "reviewer": brief.reviewer,
        "decision": brief.decision, "profile": brief.profile, "worker": run.worker,
        "state": run.phase, "blocker": run.blocker, "next": run.next_action,
        "verdict": run.report.verdict if run.report and run.phase == Phase.REPORTED else None,
    }


def snapshot(events: list[object], run: Run) -> bytes:
    payload = {"version": 1, "events": events, "view": view(run)}
    return canonical(dict(payload, sha256=sha256(canonical(payload)).hexdigest()))


def check_assignment(root: Path, dispatched: Run) -> None:
    inbox = root / dispatched.request
    path = inbox / "assignment.json"
    for target, mode in ((inbox, 0o500), (path, 0o400)):
        info = target.lstat()
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != mode:
            raise ValueError("unexpected assignment permissions")
    if load_file(path) != canonical(view(dispatched)):
        raise ValueError("assignment mismatch")


def replay(root: Path, require_delivery: bool = False) -> tuple[list[object], Run, Run | None]:
    raw = load_file(root / "state.json", MAX_JOURNAL)
    data = _object(json.loads(raw.decode(), object_pairs_hook=_unique_fields),
                   {"version", "events", "view", "sha256"}, "snapshot")
    events = data["events"]
    if not isinstance(events, list) or not events:
        raise ValueError("empty history")
    seen: set[str] = set()
    run: Run | None = None
    assignment: Run | None = None
    for raw_event in events:
        event = decode(raw_event)
        if isinstance(event, Prepare):
            if event.request in seen:
                raise ValueError("repeated request")
            seen.add(event.request)
            assignment = None
        result = advance(run, event)
        if isinstance(result, Refusal):
            raise ValueError(result.error)
        run = result
        if isinstance(event, Dispatch):
            assignment = run
    if require_delivery and assignment is not None:
        check_assignment(root, assignment)
    if run is None or snapshot(events, run) != raw:
        raise ValueError("inconsistent journal")
    return events, run, assignment


@contextmanager
def locked(root: Path, create: bool) -> Iterator[bool]:
    if root.resolve() != root.absolute():
        raise ValueError("use a direct path")
    fresh = False
    if create:
        try:
            root.mkdir(mode=0o700)
            fresh = True
        except FileExistsError:
            pass
    fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise ValueError("private owner directory required")
        flock(fd, LOCK_EX)
        if not os.path.samestat(info, root.stat(follow_symlinks=False)):
            raise ValueError("directory replaced")
        if fresh:
            sync_directory(root.parent)
        yield fresh
    finally:
        os.close(fd)


def sync_directory(folder: Path) -> None:
    directory = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)


def commit(root: Path, events: list[object], run: Run) -> None:
    raw = snapshot(events, run)
    if len(raw) > MAX_JOURNAL:
        raise ValueError("journal full")
    with NamedTemporaryFile(dir=root, delete=False) as out:
        pending = Path(out.name)
        try:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
            os.replace(pending, root / "state.json")
            sync_directory(root)
        finally:
            pending.unlink(missing_ok=True)


def incomplete(root: Path, original: Run) -> bool:
    """Only an absent or recognizably unfinished local delivery can be restored."""
    inbox = root / original.request
    try:
        info = inbox.lstat()
    except FileNotFoundError:
        return True
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise ValueError("invalid inbox")
    if stat.S_IMODE(info.st_mode) == 0o500:
        check_assignment(root, original)
        return False
    if stat.S_IMODE(info.st_mode) != 0o700:
        raise ValueError("unknown inbox permissions")
    entries = list(inbox.iterdir())
    if not entries:
        return True
    path = inbox / "assignment.json"
    if entries != [path]:
        raise ValueError("unexpected inbox contents")
    entry = path.lstat()
    if (not stat.S_ISREG(entry.st_mode) or entry.st_nlink != 1 or entry.st_uid != os.getuid()
            or stat.S_IMODE(entry.st_mode) not in (0o400, 0o600)):
        raise ValueError("unexpected partial assignment")
    if entry.st_size and not canonical(view(original)).startswith(load_file(path)):
        raise ValueError("damaged assignment")
    return True


def restore(root: Path, original: Run, sequence: int) -> None:
    # Preserve any interrupted delivery. Recreate only the original claim.
    inbox = root / original.request
    saved = root / f"incomplete-{original.request}-{sequence}"
    if not incomplete(root, original) or os.path.lexists(saved):
        raise ValueError("cannot restore")
    if os.path.lexists(inbox):
        inbox.rename(saved)
        sync_directory(root)
    deliver(root, original)


def deliver(root: Path, run: Run) -> None:
    # The reservation is already durable. Interruption here must never cause a second grant.
    inbox = root / run.request
    inbox.mkdir(mode=0o700)
    # Interruption before fchmod must leave a recognizable private file even under umask 022.
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | os.O_NOFOLLOW
    fd = os.open(inbox / "assignment.json", flags, 0o600)
    with os.fdopen(fd, "wb") as assignment:
        os.fchmod(assignment.fileno(), 0o400)
        assignment.write(canonical(view(run)))
        assignment.flush()
        os.fsync(assignment.fileno())
    inbox.chmod(0o500)
    sync_directory(inbox)
    sync_directory(root)
