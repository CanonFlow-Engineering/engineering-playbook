"""Black-box contract for the local, single-issue supervisor."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]
CANDIDATE = "arun/example@" + "a" * 40


class CoordinationTests(unittest.TestCase):
    def setUp(self) -> None:
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = self.root / "queue"
        self.brief = self.root / "brief.json"
        self.brief.write_bytes((ROOT / "examples/review-brief.json").read_bytes())

    @property
    def cmd(self) -> list[str]:
        return [sys.executable, "-m", "engineering_playbook.coordinate", str(self.store)]

    def cli(self, *args: str, code: int = 0) -> dict[str, str]:
        result = subprocess.run(self.cmd + list(args), text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, code, result.stderr or result.stdout)
        data: dict[str, str] = json.loads(result.stdout)
        return data

    def prepare(self) -> str:
        return self.cli("prepare", str(self.brief), "--candidate", CANDIDATE)["request"]

    def test_one_delivery_survives_restart(self) -> None:
        key = self.prepare()
        sent = self.cli("dispatch", key, "reader")
        self.assertEqual(sent["state"], "dispatched")
        self.assertEqual(self.cli("status")["worker"], "reader")
        self.assertEqual(self.cli("dispatch", key, "other", code=1)["error"], "already-dispatched")
        self.assertEqual(self.cli("status")["next"], "reconcile")
        assignment = self.store / key / "assignment.json"
        self.assertEqual(json.loads(assignment.read_bytes())["request"], key)
        self.assertEqual(assignment.stat().st_mode & 0o777, 0o400)
        self.assertEqual(assignment.parent.stat().st_mode & 0o777, 0o500)

    def packet(self) -> Path:
        candidate = {"repository": "arun/example", "revision": "a" * 40}
        receipts = []
        for check in ("build", "tests", "assay"):
            log = self.root / (check + ".log")
            log.write_text("synthetic " + check)
            receipts.append(dict(check=check, candidate=candidate, producer="fixture",
                                 scope="example", command="example verify", path=log.name,
                                 sha256=hashlib.sha256(log.read_bytes()).hexdigest(), verdict="Pass"))
        path = self.root / "packet.json"
        path.write_text(json.dumps(dict(schemaVersion=1, receipts=receipts, intent=self.cli("status")["request"] + " Inspect",
                                        issue=json.loads(self.brief.read_bytes())["issue"],
                                        candidate=candidate)))
        return path

    def response(self, key: str, packet: Path, verdict: str = "Pass") -> Path:
        path = self.root / "review.json"
        path.write_text(json.dumps(dict(request=key, reviewer="kimi", worker="reader",
                                        message="SENTINEL_PRIVATE", verdict=verdict,
                                        packetSha256=hashlib.sha256(packet.read_bytes()).hexdigest())))
        return path

    def test_two_processes_get_only_one_assignment(self) -> None:
        key = self.prepare()
        for round_number in range(4):
            if round_number:
                key = self.replace_candidate(key, "bcde"[round_number])
            workers = [subprocess.Popen(self.cmd + ["dispatch", key, name],
                                        text=True, stdout=subprocess.PIPE)
                       for name in ("worker-a", "worker-b")]
            outputs = [json.loads(p.communicate(timeout=10)[0]) for p in workers]
            self.assertEqual(sorted(p.returncode for p in workers), [0, 1])
            winner = next(item for item in outputs if "worker" in item)
            assignment = self.store / key / "assignment.json"
            self.assertEqual(json.loads(assignment.read_bytes()), winner)
            self.assertEqual(self.cli("status"), winner)

    def test_crash_on_either_side_of_local_delivery_never_reissues(self) -> None:
        original = self.store
        for when in ("before", "after"):
            self.store = original.with_name(when)
            key = self.prepare()
            code = """
import os, sys
import engineering_playbook.coordinate as app
deliver = app.deliver
def interrupt(*args):
    if sys.argv[1] == 'after':
        deliver(*args)
    os._exit(57)
app.deliver = interrupt
app.main(sys.argv[2:])
"""
            proc = subprocess.run([sys.executable, "-c", code, when, str(self.store),
                                   "dispatch", key, "reader"], timeout=10)
            self.assertEqual(proc.returncode, 57)
            self.assertEqual((self.store / key / "assignment.json").exists(), when == "after")
            self.assertEqual(self.cli("status")["next"], "reconcile")
            self.cli("dispatch", key, "reader", code=1)
            self.assertEqual((self.store / key / "assignment.json").exists(), when == "after")

    def replace_candidate(self, old: str, character: str) -> str:
        data = json.loads(self.brief.read_bytes())
        data["head"] = character * 40
        self.brief.write_text(json.dumps(data))
        return self.cli("prepare", str(self.brief), "--candidate", "arun/example@" + character * 40,
                        "--after", old)["request"]

    def test_repeated_commit_needs_fresh_request_and_packet(self) -> None:
        first = self.prepare()
        self.cli("dispatch", first, "reader")
        packet = self.packet()
        old = self.response(first, packet)
        self.cli("report", str(old))
        second = self.replace_candidate(first, "b")
        third = self.replace_candidate(second, "a")
        self.assertNotEqual(first, third)
        self.cli("dispatch", third, "reader")
        self.assertEqual(self.cli("report", str(old), code=1)["error"], "stale-request")
        self.cli("prepare", str(self.brief), "--candidate", CANDIDATE, "--after", third, code=1)
        response = self.response(third, packet)
        self.cli("report", str(response))
        result = self.cli("verify", "--profile", "change", third, str(response), str(packet), "--candidate", CANDIDATE, code=1)
        self.assertEqual(result["error"], "prior-packet")

    def test_response_is_private_and_never_implies_acceptance(self) -> None:
        key = self.prepare()
        self.cli("dispatch", key, "reader")
        p = self.packet()
        response = self.response(key, p)
        self.assertEqual(self.cli("report", str(response))["next"], "verify")
        self.cli("report", str(response), code=1)
        self.assertNotIn(b"SENTINEL_PRIVATE", (self.store / "state.json").read_bytes())
        verify = ["verify", "--profile", "change", key, str(response), str(p), "--candidate", CANDIDATE]
        self.assertEqual(self.cli(*verify)["status"], "ready-for-review")
        self.assertEqual(self.cli("status")["state"], "reported")
        self.cli(*verify[:-1], "arun/example@" + "f" * 40, code=1)
        (self.root / "tests.log").write_text("different")
        self.assertEqual(self.cli(*verify, code=1)["status"], "held")
        (self.root / "tests.log").unlink()
        self.cli(*verify, code=1)
        p.write_bytes(p.read_bytes() + b" ")
        self.assertEqual(self.cli(*verify, code=1)["error"], "changed-evidence")
        p.unlink()
        self.cli(*verify, code=2)

    def test_contradiction_cannot_be_replaced_with_a_success(self) -> None:
        key = self.prepare()
        self.cli("dispatch", key, "reader")
        packet = self.packet()
        response = self.response(key, packet)
        self.cli("report", str(response))
        self.response(key, packet, "Fail")
        self.assertEqual(self.cli("report", str(response), code=1)["state"], "conflict")
        self.response(key, packet)
        self.cli("report", str(response), code=1)
        self.cli("verify", "--profile", "change", key, str(response), str(packet), "--candidate", CANDIDATE, code=1)

    def test_block_requires_current_owner_and_sequence(self) -> None:
        key = self.prepare()
        self.cli("dispatch", key, "reader")
        self.cli("block", key, "other", "2", "access", code=1)
        self.cli("block", key, "reader", "2", "decision")
        self.cli("report", str(self.response(key, self.packet())), code=1)
        self.cli("resume", key, "reader", "3")
        self.cli("block", key, "reader", "4", "evidence")
        self.cli("resume", key, "reader", "3", code=1)
        self.assertEqual(self.cli("status")["blocker"], "evidence")
        self.cli("resume", key, "reader", "5")
        self.cli("dispatch", key, "reader", code=1)

    def test_invalid_links_head_and_brief_never_reserve_work(self) -> None:
        data = json.loads(self.brief.read_bytes())
        for field, val in (("head", "0" * 40), ("pull", data["pull"] + "?credential"),
                           ("linkedPull", data["pull"] + "1"), ("issue", "http://u:p@localhost:3000"),
                           ("issue", data["issue"].replace("example", "other")),
                           ("multica", "http://localhost:3002/wrong"), ("run", "unexpected")):
            self.brief.write_text(json.dumps(dict(data, **{field: val})))
            self.cli("prepare", str(self.brief), "--candidate", CANDIDATE, code=2)
        self.brief.write_text(json.dumps(dict(data, author="kimi")))
        self.cli("prepare", str(self.brief), "--candidate", CANDIDATE, code=1)
        self.assertFalse(self.store.exists())

    def test_bad_store_links_and_missing_state_do_not_reset(self) -> None:
        self.prepare()
        state = self.store / "state.json"
        original = state.read_bytes()
        state.write_bytes(original.replace(b"queued", b"reported"))
        self.cli("status", code=2)
        state.write_bytes(original[:100])
        self.cli("status", code=2)
        state.unlink()
        self.cli("prepare", str(self.brief), "--candidate", CANDIDATE, code=2)
        outside = self.root / "outside"
        outside.write_bytes(original)
        state.symlink_to(outside)
        self.cli("status", code=2)
        self.assertEqual(outside.read_bytes(), original)

    def test_damaged_delivery_never_allows_a_pass(self) -> None:
        key = self.prepare()
        self.cli("dispatch", key, "reader")
        assignment = self.store / key / "assignment.json"
        before = assignment.read_bytes()
        packet = self.packet()
        response = self.response(key, packet)
        assignment.chmod(0o600)
        assignment.write_bytes(b"{}")
        assignment.chmod(0o400)
        self.cli("report", str(response), code=2)
        assignment.chmod(0o600)
        assignment.write_bytes(before)
        assignment.chmod(0o400)
        self.cli("report", str(response))
        assignment.chmod(0o600)
        self.cli("verify", key, str(response), str(packet), "--candidate", CANDIDATE,
                 "--profile", "change", code=2)
        self.cli("dispatch", key, "reader", code=1)

    def test_expected_profile_and_current_request_are_independent(self) -> None:
        key = self.prepare()
        self.cli("dispatch", key, "reader")
        packet = self.packet()
        response = self.response(key, packet)
        self.cli("report", str(response))
        self.cli("verify", key, str(response), str(packet), "--candidate", CANDIDATE,
                 "--profile", "release", code=1)
        new = self.replace_candidate(self.replace_candidate(key, "b"), "a")
        self.cli("dispatch", new, "reader")
        packet.write_bytes(packet.read_bytes() + b" ")
        self.cli("report", str(self.response(new, packet)))
        self.assertEqual(self.cli("verify", new, str(response), str(packet), "--candidate", CANDIDATE,
                                  "--profile", "change", code=1)["error"], "different-request")

    def test_permutations_preserve_owner_and_latch_conflicts(self) -> None:
        from itertools import permutations
        from engineering_playbook.domain.coordination import (
            Brief, Dispatch, Phase, Refusal, Report, Run, advance,
        )
        from engineering_playbook.domain.handoff import Profile, Verdict
        from engineering_playbook.packet import parse_candidate

        brief = Brief(parse_candidate(CANDIDATE), "issue", "pull", "card", "review-12",
                      "codex", "kimi", Profile.CHANGE)
        key = "d"*32
        events: tuple[Dispatch | Report, ...] = (Dispatch(key, "first"), Dispatch(key, "second"), Dispatch(key, "first"),
                  Report(key, "first", "kimi", Verdict.PASS, "1"*64, "2"*64),
                  Report(key, "first", "kimi", Verdict.FAIL, "1"*64, "3"*64),
                  Report("f"*32, "first", "kimi", Verdict.PASS, "1"*64, "4"*64))
        for ordering in permutations(events):
            run = Run(brief, key, 1, 1)
            owner: str | None = None
            reports = 0
            for event in ordering:
                result = advance(run, event)
                if isinstance(event, Dispatch):
                    accept = owner is None
                    owner = owner or event.worker
                else:
                    accept = owner == event.worker and event.request == key
                    reports += int(accept)
                self.assertEqual(isinstance(result, Refusal), not accept)
                if isinstance(result, Run):
                    run = result
                self.assertEqual(run.worker, owner)
                self.assertEqual(run.phase == Phase.CONFLICT, reports == 2)
                self.assertEqual(run.sequence, 1 + int(owner is not None) + reports)

    def test_reconcile_only_confirmed_unsent_with_original_claim(self) -> None:
        key = self.prepare()
        code = """
import os,sys
import engineering_playbook.coordinate as app
app.deliver = lambda *args: os._exit(57)
app.main(sys.argv[1:])
"""
        proc = subprocess.run([sys.executable, "-c", code, str(self.store), "dispatch", key, "reader"],
                              timeout=10)
        self.assertEqual(proc.returncode, 57)
        packet = self.packet()
        response = self.response(key, packet)
        self.cli("dispatch", key, "reader", code=1)
        self.cli("report", str(response), code=2)
        self.cli("block", key, "reader", "2", "decision")
        self.cli("resume", key, "reader", "3")
        self.cli("report", str(response), code=2)
        self.cli("prepare", str(self.brief), "--candidate", CANDIDATE, "--after", key, code=1)
        self.assertFalse((self.store / key).exists())
        proof = self.root / "control.log"
        proof.write_text("PRIVATE_UNSENT_PROOF")
        flags = ["--confirmed-unsent", "--evidence", str(proof)]
        self.cli("reconcile", key, "reader", "4", *flags)
        assignment = self.store / key / "assignment.json"
        self.assertEqual(json.loads(assignment.read_bytes())["sequence"], 2)
        self.assertEqual(self.cli("status")["worker"], "reader")
        self.assertEqual(self.cli("dispatch", key, "other", code=1)["error"], "already-dispatched")
        self.cli("reconcile", key, "reader", "5", *flags, code=1)
        raw = (self.store / "state.json").read_bytes()
        self.assertNotIn(proof.read_bytes(), raw)
        self.assertEqual(json.loads(raw)["events"][-1]["evidenceSha256"],
                         hashlib.sha256(proof.read_bytes()).hexdigest())
        self.cli("report", str(response))
        result = self.cli("verify", key, str(response), str(packet), "--candidate", CANDIDATE,
                          "--profile", "change")
        self.assertEqual(result["status"], "ready-for-review")

    def test_only_one_reconciliation_can_restore_an_incomplete_file(self) -> None:
        key = self.prepare()
        assigned = self.cli("dispatch", key, "reader")
        inbox = self.store / key
        file = inbox / "assignment.json"
        original = file.read_bytes()
        before = (self.store / "state.json").read_bytes()
        proof = self.root / "observation"
        proof.write_text("fixture")
        args = ["reconcile", key, "reader", "2", "--confirmed-unsent", "--evidence", str(proof)]
        self.cli(*args, code=1)
        self.assertEqual(file.read_bytes(), original)
        # Simulate an interrupted, unsealed write and a damaged prefix.
        inbox.chmod(0o700)
        file.chmod(0o600)
        file.write_bytes(b"unknown")
        self.cli(*args, code=2)
        self.assertEqual(file.read_bytes(), b"unknown")
        file.unlink()
        file.symlink_to(proof)
        self.cli(*args, code=2)
        file.unlink()
        file.write_bytes(original[:12])
        file.chmod(0o400)
        self.cli("reconcile", key, "other", "2", *args[4:], code=1)
        self.cli("reconcile", key, "reader", "1", *args[4:], code=1)
        self.cli("reconcile", "0"*32, "reader", "2", *args[4:], code=1)
        proof.write_bytes(b" ")
        self.cli(*args, code=2)
        proof.write_text("fixture")
        for incomplete in (args[:4] + args[5:], args[:5]):
            proc = subprocess.run(self.cmd + incomplete, capture_output=True, timeout=10)
            self.assertEqual(proc.returncode, 2)
        self.assertEqual((self.store / "state.json").read_bytes(), before)
        workers = [subprocess.Popen(self.cmd + args, stdout=subprocess.PIPE) for _ in range(2)]
        for worker in workers:
            worker.communicate(timeout=10)
        self.assertEqual(sorted(p.returncode for p in workers), [0, 1])
        self.assertEqual(file.read_bytes(), original)
        self.assertEqual(json.loads(file.read_bytes()), assigned)
        self.assertEqual((self.store / f"incomplete-{key}-3/assignment.json").read_bytes(), original[:12])
        self.assertEqual(self.cli("status")["sequence"], 3)
        self.cli("reconcile", key, "reader", "3", *args[4:], code=1)
        self.cli("dispatch", key, "reader", code=1)

    def test_file_creation_interruption_under_normal_umask_is_recoverable(self) -> None:
        key = self.prepare()
        proof = self.root / "unsent"
        proof.write_text("Synthetic worker exited before any submission")
        inbox = self.store / key
        path = inbox / "assignment.json"
        code = """
import os, sys
from pathlib import Path
import engineering_playbook.coordinate as app
os.umask(0o022)
real = os.fchmod
def crash_after_open(fd, mode):
    if Path('/proc/self/fd', str(fd)).resolve().name == 'assignment.json':
        os._exit(57)
    real(fd, mode)
os.fchmod = crash_after_open
raise SystemExit(app.main(sys.argv[1:]))
"""
        def interrupt(*args: str) -> None:
            result = subprocess.run([sys.executable, "-c", code, str(self.store), *args],
                                    capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 57, result.stderr)
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertEqual(path.read_bytes(), b"")
            self.cli("dispatch", key, "other", code=1)

        flags = ["--confirmed-unsent", "--evidence", str(proof)]
        interrupt("dispatch", key, "reader")
        interrupt("reconcile", key, "reader", "2", *flags)
        self.cli("reconcile", key, "reader", "3", *flags)
        self.assertEqual(path.stat().st_mode & 0o777, 0o400)
        self.assertEqual(inbox.stat().st_mode & 0o777, 0o500)
        self.assertEqual(json.loads(path.read_bytes())["sequence"], 2)
        for seq in (3, 4):
            partial = self.store / f"incomplete-{key}-{seq}" / "assignment.json"
            self.assertEqual(partial.read_bytes(), b"")
        self.cli("report", str(self.response(key, self.packet())))
