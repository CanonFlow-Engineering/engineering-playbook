"""Fixed destinations and navigation decisions for the desktop workspace."""

from dataclasses import dataclass
from enum import StrEnum
import re


class Tab(StrEnum):
    PLAYBOOK = "Playbook"
    FORGEJO = "Forgejo"
    MULTICA = "Multica"
    ACTIONS = "Actions"
    ASSAY = "Assay"
    ARCHIFY = "Archify"
    HALLMARK = "Hallmark"
    WORKSTREAM = "Workstream"
    VERA = "VERA"


@dataclass(frozen=True, slots=True)
class Destination:
    tab: Tab
    uri: str


@dataclass(frozen=True, slots=True)
class Address:
    original: str
    origin: str | None
    path: str
    suffix: str
    local_file: str | None


@dataclass(frozen=True, slots=True)
class Workspace:
    forgejo: str = "http://localhost:3000"
    multica: str = "http://localhost:3002"
    hallmark: str = "http://localhost:3001"
    workstream: str = "http://127.0.0.1:3210"
    forgejo_aliases: tuple[str, ...] = ("http://127.0.0.1:3000",)
    archify: str | None = None
    assay_archify: str | None = None
    vera: str | None = None

    def home(self, tab: Tab) -> str | None:
        return {
            Tab.PLAYBOOK: None,
            Tab.FORGEJO: f"{self.forgejo}/arun/engineering-playbook/issues",
            Tab.MULTICA: f"{self.multica}/canonflow-engineering/issues",
            Tab.ACTIONS: f"{self.forgejo}/arun/engineering-playbook/actions",
            Tab.ASSAY: None,
            Tab.ARCHIFY: self.archify or self.assay_archify,
            Tab.HALLMARK: f"{self.hallmark}/kanban.html",
            Tab.WORKSTREAM: f"{self.workstream}/",
            Tab.VERA: self.vera,
        }[tab]

    def route(self, current: Tab, address: Address | None) -> Destination | None:
        if address is None:
            return None
        if address.local_file is not None:
            for tab, local_file in (
                (Tab.ARCHIFY, self.archify),
                (Tab.ARCHIFY, self.assay_archify),
                (Tab.VERA, self.vera),
            ):
                if local_file is not None and address.local_file == local_file:
                    return Destination(tab, address.original)
            return None

        target_origin = address.origin
        if target_origin == self.forgejo or target_origin in self.forgejo_aliases:
            tab = self.forgejo_tab(current, address.path)
            return Destination(tab, self.forgejo + address.suffix)

        for tab, configured in ((Tab.MULTICA, self.multica), (Tab.HALLMARK, self.hallmark),
                                (Tab.WORKSTREAM, self.workstream)):
            if target_origin == configured:
                return Destination(tab, address.original)
        return None

    def forgejo_tab(self, current: Tab, path: str) -> Tab:
        sections = path.strip("/").split("/")
        if len(sections) >= 3 and sections[2] == "actions":
            return Tab.ACTIONS
        if path.startswith("/user/") and current in (Tab.FORGEJO, Tab.ACTIONS, Tab.PLAYBOOK):
            return current
        if current == Tab.PLAYBOOK and sections[:2] == ["arun", "engineering-playbook"]:
            return Tab.PLAYBOOK
        return Tab.FORGEJO


@dataclass(frozen=True, slots=True)
class ReviewCard:
    request: str
    title: str
    detail: str
    revision: str
    instruction: str
    issue: str
    pull: str
    brief: str


def review_card(workspace: Workspace, view: object) -> ReviewCard | None:
    """Use configured origins and validated identifiers. No user-supplied navigation."""
    if not isinstance(view, dict):
        return None
    repo, head, card = (view.get(k) for k in ("repository", "revision", "card"))
    issue, pull, generation, sequence = (view.get(k) for k in ("issue", "pull", "generation", "sequence"))
    state, worker, blocker, verdict = (view.get(k) for k in ("state", "worker", "blocker", "verdict"))
    reviewer, decision = view.get("reviewer"), view.get("decision")
    request = view.get("request")
    if (
        not isinstance(repo, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo, re.ASCII)
        or any(p in {".", ".."} for p in repo.split("/")) or len(repo) > 201
        or not isinstance(head, str) or not re.fullmatch(r"[a-f0-9]{40}(?:[a-f0-9]{24})?", head)
        or not isinstance(card, str) or not re.fullmatch(r"[A-Z][A-Z0-9]{0,15}-[1-9][0-9]{0,8}", card)
        or not all(type(v) is int and 0 < v < 10**9 for v in (issue, pull, generation, sequence))
        or not isinstance(request, str) or not re.fullmatch(r"[0-9a-f]{32}", request)
        or view.get("profile") not in ("change", "release")
        or reviewer not in ("kimi", "codex")
        or not isinstance(decision, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", decision)
        or not isinstance(state, str)
    ):
        return None
    if state == "queued":
        if worker is not None:
            return None
    elif not isinstance(worker, str) or not re.fullmatch(r"[a-z][a-z0-9-]{0,39}", worker):
        return None
    if state == "blocked":
        if blocker not in ("access", "evidence", "decision", "dependency"):
            return None
    elif blocker is not None:
        return None
    if state == "reported":
        if verdict not in ("Pass", "Fail", "Inconclusive", "ToolFailure"):
            return None
    elif verdict is not None:
        return None
    labels = {
        "queued": ("Awaiting a reviewer", "Dispatch once from the Playbook CLI."),
        "dispatched": ("Assigned", "Check the saved attempt before any further submission."),
        "blocked": (f"Blocked · {blocker}", "Resolve the blocker with the assigned worker."),
        "reported": (f"Reported · {verdict}", "Verify the packet before human review." if verdict == "Pass"
                     else "Inspect the findings and retained evidence."),
        "conflict": ("Conflicting reports", "Compare the original reports. Keep the decision pending."),
    }
    if state not in labels:
        return None
    title, instruction = labels[state]
    detail = (f"{repo}  ·  #{issue}  ·  PR #{pull}  ·  {card}\n"
              f"Reviewer {reviewer}  ·  Worker {worker or 'unassigned'}  ·  {view['profile']}\n"
              f"Decision {decision}  ·  "
              f"Generation {generation}  ·  Event {sequence}")
    return ReviewCard(request, title, detail, head, instruction,
                      f"{workspace.forgejo}/{repo}/issues/{issue}",
                      f"{workspace.forgejo}/{repo}/pulls/{pull}",
                      f"{workspace.multica}/canonflow-engineering/issues/{card}")
