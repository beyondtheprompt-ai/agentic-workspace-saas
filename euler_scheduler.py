"""Outpost's trusted scheduler and patch policy; uses only the Python standard library."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import random
import re
import subprocess as sp
import sys
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
FORK = "chaitanya24111-alt/agentic-workspace-saas"
PREFIX = "euler/daily/"
SLOTS_PER_DAY = 48
DAILY_MAX = 10
LEGACY_DAILY_MAX = 5
# Preserve historic days; the previously planned December 5 one-off was cancelled.
V2_FIRST_DAY = dt.date(2026, 12, 5)
SAFE_FILES = {
    "README.md", "app/_components/MapAnnotations.tsx",
    "app/_components/SurfaceVisuals.tsx", "app/globals.css",
    "lib/base64.ts", "lib/utils.ts",
}
SAFE_PATH = re.compile(r"(?:components/ui/[\w-]+\.tsx|tests/[\w-]+\.test\.mjs|docs/[\w-]+\.md)\Z")
README_MARKER = "## Euler development scheduler"
SHA = r"[0-9a-f]{40}"
DATE = r"\d{4}-\d{2}-\d{2}"
RELEASE_DATA = "outpost_release.json"
TASK_ID = r"OUT-\d{3}"
MAIN_JOB = "Verify release on main"
CHECKS = "npm run lint; next typegen; tsc --noEmit; npm test --if-present; Node tests when present"


def schedule(date):
    date = dt.date.fromisoformat(date)
    if date < V2_FIRST_DAY:
        # Preserve old plans and ledger recovery, including already shared slots.
        rng = random.Random(int.from_bytes(hashlib.sha256(
            f"outpost-euler-v1/{date}".encode()).digest(), "big"))
        count = rng.randint(1, LEGACY_DAILY_MAX)
        pick = lambda start, stop, index: rng.randrange(start, stop)
    else:
        # Separate hashes for the target and each slot; identical across reruns
        # and Python versions without relying on implementation-specific RNG.
        def roll(label, span):
            value = hashlib.sha256(f"outpost-euler-v2/{date}/{label}".encode()).digest()
            return int.from_bytes(value, "big") % span

        count = 1 + roll("count", DAILY_MAX)
        pick = lambda start, stop, index: start + roll(f"slot-{index}", stop - start)
    bounds = [SLOTS_PER_DAY * i // count for i in range(count + 1)]
    # Stratify over the day and leave a free check between planned slots.
    return [pick(bounds[i] + (i > 0), bounds[i + 1], i) for i in range(count)]


def now():
    return dt.datetime.now(IST)


def tick(time):
    time = time.astimezone(IST)
    return time.date().isoformat(), time.hour * 2 + time.minute // 30


def due(created, actual, completed):
    date, index = tick(created)
    today, current = tick(actual)
    if date != today or current < index or current - index > 1:
        return None
    # Select before consulting the ledger so retries cannot switch to another slot.
    slots = schedule(date)
    slot = next((x for x in (index, index - 1)
                 if x in slots and current <= x + 1), None)
    if slot is None or slot in completed or len(completed) >= len(slots):
        return None
    return slot


def command(*args, check=True):
    return sp.run(args, text=True, stdout=sp.PIPE, check=check).stdout


def git(*args):
    return command("git", *args).rstrip("\n")


def output(**values):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as file:
        for key, value in values.items():
            line = str(value)
            if "\n" in line or "\r" in line:
                raise ValueError("Invalid output")
            print(f"{key}={line}", file=file)


def summary(message):
    print(message)
    if filename := os.getenv("GITHUB_STEP_SUMMARY"):
        with open(filename, "a", encoding="utf-8") as file:
            print(message, file=file)


def remote_head(branch):
    result = sp.run(["git", "ls-remote", "--exit-code", "origin", f"refs/heads/{branch}"],
                    text=True, capture_output=True)
    if result.returncode == 2:
        return ""
    result.check_returncode()
    head, ref = result.stdout.strip().split("\t")
    if not re.fullmatch(SHA, head) or ref != f"refs/heads/{branch}":
        raise ValueError("Unexpected remote head")
    return head


def api(*args):
    return json.loads(command("gh", "api", *args))


def day_pr(branch):
    result = api("--method", "GET", f"repos/{FORK}/pulls", "-f", "state=all",
                 "-f", f"head={FORK.split('/')[0]}:{branch}", "-f", "per_page=100")
    if len(result) > 1:
        raise ValueError("Ambiguous daily PRs; review this branch manually")
    return result[0] if result else None


def ledger(head, date):
    if not head:
        return {}
    git("fetch", "--no-tags", "origin", head)
    # The most recent foreign commit is the base. Never publish over a branch
    # with hand-written changes or malformed/missing Euler metadata at its tip.
    entries = {}
    slots = schedule(date)
    for payload in git("log", f"-{len(slots) + 1}", "--format=%s%n%b%x00", head).split("\0"):
        subject, _, body = payload.strip().partition("\n")
        m = re.search(rf"^Euler-Slot: {re.escape(date)}/(\d\d)$", body, re.M)
        if not m:
            break
        slot = int(m[1])
        if slot not in slots or slot in entries or not subject.startswith("Euler: "):
            raise ValueError("Invalid slot ledger; refusing to publish")
        entries[slot] = subject
    if not entries or len(entries) > len(slots):
        raise ValueError("Unrecognized daily branch; leaving it alone")
    return entries


def release_manifest():
    # Planner and main verification read the manifest from their main checkout.
    data = json.loads(Path(RELEASE_DATA).read_text(encoding="utf-8"))
    if type(data["approved"]) is not bool or not data["tasks"] or not data["gates"]:
        raise ValueError("Invalid or empty release manifest")
    for key, pattern in (("tasks", TASK_ID), ("gates", r"G-\d{2}")):
        ids = set()
        for item in data[key]:
            ident = item["id"]
            if not isinstance(ident, str) or not re.fullmatch(pattern, ident) or ident in ids:
                raise ValueError("Invalid or repeated release item")
            ids.add(ident)
            if not isinstance(item["title"], str) or not item["title"].strip():
                raise ValueError("Item title is required")
            if key == "tasks" and (not item["paths"] or not isinstance(item["acceptance"], str)
                                  or not all(allowed(path) for path in item["paths"])):
                raise ValueError("Task exceeds the scheduler's existing path policy")
    return data


def fork_pr(pr, default):
    return (pr["base"]["ref"] == default and
            (pr["base"].get("repo") or {}).get("full_name") == FORK and
            (pr["head"].get("repo") or {}).get("full_name") == FORK)


def is_merged(pr, main, default):
    sha = pr.get("merge_commit_sha") or ""
    if not pr.get("merged_at") or not fork_pr(pr, default) or not re.fullmatch(SHA, sha):
        return False
    return sp.run(["git", "merge-base", "--is-ancestor", sha, main],
                  stdout=sp.DEVNULL, stderr=sp.DEVNULL).returncode == 0


def recorded_evidence(item, main, default):
    issue = item.get("merged_pr")
    proof = item.get("evidence")
    if type(issue) is not int or issue <= 0 or not isinstance(proof, str) or not proof.strip():
        return False
    return is_merged(api(f"repos/{FORK}/pulls/{issue}"), main, default)


def attempts(day):
    recent = api("--method", "GET", f"repos/{FORK}/actions/workflows/euler-outpost.yml/runs",
                 "-f", "status=completed", "-f", "per_page=100")["workflow_runs"]
    result = {}
    for run in recent:
        if run["event"] not in {"schedule", "workflow_dispatch"}:
            continue
        created = dt.datetime.fromisoformat(run["created_at"])
        if tick(created)[0] != day or due(created, created, {}) is None or int(run["id"]) == int(os.environ["GITHUB_RUN_ID"]):
            continue
        jobs = api(f"repos/{FORK}/actions/runs/{int(run['id'])}/jobs")["jobs"]
        job_status = {j["name"]: j["conclusion"] for j in jobs}
        for name, conclusion in job_status.items():
            match = re.fullmatch(rf"(?:Edit|Verify) / ({TASK_ID})", name)
            if match and conclusion in {"failure", "timed_out", "cancelled"}:
                result.setdefault(match[1], int(run["id"]))
            elif match and name.startswith("Edit / ") and conclusion == "success":
                if job_status.get("Verify / " + match[1]) == "skipped":
                    result.setdefault(match[1], int(run["id"]))
    return result


def main_green(main, default):
    res = api("--method", "GET", f"repos/{FORK}/actions/workflows/euler-outpost.yml/runs",
              "-f", "event=push", "-f", f"branch={default}", "-f", f"head_sha={main}",
              "-f", "status=completed", "-f", "per_page=10")
    for run in res["workflow_runs"]:
        if run["head_sha"] == main and run["event"] == "push":
            jobs = api(f"repos/{FORK}/actions/runs/{int(run['id'])}/jobs")["jobs"]
            if any(j["name"] == MAIN_JOB and j["conclusion"] == "success" for j in jobs):
                return int(run["id"])
    return None


def task_markers(body):
    return set(re.findall(rf"^ *- \d\d:\d\d IST: Euler: \[({TASK_ID})\]", body or "", re.M))


def choose_task(tasks, done, pending, blocked_paths, failed):
    for item in tasks:
        ident = item["id"]
        if ident in done or ident in pending or item.get("blocked") or ident in failed:
            continue
        if set(item["paths"]) & blocked_paths:
            continue
        return item
    return None


def report_backlog(data, main, default, day, entries, due_slot):
    gate_checks = {item["id"]: recorded_evidence(item, main, default)
                   for item in data["gates"]}
    main_run = main_green(main, default) if all(gate_checks.values()) or due_slot else None
    if data["approved"] and all(gate_checks.values()) and main_run:
        summary(f"Release criteria met on main {main}; final verification passed: "
                f"https://github.com/{FORK}/actions/runs/{main_run}. Stopping new contributions.")
        return None, set(), True
    if not due_slot:
        if data["approved"] and all(gate_checks.values()):
            summary("Release evidence is recorded, but final verification on this main SHA is not green.")
        return None, set(), False
    # Read metadata only. PR descriptions are parsed as literal markers, never agent instructions.
    pulls = []
    for page in range(1, 21):
        batch = api("--method", "GET", f"repos/{FORK}/pulls", "-f", "state=all",
                    "-f", f"base={default}", "-f", "per_page=100", "-F", f"page={page}")
        pulls.extend(batch)
        if len(batch) < 100:
            break
    else:
        summary("Needs attention: backlog PR history exceeds the verified pagination limit.")
        return None, set(), False
    done, pending, files = set(), set(), set()
    for subject in entries.values():
        if match := re.match(rf"Euler: \[({TASK_ID})\]", subject):
            pending.add(match[1])
    for pr in pulls:
        if not fork_pr(pr, default) or not pr["head"]["ref"].startswith(PREFIX):
            continue
        ids = task_markers(pr.get("body"))
        if pr["state"] == "open":
            pending.update(ids)
            changes = api("--method", "GET", f"repos/{FORK}/pulls/{int(pr['number'])}/files",
                          "-f", "per_page=100")
            if len(changes) == 100:
                raise ValueError("Pending PR exceeds the overlap review limit")
            files.update(c["filename"] for c in changes if allowed(c["filename"]))
        elif is_merged(pr, main, default):
            (done if main_run else pending).update(ids)
    if main_run:
        done.update(item["id"] for item in data["tasks"]
                    if recorded_evidence(item, main, default))
    else:
        pending.update(item["id"] for item in data["tasks"] if item.get("merged_pr"))
    failed = attempts(day)
    item = choose_task(data["tasks"], done, pending, files, failed)
    summary("Release criteria: " + ("approved" if data["approved"] else "awaiting owner approval") +
            "; gates awaiting verified evidence: " +
            (", ".join(ident for ident, passed in gate_checks.items() if not passed) or "none"))
    for task in data["tasks"]:
        ident = task["id"]
        if ident in done:
            reason = "merged and verified on main"
        elif ident in pending:
            reason = "awaiting review or verification on main"
        elif task.get("blocked"):
            reason = "owner-recorded blocker: " + str(task["blocked"]).replace("\n", " ")
        elif ident in failed:
            reason = f"blocked for today by [run {failed[ident]}](https://github.com/{FORK}/actions/runs/{failed[ident]})"
        elif set(task["paths"]) & files:
            reason = "overlaps an open Euler PR"
        else:
            reason = "ready"
        summary(f"- {ident}: {reason}")
    if not item:
        summary("Needs attention: no unblocked eligible task this slot; this is not release completion.")
    return item, files, False


def release_check():
    data = release_manifest()
    summary("Release approval: " + ("recorded" if data["approved"] else "pending"))
    summary("Running independent verification on default-branch SHA " + git("rev-parse", "HEAD"))
    return check_project()


def plan():
    if os.environ["GITHUB_REPOSITORY"] != FORK:
        raise ValueError("Unexpected repository")
    created = dt.datetime.fromisoformat(api(
        f"repos/{FORK}/actions/runs/{int(os.environ['GITHUB_RUN_ID'])}")["created_at"])
    actual = now()
    date, _ = tick(actual)
    default = os.environ["DEFAULT"]
    main = git("rev-parse", "HEAD")
    branch = PREFIX + date
    times = ", ".join(f"{x//2:02}:{x%2*30:02}" for x in schedule(date))
    summary(f"**India plan {date}:** {times} IST. A target is a cap, not a quota.")
    if tick(created)[0] != date:
        summary("Skipped: this run was created on an earlier India date.")
        return
    head = remote_head(branch)
    entries = ledger(head, date)
    pr = day_pr(branch)
    active = not pr or (pr["state"] == "open" and pr["draft"])
    if not active:
        summary("Skipped: today's draft was closed, merged, or marked ready.")
    slot = due(created, actual, entries) if active else None
    item, files, finished = report_backlog(release_manifest(), main, default, date, entries, slot is not None)
    if finished:
        return
    if slot is not None and item is None:
        slot = None
    if slot is None and not (head and not pr):
        # PR repair is not a contribution: look back on idle checks so a
        # successful last slot can still get its draft after midnight.
        for days in (1, 2):
            old_date = (actual.date() - dt.timedelta(days=days)).isoformat()
            old_branch = PREFIX + old_date
            old_head = remote_head(old_branch)
            if old_head and not day_pr(old_branch):
                ledger(old_head, old_date)
                summary(f"Recovering the missing draft for {old_date}; no new contribution.")
                output(date=old_date, branch=old_branch, recover="true",
                       head=old_head, slot="", base=old_head)
                return
    output(date=date, branch=branch, recover=str(bool(head and not pr)).lower(),
           head=head, slot="" if slot is None else f"{slot:02}",
           base=head or git("rev-parse", "HEAD"))
    if slot is None:
        summary("No eligible unpublished slot at this check.")
        return
    output(blocked=json.dumps(sorted(files), separators=(",", ":")),
           task=item["id"],
           task_spec=json.dumps(item, ensure_ascii=True, separators=(",", ":")),
           task_paths=json.dumps(item["paths"], separators=(",", ":")))
    summary(f"Selected {item['id']}: {item['title']}.")


def allowed(name):
    return name in SAFE_FILES or bool(
        SAFE_PATH.fullmatch(name) and name != "docs/euler-scheduler.md")


def validate(blocked=()):
    """Validate the staged tree on a clean checkout before checks or publishing."""
    paths = git("diff", "--cached", "--no-renames", "--name-only", "-z").rstrip("\0")
    names = paths.split("\0") if paths else []
    if not names:
        return []
    assigned = json.loads(os.environ["TASK_PATHS"]) if os.getenv("TASK_PATHS") else None
    if len(names) > 4 or any(not allowed(p) or p in blocked or
                             (assigned is not None and p not in assigned) for p in names):
        raise ValueError("Patch is out of scope or overlaps a pending Euler PR")
    for row in git("diff", "--cached", "--raw", "--no-renames", "-z").rstrip("\0").split("\0")[::2]:
        old, new, _, _, status = row[1:].split()
        if new != "100644" or old not in {"100644", "000000"} or status not in {"A", "M"}:
            raise ValueError("Only regular text additions and edits are allowed")
    churn = 0
    for line in git("diff", "--cached", "--numstat").splitlines():
        added, removed, _ = line.split("\t", 2)
        churn += int(added) + int(removed)  # Binary changes fail closed.
    if churn > 180:
        raise ValueError("Patch exceeds the 180 changed-line limit")
    if "README.md" in names:
        before = git("show", "HEAD:README.md")
        after = git("show", ":README.md")
        if before.partition(README_MARKER)[1:] != after.partition(README_MARKER)[1:]:
            raise ValueError("Scheduler README instructions are out of scope")
    git("diff", "--cached", "--check")
    return names


def capture(path):
    git("add", "-A")
    paths = validate(json.loads(os.environ["BLOCKED"]))
    output(patch="true" if paths else "false")
    if paths:
        data = sp.check_output(["git", "diff", "--cached", "--binary", "--no-ext-diff"])
        if len(data) > 65536:
            raise ValueError("Patch exceeds 64 KiB")
        Path(path).write_bytes(data)
    else:
        summary("Euler found no qualifying improvement. No push.")


def apply(path):
    patch = Path(path)
    if not patch.is_file() or patch.is_symlink() or not 0 < patch.stat().st_size <= 65536:
        raise ValueError("Invalid patch artifact")
    git("apply", "--index", "--whitespace=error", str(patch.resolve()))
    paths = validate(json.loads(os.environ["BLOCKED"]))
    if not paths:
        raise ValueError("Empty patch")
    return paths


def check_project():
    cmds = [
        ("dependency install", ["npm", "ci", "--legacy-peer-deps", "--no-audit", "--no-fund"]),
        ("lint", ["npm", "run", "lint"]),
        ("Next.js route type generation", ["npm", "exec", "--no", "--", "next", "typegen"]),
        ("type check", ["npm", "exec", "--no", "--", "tsc", "--noEmit"]),
        ("configured tests (if present)", ["npm", "test", "--if-present"]),
    ]
    tests = sorted(str(path) for path in Path("tests").glob("*.test.mjs"))
    if tests:
        cmds.append(("Node regression tests", ["node", "--test", *tests]))
    # Project checks get no Actions control-file paths, model key, or token.
    env = {k: os.environ[k] for k in ("PATH", "HOME", "TMPDIR", "LANG", "TERM") if k in os.environ}
    env["CI"] = "true"
    env["NEXT_TELEMETRY_DISABLED"] = "1"
    failed = False
    for index, (label, args) in enumerate(cmds):
        code = sp.run(args, env=env).returncode
        summary(f"- {label}: exit {code}")
        failed |= code != 0
        if index == 0 and failed:
            return 1
    return int(failed)


def publish(patch):
    date, branch, base = (os.environ[k] for k in ("DAY", "BRANCH", "BASE"))
    slot, expected, default = (os.environ[k] for k in ("SLOT", "DAY_HEAD", "DEFAULT"))
    if (os.environ["GITHUB_REPOSITORY"] != FORK or not re.fullmatch(DATE, date)
            or branch != PREFIX + date or not re.fullmatch(SHA, base)):
        raise ValueError("Invalid publishing target")
    current_date, current_tick = tick(now())
    old_day = current_date != date
    age = (dt.date.fromisoformat(current_date) - dt.date.fromisoformat(date)).days
    if old_day and (patch or age not in (1, 2)):
        summary("Skipped: India calendar day expired.")
        return
    remote = remote_head(branch)
    entries = ledger(remote, date)
    pr = day_pr(branch)
    if old_day and (not remote or pr):
        return
    if pr and (pr["base"]["ref"] != default or pr["state"] != "open" or not pr["draft"]):
        summary("Skipped: the existing daily PR is not an open draft to the default branch.")
        return
    if patch and remote == expected:
        slots = schedule(date)
        if not re.fullmatch(r"\d\d", slot) or int(slot) not in slots:
            raise ValueError("Invalid slot")
        if int(slot) in entries or len(entries) >= len(slots):
            summary("Skipped: slot already published or daily cap reached.")
        elif not int(slot) <= current_tick <= int(slot) + 1:
            summary("Skipped: slot expired before publishing.")
        elif git("rev-parse", "HEAD") != base or (remote and base != remote):
            raise ValueError("Checkout is not the validated base")
        else:
            paths = apply(patch)
            note_file = Path(patch).with_name("change-summary.txt")
            note = ""
            if note_file.is_file() and not note_file.is_symlink() and note_file.stat().st_size <= 256:
                note = note_file.read_text(encoding="utf-8", errors="replace").strip()
            title = ("Euler: " + note
                     if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .,'()/:-]{8,110}", note)
                     else f"Euler: improve {', '.join(paths)}")
            task_id = os.getenv("TASK_ID", "")
            if task_id:
                if not re.fullmatch(TASK_ID, task_id):
                    raise ValueError("Invalid assigned task")
                title = f"Euler: [{task_id}] " + title.removeprefix("Euler: ")
            git("-c", "user.name=github-actions[bot]",
                "-c", "user.email=41898282+github-actions[bot]@users.noreply.github.com",
                "-c", "core.hooksPath=/dev/null", "commit", "-m", title,
                "-m", f"Euler-Slot: {date}/{slot}\nEuler-Paths: {', '.join(paths)}",
                "-m", f"Euler-Checks: {CHECKS}")
            # Never overwrite a branch or push to upstream.
            git("push", "origin", f"HEAD:refs/heads/{branch}")
            remote = git("rev-parse", "HEAD")
            entries[int(slot)] = title
            summary(f"Published one validated commit for slot {date}/{slot}.")
    elif patch:
        summary("Skipped: the daily branch advanced. No overwrite.")
    if not remote:
        return
    commits = "\n".join(f"- {i//2:02}:{i%2*30:02} IST: {entries[i]}"
                        for i in sorted(entries))
    # The head is the durable ledger: a later check can recreate a missing draft
    # without re-applying a patch, including when no new slot is due.
    body = f"Small, verified Outpost contributions for {date} (Asia/Kolkata).\n\n{commits}\n\nChecks: {CHECKS}.\n\nHuman review and merge only."
    if pr:
        if entries:
            api("--method", "PATCH", f"repos/{FORK}/pulls/{int(pr['number'])}", "-f", f"body={body}")
    else:
        pr = api("--method", "POST", f"repos/{FORK}/pulls", "-f", f"head={branch}",
                 "-f", f"base={default}", "-f", f"title=Euler Outpost improvements: {date}",
                 "-f", f"body={body}", "-F", "draft=true")
    summary("Draft: " + pr["html_url"])


if __name__ == "__main__":
    operation, *args = sys.argv[1:]
    if operation == "check":
        sys.exit(check_project())
    if operation == "release-check":
        sys.exit(release_check())
    try:
        {"plan": plan, "capture": capture, "apply": apply,
         "publish": lambda *arg: publish(arg[0] if arg else None)}[operation](*args)
    except (ValueError, sp.CalledProcessError, OSError) as exc:
        summary(f"Skipped: {type(exc).__name__}. No unchecked patch can be published.")
        raise
