# Run the CanonFlow Engineering drill

Take one owned Forgejo issue through a Multica brief, a PR, a deliberate CI
failure, a passing correction and human review. This run uses the private
`arun/engineering-playbook` repository and a synthetic issue URL.

| Tool | What you do with it |
|---|---|
| Forgejo | Define the work, review the PR and record the decision. |
| Multica | Prepare the agent brief and track the linked PR. |
| Codex | Implement the brief on a branch and report the checks and candidate. |
| Forgejo Actions and PythonAssay | Build the wheel, run the behavior tests and strict type check, then record the domain verdict. |
| Engineering Playbook | Check the expected Git revision and evidence receipts before review. |
| Hallmark | Plan and verify delivery against the target. Admit release only when the signed and independent evidence is available. |
| VERA | Recall an approved lesson or decision with its source and later corrections. |

## Walk the existing issue

1. Open the issue and read its owner, starting revision and acceptance case.
   The issue asks for a native CLI test that rejects a URL with synthetic
   credentials and a temporary fixture that exercises the Assay gate.
   [Forgejo issue #1](http://localhost:3000/arun/engineering-playbook/issues/1).
2. Open the Multica card. On this workstation, request a login code using
   `arun@canonflow.test`. Read the one-time code from the backend logs in
   your terminal. The card points back to the Forgejo issue.
   [Multica CFE-1](http://localhost:3002/canonflow-engineering/issues/CFE-1).

   ```sh
   docker logs --since 2m cf-multica-drill-backend-1 2>&1 |
     rg -F 'Verification code for arun@canonflow.test' | tail -n 1
   ```

3. For a new issue, give Codex the Multica brief in your session. Include the
   card ID in the branch name or PR title to link it automatically. Once you
   qualify a dedicated Multica runtime, use the same brief for dispatch.
   [Self-hosted Git integration](https://multica.ai/docs/vcs-integration).

   > Work from the revision named in the Forgejo issue. Add a native test for
   > a credential-bearing issue URL. On the drill branch, confirm that
   > PythonAssay rejects a temporary domain function that uses an assertion
   > for input validation. Remove that function, push the correction, and
   > provide the exact commit and both CI runs for review.

4. Open the PR and compare the two runs. The failing run built the wheel and
   passed all 11 native tests and strict typing. PythonAssay returned
   `Fail` with `PYA-F003` on the third domain file. The corrected run
   rebuilt the wheel, passed 11 tests and strict typing, and recorded
   `Pass` over the two domain files. The Multica card automatically linked
   the Forgejo PR by title. Follow that link for checks in Forgejo.
   [PR #2](http://localhost:3000/arun/engineering-playbook/pulls/2) ·
   [Failing run](http://localhost:3000/arun/engineering-playbook/actions/runs/2) ·
   [Passing run](http://localhost:3000/arun/engineering-playbook/actions/runs/3).
5. Review the Playbook packet for the passing candidate. Use the full PR SHA
   from Forgejo, and compare the reported gate outcomes with the originals.
   On this workstation, run the following from the repository root. The
   retained packet should report `ready-for-review`. Record the merge decision
   in the PR. The drill leaves that decision open.

   ```sh
   review_dir="$HOME/.local/state/canonflow/engineering-playbook/drill/review"
   docker run --rm --pull=never --network none --read-only --cap-drop ALL \
     --user "$(id -u):$(id -g)" -e PYTHONDONTWRITEBYTECODE=1 -e PYTHONPATH=/playbook/src \
     --mount "type=bind,source=$PWD,target=/playbook,readonly" \
     --mount "type=bind,source=$review_dir,target=/review,readonly" \
     python:3.14.7-slim@sha256:51dafde81dbdb6ebde285137a295cf18a47ca95234fe388a343719cb97305b3d \
     python -m engineering_playbook /review/packet.json --profile change \
     --candidate arun/engineering-playbook@3cf9958d9b7d9486a59a65c223228b662050223e
   ```

## Continue through a release

1. For a delivery issue, attach the native build, tests, language-specific Assay
   and target runtime evidence. Use a reviewed Hallmark plan and its digest
   for the target. Include the recovery trigger and the downstream release notes.
2. Run the Playbook with `--profile release` and the exact delivery candidate.
   The retained Wallet run had build, test, RustAssay and runtime evidence.
   The handoff reported `held` with missing `signed-bundle` and
   `independent-verification` receipts. HM-07 and HM-08 own those proofs.
   [Hallmark release qualification](http://localhost:3000/arun/hallmark/issues/1).
3. Record the human decision in Forgejo. Use Workstream when policy requires
   a formal approval record. Once qualified for trusted use, VERA can retain
   the evidence reference and retrieve it with its access and correction history.
   The existing VERA CLI `demo` replayed the synthetic order correction and
   matched its retained output. Trusted storage and live recall are separate
   qualification work. See `docs/mvp/core-implementation.md` in the local
   VERA checkout.

## Local operation

The repository-scoped runner `cf-playbook-ci` uses the
`playbook-python-3.14.7` label. It runs as a nonroot process inside its own
container on an internal network with Forgejo and has no host Docker socket.
The job uses the pinned PythonAssay commit
`6cf8addac1227d21ef23553ac6c04b0d6b003016`. The CI recipe and runner
inputs live under [`.forgejo`](.forgejo). The runner build context uses the
verified Forgejo release binary, the wheel files named in `wheels.sha256`, and
a `git archive` of that PythonAssay commit with the `python-assay/` prefix.
The `python-assay.source` file records the full commit and tree IDs on two
lines. Keep runner registration in its Docker volume.

The local state directory is
`~/.local/state/canonflow/engineering-playbook`. Its `drill/` directory
holds the original Actions logs, the local verifier output and the Playbook
decision. Use `docker logs cf-playbook-ci` to check the runner and
`curl -fsS http://localhost:8080/readyz` to check the Multica database and
migrations. The `multica/` state directory holds the pinned Compose files
and local settings for the running service.

Forgejo allows the single internal webhook hostname `multica-playbook` for
this connection. The signed webhook is registered only on the private Playbook
repository. Multica's Forgejo token validates a restricted service identity
with `read:user` only. The installed versions linked PRs but did not expose
the requested commit-status event to this connector. Open the linked PR for
CI results.

If either server container is recreated, reconnect the Forgejo server to
`cf-playbook-ci` and `cf-playbook-multica-vcs` with the alias
`forgejo-playbook`. Connect the Multica backend to `cf-playbook-multica-vcs`
with the alias `multica-playbook`.

The next infrastructure trial is one automatically dispatched Codex task with
a dedicated runtime identity and a repository-scoped credential. The next
delivery trial is a Wallet release with independent verification on a clean
host. [Forgejo runner registration](https://forgejo.org/docs/v17.0/admin/actions/registration/) ·
[Multica self-host setup](https://multica.ai/docs/self-host-quickstart).
