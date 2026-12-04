# Outpost release backlog and acceptance criteria

**Status: proposed, not approved.** This is a release-candidate checklist for the
fork, not a production certification. Approval must come from the owner. Merging
the automation setup alone does not approve these criteria or enable publishing.

## Scope and baseline

[README](README.md) and the [project plan](agentic-workspace-app.md) identify the
core product: a workspace board, editable canvas and document, and one agent
that can work on both surfaces. Source inspection confirms routes for the
dashboard, workspace board, workspace editor, public viewer, and agent API,
plus a separate canvas sync worker. The scheduler's fixture and local build
checks do not demonstrate that Clerk, Supabase, Gemini or hosted canvas sync
work together. No signed-in staging session or real billing test has been verified.

## Milestones, in order of release priority

| ID | Acceptance criteria on the release candidate | Evidence required |
| --- | --- | --- |
| G-01 | Clean setup from a checkout, route types generate, ESLint, TypeScript, Node regression tests and scheduler fixtures pass. A production-mode build starts with approved staging configuration. | Main Actions pass for the release SHA, plus owner-reviewed production build/start log or staging deployment result. |
| G-02 | A signed-in user creates, renames and reopens a workspace. Text and canvas edits survive reload. Board status changes persist. | Fresh staging record at the exact main SHA; record expected and actual for each step and link the merged fork PR that delivered the milestone checks. |
| G-03 | A canvas-only prompt updates only the canvas, a document-only prompt updates only the document, and a both-surfaces prompt does both. A cancelled or failed request is visible and can be retried without duplicate edits. | One success per surface mode plus one retry, on a disposable workspace with synthetic data and a staging model. |
| G-04 | Two authorized test accounts see each other's edits on the supported room and recover after disconnect. An approved read-only share renders but cannot edit. Workspace and collaboration access are owner-reviewed before use with real data. | Two-browser staging smoke report and owner sign-off. The tutorial's realtime/room deployment assumptions are not evidence of production access controls. |
| G-05 | The owner confirms production hosting, supported canvas sync, applicable tldraw license, and the intended billing mode. If billing is in scope, a sandbox subscriber gets only the intended entitlement and no real charge is made. | Staging build/deploy result, public-service smoke notes, and owner decisions. Do not ask Euler to edit authentication, deployment or billing. |

## Initial automated work queue

The [machine-readable queue](outpost_release.json) is the source of task order.
The initial tasks are independent and fit a single small, verifiable patch.
These tasks may run while release criteria are pending, but do not complete the
release gates by themselves.

1. **OUT-101 · Reproducible setup instructions.** Align the README install and
   route type check commands with the clean install used by CI. Verify the
   documented commands and preserve the scheduler section.
2. **OUT-102 · Binary round-trip tests.** Add a Node regression test for empty
   data, high bytes and a mixed binary fixture using the exported Base64
   functions; verify conversion in both directions with the test runner.
3. **OUT-103 · Keyboard and motion check.** Inspect the landing visuals for one
   reproducible accessibility problem involving decorative content or reduced
   motion. Add one focused fix with keyboard/reduced-motion verification notes;
   if no problem is found, leave the tree unchanged.

## Review, blockers, and stopping

- Paths and acceptance tests are prescribed per item. Keep one task and one
  patch per slot. The generated commit and its daily draft name the task.
- A pending review blocks that task, not lower-priority eligible tasks. A
  failed edit or failed verification is recorded in its GitHub Actions run;
  the planner reports the run number and moves to the next eligible task on
  later slots that India date. On the following date it can retry. For a
  persistent credential or external blocker, the owner can set the item's
  `blocked` field with a specific reason on main.
- For automated tasks, a passing draft is **not done**. A task counts only when
  its fork-local PR is merged, its merge commit is present in main's history
  and main's verification is green for the current SHA. The owner can record
  a manually completed item by adding `evidence` and `merged_pr` on main.
- Gates require evidence reviewed by the owner, recorded beside the criterion
  in `outpost_release.json` and linked to a merged fork PR. Use evidence
  links or concise reproducible results, never credentials or private records.
- To approve this scope, explicitly approve these criteria in chat. Mark
  `approved` true only through an owner-reviewed PR to main once the scope
  is approved. The scheduler cannot edit the criteria or approval. Changes to
  criteria require a new review.
- A merged push to main runs the release verification checks independently
  and without editor credentials. Only owner-approved gates with recorded
  evidence and green checks at the **current main SHA** stop new model work.
  Idle slots, empty queues, pending reviews and failing checks are not
  completion. If all tasks are blocked the workflow summary lists the reason;
  read those summaries in Actions. No bot merges or upstream submissions.
