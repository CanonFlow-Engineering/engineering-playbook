"""Coordinate one local review without opening services or running agent commands."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
from secrets import token_hex

from .domain.coordination import Dispatch, Phase, Prepare, Reconcile, Refusal, Report, Run, advance
from .domain.handoff import Status, Verdict, review
from .packet import (
    MAX_PACKET, _object, _text, _unique_fields, observe_receipts, parse_candidate, decode_packet,
)
from .queue_store import (
    commit, decode, deliver, document, incomplete, load_file, locked, replay, restore, view,
)


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="playbook-review", description=__doc__)
    root.add_argument("queue", type=Path, help="new private folder for one Forgejo issue")
    actions = root.add_subparsers(dest="action", required=True)
    start = actions.add_parser("prepare", help="cross-check a local Forgejo and Multica brief")
    start.add_argument("brief", type=Path)
    start.add_argument("--candidate", required=True, help="independent owner/name@commit")
    start.add_argument("--after", help="previous request when replacing a candidate")
    for name in ("dispatch", "block", "resume", "reconcile"):
        command = actions.add_parser(name, allow_abbrev=False)
        command.add_argument("request")
        command.add_argument("worker")
        if name != "dispatch":
            command.add_argument("sequence", type=int)
        if name == "reconcile":
            command.add_argument("--confirmed-unsent", action="store_true", required=True,
                                 help="operator verified that no reviewer submission occurred")
            command.add_argument("--evidence", type=Path, required=True, help="private reconciliation record")
        if name == "block":
            command.add_argument("reason", choices=("access", "decision", "evidence", "dependency"))
    actions.add_parser("status")
    actions.add_parser("history")
    actions.add_parser("report").add_argument("response", type=Path)
    verify = actions.add_parser("verify")
    verify.add_argument("request")
    verify.add_argument("response", type=Path)
    verify.add_argument("packet", type=Path)
    verify.add_argument("--candidate", required=True)
    verify.add_argument("--profile", choices=("change", "release"), required=True)
    return root


def incoming(args: argparse.Namespace) -> dict[str, object]:
    if args.action == "prepare":
        return dict(action="prepare", request=token_hex(16), previous=args.after,
                    candidate=args.candidate, brief=document(args.brief))
    if args.action == "reconcile":
        proof = load_file(args.evidence)
        if not proof.strip():
            raise ValueError("empty reconciliation record")
        return dict(action="reconcile", request=args.request, worker=args.worker,
                    sequence=args.sequence, confirmedUnsent=args.confirmed_unsent,
                    evidenceSha256=sha256(proof).hexdigest())
    if args.action == "report":
        content = load_file(args.response)
        fields = _object(json.loads(content.decode(), object_pairs_hook=_unique_fields),
                         {"request", "worker", "reviewer", "verdict", "packetSha256", "message"},
                         "response")
        _text(fields.pop("message"), "message")
        return dict(fields, action="report", reviewSha256=sha256(content).hexdigest())
    return {k: v for k, v in vars(args).items() if k != "queue"}


def verify(args: argparse.Namespace, run: Run, history: list[object]) -> tuple[int, object]:
    report = run.report
    candidate = parse_candidate(args.candidate)
    if (run.phase != Phase.REPORTED or report is None or report.verdict != Verdict.PASS
            or run.request != args.request or candidate != run.brief.candidate
            or args.profile != run.brief.profile):
        return 1, {"status": "held", "error": "no-current-pass"}
    if any(isinstance(e, dict) and e.get("action") == "report"
           and e.get("packetSha256") == report.packet_sha256
           and e.get("request") != run.request for e in history):
        return 1, {"status": "held", "error": "prior-packet"}
    content = load_file(args.packet, MAX_PACKET)
    if (sha256(load_file(args.response)).hexdigest() != report.review_sha256
            or sha256(content).hexdigest() != report.packet_sha256):
        return 1, {"status": "held", "error": "changed-evidence"}
    packet = decode_packet(content)
    request, _, intent = packet.intent.partition(" ")
    if request != run.request or not intent.strip():
        return 1, {"status": "held", "error": "different-request"}
    if packet.issue != run.brief.issue:
        return 1, {"status": "held", "error": "different-issue"}
    result = review(packet, candidate, run.brief.profile, observe_receipts(args.packet, packet))
    if (load_file(args.packet, MAX_PACKET) != content
            or sha256(load_file(args.response)).hexdigest() != report.review_sha256):
        return 1, {"status": "held", "error": "changed-evidence"}
    return (0 if result.status == Status.READY else 1), {
        "status": result.status, "request": run.request, "problems": result.problems,
        "checks": [{"check": check.check, "problems": check.problems,
                    "verdict": check.receipt.verdict if check.receipt else None}
                   for check in result.checks],
    }


def execute(args: argparse.Namespace) -> tuple[int, object]:
    root = args.queue
    if args.action in {"status", "history", "verify"}:
        with locked(root, False):
            events, current, _ = replay(root, require_delivery=args.action == "verify")
            if args.action == "verify":
                return verify(args, current, events)
            if args.action == "history":
                return 0, events
            return 0, view(current)
    raw = incoming(args)
    event = decode(raw)
    if isinstance(event, Prepare):
        initial = event.previous is None
        if initial:
            validation = advance(None, event)
            if isinstance(validation, Refusal):
                return 1, {"error": validation.error}
    else:
        initial = False
    with locked(root, initial) as fresh:
        run: Run | None = None
        history: list[object] = []
        assignment: Run | None = None
        if not fresh:
            history, run, assignment = replay(root, require_delivery=isinstance(event, Report))
            if isinstance(event, Prepare) and any(
                isinstance(e, dict) and e.get("request") == event.request for e in history
            ):
                return 1, {"error": "request-collision"}
        update = advance(run, event)
        if isinstance(update, Refusal):
            return 1, {"error": update.error}
        events = history + [raw]
        if isinstance(event, Reconcile):
            if assignment is None or not incomplete(root, assignment):
                return 1, {"error": "assignment-already-complete"}
            commit(root, events, update)
            restore(root, assignment, update.sequence)
        else:
            commit(root, events, update)
            if isinstance(event, Dispatch):
                deliver(root, update)
        return (1 if update.phase == Phase.CONFLICT else 0), view(update)


def main(arguments: list[str] | None = None) -> int:
    args = parser().parse_args(arguments)
    try:
        code, payload = execute(args)
    except (ValueError, OSError, RecursionError):
        code, payload = 2, {"status": "held", "error": "invalid-input-or-store", "next": "inspect"}
    print(json.dumps(payload, sort_keys=True))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
