import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys

from .domain.handoff import CheckResult, Profile, Status, review
from .packet import observe_receipts, parse_candidate, read_packet


def _check_json(result: CheckResult) -> dict[str, object]:
    receipt = result.receipt
    return {
        "check": result.check.value,
        "verdict": receipt.verdict.value if receipt else None,
        "receipt": asdict(receipt) if receipt else None,
        "problems": result.problems,
    }


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="engineering-playbook")
    parser.add_argument("packet", type=Path, help="review packet JSON")
    parser.add_argument("--candidate", required=True, help="expected owner/name@full-commit")
    parser.add_argument("--profile", choices=tuple(Profile), required=True)
    parsed = parser.parse_args(arguments)

    try:
        expected = parse_candidate(parsed.candidate)
        profile = Profile(parsed.profile)
        packet = read_packet(parsed.packet)
        result = review(packet, expected, profile, observe_receipts(parsed.packet, packet))
    except (OSError, ValueError, RecursionError) as error:
        print(f"Invalid handoff: {error}", file=sys.stderr)
        return 2

    print(json.dumps({
        "schemaVersion": 1,
        "status": result.status.value,
        "profile": profile.value,
        "issue": packet.issue,
        "intent": packet.intent,
        "candidate": asdict(packet.candidate),
        "expectedCandidate": asdict(expected),
        "problems": result.problems,
        "checks": [_check_json(check) for check in result.checks],
    }, indent=2))
    return 0 if result.status is Status.READY else 1
