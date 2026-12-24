# Engineering Playbook

Use the [operating workflow](WORKFLOW.md) to take a cross-repository change from
an accepted issue to an evidence-backed review and, where required, a signed
release. The Python command checks a local review packet against the exact
candidate selected by the reviewer.

Follow the [Forgejo and Multica drill](DRILL.md) to see a required PythonAssay
check fail, pass on the corrected PR, and reach the review decision.

## Run a handoff check

Use Python 3.14.7. The command has no runtime package dependencies. From the
repository root, run the Wallet example.

```sh
PYTHONPATH=src python -m engineering_playbook examples/wallet-handoff.json \
  --profile release \
  --candidate arun/hallmark@29584b1a0452db90657276840c89ba2363c390bb
```

The example starts with an empty receipt list and returns `held`. Populate a
working copy with the exact evidence from the candidate under review. Supply
the expected repository and full Git commit independently of the packet.

| Profile | Required evidence |
|---|---|
| `change` | Build, native tests and Assay |
| `release` | Build, native tests, Assay, runtime, signed bundle and independent verification |

Each receipt contains `check`, `candidate`, `producer`, `scope`, `command`,
`verdict`, `path` and `sha256`. Each candidate contains `repository` and
`revision`. Use the producer's recorded outcome of `Pass`, `Fail`,
`Inconclusive` or `ToolFailure`. Keep the original output as a nonempty file
relative to the packet directory. Record its full SHA-256 digest. For a large
release artifact, attach the verification receipt and retain the artifact at
the digest recorded by that receipt.

A ready packet contains the required records for the selected candidate,
matching evidence bytes and reported passing verdicts. The reviewer checks
producer authority, scope and policy against the original receipts. Hallmark
handles release admission and signing.

| Exit | Meaning |
|---|---|
| 0 | Ready for review |
| 1 | Held, with all observed problems in the JSON report |
| 2 | Invalid invocation or packet |

## Verify the playbook

Make the pinned Python image in `scripts/verify.sh` available in Docker and use
the local PythonAssay Git repository. Choose a fresh output directory with an
existing parent.

```sh
bash scripts/verify.sh /path/to/PythonAssay /path/to/fresh-evidence
```

The script records Python 3.14.7, source and tool identities, exact commands,
raw output and exit codes. It compiles the Python, runs the CLI behavior tests
and checks the full functional domain under `src/engineering_playbook/domain`
with PythonAssay. The packet reader and CLI own the filesystem and console
effects. The PythonAssay verdict covers the producer's documented lexical
rules on that domain. Use `mypy src tests` in a development environment for the
separate strict type check.

## Desktop companion

[Engineering Playbook Desktop](apps/desktop/README.md) brings the workflow
into one GTK window with fixed tabs for the CanonFlow tools.

Licensed under [Apache 2.0](LICENSE).

## Coordinate a review

Use the [optional review queue](COORDINATION.md) to assign a worker and recover after an interruption.
The [supervisor skill](skills/agent-supervisor/SKILL.md) covers the same steps.
Use the [desktop](apps/desktop/README.md) to inspect the current assignment.
