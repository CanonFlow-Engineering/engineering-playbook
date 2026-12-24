# Engineering Playbook contributor instructions

Use Python 3.14.7. Keep review decisions in the functional core in
`src/engineering_playbook/domain`. The packet reader and CLI own effects.

Run `scripts/verify.sh` with the pinned PythonAssay producer and a fresh
evidence directory outside the checkout. Treat PythonAssay as a lexical
check over the complete declared domain scope. Retain raw PythonAssay,
compilation, type-checking and CLI behavior evidence independently. Preserve
missing or failed outcomes and the original producer results.

Use synthetic repository fixtures and keep private evidence, raw user data,
credentials, signing keys and generated build outputs out of Git.
For changes to the operating workflow, preserve Forgejo issue ownership,
Workstream approval evidence and Hallmark release authority.
