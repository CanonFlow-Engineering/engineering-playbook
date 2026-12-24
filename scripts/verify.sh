#!/usr/bin/env bash
set -euo pipefail

producer=$(realpath -- "${1:?Supply the PythonAssay Git checkout}")
evidence=$(realpath -m -- "${2:?Supply a fresh evidence directory}")
project=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
revision=6cf8addac1227d21ef23553ac6c04b0d6b003016
image=python:3.14.7-slim@sha256:51dafde81dbdb6ebde285137a295cf18a47ca95234fe388a343719cb97305b3d

mkdir -- "$evidence"
mkdir -- "$evidence/python-assay"
git -C "$producer" archive "$revision" | tar -x -C "$evidence/python-assay"
git -C "$producer" rev-parse "$revision" "$revision^{tree}" > "$evidence/assay-source.txt"
git -C "$project" rev-parse --verify --quiet HEAD > "$evidence/source-head.txt" || printf 'Uncommitted\n' > "$evidence/source-head.txt"
git -C "$project" status --short > "$evidence/source-status.txt"
docker image inspect --format '{{.Id}} {{.Os}}/{{.Architecture}}' "$image" > "$evidence/runtime-image.txt"

cd -- "$project"
identities() {
    sha256sum -- pyproject.toml .python-version scripts/verify.sh
    find src tests -type f -name '*.py' -print0 | sort -z | xargs -0 sha256sum --
}
identities > "$evidence/inputs.sha256"

container=(docker run --rm --pull=never --network none --read-only --cap-drop ALL
    --user "$(id -u):$(id -g)" --tmpfs /tmp:rw,nosuid,nodev
    -e PYTHONDONTWRITEBYTECODE=1
    --mount "type=bind,source=$project,target=/workspace,readonly"
    --mount "type=bind,source=$evidence/python-assay,target=/assay,readonly"
    -w /workspace "$image")

check() {
    local label=$1 output=$2 status=0
    shift 2
    local command=("${container[@]}" "$@")
    printf '%q ' "${command[@]}" > "$evidence/$label.command"
    printf '\n' >> "$evidence/$label.command"
    "${command[@]}" > "$evidence/$output" 2> "$evidence/$label.stderr" || status=$?
    printf '%s\n' "$status" > "$evidence/$label.exit"
    printf '%s exit %s\n' "$label" "$status"
    return "$status"
}

check runtime runtime.stdout python --version
grep -Fxq 'Python 3.14.7' "$evidence/runtime.stdout"
failed=0
check compile compile.stdout python -X pycache_prefix=/tmp/pycache -m compileall -q src tests || failed=1
check tests tests.stdout env PYTHONPATH=/workspace/src python -m unittest discover -s tests -v || failed=1
check python-assay python-assay.json env PYTHONPATH=/assay/src python -m python_assay.cli \
    check src/engineering_playbook/domain --json || failed=1
identities > "$evidence/inputs-after.sha256"
cmp -- "$evidence/inputs.sha256" "$evidence/inputs-after.sha256"
exit "$failed"
