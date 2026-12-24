import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from typing import TypedDict
import unittest

REPOSITORY = "arun/hallmark"
REVISION = "1" * 40
CANDIDATE = {"repository": REPOSITORY, "revision": REVISION}
ISSUE = "http://localhost:3000/arun/hallmark/issues/1"


class CheckOutput(TypedDict):
    check: str
    verdict: str | None
    problems: list[str]


class Output(TypedDict):
    status: str
    issue: str
    checks: list[CheckOutput]


class HandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.packet_path = self.root / "handoff.json"
        self.receipts = [self.receipt(gate) for gate in ("build", "tests", "assay")]

    def receipt(self, gate: str) -> dict[str, object]:
        path = f"{gate}.log"
        data = f"fixture evidence for {gate}\n".encode()
        (self.root / path).write_bytes(data)
        return {
            "check": gate,
            "candidate": CANDIDATE.copy(),
            "producer": "test fixture 1",
            "scope": "fixture",
            "command": f"example verify {gate}",
            "verdict": "Pass",
            "path": path,
            "sha256": hashlib.sha256(data).hexdigest(),
        }

    def packet(self) -> dict[str, object]:
        return {
            "schemaVersion": 1,
            "issue": ISSUE,
            "intent": "Review one change",
            "candidate": CANDIDATE.copy(),
            "receipts": self.receipts,
        }

    def run_cli(
        self, profile: str = "change", candidate: str = f"{REPOSITORY}@{REVISION}"
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable, "-m", "engineering_playbook", str(self.packet_path),
                "--profile", profile, "--candidate", candidate,
            ],
            capture_output=True, text=True, check=False, timeout=5,
        )

    def evaluate(self, expected: int, profile: str = "change") -> Output:
        self.packet_path.write_text(json.dumps(self.packet()), encoding="utf-8")
        result = self.run_cli(profile)
        self.assertEqual(result.returncode, expected, result.stderr or result.stdout)
        output: Output = json.loads(result.stdout)
        return output

    def test_unchanged_receipts_prepare_change_for_review(self) -> None:
        report = self.evaluate(0)
        self.assertEqual(report["status"], "ready-for-review")
        self.assertEqual(report["issue"], ISSUE)

    def test_release_requires_runtime_bundle_and_independent_verification(self) -> None:
        self.receipts.append(self.receipt("runtime"))
        report = self.evaluate(1, "release")
        checks = {row["check"]: row for row in report["checks"]}
        self.assertEqual(report["status"], "held")
        self.assertEqual(checks["signed-bundle"]["problems"], ["receipt-missing"])
        self.assertEqual(checks["independent-verification"]["problems"], ["receipt-missing"])
        self.receipts.extend(self.receipt(gate) for gate in ("signed-bundle", "independent-verification"))
        self.assertEqual(self.evaluate(0, "release")["status"], "ready-for-review")

    def test_missing_gate_and_known_failure_remain_visible(self) -> None:
        self.receipts.pop()
        self.receipts[1]["verdict"] = "Fail"
        report = self.evaluate(1)
        checks = {row["check"]: row for row in report["checks"]}
        self.assertEqual(checks["tests"]["verdict"], "Fail")
        self.assertEqual(checks["tests"]["problems"], ["verdict-does-not-pass"])
        self.assertEqual(checks["assay"]["problems"], ["receipt-missing"])

    def test_inconclusive_and_tool_failure_keep_the_producer_outcome(self) -> None:
        for verdict in ("Inconclusive", "ToolFailure"):
            with self.subTest(verdict=verdict):
                self.receipts[2]["verdict"] = verdict
                checks = {row["check"]: row for row in self.evaluate(1)["checks"]}
                self.assertEqual(checks["assay"]["verdict"], verdict)

    def test_receipt_from_another_repo_cannot_cover_the_candidate(self) -> None:
        self.receipts[0]["candidate"] = {"repository": "arun/other", "revision": REVISION}
        checks = {row["check"]: row for row in self.evaluate(1)["checks"]}
        self.assertEqual(checks["build"]["problems"], ["receipt-candidate-mismatch"])

    def test_expected_git_revision_is_supplied_by_the_reviewer(self) -> None:
        self.packet_path.write_text(json.dumps(self.packet()), encoding="utf-8")
        result = self.run_cli(candidate=f"{REPOSITORY}@{'2' * 40}")
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(json.loads(result.stdout)["problems"], ["packet-candidate-mismatch"])

    def test_altered_missing_and_empty_files_stay_held(self) -> None:
        (self.root / "build.log").write_bytes(b"changed")
        (self.root / "tests.log").unlink()
        (self.root / "assay.log").write_bytes(b"")
        self.receipts[2]["sha256"] = hashlib.sha256(b"").hexdigest()
        checks = {row["check"]: row for row in self.evaluate(1)["checks"]}
        self.assertEqual(checks["build"]["problems"], ["artifact-changed"])
        self.assertEqual(checks["tests"]["problems"], ["artifact-missing"])
        self.assertEqual(checks["assay"]["problems"], ["artifact-unavailable"])

    def test_path_cannot_escape_packet_directory(self) -> None:
        with tempfile.TemporaryDirectory() as other:
            outside = Path(other) / "outside.log"
            outside.write_bytes((self.root / "assay.log").read_bytes())
            (self.root / "assay.log").unlink()
            (self.root / "assay.log").symlink_to(outside)
            checks = {row["check"]: row for row in self.evaluate(1)["checks"]}
            self.assertEqual(checks["assay"]["problems"], ["artifact-outside-packet"])

    def test_duplicate_check_and_duplicate_json_field_are_invalid(self) -> None:
        self.receipts.append(self.receipts[0])
        self.packet_path.write_text(json.dumps(self.packet()), encoding="utf-8")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("multiple receipts", result.stderr)
        self.packet_path.write_text('{"schemaVersion": 1, "schemaVersion": 1}', encoding="utf-8")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("duplicate JSON field", result.stderr)

    def test_invalid_manifest_cannot_reuse_cached_readiness(self) -> None:
        packet = self.packet()
        packet["schemaVersion"] = True
        self.packet_path.write_text(json.dumps(packet), encoding="utf-8")
        result = self.run_cli()
        self.assertEqual(result.returncode, 2)
        self.assertIn("schemaVersion 1", result.stderr)
