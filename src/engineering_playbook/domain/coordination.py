"""Decisions for one review queue. A delivery never grants human acceptance."""

from dataclasses import dataclass, replace
from enum import StrEnum

from .handoff import Candidate, Profile, Verdict


class Phase(StrEnum):
    QUEUED = "queued"
    DISPATCHED = "dispatched"
    BLOCKED = "blocked"
    REPORTED = "reported"
    CONFLICT = "conflict"


class Reason(StrEnum):
    ACCESS = "access"
    EVIDENCE = "evidence"
    DECISION = "decision"
    DEPENDENCY = "dependency"


@dataclass(frozen=True, slots=True)
class Brief:
    candidate: Candidate
    issue: str
    pull: str
    multica: str
    decision: str
    author: str
    reviewer: str
    profile: Profile


@dataclass(frozen=True, slots=True)
class Prepare:
    request: str
    previous: str | None
    brief: Brief


@dataclass(frozen=True, slots=True)
class Dispatch:
    request: str
    worker: str


@dataclass(frozen=True, slots=True)
class Block:
    request: str
    worker: str
    reason: Reason
    sequence: int


@dataclass(frozen=True, slots=True)
class Resume:
    request: str
    worker: str
    sequence: int


@dataclass(frozen=True, slots=True)
class Reconcile:
    request: str
    worker: str
    sequence: int
    evidence_sha256: str


@dataclass(frozen=True, slots=True)
class Report:
    request: str
    worker: str
    reviewer: str
    verdict: Verdict
    packet_sha256: str
    review_sha256: str


type Event = Prepare | Dispatch | Block | Resume | Reconcile | Report


@dataclass(frozen=True, slots=True)
class Refusal:
    error: str


@dataclass(frozen=True, slots=True)
class Run:
    brief: Brief
    request: str
    generation: int
    sequence: int
    phase: Phase = Phase.QUEUED
    worker: str | None = None
    blocker: Reason | None = None
    report: Report | None = None

    @property
    def next_action(self) -> str:
        match self.phase:
            case Phase.QUEUED:
                return "dispatch"
            case Phase.DISPATCHED:
                return "reconcile"
            case Phase.BLOCKED:
                return "resolve"
            case Phase.CONFLICT:
                return "investigate"
            case Phase.REPORTED:
                return "verify" if self.report and self.report.verdict is Verdict.PASS else "investigate"


def advance(run: Run | None, event: Event) -> Run | Refusal:
    if isinstance(event, Prepare):
        if event.brief.author == event.brief.reviewer:
            return Refusal("self-review")
        if run is None:
            if event.previous is not None:
                return Refusal("unknown-predecessor")
            return Run(event.brief, event.request, 1, 1)
        if event.previous != run.request:
            return Refusal("stale-predecessor")
        if event.brief.issue != run.brief.issue:
            return Refusal("different-issue")
        if event.brief.candidate == run.brief.candidate:
            return Refusal("unchanged-candidate")
        return Run(event.brief, event.request, run.generation + 1, run.sequence + 1)
    if run is None or event.request != run.request:
        return Refusal("stale-request")
    step = run.sequence + 1
    if isinstance(event, Dispatch):
        if run.phase != Phase.QUEUED:
            return Refusal("already-dispatched")
        if event.worker == run.brief.author:
            return Refusal("self-review")
        return replace(run, worker=event.worker, phase=Phase.DISPATCHED, sequence=step)
    if run.worker != event.worker:
        return Refusal("wrong-worker")
    if isinstance(event, Report):
        if event.reviewer != run.brief.reviewer:
            return Refusal("wrong-reviewer")
        if run.phase == Phase.REPORTED:
            if event == run.report:
                return Refusal("duplicate-report")
            return replace(run, phase=Phase.CONFLICT, sequence=step)
        if run.phase != Phase.DISPATCHED:
            return Refusal("report-out-of-order")
        return replace(run, phase=Phase.REPORTED, report=event, sequence=step)
    if event.sequence != run.sequence:
        return Refusal("stale-sequence")
    if isinstance(event, Reconcile) and run.phase == Phase.DISPATCHED:
        return replace(run, sequence=step)
    if isinstance(event, Block) and run.phase == Phase.DISPATCHED:
        return replace(run, phase=Phase.BLOCKED, blocker=event.reason, sequence=step)
    if isinstance(event, Resume) and run.phase == Phase.BLOCKED:
        return replace(run, phase=Phase.DISPATCHED, blocker=None, sequence=step)
    return Refusal("invalid-transition")
