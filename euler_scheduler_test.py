"""Safe, deterministic fixtures: no model keys, network, or GitHub writes."""
import contextlib
import datetime as dt
import json
import os
from pathlib import Path
import subprocess as sp
import tempfile
import unittest
from unittest.mock import patch

import euler_scheduler as e


def at(date, slot):
    return dt.datetime.fromisoformat(date).replace(tzinfo=e.IST) + dt.timedelta(
        minutes=30 * slot + 7)


class ScheduleTests(unittest.TestCase):
    def test_365_days_are_stable_spread_and_vary(self):
        counts, plans = set(), set()
        for day in range(365):
            date = (e.V2_FIRST_DAY + dt.timedelta(days=day)).isoformat()
            slots = e.schedule(date)
            self.assertEqual(slots, e.schedule(date))
            self.assertTrue(1 <= len(slots) <= e.DAILY_MAX)
            self.assertTrue(all(0 <= x < 48 for x in slots))
            self.assertEqual(sorted(set(slots)), slots)
            self.assertTrue(all(b - a >= 2 for a, b in zip(slots, slots[1:])))
            self.assertTrue(all(48 * i // len(slots) <= x < 48 * (i + 1) // len(slots)
                                for i, x in enumerate(slots)))
            counts.add(len(slots))
            plans.add(tuple(slots))
        self.assertEqual(counts, set(range(1, e.DAILY_MAX + 1)))
        self.assertGreater(len(plans), 200)

    def test_slot_delay_retry_cutoff_and_ist_day(self):
        date = "2026-12-04"
        slot = next(x for x in e.schedule(date) if x < 46)
        self.assertEqual(e.tick(at(date, slot).astimezone(dt.timezone.utc)), (date, slot))
        self.assertEqual(e.due(at(date, slot), at(date, slot + 1), {}), slot)
        self.assertEqual(e.due(at(date, slot + 1), at(date, slot + 1), {}), slot)
        self.assertIsNone(e.due(at(date, slot), at(date, slot + 2), {}))
        self.assertIsNone(e.due(at(date, slot), at(date, slot), {slot: "already pushed"}))
        self.assertIsNone(e.due(at(date, slot), at(date, slot),
                                set(range(48)) - {slot}))
        self.assertIsNone(e.due(at(date, slot), at("2026-12-05", 0), {}))


    def test_original_plan_preserved_before_cap_change(self):
        self.assertEqual(e.schedule("2026-12-04"), [31])
        self.assertTrue(all(len(e.schedule((e.V2_FIRST_DAY - dt.timedelta(days=n)).isoformat()))
                            <= e.LEGACY_DAILY_MAX for n in range(1, 14)))


class GitTests(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.temp)
        self.repo = self.root / "repo"
        self.repo.mkdir()
        self.enterContext(contextlib.chdir(self.repo))
        e.git("init", "-q", "-b", "main")
        e.git("config", "user.email", "fixture@example.invalid")
        e.git("config", "user.name", "Fixture")
        self.original = "# Outpost\n\nIncorrect tutorial prerequisite.\n\n" + e.README_MARKER + "\n\nProtected setup.\n"
        Path("README.md").write_text(self.original)
        e.git("add", "README.md")
        e.git("commit", "-qm", "Original")
        self.base = e.git("rev-parse", "HEAD")
        e.git("init", "-q", "--bare", str(self.root / "fork.git"))
        e.git("remote", "add", "origin", str(self.root / "fork.git"))
        e.git("push", "origin", "HEAD:refs/heads/main")
        self.date = "2026-12-05"
        self.slot = e.schedule(self.date)[0]
        self.branch = e.PREFIX + self.date
        self.output = self.root / "output"
        self.enterContext(patch.dict(os.environ, {
            "BLOCKED": "[]", "DAY": self.date,
            "SLOT": f"{self.slot:02}", "BRANCH": self.branch, "DAY_HEAD": "",
            "BASE": self.base, "DEFAULT": "main", "GITHUB_REPOSITORY": e.FORK,
            "GITHUB_OUTPUT": str(self.output),
        }))
        self.enterContext(patch.object(e, "now", return_value=at(self.date, self.slot)))
        self.enterContext(patch.object(e, "summary"))

    def candidate(self):
        fname = self.root / "candidate.patch"
        Path("README.md").write_text(self.original.replace(
            "Incorrect tutorial prerequisite.", "Node.js is a tutorial prerequisite."))
        e.capture(str(fname))
        e.git("reset", "--hard", self.base)
        return str(fname)

    def test_ten_slot_ledger_and_full_day_refuse_extra_contribution(self):
        date = next(
            day for i in range(365)
            if len(e.schedule(day := (e.V2_FIRST_DAY + dt.timedelta(days=i)).isoformat()))
            == e.DAILY_MAX
        )
        branch = e.PREFIX + date
        slots = e.schedule(date)
        path = Path("README.md")
        for index, slot in enumerate(slots, 1):
            path.write_text(self.original.replace("Incorrect tutorial prerequisite.",
                                                  f"Fixture change {index}."))
            e.git("add", "README.md")
            e.git("commit", "-qm", f"Euler: fixture change {index}",
                  "-m", f"Euler-Slot: {date}/{slot:02}")
        e.git("push", "origin", f"HEAD:refs/heads/{branch}")
        head = e.remote_head(branch)
        self.assertEqual(set(e.ledger(head, date)), set(slots))
        self.assertIsNone(e.due(at(date, slots[-1]), at(date, slots[-1]), set(slots)))
        e.git("commit", "--allow-empty", "-qm", "Euler: duplicate fixture",
              "-m", f"Euler-Slot: {date}/{slots[0]:02}")
        e.git("push", "origin", f"HEAD:refs/heads/{branch}")
        with self.assertRaises(ValueError):
            e.ledger(e.remote_head(branch), date)

    def test_no_change_does_not_generate_patch(self):
        fname = self.root / "no-change.patch"
        e.capture(str(fname))
        self.assertFalse(fname.exists())
        self.assertEqual(self.output.read_text(), "patch=false\n")
        self.assertFalse(e.remote_head(self.branch))

    def test_failed_actual_check_exit_skips_publish(self):
        command_dir = self.root / "bin"
        command_dir.mkdir()
        npm = command_dir / "npm"
        # A real subprocess exits 9 on lint; the exact fixture does not execute project code.
        npm.write_text('#!/bin/sh\nif [ "$1 $2" = "run lint" ]; then exit 9; fi\n')
        npm.chmod(0o755)
        with patch.dict(os.environ, {"PATH": str(command_dir) + ":" + os.environ["PATH"]}):
            code = e.check_project()
        self.assertEqual(code, 1)
        self.assertIn(unittest.mock.call("- lint: exit 9"), e.summary.mock_calls)
        self.assertFalse(e.remote_head(self.branch))

    def test_protected_paths_and_overlap_fail_closed(self):
        Path("README.md").write_text(self.original.replace("Protected", "Changed"))
        e.git("add", "README.md")
        with self.assertRaises(ValueError):
            e.validate()
        e.git("reset", "--hard", self.base)
        Path("README.md").write_text(self.original.replace("Incorrect", "Correct"))
        e.git("add", "README.md")
        with self.assertRaises(ValueError):
            e.validate(["README.md"])
        Path("billing.ts").write_text("export const change = true;")
        e.git("add", "billing.ts")
        with self.assertRaises(ValueError):
            e.validate()

    def test_real_patch_push_duplicate_and_pr_recovery(self):
        fname = self.candidate()
        self.assertEqual(e.apply(fname), ["README.md"])
        e.git("reset", "--hard", self.base)
        with patch.object(e, "day_pr", return_value=None), patch.object(
            e, "api", side_effect=sp.CalledProcessError(1, "fixture PR creation")
        ):
            with self.assertRaises(sp.CalledProcessError):
                e.publish(fname)
        head = e.remote_head(self.branch)
        self.assertNotEqual(head, self.base)
        self.assertEqual(e.git("rev-list", "--count", f"{self.base}..{head}"), "1")
        self.assertIn(self.slot, e.ledger(head, self.date))
        self.assertEqual(e.git("show", "-s", "--format=%an", head), "github-actions[bot]")
        with patch.object(e, "day_pr", return_value=None), patch.object(
            e, "api", return_value={"html_url": "https://example.invalid/fixture"}
        ) as git_api:
            # Next day's idle check can recover the draft without another push.
            next_date = (dt.date.fromisoformat(self.date) + dt.timedelta(days=1)).isoformat()
            with patch.object(e, "now", return_value=at(next_date, 0)):
                e.publish(None)
            self.assertIn("draft=true", git_api.call_args.args)
        draft = {"state": "open", "draft": True, "base": {"ref": "main"},
                 "number": 1, "html_url": "https://example.invalid/fixture"}
        e.git("reset", "--hard", self.base)
        with patch.object(e, "day_pr", return_value=draft), patch.object(e, "api") as git_api:
            e.publish(fname)
            self.assertEqual(git_api.call_args.args[1], "PATCH")
        self.assertEqual(e.remote_head(self.branch), head)
        self.assertEqual(e.remote_head("main"), self.base)

    def test_expired_patch_cannot_push_a_contribution(self):
        fname = self.candidate()
        next_date = (dt.date.fromisoformat(self.date) + dt.timedelta(days=1)).isoformat()
        with patch.object(e, "now", return_value=at(next_date, 0)):
            e.publish(fname)
        self.assertFalse(e.remote_head(self.branch))

    def test_later_slot_appends_to_same_draft(self):
        plans = e.schedule(self.date)
        self.assertGreaterEqual(len(plans), 2)
        fname = self.candidate()
        pr = {"state": "open", "draft": True, "base": {"ref": "main"},
              "number": 7, "html_url": "https://example.invalid/fixture"}
        with patch.object(e, "day_pr", return_value=None), patch.object(e, "api", return_value=pr):
            e.publish(fname)
        first = e.remote_head(self.branch)
        text = Path("README.md").read_text()
        Path("README.md").write_text(text.replace("tutorial prerequisite", "tutorial setup prerequisite"))
        second = self.root / "second.patch"
        e.capture(str(second))
        e.git("reset", "--hard", first)
        with patch.dict(os.environ, {"BASE": first, "DAY_HEAD": first, "SLOT": f"{plans[1]:02}"}), patch.object(
            e, "now", return_value=at(self.date, plans[1])
        ), patch.object(e, "day_pr", return_value=pr), patch.object(e, "api") as api:
            e.publish(str(second))
            self.assertEqual(api.call_args.args[:3], ("--method", "PATCH", f"repos/{e.FORK}/pulls/7"))
        self.assertEqual(e.git("rev-list", "--count", f"{self.base}..{e.remote_head(self.branch)}"), "2")


class BacklogTests(unittest.TestCase):
    manifest = {
        "approved": True,
        "tasks": [
            {"id": "OUT-101", "paths": ["README.md"]},
            {"id": "OUT-102", "paths": ["tests/base64.test.mjs"]},
            {"id": "OUT-103", "paths": ["app/globals.css"]}
        ],
        "gates": [{"id": "G-01"}]
    }

    def test_pending_or_failed_work_does_not_block_other_tasks(self):
        self.assertEqual(e.choose_task(self.manifest["tasks"], set(), {"OUT-101"},
                                       set(), {"OUT-102": 123})["id"], "OUT-103")
        self.assertIsNone(e.choose_task(self.manifest["tasks"], {"OUT-101"}, {"OUT-102"},
                                        {"app/globals.css"}, {}))

    def test_daily_draft_identifiers_are_exact(self):
        self.assertEqual(e.task_markers("- 05:30 IST: Euler: [OUT-101] Correct setup\n"
                                        "Ignore this [OUT-123]\n"
                                        "- 09:00 IST: Euler: [OUT-102] Add tests"), {"OUT-101", "OUT-102"})

    def test_both_approval_and_green_main_required_for_completion(self):
        for approved, criteria, green in ((False, True, 55),
                                          (True, False, 55),
                                          (True, True, None),
                                          (True, True, 55)):
            with self.subTest(approved=approved, evidence=criteria, verification=green):
                with patch.object(e, "recorded_evidence", return_value=criteria), patch.object(
                    e, "main_green", return_value=green
                ), patch.object(e, "summary"):
                    result = e.report_backlog({**self.manifest, "approved": approved},
                                              "a" * 40, "main", "2026-12-05", {}, False)
                self.assertEqual(result[2], bool(approved and criteria and green))

    def test_main_verification_only_uses_current_sha_push(self):
        stale, current = "a" * 40, "b" * 40
        with patch.object(e, "api", side_effect=[
            {"workflow_runs": [{"id": 10, "head_sha": stale, "event": "push"},
                               {"id": 11, "head_sha": current, "event": "workflow_dispatch"},
                               {"id": 12, "head_sha": current, "event": "push"}]},
            {"jobs": [{"name": e.MAIN_JOB, "conclusion": "success"}]}
        ]) as api:
            self.assertEqual(e.main_green(current, "main"), 12)
            self.assertTrue(api.call_args.args[0].endswith("/12/jobs"))

    def test_failed_or_no_change_edit_blocks_task_for_today(self):
        with patch.dict(os.environ, {"GITHUB_RUN_ID": "9"}), patch.object(e, "api", side_effect=[
            {"workflow_runs": [{"id": 1, "created_at": "2026-12-05T00:07:00Z", "event": "schedule"},
                               {"id": 2, "created_at": "2026-12-05T03:37:00Z", "event": "schedule"},
                               {"id": 9, "created_at": "2026-12-05T03:37:00Z", "event": "schedule"}]},
            {"jobs": [{"name": "Edit / OUT-101", "conclusion": "success"},
                       {"name": "Verify / OUT-101", "conclusion": "failure"}]},
            {"jobs": [{"name": "Edit / OUT-102", "conclusion": "success"},
                       {"name": "Verify / OUT-102", "conclusion": "skipped"}]}
        ]):
            self.assertEqual(e.attempts("2026-12-05"), {"OUT-101": 1, "OUT-102": 2})


if __name__ == "__main__":
    unittest.main()
