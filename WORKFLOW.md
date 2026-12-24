# CanonFlow Engineering operating workflow

Use one Forgejo issue for a bounded outcome. For large projects, deliver a
series of observable changes. Each change carries its own acceptance cases,
review evidence and recovery instructions when it changes runtime state.

## Responsibilities

| Participant or tool | Responsibility |
|---|---|
| Human owner | Choose the outcome, set scope and risk limits, review evidence and make the decision. |
| Codex | Inspect the current system, propose and implement the agreed change, execute in-scope checks and report results with their scope. |
| Forgejo | Hold the authoritative issue, branch, PR and review history. Use issue dependencies for work across repositories. |
| Multica | Hold the bounded agent brief and link its Forgejo PR. Qualify an isolated runtime before enabling automatic dispatch. |
| CI and Assay | Run the locked build, native behaviors and relevant Assay against the exact candidate. Keep each original result. |
| Engineering Playbook | Prepare the local handoff for review by checking required records, candidate identity and receipt bytes. |
| Workstream | Record a formal human decision and its evidence when the work needs one. |
| Hallmark | Admit the target-specific release, execute the controlled delivery and record the signed decision with its evidence. |
| VERA | Help authorized readers retrieve evidence references and corrected records. |

## From issue to release

1. Write the issue with an owner, affected repositories, starting revisions,
   a concrete acceptance outcome and dependencies. For runtime changes,
   include the recovery trigger and how to observe recovery.
2. Implement in a dedicated branch or worktree. Record the proposed behavior
   and its checks in the PR. Use a scoped runtime identity for agent work.
3. Run the project's locked build, native tests and the required Assay on the
   actual candidate. Exercise the installed artifact and its realistic failure
   path where delivery policy requires it. Retain exact commands, inputs,
   producer and configuration identities, exits and original results.
4. Check the review packet and link the resulting report in the PR. Review the
   underlying observations and any failures or unresolved obligations. Record
   the human decision in Forgejo or link the applicable Workstream record.
5. For a release, use Hallmark to bind the exact artifacts, target, policy and
   receipt digests. Verify the signed bundle independently and attach its
   identity to the release. Tell affected consumers what is changing and what
   they must do. Store the durable bundle in Forgejo Releases or Packages.
6. Observe the target after the change and record the result in the issue.
   Link corrective work and relevant VERA references under their access
   policies. Promote repeatable improvements into this playbook after trying
   them on a real change.

## First qualification slice

| Checkpoint | Observed on 22 November 2026 |
|---|---|
| Work tracking | Hallmark is on Forgejo with a hosted Gantt and Kanban and an open HM-07 release-proof issue. |
| Build and verification | A fresh Hallmark checkout passed its Rust build, eight tests and the separately built pinned RustAssay check. |
| Runtime | The installed Rust CLI recovered the Wallet migration after PostgreSQL committed. One migration ran and the fixture rows were preserved. |
| Integrated CI | The Playbook runner built the Python wheel and ran native tests, strict typing and PythonAssay. A PR failed on a deliberate Assay finding and passed after correction. Hallmark needs its own Rust and Wallet CI lane. |
| Agent handoff | Multica linked the Playbook PR through the local Forgejo connector. Codex took the drill brief in the current session. Automatic dispatch still needs an isolated runtime trial. |
| Release and recall | The Wallet release handoff held for its signed bundle and independent verification. The VERA synthetic recall demo reproduced its retained output. HM-07 signed proof and HM-08 clean-host verification are open. |

Start with the [Playbook drill](DRILL.md). For the next delivery qualification,
complete the Wallet release evidence through one clean host. Use the result to
set the next cross-repository acceptance case. Keep a recoverable copy of the
Forgejo database, repositories and attached evidence and periodically verify
restoration.

[HM-07](http://localhost:3000/arun/hallmark/issues/1) · [Gantt](http://localhost:3001/gantt.html) · [Kanban](http://localhost:3001/kanban.html).

## Recover a local review

For a review with competing workers, use the [local queue](COORDINATION.md).
Keep one queue for the Forgejo issue. Cross-check the Multica link and the pull request head.
Inspect the saved assignment and reviewer session before taking the next action.
A reported outcome leaves the human decision open. Keep the original evidence with that decision.
