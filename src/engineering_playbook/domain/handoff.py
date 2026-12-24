from dataclasses import dataclass
from enum import StrEnum


class Profile(StrEnum):
    CHANGE = "change"
    RELEASE = "release"


class Check(StrEnum):
    BUILD = "build"
    TESTS = "tests"
    ASSAY = "assay"
    RUNTIME = "runtime"
    SIGNED_BUNDLE = "signed-bundle"
    INDEPENDENT_VERIFICATION = "independent-verification"


class Verdict(StrEnum):
    PASS = "Pass"
    FAIL = "Fail"
    INCONCLUSIVE = "Inconclusive"
    TOOL_FAILURE = "ToolFailure"


class Artifact(StrEnum):
    MATCHES = "matches"
    MISSING = "artifact-missing"
    CHANGED = "artifact-changed"
    OUTSIDE_PACKET = "artifact-outside-packet"
    UNAVAILABLE = "artifact-unavailable"


class Status(StrEnum):
    READY = "ready-for-review"
    HELD = "held"


@dataclass(frozen=True, slots=True)
class Candidate:
    repository: str
    revision: str


@dataclass(frozen=True, slots=True)
class Receipt:
    check: Check
    candidate: Candidate
    producer: str
    scope: str
    command: str
    verdict: Verdict
    path: str
    sha256: str


@dataclass(frozen=True, slots=True)
class Packet:
    issue: str
    intent: str
    candidate: Candidate
    receipts: tuple[Receipt, ...]


@dataclass(frozen=True, slots=True)
class ObservedReceipt:
    receipt: Receipt
    artifact: Artifact


@dataclass(frozen=True, slots=True)
class CheckResult:
    check: Check
    receipt: Receipt | None
    problems: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Review:
    problems: tuple[str, ...]
    checks: tuple[CheckResult, ...]

    @property
    def status(self) -> Status:
        if self.problems or any(check.problems for check in self.checks):
            return Status.HELD
        return Status.READY


CHANGE_CHECKS = (Check.BUILD, Check.TESTS, Check.ASSAY)
RELEASE_CHECKS = CHANGE_CHECKS + (
    Check.RUNTIME,
    Check.SIGNED_BUNDLE,
    Check.INDEPENDENT_VERIFICATION,
)


def _assess_check(
    check: Check, observed: ObservedReceipt | None, expected: Candidate
) -> CheckResult:
    if observed is None:
        return CheckResult(check, None, ("receipt-missing",))
    receipt = observed.receipt
    conditions = (
        (receipt.candidate != expected, "receipt-candidate-mismatch"),
        (observed.artifact is not Artifact.MATCHES, observed.artifact.value),
        (receipt.verdict is not Verdict.PASS, "verdict-does-not-pass"),
    )
    return CheckResult(check, receipt, tuple(reason for invalid, reason in conditions if invalid))


def review(
    packet: Packet,
    expected: Candidate,
    profile: Profile,
    observations: tuple[ObservedReceipt, ...],
) -> Review:
    """Check that the reviewed candidate has a complete evidence handoff."""
    reported_checks = {item.receipt.check: item for item in observations}
    required = RELEASE_CHECKS if profile is Profile.RELEASE else CHANGE_CHECKS
    checks = tuple(
        _assess_check(check, reported_checks.get(check), expected)
        for check in Check
        if check in required or check in reported_checks
    )
    problems = () if packet.candidate == expected else ("packet-candidate-mismatch",)
    return Review(problems, checks)
