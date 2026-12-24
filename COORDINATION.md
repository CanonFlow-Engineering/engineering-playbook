# Coordinate one local review

Use the Playbook queue when two workers could claim the same review or a session could stop during delivery.
The queue saves one local assignment. It never starts a reviewer or contacts a service.
Use the optional [supervisor skill](skills/agent-supervisor/SKILL.md) with an approved checkout.

## Prepare a request

Use Linux, Python 3.14.7 and a trusted local filesystem with directory locks and durable rename.
Use a file creation mask that retains owner permissions, such as `022` or `077`.
The CLI creates each assignment with private permissions before it writes any data.
Keep one private queue per issue under one operating system user. Keep all queues and responses outside Git.
Use a new path only for a new issue. Never use a shared network drive or a copy for dispatch.

Read the Forgejo issue and pull request through an approved source.
Compare the full head with local Git. Copy the pull URL from the Multica brief into `linkedPull`.
Use the [synthetic brief](examples/review-brief.json) as the field list.
Use the same loopback host for Forgejo links. The supported ports are 3000 for Forgejo and 3002 for Multica.
The CLI compares identifiers and links in this local record. The operator must check its source and freshness.
Use distinct author and reviewer identities. Choose the review profile independently.

Run this local exercise from the checkout with Python 3.14.7.

```sh
export PYTHONPATH="$PWD/src"
queue="$(mktemp -d)/issue-12"
head=arun/example@aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa
review() { python -m engineering_playbook.coordinate "$queue" "$@"; }
review prepare examples/review-brief.json --candidate "$head"
request=$(review status | python -c 'import json, sys; print(json.load(sys.stdin)["request"])')
review dispatch "$request" reader
review block "$request" reader 2 evidence
review status
review resume "$request" reader 3
review history
```

The installed command is `playbook-review queue action`.
The first dispatch reserves the request before writing `queue/request/assignment.json`.
Only the winner receives a successful dispatch result. Keep the assignment and its directory read-only.
Use separate worktrees for authors. Use the existing isolated review process for each authorized reviewer.
Keep credentials, free text and commands out of identifiers.

## Recover and replace

Read `status` for the current request, owner, blocker, sequence and next action.
Read `history` for earlier requests and report digests.
A dispatched request can have an incomplete delivery. Check the original assignment and saved session.
Never repeat a send because a process stopped. Keep an uncertain outcome pending.
Use the latest sequence to block or resume the same worker.
The reasons are `access`, `decision`, `dependency` and `evidence`.

### Restore an incomplete assignment

A crash can leave a reservation without a complete assignment.
Check the original worker, delivery records and reviewer session with the owner.
If a submission occurred or remains uncertain, stop. Keep the reservation pending.
If the owner confirms no submission occurred, retain the private evidence in a nonempty local file.
Use the original request and worker with the latest sequence from `status`.
For example, use this command for a confirmed interruption at event 2.

```sh
review reconcile "$request" reader 2 --confirmed-unsent --evidence observation.txt
```

The operator verifies the evidence. The command records its digest and preserves the original claim.
It restores only a missing or unfinished local assignment. It never invokes the reviewer.
The assignment retains its original event number. The journal advances by one event.
The queue preserves partial files under `incomplete-<request>-<event>`.
A complete assignment, unexpected content or a stale sequence prevents recovery.
If recovery stops, inspect the latest state and confirm the delivery history again.
A restored file grants no additional authority to submit or retry a review.

### Replace a candidate

After you reconcile earlier work, prepare a changed candidate with `--after PREVIOUS_REQUEST`.
The issue stays fixed. A new request supersedes the previous generation even when a commit returns.
Keep earlier evidence. Never use a replacement to clear an unresolved objection.

## Check the evidence

Create a fresh [handoff packet](README.md) for the request.
Start its `intent` with the full request ID, one space and a description.
For example, use `0123456789abcdef0123456789abcdef Inspect the build receipts`.
Retain the exact packet and the original reviewer attempt in private storage.
After you check the reviewer identity and session, save the following local response fields.
Replace all sample values with the actual observations.

```json
{
  "request": "0123456789abcdef0123456789abcdef",
  "worker": "reader",
  "reviewer": "kimi",
  "verdict": "Pass",
  "packetSha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "message": "Synthetic review for the example."
}
```

Use the SHA-256 digest of the exact Playbook packet bytes.
Preserve `Pass`, `Fail`, `Inconclusive` and `ToolFailure`.
The journal stores a digest of the response and omits its message.
Keep every original. Different responses for one assignment put the request in conflict.

```sh
review report response.json
review verify "$request" response.json packet.json --candidate "$head" --profile change
```

Check the current head and required profile again before verification.
Only a current reported pass with matching evidence can return `ready-for-review`.
Verification reads the receipts each time. It does not grant acceptance or authenticate a reviewer.
Compare the actual scope, tool versions, findings and approvals before the human decision.
Use Workstream for the applicable decision and Hallmark for release authority.

## Limits and recovery

Exit 0 means the requested operation completed. A report can record a failure successfully.
Exit 1 means refusal, conflict or held evidence. Exit 2 means invalid input or a storage error.
Check status after a failure. Keep uncertain deliveries pending.
Brief and response files have a 64 KiB limit. The journal has a 1 MiB limit.
The digest detects damage. A trusted user can replace or roll back local files.
The queue cannot prevent a second send outside this directory.
If evidence is missing or the journal is full, preserve the files and reconcile with the owner.
To stop using the feature, stop dispatch, retain the queue and remove the optional desktop setting.
Continue the existing handoff checks for open reviews.
