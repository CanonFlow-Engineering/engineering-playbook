---
name: agent-supervisor
description: Coordinate a local Engineering Playbook review for one Forgejo issue and a linked Multica brief. Use for worker claims, blocked reviews, restart recovery, superseded candidates and conflicting responses. Keep human acceptance separate.
---

# Supervise a review

Use this skill when the operator chooses local review coordination.
Use the approved Playbook checkout and Python 3.14.7 on Linux.
Read `COORDINATION.md` and `examples/review-brief.json` in that checkout.
Use the approved worktree for each change. Keep the private queue outside Git.

1. Check the issue, brief, decision, reviewer, profile, exact pull request head and authority for the work.
   Check the current candidate independently with local Git.
   Keep one trusted queue per issue. Use the existing queue after any interruption.
2. Start with `playbook-review queue status` and `playbook-review queue history` on an existing queue.
   A missing journal or an uncertain dispatch requires investigation.
   Preserve the directory. Never reset the queue to clear a block.
3. For a new issue, use `prepare brief --candidate owner/repo@commit`.
   For a changed head, first reconcile open work. Use `--after request` with the current request.
   Inspect the new request and generation. Prepare fresh evidence.
4. Assign one worker with `dispatch request worker` for a queued request.
   Only the successful worker may coordinate the handoff.
   Keep the assignment read-only. Give the reviewer a separate, verified sandbox.
   A local claim gives no permission to run an agent or contact a service.
5. Follow the current review authorization, submission method and recovery rules.
   For Kimi, use the operator's model selection or the standing complexity rule.
   Check the model, profile, mode, packet and evidence before submission.
   A worker label supplies no proof of identity.
6. After interruption, inspect the saved attempt. Never infer delivery from a claim.
   For an obstacle, use `block request worker sequence reason`.
   When resolved, use `resume request worker sequence` with the latest sequence.
   Resume the same assignment. Do not resend it.
   Keep an uncertain delivery pending. Check the session and delivery records with the owner.
   Only restore a missing or unfinished assignment after the owner verifies that no submission occurred.
   Retain the proof. Follow the recovery procedure in `COORDINATION.md`.
   Use `reconcile request worker sequence --confirmed-unsent --evidence file` with the latest sequence.
   This restores the original local claim. It gives no permission for a new submission.
7. Keep the complete response privately. Check the original session and review evidence independently.
   Use `report response` to record its digest and outcome.
   Investigate conflicting, incomplete and failed results. Preserve all attempts.
8. For a reported pass, use `verify request response packet --candidate owner/repo@commit --profile profile`.
   Check receipt scope, actual outcomes and the current head separately.
   Report the decision, owner, next action, limitations and private evidence locations.
   Leave acceptance to the human owner. Follow the existing Workstream and Hallmark procedures.
